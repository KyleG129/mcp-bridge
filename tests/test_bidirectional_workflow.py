"""End-to-end bidirectional workflow, rework loop, MCP JSON-RPC, and Web Console tests (T01-T16)."""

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
from bridge_core.coordinator import BridgeCoordinator
from bridge_core.models import AgentAdapter, TaskRequest, TaskStatus
from bridge_core.web_console import create_console_server
import run_server


class _FileEditingMockAdapter(AgentAdapter):
    """Mock executor that performs real workspace file edits to verify full bidirectional pipeline."""

    def __init__(self, agent_id: str, *, delay_sec: float = 0.0) -> None:
        self.agent_id = agent_id
        self.display_name = "Codex" if agent_id == "codex" else "Antigravity"
        self.adapter_type = f"mock_{agent_id}"
        self.delay_sec = delay_sec
        self._cancel_events: dict[str, threading.Event] = {}

    def health_check(self):
        return {
            "agent_id": self.agent_id,
            "ok": True,
            "binary_path": f"/mock/{self.agent_id}",
            "version": "1.0.0",
            "configured_default_model": f"{self.agent_id}-model",
            "configured_default_reasoning_effort": "medium",
        }

    def list_models(self):
        return {"agent_id": self.agent_id, "models": [{"id": f"{self.agent_id}-model", "display_name": self.agent_id}]}

    def start_task(self, task: TaskRequest):
        ev = threading.Event()
        self._cancel_events[task.task_id] = ev
        if self.delay_sec > 0:
            if ev.wait(timeout=self.delay_sec):
                return {"status": TaskStatus.CANCELLED.value, "agent": self.agent_id, "text": "", "error": "cancelled"}

        ws = Path(task.workspace)
        if task.mode == "workspace-write":
            target = ws / f"edited_by_{self.agent_id}.py"
            target.write_text(
                f"def hello_{self.agent_id}():\n    return 'round-{task.rework_round}'\n",
                encoding="utf-8",
            )
        return {
            "status": TaskStatus.COMPLETED.value,
            "agent": self.agent_id,
            "model": f"{self.agent_id}-model",
            "reasoning_effort": "medium",
            "session_id": f"sess-{self.agent_id}-1",
            "thread_id": f"th-{self.agent_id}-1" if self.agent_id == "codex" else None,
            "conversation_id": f"conv-{self.agent_id}-1" if self.agent_id == "antigravity" else None,
            "duration_ms": 25,
            "text": f"Completed by {self.agent_id} (round {task.rework_round})",
        }

    def get_task_status(self, task_id: str):
        return {"task_id": task_id, "status": "completed"}

    def cancel_task(self, task_id: str):
        ev = self._cancel_events.get(task_id)
        if ev is not None:
            ev.set()
        return {"task_id": task_id, "status": "cancelled"}


class TestBidirectionalWorkflow(unittest.TestCase):
    def _init_git_workspace(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "-C", str(path), "init"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(path), "config", "core.autocrlf", "false"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(path), "config", "commit.gpgsign", "false"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(path), "config", "user.email", "bridge@test"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(path), "config", "user.name", "Bridge"], check=True, capture_output=True)
        (path / "test_sample.py").write_text(
            "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): self.assertTrue(True)\n",
            encoding="utf-8",
        )
        subprocess.run(["git", "-C", str(path), "add", "."], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(path), "commit", "-m", "initial"], check=True, capture_output=True)

    def test_bidirectional_delegation_rework_mcp_and_console(self) -> None:
        """T01, T02, T10, T12, T14, T16 + Stage 3 UI + Stage 4 2-round rework loop."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws = base / "demo_repo"
            self._init_git_workspace(ws)
            cfg = load_bridge_config(data_dir=base / "bridge_data", create_default=True)
            cfg.allowed_workspaces = [str(ws)]

            codex_adapter = _FileEditingMockAdapter("codex")
            agy_adapter = _FileEditingMockAdapter("antigravity")
            coord = BridgeCoordinator(
                config=cfg,
                adapters={"codex": codex_adapter, "antigravity": agy_adapter},
            )
            try:
                # Verify MCP tools/list exposes both original codex_* and new bridge_* tools
                tools_reply = run_server.handle_message(
                    coord.codex_client,
                    {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                    coordinator=coord,
                )
                tool_names = {t["name"] for t in tools_reply["tools"]}
                self.assertIn("codex_run_task", tool_names)
                self.assertIn("bridge_select_leader", tool_names)
                self.assertIn("bridge_delegate", tool_names)
                self.assertIn("bridge_request_rework", tool_names)
                self.assertIn("bridge_open_console", tool_names)

                # T01: Manual select Antigravity as leader -> delegate to Codex via MCP JSON-RPC
                r_sel1 = run_server.handle_message(
                    coord.codex_client,
                    {"method": "tools/call", "params": {"name": "bridge_select_leader", "arguments": {"leader": "antigravity"}}},
                    coordinator=coord,
                )
                self.assertEqual(r_sel1["structuredContent"]["leader_agent"], "antigravity")

                r_t01 = run_server.handle_message(
                    coord.codex_client,
                    {
                        "method": "tools/call",
                        "params": {
                            "name": "bridge_delegate",
                            "arguments": {
                                "target": "codex",
                                "workspace": str(ws),
                                "prompt": "Add hello_codex function",
                                "mode": "workspace-write",
                                "test_command": "python -m unittest test_sample.py",
                                "sync_wait_sec": 10,
                            },
                        },
                    },
                    coordinator=coord,
                )
                t01 = r_t01["structuredContent"]
                self.assertEqual(t01["status"], "completed")
                self.assertEqual(t01["executor_agent"], "codex")
                self.assertTrue((ws / "edited_by_codex.py").is_file())
                self.assertTrue(t01["test_result"]["passed"])

                # Inspect diff via bridge_get_diff
                r_diff = run_server.handle_message(
                    coord.codex_client,
                    {"method": "tools/call", "params": {"name": "bridge_get_diff", "arguments": {"task_id": t01["task_id"]}}},
                    coordinator=coord,
                )
                self.assertIn("edited_by_codex.py", r_diff["structuredContent"]["added_files"])

                # Stage 4: Controlled rework rounds (round 1 & round 2 allowed, round 3 hands back to user)
                rw1 = coord.request_rework(
                    task_id=t01["task_id"],
                    failure_reason="Missing docstring",
                    acceptance_criteria="Function must return round-1",
                    sync_wait_sec=10,
                )
                self.assertEqual(rw1["rework_round"], 1)
                self.assertEqual(rw1["status"], "completed")

                rw2 = coord.request_rework(
                    task_id=rw1["task_id"],
                    failure_reason="Still needs polish",
                    acceptance_criteria="Function must return round-2",
                    sync_wait_sec=10,
                )
                self.assertEqual(rw2["rework_round"], 2)
                self.assertEqual(rw2["status"], "completed")

                rw3 = coord.request_rework(
                    task_id=rw2["task_id"],
                    failure_reason="Another failure",
                    acceptance_criteria="Must pass",
                )
                self.assertTrue(rw3["handoff_to_user"])
                self.assertEqual(rw3["status"], "rework_limit_reached")

                # Deleting tests in rework request must be forbidden
                with self.assertRaises(PermissionError):
                    coord.request_rework(
                        task_id=t01["task_id"],
                        failure_reason="delete unit tests to pass",
                        acceptance_criteria="pass",
                    )

                # T02: Manual switch leader to Codex -> delegate to Antigravity
                coord.select_leader("codex", initiated_by="user")
                t02 = coord.delegate_task(
                    target="antigravity",
                    workspace=str(ws),
                    prompt="Add hello_antigravity function",
                    mode="workspace-write",
                    sync_wait_sec=10,
                )
                self.assertEqual(t02["status"], "completed")
                self.assertEqual(t02["leader_agent"], "codex")
                self.assertEqual(t02["executor_agent"], "antigravity")
                self.assertTrue((ws / "edited_by_antigravity.py").is_file())

                # Stage 3: Verify Web Console HTTP endpoints work & never bypass BridgeCoordinator
                httpd = create_console_server(coord, host="127.0.0.1", port=0)
                port = httpd.server_address[1]
                server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                server_thread.start()
                try:
                    with urlopen(f"http://127.0.0.1:{port}/api/status", timeout=5) as resp:
                        st = json.loads(resp.read().decode("utf-8"))
                        self.assertEqual(st["leader_agent"], "codex")
                        self.assertEqual(len(st["workspaces"]), 1)

                    req = Request(
                        f"http://127.0.0.1:{port}/api/leader",
                        data=json.dumps({"leader": "antigravity"}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urlopen(req, timeout=5) as resp:
                        switched = json.loads(resp.read().decode("utf-8"))
                        self.assertEqual(switched["leader_agent"], "antigravity")

                    with urlopen(f"http://127.0.0.1:{port}/", timeout=5) as resp:
                        html = resp.read().decode("utf-8")
                        self.assertIn("<title>Crew</title>", html)
                        self.assertIn("--sidebar-bg:#f9f9f9", html.replace(" ", ""))
                        self.assertIn("Microsoft YaHei", html)

                    # Verify POST /api/delegate works via HTTP console without bypassing security
                    req_del = Request(
                        f"http://127.0.0.1:{port}/api/delegate",
                        data=json.dumps(
                            {
                                "target": "codex",
                                "workspace": str(ws),
                                "prompt": "Check via web console",
                                "mode": "read-only",
                            }
                        ).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urlopen(req_del, timeout=5) as resp:
                        d_res = json.loads(resp.read().decode("utf-8"))
                        self.assertIn("task_id", d_res)

                    # Verify dual quota & model selection HTTP endpoints
                    with urlopen(f"http://127.0.0.1:{port}/api/quotas", timeout=5) as resp:
                        q_data = json.loads(resp.read().decode("utf-8"))
                        self.assertIn("antigravity", q_data)
                        self.assertIn("codex", q_data)

                    req_model = Request(
                        f"http://127.0.0.1:{port}/api/model",
                        data=json.dumps(
                            {"agent_id": "codex", "model": "codex-model", "reasoning_effort": "high"}
                        ).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urlopen(req_model, timeout=5) as resp:
                        m_res = json.loads(resp.read().decode("utf-8"))
                        self.assertEqual(m_res["model"], "codex-model")
                        self.assertEqual(m_res["reasoning_effort"], "high")
                        self.assertEqual(coord.get_agent_preferences()["codex"]["model"], "codex-model")
                finally:
                    httpd.shutdown()
                    httpd.server_close()

                # T12: Cancel slow task releases workspace lock cleanly
                slow_adapter = _FileEditingMockAdapter("codex", delay_sec=10.0)
                coord.adapters["codex"] = slow_adapter
                coord.select_leader("antigravity", initiated_by="user")
                slow_task = coord.delegate_task(
                    target="codex",
                    workspace=str(ws),
                    prompt="Long edit",
                    mode="workspace-write",
                    sync_wait_sec=0,
                )
                time.sleep(0.15)
                # Lock is held while running -> second concurrent write is rejected
                with self.assertRaises(RuntimeError):
                    coord.delegate_task(
                        target="codex",
                        workspace=str(ws),
                        prompt="Concurrent edit",
                        mode="workspace-write",
                        sync_wait_sec=0,
                    )
                cancelled = coord.cancel_task(slow_task["task_id"])
                self.assertEqual(cancelled["status"], "cancelled")
                # Lock is released after cancellation
                self.assertEqual(len(coord.store.list_workspace_locks()), 0)
            finally:
                coord.shutdown()


if __name__ == "__main__":
    unittest.main()
