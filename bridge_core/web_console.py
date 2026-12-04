"""Localhost-only HTTP server for the Unified Dual-Agent Bridge Console UI.

Security guarantee: All UI actions route strictly through BridgeCoordinator APIs;
this server NEVER executes arbitrary shell commands or bypasses PermissionManager.
"""

from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from bridge_core.coordinator import BridgeCoordinator


UI_BUNDLE_PATH = Path(__file__).resolve().parent.parent / "ui" / "dist" / "bridge-dashboard.html"


def create_console_server(
    coordinator: BridgeCoordinator,
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> ThreadingHTTPServer:
    """Create a localhost-only ThreadingHTTPServer exposing Bridge Console UI + JSON API."""
    if host not in {"127.0.0.1", "localhost"}:
        raise ValueError("Bridge Console HTTP server only binds to localhost (127.0.0.1).")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            coordinator.logger.info("UI HTTP %s - %s", self.address_string(), format % args)

        def _send_json(self, code: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _send_html(self, html: str) -> None:
            raw = html.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or "0")
            if length <= 0 or length > 256 * 1024:
                return {}
            body = self.rfile.read(length)
            data = json.loads(body.decode("utf-8"))
            return data if isinstance(data, dict) else {}

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)
            try:
                if path in {"/", "/index.html"}:
                    if not UI_BUNDLE_PATH.is_file():
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": f"UI bundle missing: {UI_BUNDLE_PATH}"})
                        return
                    self._send_html(UI_BUNDLE_PATH.read_text(encoding="utf-8"))
                    return
                if path == "/api/status":
                    refresh = qs.get("refresh", ["0"])[0] in {"1", "true", "yes"}
                    self._send_json(HTTPStatus.OK, coordinator.get_status(refresh_agents=refresh))
                    return
                if path == "/api/quotas":
                    force = qs.get("force", ["0"])[0] in {"1", "true", "yes"}
                    self._send_json(HTTPStatus.OK, coordinator.get_dual_quota_and_models(force=force))
                    return
                if path == "/api/tasks":
                    limit = int(qs.get("limit", ["50"])[0])
                    self._send_json(HTTPStatus.OK, coordinator.get_task_history(limit=limit))
                    return
                if path.startswith("/api/tasks/") and path.endswith("/diff"):
                    tid = path.split("/")[3]
                    self._send_json(HTTPStatus.OK, coordinator.get_diff(tid))
                    return
                if path.startswith("/api/tasks/"):
                    tid = path.split("/")[3]
                    self._send_json(HTTPStatus.OK, coordinator.get_result(tid))
                    return
                if path == "/api/approvals":
                    include_resolved = qs.get("all", ["0"])[0] in {"1", "true", "yes"}
                    self._send_json(HTTPStatus.OK, coordinator.pending_approvals(include_resolved=include_resolved))
                    return
                if path == "/api/audit":
                    limit = int(qs.get("limit", ["100"])[0])
                    task_id = qs.get("task_id", [None])[0]
                    self._send_json(HTTPStatus.OK, coordinator.get_audit_log(task_id=task_id, limit=limit))
                    return
                if path == "/api/agents/custom":
                    self._send_json(HTTPStatus.OK, coordinator.list_custom_agents())
                    return
                if path == "/api/chat/rooms":
                    self._send_json(HTTPStatus.OK, coordinator.chat_room.list_rooms())
                    return
                if path.startswith("/api/chat/rooms/") and path.endswith("/messages"):
                    room_id = path.split("/")[4]
                    limit = int(qs.get("limit", ["80"])[0])
                    self._send_json(HTTPStatus.OK, coordinator.chat_room.get_room_messages(room_id, limit=limit))
                    return
                if path.startswith("/api/chat/rooms/") and path.endswith("/context"):
                    room_id = path.split("/")[4]
                    agent_id = qs.get("agent", [None])[0]
                    self._send_json(HTTPStatus.OK, coordinator.context_manager.inspect_room_context(room_id, agent_id=agent_id))
                    return
                if path.startswith("/api/chat/rooms/") and path.endswith("/context/history"):
                    room_id = path.split("/")[4]
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "room_id": room_id,
                            "summaries": coordinator.store.list_room_summaries(room_id, limit=20),
                            "usage": coordinator.store.list_context_usage(room_id=room_id, limit=30),
                        },
                    )
                    return
                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Not found: {path}"})
            except (ValueError, PermissionError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json_body()
                if path == "/api/leader":
                    leader = str(body.get("leader") or "")
                    self._send_json(HTTPStatus.OK, coordinator.select_leader(leader, initiated_by="user"))
                    return
                if path == "/api/model":
                    res = coordinator.set_agent_model(
                        agent_id=str(body.get("agent_id") or ""),
                        model=body.get("model"),
                        reasoning_effort=body.get("reasoning_effort"),
                    )
                    self._send_json(HTTPStatus.OK, res)
                    return
                if path == "/api/approvals/respond":
                    res = coordinator.respond_approval(
                        approval_id=str(body.get("approval_id") or ""),
                        decision=str(body.get("decision") or ""),
                        reason=body.get("reason"),
                    )
                    self._send_json(HTTPStatus.OK, res)
                    return
                if path == "/api/tasks/cancel":
                    res = coordinator.cancel_task(str(body.get("task_id") or ""))
                    self._send_json(HTTPStatus.OK, res)
                    return
                if path == "/api/delegate":
                    res = coordinator.delegate_task(
                        target=str(body.get("target") or ""),
                        workspace=str(body.get("workspace") or ""),
                        prompt=str(body.get("prompt") or ""),
                        mode=body.get("mode") or "workspace-write",
                        timeout_sec=float(body["timeout_sec"]) if body.get("timeout_sec") else None,
                        model=body.get("model") or None,
                        reasoning_effort=body.get("reasoning_effort") or None,
                        test_command=body.get("test_command") or None,
                        sync_wait_sec=0.0,
                    )
                    self._send_json(HTTPStatus.OK, res)
                    return
                if path == "/api/rework":
                    res = coordinator.request_rework(
                        task_id=str(body.get("task_id") or ""),
                        failure_reason=str(body.get("failure_reason") or ""),
                        acceptance_criteria=str(body.get("acceptance_criteria") or ""),
                        test_command=body.get("test_command") or None,
                        sync_wait_sec=0.0,
                    )
                    self._send_json(HTTPStatus.OK, res)
                    return
                if path == "/api/agents/custom":
                    res = coordinator.upsert_custom_agent(
                        agent_id=body.get("agent_id") or None,
                        handle=str(body.get("handle") or ""),
                        display_name=str(body.get("display_name") or ""),
                        provider_type=str(body.get("provider_type") or "openai_compatible"),
                        base_url=str(body.get("base_url") or ""),
                        model=str(body.get("model") or ""),
                        api_key_env=str(body.get("api_key_env") or ""),
                        system_prompt=body.get("system_prompt") or None,
                        enabled=bool(body.get("enabled", True)),
                    )
                    self._send_json(HTTPStatus.OK, res)
                    return
                if path.startswith("/api/agents/custom/") and path.endswith("/test"):
                    aid = path.split("/")[4]
                    self._send_json(HTTPStatus.OK, coordinator.test_custom_agent(aid))
                    return
                if path == "/api/chat/rooms":
                    res = coordinator.chat_room.create_room(
                        title=str(body.get("title") or ""),
                        workspace_path=body.get("workspace_path") or None,
                        default_mode=str(body.get("default_mode") or "read-only"),
                    )
                    self._send_json(HTTPStatus.OK, res)
                    return
                if path.startswith("/api/chat/rooms/") and path.endswith("/settings"):
                    room_id = path.split("/")[4]
                    res = coordinator.chat_room.update_room(
                        room_id,
                        title=body.get("title"),
                        workspace_path=body.get("workspace_path") if "workspace_path" in body else None,
                        default_mode=body.get("default_mode"),
                        favorite=bool(body["favorite"]) if "favorite" in body else None,
                    )
                    self._send_json(HTTPStatus.OK, res)
                    return
                if path.startswith("/api/chat/rooms/") and path.endswith("/send"):
                    room_id = path.split("/")[4]
                    res = coordinator.chat_room.send_message(
                        room_id=room_id,
                        content=str(body.get("content") or ""),
                        mode=body.get("mode") or None,
                        workspace_path=body.get("workspace_path") if "workspace_path" in body else None,
                        context_mode=body.get("context_mode") or None,
                    )
                    self._send_json(HTTPStatus.OK, res)
                    return
                if path.startswith("/api/chat/rooms/") and path.endswith("/context/compact"):
                    room_id = path.split("/")[4]
                    res = coordinator.context_manager.compact_room(
                        room_id,
                        reason=str(body.get("reason") or "manual"),
                        force=bool(body.get("force", True)),
                    )
                    self._send_json(HTTPStatus.OK, res)
                    return
                if path.startswith("/api/chat/rooms/") and path.endswith("/context/mode"):
                    room_id = path.split("/")[4]
                    mode = str(body.get("context_mode") or body.get("mode") or "balanced").strip().lower()
                    updated = coordinator.chat_room.update_room(room_id, context_mode=mode)
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "room": updated,
                            "context": coordinator.context_manager.inspect_room_context(room_id),
                        },
                    )
                    return
                if path.startswith("/api/chat/messages/") and path.endswith("/cancel"):
                    mid = path.split("/")[4]
                    self._send_json(HTTPStatus.OK, coordinator.chat_room.cancel_message(mid))
                    return
                if path.startswith("/api/chat/handoffs/") and path.endswith("/approve"):
                    hid = path.split("/")[4]
                    self._send_json(HTTPStatus.OK, coordinator.chat_room.approve_handoff(hid))
                    return
                if path.startswith("/api/chat/handoffs/") and path.endswith("/dismiss"):
                    hid = path.split("/")[4]
                    self._send_json(HTTPStatus.OK, coordinator.chat_room.dismiss_handoff(hid))
                    return
                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Not found: {path}"})
            except (ValueError, PermissionError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

        def do_DELETE(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                if path.startswith("/api/agents/custom/"):
                    aid = path.split("/")[4]
                    self._send_json(HTTPStatus.OK, coordinator.delete_custom_agent(aid))
                    return
                if path.startswith("/api/chat/rooms/"):
                    rid = path.split("/")[4]
                    self._send_json(HTTPStatus.OK, coordinator.chat_room.delete_room(rid))
                    return
                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Not found: {path}"})
            except (ValueError, PermissionError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

    return ThreadingHTTPServer((host, port), Handler)
