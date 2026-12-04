"""CodexAdapter wrapping official CodexAppServerClient with Bridge permissions and approvals."""

from __future__ import annotations

import json
import logging
import os
import threading
from typing import Any

from bridge_core.approval_manager import ApprovalManager
from bridge_core.models import AgentAdapter, AgentId, ApprovalStatus, TaskRequest, TaskStatus
from bridge_core.permission_manager import PermissionManager, redact_secrets
from bridge_core.state_store import BridgeStateStore
from codex_mcp.client import CodexAppServerClient, _JobCancelledError


class CodexAdapter(AgentAdapter):
    """Unified AgentAdapter backed by official `codex app-server --stdio`."""

    agent_id = AgentId.CODEX.value
    display_name = "Codex"
    adapter_type = "codex_app_server"

    def __init__(
        self,
        client: CodexAppServerClient,
        *,
        permission_manager: PermissionManager,
        approval_manager: ApprovalManager,
        store: BridgeStateStore,
        approval_policy: str = "on-request",
        logger: logging.Logger | None = None,
    ) -> None:
        self.client = client
        self.permission_manager = permission_manager
        self.approval_manager = approval_manager
        self.store = store
        self.approval_policy = approval_policy
        self._logger = logger
        self._lock = threading.Lock()
        self._tasks: dict[str, dict[str, Any]] = {}
        self._thread_workspaces: dict[str, str] = {}

    def health_check(self) -> dict[str, Any]:
        report = self.client.run_doctor()
        return {
            "agent_id": self.agent_id,
            "display_name": self.display_name,
            "adapter_type": self.adapter_type,
            "ok": bool(report.get("ok")),
            "binary_path": report.get("codex_exe"),
            "version": report.get("user_agent"),
            "protocol": report.get("protocol"),
            "auth_mode": report.get("auth_mode"),
            "account": report.get("account"),
            "model_count": report.get("model_count", 0),
            "configured_default_model": report.get("configured_default_model"),
            "configured_default_reasoning_effort": report.get("configured_default_reasoning_effort"),
            "errors": report.get("errors"),
        }

    def list_models(self, *, force: bool = False) -> dict[str, Any]:
        data = self.client.list_models()
        return {
            "agent_id": self.agent_id,
            "binary_path": data.get("codex_exe"),
            "version": data.get("user_agent"),
            "configured_default_model": data.get("configured_default_model"),
            "configured_default_reasoning_effort": data.get("configured_default_reasoning_effort"),
            "models": data.get("models") or [],
        }

    def get_quota(self, *, force: bool = False) -> dict[str, Any]:
        return self.client.get_rate_limits(force=force)

    def _validate_thread_resume(self, thread_id: str, workspace: str) -> None:
        canonical = os.path.normcase(os.path.realpath(workspace))
        with self._lock:
            known = self._thread_workspaces.get(thread_id)
        if known is not None and known != canonical:
            raise PermissionError(
                f"Cannot resume Codex thread '{thread_id}' in workspace '{workspace}': "
                f"thread belongs to '{known}'."
            )
        # Also inspect CodexAppServerClient tracked threads if present.
        with self.client._state_lock:
            tracked = self.client._threads.get(thread_id)
        if tracked and tracked.get("cwd"):
            tracked_real = os.path.normcase(os.path.realpath(str(tracked["cwd"])))
            if tracked_real != canonical:
                raise PermissionError(
                    f"Cannot resume Codex thread '{thread_id}': tracked cwd '{tracked_real}' "
                    f"does not match requested workspace '{canonical}'."
                )

    def _build_approval_handler(
        self,
        task: TaskRequest,
        state: dict[str, Any],
    ):
        def _is_cancelled() -> bool:
            with self._lock:
                return bool(state.get("cancelled"))

        def handle_server_request(method: str, params: dict[str, Any]) -> dict[str, Any] | None:
            decision = self.permission_manager.evaluate_codex_server_request(
                method=method,
                params=params,
                workspace_root=task.workspace,
                mode=task.mode,
            )

            self.store.append_audit_event(
                event_type="codex_permission_evaluated",
                task_id=task.task_id,
                agent_id=self.agent_id,
                details={
                    "method": method,
                    "action": decision.action,
                    "risk_level": decision.risk_level,
                    "rule": decision.matched_rule,
                    "reason": decision.reason,
                },
            )

            if decision.action == "allow":
                return self._format_codex_decision(method, "accept", params)

            if decision.action == "deny":
                if self._logger:
                    self._logger.warning(
                        "Denied Codex server request task=%s method=%s reason=%s",
                        task.task_id,
                        method,
                        decision.reason,
                    )
                return self._format_codex_decision(method, "decline", params)

            # High/ambiguous action -> create pending approval in SQLite and wait for human decision.
            details_str = redact_secrets(json.dumps(params, ensure_ascii=False))[:2000]
            record = self.approval_manager.request_approval(
                task_id=task.task_id,
                agent_id=self.agent_id,
                operation=method,
                details=f"{decision.reason}\n{details_str}",
                risk_level=decision.risk_level,
            )
            self.store.update_task(
                task.task_id,
                status=TaskStatus.WAITING_APPROVAL.value,
                progress_note=f"Waiting for user approval ({record['approval_id']}): {method}",
            )
            if task.progress_cb:
                try:
                    task.progress_cb(f"Waiting approval {record['approval_id']} for {method}")
                except Exception:
                    pass

            if task.approval_cb is not None:
                outcome = task.approval_cb(record)
            else:
                outcome = self.approval_manager.wait_for_decision(
                    record["approval_id"],
                    cancel_check=_is_cancelled,
                )

            self.store.update_task(
                task.task_id,
                status=TaskStatus.RUNNING.value,
                progress_note=f"Approval {record['approval_id']} resolved: {outcome}",
            )
            if outcome == ApprovalStatus.APPROVED.value:
                return self._format_codex_decision(method, "accept", params)
            if outcome == ApprovalStatus.CANCELLED.value:
                return self._format_codex_decision(method, "cancel", params)
            return self._format_codex_decision(method, "decline", params)

        return handle_server_request

    @staticmethod
    def _format_codex_decision(method: str, decision: str, params: dict[str, Any]) -> dict[str, Any]:
        """Format response matching official Codex App Server JSON Schema."""
        if method in {
            "item/commandExecution/requestApproval",
            "item/fileChange/requestApproval",
        }:
            return {"decision": decision}
        if method in {"execCommandApproval", "applyPatchApproval"}:
            legacy_map = {"accept": "approved", "decline": "denied", "cancel": "abort"}
            return {"decision": legacy_map.get(decision, "denied")}
        if method == "item/permissions/requestApproval":
            if decision == "accept":
                return {"permissions": params.get("permissions") or {}, "scope": "turn"}
            return {"permissions": {}, "scope": "turn"}
        return {"decision": decision}

    def start_task(self, task: TaskRequest) -> dict[str, Any]:
        if task.session_id:
            self._validate_thread_resume(task.session_id, task.workspace)

        state: dict[str, Any] = {
            "task_id": task.task_id,
            "agent": self.agent_id,
            "status": TaskStatus.RUNNING.value,
            "model": task.model,
            "reasoning_effort": task.reasoning_effort,
            "thread_id": task.session_id,
            "turn_id": None,
            "session_id": task.session_id,
            "conversation_id": None,
            "progress_note": "starting codex turn",
            "cancelled": False,
        }
        with self._lock:
            self._tasks[task.task_id] = state

        if task.pid_cb is not None and self.client._proc is not None and self.client._proc.poll() is None:
            try:
                task.pid_cb(self.client._proc.pid)
            except Exception:
                pass

        def on_progress(tid: str, turn_id: str | None, m: str | None, e: str | None, st: str, note: str | None) -> None:
            with self._lock:
                state["thread_id"] = tid
                state["session_id"] = tid
                if turn_id:
                    state["turn_id"] = turn_id
                if m:
                    state["model"] = m
                if e:
                    state["reasoning_effort"] = e
                if note:
                    state["progress_note"] = note
                self._thread_workspaces[tid] = os.path.normcase(os.path.realpath(task.workspace))
            if task.progress_cb and note:
                try:
                    task.progress_cb(note)
                except Exception:
                    pass

        def is_cancelled() -> bool:
            with self._lock:
                return bool(state.get("cancelled"))

        approval_handler = self._build_approval_handler(task, state)
        try:
            res = self.client._execute_turn(
                prompt=task.prompt,
                cwd=task.workspace,
                sandbox=task.mode,
                model=task.model,
                reasoning_effort=task.reasoning_effort,
                thread_id=task.session_id,
                timeout_sec=task.timeout_sec,
                progress_cb=on_progress,
                cancel_check=is_cancelled,
                approval_policy=self.approval_policy,
                approval_handler=approval_handler,
            )
            tid = res.get("thread_id")
            if tid:
                with self._lock:
                    self._thread_workspaces[tid] = os.path.normcase(os.path.realpath(task.workspace))
                    state["thread_id"] = tid
                    state["session_id"] = tid
                    state["model"] = res.get("model")
                    state["reasoning_effort"] = res.get("reasoning_effort")
                    state["status"] = TaskStatus.COMPLETED.value
            return {
                "status": TaskStatus.COMPLETED.value,
                "agent": self.agent_id,
                "model": res.get("model"),
                "reasoning_effort": res.get("reasoning_effort"),
                "session_id": tid,
                "thread_id": tid,
                "conversation_id": None,
                "cwd": task.workspace,
                "mode": task.mode,
                "duration_ms": res.get("duration_ms", 0),
                "token_usage": res.get("token_usage"),
                "text": res.get("text", ""),
            }
        except _JobCancelledError:
            with self._lock:
                state["status"] = TaskStatus.CANCELLED.value
            return {
                "status": TaskStatus.CANCELLED.value,
                "agent": self.agent_id,
                "model": state.get("model"),
                "reasoning_effort": state.get("reasoning_effort"),
                "session_id": state.get("thread_id"),
                "thread_id": state.get("thread_id"),
                "conversation_id": None,
                "cwd": task.workspace,
                "mode": task.mode,
                "duration_ms": 0,
                "token_usage": None,
                "text": "",
                "error": "Codex task was cancelled.",
            }
        except Exception:
            with self._lock:
                state["status"] = TaskStatus.FAILED.value
            raise

    def get_task_status(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            state = self._tasks.get(task_id)
            if state is None:
                raise ValueError(f"Unknown Codex adapter task_id: {task_id}")
            return dict(state)

    def cancel_task(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            state = self._tasks.get(task_id)
            if state is None:
                return {"task_id": task_id, "status": TaskStatus.CANCELLED.value}
            state["cancelled"] = True
            tid = state.get("thread_id")
            turn_id = state.get("turn_id")
            if state["status"] == TaskStatus.RUNNING.value:
                state["status"] = TaskStatus.CANCELLING.value
        if tid and turn_id:
            self.client._try_interrupt(tid, turn_id)
        with self._lock:
            return dict(state)
