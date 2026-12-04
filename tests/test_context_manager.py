"""Unit, integration, and token-savings tests for Crew Context Manager v1."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from urllib.request import Request, urlopen

MCP_DIR = Path(__file__).resolve().parents[1]
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

from bridge_core.config import load_bridge_config
from bridge_core.context_manager import (
    build_handoff_brief,
    estimate_tokens,
    extract_actual_token_usage,
    is_context_overflow_error,
    prune_tool_output,
)
from bridge_core.coordinator import BridgeCoordinator
from bridge_core.models import AgentAdapter, TaskRequest, TaskStatus
from bridge_core.web_console import create_console_server


class _ContextTestAdapter(AgentAdapter):
    def __init__(
        self,
        agent_id: str,
        display_name: str,
        *,
        agent_kind: str = "cli",
        can_write_workspace: bool = True,
        fail_first_with_overflow: bool = False,
        reported_usage: dict | None = None,
    ) -> None:
        self.agent_id = agent_id
        self.handle = agent_id
        self.display_name = display_name
        self.adapter_type = "custom_api" if agent_kind == "api" else "stub_cli"
        self.agent_kind = agent_kind
        self.can_write_workspace = can_write_workspace
        self.fail_first_with_overflow = fail_first_with_overflow
        self.reported_usage = reported_usage
        self.prompts_received: list[str] = []

    def health_check(self):
        return {"agent_id": self.agent_id, "display_name": self.display_name, "ok": True, "version": "1.0.0"}

    def list_models(self):
        return {"agent_id": self.agent_id, "models": [{"id": f"{self.agent_id}-m1", "display_name": f"{self.agent_id}-m1"}]}

    def start_task(self, task: TaskRequest):
        self.prompts_received.append(task.prompt)
        if self.fail_first_with_overflow and len(self.prompts_received) == 1:
            return {
                "status": TaskStatus.FAILED.value,
                "text": "",
                "model": f"{self.agent_id}-m1",
                "error": "HTTP 400: maximum context length exceeded (context_length_exceeded)",
            }
        res = {
            "status": TaskStatus.COMPLETED.value,
            "text": f"Ack from {self.display_name} (call #{len(self.prompts_received)})",
            "model": f"{self.agent_id}-m1",
            "error": None,
        }
        if self.reported_usage:
            res["token_usage"] = self.reported_usage
        return res

    def get_task_status(self, task_id: str):
        return {"task_id": task_id, "status": TaskStatus.COMPLETED.value}

    def cancel_task(self, task_id: str):
        return {"task_id": task_id, "status": TaskStatus.CANCELLED.value}


def _init_git_repo(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init"], cwd=str(path), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=str(path), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(path), check=True, capture_output=True)
    (path / "README.md").write_text("# context-demo\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=str(path), check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=str(path), check=True, capture_output=True)


def _wait_terminal(coord: BridgeCoordinator, room_id: str, expected: int, timeout: float = 5.0) -> list[dict]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        msgs = coord.chat_room.get_room_messages(room_id)["messages"]
        if len(msgs) >= expected and all(m["status"] in {"completed", "failed", "cancelled"} for m in msgs):
            return msgs
        time.sleep(0.05)
    return coord.chat_room.get_room_messages(room_id)["messages"]


class ContextManagerPureTests(unittest.TestCase):
    def test_estimate_tokens_cjk_code_and_prose(self) -> None:
        prose = "hello world " * 40  # ~480 chars
        cjk = "中文上下文管理测试数据" * 40  # 400 CJK chars
        code = "def fn(x: int) -> dict[str, int]:\n    return {'v': x + 1}\n" * 10
        self.assertGreater(estimate_tokens(cjk), estimate_tokens(prose))
        self.assertGreater(estimate_tokens(code), 0)
        self.assertEqual(estimate_tokens(""), 0)

    def test_prune_tool_output_preserves_errors_security_and_raw_text(self) -> None:
        lines = [f"INFO step {i}: processing item_{i} ok" for i in range(120)]
        lines[50] = "ERROR: Permission denied while trying to access restricted file"
        lines[72] = "SECURITY ALERT: Secret redaction triggered on output"
        lines[-1] = "exit code 1 — build failed"
        raw = "\n".join(lines)
        raw_copy = str(raw)

        pruned = prune_tool_output(raw, max_chars=700, ref_id="task_123", exit_code=1)
        self.assertTrue(pruned.pruned)
        self.assertEqual(raw, raw_copy)  # raw untouched
        self.assertEqual(pruned.ref_id, "task_123")
        self.assertGreater(pruned.omitted_lines, 0)
        self.assertIn("Permission denied", pruned.text)
        self.assertIn("SECURITY ALERT", pruned.text)
        self.assertIn("exit code 1", pruned.text)
        self.assertIn("pruned=true", pruned.text)

    def test_handoff_brief_epistemic_tags(self) -> None:
        brief = build_handoff_brief(
            from_agent="codex",
            target_agent="claude",
            suggested_prompt="Review the context budget calculation",
            suggested_mode="read-only",
            workspace_path="/repo/demo",
            source_message={"message_id": "msg_10", "task_id": "task_99", "diff_files_count": 2},
            recent_completed=[
                {"message_id": "msg_08", "sender_type": "user", "sender_name": "You", "status": "completed", "content": "Keep API agents read-only."},
                {"message_id": "msg_09", "sender_type": "agent", "sender_name": "Codex", "status": "completed", "content": "Implemented pruner.", "diff_files_count": 1},
            ],
        )
        self.assertIn("[HANDOFF BRIEF]", brief)
        self.assertIn("[confirmed] User-approved handoff from @codex to @claude", brief)
        self.assertIn("[observed] Codex (msg_09)", brief)
        self.assertIn("message_id=msg_10", brief)
        self.assertIn("[proposed]", brief)

    def test_usage_and_overflow_helpers(self) -> None:
        self.assertEqual(extract_actual_token_usage({"prompt_tokens": 120, "completion_tokens": 35}), (120, 35, "reported"))
        self.assertEqual(extract_actual_token_usage({"input_tokens": 88, "output_tokens": 20}), (88, 20, "reported"))
        self.assertEqual(extract_actual_token_usage(None), (None, None, "estimated"))
        self.assertTrue(is_context_overflow_error("Error: context_length_exceeded (max 128000)"))
        self.assertFalse(is_context_overflow_error("Network timeout"))


class ContextManagerIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.repo = self.root / "demo_repo"
        _init_git_repo(self.repo)
        cfg = load_bridge_config(config_path=self.root / "data" / "bridge.toml", create_default=True)
        cfg.allowed_workspaces = [str(self.repo)]
        self.agy = _ContextTestAdapter("antigravity", "Antigravity")
        self.codex = _ContextTestAdapter("codex", "Codex")
        self.claude = _ContextTestAdapter("claude", "Claude Code")
        self.workbuddy = _ContextTestAdapter("workbuddy", "WorkBuddy")
        self.api_advisor = _ContextTestAdapter(
            "deepseek",
            "DeepSeek R1",
            agent_kind="api",
            can_write_workspace=False,
            fail_first_with_overflow=True,
            reported_usage={"prompt_tokens": 210, "completion_tokens": 48},
        )
        self.coord = BridgeCoordinator(
            config=cfg,
            adapters={
                "antigravity": self.agy,
                "codex": self.codex,
                "claude": self.claude,
                "workbuddy": self.workbuddy,
                "deepseek": self.api_advisor,
            },
        )

    def tearDown(self) -> None:
        self.coord.shutdown()
        self._tmp.cleanup()

    def test_layered_assembly_budget_dedup_and_no_fake_percent(self) -> None:
        room = self.coord.chat_room.create_room(title="Context Test", workspace_path=str(self.repo))
        # Seed duplicate project memories (exact same content) to ensure deduplication
        self.coord.store.upsert_project_memory(
            workspace_key=str(self.repo),
            category="constraint",
            content="Never auto-commit or auto-push git changes.",
            confidence="confirmed",
            source_refs=["msg_seed"],
        )
        self.coord.store.upsert_project_memory(
            workspace_key=str(self.repo),
            category="constraint",
            content="Never auto-commit or auto-push git changes.",
            confidence="confirmed",
            source_refs=["msg_seed_2"],
        )

        # Seed 15 messages (well above legacy 6-message limit)
        for i in range(15):
            self.coord.store.create_chat_message(
                room_id=room["room_id"],
                sender_type="user" if i % 2 == 0 else "agent",
                sender_id="user" if i % 2 == 0 else "codex",
                sender_name="You" if i % 2 == 0 else "Codex",
                content=f"Turn {i}: short decision note about module_{i}.",
                status="completed",
            )

        members = self.coord.chat_room.list_members()
        target = next(m for m in members if m["agent_id"] == "codex")
        msgs = self.coord.store.list_chat_messages(room["room_id"], limit=60)

        shared_light = self.coord.context_manager.build_shared_room_context(
            room=room, recent_messages=msgs, workspace_path=str(self.repo), context_mode="light"
        )
        shared_bal = self.coord.context_manager.build_shared_room_context(
            room=room, recent_messages=msgs, workspace_path=str(self.repo), context_mode="balanced"
        )
        shared_deep = self.coord.context_manager.build_shared_room_context(
            room=room, recent_messages=msgs, workspace_path=str(self.repo), context_mode="deep"
        )

        p_light = self.coord.context_manager.assemble_prompt(
            shared=shared_light, target=target, members=members, user_content="@codex exact current ask", effective_mode="read-only"
        )
        p_bal = self.coord.context_manager.assemble_prompt(
            shared=shared_bal, target=target, members=members, user_content="@codex exact current ask", effective_mode="read-only"
        )
        p_deep = self.coord.context_manager.assemble_prompt(
            shared=shared_deep, target=target, members=members, user_content="@codex exact current ask", effective_mode="read-only"
        )

        # 1. Unknown window -> NEVER fake a usage percentage
        self.assertIsNone(p_bal["breakdown"]["input_budget"])
        self.assertIsNone(p_bal["breakdown"]["usage_ratio"])
        self.assertEqual(p_bal["breakdown"]["status"], "unknown")

        # 2. Current request always preserved verbatim
        self.assertIn("@codex exact current ask", p_light["prompt"])
        self.assertIn("@codex exact current ask", p_bal["prompt"])

        # 3. Project memory deduplicated (appears exactly once in Balanced)
        self.assertEqual(p_bal["prompt"].count("Never auto-commit or auto-push git changes."), 1)

        # 4. Token-budget-based inclusion can include > 6 short messages in Balanced/Deep
        self.assertGreater(p_deep["breakdown"]["recent_messages_included"], 6)
        self.assertLessEqual(p_light["breakdown"]["total_estimated"], p_bal["breakdown"]["total_estimated"])
        self.assertLessEqual(p_bal["breakdown"]["total_estimated"], p_deep["breakdown"]["total_estimated"])

    def test_compact_room_versioned_preserves_raw_and_before_after_token_savings(self) -> None:
        room = self.coord.chat_room.create_room(title="Long Room", workspace_path=str(self.repo))
        # Seed 10 verbose turns simulating noisy CLI tool logs
        verbose_log = "\n".join(f"DEBUG line {k}: compiled artifact chunk_{k} successfully in 12ms" for k in range(80))
        for i in range(10):
            self.coord.store.create_chat_message(
                room_id=room["room_id"],
                sender_type="user" if i % 2 == 0 else "agent",
                sender_id="user" if i % 2 == 0 else "codex",
                sender_name="You" if i % 2 == 0 else "Codex",
                content=f"Turn {i} output:\n{verbose_log}\nERROR summary {i}: check file_{i}.py",
                status="completed",
            )

        msgs = self.coord.store.list_chat_messages(room["room_id"], limit=60)
        naive_full_prompt_tokens = sum(estimate_tokens(m["content"]) for m in msgs)

        # Compact v1 (zero-LLM-call deterministic summary)
        comp1 = self.coord.context_manager.compact_room(room["room_id"], reason="manual_test", force=True)
        self.assertTrue(comp1["compacted"])
        self.assertEqual(comp1["summary"]["version"], 1)
        self.assertIn("[ROOM SUMMARY]", comp1["summary"]["summary_text"])
        self.assertIn("[CONFIRMED DECISIONS]", comp1["summary"]["summary_text"])

        # Raw chat messages are NEVER deleted!
        self.assertEqual(len(self.coord.store.list_chat_messages(room["room_id"], limit=60)), 10)

        # Cooldown blocks immediate non-forced re-compaction
        comp_cd = self.coord.context_manager.compact_room(room["room_id"], reason="auto_retry", force=False)
        self.assertFalse(comp_cd["compacted"])
        self.assertEqual(comp_cd["reason"], "cooldown_active")

        # Assemble prompt after compaction + tool output pruning
        members = self.coord.chat_room.list_members()
        target = next(m for m in members if m["agent_id"] == "codex")
        shared_after = self.coord.context_manager.build_shared_room_context(
            room=room, recent_messages=msgs, workspace_path=str(self.repo), context_mode="balanced"
        )
        assembled_after = self.coord.context_manager.assemble_prompt(
            shared=shared_after, target=target, members=members, user_content="@codex summarize next step", effective_mode="read-only"
        )
        after_tokens = assembled_after["breakdown"]["total_estimated"]

        # Verify >50% token savings compared to naive full-history prompt!
        savings_pct = (1.0 - (after_tokens / max(1, naive_full_prompt_tokens))) * 100.0
        self.assertGreater(savings_pct, 50.0, f"Expected >50% token savings, got {savings_pct:.1f}%")

        # Audit log captured compaction
        audits = self.coord.store.list_audit_events(limit=20)
        self.assertTrue(any(e["event_type"] == "room_context_compacted" for e in audits))

    def test_slash_commands_intercepted_locally(self) -> None:
        room = self.coord.chat_room.create_room(title="Slash Room", workspace_path=str(self.repo))
        self.coord.store.create_chat_message(
            room_id=room["room_id"],
            sender_type="user",
            sender_id="user",
            sender_name="You",
            content="Initial architecture requirement",
            status="completed",
        )

        r_ctx = self.coord.chat_room.send_message(room_id=room["room_id"], content="/context")
        self.assertEqual(r_ctx["slash_command"], "context")
        self.assertTrue(r_ctx["open_context_inspector"])
        self.assertEqual(len(self.codex.prompts_received), 0)

        r_mode = self.coord.chat_room.send_message(room_id=room["room_id"], content="/context light")
        self.assertEqual(r_mode["slash_command"], "context_mode")
        self.assertEqual(r_mode["context_mode"], "light")
        self.assertEqual(self.coord.store.get_chat_room(room["room_id"])["context_mode"], "light")

        r_comp = self.coord.chat_room.send_message(room_id=room["room_id"], content="/compact")
        self.assertEqual(r_comp["slash_command"], "compact")
        self.assertTrue(r_comp["compaction"]["compacted"])
        self.assertEqual(len(self.codex.prompts_received), 0)

    def test_api_agent_single_retry_overflow_recovery(self) -> None:
        room = self.coord.chat_room.create_room(title="API Retry Room", workspace_path=str(self.repo))
        self.coord.store.create_chat_message(
            room_id=room["room_id"],
            sender_type="user",
            sender_id="user",
            sender_name="You",
            content="Seed context for API advisor.",
            status="completed",
        )

        self.coord.chat_room.send_message(
            room_id=room["room_id"],
            content="@deepseek please review this plan",
            mode="read-only",
        )
        msgs = _wait_terminal(self.coord, room["room_id"], expected=3)
        agent_msg = [m for m in msgs if m["sender_id"] == "deepseek"][-1]
        self.assertEqual(agent_msg["status"], "completed")
        self.assertIn("call #2", agent_msg["content"])
        self.assertEqual(len(self.api_advisor.prompts_received), 2)

        usage_rows = self.coord.store.list_context_usage(room_id=room["room_id"])
        self.assertEqual(len(usage_rows), 1)
        self.assertEqual(usage_rows[0]["input_tokens_actual"], 210)
        self.assertEqual(usage_rows[0]["output_tokens_actual"], 48)
        self.assertEqual(usage_rows[0]["token_count_quality"], "reported")
        self.assertTrue(usage_rows[0]["compaction_applied"])
        self.assertEqual(usage_rows[0]["compaction_reason"], "api_context_overflow_retry")

    def test_http_context_endpoints(self) -> None:
        server = create_console_server(self.coord, host="127.0.0.1", port=0)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            room = self.coord.chat_room.create_room(title="HTTP Context Room", workspace_path=str(self.repo))
            self.coord.store.create_chat_message(
                room_id=room["room_id"],
                sender_type="user",
                sender_id="user",
                sender_name="You",
                content="HTTP endpoint test message",
                status="completed",
            )
            base = f"http://127.0.0.1:{port}"

            with urlopen(f"{base}/api/chat/rooms/{room['room_id']}/context") as resp:
                ctx = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(ctx["context_mode"], "balanced")
            self.assertGreaterEqual(len(ctx["agents"]), 4)

            req_mode = Request(
                f"{base}/api/chat/rooms/{room['room_id']}/context/mode",
                data=json.dumps({"context_mode": "deep"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(req_mode) as resp:
                mode_res = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(mode_res["context"]["context_mode"], "deep")

            req_comp = Request(
                f"{base}/api/chat/rooms/{room['room_id']}/context/compact",
                data=json.dumps({"force": True}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(req_comp) as resp:
                comp_res = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(comp_res["compacted"])

            with urlopen(f"{base}/api/chat/rooms/{room['room_id']}/context/history") as resp:
                hist = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(len(hist["summaries"]), 1)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
