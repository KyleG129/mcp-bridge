"""Tests for bridge_setup.py (skill setup CLI) and BridgeCoordinator workspace hot-reload."""

from __future__ import annotations

import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import sys
import tempfile
import time
import unittest

MCP_DIR = Path(__file__).resolve().parents[1]
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))
SCRIPTS_DIR = MCP_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from bridge_core.config import load_bridge_config
from bridge_core.coordinator import BridgeCoordinator
from bridge_core.models import AgentAdapter, TaskRequest
import bridge_setup


class _StubAdapter(AgentAdapter):
    def __init__(self, agent_id: str) -> None:
        self.agent_id = agent_id
        self.display_name = agent_id
        self.adapter_type = "stub"

    def health_check(self):
        return {"agent_id": self.agent_id, "ok": True}

    def list_models(self):
        return {"agent_id": self.agent_id, "models": []}

    def start_task(self, task: TaskRequest):
        return {"status": "completed", "text": "ok"}

    def get_task_status(self, task_id: str):
        return {"task_id": task_id, "status": "completed"}

    def cancel_task(self, task_id: str):
        return {"task_id": task_id, "status": "cancelled"}


class TestBridgeSetupAndHotReload(unittest.TestCase):
    def test_setup_cli_updates_toml_and_hot_reloads_coordinator(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws1 = base / "proj_alpha"
            ws2 = base / "proj_beta"
            ws1.mkdir()
            ws2.mkdir()
            cfg_path = base / "data" / "bridge.toml"

            cfg = load_bridge_config(config_path=cfg_path, create_default=True)
            coord = BridgeCoordinator(
                config=cfg,
                adapters={"codex": _StubAdapter("codex"), "antigravity": _StubAdapter("antigravity")},
            )
            try:
                self.assertEqual(coord.list_workspaces()["count"], 0)

                # Simulate running the skill's setup command while MCP server is already running
                time.sleep(0.02)
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = bridge_setup.main(
                        ["--config", str(cfg_path), "setup", "--workspace", str(ws1), "--leader", "antigravity"]
                    )
                self.assertEqual(rc, 0)
                out = json.loads(buf.getvalue())
                self.assertTrue(out["ok"])
                self.assertTrue(out["workspace_added"])
                self.assertEqual(out["leader_agent"], "antigravity")

                # Coordinator hot-reloads the newly registered workspace without restart!
                listed = coord.list_workspaces()
                self.assertEqual(listed["count"], 1)
                self.assertEqual(coord.router.get_leader(), "antigravity")

                # Add second workspace and verify deduplication
                time.sleep(0.02)
                paths, changed = bridge_setup.update_allowed_workspaces_toml(cfg_path, add_workspace=str(ws2))
                self.assertTrue(changed)
                self.assertEqual(len(paths), 2)
                _, changed_again = bridge_setup.update_allowed_workspaces_toml(cfg_path, add_workspace=str(ws2))
                self.assertFalse(changed_again)
                self.assertEqual(coord.list_workspaces()["count"], 2)

                # Remove first workspace
                time.sleep(0.02)
                buf2 = io.StringIO()
                with redirect_stdout(buf2):
                    rc2 = bridge_setup.main(["--config", str(cfg_path), "remove-workspace", "--workspace", str(ws1)])
                self.assertEqual(rc2, 0)
                self.assertEqual(coord.list_workspaces()["count"], 1)
            finally:
                coord.shutdown()


if __name__ == "__main__":
    unittest.main()
