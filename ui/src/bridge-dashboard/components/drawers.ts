/** Right-hand Detail Drawers for Task details and Workspace details. */

import {
  agentDisplay,
  effortDisplay,
  esc,
  formatShortTime,
  renderCopyBtn,
  renderLoadingSkeleton,
  renderModeBadge,
  renderTaskStatusBadge,
} from "./common.js";
import { tr } from "../i18n.js";
import { ICONS } from "../icons.js";
import type { BridgeTaskItem, WorkspaceItem } from "../types.js";

export function renderTaskDetailDrawer(params: {
  taskId: string;
  task: BridgeTaskItem | null;
  loading: boolean;
}): string {
  const { taskId, task, loading } = params;
  const files = task?.changed_files || [];
  return `
    <div class="drawer-backdrop" data-action="close-drawer">
      <aside class="drawer" role="dialog" aria-modal="true" data-stop-propagation="1">
        <div class="dialog-head">
          <div>
            <h3 class="dialog-title">${esc(tr("任务详情", "Task Details"))}</h3>
            <div class="mono muted" style="font-size:12px;">${esc(taskId)}</div>
          </div>
          <button class="icon-btn" type="button" data-action="close-drawer" aria-label="${esc(tr("关闭抽屉", "Close drawer"))}">${ICONS.close}</button>
        </div>
        <div class="drawer-body">
          ${
            loading && !task
              ? renderLoadingSkeleton(6)
              : !task
                ? `<div class="muted">${esc(tr("未找到该任务详情。", "Task details not found."))}</div>`
                : `
            <div class="kv-list">
              <div class="kv-row"><span class="kv-key">${esc(tr("状态", "Status"))}</span>${renderTaskStatusBadge(task.status)}</div>
              <div class="kv-row"><span class="kv-key">${esc(tr("委派方向", "Direction"))}</span><strong>${esc(agentDisplay(task.leader_agent))} → ${esc(agentDisplay(task.executor_agent))}</strong></div>
              <div class="kv-row"><span class="kv-key">${esc(tr("执行模式", "Mode"))}</span>${renderModeBadge(task.mode)}</div>
              <div class="kv-row"><span class="kv-key">${esc(tr("实际模型", "Model"))}</span><span>${esc(task.model || tr("默认", "Default"))} · ${esc(effortDisplay(task.reasoning_effort))}</span></div>
              <div class="kv-row"><span class="kv-key">${esc(tr("工作区", "Workspace"))}</span><span class="mono path-inline" title="${esc(task.workspace)}">${esc(task.workspace)}</span></div>
              <div class="kv-row"><span class="kv-key">${esc(tr("返工轮次", "Rework Round"))}</span><span class="num">${esc(task.rework_round ?? 0)} / ${esc(task.max_rework_rounds ?? 2)}</span></div>
              ${task.thread_id ? `<div class="kv-row"><span class="kv-key">Thread ID</span><span class="kv-val"><span class="mono">${esc(task.thread_id)}</span>${renderCopyBtn(task.thread_id)}</span></div>` : ""}
              ${task.conversation_id ? `<div class="kv-row"><span class="kv-key">Conversation ID</span><span class="kv-val"><span class="mono">${esc(task.conversation_id)}</span>${renderCopyBtn(task.conversation_id)}</span></div>` : ""}
            </div>

            ${
              task.error_message
                ? `
              <div class="section">
                <div class="section-head">
                  <h4 class="section-title" style="color:var(--danger);">${esc(tr("完整错误信息", "Error Details"))}</h4>
                  ${renderCopyBtn(task.error_message, tr("复制错误", "Copy error"))}
                </div>
                <pre class="json-box" style="background:var(--danger-bg);border-color:#f4cccc;color:var(--danger);margin:0;">${esc(task.error_message)}</pre>
              </div>
            `
                : ""
            }

            ${
              task.result_summary
                ? `
              <div class="section">
                <h4 class="section-title">${esc(tr("执行摘要", "Execution Summary"))}</h4>
                <pre class="json-box" style="margin:0;font-family:var(--font-sans);font-size:13.5px;">${esc(task.result_summary)}</pre>
              </div>
            `
                : ""
            }

            ${
              task.test_result
                ? `
              <div class="section">
                <div class="section-head">
                  <h4 class="section-title">${esc(tr("测试结果", "Test Result"))}</h4>
                  <span class="badge ${task.test_result.passed ? "badge-success" : "badge-danger"}">${task.test_result.passed ? tr("通过", "Passed") : tr(`失败 (exit ${task.test_result.exit_code})`, `Failed (exit ${task.test_result.exit_code})`)}</span>
                </div>
                <div class="mono muted" style="font-size:12px;">${esc(task.test_result.command || "")}</div>
                ${task.test_result.stdout || task.test_result.stderr ? `<pre class="json-box" style="margin:0;">${esc((task.test_result.stdout || "") + "\n" + (task.test_result.stderr || ""))}</pre>` : ""}
              </div>
            `
                : ""
            }

            <div class="section">
              <div class="section-head">
                <h4 class="section-title">${esc(tr(`变更文件（${files.length}）`, `Changed Files (${files.length})`))}</h4>
                ${files.length > 0 ? `<button class="btn btn-sm" type="button" data-action="open-task-diff" data-task-id="${esc(task.task_id)}">${esc(tr("在 Git 审查中查看", "View in Git Changes"))}</button>` : ""}
              </div>
              ${
                files.length > 0
                  ? `<div class="list-clean">${files.map((f) => `<div class="list-row"><span class="mono">${esc(f.status)} ${esc(f.path)}</span></div>`).join("")}</div>`
                  : `<div class="muted" style="font-size:13px;">${esc(tr("本次任务无文件变更。", "No file changes in this task."))}</div>`
              }
            </div>
          `
          }
        </div>
        ${
          task
            ? `
          <div class="dialog-foot">
            ${
              task.status === "running" || task.status === "queued"
                ? `<button class="btn btn-danger" type="button" data-action="cancel-task" data-task-id="${esc(task.task_id)}">${esc(tr("取消任务", "Cancel Task"))}</button>`
                : `<button class="btn" type="button" data-action="open-rework-dialog" data-task-id="${esc(task.task_id)}">${esc(tr("重试 / 发起返工", "Retry / Rework"))}</button>`
            }
            <button class="btn btn-primary" type="button" data-action="close-drawer">${esc(tr("关闭", "Close"))}</button>
          </div>
        `
            : ""
        }
      </aside>
    </div>
  `;
}

export function renderWorkspaceDetailDrawer(params: {
  workspace: WorkspaceItem;
  recentTasks: BridgeTaskItem[];
}): string {
  const { workspace, recentTasks } = params;
  const related = recentTasks.filter((t) => t.workspace === workspace.canonical_path).slice(0, 6);
  return `
    <div class="drawer-backdrop" data-action="close-drawer">
      <aside class="drawer" role="dialog" aria-modal="true" data-stop-propagation="1">
        <div class="dialog-head">
          <div>
            <h3 class="dialog-title">${esc(workspace.display_name)}</h3>
            <div class="mono muted" style="font-size:12px;">${esc(workspace.workspace_id)}</div>
          </div>
          <button class="icon-btn" type="button" data-action="close-drawer" aria-label="${esc(tr("关闭抽屉", "Close drawer"))}">${ICONS.close}</button>
        </div>
        <div class="drawer-body">
          <div class="kv-list">
            <div class="kv-row">
              <span class="kv-key">${esc(tr("完整路径", "Full Path"))}</span>
              <span class="kv-val">${renderCopyBtn(workspace.canonical_path, tr("复制路径", "Copy path"))}</span>
            </div>
            <pre class="json-box" style="margin:0;">${esc(workspace.canonical_path)}</pre>
            <div class="kv-row"><span class="kv-key">${esc(tr("白名单状态", "Allowlist Status"))}</span><span class="badge badge-success">${esc(tr("已登记", "Registered"))}</span></div>
            <div class="kv-row"><span class="kv-key">${esc(tr("允许范围", "Allowed Scope"))}</span><span>${esc(tr("工作区内受控读写（禁止路径穿越与越界）", "Controlled workspace read/write (no path traversal or out-of-bounds access)"))}</span></div>
            <div class="kv-row">
              <span class="kv-key">${esc(tr("写入锁状态", "Write Lock"))}</span>
              ${
                workspace.locked
                  ? `<span class="badge badge-warning">${esc(tr("已锁定", "Locked"))}</span>`
                  : `<span class="badge badge-neutral">${esc(tr("未锁定", "Unlocked"))}</span>`
              }
            </div>
            ${
              workspace.lock
                ? `
              <div class="kv-row"><span class="kv-key">${esc(tr("持锁 Agent", "Lock Owner"))}</span><strong>${esc(agentDisplay(workspace.lock.owner_agent))}</strong></div>
              <div class="kv-row"><span class="kv-key">${esc(tr("持锁任务", "Owner Task"))}</span><span class="mono">${esc(workspace.lock.owner_task_id)}</span></div>
              <div class="kv-row"><span class="kv-key">${esc(tr("进程 PID", "Process PID"))}</span><span class="mono">${esc(workspace.lock.owner_pid)}</span></div>
              <div class="kv-row"><span class="kv-key">${esc(tr("获取时间", "Acquired At"))}</span><span class="num">${esc(formatShortTime(workspace.lock.lock_acquired_at))}</span></div>
            `
                : ""
            }
          </div>

          <div class="section">
            <h4 class="section-title">${esc(tr(`最近关联任务（${related.length}）`, `Recent Related Tasks (${related.length})`))}</h4>
            ${
              related.length > 0
                ? `<div class="list-clean">${related
                    .map(
                      (t) => `
                  <div class="list-row">
                    <div class="list-row-main">
                      <div class="list-row-top">
                        <span class="mono">${esc(t.task_id)}</span>
                        ${renderTaskStatusBadge(t.status)}
                      </div>
                      <div class="list-row-sub">${esc(agentDisplay(t.leader_agent))} → ${esc(agentDisplay(t.executor_agent))} · ${esc(formatShortTime(t.created_at))}</div>
                    </div>
                    <button class="btn btn-ghost btn-sm" type="button" data-action="open-task-drawer" data-task-id="${esc(t.task_id)}">${esc(tr("详情", "Details"))}</button>
                  </div>
                `,
                    )
                    .join("")}</div>`
                : `<div class="muted" style="font-size:13px;">${esc(tr("该工作区暂无关联委派任务。", "No delegated tasks for this workspace yet."))}</div>`
            }
          </div>
        </div>
        <div class="dialog-foot">
          <button class="btn btn-primary" type="button" data-action="close-drawer">${esc(tr("关闭", "Close"))}</button>
        </div>
      </aside>
    </div>
  `;
}
