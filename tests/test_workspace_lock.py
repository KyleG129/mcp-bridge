"""Tests for cross-process WorkspaceLockManager (T10, T11, T12)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

MCP_DIR = Path(__file__).resolve().parents[1]
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

from bridge_core.state_store import BridgeStateStore, workspace_id_for_path
from bridge_core.workspace_lock import WorkspaceLockError, WorkspaceLockManager


class TestWorkspaceLock(unittest.TestCase):
    def test_cross_process_lock_blocks_second_writer_until_released(self) -> None:
        """T10: Same workspace cannot be written concurrently across two separate OS processes."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws = base / "ws_a"
            ws.mkdir()
            db_path = base / "bridge.db"
            locks_dir = base / "locks"
            store = BridgeStateStore(db_path)
            mgr = WorkspaceLockManager(store, locks_dir, lease_sec=30.0, heartbeat_sec=5.0)
            ws_id = workspace_id_for_path(str(ws))

            # Spawn a real child Python process holding the workspace lock.
            holder_code = (
                "import sys, time; "
                f"sys.path.insert(0, {str(MCP_DIR)!r}); "
                "from pathlib import Path; "
                "from bridge_core.state_store import BridgeStateStore; "
                "from bridge_core.workspace_lock import WorkspaceLockManager; "
                f"store = BridgeStateStore(Path({str(db_path)!r})); "
                f"mgr = WorkspaceLockManager(store, Path({str(locks_dir)!r}), lease_sec=30.0, heartbeat_sec=5.0); "
                f"lease = mgr.acquire(workspace_id={ws_id!r}, workspace_path={str(ws)!r}, task_id='tsk_child', agent_id='codex'); "
                "print('LOCKED', flush=True); "
                "sys.stdin.readline(); "
                "lease.release(); "
                "print('RELEASED', flush=True)"
            )
            proc = subprocess.Popen(
                [sys.executable, "-c", holder_code],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                assert proc.stdout is not None and proc.stdin is not None
                ready = proc.stdout.readline().strip()
                self.assertEqual(ready, "LOCKED")

                # Parent process must be rejected immediately when wait_timeout_sec=0
                with self.assertRaises(WorkspaceLockError):
                    mgr.acquire(
                        workspace_id=ws_id,
                        workspace_path=str(ws),
                        task_id="tsk_parent",
                        agent_id="antigravity",
                        wait_timeout_sec=0.0,
                    )

                # Even reclaiming stale lock must refuse while child PID is still alive!
                self.assertFalse(mgr.try_reclaim_stale_lock(ws_id))

                # Tell child to release cleanly
                proc.stdin.write("go\n")
                proc.stdin.flush()
                self.assertEqual(proc.stdout.readline().strip(), "RELEASED")
                proc.wait(timeout=5.0)

                # Now parent can acquire cleanly
                with mgr.acquire(
                    workspace_id=ws_id,
                    workspace_path=str(ws),
                    task_id="tsk_parent",
                    agent_id="antigravity",
                    wait_timeout_sec=1.0,
                ) as lease:
                    self.assertEqual(lease.owner_task_id, "tsk_parent")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=2.0)

    def test_different_workspaces_can_lock_in_parallel(self) -> None:
        """T11: Two distinct workspaces can hold write locks concurrently."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws1 = base / "ws_1"
            ws2 = base / "ws_2"
            ws1.mkdir()
            ws2.mkdir()
            store = BridgeStateStore(base / "bridge.db")
            mgr = WorkspaceLockManager(store, base / "locks")

            with (
                mgr.acquire(
                    workspace_id=workspace_id_for_path(str(ws1)),
                    workspace_path=str(ws1),
                    task_id="tsk_1",
                    agent_id="codex",
                ) as lease1,
                mgr.acquire(
                    workspace_id=workspace_id_for_path(str(ws2)),
                    workspace_path=str(ws2),
                    task_id="tsk_2",
                    agent_id="antigravity",
                ) as lease2,
            ):
                self.assertNotEqual(lease1.workspace_id, lease2.workspace_id)
                self.assertEqual(len(store.list_workspace_locks()), 2)

            self.assertEqual(len(store.list_workspace_locks()), 0)

    def test_dead_pid_stale_lock_is_reclaimed(self) -> None:
        """Stale lock left by a crashed dead PID is safely reclaimed on next acquire."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws = base / "ws_stale"
            ws.mkdir()
            store = BridgeStateStore(base / "bridge.db")
            mgr = WorkspaceLockManager(store, base / "locks")
            ws_id = workspace_id_for_path(str(ws))

            # Insert a fake lock row owned by a non-existent dead PID with expired lease.
            past = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat(timespec="seconds")
            store.acquire_lock_row(
                workspace_id=ws_id,
                workspace_path=str(ws),
                owner_task_id="tsk_dead",
                owner_agent="codex",
                lock_token="dead_token",
                owner_pid=999999,
                lease_expires_at=past,
            )

            with mgr.acquire(
                workspace_id=ws_id,
                workspace_path=str(ws),
                task_id="tsk_new",
                agent_id="antigravity",
            ) as lease:
                self.assertEqual(lease.owner_task_id, "tsk_new")

            events = store.list_audit_events(event_type="lock_reclaimed_stale")
            self.assertEqual(len(events), 1)


if __name__ == "__main__":
    unittest.main()
