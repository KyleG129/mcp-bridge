---
trigger: always_on
description: Bidirectional AI Bridge rules enforcing manual leader selection, single-level delegation, workspace boundaries, locking, and controlled rework.
---

# Bidirectional AI Bridge Rules

1. 当前主控（`antigravity` 或 `codex`）由用户通过 `bridge_select_leader` 手动指定，禁止 Agent 根据任务类型擅自覆盖或切换主控。
2. 只有当前主控可以调用 `bridge_delegate` 向另一个 Agent 委派任务。
3. 执行方严禁递归委派（第一版严格限制 `delegation_depth <= 1`）；执行完成后将结果交回主控。
4. 所有跨 Agent 写入任务必须经过 Bridge，并受工作区白名单保护。
5. 同一工作区同一时间只允许一个 Bridge 写入任务（由跨进程工作区锁保证）。
6. 严禁修改工作区白名单以外的文件，严禁路径穿越或符号链接越界。
7. 严禁擅自读取或修改密钥、Token、Cookie、凭据、认证文件或系统配置。
8. 严禁自动执行 `git push`、`git reset --hard`、`git clean -fd`、批量删除、自动合并主分支、系统级安装、生产部署或真实机器人运动/喷施命令。
9. 每次委派必须使用结构化 Task Brief，不得无差别转发完整聊天记录；执行完成后必须返回修改摘要、changed files、Git diff 摘要和测试结果。
10. 不确定操作是否越权时，立即停止并等待用户通过 `bridge_respond_approval` 审批。
11. 主控负责最终审查，用户拥有最终决定权（第一版不自动 `git commit`）。
12. 自动返工通过 `bridge_request_rework` 执行，最多 2 轮；每轮必须写明明确失败原因与验收标准，禁止为通过测试而删除测试或弱化验收条件；两轮后仍未通过则交回用户决策。
