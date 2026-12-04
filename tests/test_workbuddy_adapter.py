"""Unit tests for WorkBuddyAdapter (CodeBuddy CLI subprocess)."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

MCP_DIR = Path(__file__).resolve().parents[1]
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

from bridge_core.models import TaskMode, TaskRequest, TaskStatus
from workbuddy_mcp.adapter import WorkBuddyAdapter


def _make_fake_cli(base: Path, name: str, script_body: str) -> Path:
    py_script = base / f"{name}_runner.py"
    py_script.write_text(script_body, encoding="utf-8")
    if sys.platform == "win32":
        wrapper = base / f"{name}.cmd"
        wrapper.write_text(f'@echo off\r\n"{sys.executable}" "{py_script}" %*\r\n', encoding="utf-8")
    else:
        wrapper = base / name
        wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{py_script}" "$@"\n', encoding="utf-8")
        os.chmod(wrapper, 0o755)
    return wrapper


class TestWorkBuddyAdapter(unittest.TestCase):
    def test_health_check_and_execution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            fake_cli = _make_fake_cli(
                base,
                "codebuddy",
                """
import json, sys
if "--version" in sys.argv:
    print("codebuddy 1.4.2")
    sys.exit(0)
prompt = sys.stdin.read().strip()
print(json.dumps({"type": "result", "session_id": "wb_sess_1", "model": "workbuddy-pro", "result": "WB_OK: " + prompt}))
""",
            )
            adapter = WorkBuddyAdapter(explicit_exe=str(fake_cli))
            health = adapter.health_check()
            self.assertTrue(health["ok"])
            self.assertIn("1.4.2", health["version"])

            res = adapter.start_task(
                TaskRequest(
                    task_id="tsk_wb1",
                    target_agent="workbuddy",
                    leader_agent="user",
                    workspace=str(base),
                    workspace_id="ws_1",
                    prompt="review api layer",
                    mode=TaskMode.WORKSPACE_WRITE.value,
                )
            )
            self.assertEqual(res["status"], TaskStatus.COMPLETED.value)
            self.assertEqual(res["session_id"], "wb_sess_1")
            self.assertEqual(res["model"], "workbuddy-pro")
            self.assertEqual(res["text"], "WB_OK: review api layer")

    def test_missing_codebuddy_cli_reports_offline_with_hint(self) -> None:
        with patch("workbuddy_mcp.adapter.find_workbuddy_exe", side_effect=FileNotFoundError("not installed")):
            adapter = WorkBuddyAdapter()
            health = adapter.health_check()
            self.assertFalse(health["ok"])
            self.assertTrue(health["errors"])


if __name__ == "__main__":
    unittest.main()
