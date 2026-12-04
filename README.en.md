<div align="center">

# MCP Bridge — Bidirectional AI Coding Collaboration (`Antigravity ↔ Codex`)

[简体中文](./README.md) | **English**

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![MCP Protocol](https://img.shields.io/badge/Protocol-MCP%20STDIO%20%2B%20Apps-111111.svg)](https://modelcontextprotocol.io/)
[![Bilingual UI](https://img.shields.io/badge/Console%20UI-%E4%B8%AD%E6%96%87%20%2F%20EN-0f766e.svg)](#web-console-page-guide)

A local, official-protocol **Bidirectional AI Bridge (`Antigravity ↔ Codex`)** with a conversational one-command setup skill (`mcp-bridge`) and a bilingual (**Chinese / English**) visual Web & MCP App Console.  
Zero third-party Python dependencies (pure Python 3.11+ stdlib), zero credential/cookie access, strict workspace allowlist locks, and read-only Git diff auditing.

> **Upstream Attribution**: Built as a derivative extension of [poliucode/antigravity-codex-mcp](https://github.com/poliucode/antigravity-codex-mcp) (MIT License). All original `codex_*` MCP tools are preserved alongside the new bidirectional bridge engine, `mcp-bridge` skill, dual-agent quota/model controls, and bilingual Console UI.

</div>

---

## Table of Contents

- [Key Features](#key-features)
- [Architecture](#architecture)
- [Quick Start](#quick-start)
- [Using the `mcp-bridge` Skill](#using-the-mcp-bridge-skill)
- [Web Console Page Guide](#web-console-page-guide)
  - [Topbar & Sidebar (Live Chinese / EN Toggle)](#0-topbar--sidebar-live-chinese--en-toggle)
  - [Overview](#1-overview)
  - [Workspaces](#2-workspaces)
  - [Tasks & Runs](#3-tasks--runs)
  - [Git Changes Review](#4-git-changes-review)
  - [Approvals & Audit](#5-approvals--audit)
  - [Settings](#6-settings)
- [MCP Tools Reference](#mcp-tools-reference)
- [Security & Privacy Guarantees](#security--privacy-guarantees)
- [Development & Testing](#development--testing)
- [License](#license)

---

## Key Features

- **Bidirectional Collaboration with Manual Leader Control**: Supports both `Antigravity → Codex` and `Codex → Antigravity` delegation. The active leader is strictly chosen by the user—agents can never hijack leadership or trigger recursive delegation (`delegation_depth <= 1`).
- **One-Command Conversational Setup (`mcp-bridge` Skill)**: Open your project folder in Antigravity or Codex and ask to configure `mcp-bridge`—it registers the workspace allowlist, sets your chosen leader, configures MCP for both clients, and hot-reloads without restarting.
- **Bilingual Visual Console (`中文 / EN`)**: Clean, restrained ChatGPT-style 6-page Web Console & MCP App with an instant topbar **`EN / 中文`** switch, runnable in any browser (`http://127.0.0.1:8765`) or inside Antigravity.
- **Live Dual-Agent Quotas & Model Selection**: Aggregates live quotas from local `agy usage --json` and official Codex `account/rateLimits/read` RPC (5-hour & weekly windows with reset countdowns), plus persistent default delegation model & reasoning effort settings.
- **Defense-in-Depth Security**: Strict workspace allowlist with `realpath` traversal/symlink blocking, cross-process OS file lock + SQLite WAL lease lock (at most one write task per workspace), interactive high-risk approval queue, automatic secret redaction, and read-only Git diff review (never auto-runs `git commit` or `git push`).
- **Zero Python Dependencies**: Runs out of the box on Python 3.11+ standard library with a prebuilt single-file HTML console.

---

## Architecture

```mermaid
flowchart LR
    subgraph Clients["AI Coding Clients"]
        AGY["Antigravity IDE / CLI<br/>(mcp-bridge Skill + MCP App)"]
        CDX["Codex IDE / CLI<br/>(mcp-bridge Skill)"]
    end

    subgraph Bridge["MCP Bridge Core (run_server.py · Python 3.11+ Stdlib)"]
        MCP["MCP STDIO Tool Layer<br/>18 bridge_* + 15 codex_*"]
        COORD["BridgeCoordinator<br/>Router · Locks · Permissions · Approvals · Git Audit"]
        WEB["Localhost Web Console<br/>http://127.0.0.1:8765 (中文 / EN)"]
    end

    subgraph Adapters["Official Local Adapters (Zero Credential Access)"]
        AGYA["Antigravity Adapter<br/>agy --output-format stream-json<br/>agy usage --json"]
        CDXA["Codex Adapter<br/>codex app-server --stdio"]
    end

    subgraph State["Local State Directory (%LOCALAPPDATA%/AgentBridge)"]
        TOML["bridge.toml<br/>Allowlist & Security Policy"]
        DB["bridge.db (SQLite WAL)<br/>Tasks · Locks · Approvals · Audit · Models"]
        LOCK["locks/*.lock<br/>Cross-Process OS File Locks"]
    end

    AGY <--> MCP
    CDX <--> MCP
    WEB <--> COORD
    MCP <--> COORD
    COORD <--> AGYA
    COORD <--> CDXA
    COORD <--> TOML
    COORD <--> DB
    COORD <--> LOCK
```

---

## Quick Start

### Prerequisites

- **Python 3.11+** (no `pip install` needed)
- Locally installed & authenticated **Antigravity CLI (`agy`)** and **Codex CLI (`codex`)**
- Optional: **Node.js 20+** (only needed if you edit and rebuild the frontend UI)

### 1. Clone & Install the `mcp-bridge` Skill

```powershell
git clone https://github.com/KyleG129/mcp-bridge.git
cd mcp-bridge

# Install mcp-bridge skill into both Antigravity (~/.agents/skills/) and Codex (~/.codex/skills/)
python scripts/install_skill.py
```

> `install_skill.py` writes a local `.repo_root` pointer inside your user skill directories (gitignored) so the skill automatically locates your local checkout from any project workspace without hardcoded machine paths.

### 2. Run Diagnostics

```powershell
python run_server.py --bridge-doctor
```

Confirm both `antigravity.ok` and `codex.ok` report `true`. (On Windows, if a `WindowsApps` path fails with access denied, the bridge automatically falls back to VS Code extension / sandbox binaries.)

### 3. Launch the Visual Console

- **Option A (Windows One-Click Launcher)**: Run `start_console.cmd` from the repository root (optional port argument, e.g. `start_console.cmd 8765`).
- **Option B (Cross-Platform CLI)**:
  ```powershell
  python run_server.py --web-ui --ui-port 8765
  ```
  Open `http://127.0.0.1:8765` in your browser (bound strictly to loopback `127.0.0.1`).
- **Option C (Inside Antigravity)**: Invoke the `bridge_open_console` MCP tool directly from chat.

---

## Using the `mcp-bridge` Skill

Once installed, you never need to hand-edit `bridge.toml` or client MCP JSON configs. Open any project folder in **Antigravity** or **Codex** and say:

> "Enable `mcp-bridge` for this workspace with Antigravity as leader."

The skill executes a safe 3-step workflow:

1. **Read-only inspection**: Runs `bridge_setup.py status --workspace "<cwd>"` to check workspace allowlist status, current leader, and dual-client MCP registration.
2. **Explicit user confirmation**: Always confirms with you (never guesses) which agent should be Leader and whether to allow controlled writes in `<cwd>`.
3. **One-command setup & hot reload**: Runs `bridge_setup.py setup --workspace "<cwd>" --leader <antigravity|codex> --register-mcp` to update `bridge.toml`, sync SQLite state, register `agent-bridge` in both clients, and hot-reload running servers.

See [examples/skills/mcp-bridge/SKILL.md](./examples/skills/mcp-bridge/SKILL.md) for the complete skill specification.

---

## Web Console Page Guide

The Console includes **6 dedicated pages**, **slide-over detail drawers**, and **4 action modals**, all backed directly by live `BridgeCoordinator` APIs (zero mock data).

### 0. Topbar & Sidebar (Live Chinese / EN Toggle)

- **Left Sidebar**:
  - Brand header and primary **New Delegation** button;
  - Navigation for all 6 pages with live badge counts for active running tasks and pending approvals;
  - Footer **Runtime Status** showing live online/offline indicators for Antigravity and Codex.
- **Topbar**:
  - Breadcrumb navigation (collapses into a drawer button on narrow viewports);
  - Last sync timestamp, **`EN / 中文` live language toggle** (saved to `localStorage`), and unified **Refresh** button for both status and quotas.

---

### 1. Overview

The primary collaboration cockpit organized into 5 clear sections:

1. **Leader-Executor Collaboration Bar**: Displays the active `Leader → Executor` route, manual leader policy note, and a **Switch Leader** button with confirmation dialog (only affects future delegations; never interrupts running tasks).
2. **Agent Status**: Side-by-side **Antigravity** and **Codex** cards showing live connection health, role badge (`Leader` / `Executor`), local binary version, active default model, reasoning effort, available model count, and a **Configure Model** modal trigger.
3. **Model Quotas**: Adaptive 2-column grid of real-time quota cards fetched from local `agy usage` and `Codex App Server`:
   - **Gemini Models** (Antigravity)
   - **ChatGPT Plus / Pro / Team** (Codex)
   - **Claude / GPT Models** (Antigravity)
   - Each card displays **5-Hour Remaining** and **Weekly Remaining** progress bars, percentage, reset countdown, and health badge (`Healthy` / `Low Quota` / `Exhausted`).
4. **Active Workspace & Task Summary (Split View)**:
   - Left card shows the primary allowlisted workspace name, copyable canonical path, write policy badge, live lock status, plus **Workspace Details** drawer and **Check Env** actions.
   - Right card displays live counters (`Running`, `Pending`, `Failed`) and the 4 most recent delegated tasks with cleaned summaries and readable error previews.
5. **Action Required**: Surfaces pending high-risk approvals and recent failed tasks with one-click shortcuts to review or inspect details.

---

### 2. Workspaces

Manage allowlisted directories and monitor cross-process write locks:

- **Allowlisted Workspaces Table**: Displays workspace name, canonical path (one-click copy), write policy badge, live lock status (`Unlocked` / `Locked · <Agent>`), and last activity timestamp.
- **Workspace Details Drawer**: Slide-over inspector showing full path, boundary rules, lock owner agent/task/PID/timestamp (when locked), and up to 6 recent related tasks.
- **Security Policy Reference**: Displays the active `bridge.toml` path along with boundary enforcement guarantees (`..` traversal blocking, symlink escape detection, out-of-workspace denial).

---

### 3. Tasks & Runs

Track the complete lifecycle of every delegated task:

- **Header Summary Counters**: Live counts for `Running`, `Completed`, and `Failed` tasks.
- **Running Tasks**: Shows task ID, status & mode badges (`workspace-write` / `read-only`), delegation direction, active model, live progress note, and workspace path, with **Details** and **Cancel** buttons (terminates subprocess tree and releases workspace lock).
- **Task History Table**: Lists up to 50 recent tasks with copyable IDs, direction, final status, actual model used, cleaned summary or error reason, changed file count (clickable to jump straight to Git Changes), and timestamp.
- **Task Details Drawer**: Full task metadata, copyable `Thread ID` / `Conversation ID`, full error details, raw execution summary, allowlisted test command output (exit code + stdout/stderr), changed file list, and **Cancel Task** or **Retry / Rework** controls.

---

### 4. Git Changes Review

Read-only diff inspection for human sign-off (**never auto-runs `git commit` or `git push`**):

- **Task Selector & Rework Trigger**: Switch between historical tasks by ID, direction, file count, and timestamp, or click **Request Rework** directly from review.
- **Out-of-Workspace Alert Banner**: Immediately highlights any file modification detected outside the registered workspace boundary.
- **Diff Summary Strip**: Shows Git branch, base `HEAD` short hash, changed file count, `+added` / `-removed` line totals, **Unified / Split** view switcher, and one-click full diff copy.
- **Two-Pane Diff Reader**: Left file list with `A` / `M` / `D` status badges (filter per file or inspect all changes) and right monospaced diff viewer.

---

### 5. Approvals & Audit

Unified human-in-the-loop approval center and tamper-evident audit timeline, split into two sub-tabs:

- **Pending Approvals**:
  - Lists every paused `waiting_approval` request with risk level, operation name, requesting agent, task ID, timestamp, and redacted details;
  - Direct **Approve**, **Reject**, and **Abort** buttons unblock or terminate the waiting task in real time.
- **Audit Timeline**:
  - Chronological log (to the second) of leader switches, model updates, task delegations/completions/failures/cancellations, lock acquisitions/releases/reclaims, permission denials, approvals, and test runs;
  - Filter pills (`All`, `Tasks`, `Approvals`, `Permissions`, `Models & Leader`, `Locks`) plus expandable raw JSON inspection with copy button.

---

### 6. Settings

Configure defaults and inspect locally enforced security policies:

- **Default Delegation Models & Effort**: Independently configure default model and reasoning effort for Antigravity and Codex (persisted in local SQLite state).
- **Leader Policy**: Shows the active leader with manual switch confirmation.
- **Runtime Environment**: Live status, version, and copyable binary paths for Antigravity and Codex, plus a **Re-check Environment** trigger.
- **Workspace Security Policy (from `bridge.toml`)**: Read-only display of config path, SQLite DB path, default mode, allowlist enforcement, single-hop delegation rule, Codex approval policy, and max auto-rework rounds.

---

## MCP Tools Reference

### Bidirectional Bridge Tools (18 `bridge_*` Tools)

| Tool | Category | Description |
| --- | --- | --- |
| `bridge_status` | Overview | Get active leader, dual-agent health, allowlisted workspace locks, active tasks, and pending approvals |
| `bridge_select_leader` | Leadership | Manually set the active leader (`antigravity` or `codex`) |
| `bridge_list_agents` | Runtime | List discovered agent binaries, versions, and health diagnostics |
| `bridge_list_workspaces` | Workspaces | List registered allowlist workspaces and lock states |
| `bridge_delegate` | Delegation | Delegate a structured Task Brief from the active leader to the other agent (with lock & Git audit) |
| `bridge_request_rework` | Rework | Start a controlled rework round (max 2 rounds; forbids deleting/weakening tests; hands off to user on limit) |
| `bridge_task_status` | Monitoring | Check task status and progress notes (supports `wait_sec` long-polling) |
| `bridge_task_history` | History | List historical delegated tasks across both agents |
| `bridge_cancel_task` | Control | Cancel an active task, terminate its subprocess tree, and release workspace locks |
| `bridge_get_result` | Review | Fetch task summary, actual model/effort, session IDs, changed files, and test output |
| `bridge_get_diff` | Git Audit | Fetch branch, HEAD commits, added/modified/deleted files, diff stat, and unified diff |
| `bridge_pending_approvals` | Approvals | List pending high-risk approval requests |
| `bridge_respond_approval` | Approvals | Respond `approve`, `reject`, or `cancel` to a pending approval |
| `bridge_get_audit_log` | Audit | Query redacted security & collaboration audit events |
| `bridge_run_tests` | Verification | Run an allowlisted test/lint/build command inside a registered workspace |
| `bridge_get_quotas` | Quotas & Models | Aggregate live Antigravity & Codex quotas, available models, and saved preferences |
| `bridge_set_model` | Preferences | Persist default delegation model and reasoning effort for Antigravity or Codex |
| `bridge_open_console` | Visual UI | Open the bidirectional AI Console MCP App panel |

### Preserved Upstream Codex Tools (15 `codex_*` Tools)

All upstream `antigravity-codex-mcp` tools (`codex_list_models`, `codex_ask`, `codex_run_task`, `codex_start_task`, `codex_task_status`, `codex_cancel_task`, `codex_manage_threads`, `codex_open_monitor`, `codex_open_status`, plus internal app-only telemetry/quota tools) remain fully compatible.

---

## Security & Privacy Guarantees

1. **Zero Credential / Cookie Access**: Never reads, extracts, or transmits cookies, sessions, OAuth tokens, or API keys from `~/.codex` or Antigravity; authentication stays strictly inside the official local clients.
2. **Automatic Secret Redaction**: `bridge_core/permission_manager.py` runs `redact_secrets()` before writing logs, approvals, diffs, test outputs, or audit events to disk.
3. **Strict Workspace Isolation**: Canonical `realpath` validation blocks non-allowlisted paths, `..` traversal, prefix spoofing, and out-of-workspace symlinks.
4. **Cross-Process Exclusive Locks**: Combines OS-level file locks (`locks/*.lock`) with SQLite WAL lease heartbeats and PID liveness checks so only one write task can touch a workspace at a time.
5. **High-Risk Operation Blocking & Human Approval**: Blocks secret file access, `git reset --hard`, `git clean -fd`, `git push`, bulk destructive deletes, and out-of-bounds edits by default. All Git commits remain strictly manual.
6. **Single-Hop Delegation**: Executor agents cannot delegate further (`delegation_depth <= 1`), eliminating infinite agent loops.

---

## Development & Testing

### Run Full Unit & Integration Test Suite (Zero External Dependencies)

```powershell
python -m unittest discover -s tests -p "test_*.py"
```

### Rebuild the Frontend Console UI

```powershell
cd ui
npm install
npm run build
```

The single-file bundle is emitted to `ui/dist/bridge-dashboard.html` and loaded automatically by the backend.

---

## License

Released under the **[MIT License](./LICENSE)**.  
Derived from [poliucode/antigravity-codex-mcp](https://github.com/poliucode/antigravity-codex-mcp) with full upstream MIT copyright attribution preserved.
