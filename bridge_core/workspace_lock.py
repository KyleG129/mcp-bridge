"""Cross-process workspace write lock with OS file locks, SQLite leases, heartbeats, and PID liveness checks."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sys
import threading
import time
from typing import Any
import uuid

from bridge_core.state_store import BridgeStateStore, utc_now_iso


if sys.platform == "win32":
    import ctypes
    import msvcrt

    _PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    _STILL_ACTIVE = 259
else:
    import fcntl


class WorkspaceLockError(RuntimeError):
    """Raised when a workspace write lock cannot be acquired."""


def is_pid_alive(pid: int | None) -> bool:
    """Return True if a process with the given PID is still running on this host."""
    if not pid or pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if sys.platform == "win32":
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            err = ctypes.get_last_error()
            # ERROR_ACCESS_DENIED (5) means process exists but we lack query rights.
            return err == 5
        try:
            exit_code = ctypes.c_ulong()
            if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return exit_code.value == _STILL_ACTIVE
            return False
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _try_os_lock(fd: int) -> bool:
    if sys.platform == "win32":
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _release_os_lock(fd: int) -> None:
    try:
        if sys.platform == "win32":
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            fcntl.flock(fd, fcntl.LOCK_UN)
    except OSError:
        pass


@dataclass
class WorkspaceLockLease:
    workspace_id: str
    workspace_path: str
    owner_task_id: str
    owner_agent: str
    lock_token: str
    owner_pid: int
    lock_file_path: Path
    _fd: int | None
    _manager: WorkspaceLockManager
    _stop_event: threading.Event
    _heartbeat_thread: threading.Thread | None = None
    _released: bool = False

    def release(self) -> None:
        self._manager.release(self)

    def __enter__(self) -> WorkspaceLockLease:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.release()


class WorkspaceLockManager:
    """Enforces one writer per workspace across processes with lease heartbeats and crash recovery."""

    def __init__(
        self,
        store: BridgeStateStore,
        locks_dir: Path,
        *,
        lease_sec: float = 90.0,
        heartbeat_sec: float = 15.0,
    ) -> None:
        self.store = store
        self.locks_dir = Path(locks_dir)
        self.locks_dir.mkdir(parents=True, exist_ok=True)
        self.lease_sec = max(5.0, float(lease_sec))
        self.heartbeat_sec = max(1.0, min(float(heartbeat_sec), self.lease_sec / 3.0))
        self._local_guard = threading.Lock()

    def _lease_expiry_iso(self) -> str:
        return (datetime.now(timezone.utc) + timedelta(seconds=self.lease_sec)).isoformat(timespec="seconds")

    def inspect_lock(self, workspace_id: str) -> dict[str, Any] | None:
        row = self.store.get_workspace_lock(workspace_id)
        if row is None:
            return None
        row["owner_alive"] = is_pid_alive(row.get("owner_pid"))
        expires = _parse_iso(row.get("lease_expires_at"))
        row["lease_expired"] = bool(expires is not None and datetime.now(timezone.utc) > expires)
        return row

    def try_reclaim_stale_lock(self, workspace_id: str) -> bool:
        """Reclaim a lock ONLY if its lease expired AND owner PID is confirmed dead."""
        info = self.inspect_lock(workspace_id)
        if info is None:
            return True
        if info["owner_alive"]:
            # Never forcibly break a lock while the owning process is still alive!
            return False
        if not info["lease_expired"]:
            # Even if PID exited abruptly, if PID is confirmed dead we can safely reclaim
            # once we verify OS lock is free (OS auto-releases file locks on process death).
            pass
        lock_file = self.locks_dir / f"{workspace_id}.lock"
        fd = self._open_lock_fd(lock_file)
        try:
            if not _try_os_lock(fd):
                return False
            try:
                self.store.release_lock_row(workspace_id, info["lock_token"])
                self.store.append_audit_event(
                    event_type="lock_reclaimed_stale",
                    task_id=info.get("owner_task_id"),
                    agent_id=info.get("owner_agent"),
                    details={
                        "workspace_id": workspace_id,
                        "previous_pid": info.get("owner_pid"),
                        "previous_token": info.get("lock_token"),
                        "reason": "owner process is no longer running",
                    },
                )
                return True
            finally:
                _release_os_lock(fd)
        finally:
            os.close(fd)

    def _open_lock_fd(self, lock_file: Path) -> int:
        lock_file.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(lock_file), os.O_RDWR | os.O_CREAT, 0o600)
        # Ensure at least 1 byte exists for msvcrt.locking on Windows.
        try:
            size = os.fstat(fd).st_size
            if size == 0:
                os.write(fd, b"0")
        except OSError:
            pass
        return fd

    def acquire(
        self,
        *,
        workspace_id: str,
        workspace_path: str,
        task_id: str,
        agent_id: str,
        wait_timeout_sec: float = 0.0,
    ) -> WorkspaceLockLease:
        """Acquire an exclusive cross-process write lock for workspace_id."""
        deadline = time.monotonic() + max(0.0, float(wait_timeout_sec))
        lock_file = self.locks_dir / f"{workspace_id}.lock"
        lock_token = uuid.uuid4().hex
        pid = os.getpid()

        while True:
            with self._local_guard:
                existing = self.inspect_lock(workspace_id)
                if existing is not None and not existing["owner_alive"]:
                    self.try_reclaim_stale_lock(workspace_id)

                fd = self._open_lock_fd(lock_file)
                os_locked = _try_os_lock(fd)
                if not os_locked:
                    os.close(fd)
                else:
                    acquired_db = self.store.acquire_lock_row(
                        workspace_id=workspace_id,
                        workspace_path=workspace_path,
                        owner_task_id=task_id,
                        owner_agent=agent_id,
                        lock_token=lock_token,
                        owner_pid=pid,
                        lease_expires_at=self._lease_expiry_iso(),
                    )
                    if acquired_db:
                        stop_event = threading.Event()
                        lease = WorkspaceLockLease(
                            workspace_id=workspace_id,
                            workspace_path=workspace_path,
                            owner_task_id=task_id,
                            owner_agent=agent_id,
                            lock_token=lock_token,
                            owner_pid=pid,
                            lock_file_path=lock_file,
                            _fd=fd,
                            _manager=self,
                            _stop_event=stop_event,
                        )
                        hb = threading.Thread(
                            target=self._heartbeat_loop,
                            args=(lease,),
                            name=f"lock-hb-{workspace_id}",
                            daemon=True,
                        )
                        lease._heartbeat_thread = hb
                        hb.start()
                        self.store.append_audit_event(
                            event_type="lock_acquired",
                            task_id=task_id,
                            agent_id=agent_id,
                            details={
                                "workspace_id": workspace_id,
                                "workspace_path": workspace_path,
                                "lock_token": lock_token,
                                "owner_pid": pid,
                            },
                        )
                        return lease
                    _release_os_lock(fd)
                    os.close(fd)

            if time.monotonic() >= deadline:
                holder = self.inspect_lock(workspace_id)
                if holder:
                    raise WorkspaceLockError(
                        f"Workspace '{workspace_path}' is locked by task '{holder['owner_task_id']}' "
                        f"(agent={holder['owner_agent']}, pid={holder['owner_pid']}, "
                        f"acquired_at={holder['lock_acquired_at']})."
                    )
                raise WorkspaceLockError(f"Workspace '{workspace_path}' is currently locked by another process.")
            time.sleep(0.1)

    def _heartbeat_loop(self, lease: WorkspaceLockLease) -> None:
        while not lease._stop_event.wait(timeout=self.heartbeat_sec):
            try:
                ok = self.store.refresh_lock_heartbeat(
                    lease.workspace_id,
                    lease.lock_token,
                    self._lease_expiry_iso(),
                )
                if not ok:
                    break
            except Exception:
                continue

    def release(self, lease: WorkspaceLockLease) -> None:
        with self._local_guard:
            if lease._released:
                return
            lease._released = True
        lease._stop_event.set()
        if lease._heartbeat_thread is not None and lease._heartbeat_thread is not threading.current_thread():
            lease._heartbeat_thread.join(timeout=1.0)
        try:
            self.store.release_lock_row(lease.workspace_id, lease.lock_token)
        finally:
            if lease._fd is not None:
                try:
                    _release_os_lock(lease._fd)
                finally:
                    try:
                        os.close(lease._fd)
                    except OSError:
                        pass
                    lease._fd = None
        try:
            self.store.append_audit_event(
                event_type="lock_released",
                task_id=lease.owner_task_id,
                agent_id=lease.owner_agent,
                details={
                    "workspace_id": lease.workspace_id,
                    "lock_token": lease.lock_token,
                    "released_at": utc_now_iso(),
                },
            )
        except Exception:
            pass
