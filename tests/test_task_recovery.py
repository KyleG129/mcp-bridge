"""Tests for crash/restart recovery and Git delta audit isolation (T13, T14)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

MCP_DIR = Path(__file__).resolve().parents[1]
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

from bridge_core.audit import GitAuditor
from bridge_core.config import load_bridge_config
from bridge_core.coordinator import BridgeCoordinator
from bridge_core.models import AgentAdapter, TaskRequest, TaskStatus
from bridge_core.state_store import BridgeStateStore, workspace_id_for_path
from bridge_core.workspace_guard import WorkspaceGuard


class _DummyAdapter(AgentAdapter):
    def __init__(self, agent_id: str) -> None:
        self.agent_id = agent_id
        self.display_name = agent_id.title()
        self.adapter_type = "mock"

    def health_check(self):
        return {"agent_id": self.agent_id, "ok": True, "binary_path": "mock", "version": "1.0"}

    def list_models(self):
        return {"agent_id": self.agent_id, "models": []}

    def start_task(self, task: TaskRequest):
        return {"status": "completed", "text": "ok"}

    def get_task_status(self, task_id: str):
        return {"task_id": task_id, "status": "completed"}

    def cancel_task(self, task_id: str):
        return {"task_id": task_id, "status": "cancelled"}


class TestTaskRecoveryAndGitAudit(unittest.TestCase):
    def test_restart_recovery_marks_dead_tasks_interrupted_and_keeps_live_tasks(self) -> None:
        """T13: Crashed/restarted service never misreports unfinished tasks as completed."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws = base / "ws"
            ws.mkdir()
            cfg = load_bridge_config(data_dir=base / "data", create_default=True)
            cfg.allowed_workspaces = [str(ws)]

            store = BridgeStateStore(cfg.db_path)
            ws_id = workspace_id_for_path(str(ws))

            # Dead-PID running task + lock
            store.create_task(
                task_id="tsk_crashed",
                parent_task_id=None,
                leader_agent="antigravity",
                executor_agent="codex",
                delegation_depth=1,
                workspace_id=ws_id,
                workspace_path=str(ws),
                prompt="in flight",
                mode="workspace-write",
            )
            store.update_task("tsk_crashed", status=TaskStatus.RUNNING.value, pid=999999)
            past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(timespec="seconds")
            store.acquire_lock_row(
                workspace_id=ws_id,
                workspace_path=str(ws),
                owner_task_id="tsk_crashed",
                owner_agent="codex",
                lock_token="tok_dead",
                owner_pid=999999,
                lease_expires_at=past,
            )

            # Live-PID running task (current test process PID)
            store.create_task(
                task_id="tsk_live",
                parent_task_id=None,
                leader_agent="codex",
                executor_agent="antigravity",
                delegation_depth=1,
                workspace_id="ws_other",
                workspace_path=str(ws),
                prompt="still alive",
                mode="read-only",
            )
            store.update_task("tsk_live", status=TaskStatus.RUNNING.value, pid=os.getpid())

            # Starting a new coordinator triggers recover_on_startup()
            coord = BridgeCoordinator(
                config=cfg,
                adapters={"codex": _DummyAdapter("codex"), "antigravity": _DummyAdapter("antigravity")},
            )
            try:
                crashed = coord.get_task_status("tsk_crashed")
                self.assertEqual(crashed["status"], TaskStatus.INTERRUPTED.value)
                self.assertIsNotNone(crashed["error_message"])
                self.assertIsNone(coord.store.get_workspace_lock(ws_id))

                live = coord.get_task_status("tsk_live")
                self.assertEqual(live["status"], TaskStatus.RUNNING.value)
            finally:
                coord.shutdown()

    def test_git_audit_excludes_untouched_preexisting_dirty_files(self) -> None:
        """T14: Git audit isolates this task's edits and does not blame untouched pre-existing dirty files."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()

            def git(*args: str) -> None:
                subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)

            git("init")
            git("config", "core.autocrlf", "false")
            git("config", "commit.gpgsign", "false")
            git("config", "user.email", "test@example.com")
            git("config", "user.name", "Bridge Test")

            (repo / "user_dirty.py").write_text("x = 1\n", encoding="utf-8")
            (repo / "app.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
            git("add", ".")
            git("commit", "-m", "init")

            # Pre-existing uncommitted user edit BEFORE task starts
            (repo / "user_dirty.py").write_text("x = 999  # user edit\n", encoding="utf-8")

            auditor = GitAuditor(WorkspaceGuard([str(repo)]))
            before = auditor.capture_before(str(repo))
            self.assertIn("user_dirty.py", before.pre_existing_dirty)

            # Agent modifies app.py and adds helper.py
            (repo / "app.py").write_text("def add(a, b):\n    return a + b + 0\n", encoding="utf-8")
            (repo / "helper.py").write_text("VALUE = 42\n", encoding="utf-8")

            after = auditor.capture_after(str(repo), before)
            self.assertTrue(after["is_git_repo"])
            changed_paths = {item["path"] for item in after["changed_files"]}
            self.assertEqual(changed_paths, {"app.py", "helper.py"})
            self.assertNotIn("user_dirty.py", changed_paths)
            self.assertIn("helper.py", after["added_files"])
            self.assertIn("app.py", after["modified_files"])
            self.assertIn("VALUE = 42", after["diff_text"])
            self.assertEqual(after["out_of_workspace_files"], [])


if __name__ == "__main__":
    unittest.main()
