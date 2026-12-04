# Crew · MCP Bridge

**One workspace. Many agents.**

[English](README.en.md) · [中文](README.md)

Crew is a local-first (`127.0.0.1`) **Multi-Agent Group Chat Workspace & Bidirectional MCP Bridge**. It brings together your locally authenticated official CLIs — **Antigravity, Codex, Claude Code, and WorkBuddy** — plus optional **read-only custom API models** inside one unified workspace with **zero credential extraction, allowlisted workspace locks, read-only Git diff auditing, and zero auto-commit/push**.

![Crew Multi-Agent Workspace](docs/images/crew-workspace.png)

---

## Key Features

### 1. Multi-Agent `@mention` Group Chat
- **4 Built-In Official CLI Agents**:
  - `@antigravity` (Antigravity CLI)
  - `@codex` (Official Codex App Server protocol)
  - `@claude` (Claude Code CLI)
  - `@workbuddy` (Official CodeBuddy CLI / WorkBuddy Desktop bundled CLI, automatically inheriting live account switches from WorkBuddy Desktop & `workbuddy-switch`)
- **Custom Read-Only API Agents**: Connect OpenAI-compatible (DeepSeek, Qwen, local Ollama, etc.) or Anthropic models using **local environment variable names only** (never storing plaintext API keys) with `can_write_workspace = false`.
- **Safe Parallel & Serial Execution**:
  - **Read-only mode**: Mention multiple agents or `@all` to brainstorm, review, and compare answers in parallel.
  - **Workspace-write mode**: CLI agents execute strictly serially in mention order via cross-process `WorkspaceLockManager` and `GitAuditor` (`@all` is blocked in write mode).
- **User-Confirmed Handoffs**: Agents may propose `[HANDOFF]` follow-up actions, which always remain pending until explicitly approved by the user.

### 2. Crew Context Manager v1 & Context Inspector
- **Zero-LLM-Call Optimizations First**:
  - `Tool Output Pruner`: Trims verbose build/test logs while preserving head, tail, exit codes, permission errors, and security alerts without mutating raw logs.
  - **Versioned Rolling Summary**: `compact_room` creates structured, source-cited `room_summaries` without ever deleting raw chat history, guarded by a cooldown to prevent compaction loops.
- **Layered L0–L4 Assembly & Context Modes**: Switch seamlessly between `Light`, `Balanced`, and `Deep` context modes with deduplicated project memory and token-budget-based recent message selection.
- **Collapsible Context Inspector**: Located inside the right `Activity` panel — switch between agents to inspect layered token breakdown, reported vs. estimated data quality, and context ownership (`CLI Native` vs. `Crew Managed`). Models with unknown context windows are shown honestly as `Unknown` (never faking percentages).
- **Built-In Room Slash Commands** (intercepted locally, never forwarded as normal chat):
  - `/context` — Open Context Inspector
  - `/compact` — Generate/refresh versioned Room Summary
  - `/context light` | `/context balanced` | `/context deep` — Switch room context mode

### 3. Bidirectional Antigravity ↔ Codex MCP Bridge
- Preserves all **18 `bridge_*` tools** and **15 `codex_*` MCP tools** for manual leader control, bidirectional delegation, read-only Git diff inspection, bounded rework rounds, and unified approval flows.
- Built-in **EN / 中文 bilingual toggle** across all 7 workspace views: `Group Chat`, `Overview`, `Workspaces`, `Tasks & Runs`, `Git Changes`, `Approvals & Audit`, and `Settings`.

### 4. Security & Privacy Guarantees
- **Loopback Only**: Web console binds strictly to `127.0.0.1`.
- **Zero Credential Extraction**: Never reads CLI cookies, private auth databases, or account token files.
- **Workspace Allowlist & Git Audit**: File operations stay strictly inside registered workspaces; secret-file access and destructive Git commands are denied; Crew never runs `git commit` or `git push`.
- **API Safety Guard**: Remote base URLs must use `https://` (only `127.0.0.1` allows `http://`), and plaintext key inputs are rejected.

---

## Requirements

- **Python 3.11+** (zero external Python dependencies; standard library only)
- **Node.js 20+** (only needed to rebuild `ui/` from source; prebuilt `ui/dist/bridge-dashboard.html` is included)
- At least one locally installed & signed-in official CLI: `agy` (Antigravity), `codex`, `claude`, or `codebuddy` / WorkBuddy Desktop

---

## Quick Start

### 1. Clone & Check Environment

```bash
git clone https://github.com/KyleG129/mcp-bridge.git
cd mcp-bridge
python run_server.py --bridge-doctor
```

### 2. Launch the Crew Web Console

- **Windows**: Double-click [start_console.cmd](start_console.cmd)
- **CLI (Windows / macOS / Linux)**:

```bash
python run_server.py --web-ui --ui-port 8765
```

Open http://127.0.0.1:8765 in your browser.

### 3. Register a Workspace & Install the `mcp-bridge` Skill

```bash
python scripts/install_skill.py
python scripts/bridge_setup.py --workspace /path/to/your/project
```

For manual MCP configuration, see [config/mcp_config.example.json](config/mcp_config.example.json) and [config/bridge.example.toml](config/bridge.example.toml).

---

## Repository Layout

```text
.
├── run_server.py                 # Unified MCP server & local Web Console entrypoint
├── start_console.cmd             # One-click Windows launcher for Crew Console
├── bridge_core/                  # Coordinator, Group Chat, Context Manager, Locks, Permissions, SQLite WAL, HTTP API
├── antigravity_mcp/              # Antigravity CLI adapter & session manager
├── codex_mcp/                    # Official Codex App Server adapter, Git audit & telemetry
├── claude_mcp/                   # Claude Code CLI adapter
├── workbuddy_mcp/                # WorkBuddy / CodeBuddy CLI adapter (live workbuddy-switch sync)
├── ui/                           # Crew TypeScript frontend source (esbuild) & prebuilt dist/
├── config/                       # Example bridge.toml & MCP server config
├── scripts/                      # bridge_setup.py & install_skill.py helpers
├── examples/skills/mcp-bridge/   # Installable mcp-bridge skill bundle
├── docs/images/                  # README screenshots
└── tests/                        # Unit & integration test suite
```

---

## Development & Testing

### Run Python Tests

```bash
python -m unittest discover -s tests -v
```

### Rebuild UI Bundles

```bash
cd ui
npm ci
npm run build
```

---

## License

Licensed under the [MIT License](LICENSE).
