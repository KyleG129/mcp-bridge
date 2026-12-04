/** 4.5 审批与审计页面：待审批队列 + 日期时间完整的审计时间线 */

import {
  agentDisplay,
  esc,
  formatShortTime,
  formatTimelineStamp,
  renderCopyBtn,
  renderEmptyState,
  summarizeError,
} from "../components/common.js";
import { tr } from "../i18n.js";
import type { ApprovalItem, AuditCategory, AuditEventItem } from "../types.js";

function eventLabel(eventType: string): string {
  const map: Record<string, [string, string]> = {
    leader_selected: ["主控已切换", "Leader Switched"],
    agent_model_selected: ["模型配置已更新", "Model Settings Updated"],
    task_delegated: ["已发起任务委派", "Task Delegated"],
    task_finished: ["任务执行完成", "Task Completed"],
    task_failed: ["任务执行失败", "Task Failed"],
    task_cancelled: ["任务已取消", "Task Cancelled"],
    task_recovered_interrupted: ["重启中断恢复", "Interrupted Task Recovered"],
    lock_acquired: ["已获取工作区写入锁", "Workspace Lock Acquired"],
    lock_released: ["已释放工作区写入锁", "Workspace Lock Released"],
    lock_reclaimed_stale: ["已回收过期锁", "Stale Lock Reclaimed"],
    delegation_denied: ["越权委派已拦截", "Delegation Denied"],
    codex_permission_evaluated: ["Codex 权限检查", "Codex Permission Evaluated"],
    approval_requested: ["发起高风险审批", "Approval Requested"],
    approval_responded: ["审批已完成决策", "Approval Decided"],
    workspace_violation_detected: ["工作区越界告警", "Workspace Violation Detected"],
    workspace_test_run: ["工作区测试已执行", "Workspace Test Executed"],
    rework_limit_reached: ["返工达到上限交回用户", "Rework Limit Reached"],
  };
  const pair = map[eventType];
  return pair ? tr(pair[0], pair[1]) : eventType;
}

function eventCategory(eventType: string): AuditCategory {
  if (eventType.startsWith("task_") || eventType.includes("rework")) return "tasks";
  if (eventType.startsWith("approval_")) return "approvals";
  if (eventType.includes("permission") || eventType.includes("denied") || eventType.includes("violation")) return "permissions";
  if (eventType.includes("model") || eventType.includes("leader")) return "models";
  if (eventType.startsWith("lock_")) return "locks";
  return "all";
}

function summarizeEvent(evt: AuditEventItem): string {
  const d = evt.details || {};
  const parts: string[] = [];
  if (evt.agent_id) parts.push(agentDisplay(evt.agent_id));
  if (evt.event_type === "agent_model_selected") {
    parts.push(
      `${tr("模型: ", "Model: ")}${d.model || tr("默认", "Default")}`,
      `${tr("推理强度: ", "Effort: ")}${d.reasoning_effort || tr("默认", "Default")}`,
    );
  } else if (evt.event_type === "leader_selected") {
    parts.push(`${agentDisplay(String(d.previous_leader || ""))} → ${agentDisplay(String(d.new_leader || ""))}`);
  } else if (evt.event_type === "task_failed" && d.error) {
    parts.push(summarizeError(String(d.error)));
  } else if (evt.event_type === "task_finished") {
    parts.push(
      `${tr("状态: ", "Status: ")}${d.status || tr("完成", "completed")}`,
      `${tr("改动文件: ", "Changed files: ")}${d.changed_files_count ?? 0}`,
    );
  } else if (evt.event_type === "task_delegated") {
    parts.push(`${agentDisplay(String(d.leader_agent || ""))} → ${agentDisplay(String(d.executor_agent || ""))}`, String(d.mode || ""));
  } else if (d.reason) {
    parts.push(String(d.reason));
  } else if (evt.task_id) {
    parts.push(`${tr("任务 ", "Task ")}${evt.task_id}`);
  }
  return parts.filter(Boolean).join(" · ");
}

export function renderApprovalsAuditPage(params: {
  subtab: "approvals" | "audit";
  approvals: ApprovalItem[];
  auditEvents: AuditEventItem[];
  auditFilter: AuditCategory;
  expandedEventIds: Set<string>;
}): string {
  const { subtab, approvals, auditEvents, auditFilter, expandedEventIds } = params;

  const filteredEvents =
    auditFilter === "all"
      ? auditEvents
      : auditEvents.filter((e) => eventCategory(e.event_type) === auditFilter);

  const filterPills: { id: AuditCategory; label: string }[] = [
    { id: "all", label: tr("全部", "All") },
    { id: "tasks", label: tr("任务", "Tasks") },
    { id: "approvals", label: tr("审批", "Approvals") },
    { id: "permissions", label: tr("权限", "Permissions") },
    { id: "models", label: tr("模型与主控", "Models & Leader") },
    { id: "locks", label: tr("锁状态", "Locks") },
  ];

  const approvalList =
    approvals.length === 0
      ? renderEmptyState(tr("当前没有待审批的高风险操作。", "No high-risk operations awaiting approval."))
      : `<div class="list-clean">${approvals
          .map(
            (a) => `
          <div class="list-row" style="align-items:flex-start;">
            <div class="list-row-main">
              <div class="list-row-top">
                <span class="badge badge-warning">${esc(tr("待审批", "Pending"))} · ${esc(a.risk_level === "high" ? tr("高风险", "High Risk") : a.risk_level)}</span>
                <strong>${esc(a.operation)}</strong>
                <span class="muted" style="font-size:12.5px;">${esc(agentDisplay(a.agent_id))} · <span class="mono">${esc(a.task_id)}</span></span>
                <span class="subtle num" style="font-size:12px;">${esc(formatShortTime(a.requested_at))}</span>
              </div>
              <pre class="json-box" style="margin-top:8px;">${esc(a.details)}</pre>
            </div>
            <div style="display:flex;gap:8px;flex-shrink:0;padding-top:2px;">
              <button class="btn btn-primary btn-sm" type="button" data-action="respond-approval" data-approval-id="${esc(a.approval_id)}" data-decision="approve">${esc(tr("批准", "Approve"))}</button>
              <button class="btn btn-danger btn-sm" type="button" data-action="respond-approval" data-approval-id="${esc(a.approval_id)}" data-decision="reject">${esc(tr("拒绝", "Reject"))}</button>
              <button class="btn btn-sm" type="button" data-action="respond-approval" data-approval-id="${esc(a.approval_id)}" data-decision="cancel">${esc(tr("中止", "Abort"))}</button>
            </div>
          </div>
        `,
          )
          .join("")}</div>`;

  const timelineHtml =
    filteredEvents.length === 0
      ? renderEmptyState(tr("当前筛选条件下暂无审计日志。", "No audit events match the selected filter."))
      : `<div class="timeline">${filteredEvents
          .map((e) => {
            const expanded = expandedEventIds.has(e.event_id);
            const rawJson = JSON.stringify(e, null, 2);
            const isErr = e.event_type === "task_failed" || e.event_type.includes("denied") || e.event_type.includes("violation");
            const summary = summarizeEvent(e) || e.event_id;
            return `
          <div class="timeline-item">
            <div class="timeline-time" title="${esc(e.created_at)}">${esc(formatTimelineStamp(e.created_at))}</div>
            <div style="min-width:0;">
              <div class="timeline-title ${isErr ? "err-text" : ""}">${esc(eventLabel(e.event_type))}</div>
              <div class="timeline-summary" title="${esc(summary)}">${esc(summary)}</div>
              ${
                expanded
                  ? `
                <div style="display:flex;justify-content:flex-end;margin-top:8px;">
                  ${renderCopyBtn(rawJson, tr("复制原始 JSON", "Copy raw JSON"))}
                </div>
                <pre class="json-box" style="margin-top:4px;">${esc(rawJson)}</pre>
              `
                  : ""
              }
            </div>
            <div>
              <button class="btn btn-sm" type="button" data-action="toggle-audit-json" data-event-id="${esc(e.event_id)}" aria-expanded="${expanded ? "true" : "false"}">
                ${esc(expanded ? tr("收起详情", "Hide JSON") : tr("查看详情", "View JSON"))}
              </button>
            </div>
          </div>
        `;
          })
          .join("")}</div>`;

  return `
    <div class="page-head">
      <div>
        <h1 class="page-title">${esc(tr("审批与审计", "Approvals & Audit"))}</h1>
        <p class="page-subtitle">${esc(tr("集中处理高风险操作审批，并按时间线追溯全部权限、锁与任务记录。", "Review high-risk approval requests and trace every permission, lock, and task event."))}</p>
      </div>
      <div class="subtabs" role="tablist" aria-label="${esc(tr("审批与审计视图", "Approvals and audit view"))}">
        <button class="subtab ${subtab === "approvals" ? "active" : ""}" role="tab" aria-selected="${subtab === "approvals" ? "true" : "false"}" type="button" data-action="set-approval-tab" data-subtab="approvals">
          ${esc(tr(`待审批队列（${approvals.length}）`, `Pending Approvals (${approvals.length})`))}
        </button>
        <button class="subtab ${subtab === "audit" ? "active" : ""}" role="tab" aria-selected="${subtab === "audit" ? "true" : "false"}" type="button" data-action="set-approval-tab" data-subtab="audit">
          ${esc(tr(`审计时间线（${auditEvents.length}）`, `Audit Timeline (${auditEvents.length})`))}
        </button>
      </div>
    </div>

    ${
      subtab === "approvals"
        ? `<section class="section">${approvalList}</section>`
        : `
      <section class="section">
        <div class="filter-pills" role="group" aria-label="${esc(tr("按事件类型筛选", "Filter by event category"))}">
          ${filterPills
            .map(
              (p) =>
                `<button class="filter-pill ${auditFilter === p.id ? "active" : ""}" type="button" data-action="set-audit-filter" data-filter="${p.id}" aria-pressed="${auditFilter === p.id ? "true" : "false"}">${esc(p.label)}</button>`,
            )
            .join("")}
        </div>
        ${timelineHtml}
      </section>
    `
    }
  `;
}
