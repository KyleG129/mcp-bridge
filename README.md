<div align="center">

# MCP Bridge — Antigravity ↔ Codex 双向 AI 编程协作系统

**简体中文** | [English](./README.en.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![MCP Protocol](https://img.shields.io/badge/Protocol-MCP%20STDIO%20%2B%20Apps-111111.svg)](https://modelcontextprotocol.io/)
[![Bilingual UI](https://img.shields.io/badge/Console%20UI-%E4%B8%AD%E6%96%87%20%2F%20EN-0f766e.svg)](#web-%E6%8E%A7%E5%88%B6%E5%8F%B0%E9%A1%B5%E9%9D%A2%E8%AF%B4%E6%98%8E)

基于官方本地协议的 **Antigravity ↔ Codex 双向 AI 编程协作桥接层**、一键对话配置 Skill（`mcp-bridge`）与中英文双语可视化控制台。  
零外部 Python 依赖（纯 Python 3.11+ 标准库）、零凭证/Cookie 接触、严格白名单工作区锁与 Git 变更审计。

> **上游致谢**：本项目在 [poliucode/antigravity-codex-mcp](https://github.com/poliucode/antigravity-codex-mcp)（MIT 开源协议）的 Codex App Server MCP 基础之上扩展构建，完整保留原版全部 `codex_*` 工具，并新增双向桥接引擎、`mcp-bridge` Skill、双端额度与模型配置及全新中英双语可视化控制台。

</div>

---

## 目录

- [核心特性](#核心特性)
- [系统架构](#系统架构)
- [快速开始](#快速开始)
- [mcp-bridge Skill 使用指南](#mcp-bridge-skill-使用指南)
- [Web 控制台页面说明](#web-控制台页面说明)
  - [顶部栏与左侧导航](#0-顶部栏与左侧导航中英文一键切换)
  - [总览（Overview）](#1-总览overview)
  - [工作区（Workspaces）](#2-工作区workspaces)
  - [任务与执行（Tasks & Runs）](#3-任务与执行tasks--runs)
  - [Git 变更审查（Git Changes Review）](#4-git-变更审查git-changes-review)
  - [审批与审计（Approvals & Audit）](#5-审批与审计approvals--audit)
  - [设置（Settings）](#6-设置settings)
- [MCP 工具参考](#mcp-工具参考)
- [安全与隐私保障](#安全与隐私保障)
- [本地开发与测试](#本地开发与测试)
- [开源协议](#开源协议)

---

## 核心特性

- **双向协作、手动主控**：支持 `Antigravity → Codex` 与 `Codex → Antigravity` 双向委派；当前主控（Leader）严格由用户手动指定，Agent 无法自动抢占或递归委派（`delegation_depth <= 1`）。
- **对话式一键配置（`mcp-bridge` Skill）**：在 Antigravity 或 Codex 原有对话框选好项目目录后，直接说出「开启 mcp-bridge / 配置双 AI 协作」，自动完成工作区白名单登记、主控选择、双端 MCP 注册与热加载生效。
- **中英文双语可视化控制台**：内置极简中性风格（ChatGPT 风格）6 页面 Web 控制台与 MCP App 面板，顶部栏一键 **`中文 / EN`** 实时切换，支持在浏览器（`http://127.0.0.1:8765`）或 Antigravity 侧边栏运行。
- **双端真实额度与模型管理**：实时聚合本机 `agy usage --json` 与 Codex 官方 `account/rateLimits/read` RPC，展示 5 小时与每周窗口剩余额度及重置倒计时，并可持久化配置双端默认委派模型与推理强度。
- **企业级安全边界**：工作区白名单 + `realpath` 越界防护、跨进程 OS 文件锁 + SQLite WAL 租约锁（同一工作区同一时间仅允许一个写入任务）、高风险操作人工审批队列、敏感密钥自动脱敏、只读 Git Diff 审查（绝不自动 `git commit` 或 `git push`）。
- **零第三方 Python 依赖**：后端完全使用 Python 3.11+ 标准库编写，预编译单文件 HTML 控制台开箱即用。

---

## 系统架构

```mermaid
flowchart LR
    subgraph Clients["双端 AI 客户端"]
        AGY["Antigravity IDE / CLI<br/>(mcp-bridge Skill + MCP App)"]
        CDX["Codex IDE / CLI<br/>(mcp-bridge Skill)"]
    end

    subgraph Bridge["MCP Bridge 核心 (run_server.py · Python 3.11+ 标准库)"]
        MCP["MCP STDIO 工具层<br/>18 bridge_* + 15 codex_*"]
        COORD["BridgeCoordinator<br/>路由 · 锁 · 权限 · 审批 · Git 审计"]
        WEB["本地回环控制台<br/>http://127.0.0.1:8765 (中文 / EN)"]
    end

    subgraph Adapters["官方本机适配器（零凭证接触）"]
        AGYA["Antigravity Adapter<br/>agy --output-format stream-json<br/>agy usage --json"]
        CDXA["Codex Adapter<br/>codex app-server --stdio"]
    end

    subgraph State["本地持久化状态 (%LOCALAPPDATA%/AgentBridge)"]
        TOML["bridge.toml<br/>白名单与安全策略"]
        DB["bridge.db (SQLite WAL)<br/>任务 · 锁 · 审批 · 审计 · 模型偏好"]
        LOCK["locks/*.lock<br/>跨进程操作系统互斥锁"]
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

## 快速开始

### 环境要求

- **Python 3.11+**（无需 `pip install` 任何第三方依赖）
- 本地已安装并登录 **Antigravity CLI (`agy`)** 与 **Codex CLI (`codex`)**
- 可选：**Node.js 20+**（仅当你需要自行修改并重新构建前端 UI 时需要）

### 1. 克隆仓库并安装 `mcp-bridge` Skill

```powershell
git clone https://github.com/KyleG129/mcp-bridge.git
cd mcp-bridge

# 一键将 mcp-bridge Skill 安装到 Antigravity (~/.agents/skills/) 与 Codex (~/.codex/skills/)
python scripts/install_skill.py
```

> `install_skill.py` 会在用户本地 Skill 目录中自动写入 `.repo_root` 指针文件（已被 `.gitignore` 忽略），因此安装后在任意项目目录中调用 `mcp-bridge` 都能自动定位本仓库，无需硬编码路径。

### 2. 运行本机健康检查

```powershell
python run_server.py --bridge-doctor
```

确认输出中 `antigravity.ok` 与 `codex.ok` 均为 `true`（Windows 上若 WindowsApps 路径触发权限拒绝，系统会自动回退到 VS Code 扩展或沙箱二进制）。

### 3. 启动可视化控制台

- **方式 A（Windows 一键脚本）**：双击或命令行运行仓库根目录的 `start_console.cmd`（支持可选端口参数，例如 `start_console.cmd 8765`）。
- **方式 B（跨平台命令）**：
  ```powershell
  python run_server.py --web-ui --ui-port 8765
  ```
  浏览器访问 `http://127.0.0.1:8765`（仅监听本机回环地址 `127.0.0.1`）。
- **方式 C（在 Antigravity 内直接打开）**：注册 MCP 后，在对话框中调用 `bridge_open_console`。

---

## `mcp-bridge` Skill 使用指南

安装完成后，无需手动编辑 `bridge.toml` 或客户端 MCP 配置文件。直接在 **Antigravity** 或 **Codex** 的项目对话框中输入：

> 「开启 mcp-bridge，用 Antigravity 作为主控，把当前目录加入协作白名单」

Skill 会按以下安全流程执行：

1. **只读环境探测**：执行 `bridge_setup.py status --workspace "<cwd>"`，检查当前目录是否已登记、当前主控及双端 MCP 注册状态。
2. **人工显式确认**：绝不擅自修改配置，向用户确认「谁担任主控」以及「是否将当前目录加入允许受控写入的白名单」。
3. **一键落盘与热加载**：执行 `bridge_setup.py setup --workspace "<cwd>" --leader <antigravity|codex> --register-mcp`：
   - 去重写入 `%LOCALAPPDATA%\AgentBridge\bridge.toml`（macOS/Linux 为 `~/.local/share/AgentBridge/bridge.toml`）；
   - 同步写入 SQLite 状态库；
   - 自动向 Antigravity 与 Codex 客户端注册 `agent-bridge` MCP（已注册则跳过）；
   - 若服务已在运行，新白名单工作区自动热加载，无需重启。
4. **日常协作常用指令**：
   - 切换主控：`把主控切换为 Codex`（调用 `bridge_select_leader`）
   - 委派任务：`让 Codex 在当前目录实现 XXX 并运行单元测试`（主控封装结构化 Task Brief 调用 `bridge_delegate`）
   - 审查与返工：`查看这次任务的 Git Diff，如果有问题让它按验收标准返工`（调用 `bridge_get_diff` / `bridge_request_rework`）
   - 移除白名单：`python scripts/bridge_setup.py remove-workspace --workspace "<cwd>"`

完整 Skill 指令文件位于 [examples/skills/mcp-bridge/SKILL.md](./examples/skills/mcp-bridge/SKILL.md)。

---

## Web 控制台页面说明

控制台提供 **6 个核心工作页面**、**右侧滑出详情抽屉**与 **4 类操作弹窗**，全部数据均直连本机 `BridgeCoordinator`（绝无模拟假数据），并支持在浏览器与 Antigravity MCP App 中无缝运行。

### 0. 顶部栏与左侧导航（中英文一键切换）

- **左侧固定导航栏**：
  - 顶部品牌入口与主要操作按钮 **「新建委派任务 / New Delegation」**（点击打开结构化委派弹窗）；
  - 6 个功能页面导航项，实时展示「运行中任务数」与「待审批数」角标；
  - 底部常驻 **运行环境状态**（Antigravity 与 Codex 实时在线/离线指示灯）。
- **顶部轻量信息栏**：
  - 左侧显示面包屑定位（窄屏自动折叠为抽屉菜单按钮）；
  - 右侧显示最近同步时间戳、**`EN / 中文` 实时语言切换按钮**（持久化至浏览器 `localStorage`）以及全局 **「刷新」** 按钮（同步刷新运行状态与双端额度）。

---

### 1. 总览（Overview）

总览页是日常双 AI 协作的主驾驶舱，自上而下分为 5 个信息区块：

1. **主控协作关系条**：明确展示当前 `主控 → 执行方` 路由方向与「手动主控模式」提示，右侧提供「切换主控」按钮（弹出二次确认框，且切换仅影响后续新建委派，不中断正在运行的任务）。
2. **Agent 状态区**：并排展示 **Antigravity** 与 **Codex** 两张状态卡，包含在线/离线徽章、主控/执行方身份标识、本机版本号、当前生效模型与推理强度、可用模型总数，点击「模型配置」可独立修改该 Agent 的默认委派模型与推理强度。
3. **模型额度区**：独立自适应双列卡片区，实时展示来自本机 `agy usage` 与 `Codex App Server` 的真实额度：
   - **Gemini 模型组**（Antigravity）
   - **ChatGPT Plus / Pro / Team 订阅额度**（Codex）
   - **Claude / GPT 模型组**（Antigravity）
   - 每张卡片展示 **5 小时剩余** 与 **每周剩余** 进度条、剩余百分比、重置倒计时与健康状态标签（正常 / 额度偏低 / 已耗尽）。
4. **当前工作区与任务摘要（双栏）**：
   - 左侧展示当前主工作区名称、本地完整路径（支持一键复制）、写入权限徽章、跨进程锁状态，以及「工作区详情」抽屉和「检查环境」快捷按钮；
   - 右侧展示「运行中 / 待审批 / 最近失败」三项核心指标及最近 4 条委派任务预览（自动清洗 Markdown 标记并提炼错误原因）。
5. **待处理事项**：汇总所有尚未处理的**高风险待审批项**与**近期失败任务**，提供一键跳转审批页或展开任务详情抽屉的入口。

---

### 2. 工作区（Workspaces）

集中管理所有已登记的白名单协作目录与并发写入锁：

- **白名单数据表**：列出每个工作区的名称、规范化绝对路径（一键复制）、写入权限策略（允许工作区内受控写入）、实时锁状态（未锁定 / 已锁定及持锁 Agent）与最近活动时间。
- **工作区详情抽屉**：点击行尾「详情」滑出右侧抽屉，展示完整路径、白名单状态、允许边界说明、当前持锁任务 ID、进程 PID、锁获取时间以及该工作区最近 6 条关联任务。
- **安全策略说明**：展示当前生效的 `bridge.toml` 配置文件路径，以及路径穿越拦截、符号链接越界校验与工作区外写入默认拒绝策略。

---

### 3. 任务与执行（Tasks & Runs）

跟踪双端所有委派任务的完整生命周期：

- **顶部状态汇总条**：实时统计运行中、已完成、失败任务数量。
- **运行中的任务列表**：展示任务 ID、状态徽章、执行模式（`workspace-write` / `read-only`）、委派方向、实际使用模型、实时进度备注与目标工作区，支持随时打开详情或点击「取消」终止子进程树并释放工作区锁。
- **历史任务表格**：记录全部历史委派任务（最多展示最近 50 条），包含任务 ID 复制、委派方向、终态徽章、实际模型、清洗后的执行摘要/错误摘要、变更文件数（点击直接跳转至该任务的 Git 变更审查页）与创建时间。
- **任务详情抽屉**：展示任务完整元数据、Thread / Conversation ID（支持复制）、原始错误信息、完整执行摘要、白名单测试命令执行结果（退出码与标准输出/错误输出）、变更文件列表，以及「取消任务」或「重试 / 发起返工」弹窗入口。

---

### 4. Git 变更审查（Git Changes Review）

面向代码验收的只读 Diff 审查视图（系统**绝不自动执行 `git commit` 或 `git push`**）：

- **顶部任务选择器**：按任务 ID、委派方向、变更文件数与时间快速切换待审查任务，右侧提供「要求返工」按钮。
- **越界安全告警条**：若 Git 审计检测到任何工作区外文件变动，顶部自动弹出醒目红色告警。
- **变更统计栏**：展示当前 Git 分支、基准 `HEAD` 提交短哈希、变更文件总数、新增行数 (`+N`) 与删除行数 (`-N`)，支持在 **统一视图（Unified）** 与 **并排视图（Split）** 之间一键切换，并可复制完整 Diff。
- **左右双栏阅读区**：左侧为变更文件树（带 `A` 新增 / `M` 修改 / `D` 删除色标，支持按单文件过滤或查看全部变更），右侧为高对比度等宽代码 Diff 阅读面板。

---

### 5. 审批与审计（Approvals & Audit）

提供高风险人工决策中心与完整可追溯审计日志，顶部支持两个子标签页切换：

- **待审批队列（Pending Approvals）**：
  - 当执行方请求执行高风险命令或越界操作时，任务自动挂起进入 `waiting_approval` 状态并出现在此队列；
  - 展示风险等级、操作名称、发起 Agent、关联任务 ID、请求时间与已脱敏的操作详情；
  - 用户可直接点击 **「批准」**、**「拒绝」** 或 **「中止」** 完成实时决策。
- **审计时间线（Audit Timeline）**：
  - 按精确到秒的时间戳倒序记录每一次主控切换、模型变更、任务委派/完成/失败/取消、工作区锁获取/释放/回收、权限拦截、高风险审批与测试运行事件；
  - 支持按 **全部 / 任务 / 审批 / 权限 / 模型与主控 / 锁状态** 6 类标签快速筛选；
  - 每条记录支持展开查看并复制完整脱敏后的原始 JSON 载荷。

---

### 6. 设置（Settings）

管理本地默认配置并只读检视当前生效的安全边界：

- **默认委派模型与推理强度**：分别为 Antigravity 与 Codex 配置默认执行模型及推理强度（保存至本地 SQLite 状态库，供后续未显式指定模型的委派任务自动使用）。
- **主控模式**：查看当前主控并触发手动主控切换确认弹窗。
- **运行环境状态**：列出本机检测到的 Antigravity 与 Codex 在线状态、版本号与真实可执行文件路径（支持一键复制，右上角「重新检查环境」可主动重新探测）。
- **工作区安全策略（来自 `bridge.toml`）**：只读展示当前生效的配置文件路径、SQLite 状态库路径、默认执行模式、是否仅允许白名单工作区、单层委派限制、Codex 审批策略与最大自动返工轮次，确保前端无法绕过本地安全策略。

---

## MCP 工具参考

### 新增双向桥接工具（18 个 `bridge_*`）

| 工具名 | 分类 | 说明 |
| --- | --- | --- |
| `bridge_status` | 状态总览 | 获取当前主控、双 Agent 健康状态、白名单工作区锁、活跃任务与待审批队列 |
| `bridge_select_leader` | 主控管理 | 手动指定当前主控（`antigravity` 或 `codex`） |
| `bridge_list_agents` | 运行环境 | 列出双端适配器可执行路径、版本与健康检查结果 |
| `bridge_list_workspaces` | 工作区 | 列出已登记的白名单工作区及其跨进程锁状态 |
| `bridge_delegate` | 任务委派 | 由当前主控向另一 Agent 发起结构化 Task Brief 委派任务（自动加锁与 Git 审计） |
| `bridge_request_rework` | 受控返工 | 基于审查意见或失败测试发起返工（最多 2 轮，禁止删弱测试，超限交还用户） |
| `bridge_task_status` | 任务监控 | 查询委派任务状态与进度备注（支持 `wait_sec` 长轮询） |
| `bridge_task_history` | 任务历史 | 查询历史委派任务列表 |
| `bridge_cancel_task` | 任务控制 | 取消运行中任务、终止子进程树并安全释放工作区锁 |
| `bridge_get_result` | 结果验收 | 获取任务执行摘要、真实模型/推理强度、会话 ID、修改文件与测试结果 |
| `bridge_get_diff` | Git 审查 | 获取任务前后的 Git 分支、HEAD、增删改文件清单、统计与完整 Unified Diff |
| `bridge_pending_approvals` | 审批队列 | 列出当前挂起待用户决策的高风险审批请求 |
| `bridge_respond_approval` | 审批决策 | 对指定审批项执行 `approve` / `reject` / `cancel` |
| `bridge_get_audit_log` | 审计追溯 | 查询脱敏后的安全审计事件日志 |
| `bridge_run_tests` | 验证测试 | 在已登记白名单工作区内执行白名单测试/Lint/构建命令 |
| `bridge_get_quotas` | 额度与模型 | 聚合读取 Antigravity 与 Codex 实时额度、可用模型列表与当前偏好 |
| `bridge_set_model` | 模型偏好 | 持久化设置 Antigravity 或 Codex 的默认委派模型与推理强度 |
| `bridge_open_console` | 可视化面板 | 在支持 MCP Apps 的客户端中打开双向 AI 协作控制台界面 |

### 兼容保留的原版 Codex 工具（15 个 `codex_*`）

完整保留上游 `antigravity-codex-mcp` 的全部工具（`codex_list_models`、`codex_ask`、`codex_run_task`、`codex_start_task`、`codex_task_status`、`codex_cancel_task`、`codex_manage_threads`、`codex_open_monitor`、`codex_open_status` 以及内部 App-only 遥测与额度工具），老工作流零破坏平滑升级。

---

## 安全与隐私保障

1. **零凭证与零 Cookie 接触**：不读取、不提取、不转发 `~/.codex` 或 Antigravity 的任何 Cookie、Session、OAuth Token 或 API Key；全部鉴权交由官方本机 CLI 与 App Server 自行维护。
2. **敏感信息自动脱敏**：`bridge_core/permission_manager.py` 内置 `redact_secrets()`，所有落盘日志、审批详情、Git Diff、测试输出与审计事件在写入前均自动脱敏潜在密钥与凭据。
3. **严格工作区边界**：所有目标路径经过规范化与 `realpath` 校验，默认拦截非白名单目录、`..` 路径穿越、前缀伪装目录及指向工作区外的符号链接。
4. **跨进程并发锁保护**：结合操作系统级文件锁（`locks/*.lock`）与 SQLite WAL 租约心跳 + PID 存活探测，确保同一工作区同一时间至多有一个写入任务。
5. **高危操作拦截与人工审批**：默认禁止访问密钥文件、执行 `git reset --hard`、`git clean -fd`、`git push`、批量破坏性删除与越界写操作；所有代码提交由用户审查 Diff 后手动完成。
6. **单层委派防死循环**：执行方严禁再次委派任务，彻底杜绝双 Agent 互踢循环与失控 Token 消耗。

---

## 本地开发与测试

### 运行全部单元测试（零外部依赖）

```powershell
python -m unittest discover -s tests -p "test_*.py"
```

### 修改并重新构建前端控制台 UI

```powershell
cd ui
npm install
npm run build
```

构建产物将输出至 `ui/dist/bridge-dashboard.html`（单文件自包含 HTML，后端自动加载）。

### 项目目录概览

```text
mcp-bridge/
├── run_server.py                  # MCP STDIO 与本地 Web 控制台统一入口
├── start_console.cmd              # Windows 一键启动控制台脚本
├── bridge_core/                   # 双向协作引擎（路由、锁、权限、审批、审计、SQLite、Web 服务）
├── antigravity_mcp/               # Antigravity CLI 流式适配器与额度解析
├── codex_mcp/                     # Codex App Server 适配器与审批路由
├── scripts/
│   ├── bridge_setup.py            # mcp-bridge Skill 对话式一键配置工具
│   └── install_skill.py           # Skill 双端自动安装脚本
├── examples/skills/mcp-bridge/    # mcp-bridge Skill 标准包
├── config/                        # bridge.example.toml 与 mcp_config.example.json 模板
├── ui/                            # TypeScript + Vite 单文件控制台源码与预编译 dist/
├── docs/                          # 详细架构与运维文档
└── tests/                         # 完整单元测试与双向协作集成测试（70+ 用例）
```

---

## 开源协议

本项目基于 **[MIT License](./LICENSE)** 开源发布。  
衍生自 [poliucode/antigravity-codex-mcp](https://github.com/poliucode/antigravity-codex-mcp)，并完整保留上游 MIT 版权声明。
