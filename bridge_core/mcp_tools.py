"""Bridge MCP tool definitions, resource definitions, formatting, and dispatcher."""

from __future__ import annotations

from collections.abc import Callable
import json
from typing import Any

from bridge_core.coordinator import BridgeCoordinator
from codex_mcp.client import DEFAULT_SYNC_WAIT_SEC, MAX_SAFE_WAIT_SEC, _validate_wait


BRIDGE_DASHBOARD_URI = "ui://bridge/dashboard.html"
MIME_MCP_APP = "text/html;profile=mcp-app"

BRIDGE_RESOURCES: list[dict[str, Any]] = [
    {
        "uri": BRIDGE_DASHBOARD_URI,
        "name": "Bidirectional AI Bridge Console",
        "description": (
            "Unified dual-agent console showing manual leader selection, Antigravity & Codex status, "
            "active tasks, history, changed files, Git diff, pending approvals, workspace locks, and audit logs."
        ),
        "mimeType": MIME_MCP_APP,
        "_meta": {"ui": {"prefersBorder": False}},
    }
]

BRIDGE_TOOLS: list[dict[str, Any]] = [
    {
        "name": "bridge_status",
        "description": (
            "Inspect current manually selected leader agent, Antigravity & Codex status, "
            "registered workspaces, active tasks, locks, and pending approvals."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "refresh_agents": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "bridge_select_leader",
        "description": (
            "Manually select the active leader agent ('antigravity' or 'codex'). "
            "Must only be invoked when the user explicitly requests a leader change; agents must never override this."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "leader": {"type": "string", "enum": ["antigravity", "codex"]},
            },
            "required": ["leader"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "bridge_list_agents",
        "description": "List available Bridge agents (Antigravity and Codex) with binary path, version, and health.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "refresh": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "bridge_list_workspaces",
        "description": "List registered allowlisted workspaces and their current cross-process write lock state.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "bridge_delegate",
        "description": (
            "Delegate a structured task from the manually selected leader to the other agent "
            "('codex' or 'antigravity') inside a registered workspace. Enforces workspace allowlist, "
            "cross-process write locking, single-level delegation (no recursion), permissions, and Git audit."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "enum": ["codex", "antigravity"]},
                "workspace": {"type": "string", "minLength": 1, "description": "Registered workspace path or workspace_id."},
                "prompt": {"type": "string", "minLength": 1, "description": "Structured Task Brief or goal description."},
                "mode": {
                    "type": "string",
                    "enum": ["read-only", "workspace-write"],
                    "default": "workspace-write",
                },
                "timeout_sec": {"type": "number", "minimum": 10, "maximum": 3600, "default": 600},
                "session_id": {"type": "string", "description": "Optional target agent thread_id or conversation_id."},
                "model": {"type": "string", "description": "Optional target agent model id."},
                "reasoning_effort": {"type": "string", "description": "Optional reasoning effort level."},
                "parent_task_id": {"type": "string", "description": "Optional parent task ID (checked for recursion)."},
                "test_command": {"type": "string", "description": "Optional allowlisted test command to run after completion."},
                "sync_wait_sec": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": MAX_SAFE_WAIT_SEC,
                    "default": DEFAULT_SYNC_WAIT_SEC,
                },
            },
            "required": ["target", "workspace", "prompt"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": True},
    },
    {
        "name": "bridge_request_rework",
        "description": (
            "Request a structured rework round for a previously delegated task (capped at max 2 automatic rounds). "
            "Requires explicit failure_reason and acceptance_criteria; never deletes or weakens tests."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "minLength": 1},
                "failure_reason": {"type": "string", "minLength": 1},
                "acceptance_criteria": {"type": "string", "minLength": 1},
                "test_command": {"type": "string"},
                "timeout_sec": {"type": "number", "minimum": 10, "maximum": 3600},
                "sync_wait_sec": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": MAX_SAFE_WAIT_SEC,
                    "default": DEFAULT_SYNC_WAIT_SEC,
                },
            },
            "required": ["task_id", "failure_reason", "acceptance_criteria"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": True},
    },
    {
        "name": "bridge_task_status",
        "description": "Query live or persisted status, model, progress, and changed files for a Bridge task.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "minLength": 1},
                "wait_sec": {"type": "number", "minimum": 0, "maximum": MAX_SAFE_WAIT_SEC, "default": 0},
            },
            "required": ["task_id"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "bridge_task_history",
        "description": "List recent Bridge delegated tasks across both agents.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
                "status": {"type": "string"},
                "workspace": {"type": "string"},
                "executor_agent": {"type": "string", "enum": ["codex", "antigravity"]},
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "bridge_cancel_task",
        "description": "Cancel a running or queued Bridge task and release its workspace write lock.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "minLength": 1},
            },
            "required": ["task_id"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False},
    },
    {
        "name": "bridge_get_result",
        "description": "Fetch full execution summary, model/session metadata, changed files, and test result for a task.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "minLength": 1},
            },
            "required": ["task_id"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "bridge_get_diff",
        "description": "Inspect branch, HEAD commits, changed files, diff_stat, unified diff, and boundary audit for a task.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "minLength": 1},
            },
            "required": ["task_id"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "bridge_pending_approvals",
        "description": "List pending (or all) high-risk operation approvals awaiting human review.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string"},
                "include_resolved": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "bridge_respond_approval",
        "description": "Approve, reject, or cancel a pending high-risk Bridge approval request.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "approval_id": {"type": "string", "minLength": 1},
                "decision": {"type": "string", "enum": ["approve", "reject", "cancel"]},
                "reason": {"type": "string"},
            },
            "required": ["approval_id", "decision"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "bridge_get_audit_log",
        "description": "Query structured Bridge security, delegation, lock, approval, and task audit events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string"},
                "agent_id": {"type": "string"},
                "event_type": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 500, "default": 100},
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "bridge_run_tests",
        "description": "Run an allowlisted test/lint/build command inside a registered workspace and record results.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "minLength": 1},
                "command": {"type": "string", "minLength": 1},
                "task_id": {"type": "string"},
                "timeout_sec": {"type": "number", "minimum": 5, "maximum": 1800, "default": 300},
            },
            "required": ["workspace", "command"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "bridge_get_quotas",
        "description": "Fetch live 5h/weekly quota usage, available model lists, and saved model/effort selections for both Antigravity and Codex.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "force": {"type": "boolean", "default": False},
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "bridge_set_model",
        "description": "Save default model and reasoning effort selection for Antigravity or Codex used by Bridge delegations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "agent_id": {"type": "string", "enum": ["antigravity", "codex"]},
                "model": {"type": "string"},
                "reasoning_effort": {"type": "string"},
            },
            "required": ["agent_id"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "bridge_open_console",
        "description": "Open the Unified Bidirectional AI Bridge Console UI (leader selector, dual agents, tasks, diff, approvals).",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
        "_meta": {
            "ui": {"resourceUri": BRIDGE_DASHBOARD_URI},
            "com.google.antigravity/ui": {
                "entrypoints": [
                    {"type": "aux_pane", "title": "双向协作控制台"},
                    {"type": "global", "title": "双向协作控制台"},
                ]
            },
        },
    },
]

BRIDGE_TOOL_NAMES = frozenset(t["name"] for t in BRIDGE_TOOLS)


def _req_str(args: dict[str, Any], key: str) -> str:
    val = args.get(key)
    if not isinstance(val, str) or not val.strip():
        raise ValueError(f"Parameter '{key}' must be a non-empty string.")
    return val.strip()


def call_bridge_tool(
    coordinator: BridgeCoordinator,
    name: str,
    args: dict[str, Any],
    *,
    can_wait: bool = True,
    progress_hook: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    if name in {"bridge_status", "bridge_open_console"}:
        return coordinator.get_status(refresh_agents=bool(args.get("refresh_agents", False)))
    if name == "bridge_select_leader":
        return coordinator.select_leader(_req_str(args, "leader"), initiated_by="user")
    if name == "bridge_list_agents":
        return coordinator.list_agents(refresh=bool(args.get("refresh", False)))
    if name == "bridge_list_workspaces":
        return coordinator.list_workspaces()
    if name == "bridge_delegate":
        requested_wait = (
            _validate_wait(args["sync_wait_sec"], "sync_wait_sec")
            if "sync_wait_sec" in args
            else DEFAULT_SYNC_WAIT_SEC
        )
        wait_sec = requested_wait if can_wait else 0.0
        return coordinator.delegate_task(
            target=_req_str(args, "target"),
            workspace=_req_str(args, "workspace"),
            prompt=_req_str(args, "prompt"),
            mode=args.get("mode"),
            timeout_sec=args.get("timeout_sec"),
            session_id=args.get("session_id"),
            model=args.get("model"),
            reasoning_effort=args.get("reasoning_effort"),
            parent_task_id=args.get("parent_task_id"),
            test_command=args.get("test_command"),
            sync_wait_sec=wait_sec,
            progress_hook=progress_hook,
        )
    if name == "bridge_request_rework":
        requested_wait = (
            _validate_wait(args["sync_wait_sec"], "sync_wait_sec")
            if "sync_wait_sec" in args
            else DEFAULT_SYNC_WAIT_SEC
        )
        wait_sec = requested_wait if can_wait else 0.0
        return coordinator.request_rework(
            task_id=_req_str(args, "task_id"),
            failure_reason=_req_str(args, "failure_reason"),
            acceptance_criteria=_req_str(args, "acceptance_criteria"),
            test_command=args.get("test_command"),
            timeout_sec=args.get("timeout_sec"),
            sync_wait_sec=wait_sec,
            progress_hook=progress_hook,
        )
    if name == "bridge_task_status":
        requested_wait = _validate_wait(args.get("wait_sec", 0.0), "wait_sec")
        wait_sec = requested_wait if can_wait else 0.0
        return coordinator.get_task_status(_req_str(args, "task_id"), wait_sec=wait_sec)
    if name == "bridge_task_history":
        return coordinator.get_task_history(
            limit=int(args.get("limit", 50)),
            status=args.get("status"),
            workspace=args.get("workspace"),
            executor_agent=args.get("executor_agent"),
        )
    if name == "bridge_cancel_task":
        return coordinator.cancel_task(_req_str(args, "task_id"))
    if name == "bridge_get_result":
        return coordinator.get_result(_req_str(args, "task_id"))
    if name == "bridge_get_diff":
        return coordinator.get_diff(_req_str(args, "task_id"))
    if name == "bridge_pending_approvals":
        return coordinator.pending_approvals(
            task_id=args.get("task_id"),
            include_resolved=bool(args.get("include_resolved", False)),
        )
    if name == "bridge_respond_approval":
        return coordinator.respond_approval(
            approval_id=_req_str(args, "approval_id"),
            decision=_req_str(args, "decision"),
            reason=args.get("reason"),
        )
    if name == "bridge_get_audit_log":
        return coordinator.get_audit_log(
            task_id=args.get("task_id"),
            agent_id=args.get("agent_id"),
            event_type=args.get("event_type"),
            limit=int(args.get("limit", 100)),
        )
    if name == "bridge_run_tests":
        return coordinator.run_tests(
            workspace=_req_str(args, "workspace"),
            command=_req_str(args, "command"),
            task_id=args.get("task_id"),
            timeout_sec=float(args.get("timeout_sec", 300.0)),
        )
    if name == "bridge_get_quotas":
        return coordinator.get_dual_quota_and_models(force=bool(args.get("force", False)))
    if name == "bridge_set_model":
        return coordinator.set_agent_model(
            agent_id=_req_str(args, "agent_id"),
            model=args.get("model"),
            reasoning_effort=args.get("reasoning_effort"),
        )
    raise LookupError(f"Unknown bridge tool: {name}")


def format_bridge_tool_output(name: str, data: dict[str, Any]) -> str:
    if name in {"bridge_status", "bridge_open_console"}:
        header = (
            f"[Bridge Status | Leader: {data.get('leader_agent') or 'unselected'} | "
            f"Active Tasks: {len(data.get('active_tasks') or [])} | "
            f"Pending Approvals: {len(data.get('pending_approvals') or [])}]"
        )
    elif name == "bridge_select_leader":
        header = (
            f"[Bridge Leader Selected: {data.get('leader_agent')} | "
            f"Executor: {data.get('executor_agent')}]"
        )
    elif name in {"bridge_delegate", "bridge_request_rework", "bridge_task_status", "bridge_cancel_task", "bridge_get_result"}:
        header = (
            f"[Bridge Task {data.get('task_id')} | Status: {data.get('status')} | "
            f"Leader: {data.get('leader_agent')} -> Executor: {data.get('executor_agent')} | "
            f"Model: {data.get('model') or 'default'}]"
        )
    elif name == "bridge_get_diff":
        header = (
            f"[Bridge Diff {data.get('task_id')} | Branch: {data.get('branch') or 'n/a'} | "
            f"Changed Files: {len(data.get('changed_files') or [])}]"
        )
    elif name in {"bridge_pending_approvals", "bridge_respond_approval"}:
        header = f"[Bridge Approvals | Tool: {name}]"
    else:
        header = f"[Bridge | {name}]"
    return f"{header}\n{json.dumps(data, ensure_ascii=False, separators=(',', ':'))}"
