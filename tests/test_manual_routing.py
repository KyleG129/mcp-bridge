"""Tests for manual leader selection and anti-recursion routing (T03, T04)."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

MCP_DIR = Path(__file__).resolve().parents[1]
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

from bridge_core.models import SecurityConfig
from bridge_core.state_store import BridgeStateStore
from bridge_core.task_router import RoutingError, TaskRouter


class TestManualRouting(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.store = BridgeStateStore(Path(self._tmp.name) / "bridge.db")
        self.router = TaskRouter(self.store, SecurityConfig())

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_manual_leader_selection_only(self) -> None:
        """T03: Only explicit user action can select/switch leader; agents cannot override."""
        self.assertIsNone(self.router.get_leader())

        # Delegating without selecting leader fails
        with self.assertRaises(RoutingError):
            self.router.validate_delegation(target_agent="codex")

        # Agent-initiated leader switch fails
        with self.assertRaises(RoutingError):
            self.router.select_leader("codex", initiated_by="agent")

        # Invalid agent fails
        with self.assertRaises(RoutingError):
            self.router.select_leader("claude", initiated_by="user")

        # Manual user selection succeeds
        res = self.router.select_leader("antigravity", initiated_by="user")
        self.assertEqual(res["leader_agent"], "antigravity")
        self.assertEqual(res["executor_agent"], "codex")

        # Delegating to self (current leader) fails
        with self.assertRaises(RoutingError):
            self.router.validate_delegation(target_agent="antigravity")

        # Delegating to other agent succeeds with depth=1
        leader, target, depth = self.router.validate_delegation(target_agent="codex")
        self.assertEqual((leader, target, depth), ("antigravity", "codex", 1))

        # Manual switch to codex
        res2 = self.router.select_leader("codex", initiated_by="user")
        self.assertEqual(res2["leader_agent"], "codex")
        self.assertEqual(res2["executor_agent"], "antigravity")

        leader, target, depth = self.router.validate_delegation(target_agent="antigravity")
        self.assertEqual((leader, target, depth), ("codex", "antigravity", 1))

    def test_recursive_delegation_is_rejected(self) -> None:
        """T04: Executor cannot recursively delegate (via parent_task_id or child env depth)."""
        self.router.select_leader("antigravity", initiated_by="user")

        # 1. Environment-propagated recursion guard inside child executor subprocess
        with mock.patch.dict(os.environ, {"BRIDGE_DELEGATION_DEPTH": "1"}):
            with self.assertRaisesRegex(RoutingError, "Recursive delegation"):
                self.router.validate_delegation(target_agent="codex")

        # 2. Parent task already at depth=1
        self.store.create_task(
            task_id="tsk_parent",
            parent_task_id=None,
            leader_agent="antigravity",
            executor_agent="codex",
            delegation_depth=1,
            workspace_id="ws_1",
            workspace_path="C:/ws",
            prompt="task",
            mode="workspace-write",
        )
        with self.assertRaisesRegex(RoutingError, "Recursive delegation"):
            self.router.validate_delegation(target_agent="codex", parent_task_id="tsk_parent")

        # 3. Leader-initiated rework keeps depth=1 and is allowed
        leader, target, depth = self.router.validate_delegation(
            target_agent="codex",
            parent_task_id="tsk_parent",
            is_rework=True,
        )
        self.assertEqual((leader, target, depth), ("antigravity", "codex", 1))


if __name__ == "__main__":
    unittest.main()
