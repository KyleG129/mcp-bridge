"""Multi-Agent Group Chat (@mention Room) engine built on BridgeCoordinator.

Design guarantees:
- Read-only mentions and custom API models execute in parallel.
- Workspace-write CLI mentions execute serially in mention order through BridgeCoordinator's
  cross-process WorkspaceLockManager, PermissionManager, and GitAuditor (never auto-commits).
- Cross-agent handoffs suggested via [HANDOFF ...] are NEVER auto-executed; they remain pending
  until explicitly approved by the user.
"""

from __future__ import annotations

import re
import threading
import time
from typing import TYPE_CHECKING, Any

from bridge_core.context_manager import (
    VALID_CONTEXT_MODES,
    build_handoff_brief,
    estimate_tokens,
    extract_actual_token_usage,
    is_context_overflow_error,
)
from bridge_core.models import TaskMode, TaskStatus
from bridge_core.permission_manager import redact_secrets

if TYPE_CHECKING:
    from bridge_core.coordinator import BridgeCoordinator


_MENTION_RE = re.compile(r"(?<![A-Za-z0-9_])@([A-Za-z0-9][A-Za-z0-9_-]{0,23})")
_HANDOFF_RE = re.compile(
    r"\[HANDOFF\s+target=[\"']?@?([A-Za-z0-9][A-Za-z0-9_-]{0,23})[\"']?(?:\s+mode=[\"']?(read-only|workspace-write)[\"']?)?\s*\](.*?)\[/HANDOFF\]",
    re.IGNORECASE | re.DOTALL,
)

_BUILTIN_ALIASES: dict[str, tuple[str, ...]] = {
    "antigravity": ("antigravity", "agy", "gemini"),
    "codex": ("codex", "gpt"),
    "claude": ("claude", "claudecode", "claude-code"),
    "workbuddy": ("workbuddy", "codebuddy", "wb"),
}


def extract_handoffs(
    text: str,
    *,
    from_agent: str,
    handle_to_agent: dict[str, str],
    max_items: int = 2,
) -> tuple[str, list[dict[str, str]]]:
    """Extract optional [HANDOFF ...] suggestions and return (cleaned_text, handoffs)."""
    found: list[dict[str, str]] = []

    def _collect(match: re.Match[str]) -> str:
        raw_target = match.group(1).strip().lower()
        raw_mode = (match.group(2) or "read-only").strip().lower()
        prompt = match.group(3).strip()
        target_agent = handle_to_agent.get(raw_target)
        if (
            target_agent
            and target_agent != from_agent
            and prompt
            and len(found) < max_items
        ):
            found.append(
                {
                    "target_agent": target_agent,
                    "suggested_mode": raw_mode if raw_mode in {"read-only", "workspace-write"} else "read-only",
                    "suggested_prompt": redact_secrets(prompt)[:1500],
                }
            )
        return ""

    cleaned = _HANDOFF_RE.sub(_collect, text or "").strip()
    return cleaned, found


class ChatRoomManager:
    """Orchestrates multi-agent group chat rooms, @mention routing, and confirmed handoffs."""

    def __init__(self, coordinator: BridgeCoordinator) -> None:
        self.coordinator = coordinator
        self._lock = threading.Lock()
        self._room_write_locks: dict[str, threading.Lock] = {}

    def _write_lock_for_room(self, room_id: str) -> threading.Lock:
        with self._lock:
            lk = self._room_write_locks.get(room_id)
            if lk is None:
                lk = threading.Lock()
                self._room_write_locks[room_id] = lk
            return lk

    def list_members(self, *, refresh: bool = False) -> list[dict[str, Any]]:
        """Return all mentionable agents (built-in CLI + enabled custom API)."""
        agents = self.coordinator.list_agents(refresh=refresh)["agents"]
        prefs = self.coordinator.get_agent_preferences()
        members: list[dict[str, Any]] = []
        for item in agents:
            aid = item["agent_id"]
            if not item.get("enabled", True):
                continue
            handle = str(item.get("handle") or aid).lower()
            aliases = list(_BUILTIN_ALIASES.get(aid, (handle,)))
            if handle not in aliases:
                aliases.insert(0, handle)
            members.append(
                {
                    "agent_id": aid,
                    "handle": handle,
                    "aliases": aliases,
                    "display_name": item["display_name"],
                    "agent_kind": item.get("agent_kind") or ("api" if item.get("adapter_type") == "custom_api" else "cli"),
                    "can_write_workspace": bool(item.get("can_write_workspace", True)),
                    "online": bool(item.get("ok")),
                    "version": item.get("version"),
                    "selected_model": prefs.get(aid, {}).get("model") or item.get("model"),
                    "provider_type": item.get("provider_type"),
                    "api_key_env": item.get("api_key_env"),
                    "env_configured": item.get("env_configured"),
                }
            )
        return members

    def _build_handle_map(self, members: list[dict[str, Any]]) -> dict[str, str]:
        mapping: dict[str, str] = {}
        for m in members:
            aid = m["agent_id"]
            mapping[aid.lower()] = aid
            mapping[str(m["handle"]).lower()] = aid
            for alias in m.get("aliases") or []:
                mapping.setdefault(str(alias).lower(), aid)
        return mapping

    def ensure_default_room(self) -> dict[str, Any]:
        rooms = self.coordinator.store.list_chat_rooms()
        if rooms:
            return rooms[0]
        workspaces = self.coordinator.list_workspaces()["workspaces"]
        default_ws = workspaces[0]["canonical_path"] if workspaces else None
        return self.coordinator.store.create_chat_room(
            title="默认协作群",
            workspace_path=default_ws,
            default_mode=TaskMode.READ_ONLY.value,
            room_id="room_default",
        )

    def list_rooms(self) -> dict[str, Any]:
        self.ensure_default_room()
        rooms = self.coordinator.store.list_chat_rooms()
        return {
            "rooms": rooms,
            "members": self.list_members(refresh=False),
        }

    def create_room(
        self,
        *,
        title: str,
        workspace_path: str | None = None,
        default_mode: str = "read-only",
    ) -> dict[str, Any]:
        clean_title = (title or "").strip() or "新建协作群"
        mode = default_mode if default_mode in {TaskMode.READ_ONLY.value, TaskMode.WORKSPACE_WRITE.value} else TaskMode.READ_ONLY.value
        resolved_ws: str | None = None
        if workspace_path and workspace_path.strip():
            self.coordinator._maybe_reload_workspaces()
            _, resolved_ws = self.coordinator.workspace_guard.resolve_workspace(workspace_path.strip())
        return self.coordinator.store.create_chat_room(
            title=clean_title[:80],
            workspace_path=resolved_ws,
            default_mode=mode,
        )

    def update_room(
        self,
        room_id: str,
        *,
        title: str | None = None,
        workspace_path: str | None = None,
        default_mode: str | None = None,
        context_mode: str | None = None,
        favorite: bool | None = None,
    ) -> dict[str, Any]:
        room = self.coordinator.store.get_chat_room(room_id)
        if room is None:
            raise ValueError(f"Unknown room_id: {room_id}")
        resolved_ws: str | None = None
        clear_ws = False
        if workspace_path is not None:
            if not workspace_path.strip():
                clear_ws = True
            else:
                self.coordinator._maybe_reload_workspaces()
                _, resolved_ws = self.coordinator.workspace_guard.resolve_workspace(workspace_path.strip())
        if default_mode is not None and default_mode not in {TaskMode.READ_ONLY.value, TaskMode.WORKSPACE_WRITE.value}:
            raise ValueError("default_mode must be 'read-only' or 'workspace-write'.")
        if context_mode is not None and context_mode not in VALID_CONTEXT_MODES:
            raise ValueError("context_mode must be 'light', 'balanced', or 'deep'.")
        updated = self.coordinator.store.update_chat_room(
            room_id,
            title=title.strip()[:80] if isinstance(title, str) and title.strip() else None,
            workspace_path=resolved_ws,
            clear_workspace=clear_ws,
            default_mode=default_mode,
            context_mode=context_mode,
            favorite=favorite,
        )
        assert updated is not None
        return updated

    def delete_room(self, room_id: str) -> dict[str, Any]:
        room = self.coordinator.store.get_chat_room(room_id)
        if room is None:
            raise ValueError(f"Unknown room_id: {room_id}")
        deleted = self.coordinator.store.delete_chat_room(room_id)
        self.coordinator.store.append_audit_event(
            event_type="chat_room_deleted",
            details={"room_id": room_id, "title": room.get("title")},
        )
        self.ensure_default_room()
        return {"deleted": deleted, "room_id": room_id}

    def get_room_messages(self, room_id: str, *, limit: int = 80) -> dict[str, Any]:
        room = self.coordinator.store.get_chat_room(room_id)
        if room is None:
            raise ValueError(f"Unknown room_id: {room_id}")
        messages = self.coordinator.store.list_chat_messages(room_id, limit=limit)
        handoffs = self.coordinator.store.list_chat_handoffs(room_id)
        return {
            "room": room,
            "messages": messages,
            "handoffs": handoffs,
            "members": self.list_members(refresh=False),
        }

    def parse_mentions(
        self,
        content: str,
        *,
        members: list[dict[str, Any]],
        mode: str,
    ) -> list[dict[str, Any]]:
        """Parse ordered unique target member dicts from @mentions in user content."""
        raw_tokens = [m.group(1).lower() for m in _MENTION_RE.finditer(content or "")]
        if not raw_tokens:
            raise ValueError("请在消息中使用 @成员（例如 @antigravity、@codex、@claude）指定至少一个响应者。")

        by_id = {m["agent_id"]: m for m in members}
        handle_map = self._build_handle_map(members)

        targets: list[dict[str, Any]] = []
        seen: set[str] = set()

        for tok in raw_tokens:
            if tok == "all":
                if mode == TaskMode.WORKSPACE_WRITE.value:
                    raise ValueError("@all 仅允许在「只读讨论」模式下使用；写入代码时请明确 @ 具体成员。")
                online_members = [m for m in members if m.get("online")]
                expand = online_members or list(members)
                for item in expand:
                    if item["agent_id"] not in seen:
                        seen.add(item["agent_id"])
                        targets.append(item)
                continue

            aid = handle_map.get(tok)
            if aid and aid in by_id and aid not in seen:
                seen.add(aid)
                targets.append(by_id[aid])

        if not targets:
            available = ", ".join(f"@{m['handle']}" for m in members)
            raise ValueError(f"未识别到有效成员，请使用以下句柄之一：{available}")
        return targets

    def _execute_single_member(
        self,
        *,
        room: dict[str, Any],
        message_id: str,
        target: dict[str, Any],
        prompt: str,
        breakdown: dict[str, Any],
        user_content: str,
        members: list[dict[str, Any]],
        effective_mode: str,
        workspace_path: str | None,
        handle_map: dict[str, str],
        serialize_write: bool,
    ) -> None:
        t0 = time.monotonic()
        aid = target["agent_id"]
        is_api = target.get("agent_kind") == "api"

        def _invoke(current_prompt: str) -> dict[str, Any]:
            return self.coordinator.run_direct_agent_task(
                agent_id=aid,
                workspace=workspace_path,
                prompt=current_prompt,
                mode=effective_mode,
                initiated_by="group_chat",
                lock_wait_timeout_sec=120.0 if effective_mode == TaskMode.WORKSPACE_WRITE.value else 0.0,
                on_task_created=lambda tid: self.coordinator.store.update_chat_message(message_id, task_id=tid),
                progress_hook=lambda note: self.coordinator.store.update_chat_message(
                    message_id,
                    content=note if not self.coordinator.store.get_chat_message(message_id)["content"] else self.coordinator.store.get_chat_message(message_id)["content"],
                ),
            )

        def _run_core() -> None:
            self.coordinator.store.update_chat_message(
                message_id,
                status=TaskStatus.RUNNING.value,
                content="",
            )
            active_breakdown = dict(breakdown)
            try:
                res = _invoke(prompt)
                err_msg = res.get("error_message") or res.get("error")
                status = str(res.get("status") or TaskStatus.COMPLETED.value)

                # Safe single-retry overflow recovery ONLY for read-only Custom API agents (spec §13.1).
                # NEVER auto-retry uncertain CLI workspace-write tasks!
                if (
                    is_api
                    and effective_mode == TaskMode.READ_ONLY.value
                    and status == TaskStatus.FAILED.value
                    and is_context_overflow_error(str(err_msg or ""))
                ):
                    self.coordinator.context_manager.compact_room(
                        room["room_id"],
                        reason="api_context_overflow_retry",
                        force=True,
                    )
                    refreshed_msgs = self.coordinator.store.list_chat_messages(room["room_id"], limit=40)
                    retry_shared = self.coordinator.context_manager.build_shared_room_context(
                        room=room,
                        recent_messages=refreshed_msgs,
                        workspace_path=workspace_path,
                        context_mode="light",
                    )
                    retry_assembled = self.coordinator.context_manager.assemble_prompt(
                        shared=retry_shared,
                        target=target,
                        members=members,
                        user_content=user_content,
                        effective_mode=effective_mode,
                    )
                    active_breakdown = dict(retry_assembled["breakdown"])
                    active_breakdown["compaction_applied"] = True
                    active_breakdown["compaction_reason"] = "api_context_overflow_retry"
                    res = _invoke(retry_assembled["prompt"])
                    err_msg = res.get("error_message") or res.get("error")
                    status = str(res.get("status") or TaskStatus.COMPLETED.value)

                raw_text = str(res.get("result_summary") or res.get("text") or "").strip()
                cleaned_text, handoffs = extract_handoffs(
                    raw_text,
                    from_agent=aid,
                    handle_to_agent=handle_map,
                )
                changed_files = res.get("changed_files") or []
                raw_usage = (res.get("result") or {}).get("token_usage") if isinstance(res.get("result"), dict) else None
                in_actual, out_actual, quality = extract_actual_token_usage(raw_usage)
                out_est = estimate_tokens(raw_text)

                self.coordinator.store.record_context_usage(
                    room_id=room["room_id"],
                    message_id=message_id,
                    task_id=res.get("task_id"),
                    agent_handle=target["handle"],
                    model_used=res.get("model"),
                    context_mode=str(active_breakdown.get("context_mode") or room.get("context_mode") or "balanced"),
                    input_tokens_actual=in_actual,
                    input_tokens_estimated=int(active_breakdown.get("total_estimated") or 0),
                    output_tokens_actual=out_actual,
                    output_tokens_estimated=out_est,
                    breakdown=active_breakdown,
                    token_count_quality=quality,
                    compaction_applied=bool(active_breakdown.get("compaction_applied")),
                    compaction_reason=active_breakdown.get("compaction_reason"),
                )

                self.coordinator.store.update_chat_message(
                    message_id,
                    status=status,
                    task_id=res.get("task_id"),
                    content=cleaned_text or (raw_text if status == TaskStatus.COMPLETED.value else ""),
                    model_used=res.get("model"),
                    error_message=redact_secrets(str(err_msg)) if err_msg else None,
                    diff_files_count=len(changed_files),
                    duration_ms=int((time.monotonic() - t0) * 1000),
                )
                if status == TaskStatus.COMPLETED.value and handoffs:
                    for h in handoffs:
                        self.coordinator.store.create_chat_handoff(
                            room_id=room["room_id"],
                            source_message_id=message_id,
                            from_agent=aid,
                            target_agent=h["target_agent"],
                            suggested_prompt=h["suggested_prompt"],
                            suggested_mode=h["suggested_mode"],
                        )
            except Exception as exc:
                self.coordinator.store.update_chat_message(
                    message_id,
                    status=TaskStatus.FAILED.value,
                    error_message=redact_secrets(str(exc)),
                    duration_ms=int((time.monotonic() - t0) * 1000),
                )

        if serialize_write:
            room_lock = self._write_lock_for_room(room["room_id"])
            with room_lock:
                _run_core()
        else:
            _run_core()

    def _try_handle_slash_command(self, room: dict[str, Any], clean_content: str) -> dict[str, Any] | None:
        """Intercept Crew room slash commands (/context, /compact, /context light|balanced|deep) locally."""
        lower = clean_content.strip().lower()
        room_id = room["room_id"]
        if lower == "/context":
            ctx = self.coordinator.context_manager.inspect_room_context(room_id)
            return {"slash_command": "context", "open_context_inspector": True, "context": ctx}
        if lower in {"/context light", "/context balanced", "/context deep"}:
            mode = lower.split()[1]
            updated = self.update_room(room_id, context_mode=mode)
            ctx = self.coordinator.context_manager.inspect_room_context(room_id)
            return {"slash_command": "context_mode", "context_mode": mode, "room": updated, "context": ctx}
        if lower == "/compact":
            res = self.coordinator.context_manager.compact_room(room_id, reason="slash_compact", force=True)
            ctx = self.coordinator.context_manager.inspect_room_context(room_id)
            return {"slash_command": "compact", "compaction": res, "context": ctx}
        return None

    def send_message(
        self,
        *,
        room_id: str,
        content: str,
        mode: str | None = None,
        workspace_path: str | None = None,
        context_mode: str | None = None,
    ) -> dict[str, Any]:
        room = self.coordinator.store.get_chat_room(room_id)
        if room is None:
            raise ValueError(f"Unknown room_id: {room_id}")
        clean_content = (content or "").strip()
        if not clean_content:
            raise ValueError("消息内容不能为空。")

        # Intercept Crew room slash commands before routing to agents (spec §12.3).
        slash_res = self._try_handle_slash_command(room, clean_content)
        if slash_res is not None:
            return slash_res

        effective_mode = (mode or room.get("default_mode") or TaskMode.READ_ONLY.value).strip()
        if effective_mode not in {TaskMode.READ_ONLY.value, TaskMode.WORKSPACE_WRITE.value}:
            raise ValueError("mode must be 'read-only' or 'workspace-write'.")

        effective_ctx_mode = (context_mode or room.get("context_mode") or "balanced").strip().lower()
        if effective_ctx_mode not in VALID_CONTEXT_MODES:
            effective_ctx_mode = "balanced"

        effective_ws = workspace_path if workspace_path is not None else room.get("workspace_path")
        if effective_ws and effective_ws.strip():
            self.coordinator._maybe_reload_workspaces()
            _, effective_ws = self.coordinator.workspace_guard.resolve_workspace(effective_ws.strip())
        else:
            effective_ws = None

        if effective_mode == TaskMode.WORKSPACE_WRITE.value and not effective_ws:
            raise ValueError("受控写入模式必须先为群聊绑定一个白名单工作区。")

        # Preflight forbidden prompt check
        pcheck = self.coordinator.permission_manager.check_prompt_for_forbidden_intent(clean_content)
        if pcheck.action == "deny":
            self.coordinator.store.append_audit_event(
                event_type="delegation_denied",
                details={"source": "group_chat", "room_id": room_id, "rule": pcheck.matched_rule, "reason": pcheck.reason},
            )
            raise PermissionError(pcheck.reason)

        members = self.list_members(refresh=False)
        targets = self.parse_mentions(clean_content, members=members, mode=effective_mode)
        handle_map = self._build_handle_map(members)

        recent_before = self.coordinator.store.list_chat_messages(room_id, limit=60)
        shared_ctx = self.coordinator.context_manager.build_shared_room_context(
            room=room,
            recent_messages=recent_before,
            workspace_path=effective_ws,
            context_mode=effective_ctx_mode,
        )

        user_msg = self.coordinator.store.create_chat_message(
            room_id=room_id,
            sender_type="user",
            sender_id="user",
            sender_name="You",
            content=redact_secrets(clean_content),
            mentions=[t["handle"] for t in targets],
            mode=effective_mode,
            status=TaskStatus.COMPLETED.value,
        )

        self.coordinator.store.append_audit_event(
            event_type="chat_message_sent",
            details={
                "room_id": room_id,
                "message_id": user_msg["message_id"],
                "targets": [t["agent_id"] for t in targets],
                "mode": effective_mode,
                "context_mode": effective_ctx_mode,
                "workspace": effective_ws,
            },
        )

        dispatched_msgs: list[dict[str, Any]] = []
        write_jobs: list[tuple[dict[str, Any], dict[str, Any], str, dict[str, Any]]] = []
        parallel_jobs: list[tuple[dict[str, Any], dict[str, Any], str, dict[str, Any], str]] = []

        for target in targets:
            target_mode = effective_mode
            if target_mode == TaskMode.WORKSPACE_WRITE.value and not target.get("can_write_workspace", True):
                target_mode = TaskMode.READ_ONLY.value

            agent_msg = self.coordinator.store.create_chat_message(
                room_id=room_id,
                sender_type="agent",
                sender_id=target["agent_id"],
                sender_name=target["display_name"],
                content="",
                mentions=[],
                mode=target_mode,
                status=TaskStatus.QUEUED.value,
                model_used=target.get("selected_model"),
            )
            dispatched_msgs.append(agent_msg)
            assembled = self.coordinator.context_manager.assemble_prompt(
                shared=shared_ctx,
                target=target,
                members=members,
                user_content=clean_content,
                effective_mode=target_mode,
            )

            if target_mode == TaskMode.WORKSPACE_WRITE.value:
                write_jobs.append((agent_msg, target, assembled["prompt"], assembled["breakdown"]))
            else:
                parallel_jobs.append((agent_msg, target, assembled["prompt"], assembled["breakdown"], target_mode))

        for agent_msg, target, prompt, breakdown, target_mode in parallel_jobs:
            threading.Thread(
                target=self._execute_single_member,
                kwargs={
                    "room": room,
                    "message_id": agent_msg["message_id"],
                    "target": target,
                    "prompt": prompt,
                    "breakdown": breakdown,
                    "user_content": clean_content,
                    "members": members,
                    "effective_mode": target_mode,
                    "workspace_path": effective_ws,
                    "handle_map": handle_map,
                    "serialize_write": False,
                },
                name=f"chat-ro-{agent_msg['message_id']}",
                daemon=True,
            ).start()

        if write_jobs:
            def _run_write_sequence() -> None:
                for agent_msg, target, prompt, breakdown in write_jobs:
                    self._execute_single_member(
                        room=room,
                        message_id=agent_msg["message_id"],
                        target=target,
                        prompt=prompt,
                        breakdown=breakdown,
                        user_content=clean_content,
                        members=members,
                        effective_mode=TaskMode.WORKSPACE_WRITE.value,
                        workspace_path=effective_ws,
                        handle_map=handle_map,
                        serialize_write=True,
                    )

            threading.Thread(
                target=_run_write_sequence,
                name=f"chat-wr-{user_msg['message_id']}",
                daemon=True,
            ).start()

        return {
            "user_message": user_msg,
            "agent_messages": dispatched_msgs,
        }

    def approve_handoff(self, handoff_id: str) -> dict[str, Any]:
        handoff = self.coordinator.store.get_chat_handoff(handoff_id)
        if handoff is None:
            raise ValueError(f"Unknown handoff_id: {handoff_id}")
        if handoff["status"] != "pending":
            raise ValueError(f"Handoff '{handoff_id}' is already {handoff['status']}.")

        room = self.coordinator.store.get_chat_room(handoff["room_id"])
        if room is None:
            raise ValueError(f"Unknown room_id: {handoff['room_id']}")

        members = self.list_members(refresh=False)
        by_id = {m["agent_id"]: m for m in members}
        target = by_id.get(handoff["target_agent"])
        if target is None:
            raise ValueError(f"Target agent '{handoff['target_agent']}' is no longer available.")

        effective_mode = handoff["suggested_mode"]
        if effective_mode == TaskMode.WORKSPACE_WRITE.value and not target.get("can_write_workspace", True):
            effective_mode = TaskMode.READ_ONLY.value

        ws = room.get("workspace_path")
        if effective_mode == TaskMode.WORKSPACE_WRITE.value and not ws:
            raise ValueError("该接力需要写入代码，请先为群聊绑定白名单工作区。")

        recent = self.coordinator.store.list_chat_messages(room["room_id"], limit=40)
        source_msg = self.coordinator.store.get_chat_message(handoff["source_message_id"])
        handle_map = self._build_handle_map(members)

        agent_msg = self.coordinator.store.create_chat_message(
            room_id=room["room_id"],
            sender_type="agent",
            sender_id=target["agent_id"],
            sender_name=target["display_name"],
            content="",
            mentions=[handoff["from_agent"]],
            mode=effective_mode,
            status=TaskStatus.QUEUED.value,
            model_used=target.get("selected_model"),
        )
        updated_handoff = self.coordinator.store.decide_chat_handoff(
            handoff_id,
            status="approved",
            dispatched_message_id=agent_msg["message_id"],
        )
        self.coordinator.store.append_audit_event(
            event_type="chat_handoff_approved",
            agent_id=target["agent_id"],
            details={"handoff_id": handoff_id, "room_id": room["room_id"], "from_agent": handoff["from_agent"]},
        )

        # Build structured Handoff Brief (spec §4.4) instead of dumping source agent's raw history
        brief = build_handoff_brief(
            from_agent=handoff["from_agent"],
            target_agent=target["handle"],
            suggested_prompt=handoff["suggested_prompt"],
            suggested_mode=effective_mode,
            workspace_path=ws,
            source_message=source_msg,
            recent_completed=recent,
        )
        shared_ctx = self.coordinator.context_manager.build_shared_room_context(
            room=room,
            recent_messages=recent,
            workspace_path=ws,
            context_mode=str(room.get("context_mode") or "balanced"),
        )
        assembled = self.coordinator.context_manager.assemble_prompt(
            shared=shared_ctx,
            target=target,
            members=members,
            user_content=handoff["suggested_prompt"],
            effective_mode=effective_mode,
            handoff_brief=brief,
        )
        threading.Thread(
            target=self._execute_single_member,
            kwargs={
                "room": room,
                "message_id": agent_msg["message_id"],
                "target": target,
                "prompt": assembled["prompt"],
                "breakdown": assembled["breakdown"],
                "user_content": handoff["suggested_prompt"],
                "members": members,
                "effective_mode": effective_mode,
                "workspace_path": ws,
                "handle_map": handle_map,
                "serialize_write": effective_mode == TaskMode.WORKSPACE_WRITE.value,
            },
            name=f"chat-hof-{handoff_id}",
            daemon=True,
        ).start()

        return {
            "handoff": updated_handoff,
            "agent_message": agent_msg,
        }

    def dismiss_handoff(self, handoff_id: str) -> dict[str, Any]:
        updated = self.coordinator.store.decide_chat_handoff(handoff_id, status="dismissed")
        if updated is None:
            raise ValueError(f"Unknown handoff_id: {handoff_id}")
        self.coordinator.store.append_audit_event(
            event_type="chat_handoff_dismissed",
            details={"handoff_id": handoff_id, "room_id": updated["room_id"]},
        )
        return {"handoff": updated}

    def cancel_message(self, message_id: str) -> dict[str, Any]:
        msg = self.coordinator.store.get_chat_message(message_id)
        if msg is None:
            raise ValueError(f"Unknown message_id: {message_id}")
        if msg.get("task_id"):
            try:
                self.coordinator.cancel_task(msg["task_id"])
            except Exception:
                pass
        updated = self.coordinator.store.update_chat_message(
            message_id,
            status=TaskStatus.CANCELLED.value,
            error_message="Cancelled by user.",
        )
        return {"message": updated}
