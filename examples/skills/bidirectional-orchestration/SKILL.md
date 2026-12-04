---
name: bidirectional-orchestration
description: Standard operating procedure for manual-leader bidirectional collaboration between Antigravity and Codex via Bidirectional AI Bridge MCP.
---

# Bidirectional AI Bridge Orchestration Skill

## 1. Before Delegating
1. Call `bridge_status` to confirm the user-selected `leader_agent` (`antigravity` or `codex`), registered workspaces, and whether any workspace lock or pending approval exists.
2. If `leader_agent` is unset, ask the user which agent should act as leader and only call `bridge_select_leader` upon explicit user instruction.
3. Verify the target workspace is listed in `bridge_list_workspaces`. Never pass arbitrary unregistered paths.

## 2. Delegating with a Structured Task Brief
Call `bridge_delegate` with:
- `target`: the other agent (`codex` if leader is `antigravity`, or `antigravity` if leader is `codex`)
- `workspace`: registered workspace path or `workspace_id`
- `mode`: `"read-only"` or `"workspace-write"`
- `prompt`: concise structured Task Brief containing 目标 / 项目背景 / 修改范围 / 禁止事项 / 技术约束 / 验收标准 / 当前状态 / 返回要求
- `test_command` (optional): allowlisted verification command (e.g., `python -m unittest discover -s tests`)

## 3. Monitoring, Approvals, and Acceptance
1. If `bridge_delegate` returns `status="running"`, poll `bridge_task_status(task_id=..., wait_sec=60)` until terminal status.
2. If `status="waiting_approval"`, call `bridge_pending_approvals` and present the risk details to the user. Wait for user confirmation before calling `bridge_respond_approval`.
3. Once completed, inspect `bridge_get_result` and `bridge_get_diff`. Confirm `out_of_workspace_files` is empty and review `changed_files`, `diff_stat`, and `test_result`.
4. Do NOT auto-commit or push. Report exact model, reasoning effort, changed files, diff summary, and test output to the user.

## 4. Controlled Rework Loop (Max 2 Rounds)
1. If review or tests fail, call `bridge_request_rework` with a concrete `failure_reason` and explicit `acceptance_criteria`.
2. Never delete or weaken tests to pass checks.
3. After 2 rework rounds, stop automatic retries and hand the diff and failure report back to the user.
