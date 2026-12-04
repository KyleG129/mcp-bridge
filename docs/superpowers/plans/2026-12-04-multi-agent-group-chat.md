# Multi-Agent Registry & Group Chat (`@mention` Room) Implementation Plan

> **For AI Worker:** Execute tasks sequentially with TDD, frequent local commits on `feature/multi-agent-chat`, and DO NOT push to GitHub until explicitly approved by the user.

**Goal:** Upgrade `mcp-bridge` from a fixed 2-agent bridge into an extensible multi-agent workbench (`Antigravity`, `Codex`, `Claude Code`, `WorkBuddy / CodeBuddy`, plus optional read-only OpenAI-compatible / Anthropic API models) with a unified ChatGPT-style bilingual (`中文 / EN`) Group Chat (`@mention`) page.

**Architecture:** Extend `BridgeCoordinator` with a dynamic `AgentAdapter` registry backed by SQLite WAL (`custom_agents`, `chat_rooms`, `chat_messages`, `chat_handoffs`). Add `bridge_core/chat_room.py` to parse `@mention` tags, run read-only/API targets concurrently, serialize workspace-write targets through existing `WorkspaceLockManager` + `GitAuditor`, and enforce one-click user confirmation for cross-agent handoffs.

**Tech Stack:** Python 3.11+ stdlib only (`sqlite3`, `urllib.request`, `subprocess`, `http.server`), TypeScript + Vite single-file HTML (`ui/src/bridge-dashboard/`).

**Spec:** `docs/superpowers/specs/2026-12-04-multi-agent-group-chat-design.md`

## Global Constraints
- Python 3.11+ standard library only (zero external Python dependencies).
- Zero credential/cookie extraction from Antigravity, Codex, Claude Code, or WorkBuddy.
- Custom API agents store ONLY environment variable names (`api_key_env`), never plaintext secrets.
- Workspace-write tasks always obey `WorkspaceGuard`, `WorkspaceLockManager`, `PermissionManager`, `redact_secrets()`, and `GitAuditor` (never auto-commit/push).
- Web Console UI strictly reuses `styles.ts` neutral ChatGPT tokens and supports live `中文 / EN` toggling via `tr(zh, en)`.
- All 64 existing bridge/MCP tests must remain green; local commits only until user approves GitHub push.

---

## Tasks

- [ ] **Task 1: Core Models, Config & SQLite Multi-Agent/Chat Schema**
  - Edit `bridge_core/models.py`, `bridge_core/config.py`, `bridge_core/state_store.py`.
- [ ] **Task 2: Claude Code & WorkBuddy CLI Adapters**
  - Create `claude_mcp/__init__.py`, `claude_mcp/adapter.py`, `tests/test_claude_adapter.py`.
  - Create `workbuddy_mcp/__init__.py`, `workbuddy_mcp/adapter.py`, `tests/test_workbuddy_adapter.py`.
- [ ] **Task 3: Custom API Agent Adapter (OpenAI-Compatible & Anthropic)**
  - Create `bridge_core/api_agent.py`, `tests/test_api_agent_adapter.py`.
- [ ] **Task 4: Multi-Agent Coordinator Registry, Chat Room Engine & HTTP API**
  - Edit `bridge_core/task_router.py`, `bridge_core/coordinator.py`, `bridge_core/web_console.py`.
  - Create `bridge_core/chat_room.py`, `tests/test_chat_room.py`.
- [ ] **Task 5: Unified Bilingual Web Console UI (Group Chat + Multi-Agent Overview/Settings)**
  - Edit `ui/src/bridge-dashboard/{types,api,icons,styles,index}.ts`, `layout/{sidebar,topbar}.ts`, `components/{common,dialogs}.ts`, `pages/{overview,settings}.ts`.
  - Create `ui/src/bridge-dashboard/pages/chat.ts`.
  - Rebuild `ui/dist/bridge-dashboard.html`.
- [ ] **Task 6: Full Test Suite, Privacy Audit & Visual Verification**
  - Run all unit tests, live privacy audit, start local preview server, verify 1440px/1600px Chinese & English UI in browser.
