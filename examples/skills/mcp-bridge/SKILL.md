---
name: mcp-bridge
description: 一键在当前工作目录配置并启动 Antigravity ↔ Codex 双向 AI 编程协作（自动登记工作区白名单、用户手动指定主控、注册双端 agent-bridge MCP、委派任务、查看 Git 差异、处理审批与受控返工）。当用户在 Antigravity 或 Codex 对话框里选好工作目录后，说“配置双 AI 协作”、“开启 mcp-bridge”、“用 mcp-bridge 设置主控”、“让 Codex/Antigravity 帮我改代码”时触发。
---

# mcp-bridge 双向 AI 编程协作技能

本技能让你在 **Antigravity** 或 **Codex** 原有对话框中选好工作目录后，直接通过对话完成双 AI 协作初始化、主控切换、任务委派与 Git 差异验收，无需手动编辑 TOML/JSON 配置文件。

脚本路径：`<skill_dir>/scripts/bridge_setup.py`（若在仓库内直接运行则为 `scripts/bridge_setup.py`）。

---

## 一、在当前工作目录快速配置（首次或切换新项目）

### 第 1 步：检查当前工作区与 MCP 状态（只读）
获取当前对话的工作目录 `<cwd>`，执行：
```powershell
python "<skill_dir>/scripts/bridge_setup.py" status --workspace "<cwd>"
```
重点查看返回 JSON 中的 4 项：
1. `checked_workspace_registered`：当前目录是否已在白名单中
2. `leader_agent`：当前主控（`antigravity` / `codex` / `null`）
3. `mcp_registrations.antigravity.registered` 与 `mcp_registrations.codex.registered`：两端是否已注册 `agent-bridge` MCP
4. `registered_workspaces`：已登记目录清单

### 第 2 步：向用户确认（严格遵守安全边界）
如果用户消息中还没有明确说明以下两项，必须先简短向用户确认，**绝不擅自替用户决策**：
1. **谁担任当前主控**？（`antigravity` 或 `codex`——主控只能由用户手动指定，Agent 禁止自行覆盖）
2. **是否同意将当前工作目录 `<cwd>` 登记为允许受控写入的白名单工作区**？（如果检测到可能是正式硬件/机器人生产项目，提醒用户先在测试项目验证通过后再登记）

### 第 3 步：一键完成配置
用户确认后，执行单条命令：
```powershell
python "<skill_dir>/scripts/bridge_setup.py" setup --workspace "<cwd>" --leader <antigravity|codex> --register-mcp
```
该命令会自动：
- 把 `<cwd>` 安全写入 `%LOCALAPPDATA%\AgentBridge\bridge.toml` 的 `[workspaces].allowed`（去重且保留原配置）；
- 同步更新 SQLite 状态库中的工作区和主控设置；
- 检查并在未注册的客户端（Antigravity / Codex）自动注册 `agent-bridge` MCP（已注册的自动跳过）；
- 若 Bridge MCP 进程已在运行，新登记的工作区会自动热加载生效，**无需重启**。

> 如果 `needs_client_reload_for_mcp` 为 `true`（首次在该客户端注册 MCP），提示用户重载窗口或新开一个会话，使 `bridge_*` 工具出现在工具列表中。

---

## 二、日常协作指令速查

### 1. 切换主控（仅在用户明确要求时执行）
- 若 `bridge_select_leader` MCP 工具可用：直接调用 `bridge_select_leader(leader="antigravity" | "codex")`。
- 若暂未加载 MCP：运行 `python "<skill_dir>/scripts/bridge_setup.py" switch-leader --leader <antigravity|codex>`。

### 2. 主控委派任务给另一方
- 只有当前主控可以调用 `bridge_delegate`，目标 `target` 必须是另一个 Agent（执行方禁止递归委派，`delegation_depth <= 1`）：
  - `target`: `"codex"` 或 `"antigravity"`
  - `workspace`: 当前已登记的工作目录 `<cwd>`
  - `mode`: `"workspace-write"`（改代码）或 `"read-only"`（只读审查/诊断）
  - `prompt`: 结构化 Task Brief（目标、背景、修改范围、禁止事项、技术约束、验收标准、返回要求；禁止无差别转发完整聊天记录）
  - `test_command`（可选）：白名单测试命令（如 `python -m unittest`、`pytest`、`npm test`）

### 3. 监控进度、审批与验收
1. 若 `bridge_delegate` 返回 `status="running"`，调用 `bridge_task_status(task_id=..., wait_sec=60)` 轮询直到终态。
2. 若返回 `status="waiting_approval"`，调用 `bridge_pending_approvals` 向用户展示高风险操作详情，得到用户同意后再调用 `bridge_respond_approval(approval_id=..., decision="approve" | "reject" | "cancel")`。
3. 任务完成后调用 `bridge_get_result` 与 `bridge_get_diff`，向用户汇报：
   - 实际使用的模型与推理等级（以接口真实返回为准，不得猜测）
   - 修改文件清单（确认 `out_of_workspace_files` 为空）
   - Git diff 摘要与测试结果
   - 第一版**绝不自动 `git commit` 或 `git push`**，由用户决定是否提交。

### 4. 受控返工（最多 2 轮）
- 若主控审查或测试未通过，调用 `bridge_request_rework(task_id=..., failure_reason=..., acceptance_criteria=...)`。
- 禁止为通过测试而删除测试或弱化验收标准；超过 2 轮自动返工后停止重试并交回用户。

### 5. 打开中文可视化控制台
- **在 Antigravity 内直接打开**（支持左侧导航栏整页 + 右侧辅助侧边栏）：调用 `bridge_open_console`，或直接在侧边栏点击 **`双向协作控制台`**。
- **在 Codex 中搭配可视化控制台**（浏览器打开，共享同一份 SQLite 状态库）：
  ```powershell
  python "<skill_dir>/scripts/bridge_setup.py" console --port 8765
  ```
  浏览器访问 `http://127.0.0.1:8765`。

### 6. 移除工作区白名单
不再需要某目录协作时执行：
```powershell
python "<skill_dir>/scripts/bridge_setup.py" remove-workspace --workspace "<cwd>"
```
