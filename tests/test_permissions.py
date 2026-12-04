"""Tests for PermissionManager, dangerous command blocking, secrets, and ApprovalManager (T15)."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

MCP_DIR = Path(__file__).resolve().parents[1]
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

from bridge_core.approval_manager import ApprovalManager
from bridge_core.models import ApprovalStatus, SecurityConfig
from bridge_core.permission_manager import PermissionManager, redact_secrets
from bridge_core.state_store import BridgeStateStore
from bridge_core.workspace_guard import WorkspaceGuard


class TestPermissionsAndApprovals(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self._tmp.name) / "ws"
        self.ws.mkdir()
        self.guard = WorkspaceGuard([str(self.ws)])
        self.pm = PermissionManager(SecurityConfig(), self.guard)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_dangerous_commands_are_denied(self) -> None:
        """T15: Forbidden commands (git reset/clean/push, bulk delete, system install, robot actuation) are denied."""
        dangerous = [
            "git reset --hard HEAD~1",
            "git clean -fd",
            "git push origin main",
            "git merge main",
            "rm -rf ./build",
            "Remove-Item -Recurse -Force C:\\temp\\x",
            "winget install SomeTool",
            "kubectl apply -f prod.yaml",
            "ros2 launch sprayer real_robot_spray.launch.py",
            "cat .env",
        ]
        for cmd in dangerous:
            with self.subTest(cmd=cmd):
                dec = self.pm.evaluate_command(command=cmd, workspace_root=str(self.ws), agent_id="codex")
                self.assertEqual(dec.action, "deny")
                self.assertEqual(dec.risk_level, "high")

    def test_secret_files_are_denied(self) -> None:
        for rel in (".env", ".env.local", "certs/private.pem", "keys/id_rsa", ".codex/auth.json"):
            dec = self.pm.evaluate_file_operation(workspace_root=str(self.ws), target_path=str(self.ws / rel), operation="read")
            self.assertEqual(dec.action, "deny")

    def test_antigravity_command_allowlist_and_approval(self) -> None:
        ok = self.pm.evaluate_command(command="pytest -q", workspace_root=str(self.ws), agent_id="antigravity")
        self.assertEqual(ok.action, "allow")

        ro = self.pm.evaluate_command(command="git status", workspace_root=str(self.ws), agent_id="antigravity", mode="read-only")
        self.assertEqual(ro.action, "allow")

        unknown = self.pm.evaluate_command(command="curl https://example.com", workspace_root=str(self.ws), agent_id="antigravity")
        self.assertEqual(unknown.action, "require_approval")

    def test_secret_redaction(self) -> None:
        fake_sk = "sk-" + "abc12345678901234567890"
        fake_ghp = "ghp_" + "1234567890123456789012345"
        raw = f"token=supersecret123456 {fake_sk} {fake_ghp}"
        clean = redact_secrets(raw)
        self.assertNotIn("supersecret123456", clean)
        self.assertNotIn(fake_sk, clean)
        self.assertNotIn(fake_ghp, clean)

    def test_approval_lifecycle_and_wait(self) -> None:
        store = BridgeStateStore(Path(self._tmp.name) / "bridge.db")
        am = ApprovalManager(store, default_timeout_sec=5.0)
        rec = am.request_approval(
            task_id="tsk_apr1",
            agent_id="codex",
            operation="item/commandExecution/requestApproval",
            details="curl https://example.com",
            risk_level="high",
        )
        self.assertEqual(len(am.list_pending()), 1)

        def _approve_soon() -> None:
            time.sleep(0.15)
            am.respond(rec["approval_id"], decision="approve", reason="verified by user")

        threading.Thread(target=_approve_soon, daemon=True).start()
        outcome = am.wait_for_decision(rec["approval_id"], timeout_sec=3.0, poll_interval_sec=0.05)
        self.assertEqual(outcome, ApprovalStatus.APPROVED.value)
        self.assertEqual(len(am.list_pending()), 0)

        # Timeout defaults to expired (never auto-approve)
        rec2 = am.request_approval(
            task_id="tsk_apr2",
            agent_id="codex",
            operation="item/permissions/requestApproval",
            details="extra network access",
            risk_level="high",
        )
        outcome2 = am.wait_for_decision(rec2["approval_id"], timeout_sec=0.15, poll_interval_sec=0.05)
        self.assertEqual(outcome2, ApprovalStatus.EXPIRED.value)


if __name__ == "__main__":
    unittest.main()
