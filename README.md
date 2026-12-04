# Crew · MCP Bridge

**一个工作区，多位 AI 成员协同编程（One workspace. Many agents.）**

[中文](README.md) · [English](README.en.md)

Crew 是一个运行在本地（`127.0.0.1`）的**多 Agent 群聊工作台与双向 MCP Bridge**：把你本机已登录的 **Antigravity、Codex、Claude Code、WorkBuddy** 官方 CLI 以及可选的**只读自定义 API 模型**汇聚到同一个协作群聊与工程治理工作台中——**零凭据抓取、绝不自动 `git commit`/`git push`、全程白名单工作区锁与 Git Diff 审计**。

![Crew Multi-Agent Workspace](docs/images/crew-workspace.png)

---

## 核心特性

### 1. 多 Agent `@mention` 群聊工作台
- **4 大内置官方 CLI 成员**：
  - `@antigravity`（Antigravity CLI）
  - `@codex`（Codex App Server 官方协议）
  - `@claude`（Claude Code CLI）
  - `@workbuddy`（CodeBuddy CLI / WorkBuddy Desktop 内置官方 CLI，支持随 WorkBuddy Desktop 与 `workbuddy-switch` 实时同步账号态）
- **自定义 API 成员（只读顾问模式）**：支持接入 OpenAI Compatible（DeepSeek、Qwen、本地 Ollama 等）与 Anthropic 协议模型；仅保存**本机环境变量名**（绝不存储明文 API Key），且强制 `can_write_workspace = false`。
- **并发与串行安全调度**：
  - **只读讨论模式（Read-only）**：同时 `@` 多位成员或 `@all` 并行回复讨论。
  - **受控写入模式（Workspace-write）**：多位 CLI 成员按 `@` 顺序串行执行，通过跨进程 `WorkspaceLockManager` 与 `GitAuditor` 严格隔离代码修改，禁止 `@all` 写入。
- **人工确认接力（Confirmed Handoff）**：成员可通过 `[HANDOFF]` 提出下一步协作建议，但绝不自动派发，必须经用户点击批准。

### 2. Crew Context Manager v1（上下文管理与 Token 优化）
- **零模型调用优化优先**：
  - `Tool Output Pruner`：自动裁剪超长日志与工具输出，保留首尾、退出码、权限拒绝与安全告警，并保留原始引用 ID，绝不修改原始日志。
  - **版本化结构化摘要（Rolling Summary）**：`compact_room` 生成带版本与来源 `message_id` 的结构化房间摘要，**绝不删除任何原始聊天消息**，内置冷却机制防止重复压缩循环。
- **L0–L4 分层拼装与三种模式**：支持 `轻量 (Light)` / `均衡 (Balanced)` / `深度 (Deep)` 三种上下文模式，按 Token 预算动态选取近期对话并去重，当前用户请求永远完整保留。
- **右侧可折叠 Context Inspector**：在群聊右侧 `Activity` 面板中按成员实时查看分层 Token 构成、实报/估算来源与主控层（`CLI 原生会话` vs `Crew 管理`）；对于未知上下文窗口的模型如实显示 `Unknown`，绝不伪造百分比。
- **房间内置斜杠命令**（本地拦截，不作为普通对话发送给 Agent）：
  - `/context` — 打开右侧 Context Inspector
  - `/compact` — 手动生成/更新房间摘要
  - `/context light` / `/context balanced` / `/context deep` — 切换房间上下文模式

### 3. Antigravity ↔ Codex 双向 MCP Bridge
- 完整保留 **18 个 `bridge_*` 工具**与 **15 个 `codex_*` MCP 工具**，支持在 Antigravity 与 Codex 之间人工指定主控、双向委派、只读 Git Diff 审查、受控返工与统一审批流。
- Web 控制台内置 **中 / 英双语一键切换（`EN / 中文`）**，提供 7 个视图：`协作群聊`、`总览`、`工作区`、`任务与运行`、`Git 变更`、`审批与审计`、`设置`。

### 4. 安全与隐私铁律
- **仅绑定本地回环**：Web 控制台仅监听 `127.0.0.1`，不对外暴露网络端口。
- **零凭据/Token 抓取**：从不读取任何 CLI 的 Cookie、私密认证数据库或账号 Token 文件。
- **白名单工作区与只读 Git 审计**：所有文件读写限制在已登记工作区内；自动过滤越界与敏感文件访问；绝不自动执行 `git commit`、`git push`、`git reset --hard`。
- **自定义 API 安全护栏**：远程接口强制 `https://`（仅本机允许 `http://127.0.0.1`），明文密钥输入直接拒绝。

---

## 环境要求

- **Python 3.11+**（后端核心零第三方依赖，仅使用 Python 标准库）
- **Node.js 20+**（仅在需要重新编译前端源码 `ui/` 时需要；仓库已自带预构建产物 `ui/dist/bridge-dashboard.html`）
- 至少安装并登录以下任意一个官方 CLI：`agy`（Antigravity）、`codex`（Codex）、`claude`（Claude Code）、`codebuddy` / WorkBuddy Desktop

---

## 快速开始

### 1. 克隆仓库并检查本机环境

```bash
git clone https://github.com/KyleG129/mcp-bridge.git
cd mcp-bridge
python run_server.py --bridge-doctor
```

`--bridge-doctor` 会以 JSON 输出 4 个内置 CLI 的探测状态与版本信息。

### 2. 启动 Crew Web 控制台

- **Windows 一键启动**：双击 [start_console.cmd](start_console.cmd)
- **命令行启动（Windows / macOS / Linux）**：

```bash
python run_server.py --web-ui --ui-port 8765
```

浏览器打开 http://127.0.0.1:8765 即可进入 Crew 多 Agent 群聊工作台。

### 3. 登记工作区（白名单）与接入 MCP

一键安装 `mcp-bridge` Skill 到 Antigravity 与 Codex：

```bash
python scripts/install_skill.py
```

或在指定项目目录运行配置脚本，将该目录加入工作区白名单并注册双端 `agent-bridge` MCP Server：

```bash
python scripts/bridge_setup.py --workspace /path/to/your/project
```

如需手动配置 MCP，可参考 [config/mcp_config.example.json](config/mcp_config.example.json) 与 [config/bridge.example.toml](config/bridge.example.toml)。

---

## 仓库目录结构

```text
.
├── run_server.py                 # MCP Server 与本地 Web 控制台统一入口
├── start_console.cmd             # Windows 一键启动 Crew 控制台脚本
├── bridge_core/                  # 协作核心：路由、群聊引擎、Context Manager、写锁、权限、SQLite WAL、HTTP API
├── antigravity_mcp/              # Antigravity CLI 适配器与会话管理
├── codex_mcp/                    # Codex App Server 官方协议适配器、Git 审计与遥测
├── claude_mcp/                   # Claude Code CLI 适配器
├── workbuddy_mcp/                # WorkBuddy / CodeBuddy CLI 适配器（支持 workbuddy-switch 实时同步）
├── ui/                           # Crew 前端工作台源码（TypeScript + esbuild 单文件构建）与预构建 dist/
├── config/                       # bridge.example.toml 与 mcp_config.example.json 配置模板
├── scripts/                      # bridge_setup.py（工作区/MCP 一键配置）与 install_skill.py
├── examples/skills/mcp-bridge/   # 可安装的 mcp-bridge Skill 模板
├── docs/images/                  # README 展示截图
└── tests/                        # 单元测试与集成回归测试套件
```

---

## 开发与测试

### 运行后端测试

```bash
python -m unittest discover -s tests -v
```

### 修改并重新构建前端 UI

```bash
cd ui
npm ci
npm run build
```

构建完成后将生成最新的 `ui/dist/bridge-dashboard.html`（单文件内嵌 SVG/PNG 资产，刷新浏览器即可生效）。

---

## 许可证

本项目基于 [MIT License](LICENSE) 开源。
