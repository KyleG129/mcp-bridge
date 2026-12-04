/** Right-hand Activity Center panel for Crew 3-column workspace (spec §8).
 *
 * Strictly backed by live backend state (tasks, room messages, handoffs, approvals, audit events) — zero fake progress.
 */

import { tr } from "../../i18n.js";
import { ICONS } from "../../icons.js";
import type {
  ApprovalItem,
  AuditEventItem,
  BridgeStatusPayload,
  BridgeTaskItem,
  ChatHandoffItem,
  ChatMemberItem,
  ChatMessageItem,
} from "../../types.js";
import { renderAgentAvatar } from "../agents/agent-avatar.js";
import { agentDisplay, cleanSummaryPreview, esc, formatShortTime, renderTaskStatusBadge } from "../common.js";

function stepGlyph(status: string): string {
  if (status === "completed") return '<span class="act-glyph done" aria-hidden="true">✓</span>';
  if (status === "running") return '<span class="act-glyph running" aria-hidden="true">●</span>';
  if (status === "failed" || status === "interrupted") return '<span class="act-glyph fail" aria-hidden="true">!</span>';
  return '<span class="act-glyph queued" aria-hidden="true">○</span>';
}

function auditShortTitle(eventType: string): string {
  const map: Record<string, [string, string]> = {
    chat_message_sent: ["发送群聊指令", "Message sent"],
    chat_handoff_approved: ["已批准接力", "Handoff approved"],
    chat_handoff_dismissed: ["已忽略接力", "Handoff dismissed"],
    chat_room_deleted: ["删除群聊房间", "Room deleted"],
    custom_agent_saved: ["保存 API 成员", "API agent saved"],
    custom_agent_deleted: ["删除 API 成员", "API agent deleted"],
    task_delegated: ["发起任务", "Task started"],
    task_finished: ["任务完成", "Task completed"],
    task_failed: ["任务失败", "Task failed"],
    task_cancelled: ["任务取消", "Task cancelled"],
    approval_requested: ["发起审批", "Approval requested"],
    approval_responded: ["审批决策", "Approval decided"],
    leader_selected: ["切换主控", "Leader switched"],
  };
  const pair = map[eventType];
  return pair ? tr(pair[0], pair[1]) : eventType;
}

export function renderActivityPanelInner(params: {
  status: BridgeStatusPayload | null;
  messages: ChatMessageItem[];
  handoffs: ChatHandoffItem[];
  members: ChatMemberItem[];
  history: BridgeTaskItem[];
  auditEvents: AuditEventItem[];
}): string {
  const { status, messages, handoffs, members, history, auditEvents } = params;
  const memberById = new Map(members.map((m) => [m.agent_id, m]));

  // 1. Live active tasks (active_tasks from Bridge + queued/running messages in current room)
  const activeBridgeTasks = status?.active_tasks || [];
  const activeRoomMsgs = messages.filter(
    (m) => m.sender_type === "agent" && (m.status === "queued" || m.status === "running" || m.status === "waiting_approval"),
  );

  // 2. Per-agent real execution timeline from current room's recent agent turns
  const recentAgentMsgs = messages.filter((m) => m.sender_type === "agent").slice(-8);
  const groupedByAgent = new Map<string, ChatMessageItem[]>();
  for (const m of recentAgentMsgs) {
    const arr = groupedByAgent.get(m.sender_id) || [];
    arr.push(m);
    groupedByAgent.set(m.sender_id, arr);
  }

  // 3. Git changes summary from current room tasks (or latest task with diffs)
  const roomDiffMsgs = messages.filter((m) => m.sender_type === "agent" && m.diff_files_count > 0 && m.task_id);
  const latestDiffTaskId =
    roomDiffMsgs.length > 0
      ? roomDiffMsgs[roomDiffMsgs.length - 1].task_id
      : history.find((t) => (t.changed_files_count ?? 0) > 0)?.task_id || null;
  const totalRoomDiffFiles = roomDiffMsgs.reduce((acc, m) => acc + (m.diff_files_count || 0), 0);
  const latestDiffCount =
    totalRoomDiffFiles > 0
      ? totalRoomDiffFiles
      : history.find((t) => t.task_id === latestDiffTaskId)?.changed_files_count || 0;

  // 4. Pending approvals & pending handoffs
  const pendingApprovals: ApprovalItem[] = status?.pending_approvals || [];
  const pendingHandoffs = handoffs.filter((h) => h.status === "pending");

  // 5. Recent 6 audit events
  const recentAudit = auditEvents.slice(0, 6);

  return `
    <div class="activity-section">
      <div class="activity-sec-head">
        <span class="activity-sec-title">${esc(tr("当前任务", "Active Tasks"))}</span>
        <span class="num muted" style="font-size:12px;">${activeBridgeTasks.length + activeRoomMsgs.filter((m) => !m.task_id).length}</span>
      </div>
      ${
        activeBridgeTasks.length === 0 && activeRoomMsgs.length === 0
          ? `<div class="activity-empty">${esc(tr("当前无运行中任务", "No active tasks"))}</div>`
          : `<div class="activity-stack">
            ${activeBridgeTasks
              .map((t) => {
                const mem = memberById.get(t.executor_agent);
                return `
                  <div class="activity-card">
                    <div class="activity-card-top">
                      ${renderAgentAvatar({
                        agentId: t.executor_agent,
                        displayName: mem?.display_name || agentDisplay(t.executor_agent),
                        agentKind: mem?.agent_kind || "cli",
                        size: "xs",
                        status: "online",
                      })}
                      <div style="min-width:0;flex:1;">
                        <div class="activity-card-name">${esc(mem?.display_name || agentDisplay(t.executor_agent))}</div>
                        <div class="activity-card-sub">${esc(t.progress_note || tr("执行中…", "Running…"))}</div>
                      </div>
                      ${renderTaskStatusBadge(t.status)}
                    </div>
                    <div class="activity-card-actions">
                      <button class="btn btn-ghost btn-sm" type="button" data-action="open-task-drawer" data-task-id="${esc(t.task_id)}">${esc(tr("详情", "Details"))}</button>
                      <button class="btn btn-danger btn-sm" type="button" data-action="cancel-task" data-task-id="${esc(t.task_id)}">${esc(tr("取消", "Cancel"))}</button>
                    </div>
                  </div>
                `;
              })
              .join("")}
            ${activeRoomMsgs
              .filter((m) => !m.task_id || !activeBridgeTasks.some((t) => t.task_id === m.task_id))
              .map((m) => {
                const mem = memberById.get(m.sender_id);
                return `
                  <div class="activity-card">
                    <div class="activity-card-top">
                      ${renderAgentAvatar({
                        agentId: m.sender_id,
                        displayName: m.sender_name,
                        agentKind: mem?.agent_kind || "cli",
                        size: "xs",
                        status: "online",
                      })}
                      <div style="min-width:0;flex:1;">
                        <div class="activity-card-name">${esc(m.sender_name)}</div>
                        <div class="activity-card-sub">${esc(m.status === "queued" ? tr("排队等待执行…", "Queued…") : tr("执行中…", "Working…"))}</div>
                      </div>
                      ${renderTaskStatusBadge(m.status)}
                    </div>
                    <div class="activity-card-actions">
                      <button class="btn btn-danger btn-sm" type="button" data-action="cancel-chat-msg" data-message-id="${esc(m.message_id)}">${esc(tr("取消", "Cancel"))}</button>
                    </div>
                  </div>
                `;
              })
              .join("")}
          </div>`
      }
    </div>

    <div class="activity-section">
      <div class="activity-sec-head">
        <span class="activity-sec-title">${esc(tr("Agent 执行时间线", "Agent Timeline"))}</span>
      </div>
      ${
        groupedByAgent.size === 0
          ? `<div class="activity-empty">${esc(tr("在群聊中 @ 成员后，这里会实时展示各成员步骤与状态。", "Mention agents in chat to track their live steps here."))}</div>`
          : `<div class="activity-stack">
            ${Array.from(groupedByAgent.entries())
              .map(([aid, items]) => {
                const mem = memberById.get(aid);
                const name = mem?.display_name || agentDisplay(aid);
                return `
                  <div class="activity-agent-group">
                    <div class="activity-agent-head">
                      ${renderAgentAvatar({
                        agentId: aid,
                        displayName: name,
                        agentKind: mem?.agent_kind || "cli",
                        providerType: mem?.provider_type,
                        size: "xs",
                        status: mem?.online ? "online" : "offline",
                      })}
                      <span class="activity-card-name">${esc(name)}</span>
                    </div>
                    <div class="activity-steps">
                      ${items
                        .slice(-3)
                        .map((m) => {
                          const preview = m.error_message
                            ? cleanSummaryPreview(m.error_message)
                            : m.content
                              ? cleanSummaryPreview(m.content)
                              : m.status === "queued"
                                ? tr("等待执行", "Waiting")
                                : tr("正在执行", "Running");
                          return `
                            <div class="activity-step-row">
                              ${stepGlyph(m.status)}
                              <span class="activity-step-text" title="${esc(preview)}">${esc(preview.slice(0, 68))}</span>
                              ${m.task_id ? `<button class="btn btn-ghost btn-sm" style="height:22px;padding:0 6px;font-size:11.5px;" type="button" data-action="open-task-drawer" data-task-id="${esc(m.task_id)}">${esc(tr("详情", "View"))}</button>` : ""}
                            </div>
                          `;
                        })
                        .join("")}
                    </div>
                  </div>
                `;
              })
              .join("")}
          </div>`
      }
    </div>

    <div class="activity-section">
      <div class="activity-sec-head">
        <span class="activity-sec-title">${esc(tr("Git 变更", "Git Changes"))}</span>
      </div>
      ${
        latestDiffTaskId && latestDiffCount > 0
          ? `
            <div class="activity-card">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
                <span class="num" style="font-size:13px;font-weight:500;">${esc(tr(`${latestDiffCount} 个文件发生变化`, `${latestDiffCount} files changed`))}</span>
                <button class="btn btn-sm" type="button" data-action="open-task-diff" data-task-id="${esc(latestDiffTaskId)}">${esc(tr("查看 Diff", "View Diff"))}</button>
              </div>
              <div class="muted" style="font-size:11.5px;margin-top:4px;">${esc(tr("只读审计 · 绝不自动 commit/push", "Read-only audit · never auto-commits"))}</div>
            </div>
          `
          : `<div class="activity-empty">${esc(tr("暂无代码文件变更", "No file changes yet"))}</div>`
      }
    </div>

    <div class="activity-section">
      <div class="activity-sec-head">
        <span class="activity-sec-title">${esc(tr("审批与接力", "Approvals & Handoffs"))}</span>
        ${
          pendingApprovals.length + pendingHandoffs.length > 0
            ? `<span class="badge badge-warning">${pendingApprovals.length + pendingHandoffs.length}</span>`
            : ""
        }
      </div>
      ${
        pendingApprovals.length === 0 && pendingHandoffs.length === 0
          ? `<div class="activity-empty">${esc(tr("无待处理事项", "All clear"))}</div>`
          : `<div class="activity-stack">
            ${pendingApprovals
              .map(
                (a) => `
                <div class="activity-card">
                  <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;">
                    <strong style="font-size:12.5px;">${esc(a.operation)}</strong>
                    <span class="badge badge-warning">${esc(tr("待审批", "Approval"))}</span>
                  </div>
                  <div class="activity-card-sub">${esc(cleanSummaryPreview(a.details).slice(0, 80))}</div>
                  <div class="activity-card-actions">
                    <button class="btn btn-primary btn-sm" type="button" data-action="respond-approval" data-approval-id="${esc(a.approval_id)}" data-decision="approve">${esc(tr("批准", "Approve"))}</button>
                    <button class="btn btn-danger btn-sm" type="button" data-action="respond-approval" data-approval-id="${esc(a.approval_id)}" data-decision="reject">${esc(tr("拒绝", "Reject"))}</button>
                    <button class="btn btn-ghost btn-sm" type="button" data-action="navigate" data-route="approvals">${esc(tr("详情", "Open"))}</button>
                  </div>
                </div>
              `,
              )
              .join("")}
            ${pendingHandoffs
              .map(
                (h) => `
                <div class="activity-card">
                  <div style="font-size:12.5px;font-weight:600;">${esc(agentDisplay(h.from_agent))} → ${esc(agentDisplay(h.target_agent))}</div>
                  <div class="activity-card-sub">${esc(h.suggested_prompt.slice(0, 80))}</div>
                  <div class="activity-card-actions">
                    <button class="btn btn-primary btn-sm" type="button" data-action="approve-handoff" data-handoff-id="${esc(h.handoff_id)}">${esc(tr("批准接力", "Approve"))}</button>
                    <button class="btn btn-sm" type="button" data-action="dismiss-handoff" data-handoff-id="${esc(h.handoff_id)}">${esc(tr("忽略", "Dismiss"))}</button>
                  </div>
                </div>
              `,
              )
              .join("")}
          </div>`
      }
    </div>

    <div class="activity-section">
      <div class="activity-sec-head">
        <span class="activity-sec-title">${esc(tr("最近活动", "Recent Activity"))}</span>
        <button class="btn btn-ghost btn-sm" style="height:22px;padding:0 6px;font-size:11.5px;" type="button" data-action="navigate" data-route="approvals">${esc(tr("审计日志", "Audit Log"))}</button>
      </div>
      ${
        recentAudit.length === 0
          ? `<div class="activity-empty">${esc(tr("暂无活动记录", "No activity yet"))}</div>`
          : `<div class="activity-audit-list">
            ${recentAudit
              .map(
                (e) => `
                <div class="activity-audit-row">
                  <span class="activity-audit-label">${esc(auditShortTitle(e.event_type))}</span>
                  <span class="muted num" style="font-size:11px;">${esc(formatShortTime(e.created_at))}</span>
                </div>
              `,
              )
              .join("")}
          </div>`
      }
    </div>
  `;
}

export function renderActivityPanel(params: {
  open: boolean;
  status: BridgeStatusPayload | null;
  messages: ChatMessageItem[];
  handoffs: ChatHandoffItem[];
  members: ChatMemberItem[];
  history: BridgeTaskItem[];
  auditEvents: AuditEventItem[];
}): string {
  const { open, status, messages, handoffs, members, history, auditEvents } = params;
  if (!open) return "";
  return `
    <div class="activity-scrim" data-action="toggle-activity"></div>
    <aside class="activity-panel" aria-label="${esc(tr("Activity 活动中心", "Activity Panel"))}">
      <div class="activity-panel-head">
        <span class="activity-panel-title">Activity</span>
        <button class="icon-btn" type="button" data-action="toggle-activity" title="${esc(tr("收起 Activity 面板", "Collapse Activity panel"))}" aria-label="${esc(tr("收起 Activity 面板", "Collapse Activity panel"))}">${ICONS.close}</button>
      </div>
      <div class="activity-panel-body" id="activity-panel-host">
        ${renderActivityPanelInner({ status, messages, handoffs, members, history, auditEvents })}
      </div>
    </aside>
  `;
}
