"""Central BridgeCoordinator orchestrating dual-agent routing, locking, permissions, Git audits, recovery, and rework."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import threading
import time
from typing import Any
import uuid

from antigravity_mcp.client import AntigravityAdapter
from bridge_core.api_agent import ApiAgentAdapter, validate_custom_agent_spec
from bridge_core.approval_manager import ApprovalManager
from bridge_core.audit import GitAuditor, run_workspace_test_command
from bridge_core.chat_room import ChatRoomManager
from bridge_core.config import load_bridge_config, setup_bridge_logger
from bridge_core.context_manager import ContextManager
from bridge_core.models import (
    AgentAdapter,
    AgentId,
    BridgeConfig,
    TERMINAL_TASK_STATUSES,
    TaskMode,
    TaskRequest,
    TaskStatus,
)
from bridge_core.permission_manager import PermissionManager, redact_secrets
from bridge_core.state_store import BridgeStateStore, utc_now_iso
from bridge_core.task_brief import build_rework_brief, ensure_structured_task_brief
from bridge_core.task_router import RoutingError, TaskRouter
from bridge_core.workspace_guard import WorkspaceGuard
from bridge_core.workspace_lock import WorkspaceLockError, WorkspaceLockManager, is_pid_alive
from claude_mcp.adapter import ClaudeCodeAdapter
from codex_mcp.adapter import CodexAdapter
from codex_mcp.client import CodexAppServerClient, MAX_SAFE_WAIT_SEC
from workbuddy_mcp.adapter import WorkBuddyAdapter


_TEST_WEAKEN_RE = re.compile(
    r"(delete|remove|skip|disable|drop)\s+(the\s+)?(unit\s+)?tests?|"
    r"删除测试|跳过测试|弱化验收",
    re.IGNORECASE,
)


class BridgeCoordinator:
    """Unified coordinator for Bidirectional AI Bridge (Antigravity <-> Codex)."""

    def __init__(
        self,
        *,
        config: BridgeConfig | None = None,
        config_path: str | Path | None = None,
        data_dir: str | Path | None = None,
        codex_client: CodexAppServerClient | None = None,
        adapters: dict[str, AgentAdapter] | None = None,
    ) -> None:
        self.config = config or load_bridge_config(config_path=config_path, data_dir=data_dir)
        self.logger = setup_bridge_logger("bridge", self.config.logs_dir / "bridge.log")
        self.codex_logger = setup_bridge_logger("codex", self.config.logs_dir / "codex.log")
        self.agy_logger = setup_bridge_logger("antigravity", self.config.logs_dir / "antigravity.log")
        self.claude_logger = setup_bridge_logger("claude", self.config.logs_dir / "claude.log")
        self.workbuddy_logger = setup_bridge_logger("workbuddy", self.config.logs_dir / "workbuddy.log")

        self.store = BridgeStateStore(self.config.db_path)
        self._config_mtime_ns: int | None = (
            self.config.config_path.stat().st_mtime_ns if self.config.config_path.is_file() else None
        )
        self.workspace_guard = WorkspaceGuard(self.config.allowed_workspaces)
        self.store.sync_workspaces([w["canonical_path"] for w in self.workspace_guard.registered_workspaces])

        self.lock_manager = WorkspaceLockManager(
            self.store,
            self.config.locks_dir,
            lease_sec=self.config.security.lock_lease_sec,
            heartbeat_sec=self.config.security.lock_heartbeat_sec,
        )
        self.permission_manager = PermissionManager(self.config.security, self.workspace_guard)
        self.approval_manager = ApprovalManager(
            self.store,
            default_timeout_sec=self.config.security.approval_timeout_sec,
        )
        self.git_auditor = GitAuditor(self.workspace_guard)
        self.router = TaskRouter(self.store, self.config.security)

        self.codex_client = codex_client or CodexAppServerClient(codex_exe=self.config.agents.codex_bin)
        if adapters is not None:
            self.adapters = dict(adapters)
            self._builtin_agent_ids = set(self.adapters.keys())
        else:
            self.adapters = {
                AgentId.CODEX.value: CodexAdapter(
                    self.codex_client,
                    permission_manager=self.permission_manager,
                    approval_manager=self.approval_manager,
                    store=self.store,
                    approval_policy=self.config.security.codex_approval_policy,
                    logger=self.codex_logger,
                ),
                AgentId.ANTIGRAVITY.value: AntigravityAdapter(
                    explicit_exe=self.config.agents.antigravity_bin,
                    use_sandbox=self.config.security.antigravity_sandbox,
                    logger=self.agy_logger,
                ),
                AgentId.CLAUDE.value: ClaudeCodeAdapter(
                    explicit_exe=self.config.agents.claude_bin,
                    logger=self.claude_logger,
                ),
                AgentId.WORKBUDDY.value: WorkBuddyAdapter(
                    explicit_exe=self.config.agents.workbuddy_bin,
                    logger=self.workbuddy_logger,
                ),
            }
            self._builtin_agent_ids = set(self.adapters.keys())

        self._runtime_lock = threading.Lock()
        self._task_events: dict[str, threading.Event] = {}
        self._cancelled_tasks: set[str] = set()

        self.reload_custom_agents()
        self._register_agents_metadata()
        self.context_manager = ContextManager(self)
        self.chat_room = ChatRoomManager(self)
        self.recover_on_startup()

    def _register_agents_metadata(self) -> None:
        for agent_id, adapter in self.adapters.items():
            self.store.upsert_agent(
                agent_id=agent_id,
                display_name=getattr(adapter, "display_name", agent_id),
                adapter_type=getattr(adapter, "adapter_type", "unknown"),
                enabled=True,
            )

    def recover_on_startup(self) -> dict[str, Any]:
        """Inspect unfinished tasks and stale locks after service restart.

        Never falsely marks an interrupted task as completed. Only marks a task
        interrupted / releases its lock when its owning process is confirmed dead.
        """
        interrupted_tasks: list[str] = []
        reclaimed_locks: list[str] = []

        for lock_row in self.store.list_workspace_locks():
            ws_id = lock_row["workspace_id"]
            if not is_pid_alive(lock_row.get("owner_pid")):
                if self.lock_manager.try_reclaim_stale_lock(ws_id):
                    reclaimed_locks.append(ws_id)

        for task in self.store.list_non_terminal_tasks():
            tid = task["task_id"]
            pid = task.get("pid")
            if pid and is_pid_alive(pid):
                # Owning process is still running in another Bridge instance — leave untouched.
                continue
            self.store.update_task(
                tid,
                status=TaskStatus.INTERRUPTED.value,
                finished_at=utc_now_iso(),
                progress_note="interrupted after process restart",
                error_message=(
                    "Bridge process restarted or executor process exited unexpectedly; "
                    "outcome is unknown. Inspect workspace diff before retrying."
                ),
            )
            self.store.append_audit_event(
                event_type="task_recovered_interrupted",
                task_id=tid,
                agent_id=task.get("executor_agent"),
                details={"previous_status": task.get("status"), "pid": pid},
            )
            interrupted_tasks.append(tid)

        return {
            "interrupted_tasks": interrupted_tasks,
            "reclaimed_locks": reclaimed_locks,
        }

    # --- Public Bridge Operations (MCP tools & Console UI) ---

    def select_leader(self, leader: str, *, initiated_by: str = "user") -> dict[str, Any]:
        return self.router.select_leader(leader, initiated_by=initiated_by)

    def reload_custom_agents(self) -> None:
        """Synchronize dynamic custom API adapters from SQLite into self.adapters."""
        with self._runtime_lock:
            for existing_id in list(self.adapters.keys()):
                if existing_id not in self._builtin_agent_ids:
                    self.adapters.pop(existing_id, None)
            for spec in self.store.list_custom_agents(enabled_only=False):
                adapter = ApiAgentAdapter(spec)
                self.adapters[adapter.agent_id] = adapter

    def list_custom_agents(self) -> dict[str, Any]:
        specs = self.store.list_custom_agents(enabled_only=False)
        items: list[dict[str, Any]] = []
        for s in specs:
            adapter = ApiAgentAdapter(s)
            items.append(
                {
                    **s,
                    "env_configured": adapter.env_configured(),
                }
            )
        return {"count": len(items), "agents": items}

    def upsert_custom_agent(
        self,
        *,
        handle: str,
        display_name: str,
        provider_type: str,
        base_url: str,
        model: str,
        api_key_env: str,
        system_prompt: str | None = None,
        enabled: bool = True,
        agent_id: str | None = None,
    ) -> dict[str, Any]:
        clean = validate_custom_agent_spec(
            handle=handle,
            display_name=display_name,
            provider_type=provider_type,
            base_url=base_url,
            model=model,
            api_key_env=api_key_env,
        )
        aid = (agent_id or "").strip() or f"api_{clean['handle']}"
        saved = self.store.upsert_custom_agent(
            agent_id=aid,
            handle=clean["handle"],
            display_name=clean["display_name"],
            provider_type=clean["provider_type"],
            base_url=clean["base_url"],
            model=clean["model"],
            api_key_env=clean["api_key_env"],
            system_prompt=system_prompt,
            enabled=enabled,
        )
        self.reload_custom_agents()
        adapter = self.adapters.get(aid)
        if adapter is not None:
            health = adapter.health_check()
            self.store.upsert_agent(
                agent_id=aid,
                display_name=adapter.display_name,
                adapter_type=adapter.adapter_type,
                binary_path=health.get("binary_path"),
                version=health.get("version"),
                enabled=enabled,
                health=health,
            )
        self.store.append_audit_event(
            event_type="custom_agent_saved",
            agent_id=aid,
            details={
                "handle": clean["handle"],
                "provider_type": clean["provider_type"],
                "model": clean["model"],
                "api_key_env": clean["api_key_env"],
                "enabled": enabled,
            },
        )
        return {**saved, "env_configured": ApiAgentAdapter(saved).env_configured()}

    def delete_custom_agent(self, agent_id: str) -> dict[str, Any]:
        aid = (agent_id or "").strip()
        if aid in self._builtin_agent_ids:
            raise ValueError(f"Cannot delete built-in agent '{aid}'.")
        deleted = self.store.delete_custom_agent(aid)
        if not deleted:
            raise ValueError(f"Unknown custom agent '{aid}'.")
        self.reload_custom_agents()
        self.store.append_audit_event(
            event_type="custom_agent_deleted",
            agent_id=aid,
            details={"agent_id": aid},
        )
        return {"deleted": True, "agent_id": aid}

    def test_custom_agent(self, agent_id: str) -> dict[str, Any]:
        aid = (agent_id or "").strip()
        adapter = self.adapters.get(aid)
        if not isinstance(adapter, ApiAgentAdapter):
            raise ValueError(f"Unknown custom API agent '{aid}'.")
        return adapter.test_connection()

    def list_agents(self, *, refresh: bool = False) -> dict[str, Any]:
        agents_out: list[dict[str, Any]] = []
        stored_by_id = {a["agent_id"]: a for a in self.store.list_agents()}
        for agent_id, adapter in list(self.adapters.items()):
            is_api = isinstance(adapter, ApiAgentAdapter)
            if refresh or is_api or not stored_by_id.get(agent_id, {}).get("health"):
                health = adapter.health_check()
                self.store.upsert_agent(
                    agent_id=agent_id,
                    display_name=adapter.display_name,
                    adapter_type=adapter.adapter_type,
                    binary_path=health.get("binary_path"),
                    version=health.get("version"),
                    enabled=bool(getattr(adapter, "enabled", True)),
                    health=health,
                )
            else:
                health = stored_by_id[agent_id]["health"]
            entry: dict[str, Any] = {
                "agent_id": agent_id,
                "handle": getattr(adapter, "handle", "") or agent_id,
                "display_name": adapter.display_name,
                "adapter_type": adapter.adapter_type,
                "agent_kind": getattr(adapter, "agent_kind", "api" if is_api else "cli"),
                "can_write_workspace": bool(getattr(adapter, "can_write_workspace", not is_api)),
                "enabled": bool(getattr(adapter, "enabled", True)),
                "ok": bool(health.get("ok")) if isinstance(health, dict) else False,
                "binary_path": health.get("binary_path") if isinstance(health, dict) else None,
                "version": health.get("version") if isinstance(health, dict) else None,
                "health": health,
            }
            if is_api:
                entry["provider_type"] = adapter.provider_type
                entry["model"] = adapter.model
                entry["api_key_env"] = adapter.api_key_env
                entry["env_configured"] = adapter.env_configured()
            agents_out.append(entry)
        return {
            "leader_agent": self.router.get_leader(),
            "agents": agents_out,
        }

    def _maybe_reload_workspaces(self) -> None:
        """Hot-reload [workspaces].allowed when bridge.toml is updated on disk (e.g. via bridge_setup skill)."""
        cfg_path = self.config.config_path
        if not cfg_path.is_file():
            return
        try:
            mtime_ns = cfg_path.stat().st_mtime_ns
        except OSError:
            return
        if self._config_mtime_ns is not None and mtime_ns == self._config_mtime_ns:
            return
        try:
            reloaded = load_bridge_config(config_path=cfg_path, data_dir=self.config.data_dir, create_default=False)
        except Exception:
            return
        self._config_mtime_ns = mtime_ns
        self.config.allowed_workspaces = reloaded.allowed_workspaces
        self.workspace_guard.set_allowed_workspaces(reloaded.allowed_workspaces)
        self.store.sync_workspaces([w["canonical_path"] for w in self.workspace_guard.registered_workspaces])

    def list_workspaces(self) -> dict[str, Any]:
        self._maybe_reload_workspaces()
        locks_by_ws = {l["workspace_id"]: self.lock_manager.inspect_lock(l["workspace_id"]) for l in self.store.list_workspace_locks()}
        workspaces = []
        for ws in self.workspace_guard.registered_workspaces:
            lock_info = locks_by_ws.get(ws["workspace_id"])
            workspaces.append(
                {
                    **ws,
                    "locked": lock_info is not None,
                    "lock": lock_info,
                }
            )
        return {
            "count": len(workspaces),
            "workspaces": workspaces,
        }

    def get_agent_preferences(self) -> dict[str, dict[str, str | None]]:
        out: dict[str, dict[str, str | None]] = {}
        ids = list(
            dict.fromkeys(
                [
                    AgentId.ANTIGRAVITY.value,
                    AgentId.CODEX.value,
                    AgentId.CLAUDE.value,
                    AgentId.WORKBUDDY.value,
                    *self.adapters.keys(),
                ]
            )
        )
        for agent_id in ids:
            out[agent_id] = {
                "model": self.store.get_state(f"selected_model_{agent_id}") or None,
                "reasoning_effort": self.store.get_state(f"selected_effort_{agent_id}") or None,
            }
        return out

    def set_agent_model(
        self,
        *,
        agent_id: str,
        model: str | None = None,
        reasoning_effort: str | None = None,
    ) -> dict[str, Any]:
        normalized = (agent_id or "").strip().lower()
        valid_cli = {
            AgentId.ANTIGRAVITY.value,
            AgentId.CODEX.value,
            AgentId.CLAUDE.value,
            AgentId.WORKBUDDY.value,
        }
        if normalized not in valid_cli and normalized not in self.adapters:
            raise ValueError(f"Invalid agent_id '{agent_id}'.")
        clean_model = model.strip() if isinstance(model, str) and model.strip() else ""
        clean_effort = reasoning_effort.strip() if isinstance(reasoning_effort, str) and reasoning_effort.strip() else ""
        self.store.set_state(f"selected_model_{normalized}", clean_model)
        self.store.set_state(f"selected_effort_{normalized}", clean_effort)
        self.store.append_audit_event(
            event_type="agent_model_selected",
            agent_id=normalized,
            details={
                "model": clean_model or None,
                "reasoning_effort": clean_effort or None,
            },
        )
        return {
            "agent_id": normalized,
            "model": clean_model or None,
            "reasoning_effort": clean_effort or None,
            "preferences": self.get_agent_preferences(),
        }

    def get_dual_quota_and_models(self, *, force: bool = False) -> dict[str, Any]:
        """Fetch live quota and model lists for BOTH Antigravity and Codex in parallel."""
        prefs = self.get_agent_preferences()

        def _fetch_models(aid: str) -> dict[str, Any]:
            adapter = self.adapters.get(aid)
            if adapter is None:
                return {"agent_id": aid, "models": [], "error": "adapter not registered"}
            try:
                fn = adapter.list_models
                try:
                    return fn(force=force)  # type: ignore[call-arg]
                except TypeError:
                    return fn()
            except Exception as exc:
                return {"agent_id": aid, "models": [], "error": str(exc)}

        def _fetch_quota(aid: str) -> dict[str, Any]:
            adapter = self.adapters.get(aid)
            if adapter is None or not hasattr(adapter, "get_quota"):
                return {"available": False, "reason": "quota query unsupported"}
            try:
                return adapter.get_quota(force=force)  # type: ignore[attr-defined]
            except Exception as exc:
                return {"available": False, "reason": str(exc)}

        with ThreadPoolExecutor(max_workers=4, thread_name_prefix="bridge-quota") as pool:
            f_agy_m = pool.submit(_fetch_models, AgentId.ANTIGRAVITY.value)
            f_agy_q = pool.submit(_fetch_quota, AgentId.ANTIGRAVITY.value)
            f_cdx_m = pool.submit(_fetch_models, AgentId.CODEX.value)
            f_cdx_q = pool.submit(_fetch_quota, AgentId.CODEX.value)

            agy_models = f_agy_m.result()
            agy_quota = f_agy_q.result()
            cdx_models = f_cdx_m.result()
            cdx_quota = f_cdx_q.result()

        return {
            "leader_agent": self.router.get_leader(),
            "antigravity": {
                "selected_model": prefs["antigravity"]["model"],
                "selected_effort": prefs["antigravity"]["reasoning_effort"],
                "supported_reasoning_efforts": agy_models.get("supported_reasoning_efforts")
                or ["low", "medium", "high", "xhigh", "max"],
                "models": agy_models.get("models") or [],
                "models_error": agy_models.get("error"),
                "quota": agy_quota,
            },
            "codex": {
                "selected_model": prefs["codex"]["model"],
                "selected_effort": prefs["codex"]["reasoning_effort"],
                "configured_default_model": cdx_models.get("configured_default_model"),
                "configured_default_reasoning_effort": cdx_models.get("configured_default_reasoning_effort"),
                "models": cdx_models.get("models") or [],
                "models_error": cdx_models.get("error"),
                "quota": cdx_quota,
            },
            "extra_agents": {
                aid: {
                    "selected_model": prefs.get(aid, {}).get("model"),
                    "selected_effort": prefs.get(aid, {}).get("reasoning_effort"),
                    "models": (self.adapters[aid].list_models().get("models") or []) if aid in self.adapters else [],
                    "supported_reasoning_efforts": (
                        self.adapters[aid].list_models().get("supported_reasoning_efforts") or []
                    )
                    if aid in self.adapters
                    else [],
                }
                for aid in (AgentId.CLAUDE.value, AgentId.WORKBUDDY.value)
                if aid in self.adapters
            },
        }

    def get_status(self, *, refresh_agents: bool = False) -> dict[str, Any]:
        agents_info = self.list_agents(refresh=refresh_agents)
        workspaces_info = self.list_workspaces()
        active_tasks = self.store.list_non_terminal_tasks()
        pending_approvals = self.approval_manager.list_pending()
        recent_tasks = self.store.list_tasks(limit=10)
        return {
            "leader_agent": self.router.get_leader(),
            "config_path": str(self.config.config_path),
            "db_path": str(self.config.db_path),
            "preferences": self.get_agent_preferences(),
            "security": {
                "default_mode": self.config.security.default_mode,
                "allow_workspace_only": self.config.security.allow_workspace_only,
                "allow_recursive_delegation": self.config.security.allow_recursive_delegation,
                "require_git_audit": self.config.security.require_git_audit,
                "max_rework_rounds": self.config.security.max_rework_rounds,
                "codex_approval_policy": self.config.security.codex_approval_policy,
            },
            "agents": agents_info["agents"],
            "workspaces": workspaces_info["workspaces"],
            "active_tasks": active_tasks,
            "pending_approvals": pending_approvals,
            "recent_tasks": recent_tasks,
        }

    def run_doctor(self) -> dict[str, Any]:
        agents = self.list_agents(refresh=True)["agents"]
        core_ids = {AgentId.ANTIGRAVITY.value, AgentId.CODEX.value}
        core_agents = [a for a in agents if a["agent_id"] in core_ids]
        all_ok = all(a["ok"] for a in (core_agents or agents))
        return {
            "ok": all_ok,
            "leader_agent": self.router.get_leader(),
            "data_dir": str(self.config.data_dir),
            "config_path": str(self.config.config_path),
            "db_path": str(self.config.db_path),
            "registered_workspaces": len(self.workspace_guard.registered_workspaces),
            "agents": agents,
        }

    def run_direct_agent_task(
        self,
        *,
        agent_id: str,
        workspace: str | None,
        prompt: str,
        mode: str = "read-only",
        initiated_by: str = "group_chat",
        timeout_sec: float | None = None,
        model: str | None = None,
        reasoning_effort: str | None = None,
        lock_wait_timeout_sec: float | None = None,
        on_task_created: Callable[[str], None] | None = None,
        progress_hook: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        """Run a user-initiated task directly on any registered agent (CLI or API) with full security."""
        adapter = self.adapters.get(agent_id)
        if adapter is None:
            raise ValueError(f"Unknown agent '{agent_id}'.")

        effective_mode = (mode or TaskMode.READ_ONLY.value).strip()
        if effective_mode not in {TaskMode.READ_ONLY.value, TaskMode.WORKSPACE_WRITE.value}:
            raise ValueError("mode must be 'read-only' or 'workspace-write'.")
        if effective_mode == TaskMode.WORKSPACE_WRITE.value and not getattr(adapter, "can_write_workspace", True):
            raise PermissionError(f"Agent '{agent_id}' is read-only and cannot modify workspace files.")

        workspace_id = "ws_none"
        canonical_workspace = str(Path.cwd())
        has_workspace = False
        if workspace and workspace.strip():
            self._maybe_reload_workspaces()
            workspace_id, canonical_workspace = self.workspace_guard.resolve_workspace(workspace.strip())
            has_workspace = True
        elif effective_mode == TaskMode.WORKSPACE_WRITE.value:
            raise ValueError("workspace-write mode requires a registered allowlisted workspace.")

        pcheck = self.permission_manager.check_prompt_for_forbidden_intent(prompt)
        if pcheck.action == "deny":
            self.store.append_audit_event(
                event_type="delegation_denied",
                agent_id=agent_id,
                details={"source": initiated_by, "workspace": canonical_workspace if has_workspace else None, "rule": pcheck.matched_rule, "reason": pcheck.reason},
            )
            raise PermissionError(pcheck.reason)

        prefs = self.get_agent_preferences().get(agent_id, {})
        effective_model = model or prefs.get("model") or getattr(adapter, "model", None)
        effective_effort = reasoning_effort or prefs.get("reasoning_effort")
        effective_timeout = max(10.0, float(timeout_sec or self.config.agents.default_timeout_sec))

        task_id = "tsk_" + uuid.uuid4().hex[:10]
        self.store.create_task(
            task_id=task_id,
            parent_task_id=None,
            leader_agent=initiated_by,
            executor_agent=agent_id,
            delegation_depth=1,
            workspace_id=workspace_id,
            workspace_path=canonical_workspace if has_workspace else "",
            prompt=redact_secrets(prompt),
            mode=effective_mode,
            model=effective_model,
            reasoning_effort=effective_effort,
            session_id=None,
            rework_round=0,
            max_rework_rounds=self.config.security.max_rework_rounds,
        )
        if on_task_created is not None:
            on_task_created(task_id)

        done_event = threading.Event()
        with self._runtime_lock:
            self._task_events[task_id] = done_event

        lock_lease = None
        try:
            if effective_mode == TaskMode.WORKSPACE_WRITE.value:
                wait_sec = self.config.security.lock_wait_timeout_sec if lock_wait_timeout_sec is None else max(0.0, float(lock_wait_timeout_sec))
                lock_lease = self.lock_manager.acquire(
                    workspace_id=workspace_id,
                    workspace_path=canonical_workspace,
                    task_id=task_id,
                    agent_id=agent_id,
                    wait_timeout_sec=wait_sec,
                )

            pre_git = (
                self.git_auditor.capture_before(canonical_workspace)
                if (has_workspace and self.config.security.require_git_audit and getattr(adapter, "can_write_workspace", True))
                else None
            )

            with self._runtime_lock:
                if task_id in self._cancelled_tasks:
                    self.store.update_task(
                        task_id,
                        status=TaskStatus.CANCELLED.value,
                        finished_at=utc_now_iso(),
                        progress_note="cancelled before start",
                        error_message="Task cancelled before execution started.",
                    )
                    return self.get_result(task_id)

            self.store.update_task(
                task_id,
                status=TaskStatus.RUNNING.value,
                started_at=utc_now_iso(),
                progress_note=f"running on {agent_id}",
            )

            def on_progress(note: str) -> None:
                safe_note = redact_secrets(note)[:300]
                self.store.update_task(task_id, progress_note=safe_note)
                if progress_hook is not None:
                    try:
                        progress_hook(safe_note)
                    except Exception:
                        pass

            def on_pid(pid: int) -> None:
                self.store.update_task(task_id, pid=pid)

            req = TaskRequest(
                task_id=task_id,
                target_agent=agent_id,
                leader_agent=initiated_by,
                workspace=canonical_workspace,
                workspace_id=workspace_id,
                prompt=prompt,
                mode=effective_mode,
                timeout_sec=effective_timeout,
                model=effective_model,
                reasoning_effort=effective_effort,
                delegation_depth=1,
                progress_cb=on_progress,
                pid_cb=on_pid,
            )
            result = adapter.start_task(req)
            post_git = self.git_auditor.capture_after(canonical_workspace, pre_git) if pre_git is not None else {}

            final_status = result.get("status") or TaskStatus.COMPLETED.value
            out_of_ws = post_git.get("out_of_workspace_files") or []
            error_msg = result.get("error")
            if out_of_ws:
                final_status = TaskStatus.FAILED.value
                error_msg = f"Out-of-workspace file modifications detected: {out_of_ws}"
                self.store.append_audit_event(
                    event_type="workspace_violation_detected",
                    task_id=task_id,
                    agent_id=agent_id,
                    details={"files": out_of_ws},
                )

            summary = redact_secrets(str(result.get("text") or ""))
            merged_result = {
                **result,
                "text": summary,
                "git_audit": {
                    "is_git_repo": post_git.get("is_git_repo", False),
                    "branch": post_git.get("branch"),
                    "head_before": post_git.get("head_before"),
                    "head_after": post_git.get("head_after"),
                    "pre_existing_dirty": post_git.get("pre_existing_dirty", []),
                    "added_files": post_git.get("added_files", []),
                    "modified_files": post_git.get("modified_files", []),
                    "deleted_files": post_git.get("deleted_files", []),
                    "out_of_workspace_files": out_of_ws,
                },
            }
            self.store.update_task(
                task_id,
                status=final_status,
                model=result.get("model") or effective_model,
                reasoning_effort=result.get("reasoning_effort"),
                session_id=result.get("session_id"),
                thread_id=result.get("thread_id"),
                conversation_id=result.get("conversation_id"),
                finished_at=utc_now_iso(),
                progress_note=final_status,
                result_summary=summary[:12000],
                error_message=redact_secrets(str(error_msg)) if error_msg else None,
                result=merged_result,
                changed_files=post_git.get("changed_files") or [],
                diff_stat=post_git.get("diff_stat") or "",
                diff_text=post_git.get("diff_text") or "",
            )
            self.store.append_audit_event(
                event_type="task_finished",
                task_id=task_id,
                agent_id=agent_id,
                details={
                    "source": initiated_by,
                    "status": final_status,
                    "model": result.get("model") or effective_model,
                    "changed_files_count": len(post_git.get("changed_files") or []),
                },
            )
            return self.get_result(task_id)
        except Exception as exc:
            safe_err = redact_secrets(str(exc))
            with self._runtime_lock:
                was_cancelled = task_id in self._cancelled_tasks
            final_st = TaskStatus.CANCELLED.value if was_cancelled else TaskStatus.FAILED.value
            self.store.update_task(
                task_id,
                status=final_st,
                finished_at=utc_now_iso(),
                progress_note=final_st,
                error_message=safe_err,
            )
            self.store.append_audit_event(
                event_type="task_failed",
                task_id=task_id,
                agent_id=agent_id,
                details={"source": initiated_by, "status": final_st, "error": safe_err[:1000]},
            )
            return self.get_result(task_id)
        finally:
            if lock_lease is not None:
                lock_lease.release()
            done_event.set()
            with self._runtime_lock:
                self._task_events.pop(task_id, None)
                self._cancelled_tasks.discard(task_id)

    def delegate_task(
        self,
        *,
        target: str,
        workspace: str,
        prompt: str,
        mode: str | None = None,
        timeout_sec: float | None = None,
        session_id: str | None = None,
        model: str | None = None,
        reasoning_effort: str | None = None,
        parent_task_id: str | None = None,
        caller_agent: str | None = None,
        test_command: str | None = None,
        sync_wait_sec: float | None = 0.0,
        progress_hook: Callable[[str], None] | None = None,
        is_rework: bool = False,
        rework_round: int = 0,
    ) -> dict[str, Any]:
        """Validate routing, workspace, permissions, and dispatch a delegated task."""
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Parameter 'prompt' must be a non-empty string.")

        effective_mode = (mode or self.config.security.default_mode).strip()
        if effective_mode not in {TaskMode.READ_ONLY.value, TaskMode.WORKSPACE_WRITE.value}:
            raise ValueError("Parameter 'mode' must be 'read-only' or 'workspace-write'.")

        leader_agent, executor_agent, delegation_depth = self.router.validate_delegation(
            target_agent=target,
            parent_task_id=parent_task_id,
            caller_agent=caller_agent,
            is_rework=is_rework,
        )

        self._maybe_reload_workspaces()
        workspace_id, canonical_workspace = self.workspace_guard.resolve_workspace(workspace)

        # Preflight dangerous-operation check on the delegated prompt.
        prompt_check = self.permission_manager.check_prompt_for_forbidden_intent(prompt)
        if prompt_check.action == "deny":
            self.store.append_audit_event(
                event_type="delegation_denied",
                agent_id=executor_agent,
                details={
                    "leader_agent": leader_agent,
                    "workspace": canonical_workspace,
                    "rule": prompt_check.matched_rule,
                    "reason": prompt_check.reason,
                },
            )
            raise PermissionError(prompt_check.reason)

        if test_command:
            cmd_check = self.permission_manager.evaluate_command(
                command=test_command,
                workspace_root=canonical_workspace,
                cwd=canonical_workspace,
                agent_id="antigravity",
                mode="workspace-write",
            )
            if cmd_check.action != "allow":
                raise PermissionError(f"test_command rejected by permission policy: {cmd_check.reason}")

        adapter = self.adapters.get(executor_agent)
        if adapter is None:
            raise ValueError(f"No adapter registered for agent '{executor_agent}'.")

        prefs = self.get_agent_preferences().get(executor_agent, {})
        effective_model = model or prefs.get("model")
        effective_effort = reasoning_effort or prefs.get("reasoning_effort")

        effective_timeout = max(10.0, float(timeout_sec or self.config.agents.default_timeout_sec))
        structured_prompt = ensure_structured_task_brief(
            prompt,
            workspace=canonical_workspace,
            mode=effective_mode,
            leader_agent=leader_agent,
            executor_agent=executor_agent,
        )

        task_id = "tsk_" + uuid.uuid4().hex[:10]

        # Acquire cross-process write lock synchronously BEFORE returning if mode is workspace-write,
        # so concurrent callers immediately know if the workspace is busy (T10).
        lock_lease = None
        if effective_mode == TaskMode.WORKSPACE_WRITE.value:
            lock_lease = self.lock_manager.acquire(
                workspace_id=workspace_id,
                workspace_path=canonical_workspace,
                task_id=task_id,
                agent_id=executor_agent,
                wait_timeout_sec=self.config.security.lock_wait_timeout_sec,
            )

        try:
            self.store.create_task(
                task_id=task_id,
                parent_task_id=parent_task_id,
                leader_agent=leader_agent,
                executor_agent=executor_agent,
                delegation_depth=delegation_depth,
                workspace_id=workspace_id,
                workspace_path=canonical_workspace,
                prompt=redact_secrets(structured_prompt),
                mode=effective_mode,
                model=effective_model,
                reasoning_effort=effective_effort,
                session_id=session_id,
                rework_round=rework_round,
                max_rework_rounds=self.config.security.max_rework_rounds,
            )
            self.store.append_audit_event(
                event_type="task_delegated",
                task_id=task_id,
                agent_id=executor_agent,
                details={
                    "leader_agent": leader_agent,
                    "executor_agent": executor_agent,
                    "workspace": canonical_workspace,
                    "mode": effective_mode,
                    "delegation_depth": delegation_depth,
                    "rework_round": rework_round,
                },
            )
        except Exception:
            if lock_lease is not None:
                lock_lease.release()
            raise

        done_event = threading.Event()
        with self._runtime_lock:
            self._task_events[task_id] = done_event

        def _worker() -> None:
            pre_git = self.git_auditor.capture_before(canonical_workspace) if self.config.security.require_git_audit else None
            call_id = self.codex_client.telemetry.start_call(
                tool="bridge_delegate",
                agent=executor_agent,
                model=effective_model,
                reasoning_effort=effective_effort,
                sandbox=effective_mode,
                cwd=canonical_workspace,
                prompt=redact_secrets(prompt),
                thread_id=session_id,
                job_id=task_id,
            )
            t0 = time.monotonic()
            try:
                with self._runtime_lock:
                    if task_id in self._cancelled_tasks:
                        self.store.update_task(
                            task_id,
                            status=TaskStatus.CANCELLED.value,
                            finished_at=utc_now_iso(),
                            progress_note="cancelled before start",
                            error_message="Task cancelled before execution started.",
                        )
                        return

                self.store.update_task(
                    task_id,
                    status=TaskStatus.RUNNING.value,
                    started_at=utc_now_iso(),
                    progress_note=f"running on {executor_agent}",
                )

                def on_progress(note: str) -> None:
                    safe_note = redact_secrets(note)[:300]
                    self.store.update_task(task_id, progress_note=safe_note)
                    self.codex_client.telemetry.update_call(call_id, progress_note=safe_note)
                    if progress_hook is not None:
                        try:
                            progress_hook(safe_note)
                        except Exception:
                            pass

                def on_pid(pid: int) -> None:
                    self.store.update_task(task_id, pid=pid)

                req = TaskRequest(
                    task_id=task_id,
                    target_agent=executor_agent,
                    leader_agent=leader_agent,
                    workspace=canonical_workspace,
                    workspace_id=workspace_id,
                    prompt=structured_prompt,
                    mode=effective_mode,
                    timeout_sec=effective_timeout,
                    model=effective_model,
                    reasoning_effort=effective_effort,
                    session_id=session_id,
                    parent_task_id=parent_task_id,
                    delegation_depth=delegation_depth,
                    rework_round=rework_round,
                    max_rework_rounds=self.config.security.max_rework_rounds,
                    progress_cb=on_progress,
                    pid_cb=on_pid,
                )

                result = adapter.start_task(req)
                post_git = (
                    self.git_auditor.capture_after(canonical_workspace, pre_git)
                    if pre_git is not None
                    else {}
                )

                test_result = None
                if test_command and result.get("status") == TaskStatus.COMPLETED.value:
                    test_result = run_workspace_test_command(
                        workspace=canonical_workspace,
                        command=test_command,
                        permission_manager=self.permission_manager,
                    )

                final_status = result.get("status") or TaskStatus.COMPLETED.value
                out_of_ws = post_git.get("out_of_workspace_files") or []
                error_msg = result.get("error")
                if out_of_ws:
                    final_status = TaskStatus.FAILED.value
                    error_msg = f"Out-of-workspace file modifications detected: {out_of_ws}"
                    self.store.append_audit_event(
                        event_type="workspace_violation_detected",
                        task_id=task_id,
                        agent_id=executor_agent,
                        details={"files": out_of_ws},
                    )

                summary = redact_secrets(str(result.get("text") or ""))
                merged_result = {
                    **result,
                    "text": summary,
                    "git_audit": {
                        "is_git_repo": post_git.get("is_git_repo", False),
                        "branch": post_git.get("branch"),
                        "head_before": post_git.get("head_before"),
                        "head_after": post_git.get("head_after"),
                        "pre_existing_dirty": post_git.get("pre_existing_dirty", []),
                        "added_files": post_git.get("added_files", []),
                        "modified_files": post_git.get("modified_files", []),
                        "deleted_files": post_git.get("deleted_files", []),
                        "out_of_workspace_files": out_of_ws,
                    },
                    "test_result": test_result,
                }

                self.store.update_task(
                    task_id,
                    status=final_status,
                    model=result.get("model"),
                    reasoning_effort=result.get("reasoning_effort"),
                    session_id=result.get("session_id"),
                    thread_id=result.get("thread_id"),
                    conversation_id=result.get("conversation_id"),
                    finished_at=utc_now_iso(),
                    progress_note=final_status,
                    result_summary=summary[:4000],
                    error_message=redact_secrets(error_msg) if error_msg else None,
                    result=merged_result,
                    changed_files=post_git.get("changed_files") or [],
                    diff_stat=post_git.get("diff_stat") or "",
                    diff_text=post_git.get("diff_text") or "",
                    test_result=test_result,
                )
                self.store.append_audit_event(
                    event_type="task_finished",
                    task_id=task_id,
                    agent_id=executor_agent,
                    details={
                        "status": final_status,
                        "model": result.get("model"),
                        "reasoning_effort": result.get("reasoning_effort"),
                        "changed_files_count": len(post_git.get("changed_files") or []),
                        "test_passed": test_result.get("passed") if isinstance(test_result, dict) else None,
                    },
                )
                self.codex_client.telemetry.finish_call(
                    call_id,
                    status=final_status,
                    model=result.get("model"),
                    reasoning_effort=result.get("reasoning_effort"),
                    sandbox=effective_mode,
                    cwd=canonical_workspace,
                    thread_id=result.get("thread_id") or result.get("conversation_id"),
                    duration_ms=int((time.monotonic() - t0) * 1000),
                    token_usage=result.get("token_usage"),
                    summary_preview=summary[:600],
                    changed_files=post_git.get("changed_files") or [],
                    diff_stat=post_git.get("diff_stat") or "",
                    error=error_msg,
                )
            except Exception as exc:
                safe_err = redact_secrets(str(exc))
                with self._runtime_lock:
                    was_cancelled = task_id in self._cancelled_tasks
                final_st = TaskStatus.CANCELLED.value if was_cancelled else TaskStatus.FAILED.value
                self.store.update_task(
                    task_id,
                    status=final_st,
                    finished_at=utc_now_iso(),
                    progress_note=final_st,
                    error_message=safe_err,
                )
                self.store.append_audit_event(
                    event_type="task_failed",
                    task_id=task_id,
                    agent_id=executor_agent,
                    details={"status": final_st, "error": safe_err[:1000]},
                )
                self.codex_client.telemetry.finish_call(
                    call_id,
                    status=final_st,
                    model=model,
                    reasoning_effort=reasoning_effort,
                    sandbox=effective_mode,
                    cwd=canonical_workspace,
                    duration_ms=int((time.monotonic() - t0) * 1000),
                    error=safe_err,
                )
                self.logger.error("Task %s (%s) ended with %s: %s", task_id, executor_agent, final_st, safe_err)
            finally:
                if lock_lease is not None:
                    lock_lease.release()
                done_event.set()

        threading.Thread(target=_worker, name=f"bridge-task-{task_id}", daemon=True).start()

        wait_sec = max(0.0, min(float(sync_wait_sec or 0.0), MAX_SAFE_WAIT_SEC))
        if wait_sec > 0:
            done_event.wait(timeout=wait_sec)

        snapshot = self.get_task_status(task_id)
        if snapshot["status"] not in TERMINAL_TASK_STATUSES:
            snapshot["next_action"] = (
                f"Task is running in the background. Call bridge_task_status(task_id='{task_id}', wait_sec=60) "
                "to wait for completion."
            )
        return snapshot

    def request_rework(
        self,
        *,
        task_id: str,
        failure_reason: str,
        acceptance_criteria: str,
        test_command: str | None = None,
        timeout_sec: float | None = None,
        sync_wait_sec: float | None = 0.0,
        progress_hook: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        """Request a controlled rework round (strictly capped at max_rework_rounds=2)."""
        prev = self.store.get_task(task_id)
        if prev is None:
            raise ValueError(f"Unknown task_id: {task_id}")
        if not failure_reason or not failure_reason.strip():
            raise ValueError("Parameter 'failure_reason' is required for rework.")
        if not acceptance_criteria or not acceptance_criteria.strip():
            raise ValueError("Parameter 'acceptance_criteria' is required for rework.")

        if _TEST_WEAKEN_RE.search(failure_reason) or _TEST_WEAKEN_RE.search(acceptance_criteria):
            raise PermissionError(
                "Rework rejected: deleting or weakening tests/acceptance criteria to pass checks is forbidden."
            )

        next_round = int(prev.get("rework_round") or 0) + 1
        max_rounds = min(2, int(prev.get("max_rework_rounds") or self.config.security.max_rework_rounds))
        if next_round > max_rounds:
            self.store.append_audit_event(
                event_type="rework_limit_reached",
                task_id=task_id,
                agent_id=prev.get("executor_agent"),
                details={
                    "previous_round": prev.get("rework_round"),
                    "max_rework_rounds": max_rounds,
                    "failure_reason": failure_reason[:500],
                },
            )
            return {
                "handoff_to_user": True,
                "status": "rework_limit_reached",
                "task_id": task_id,
                "rework_round": prev.get("rework_round"),
                "max_rework_rounds": max_rounds,
                "message": (
                    f"Maximum automatic rework rounds ({max_rounds}) reached. "
                    "Automatic retries stopped; please review diff/errors and decide next steps."
                ),
            }

        rework_prompt = build_rework_brief(
            original_prompt=prev.get("prompt") or "",
            previous_summary=prev.get("result_summary") or prev.get("error_message") or "",
            failure_reason=failure_reason,
            acceptance_criteria=acceptance_criteria,
            rework_round=next_round,
            max_rework_rounds=max_rounds,
            workspace=prev["workspace_path"],
        )

        return self.delegate_task(
            target=prev["executor_agent"],
            workspace=prev["workspace_path"],
            prompt=rework_prompt,
            mode=prev.get("mode") or TaskMode.WORKSPACE_WRITE.value,
            timeout_sec=timeout_sec,
            session_id=prev.get("session_id"),
            model=prev.get("model"),
            reasoning_effort=prev.get("reasoning_effort"),
            parent_task_id=task_id,
            test_command=test_command,
            sync_wait_sec=sync_wait_sec,
            progress_hook=progress_hook,
            is_rework=True,
            rework_round=next_round,
        )

    def get_task_status(self, task_id: str, *, wait_sec: float = 0.0) -> dict[str, Any]:
        task = self.store.get_task(task_id)
        if task is None:
            raise ValueError(f"Unknown task_id: {task_id}")
        wait_budget = max(0.0, min(float(wait_sec or 0.0), MAX_SAFE_WAIT_SEC))
        if wait_budget > 0 and task["status"] not in TERMINAL_TASK_STATUSES:
            with self._runtime_lock:
                event = self._task_events.get(task_id)
            if event is not None:
                event.wait(timeout=wait_budget)
            else:
                # Cross-process poll via SQLite when task is owned by another MCP process.
                deadline = time.monotonic() + wait_budget
                while time.monotonic() < deadline:
                    time.sleep(0.25)
                    latest = self.store.get_task(task_id)
                    if latest is None or latest["status"] in TERMINAL_TASK_STATUSES:
                        break
            task = self.store.get_task(task_id) or task

        return {
            "task_id": task["task_id"],
            "parent_task_id": task["parent_task_id"],
            "leader_agent": task["leader_agent"],
            "executor_agent": task["executor_agent"],
            "delegation_depth": task["delegation_depth"],
            "workspace_id": task["workspace_id"],
            "workspace": task["workspace_path"],
            "mode": task["mode"],
            "status": task["status"],
            "model": task["model"],
            "reasoning_effort": task["reasoning_effort"],
            "session_id": task["session_id"],
            "thread_id": task["thread_id"],
            "conversation_id": task["conversation_id"],
            "rework_round": task["rework_round"],
            "max_rework_rounds": task["max_rework_rounds"],
            "progress_note": task["progress_note"],
            "created_at": task["created_at"],
            "started_at": task["started_at"],
            "finished_at": task["finished_at"],
            "updated_at": task["updated_at"],
            "result_summary": task["result_summary"],
            "error_message": task["error_message"],
            "changed_files": task["changed_files"],
            "diff_stat": task["diff_stat"],
            "test_result": task["test_result"],
        }

    def get_task_history(
        self,
        *,
        limit: int = 50,
        status: str | None = None,
        workspace: str | None = None,
        executor_agent: str | None = None,
    ) -> dict[str, Any]:
        ws_id = None
        if workspace:
            ws_id, _ = self.workspace_guard.resolve_workspace(workspace)
        tasks = self.store.list_tasks(
            limit=limit,
            status=status,
            workspace_id=ws_id,
            executor_agent=executor_agent,
        )
        return {
            "count": len(tasks),
            "tasks": [
                {
                    "task_id": t["task_id"],
                    "parent_task_id": t["parent_task_id"],
                    "leader_agent": t["leader_agent"],
                    "executor_agent": t["executor_agent"],
                    "workspace": t["workspace_path"],
                    "mode": t["mode"],
                    "status": t["status"],
                    "model": t["model"],
                    "reasoning_effort": t["reasoning_effort"],
                    "rework_round": t["rework_round"],
                    "created_at": t["created_at"],
                    "finished_at": t["finished_at"],
                    "changed_files_count": len(t.get("changed_files") or []),
                    "result_summary": (t.get("result_summary") or "")[:300],
                    "error_message": t.get("error_message"),
                }
                for t in tasks
            ],
        }

    def cancel_task(self, task_id: str) -> dict[str, Any]:
        task = self.store.get_task(task_id)
        if task is None:
            raise ValueError(f"Unknown task_id: {task_id}")
        if task["status"] in TERMINAL_TASK_STATUSES:
            return self.get_task_status(task_id)

        with self._runtime_lock:
            self._cancelled_tasks.add(task_id)
            event = self._task_events.get(task_id)

        self.store.update_task(
            task_id,
            status=TaskStatus.CANCELLING.value,
            progress_note="cancelling task",
        )
        adapter = self.adapters.get(task["executor_agent"])
        if adapter is not None:
            try:
                adapter.cancel_task(task_id)
            except Exception:
                pass

        # Cancel any pending approvals belonging to this task so waiting handlers unblock.
        for apr in self.approval_manager.list_pending(task_id=task_id):
            try:
                self.approval_manager.respond(
                    apr["approval_id"],
                    decision="cancel",
                    reason="Parent task was cancelled.",
                )
            except ValueError:
                pass

        if event is not None:
            event.wait(timeout=5.0)

        latest = self.store.get_task(task_id)
        if latest and latest["status"] not in TERMINAL_TASK_STATUSES:
            self.store.update_task(
                task_id,
                status=TaskStatus.CANCELLED.value,
                finished_at=utc_now_iso(),
                progress_note="cancelled",
                error_message="Task cancelled by user.",
            )
            # If the lock row is still held by this task and no process is alive, reclaim it safely.
            lock_row = self.lock_manager.inspect_lock(latest["workspace_id"])
            if lock_row and lock_row["owner_task_id"] == task_id and not lock_row["owner_alive"]:
                self.lock_manager.try_reclaim_stale_lock(latest["workspace_id"])

        self.store.append_audit_event(
            event_type="task_cancelled",
            task_id=task_id,
            agent_id=task["executor_agent"],
            details={"workspace_id": task["workspace_id"]},
        )
        return self.get_task_status(task_id)

    def get_result(self, task_id: str) -> dict[str, Any]:
        task = self.store.get_task(task_id)
        if task is None:
            raise ValueError(f"Unknown task_id: {task_id}")
        return {
            "task_id": task["task_id"],
            "leader_agent": task["leader_agent"],
            "executor_agent": task["executor_agent"],
            "workspace": task["workspace_path"],
            "mode": task["mode"],
            "status": task["status"],
            "model": task["model"],
            "reasoning_effort": task["reasoning_effort"],
            "session_id": task["session_id"],
            "thread_id": task["thread_id"],
            "conversation_id": task["conversation_id"],
            "rework_round": task["rework_round"],
            "max_rework_rounds": task["max_rework_rounds"],
            "result_summary": task["result_summary"],
            "error_message": task["error_message"],
            "changed_files": task["changed_files"],
            "diff_stat": task["diff_stat"],
            "test_result": task["test_result"],
            "result": task["result"],
        }

    def get_diff(self, task_id: str) -> dict[str, Any]:
        task = self.store.get_task(task_id)
        if task is None:
            raise ValueError(f"Unknown task_id: {task_id}")
        git_audit = (task.get("result") or {}).get("git_audit") or {}
        return {
            "task_id": task["task_id"],
            "workspace": task["workspace_path"],
            "status": task["status"],
            "branch": git_audit.get("branch"),
            "head_before": git_audit.get("head_before"),
            "head_after": git_audit.get("head_after"),
            "pre_existing_dirty": git_audit.get("pre_existing_dirty", []),
            "changed_files": task.get("changed_files") or [],
            "added_files": git_audit.get("added_files", []),
            "modified_files": git_audit.get("modified_files", []),
            "deleted_files": git_audit.get("deleted_files", []),
            "out_of_workspace_files": git_audit.get("out_of_workspace_files", []),
            "diff_stat": task.get("diff_stat") or "",
            "diff_text": task.get("diff_text") or "",
        }

    def run_tests(self, *, workspace: str, command: str, task_id: str | None = None, timeout_sec: float = 300.0) -> dict[str, Any]:
        self._maybe_reload_workspaces()
        _, canonical_workspace = self.workspace_guard.resolve_workspace(workspace)
        result = run_workspace_test_command(
            workspace=canonical_workspace,
            command=command,
            permission_manager=self.permission_manager,
            timeout_sec=timeout_sec,
        )
        if task_id:
            self.store.update_task(task_id, test_result=result)
        self.store.append_audit_event(
            event_type="workspace_test_run",
            task_id=task_id,
            details={
                "workspace": canonical_workspace,
                "command": command,
                "passed": result["passed"],
                "exit_code": result["exit_code"],
            },
        )
        return result

    def pending_approvals(self, *, task_id: str | None = None, include_resolved: bool = False) -> dict[str, Any]:
        items = (
            self.approval_manager.list_all(task_id=task_id)
            if include_resolved
            else self.approval_manager.list_pending(task_id=task_id)
        )
        return {
            "count": len(items),
            "approvals": items,
        }

    def respond_approval(self, *, approval_id: str, decision: str, reason: str | None = None) -> dict[str, Any]:
        return self.approval_manager.respond(approval_id, decision=decision, reason=reason)

    def get_audit_log(
        self,
        *,
        task_id: str | None = None,
        agent_id: str | None = None,
        event_type: str | None = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        events = self.store.list_audit_events(
            task_id=task_id,
            agent_id=agent_id,
            event_type=event_type,
            limit=limit,
        )
        return {
            "count": len(events),
            "events": events,
        }

    def shutdown(self) -> None:
        self.codex_client.shutdown()
        for logger in (self.logger, self.codex_logger, self.agy_logger, self.claude_logger, self.workbuddy_logger):
            for handler in list(logger.handlers):
                try:
                    handler.flush()
                    handler.close()
                except Exception:
                    pass
                logger.removeHandler(handler)
