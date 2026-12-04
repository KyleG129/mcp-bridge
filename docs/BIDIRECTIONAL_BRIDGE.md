# Bidirectional AI Bridge — 使用与运维说明 (Windows 10)

本项目在 `antigravity-codex-mcp` 原有 Codex App Server MCP 能力基础上，扩展为 **Antigravity ↔ Codex 双向 AI 编程协作桥接系统**，严格保留原有全部 `codex_*` 工具并零外部 Python 依赖（Python 3.11+ 标准库）。

## 1. 核心架构与数据目录

- **进程模型 (MVP)**：Antigravity 与 Codex 两个客户端各自配置同一个 STDIO MCP 入口 (`run_server.py`)，通过共享的 `%LOCALAPPDATA%\AgentBridge\bridge.toml`、SQLite WAL 数据库 (`bridge.db`) 与操作系统级跨进程工作区锁 (`locks/*.lock`) 协同。
- **本地数据目录**（可通过 `BRIDGE_DATA_DIR` 或 `BRIDGE_CONFIG` 环境变量覆盖）：
  ```text
  %LOCALAPPDATA%\AgentBridge\
  ├── bridge.db          # SQLite WAL：agents / workspaces / bridge_state / tasks / workspace_locks / approvals / audit_events
  ├── bridge.toml        # 工作区白名单、程序路径、超时、命令白名单与安全策略
  ├── logs\
  │   ├── bridge.log
  │   ├── codex.log
  │   └── antigravity.log
  ├── locks\             # 跨进程操作系统级文件锁
  └── backups\           # 配置与数据库备份
  ```

## 2. 快速安装与环境检查

1. 准备配置文件：将 `config/bridge.example.toml` 复制为 `%LOCALAPPDATA%\AgentBridge\bridge.toml`，并在 `[workspaces].allowed` 中先登记临时测试仓库（通过全部安全测试后再加入正式项目）。
2. 运行双 Agent 诊断：
   ```powershell
   python run_server.py --bridge-doctor
   ```
   如需检查原版 Codex 诊断：
   ```powershell
   python run_server.py --doctor
   ```
   > **Windows 10 提示**：如果 `C:\Program Files\WindowsApps\OpenAI.Codex_*\app\resources\codex.exe` 触发 `[WinError 5]` 拒绝访问，Bridge 会自动回退到 VS Code 扩展或 `%USERPROFILE%\.codex\.sandbox-bin\codex.exe`，也可在 `bridge.toml` 的 `[agents].codex_bin` 或环境变量 `CODEX_BIN` 中显式指定。

## 3. 在两个客户端配置 MCP

参考 `config/mcp_config.example.json`，在 Antigravity 和 Codex 客户端中指向同一份 `run_server.py` 与 `BRIDGE_CONFIG`。**切勿在 JSON、TOML、日志或 Git 仓库中写入 API Key、Token 或 Cookie。**

同时建议将以下协作规则/技能按客户端各自路径加载：
- 规则：`examples/rules/bidirectional-orchestrator.md`
- 技能：`examples/skills/bidirectional-orchestration/SKILL.md`

## 4. 新增 Bridge MCP 工具一览

| 工具 | 说明 |
| --- | --- |
| `bridge_status` | 查看当前主控、双 Agent 状态、工作区锁、活跃任务与待审批数 |
| `bridge_select_leader` | 用户手动选择主控（`antigravity` 或 `codex`） |
| `bridge_list_agents` | 查看可用 Agent 路径、版本与健康检查 |
| `bridge_list_workspaces` | 查看登记的工作区白名单与锁定状态 |
| `bridge_delegate` | 主控向另一 Agent 委派结构化 Task Brief 任务（含锁与 Git 审计） |
| `bridge_request_rework` | 发起受控返工（最多 2 轮，禁止删弱测试，超限交还用户） |
| `bridge_task_status` | 查询任务进度（支持 `wait_sec` 长轮询） |
| `bridge_task_history` | 查询双 Agent 历史委派任务 |
| `bridge_cancel_task` | 取消任务、终止子进程树并释放工作区锁 |
| `bridge_get_result` | 获取执行摘要、模型/推理等级、会话 ID、修改文件与测试结果 |
| `bridge_get_diff` | 查看分支、HEAD 变更、added/modified/deleted 文件、diff stat 与 unified diff |
| `bridge_pending_approvals` | 查看待审批高风险操作 |
| `bridge_respond_approval` | 批准（`approve`）、拒绝（`reject`）或取消（`cancel`）高风险请求 |
| `bridge_get_audit_log` | 查询安全审计事件日志 |
| `bridge_run_tests` | 在登记工作区内执行白名单测试/Lint/构建命令 |
| `bridge_open_console` | 打开双 Agent 统一控制台 MCP App 界面 |

## 5. 启动双 Agent 统一控制台

- **在 Antigravity 中**：调用 `bridge_open_console` 打开嵌入式 MCP App 面板。
- **在浏览器 / 配合 Codex 使用**：
  ```powershell
  python run_server.py --web-ui --ui-port 8765
  ```
  浏览器打开 `http://127.0.0.1:8765`（仅监听本机回环地址，所有操作严格走 `BridgeCoordinator`，无法绕过权限控制）。

## 6. 安全边界与验收流程

- 同一工作区同一时间仅允许一个 Bridge 写入任务（OS 文件锁 + SQLite 租约心跳 + PID 存活探测）。
- 非白名单目录、`..` 路径穿越、前缀伪装（如 `robot_ws_backup`）与符号链接越界默认拒绝。
- 默认拒绝密钥/凭据文件访问、`git reset --hard`、`git clean -fd`、`git push`、批量删除、自动合并主分支、系统服务/软件安装、生产部署与真实机器人运动/喷施命令。
- 第一版不自动执行 `git commit` 或 `git push`，所有改动由用户审查 diff 后最终决定。
