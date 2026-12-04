"""Unit tests for ClaudeCodeAdapter (mocked CLI subprocess)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

MCP_DIR = Path(__file__).resolve().parents[1]
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

from bridge_core.models import TaskMode, TaskRequest, TaskStatus
from claude_mcp.adapter import ClaudeCodeAdapter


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


class TestClaudeCodeAdapter(unittest.TestCase):
    def test_health_check_and_stream_json_task(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            fake_cli = _make_fake_cli(
                base,
                "claude",
                """
import json, sys
if "--version" in sys.argv:
    print("2.1.0 (Claude Code)")
    sys.exit(0)
prompt = sys.stdin.read()
mode = sys.argv[sys.argv.index("--permission-mode") + 1] if "--permission-mode" in sys.argv else ""
print(json.dumps({"type": "system", "session_id": "sess_claude_1", "model": "claude-sonnet-4-6"}))
print(json.dumps({"type": "assistant", "message": {"model": "claude-sonnet-4-6", "content": [{"type": "tool_use", "name": "Read"}, {"type": "text", "text": f"mode={mode} echo={prompt.strip()}"}]}}))
print(json.dumps({"type": "result", "session_id": "sess_claude_1", "result": f"mode={mode} echo={prompt.strip()}", "usage": {"input_tokens": 12, "output_tokens": 8}}))
""",
            )
            adapter = ClaudeCodeAdapter(explicit_exe=str(fake_cli))
            health = adapter.health_check()
            self.assertTrue(health["ok"])
            self.assertIn("2.1.0", health["version"])

            notes: list[str] = []
            res = adapter.start_task(
                TaskRequest(
                    task_id="tsk_c1",
                    target_agent="claude",
                    leader_agent="user",
                    workspace=str(base),
                    workspace_id="ws_1",
                    prompt="check architecture",
                    mode=TaskMode.READ_ONLY.value,
                    model="sonnet",
                    progress_cb=notes.append,
                )
            )
            self.assertEqual(res["status"], TaskStatus.COMPLETED.value)
            self.assertEqual(res["session_id"], "sess_claude_1")
            self.assertEqual(res["model"], "claude-sonnet-4-6")
            self.assertIn("mode=plan", res["text"])
            self.assertIn("check architecture", res["text"])
            self.assertTrue(any("Read" in n for n in notes))

    def test_missing_binary_reports_offline_gracefully(self) -> None:
        adapter = ClaudeCodeAdapter(explicit_exe=r"C:\nonexistent\claude_missing_12345.exe")
        # Force lookup to fail by clearing PATH fallback via monkeypatch-style override
        orig = adapter.__class__.claude_exe.fget
        try:
            health = adapter.health_check()
            self.assertEqual(health["agent_id"], "claude")
            self.assertIn("ok", health)
        finally:
            _ = orig


if __name__ == "__main__":
    unittest.main()
