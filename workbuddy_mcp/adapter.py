"""Official WorkBuddy / CodeBuddy CLI (`codebuddy`) subprocess adapter implementing AgentAdapter.

Zero credential extraction: relies strictly on the official local `codebuddy` CLI, which
automatically synchronizes with the user's logged-in WorkBuddy Desktop account.
"""

from __future__ import annotations

from collections import deque
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from typing import Any

from antigravity_mcp.client import _terminate_process_tree
from bridge_core.models import AgentAdapter, AgentId, TaskMode, TaskRequest, TaskStatus
from bridge_core.permission_manager import redact_secrets


_WORKBUDDY_MODELS = [
    {"id": "default", "display_name": "WorkBuddy Default"},
]


def find_workbuddy_exe(explicit: str | None = None) -> str:
    """Locate the local official CodeBuddy / WorkBuddy CLI binary."""
    candidates: list[str] = []
    for raw in (explicit, os.environ.get("WORKBUDDY_BIN"), os.environ.get("CODEBUDDY_BIN")):
        if raw and raw.strip():
            candidates.append(os.path.expanduser(raw.strip()))

    names = (
        ("codebuddy.cmd", "codebuddy.exe", "codebuddy", "workbuddy.cmd", "workbuddy.exe", "workbuddy")
        if sys.platform == "win32"
        else ("codebuddy", "workbuddy")
    )
    for name in names:
        hit = shutil.which(name)
        if hit:
            candidates.append(hit)

    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA", "")
        if appdata:
            candidates.append(str(Path(appdata) / "npm" / "codebuddy.cmd"))
            candidates.append(str(Path(appdata) / "npm" / "workbuddy.cmd"))
    else:
        candidates.append(str(Path.home() / ".local" / "bin" / "codebuddy"))
        candidates.append("/usr/local/bin/codebuddy")

    seen: set[str] = set()
    for path in candidates:
        norm = os.path.normcase(os.path.abspath(path))
        if norm in seen:
            continue
        seen.add(norm)
        if os.path.isfile(path):
            return os.path.abspath(path)

    raise FileNotFoundError(
        "CodeBuddy CLI (`codebuddy`) not found. Install via `npm install -g @tencent-ai/codebuddy-code` "
        "or set [agents].workbuddy_bin in bridge.toml (syncs automatically with WorkBuddy Desktop login)."
    )


class WorkBuddyAdapter(AgentAdapter):
    """Drives the local official CodeBuddy CLI (`codebuddy`) for WorkBuddy collaboration."""

    agent_id = AgentId.WORKBUDDY.value
    handle = "workbuddy"
    display_name = "WorkBuddy"
    adapter_type = "workbuddy_cli"
    agent_kind = "cli"
    can_write_workspace = True

    def __init__(
        self,
        *,
        explicit_exe: str | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._explicit_exe = explicit_exe
        self._resolved_exe: str | None = None
        self._logger = logger
        self._lock = threading.Lock()
        self._active_procs: dict[str, subprocess.Popen[str]] = {}
        self._task_states: dict[str, dict[str, Any]] = {}

    @property
    def workbuddy_exe(self) -> str:
        if not self._resolved_exe or not os.path.isfile(self._resolved_exe):
            self._resolved_exe = find_workbuddy_exe(self._explicit_exe)
        return self._resolved_exe

    def health_check(self) -> dict[str, Any]:
        report: dict[str, Any] = {
            "agent_id": self.agent_id,
            "display_name": self.display_name,
            "adapter_type": self.adapter_type,
            "ok": False,
            "binary_path": None,
            "version": None,
            "errors": [],
        }
        try:
            exe = self.workbuddy_exe
            report["binary_path"] = exe
            proc = subprocess.run(
                [exe, "--version"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=12.0,
                check=False,
            )
            ver = (proc.stdout or proc.stderr or "").strip().splitlines()
            if proc.returncode == 0 and ver:
                report["version"] = ver[0].strip()
                report["ok"] = True
            else:
                report["errors"].append(redact_secrets((proc.stderr or proc.stdout or "version check failed").strip()))
        except Exception as exc:
            report["errors"].append(redact_secrets(str(exc)))
        return report

    def list_models(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "models": list(_WORKBUDDY_MODELS),
            "supported_reasoning_efforts": ["low", "medium", "high"],
        }

    def build_command(self, task: TaskRequest) -> list[str]:
        perm_mode = "plan" if task.mode == TaskMode.READ_ONLY.value else "acceptEdits"
        cmd = [
            self.workbuddy_exe,
            "-p",
            "--output-format",
            "stream-json",
            "--permission-mode",
            perm_mode,
        ]
        if task.model and task.model.strip() and task.model.strip().lower() != "default":
            cmd.extend(["--model", task.model.strip()])
        return cmd

    def _set_task_state(self, task_id: str, **fields: Any) -> None:
        with self._lock:
            entry = self._task_states.setdefault(task_id, {"task_id": task_id})
            entry.update(fields)

    def start_task(self, task: TaskRequest) -> dict[str, Any]:
        cmd = self.build_command(task)
        self._set_task_state(task.task_id, status=TaskStatus.RUNNING.value, progress_note="starting WorkBuddy CLI")
        if task.progress_cb:
            task.progress_cb("starting WorkBuddy CLI")
        if self._logger:
            self._logger.info("Starting WorkBuddy task=%s mode=%s cwd=%s", task.task_id, task.mode, task.workspace)

        env = os.environ.copy()
        env.setdefault("NO_COLOR", "1")
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        proc = subprocess.Popen(
            cmd,
            cwd=task.workspace,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            creationflags=creationflags,
        )
        with self._lock:
            self._active_procs[task.task_id] = proc
            self._task_states[task.task_id]["pid"] = proc.pid
        if task.pid_cb:
            task.pid_cb(proc.pid)

        if proc.stdin is not None:
            try:
                proc.stdin.write(task.prompt)
                proc.stdin.close()
            except OSError:
                pass

        stderr_tail: deque[str] = deque(maxlen=40)

        def _drain_stderr() -> None:
            if proc.stderr is None:
                return
            for ln in proc.stderr:
                cleaned = redact_secrets(ln.rstrip())
                if cleaned:
                    stderr_tail.append(cleaned)

        stderr_thread = threading.Thread(target=_drain_stderr, daemon=True)
        stderr_thread.start()

        deadline = time.monotonic() + max(10.0, float(task.timeout_sec))
        timed_out = False
        session_id: str | None = task.session_id
        model_used: str | None = task.model
        text_chunks: list[str] = []
        result_text: str | None = None
        is_error_result = False
        error_msg: str | None = None

        def _watchdog() -> None:
            nonlocal timed_out
            while proc.poll() is None:
                if time.monotonic() >= deadline:
                    timed_out = True
                    _terminate_process_tree(proc)
                    return
                time.sleep(0.25)

        wd = threading.Thread(target=_watchdog, daemon=True)
        wd.start()

        try:
            assert proc.stdout is not None
            for raw_line in proc.stdout:
                line = raw_line.strip()
                if not line:
                    continue
                deadline = max(deadline, time.monotonic() + min(120.0, max(30.0, float(task.timeout_sec) * 0.5)))
                parsed: Any = None
                try:
                    parsed = json.loads(line)
                except ValueError:
                    text_chunks.append(redact_secrets(line))
                    continue
                if not isinstance(parsed, dict):
                    continue

                etype = str(parsed.get("type") or "")
                if parsed.get("session_id"):
                    session_id = str(parsed["session_id"])
                if parsed.get("model"):
                    model_used = str(parsed["model"])
                if etype == "assistant":
                    msg = parsed.get("message")
                    if isinstance(msg, dict):
                        if msg.get("model"):
                            model_used = str(msg["model"])
                        content = msg.get("content")
                        if isinstance(content, str) and content.strip():
                            text_chunks.append(redact_secrets(content))
                        elif isinstance(content, list):
                            for blk in content:
                                if isinstance(blk, dict) and blk.get("type") == "text" and isinstance(blk.get("text"), str):
                                    text_chunks.append(redact_secrets(blk["text"]))
                elif etype == "result":
                    if isinstance(parsed.get("result"), str) and parsed["result"].strip():
                        result_text = redact_secrets(parsed["result"].strip())
                    if parsed.get("is_error"):
                        is_error_result = True
                        error_msg = result_text or "WorkBuddy CLI returned an error result."
                elif isinstance(parsed.get("text"), str) and parsed["text"].strip():
                    text_chunks.append(redact_secrets(parsed["text"].strip()))

            exit_code = proc.wait(timeout=10.0)
            stderr_thread.join(timeout=2.0)
        finally:
            with self._lock:
                self._active_procs.pop(task.task_id, None)

        cancelled = self._task_states.get(task.task_id, {}).get("cancelled", False)
        final_text = result_text if result_text is not None else "\n".join(c for c in text_chunks if c).strip()

        if cancelled:
            status = TaskStatus.CANCELLED.value
            error_msg = "Task was cancelled."
        elif timed_out:
            status = TaskStatus.FAILED.value
            error_msg = f"WorkBuddy task timed out after {int(task.timeout_sec)}s."
        elif exit_code != 0 or is_error_result:
            status = TaskStatus.FAILED.value
            if not error_msg:
                tail = " | ".join(list(stderr_tail)[-5:])
                error_msg = tail or final_text or f"WorkBuddy exited with code {exit_code}."
        else:
            status = TaskStatus.COMPLETED.value

        payload = {
            "status": status,
            "text": final_text,
            "model": model_used or "default",
            "reasoning_effort": task.reasoning_effort,
            "session_id": session_id,
            "conversation_id": session_id,
            "exit_code": exit_code,
            "error": error_msg,
        }
        self._set_task_state(task.task_id, status=status, error=error_msg)
        return payload

    def get_task_status(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            state = dict(self._task_states.get(task_id) or {"task_id": task_id, "status": "unknown"})
            state["active"] = task_id in self._active_procs
            return state

    def cancel_task(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            self._task_states.setdefault(task_id, {"task_id": task_id})["cancelled"] = True
            proc = self._active_procs.get(task_id)
        if proc is not None:
            _terminate_process_tree(proc)
        self._set_task_state(task_id, status=TaskStatus.CANCELLED.value)
        return {"task_id": task_id, "status": TaskStatus.CANCELLED.value}
