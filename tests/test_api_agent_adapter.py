"""Unit tests for ApiAgentAdapter (OpenAI-compatible & Anthropic over localhost mock HTTP)."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import sys
import threading
import unittest

MCP_DIR = Path(__file__).resolve().parents[1]
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

from bridge_core.api_agent import ApiAgentAdapter, validate_custom_agent_spec
from bridge_core.models import TaskMode, TaskRequest, TaskStatus


class _MockApiHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or "0")
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        if self.path.endswith("/v1/messages"):
            assert self.headers.get("x-api-key") == "mock-anth-key-value"
            payload = {
                "model": body["model"],
                "content": [{"type": "text", "text": "ANTHROPIC_OK: " + body["messages"][0]["content"]}],
                "usage": {"input_tokens": 10, "output_tokens": 5},
            }
        else:
            assert self.headers.get("Authorization") == "Bearer mock-oai-key-value"
            payload = {
                "model": body["model"],
                "choices": [{"message": {"content": "OPENAI_OK: " + body["messages"][-1]["content"]}}],
                "usage": {"prompt_tokens": 11, "completion_tokens": 6},
            }
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class TestApiAgentAdapter(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = HTTPServer(("127.0.0.1", 0), _MockApiHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def test_validation_rejects_raw_keys_reserved_handles_and_remote_http(self) -> None:
        with self.assertRaises(ValueError):
            validate_custom_agent_spec(
                handle="codex",
                display_name="Dup",
                provider_type="openai_compatible",
                base_url="https://api.example.com",
                model="m1",
                api_key_env="MY_KEY",
            )
        with self.assertRaises(ValueError):
            validate_custom_agent_spec(
                handle="deepseek",
                display_name="DeepSeek",
                provider_type="openai_compatible",
                base_url="http://api.example.com",
                model="deepseek-chat",
                api_key_env="DEEPSEEK_API_KEY",
            )
        with self.assertRaises(ValueError):
            validate_custom_agent_spec(
                handle="deepseek",
                display_name="DeepSeek",
                provider_type="openai_compatible",
                base_url="https://api.example.com",
                model="deepseek-chat",
                api_key_env="sk-not-an-env-var-name",
            )

    def test_openai_and_anthropic_calls_and_readonly_guard(self) -> None:
        os.environ["TEST_BRIDGE_OAI_KEY"] = "mock-oai-key-value"
        os.environ["TEST_BRIDGE_ANTH_KEY"] = "mock-anth-key-value"
        try:
            oai = ApiAgentAdapter(
                {
                    "agent_id": "api_deepseek",
                    "handle": "deepseek",
                    "display_name": "DeepSeek",
                    "provider_type": "openai_compatible",
                    "base_url": f"http://127.0.0.1:{self.port}",
                    "model": "deepseek-reasoner",
                    "api_key_env": "TEST_BRIDGE_OAI_KEY",
                }
            )
            self.assertTrue(oai.health_check()["ok"])
            self.assertNotIn("mock-oai-key-value", json.dumps(oai.health_check()))

            # Rejects workspace-write
            denied = oai.start_task(
                TaskRequest(
                    task_id="tsk_w1",
                    target_agent="api_deepseek",
                    leader_agent="user",
                    workspace=".",
                    workspace_id="ws_1",
                    prompt="edit file",
                    mode=TaskMode.WORKSPACE_WRITE.value,
                )
            )
            self.assertEqual(denied["status"], TaskStatus.FAILED.value)

            ok = oai.start_task(
                TaskRequest(
                    task_id="tsk_r1",
                    target_agent="api_deepseek",
                    leader_agent="user",
                    workspace=".",
                    workspace_id="ws_1",
                    prompt="review design",
                    mode=TaskMode.READ_ONLY.value,
                )
            )
            self.assertEqual(ok["status"], TaskStatus.COMPLETED.value)
            self.assertEqual(ok["text"], "OPENAI_OK: review design")

            anth = ApiAgentAdapter(
                {
                    "agent_id": "api_claude_ext",
                    "handle": "sonnet-api",
                    "display_name": "Claude API",
                    "provider_type": "anthropic",
                    "base_url": f"http://127.0.0.1:{self.port}",
                    "model": "claude-sonnet-4-6",
                    "api_key_env": "TEST_BRIDGE_ANTH_KEY",
                }
            )
            probe = anth.test_connection()
            self.assertTrue(probe["ok"])
            self.assertIn("ANTHROPIC_OK", probe["preview"])
        finally:
            os.environ.pop("TEST_BRIDGE_OAI_KEY", None)
            os.environ.pop("TEST_BRIDGE_ANTH_KEY", None)


if __name__ == "__main__":
    unittest.main()
