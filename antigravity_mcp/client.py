"""Official Antigravity CLI (`agy`) subprocess adapter implementing AgentAdapter."""

from __future__ import annotations

from collections import deque
import logging
import os
import subprocess
import sys
import threading
import time
from typing import Any

from antigravity_mcp.discovery import (
    find_antigravity_exe,
    get_antigravity_usage,
    get_antigravity_version,
    list_antigravity_models,
)
from antigravity_mcp.models import VALID_EFFORTS
from antigravity_mcp.session_manager import AntigravitySessionManager
from antigravity_mcp.stream_parser import format_progress_note, parse_stream_line
from bridge_core.models import AgentAdapter, AgentId, TaskMode, TaskRequest, TaskStatus
from bridge_core.permission_manager import redact_secrets


def _terminate_process_tree(proc: subprocess.Popen[Any]) -> None:
    """Terminate a child process and any spawned grandchildren cleanly on Windows/POSIX."""
    if proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=3.0)
        return
    except (OSError, subprocess.SubprocessError):
        pass

    if sys.platform == "win32":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=5.0,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            pass

    if proc.poll() is None:
        try:
            proc.kill()
            proc.wait(timeout=2.0)
        except (OSError, subprocess.SubprocessError):
            pass


class AntigravityAdapter(AgentAdapter):
    """Drives the local Antigravity CLI (`agy`) using real verified `stream-json` flags."""

    agent_id = AgentId.ANTIGRAVITY.value
    display_name = "Antigravity"
    adapter_type = "antigravity_cli"

    def __init__(
        self,
        *,
        explicit_exe: str | None = None,
        use_sandbox: bool = False,
        logger: logging.Logger | None = None,
    ) -> None:
        self._explicit_exe = explicit_exe
        self._resolved_exe: str | None = None
        self._use_sandbox = use_sandbox
        self._logger = logger
        self.sessions = AntigravitySessionManager()
        self._lock = threading.Lock()
        self._active_procs: dict[str, subprocess.Popen[str]] = {}
        self._task_states: dict[str, dict[str, Any]] = {}
        self._models_cache: tuple[float, dict[str, Any]] | None = None
        self._quota_cache: tuple[float, dict[str, Any]] | None = None

    @property
    def agy_exe(self) -> str:
        if not self._resolved_exe or not os.path.isfile(self._resolved_exe):
            self._resolved_exe = find_antigravity_exe(self._explicit_exe)
        return self._resolved_exe

    def health_check(self) -> dict[str, Any]:
        report: dict[str, Any] = {
            "agent_id": self.agent_id,
            "display_name": self.display_name,
            "adapter_type": self.adapter_type,
            "ok": False,
            "binary_path": None,
            "version": None,
            "protocol": "agy --output-format stream-json",
            "sandbox_enabled": self._use_sandbox,
        }
        try:
            exe = self.agy_exe
            report["binary_path"] = exe
            ver = get_antigravity_version(exe)
            report["version"] = ver
            report["ok"] = bool(ver)
            if not ver:
                report["error"] = "Antigravity CLI did not return a version string."
        except Exception as exc:
            report["error"] = str(exc)
        return report

    def list_models(self, *, force: bool = False) -> dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            cached = self._models_cache
        if not force and cached is not None and (now - cached[0]) < 120.0:
            return dict(cached[1])
        exe = self.agy_exe
        models = list_antigravity_models(exe)
        payload = {
            "agent_id": self.agent_id,
            "binary_path": exe,
            "version": get_antigravity_version(exe),
            "supported_reasoning_efforts": ["low", "medium", "high", "xhigh", "max"],
            "models": models,
        }
        with self._lock:
            self._models_cache = (time.monotonic(), payload)
        return dict(payload)

    def get_quota(self, *, force: bool = False) -> dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            cached = self._quota_cache
        if not force and cached is not None and (now - cached[0]) < 60.0:
            return dict(cached[1])
        try:
            exe = self.agy_exe
            payload = get_antigravity_usage(exe)
        except Exception as exc:
            payload = {
                "available": False,
                "reason": str(exc),
                "groups": [],
                "fetched_at": int(time.time()),
            }
        with self._lock:
            if payload.get("available") or self._quota_cache is None:
                self._quota_cache = (time.monotonic(), payload)
        return dict(payload)

    def build_command(self, task: TaskRequest) -> list[str]:
        """Construct verified `agy` CLI command arguments (never uses --dangerously-skip-permissions)."""
        exe = self.agy_exe
        mode_flag = "plan" if task.mode == TaskMode.READ_ONLY.value else "accept-edits"
        cmd: list[str] = [
            exe,
            "--output-format",
            "stream-json",
            "--mode",
            mode_flag,
        ]
        if self._use_sandbox:
            cmd.append("--sandbox")
        if task.model:
            cmd.extend(["--model", task.model])
        if task.reasoning_effort:
            effort = task.reasoning_effort.strip().lower()
            if effort not in VALID_EFFORTS:
                raise ValueError(
                    f"Unsupported Antigravity reasoning effort '{task.reasoning_effort}'. "
                    f"Supported: {sorted(VALID_EFFORTS)}"
                )
            cmd.extend(["--effort", effort])
        if task.session_id:
            self.sessions.validate_resume(task.session_id, task.workspace)
            cmd.extend(["--conversation", task.session_id])
        timeout_int = max(10, int(task.timeout_sec))
        cmd.extend(["--print-timeout", f"{timeout_int}s"])
        # Verified: `--print` requires value attached via `--print=<prompt>` so subsequent flags aren't swallowed.
        cmd.append(f"--print={task.prompt}")
        return cmd

    def _build_env(self, task: TaskRequest) -> dict[str, str]:
        env = dict(os.environ)
        # Propagate delegation depth so a child Antigravity agent cannot recursively delegate.
        env["BRIDGE_DELEGATION_DEPTH"] = str(task.delegation_depth)
        env["BRIDGE_PARENT_TASK_ID"] = task.task_id
        env["BRIDGE_EXECUTOR_AGENT"] = self.agent_id
        return env

    def start_task(self, task: TaskRequest) -> dict[str, Any]:
        if not os.path.isdir(task.workspace):
            raise ValueError(f"Workspace directory does not exist: {task.workspace}")

        cmd = self.build_command(task)
        env = self._build_env(task)
        t0 = time.monotonic()

        state: dict[str, Any] = {
            "task_id": task.task_id,
            "agent": self.agent_id,
            "status": TaskStatus.RUNNING.value,
            "model": task.model,
            "reasoning_effort": task.reasoning_effort,
            "conversation_id": task.session_id,
            "session_id": task.session_id,
            "thread_id": None,
            "progress_note": "starting agy cli",
            "cancelled": False,
        }
        with self._lock:
            self._task_states[task.task_id] = state

        if self._logger:
            self._logger.info(
                "Starting Antigravity task=%s workspace=%s mode=%s model=%s",
                task.task_id,
                task.workspace,
                task.mode,
                task.model or "default",
            )

        proc = subprocess.Popen(
            cmd,
            cwd=task.workspace,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        with self._lock:
            self._active_procs[task.task_id] = proc
            state["pid"] = proc.pid

        if task.pid_cb is not None:
            try:
                task.pid_cb(proc.pid)
            except Exception:
                pass

        stderr_tail: deque[str] = deque(maxlen=60)

        def _drain_stderr() -> None:
            assert proc.stderr is not None
            with proc.stderr:
                for ln in proc.stderr:
                    cleaned = redact_secrets(ln.rstrip())
                    stderr_tail.append(cleaned)
                    if self._logger and cleaned:
                        self._logger.info("[agy stderr task=%s] %s", task.task_id, cleaned[:300])

        stderr_thread = threading.Thread(target=_drain_stderr, daemon=True)
        stderr_thread.start()

        timed_out = threading.Event()

        def _watchdog() -> None:
            timed_out.set()
            _terminate_process_tree(proc)

        timer = threading.Timer(max(10.0, float(task.timeout_sec)) + 5.0, _watchdog)
        timer.daemon = True
        timer.start()

        conversation_id: str | None = task.session_id
        delta_chunks: list[str] = []
        final_response: str | None = None
        result_status: str | None = None
        token_usage: dict[str, int] | None = None

        try:
            assert proc.stdout is not None
            with proc.stdout:
                for raw_line in proc.stdout:
                    event = parse_stream_line(raw_line)
                    if event is None:
                        continue
                    if event.conversation_id:
                        conversation_id = event.conversation_id
                        with self._lock:
                            state["conversation_id"] = conversation_id
                            state["session_id"] = conversation_id
                    if event.usage:
                        token_usage = event.usage
                    if event.event_type == "step_update" and event.step_type == "agent_response" and event.text_delta:
                        delta_chunks.append(event.text_delta)
                    if event.event_type == "result":
                        result_status = event.status
                        if event.response is not None:
                            final_response = event.response
                    note = format_progress_note(event)
                    if note:
                        with self._lock:
                            state["progress_note"] = note
                        if task.progress_cb is not None:
                            try:
                                task.progress_cb(note)
                            except Exception:
                                pass

            exit_code = proc.wait(timeout=5.0)
        finally:
            timer.cancel()
            _terminate_process_tree(proc)
            stderr_thread.join(timeout=1.0)
            with self._lock:
                self._active_procs.pop(task.task_id, None)

        duration_ms = int((time.monotonic() - t0) * 1000)
        with self._lock:
            was_cancelled = bool(state.get("cancelled"))

        if conversation_id:
            self.sessions.record_session(
                conversation_id=conversation_id,
                workspace_path=task.workspace,
                mode=task.mode,
                model=task.model,
                reasoning_effort=task.reasoning_effort,
            )

        if was_cancelled:
            with self._lock:
                state["status"] = TaskStatus.CANCELLED.value
            return {
                "status": TaskStatus.CANCELLED.value,
                "agent": self.agent_id,
                "model": task.model,
                "reasoning_effort": task.reasoning_effort,
                "session_id": conversation_id,
                "thread_id": None,
                "conversation_id": conversation_id,
                "duration_ms": duration_ms,
                "token_usage": token_usage,
                "text": "",
                "error": "Antigravity task was cancelled.",
            }

        if timed_out.is_set():
            err_msg = f"Antigravity CLI timed out after {task.timeout_sec:.0f}s."
            with self._lock:
                state["status"] = TaskStatus.FAILED.value
            raise RuntimeError(err_msg)

        text = (final_response if final_response is not None else "".join(delta_chunks)).strip()
        ok_status = (result_status or "").upper() in {"", "SUCCESS", "COMPLETED", "OK"}
        if exit_code != 0 or not ok_status:
            tail = "\n".join(stderr_tail)
            err = f"Antigravity CLI failed (exit_code={exit_code}, status={result_status})."
            if tail:
                err += f"\nstderr:\n{tail}"
            with self._lock:
                state["status"] = TaskStatus.FAILED.value
            raise RuntimeError(err)

        with self._lock:
            state["status"] = TaskStatus.COMPLETED.value

        return {
            "status": TaskStatus.COMPLETED.value,
            "agent": self.agent_id,
            "model": task.model,
            "reasoning_effort": task.reasoning_effort,
            "session_id": conversation_id,
            "thread_id": None,
            "conversation_id": conversation_id,
            "cwd": task.workspace,
            "mode": task.mode,
            "duration_ms": duration_ms,
            "token_usage": token_usage,
            "text": text,
        }

    def get_task_status(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            state = self._task_states.get(task_id)
            if state is None:
                raise ValueError(f"Unknown Antigravity task_id: {task_id}")
            return dict(state)

    def cancel_task(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            state = self._task_states.get(task_id)
            proc = self._active_procs.get(task_id)
            if state is not None:
                state["cancelled"] = True
                if state["status"] == TaskStatus.RUNNING.value:
                    state["status"] = TaskStatus.CANCELLING.value
        if proc is not None:
            _terminate_process_tree(proc)
        with self._lock:
            if state is not None:
                state["status"] = TaskStatus.CANCELLED.value
                return dict(state)
        return {"task_id": task_id, "status": TaskStatus.CANCELLED.value}
