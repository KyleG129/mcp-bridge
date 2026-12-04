"""Unit and integration tests for Multi-Agent Group Chat (@mention Room) & HTTP API."""

from __future__ import annotations

import json
import os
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
from bridge_core.coordinator import BridgeCoordinator
from bridge_core.models import AgentAdapter, TaskRequest, TaskStatus
from bridge_core.web_console import create_console_server


class _RecordingAdapter(AgentAdapter):
    def __init__(
        self,
        agent_id: str,
        display_name: str,
        *,
        delay: float = 0.05,
        reply_prefix: str = "OK",
        write_file_name: str | None = None,
        suggest_handoff_to: str | None = None,
        events_log: list[str] | None = None,
    ) -> None:
        self.agent_id = agent_id
        self.handle = agent_id
        self.display_name = display_name
        self.adapter_type = "stub_cli"
        self.agent_kind = "cli"
        self.can_write_workspace = True
        self._delay = delay
        self._reply_prefix = reply_prefix
        self._write_file_name = write_file_name
        self._suggest_handoff_to = suggest_handoff_to
        self._events = events_log if events_log is not None else []

    def health_check(self):
        return {"agent_id": self.agent_id, "display_name": self.display_name, "ok": True, "version": "1.0.0"}

    def list_models(self):
        return {"agent_id": self.agent_id, "models": [{"id": f"{self.agent_id}-m1", "display_name": f"{self.agent_id}-m1"}]}

    def start_task(self, task: TaskRequest):
        self._events.append(f"start:{self.agent_id}:{task.mode}")
        time.sleep(self._delay)
        if task.mode == "workspace-write" and self._write_file_name:
            target = Path(task.workspace) / self._write_file_name
            target.write_text(f"written by {self.agent_id}\n", encoding="utf-8")
        self._events.append(f"end:{self.agent_id}:{task.mode}")
        text = f"{self._reply_prefix} from {self.display_name}"
        if self._suggest_handoff_to:
            text += f'\n\n[HANDOFF target="@{self._suggest_handoff_to}" mode="read-only"]Please review my output.[/HANDOFF]'
        return {
            "status": TaskStatus.COMPLETED.value,
            "text": text,
            "model": f"{self.agent_id}-m1",
            "error": None,
        }

    def get_task_status(self, task_id: str):
        return {"task_id": task_id, "status": TaskStatus.COMPLETED.value}

    def cancel_task(self, task_id: str):
        return {"task_id": task_id, "status": TaskStatus.CANCELLED.value}


def _init_git_repo(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init"], cwd=str(path), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=str(path), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(path), check=True, capture_output=True)
    (path / "README.md").write_text("# demo\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=str(path), check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=str(path), check=True, capture_output=True)


def _wait_all_messages_terminal(coord: BridgeCoordinator, room_id: str, expected_count: int, timeout: float = 5.0) -> list[dict]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        data = coord.chat_room.get_room_messages(room_id)
        msgs = data["messages"]
        if len(msgs) >= expected_count and all(m["status"] in {"completed", "failed", "cancelled"} for m in msgs):
            return msgs
        time.sleep(0.05)
    return coord.chat_room.get_room_messages(room_id)["messages"]


class TestChatRoomAndMultiAgent(unittest.TestCase):
    def test_parallel_readonly_mentions_and_confirmed_handoff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws = base / "repo"
            _init_git_repo(ws)
            cfg = load_bridge_config(config_path=base / "data" / "bridge.toml", create_default=True)
            cfg.allowed_workspaces = [str(ws)]
            events: list[str] = []
            coord = BridgeCoordinator(
                config=cfg,
                adapters={
                    "antigravity": _RecordingAdapter("antigravity", "Antigravity", delay=0.05, suggest_handoff_to="codex", events_log=events),
                    "codex": _RecordingAdapter("codex", "Codex", delay=0.05, events_log=events),
                    "claude": _RecordingAdapter("claude", "Claude Code", delay=0.05, events_log=events),
                    "workbuddy": _RecordingAdapter("workbuddy", "WorkBuddy", delay=0.05, events_log=events),
                },
            )
            try:
                rooms = coord.chat_room.list_rooms()
                room_id = rooms["rooms"][0]["room_id"]
                self.assertEqual(len(rooms["members"]), 4)

                # @all works in read-only mode
                res = coord.chat_room.send_message(
                    room_id=room_id,
                    content="@all please discuss architecture",
                    mode="read-only",
                )
                self.assertEqual(len(res["agent_messages"]), 4)
                msgs = _wait_all_messages_terminal(coord, room_id, 5)
                self.assertEqual(len([m for m in msgs if m["sender_type"] == "agent" and m["status"] == "completed"]), 4)

                # Antigravity suggested a handoff to @codex; must remain PENDING (never auto-run!)
                state = coord.chat_room.get_room_messages(room_id)
                self.assertEqual(len(state["handoffs"]), 1)
                hof = state["handoffs"][0]
                self.assertEqual(hof["status"], "pending")
                self.assertEqual(hof["target_agent"], "codex")
                # Raw [HANDOFF ...] tag stripped from visible message
                agy_msg = [m for m in state["messages"] if m["sender_id"] == "antigravity"][0]
                self.assertNotIn("[HANDOFF", agy_msg["content"])

                # Approve handoff -> dispatches exactly 1 new codex message
                approved = coord.chat_room.approve_handoff(hof["handoff_id"])
                self.assertEqual(approved["handoff"]["status"], "approved")
                msgs2 = _wait_all_messages_terminal(coord, room_id, 6)
                self.assertEqual(len(msgs2), 6)
                self.assertEqual(msgs2[-1]["sender_id"], "codex")
                self.assertEqual(msgs2[-1]["status"], "completed")
            finally:
                coord.shutdown()

    def test_workspace_write_mentions_serialize_and_audit_git_diff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws = base / "repo"
            _init_git_repo(ws)
            cfg = load_bridge_config(config_path=base / "data" / "bridge.toml", create_default=True)
            cfg.allowed_workspaces = [str(ws)]
            events: list[str] = []
            coord = BridgeCoordinator(
                config=cfg,
                adapters={
                    "codex": _RecordingAdapter("codex", "Codex", delay=0.08, write_file_name="from_codex.txt", events_log=events),
                    "claude": _RecordingAdapter("claude", "Claude Code", delay=0.05, write_file_name="from_claude.txt", events_log=events),
                },
            )
            try:
                room_id = coord.chat_room.ensure_default_room()["room_id"]
                # @all must be rejected in workspace-write mode
                with self.assertRaises(ValueError):
                    coord.chat_room.send_message(room_id=room_id, content="@all edit everything", mode="workspace-write")

                # Mention @codex then @claude in workspace-write mode -> MUST run strictly serially
                coord.chat_room.send_message(
                    room_id=room_id,
                    content="@codex create file A, then @claude create file B",
                    mode="workspace-write",
                )
                msgs = _wait_all_messages_terminal(coord, room_id, 3)
                self.assertEqual(
                    events,
                    [
                        "start:codex:workspace-write",
                        "end:codex:workspace-write",
                        "start:claude:workspace-write",
                        "end:claude:workspace-write",
                    ],
                )
                agent_msgs = [m for m in msgs if m["sender_type"] == "agent"]
                self.assertEqual(len(agent_msgs), 2)
                self.assertTrue(all(m["diff_files_count"] >= 1 for m in agent_msgs))
                self.assertTrue(all(m["task_id"] for m in agent_msgs))
            finally:
                coord.shutdown()

    def test_http_endpoints_for_chat_and_custom_agents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws = base / "repo"
            _init_git_repo(ws)
            cfg = load_bridge_config(config_path=base / "data" / "bridge.toml", create_default=True)
            cfg.allowed_workspaces = [str(ws)]
            coord = BridgeCoordinator(
                config=cfg,
                adapters={
                    "antigravity": _RecordingAdapter("antigravity", "Antigravity", delay=0.02),
                    "codex": _RecordingAdapter("codex", "Codex", delay=0.02),
                },
            )
            srv = create_console_server(coord, host="127.0.0.1", port=0)
            port = srv.server_address[1]
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            os.environ["TEST_DS_ENV"] = "secret-not-persisted"
            try:
                def _req(method: str, path: str, body: dict | None = None) -> dict:
                    data = json.dumps(body).encode("utf-8") if body is not None else None
                    headers = {"Content-Type": "application/json"} if data is not None else {}
                    r = Request(f"http://127.0.0.1:{port}{path}", data=data, headers=headers, method=method)
                    with urlopen(r, timeout=5.0) as resp:
                        return json.loads(resp.read().decode("utf-8"))

                # Create custom API agent via HTTP
                created = _req(
                    "POST",
                    "/api/agents/custom",
                    {
                        "handle": "deepseek",
                        "display_name": "DeepSeek R1",
                        "provider_type": "openai_compatible",
                        "base_url": "https://api.deepseek.com",
                        "model": "deepseek-reasoner",
                        "api_key_env": "TEST_DS_ENV",
                    },
                )
                self.assertEqual(created["handle"], "deepseek")
                self.assertTrue(created["env_configured"])
                self.assertNotIn("secret-not-persisted", json.dumps(created))

                listed = _req("GET", "/api/agents/custom")
                self.assertEqual(listed["count"], 1)

                rooms = _req("GET", "/api/chat/rooms")
                self.assertGreaterEqual(len(rooms["rooms"]), 1)
                handles = [m["handle"] for m in rooms["members"]]
                self.assertIn("deepseek", handles)

                # Send chat message via HTTP
                room_id = rooms["rooms"][0]["room_id"]
                sent = _req("POST", f"/api/chat/rooms/{room_id}/send", {"content": "@agy hello", "mode": "read-only"})
                self.assertEqual(len(sent["agent_messages"]), 1)
                _wait_all_messages_terminal(coord, room_id, 2)
                fetched = _req("GET", f"/api/chat/rooms/{room_id}/messages")
                self.assertEqual(len(fetched["messages"]), 2)

                # Favorite, rename, and delete a room (audit records must stay intact)
                room2 = _req("POST", "/api/chat/rooms", {"title": "Temp Room", "default_mode": "read-only"})
                renamed = _req("POST", f"/api/chat/rooms/{room2['room_id']}/settings", {"title": "Renamed Room", "favorite": True})
                self.assertEqual(renamed["title"], "Renamed Room")
                self.assertTrue(renamed["favorite"])
                del_room = _req("DELETE", f"/api/chat/rooms/{room2['room_id']}")
                self.assertTrue(del_room["deleted"])
                audit = _req("GET", "/api/audit?limit=20")
                self.assertTrue(any(e["event_type"] == "chat_room_deleted" for e in audit["events"]))

                # Delete custom agent via HTTP
                deleted = _req("DELETE", f"/api/agents/custom/{created['agent_id']}")
                self.assertTrue(deleted["deleted"])
            finally:
                os.environ.pop("TEST_DS_ENV", None)
                srv.shutdown()
                srv.server_close()
                coord.shutdown()


if __name__ == "__main__":
    unittest.main()
