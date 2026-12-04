# MCP Bridge v2 Design Spec — Multi-Agent Registry & Group Chat (`@mention` Room)

**Date**: 2026-12-04  
**Status**: Draft for Review  
**Target Repository**: `antigravity-codex-mcp` (local branch `feature/multi-agent-chat`, local-only until user approval)  
**Constraints**: Pure Python 3.11+ stdlib backend (zero third-party Python dependencies), zero credential/cookie extraction, strict workspace isolation & Git audit, unified ChatGPT-style neutral Web Console UI with live `中文 / EN` switching.

---

## 1. Goals & Non-Goals

### Goals
1. **Extensible Multi-Agent Registry**: Generalize the existing 2-agent bridge (`antigravity`, `codex`) to support:
   - **4 Built-in Local CLI Agents** (using existing official subscriptions/logins with zero credential extraction):
     - `@antigravity` (`agy --output-format stream-json` + `agy usage --json`)
     - `@codex` (`codex app-server --stdio` + official rate-limits RPC)
     - `@claude` (`claude` / `claude.cmd -p --output-format stream-json --verbose`)
     - `@workbuddy` (`codebuddy` / `codebuddy.cmd -p --output-format stream-json`, auto-synced with logged-in WorkBuddy Desktop)
   - **Optional Custom API Agents** (`@<handle>`): OpenAI-compatible (`/v1/chat/completions`) and Anthropic Messages (`/v1/messages`) providers implemented with Python stdlib `urllib.request`, strictly **read-only** by default (discussion, architecture, code review, patch proposals).
2. **Group Chat Room (`协作群聊 / Group Chat`)**:
   - Users send a message mentioning one or more agents (`@antigravity`, `@codex`, `@claude`, `@workbuddy`, `@<custom>`, or `@all` in read-only mode).
   - **Concurrency & Safety**: Read-only mentions and API agents run **in parallel**; workspace-write mentions run **serially in mention order** through `BridgeCoordinator` using the existing OS + SQLite `WorkspaceLockManager`, `WorkspaceGuard`, `PermissionManager`, and `GitAuditor` (never auto-commits or pushes).
   - **One-Click Confirmed Handoff**: When an agent suggests handing off to another agent (`@target`), the engine creates a `pending` handoff card; execution only starts after explicit user approval (zero runaway loops or silent quota burn).
   - **Compact Context Assembly**: Each mentioned agent receives a structured prompt containing the room's workspace context + compact summary of the last 6 messages + the user's request.
3. **Unified Visual Style & Bilingual UI**:
   - Strictly reuse `ui/src/bridge-dashboard/styles.ts` neutral ChatGPT tokens (`#FFFFFF`, `#F7F7F8`, `#0D0D0D`, `#E5E5E5`, typography & spacing scale).
   - 100% bilingual via `tr(zh, en)` across all new UI components, pages, dialogs, and toasts.
4. **Full Backward Compatibility**:
   - Preserve all 18 `bridge_*` MCP tools, all 15 upstream `codex_*` MCP tools, manual leader delegation, and all 6 existing Console pages.

### Non-Goals
- No IM bot integration (Feishu / Discord / Telegram) in this phase.
- No direct filesystem write execution for custom API models (API models remain read-only discussion/review participants).
- No plaintext API key storage in SQLite, `bridge.toml`, logs, or frontend payloads.

---

## 2. Architecture & Component Boundaries

```mermaid
flowchart LR
    UI["Web Console UI (ui/src/bridge-dashboard)<br/>Group Chat + Overview + Settings (中文 / EN)"]
    HTTP["web_console.py (127.0.0.1 HTTP API)"]
    ROOM["bridge_core/chat_room.py<br/>Mention Parser · Context Builder · Dispatcher · Handoffs"]
    COORD["bridge_core/coordinator.py<br/>Multi-Agent Registry · Locks · Permissions · Git Audit"]
    STORE["bridge_core/state_store.py (SQLite WAL)<br/>chat_rooms · chat_messages · chat_handoffs · custom_agents"]

    subgraph BuiltinCLI["Built-in CLI Adapters"]
        AGY["AntigravityAdapter (agy)"]
        CDX["CodexAdapter (codex app-server)"]
        CLD["ClaudeCodeAdapter (claude)"]
        WBD["WorkBuddyAdapter (codebuddy)"]
    end

    subgraph CustomAPI["Optional API Adapters (Read-Only)"]
        API["ApiAgentAdapter (OpenAI / Anthropic via urllib)"]
    end

    UI <--> HTTP
    HTTP <--> ROOM
    HTTP <--> COORD
    ROOM <--> COORD
    ROOM <--> STORE
    COORD <--> STORE
    COORD <--> BuiltinCLI
    COORD <--> CustomAPI
```

### 2.1 Adapter Capabilities & Discovery
Extend `AgentAdapter` in `bridge_core/models.py` with clean capability attributes (with backward-compatible defaults):
- `agent_kind: str = "cli"` (`"cli"` | `"api"`)
- `handle: str` (normalized lowercase mention handle, e.g. `"antigravity"`, `"codex"`, `"claude"`, `"workbuddy"`, or custom handle matching `^[a-z0-9][a-z0-9_-]{1,23}$`)
- `can_write_workspace: bool = True` (`False` for custom API adapters)

#### New Adapters
1. **`claude_mcp/adapter.py` (`ClaudeCodeAdapter`)**:
   - **Discovery**: Check `bridge.toml` `[agents].claude_bin`, env `CLAUDE_BIN`, `shutil.which("claude.cmd")` / `shutil.which("claude")`, and `%APPDATA%\npm\claude.cmd` on Windows.
   - **Execution**: Spawns `claude -p <prompt> --output-format stream-json --verbose` inside `task.workspace` with mode-specific permission constraints (`--permission-mode plan` for `read-only`, `--permission-mode acceptEdits` for `workspace-write`, plus `--model <model>` when configured). Parses streaming JSON lines for progress milestones, final assistant result, session ID, model used, and token usage.
   - **Health Check**: Runs `claude --version`; reports `ok: true/false`, binary path, version, and error hint if missing.
2. **`workbuddy_mcp/adapter.py` (`WorkBuddyAdapter`)**:
   - **Discovery**: Check `bridge.toml` `[agents].workbuddy_bin`, env `WORKBUDDY_BIN` / `CODEBUDDY_BIN`, `shutil.which("codebuddy.cmd")` / `shutil.which("codebuddy")` / `shutil.which("workbuddy")`, and `%APPDATA%\npm\codebuddy.cmd` on Windows.
   - **Execution**: Spawns `codebuddy -p <prompt> --output-format stream-json` inside `task.workspace` (inheriting the official CLI's synced WorkBuddy Desktop account without reading any local token files). Maps `read-only` / `workspace-write` flags safely and parses JSON-stream or plain-text output cleanly.
   - **Graceful Offline State**: When `codebuddy` CLI is not installed yet, `health_check()` returns `ok: false` with an actionable setup hint (`npm i -g @tencent-ai/codebuddy-code` or set `workbuddy_bin` in `bridge.toml`), without affecting any other agent.
3. **`bridge_core/api_agent.py` (`ApiAgentAdapter`)**:
   - **Protocols**:
     - `openai_compatible`: `POST <base_url>/chat/completions` (`Authorization: Bearer <env_val>`).
     - `anthropic`: `POST <base_url>/messages` (`x-api-key: <env_val>`, `anthropic-version: 2023-06-01`).
   - **Security**:
     - `can_write_workspace = False`; rejects `workspace-write` execution attempts cleanly (or auto-downgrades to read-only advisory in group chat).
     - Stores **only** `api_key_env` (e.g. `DEEPSEEK_API_KEY`) in SQLite `custom_agents`; reads secret strictly at runtime via `os.environ.get(api_key_env)`. Never persists plaintext keys, never logs headers, never returns key values in any API payload.
     - Validates `base_url` scheme (`https://` or `http://127.0.0.1` / `http://localhost` for local LLM servers like Ollama/vLLM).
     - Supports `health_check()` (verifies env var presence & endpoint reachability on explicit test).

### 2.2 Config & Coordinator Extensions
- `bridge_core/models.py` (`AgentBinaryConfig`): add optional `claude_bin: str | None = None` and `workbuddy_bin: str | None = None`.
- `bridge_core/config.py`: load `[agents].claude_bin` and `[agents].workbuddy_bin` from `bridge.toml` (backward-compatible if omitted).
- `bridge_core/coordinator.py`:
  - Support dynamic registration/unregistration of custom API agents backed by `StateStore.list_custom_agents()`.
  - Generalize `delegate_task` / `run_agent_task` so both classic leader-to-executor delegation AND group-chat targeted invocations reuse the exact same workspace validation, OS+SQLite write lock, Git diff audit, permission guard, approval flow, and secret redaction.
  - Keep `leader_agent` restricted to full-capability workspace-write CLI agents (defaults to `antigravity` / `codex`, also allows `claude` / `workbuddy` if explicitly selected by user).
  - Keep `get_dual_quota_and_models()` backward-compatible while exposing `agents` metadata (`handle`, `kind`, `can_write_workspace`, `enabled`, `online`, `selected_model`) for the multi-agent UI.

---

## 3. SQLite Schema & Group Chat Engine (`bridge_core/chat_room.py`)

### 3.1 New SQLite Tables (Additive Migration in `bridge_core/state_store.py`)
1. **`custom_agents`**:
   - `agent_id TEXT PRIMARY KEY` (e.g. `api_deepseek`)
   - `handle TEXT UNIQUE NOT NULL` (lowercase `@handle`, e.g. `deepseek`)
   - `display_name TEXT NOT NULL`
   - `provider_type TEXT NOT NULL` (`openai_compatible` | `anthropic`)
   - `base_url TEXT NOT NULL`
   - `model TEXT NOT NULL`
   - `api_key_env TEXT NOT NULL` (environment variable name only; may be empty only for localhost Ollama/vLLM)
   - `system_prompt TEXT`
   - `enabled INTEGER NOT NULL DEFAULT 1`
   - `created_at TEXT NOT NULL`
   - `updated_at TEXT NOT NULL`
2. **`chat_rooms`**:
   - `room_id TEXT PRIMARY KEY`
   - `title TEXT NOT NULL`
   - `workspace_path TEXT` (nullable until user binds a registered allowlist workspace)
   - `default_mode TEXT NOT NULL DEFAULT 'read-only'` (`read-only` | `workspace-write`)
   - `created_at TEXT NOT NULL`
   - `updated_at TEXT NOT NULL`
3. **`chat_messages`**:
   - `message_id TEXT PRIMARY KEY`
   - `room_id TEXT NOT NULL`
   - `sender_type TEXT NOT NULL` (`user` | `agent` | `system`)
   - `sender_id TEXT NOT NULL` (`user` or `agent_id`)
   - `sender_name TEXT NOT NULL`
   - `content TEXT NOT NULL`
   - `mentions_json TEXT NOT NULL DEFAULT '[]'`
   - `task_id TEXT` (links to `tasks.task_id` for CLI tasks, enabling reuse of Task Drawer & Git Diff page)
   - `mode TEXT`
   - `status TEXT NOT NULL DEFAULT 'completed'` (`queued` | `running` | `waiting_approval` | `completed` | `failed` | `cancelled`)
   - `model_used TEXT`
   - `error_message TEXT`
   - `diff_files_count INTEGER NOT NULL DEFAULT 0`
   - `duration_ms INTEGER`
   - `created_at TEXT NOT NULL`
   - `updated_at TEXT NOT NULL`
4. **`chat_handoffs`**:
   - `handoff_id TEXT PRIMARY KEY`
   - `room_id TEXT NOT NULL`
   - `source_message_id TEXT NOT NULL`
   - `from_agent TEXT NOT NULL`
   - `target_agent TEXT NOT NULL`
   - `suggested_prompt TEXT NOT NULL`
   - `suggested_mode TEXT NOT NULL DEFAULT 'read-only'`
   - `status TEXT NOT NULL DEFAULT 'pending'` (`pending` | `approved` | `dismissed`)
   - `dispatched_message_id TEXT`
   - `created_at TEXT NOT NULL`
   - `decided_at TEXT`

### 3.2 Mention Parsing, Execution & Handoff Flow
1. **Mention Extraction**:
   - Parse `@([a-zA-Z0-9][a-zA-Z0-9_-]{1,23})` tokens from user message content (case-insensitive match against active agent handles + aliases such as `@agy` → `antigravity`, `@wb` / `@codebuddy` → `workbuddy`, `@claudecode` → `claude`).
   - `@all` expands to all currently enabled & online agents **only when mode is `read-only`**; if user uses `@all` in `workspace-write`, return a clear validation error asking the user to explicitly mention specific agents for code edits.
   - If no valid `@handle` is present in the message, return a gentle validation hint (`请使用 @成员 指定至少一个响应的 Agent`) rather than blindly broadcasting.
   - Deduplicate mentions while preserving order.
2. **Dispatch Semantics**:
   - Create one `user` message immediately, plus one placeholder `agent` message (`status="queued"`) per mentioned target so the UI renders immediate feedback.
   - **Read-only / API targets**: Dispatch concurrently on worker threads.
   - **Workspace-write CLI targets**: Execute sequentially via a per-room write dispatch queue thread (one after another in mention order), acquiring the existing `WorkspaceLockManager` lock for each task and running `GitAuditor` before/after each turn. If an API agent is also mentioned in a `workspace-write` message, that API agent runs in `read-only` advisory mode and displays a `只读建议 / Read-only Advisory` badge.
   - Update the placeholder `agent` message in SQLite with real-time `progress_note` / `status`, final `content` (redacted via `redact_secrets`), `model_used`, `diff_files_count`, `duration_ms`, and `task_id`.
3. **Compact Context Builder**:
   - Pull the last 6 completed messages in `room_id`, truncate each message body to ~500 chars while preserving sender name, `@mentions`, and changed file counts.
   - Wrap with room workspace metadata, execution mode boundaries, and a concise instruction explaining the optional handoff tag format:
     ```text
     [HANDOFF target="@<handle>" mode="read-only|workspace-write"]<concise next-step prompt>[/HANDOFF]
     ```
4. **Confirmed Handoff Detection**:
   - On agent completion, parse any `[HANDOFF ...]` block (limit max 2 per reply, target must be a valid registered agent distinct from sender).
   - Strip the raw tag from displayed text (or keep clean summary) and insert a `pending` row in `chat_handoffs`.
   - When the user clicks **批准接力 / Approve Handoff** (`POST /api/chat/handoffs/:id/approve`), mark `approved`, create a system audit note + queued target agent message, and dispatch that single handoff task. Clicking **忽略 / Dismiss** marks `dismissed`.
   - Record all room sends, handoff approvals/dismissals, and custom agent changes in `audit_events`.

---

## 4. Local HTTP API & Unified Bilingual Web Console UI

### 4.1 New Localhost HTTP Endpoints (`bridge_core/web_console.py`)
All routes bind strictly to `127.0.0.1` and return JSON:
- `GET /api/chat/rooms` — list rooms (auto-creates default room if empty) + mentionable members metadata
- `POST /api/chat/rooms` — create room (`title`, `workspace_path`, `default_mode`)
- `POST /api/chat/rooms/<room_id>/settings` — update room `workspace_path` / `default_mode` / `title`
- `GET /api/chat/rooms/<room_id>/messages?limit=80` — fetch messages + pending/decided handoffs for the room
- `POST /api/chat/rooms/<room_id>/send` — send user message (`content`, optional `mode`, optional `workspace_path`) and spawn mentioned agent runs
- `POST /api/chat/messages/<message_id>/cancel` — cancel an active agent message's underlying task
- `POST /api/chat/handoffs/<handoff_id>/approve` — approve and execute a suggested handoff
- `POST /api/chat/handoffs/<handoff_id>/dismiss` — dismiss a suggested handoff
- `GET /api/agents/custom` — list custom API agents (includes `env_configured: bool`, never returns secret values)
- `POST /api/agents/custom` — create or update a custom API agent
- `DELETE /api/agents/custom/<agent_id>` — delete a custom API agent
- `POST /api/agents/custom/<agent_id>/test` — run live connectivity check against the custom API endpoint

### 4.2 Unified ChatGPT-Style UI Design (`ui/src/bridge-dashboard/`)
- **Strict Visual Consistency**: Zero new color palettes, gradients, or gimmicky chat bubbles. Reuse `--bg-canvas`, `--bg-sidebar`, `--text-primary`, `--text-secondary`, `--border-subtle`, `--radius-card`, and existing button/badge classes.
- **Navigation (`layout/sidebar.ts`)**:
  - Add route `"chat"` (**协作群聊 / Group Chat**) directly below `"overview"` with an active-count badge when any group-chat agent reply is running.
  - Footer **运行环境状态 / Runtime Status** renders all built-in CLI agents (`Antigravity`, `Codex`, `Claude Code`, `WorkBuddy`) cleanly in compact rows.
- **Group Chat Page (`pages/chat.ts`)**:
  - **Top Control Strip**: Room selector + `+ 新建群聊 / New Room`, bound allowlist workspace selector, mode segmented toggle (`只读讨论 / Read-only` vs `受控写入 / Workspace Write`), and clickable member mention chips (`@antigravity`, `@codex`, `@claude`, `@workbuddy`, `@custom…`, online dot + click-to-insert into composer).
  - **Message Feed**:
    - User message: compact right-aligned `#F7F7F8` rounded block with bold `@handle` chips and timestamp.
    - Agent reply card: `#FFFFFF` surface + `1px solid #E5E5E5` border, header showing agent name, `CLI` / `API` badge, model name, status badge (`排队中 / 执行中 / 待审批 / 已完成 / 失败`), and elapsed time; clean body text; footer actions when applicable:
      - `查看 Git Diff (N 个文件)` → jumps straight to `changes` page for `task_id`
      - `详情` → opens existing `TaskDetailDrawer`
      - `取消` (while running)
      - `前往审批` (when `waiting_approval`)
      - Inline **Handoff Confirmation Strip** (`建议交由 @Codex 继续（写入模式）` + `批准接力` + `忽略`).
  - **Composer**: Centered ChatGPT-style rounded input box anchored at bottom of the chat page. Typing `@` opens an inline keyboard-navigable (`ArrowUp`/`ArrowDown`/`Enter`/`Escape`) mention autocomplete popover showing handle, display name, online status, and write/read-only capability. `Enter` sends, `Shift+Enter` inserts newline.
- **Settings Page (`pages/settings.ts`) & Overview Page (`pages/overview.ts`)**:
  - **Settings**: Add **多 Agent 成员管理 / Multi-Agent Members** section listing all 4 built-in CLIs (status, version, binary path, model config button) plus **自定义 API 成员 / Custom API Models** list with `+ 添加 API 成员 / Add API Model` modal, `测试连接 / Test`, and `删除 / Delete`.
  - **Overview**: Render all built-in CLI agents + enabled custom API agents in the adaptive 2-column `agent-grid` cleanly without breaking the quota section or workspace/task split below.
- **Live Polling Stability**: When on `"chat"` route, poll active room messages every 2.5s only while messages are `queued`/`running`, without resetting the user's textarea draft or cursor position!

---

## 5. Error Handling & Verification Plan

### Error Handling
- Missing CLI binary (`claude` / `codebuddy`): never crashes server startup; agent registers as offline with clear setup guidance; mentioning an offline agent returns a clean failed reply card without blocking other mentioned agents.
- Missing API key environment variable: returns clear localized error (`未检测到环境变量 <VAR_NAME>`) without leaking process env.
- Workspace lock contention: write mentions queue cleanly and show status `排队等待工作区锁 / Queued for workspace lock`.
- Malformed or recursive handoff tags: ignored or capped at max 2 per message; never auto-executed.

### Automated Verification
- `tests/test_claude_adapter.py`: CLI discovery, stream-json parsing, read-only vs workspace-write command args, error handling (mock subprocess).
- `tests/test_workbuddy_adapter.py`: `codebuddy` CLI discovery, graceful offline health check, stream-json/text parsing (mock subprocess).
- `tests/test_api_agent_adapter.py`: OpenAI-compatible & Anthropic payload formatting, env-var-only key loading, URL scheme validation, read-only enforcement, secret redaction (local mock HTTP server).
- `tests/test_chat_room.py`: `@mention` parsing, `@all` read-only guard, parallel read-only dispatch, serialized workspace-write lock ordering, compact context builder, handoff extraction & approve/dismiss lifecycle, HTTP API endpoints.
- All 64 existing bridge/MCP tests remain 100% green, plus UI TypeScript build (`npm.cmd run build`) and real browser visual verification across 1440px & 1600px in both Chinese and English modes.
