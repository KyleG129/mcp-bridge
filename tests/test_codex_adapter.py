"""Tests for CodexAdapter approval protocol routing, thread affinity, and WindowsApps fallback."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

MCP_DIR = Path(__file__).resolve().parents[1]
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

from bridge_core.approval_manager import ApprovalManager
from bridge_core.models import ApprovalStatus, SecurityConfig, TaskRequest
from bridge_core.permission_manager import PermissionManager
from bridge_core.state_store import BridgeStateStore
from bridge_core.workspace_guard import WorkspaceGuard
from codex_mcp.adapter import CodexAdapter
from codex_mcp.client import CodexAppServerClient


class TestCodexAdapter(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.ws = self.base / "ws"
        self.ws.mkdir()
        self.store = BridgeStateStore(self.base / "bridge.db")
        self.guard = WorkspaceGuard([str(self.ws)])
        self.pm = PermissionManager(SecurityConfig(), self.guard)
        self.am = ApprovalManager(self.store, default_timeout_sec=5.0)
        self.client = mock.MagicMock(spec=CodexAppServerClient)
        self.client._state_lock = mock.MagicMock()
        self.client._threads = {}
        self.client._proc = None
        self.adapter = CodexAdapter(
            self.client,
            permission_manager=self.pm,
            approval_manager=self.am,
            store=self.store,
            approval_policy="on-request",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_codex_server_request_approval_protocol(self) -> None:
        """Approval handler auto-allows safe pytest, auto-denies git push, and waits for user on unknown cmd."""
        self.store.create_task(
            task_id="tsk_c1",
            parent_task_id=None,
            leader_agent="antigravity",
            executor_agent="codex",
            delegation_depth=1,
            workspace_id="ws_1",
            workspace_path=str(self.ws),
            prompt="run",
            mode="workspace-write",
        )
        req = TaskRequest(
            task_id="tsk_c1",
            target_agent="codex",
            leader_agent="antigravity",
            workspace=str(self.ws),
            workspace_id="ws_1",
            prompt="run",
            mode="workspace-write",
            approval_cb=lambda rec: ApprovalStatus.APPROVED.value,
        )
        handler = self.adapter._build_approval_handler(req, {"cancelled": False})

        # Safe test command -> auto accept
        r1 = handler(
            "item/commandExecution/requestApproval",
            {"itemId": "i1", "threadId": "th1", "turnId": "t1", "command": "pytest -q", "cwd": str(self.ws)},
        )
        self.assertEqual(r1, {"decision": "accept"})

        # Dangerous git push -> auto decline
        r2 = handler(
            "item/commandExecution/requestApproval",
            {"itemId": "i2", "threadId": "th1", "turnId": "t1", "command": "git push origin main", "cwd": str(self.ws)},
        )
        self.assertEqual(r2, {"decision": "decline"})

        # Ambiguous curl -> creates approval record and invokes approval_cb -> accept
        r3 = handler(
            "item/commandExecution/requestApproval",
            {"itemId": "i3", "threadId": "th1", "turnId": "t1", "command": "curl https://example.com", "cwd": str(self.ws)},
        )
        self.assertEqual(r3, {"decision": "accept"})
        self.assertEqual(len(self.store.list_approvals(task_id="tsk_c1")), 1)

        # File change outside workspace -> auto decline
        r4 = handler(
            "item/fileChange/requestApproval",
            {"itemId": "i4", "threadId": "th1", "turnId": "t1", "grantRoot": str(self.base / "other_ws")},
        )
        self.assertEqual(r4, {"decision": "decline"})

    def test_thread_resume_rejects_mismatched_workspace(self) -> None:
        ws2 = self.base / "ws2"
        ws2.mkdir()
        self.adapter._thread_workspaces["th_99"] = str(self.ws).lower() if sys.platform == "win32" else str(self.ws)
        with self.assertRaises(PermissionError):
            self.adapter._validate_thread_resume("th_99", str(ws2))


if __name__ == "__main__":
    unittest.main()
