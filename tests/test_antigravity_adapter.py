"""Tests for AntigravityAdapter discovery, stream-json parser, session guard, and execution."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

MCP_DIR = Path(__file__).resolve().parents[1]
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

from antigravity_mcp.client import AntigravityAdapter
from antigravity_mcp.stream_parser import format_progress_note, parse_stream_line
from bridge_core.models import TaskRequest


class TestAntigravityAdapter(unittest.TestCase):
    def test_stream_parser_handles_real_agy_events(self) -> None:
        init_line = json.dumps(
            {
                "event": "init",
                "conversation_id": "conv-123",
                "init": {"cwd": "C:\\ws", "tools": ["view_file", "write_to_file"], "permission_mode": "accept-edits"},
            }
        )
        step_line = json.dumps(
            {
                "event": "step_update",
                "step_update": {
                    "conversation_id": "conv-123",
                    "step_index": 1,
                    "state": "ACTIVE",
                    "step_type": "agent_response",
                    "text_delta": "Hello",
                },
            }
        )
        result_line = json.dumps(
            {
                "event": "result",
                "result": {
                    "conversation_id": "conv-123",
                    "status": "SUCCESS",
                    "response": "Hello world",
                    "duration_seconds": 1.25,
                    "usage": {"input_tokens": 100, "output_tokens": 20, "thinking_tokens": 5, "cache_read_tokens": 10, "total_tokens": 120},
                },
            }
        )

        ev_init = parse_stream_line(init_line)
        assert ev_init is not None
        self.assertEqual(ev_init.event_type, "init")
        self.assertEqual(ev_init.conversation_id, "conv-123")
        self.assertIn("accept-edits", format_progress_note(ev_init) or "")

        ev_step = parse_stream_line(step_line)
        assert ev_step is not None
        self.assertEqual(ev_step.text_delta, "Hello")
        self.assertIsNone(format_progress_note(ev_step))

        ev_res = parse_stream_line(result_line)
        assert ev_res is not None
        self.assertEqual(ev_res.status, "SUCCESS")
        self.assertEqual(ev_res.response, "Hello world")
        self.assertEqual(ev_res.usage["reasoning_output_tokens"], 5)
        self.assertEqual(ev_res.usage["cached_input_tokens"], 10)

    def test_build_command_uses_safe_modes_and_no_dangerous_skip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_agy = Path(tmp) / "agy.exe"
            fake_agy.write_text("", encoding="utf-8")
            ws = Path(tmp) / "ws"
            ws.mkdir()

            adapter = AntigravityAdapter(explicit_exe=str(fake_agy), use_sandbox=True)
            req = TaskRequest(
                task_id="tsk_1",
                target_agent="antigravity",
                leader_agent="codex",
                workspace=str(ws),
                workspace_id="ws_1",
                prompt="Inspect files",
                mode="workspace-write",
                model="gemini-4-neon-high",
                reasoning_effort="high",
            )
            cmd = adapter.build_command(req)
            self.assertNotIn("--dangerously-skip-permissions", cmd)
            self.assertIn("--mode", cmd)
            self.assertIn("accept-edits", cmd)
            self.assertIn("--sandbox", cmd)
            self.assertIn("--print=Inspect files", cmd)

            # Read-only uses plan mode
            req_ro = TaskRequest(
                task_id="tsk_2",
                target_agent="antigravity",
                leader_agent="codex",
                workspace=str(ws),
                workspace_id="ws_1",
                prompt="Analyze",
                mode="read-only",
            )
            cmd_ro = adapter.build_command(req_ro)
            self.assertIn("plan", cmd_ro)

    def test_session_resume_enforces_workspace_affinity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_agy = Path(tmp) / "agy.exe"
            fake_agy.write_text("", encoding="utf-8")
            ws1 = Path(tmp) / "ws1"
            ws2 = Path(tmp) / "ws2"
            ws1.mkdir()
            ws2.mkdir()

            adapter = AntigravityAdapter(explicit_exe=str(fake_agy))
            adapter.sessions.record_session(
                conversation_id="conv-abc",
                workspace_path=str(ws1),
                mode="workspace-write",
                model=None,
                reasoning_effort=None,
            )

            # Resuming in ws2 must be rejected
            req_wrong = TaskRequest(
                task_id="tsk_3",
                target_agent="antigravity",
                leader_agent="codex",
                workspace=str(ws2),
                workspace_id="ws_2",
                prompt="continue",
                session_id="conv-abc",
            )
            with self.assertRaises(PermissionError):
                adapter.build_command(req_wrong)

    def test_start_task_and_cancel_with_fake_cli_script(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            ws.mkdir()
            script = Path(tmp) / "fake_agy.py"
            script.write_text(
                "import json, os, sys, time\n"
                "assert os.environ.get('BRIDGE_DELEGATION_DEPTH') == '1'\n"
                "print(json.dumps({'event': 'init', 'conversation_id': 'conv-live-1', 'init': {'permission_mode': 'accept-edits'}}), flush=True)\n"
                "if 'SLEEP' in ' '.join(sys.argv):\n"
                "    time.sleep(30)\n"
                "print(json.dumps({'event': 'result', 'result': {'conversation_id': 'conv-live-1', 'status': 'SUCCESS', 'response': 'DONE_FROM_AGY', 'usage': {'input_tokens': 12, 'output_tokens': 4, 'total_tokens': 16}}}), flush=True)\n",
                encoding="utf-8",
            )
            adapter = AntigravityAdapter(explicit_exe=sys.executable)

            with mock.patch.object(adapter, "build_command", side_effect=lambda t: [sys.executable, str(script), t.prompt]):
                res = adapter.start_task(
                    TaskRequest(
                        task_id="tsk_ok",
                        target_agent="antigravity",
                        leader_agent="codex",
                        workspace=str(ws),
                        workspace_id="ws_1",
                        prompt="NORMAL",
                    )
                )
                self.assertEqual(res["status"], "completed")
                self.assertEqual(res["conversation_id"], "conv-live-1")
                self.assertEqual(res["text"], "DONE_FROM_AGY")

                # Test cancellation
                cancel_out: dict[str, object] = {}

                def _run_slow() -> None:
                    cancel_out["res"] = adapter.start_task(
                        TaskRequest(
                            task_id="tsk_slow",
                            target_agent="antigravity",
                            leader_agent="codex",
                            workspace=str(ws),
                            workspace_id="ws_1",
                            prompt="SLEEP",
                        )
                    )

                t = threading.Thread(target=_run_slow, daemon=True)
                t.start()
                time.sleep(0.35)
                adapter.cancel_task("tsk_slow")
                t.join(timeout=5.0)
                self.assertFalse(t.is_alive())
                self.assertEqual(cancel_out["res"]["status"], "cancelled")


if __name__ == "__main__":
    unittest.main()
