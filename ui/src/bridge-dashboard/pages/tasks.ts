/** 4.3 任务与执行页面：运行中任务、历史任务表格、清洗后的摘要与失败原因 */

import {
  agentDisplay,
  cleanSummaryPreview,
  esc,
  formatShortTime,
  renderCopyBtn,
  renderEmptyState,
  renderModeBadge,
  renderTaskStatusBadge,
  summarizeError,
} from "../components/common.js";
import { tr } from "../i18n.js";
import type { BridgeStatusPayload, BridgeTaskItem } from "../types.js";

export function renderTasksPage(params: {
  status: BridgeStatusPayload | null;
  history: BridgeTaskItem[];
}): string {
  const { status, history } = params;
  const active = status?.active_tasks || [];
  const completedCount = history.filter((t) => t.status === "completed").length;
  const failedCount = history.filter((t) => t.status === "failed").length;

  const activeRows = active
    .map(
      (t) => `
      <div class="list-row">
        <div class="list-row-main">
          <div class="list-row-top">
            <span class="mono">${esc(t.task_id)}</span>
            ${renderTaskStatusBadge(t.status)}
            ${renderModeBadge(t.mode)}
            <span>${esc(agentDisplay(t.leader_agent))} → ${esc(agentDisplay(t.executor_agent))}</span>
            <span class="muted" style="font-size:12.5px;">${esc(tr("模型：", "Model: "))}${esc(t.model || tr("默认", "Default"))}</span>
          </div>
          <div class="list-row-sub">
            ${esc(t.progress_note || tr("执行中", "Running"))} · <span class="mono">${esc(t.workspace)}</span>
          </div>
        </div>
        <div style="display:flex;gap:8px;">
          <button class="btn btn-sm" type="button" data-action="open-task-drawer" data-task-id="${esc(t.task_id)}">${esc(tr("详情", "Details"))}</button>
          <button class="btn btn-danger btn-sm" type="button" data-action="cancel-task" data-task-id="${esc(t.task_id)}">${esc(tr("取消", "Cancel"))}</button>
        </div>
      </div>
    `,
    )
    .join("");

  const historyRows = history
    .map((t) => {
      const filesCount = t.changed_files_count ?? (t.changed_files || []).length;
      const summaryText =
        t.status === "failed"
          ? summarizeError(t.error_message || tr("任务执行失败", "Task failed"))
          : cleanSummaryPreview(t.result_summary);
      return `
        <tr>
          <td>
            <div style="display:flex;align-items:center;gap:4px;">
              <span class="mono">${esc(t.task_id)}</span>
              ${renderCopyBtn(t.task_id, tr("复制任务 ID", "Copy Task ID"))}
            </div>
          </td>
          <td style="white-space:nowrap;">${esc(agentDisplay(t.leader_agent))} → ${esc(agentDisplay(t.executor_agent))}</td>
          <td>${renderTaskStatusBadge(t.status)}</td>
          <td style="white-space:nowrap;">${esc(t.model || tr("默认", "Default"))}</td>
          <td>
            <div class="cell-ellipsis ${t.status === "failed" ? "err-text" : ""}" title="${esc(t.error_message || t.result_summary || "")}">
              ${esc(summaryText)}
            </div>
          </td>
          <td class="num" style="white-space:nowrap;">
            ${
              filesCount > 0
                ? `<button class="btn btn-ghost btn-sm" type="button" data-action="open-task-diff" data-task-id="${esc(t.task_id)}">${esc(tr(`${filesCount} 个文件`, `${filesCount} files`))}</button>`
                : `<span class="muted">${esc(tr("0 个文件", "0 files"))}</span>`
            }
          </td>
          <td class="muted num" style="white-space:nowrap;">${esc(formatShortTime(t.created_at))}</td>
          <td style="white-space:nowrap;">
            <button class="btn btn-sm" type="button" data-action="open-task-drawer" data-task-id="${esc(t.task_id)}">${esc(tr("查看详情", "Details"))}</button>
          </td>
        </tr>
      `;
    })
    .join("");

  return `
    <div class="page-head">
      <div>
        <h1 class="page-title">${esc(tr("任务与执行", "Tasks & Runs"))}</h1>
        <p class="page-subtitle">${esc(tr("跟踪正在运行的委派任务与历史结果，点击右侧按钮查看完整输出或发起返工。", "Track active delegations and task history. Open details for full output or request rework."))}</p>
      </div>
      <div class="stat-strip">
        <div class="stat-item"><span class="stat-label">${esc(tr("运行中", "Running"))}</span><span class="stat-num num">${active.length}</span></div>
        <div class="stat-item"><span class="stat-label">${esc(tr("已完成", "Completed"))}</span><span class="stat-num num success">${completedCount}</span></div>
        <div class="stat-item"><span class="stat-label">${esc(tr("失败", "Failed"))}</span><span class="stat-num num ${failedCount > 0 ? "danger" : ""}">${failedCount}</span></div>
      </div>
    </div>

    <section class="section">
      <div class="section-head">
        <h2 class="section-title">${esc(tr("运行中的任务", "Running Tasks"))}</h2>
      </div>
      ${active.length > 0 ? `<div class="list-clean">${activeRows}</div>` : renderEmptyState(tr("当前没有正在执行的委派任务。", "No delegated tasks are currently running."))}
    </section>

    <section class="section">
      <div class="section-head">
        <h2 class="section-title">${esc(tr("历史任务", "Task History"))}</h2>
        <span class="section-sub num">${esc(tr(`共 ${history.length} 条记录`, `${history.length} records`))}</span>
      </div>
      ${
        history.length > 0
          ? `
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>${esc(tr("任务", "Task"))}</th>
                <th>${esc(tr("委派方向", "Direction"))}</th>
                <th>${esc(tr("状态", "Status"))}</th>
                <th>${esc(tr("模型", "Model"))}</th>
                <th>${esc(tr("结果摘要", "Summary"))}</th>
                <th>${esc(tr("Git 变更", "Git Changes"))}</th>
                <th>${esc(tr("时间", "Time"))}</th>
                <th>${esc(tr("操作", "Action"))}</th>
              </tr>
            </thead>
            <tbody>${historyRows}</tbody>
          </table>
        </div>
      `
          : renderEmptyState(tr("暂无历史委派任务。", "No task history yet."))
      }
    </section>
  `;
}
