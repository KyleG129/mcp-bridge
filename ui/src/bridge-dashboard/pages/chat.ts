/** Unified ChatGPT-style Multi-Agent Group Chat (@mention Room) page. */

import {
  agentDisplay,
  esc,
  formatShortTime,
  renderEmptyState,
  renderModeBadge,
  renderTaskStatusBadge,
  summarizeError,
} from "../components/common.js";
import { tr } from "../i18n.js";
import { ICONS } from "../icons.js";
import type {
  BridgeStatusPayload,
  ChatHandoffItem,
  ChatMemberItem,
  ChatMessageItem,
  ChatRoomItem,
} from "../types.js";

function highlightMentions(raw: string): string {
  const escaped = esc(raw);
  return escaped.replace(/(^|[\s(（])(@[A-Za-z0-9][A-Za-z0-9_-]{0,23})/g, '$1<span class="mention-inline">$2</span>');
}

function formatDuration(ms: number | null | undefined): string {
  if (!ms || ms <= 0) return "";
  if (ms < 1000) return `${ms}ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

export function renderChatFeedInner(params: {
  messages: ChatMessageItem[];
  handoffs: ChatHandoffItem[];
  members: ChatMemberItem[];
}): string {
  const { messages, handoffs, members } = params;
  const memberById = new Map(members.map((m) => [m.agent_id, m]));
  const handoffsBySource = new Map<string, ChatHandoffItem[]>();
  for (const h of handoffs) {
    const arr = handoffsBySource.get(h.source_message_id) || [];
    arr.push(h);
    handoffsBySource.set(h.source_message_id, arr);
  }

  if (messages.length === 0) {
    return renderEmptyState(
      tr(
        "输入 @antigravity、@codex、@claude、@workbuddy 或自定义 API 成员句柄即可在群聊中分工协作。只读讨论并行响应，受控写入自动排队加锁并记录 Git Diff。",
        "Mention @antigravity, @codex, @claude, @workbuddy, or any custom API handle to collaborate. Read-only replies run in parallel; workspace-write edits serialize through the workspace lock with Git diff audit.",
      ),
    );
  }

  return messages
    .map((m) => {
      if (m.sender_type === "user") {
        return `
          <div class="chat-msg-user-row">
            <div class="chat-msg-user">
              <p class="chat-msg-user-text">${highlightMentions(m.content)}</p>
              <div class="chat-msg-meta">
                ${m.mode ? renderModeBadge(m.mode) : ""}
                <span class="num">${esc(formatShortTime(m.created_at))}</span>
              </div>
            </div>
          </div>
        `;
      }

      const member = memberById.get(m.sender_id);
      const isApi = member?.agent_kind === "api" || m.sender_id.startsWith("api_");
      const isActive = m.status === "queued" || m.status === "running" || m.status === "waiting_approval";
      const dur = formatDuration(m.duration_ms);
      const msgHandoffs = handoffsBySource.get(m.message_id) || [];

      const handoffHtml = msgHandoffs
        .map((h) => {
          const targetName = memberById.get(h.target_agent)?.display_name || agentDisplay(h.target_agent);
          const modeLabel =
            h.suggested_mode === "workspace-write"
              ? tr("受控写入", "Workspace Write")
              : tr("只读讨论", "Read-only");
          const actionArea =
            h.status === "pending"
              ? `
                <div style="display:flex;gap:8px;flex-shrink:0;">
                  <button class="btn btn-primary btn-sm" type="button" data-action="approve-handoff" data-handoff-id="${esc(h.handoff_id)}">${esc(tr("批准接力", "Approve Handoff"))}</button>
                  <button class="btn btn-sm" type="button" data-action="dismiss-handoff" data-handoff-id="${esc(h.handoff_id)}">${esc(tr("忽略", "Dismiss"))}</button>
                </div>
              `
              : h.status === "approved"
                ? `<span class="badge badge-success">${esc(tr("已批准接力", "Approved"))}</span>`
                : `<span class="badge badge-neutral">${esc(tr("已忽略", "Dismissed"))}</span>`;

          return `
            <div class="handoff-card">
              <div class="handoff-main">
                <div class="handoff-title">${esc(tr(`建议交由 @${targetName} 继续（${modeLabel}）`, `Suggested handoff to @${targetName} (${modeLabel})`))}</div>
                <div class="handoff-prompt">${esc(h.suggested_prompt)}</div>
              </div>
              ${actionArea}
            </div>
          `;
        })
        .join("");

      return `
        <article class="chat-msg-agent">
          <div class="chat-msg-agent-head">
            <div class="chat-msg-agent-who">
              <strong>${esc(m.sender_name || agentDisplay(m.sender_id))}</strong>
              <span class="badge badge-neutral">${isApi ? "API" : "CLI"}</span>
              ${m.model_used ? `<span class="mono muted" style="font-size:12px;">${esc(m.model_used)}</span>` : ""}
              ${renderTaskStatusBadge(m.status)}
              ${m.mode === "read-only" && isApi ? `<span class="muted" style="font-size:12px;">${esc(tr("只读建议", "Read-only advisory"))}</span>` : ""}
            </div>
            <div class="muted num" style="font-size:12px;">
              ${dur ? `${esc(dur)} · ` : ""}${esc(formatShortTime(m.created_at))}
            </div>
          </div>

          ${
            m.error_message
              ? `<div class="error-banner" style="margin:0;"><span>${esc(summarizeError(m.error_message))}</span></div>`
              : m.content
                ? `<div class="chat-msg-agent-body">${highlightMentions(m.content)}</div>`
                : isActive
                  ? `<div class="muted" style="font-size:13px;">${esc(m.status === "queued" ? tr("排队中，等待执行…", "Queued, waiting to run…") : tr("正在思考并执行…", "Working on response…"))}</div>`
                  : `<div class="muted" style="font-size:13px;">—</div>`
          }

          ${handoffHtml}

          ${
            isActive || m.task_id || m.diff_files_count > 0 || m.status === "waiting_approval"
              ? `
            <div class="chat-msg-agent-foot">
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                ${
                  m.diff_files_count > 0 && m.task_id
                    ? `<button class="btn btn-sm" type="button" data-action="open-task-diff" data-task-id="${esc(m.task_id)}">${esc(tr(`查看 Git Diff（${m.diff_files_count} 个文件）`, `View Git Diff (${m.diff_files_count} files)`))}</button>`
                    : ""
                }
                ${
                  m.status === "waiting_approval"
                    ? `<button class="btn btn-primary btn-sm" type="button" data-action="navigate" data-route="approvals">${esc(tr("前往审批", "Review Approval"))}</button>`
                    : ""
                }
              </div>
              <div style="display:flex;align-items:center;gap:8px;">
                ${
                  m.task_id
                    ? `<button class="btn btn-ghost btn-sm" type="button" data-action="open-task-drawer" data-task-id="${esc(m.task_id)}">${esc(tr("详情", "Details"))}</button>`
                    : ""
                }
                ${
                  isActive
                    ? `<button class="btn btn-danger btn-sm" type="button" data-action="cancel-chat-msg" data-message-id="${esc(m.message_id)}">${esc(tr("取消", "Cancel"))}</button>`
                    : ""
                }
              </div>
            </div>
          `
              : ""
          }
        </article>
      `;
    })
    .join("");
}

export function renderMentionPopover(params: {
  members: ChatMemberItem[];
  query: string | null;
  activeIndex: number;
  mode: string;
}): string {
  const { members, query, activeIndex, mode } = params;
  if (query === null) return "";
  const q = query.toLowerCase();
  const options: { handle: string; label: string; meta: string; online: boolean }[] = [];

  if (mode === "read-only" && ("all".startsWith(q) || q === "")) {
    options.push({
      handle: "all",
      label: tr("全体在线成员", "All Online Agents"),
      meta: tr("仅只读并行讨论", "Read-only parallel"),
      online: true,
    });
  }
  for (const m of members) {
    if (
      !q ||
      m.handle.toLowerCase().includes(q) ||
      m.display_name.toLowerCase().includes(q) ||
      m.aliases.some((a) => a.toLowerCase().includes(q))
    ) {
      options.push({
        handle: m.handle,
        label: m.display_name,
        meta: `${m.agent_kind === "api" ? "API · " + tr("只读", "Read-only") : "CLI · " + tr("可写", "Read/Write")}`,
        online: m.online,
      });
    }
  }
  if (options.length === 0) return "";
  const clamped = Math.max(0, Math.min(activeIndex, options.length - 1));
  return `
    <div class="mention-popover" role="listbox" aria-label="${esc(tr("选择要 @ 的成员", "Mention member"))}">
      ${options
        .map(
          (opt, idx) => `
        <button class="mention-option ${idx === clamped ? "active" : ""}" type="button" data-action="pick-mention" data-handle="${esc(opt.handle)}">
          <span style="display:flex;align-items:center;gap:8px;">
            <span class="dot ${opt.online ? "dot-success" : "dot-danger"}"></span>
            <strong>@${esc(opt.handle)}</strong>
            <span class="muted" style="font-size:12.5px;">${esc(opt.label)}</span>
          </span>
          <span class="muted" style="font-size:11.5px;">${esc(opt.meta)}</span>
        </button>
      `,
        )
        .join("")}
    </div>
  `;
}

export function renderChatPage(params: {
  status: BridgeStatusPayload | null;
  rooms: ChatRoomItem[];
  activeRoom: ChatRoomItem | null;
  messages: ChatMessageItem[];
  handoffs: ChatHandoffItem[];
  members: ChatMemberItem[];
  draft: string;
  sending: boolean;
  mentionQuery: string | null;
  mentionActiveIdx: number;
  isHttp: boolean;
}): string {
  const {
    status,
    rooms,
    activeRoom,
    messages,
    handoffs,
    members,
    draft,
    sending,
    mentionQuery,
    mentionActiveIdx,
    isHttp,
  } = params;

  if (!isHttp) {
    return `
      <div class="page-head">
        <div>
          <h1 class="page-title">${esc(tr("协作群聊", "Group Chat"))}</h1>
          <p class="page-subtitle">${esc(tr("多 Agent 群聊需要在本地 Web 控制台（http://127.0.0.1:8765）中使用。", "Multi-Agent Group Chat is available in the local Web Console (http://127.0.0.1:8765)."))}</p>
        </div>
      </div>
      ${renderEmptyState(tr("请运行 start_console.cmd 或 python run_server.py --web-ui 打开浏览器控制台以使用多 Agent 群聊。", "Run start_console.cmd or `python run_server.py --web-ui` to use Multi-Agent Group Chat in your browser."))}
    `;
  }

  const workspaces = status?.workspaces || [];
  const currentMode = activeRoom?.default_mode || "read-only";
  const currentWs = activeRoom?.workspace_path || "";

  return `
    <div class="chat-shell">
      <div class="page-head" style="margin-bottom:0;">
        <div>
          <h1 class="page-title">${esc(tr("协作群聊", "Group Chat"))}</h1>
          <p class="page-subtitle">${esc(tr("在同一群聊里 @ 不同 CLI 与 API 模型分工协作；只读并行、改代码串行加锁，接力需你一键确认。", "Mention local CLI and API agents in one room. Read-only replies run in parallel; code edits serialize with locks and confirmed handoffs."))}</p>
        </div>
        <div class="page-head-actions">
          <button class="btn btn-sm" type="button" data-action="open-new-room-dialog">${ICONS.plus}<span>${esc(tr("新建群聊", "New Room"))}</span></button>
          <button class="btn btn-sm" type="button" data-action="open-custom-agent-dialog">${ICONS.plug}<span>${esc(tr("添加 API 成员", "Add API Model"))}</span></button>
        </div>
      </div>

      <section class="chat-toolbar" aria-label="${esc(tr("群聊配置", "Room Controls"))}">
        <div class="chat-toolbar-group">
          <select class="select" style="width:auto;min-width:170px;height:34px;padding:0 10px;" data-action="select-chat-room" aria-label="${esc(tr("选择群聊房间", "Select chat room"))}">
            ${rooms.map((r) => `<option value="${esc(r.room_id)}" ${activeRoom?.room_id === r.room_id ? "selected" : ""}>${esc(r.title)}</option>`).join("")}
          </select>

          <select class="select" style="width:auto;min-width:210px;max-width:300px;height:34px;padding:0 10px;" data-action="change-room-workspace" aria-label="${esc(tr("绑定工作区", "Bound workspace"))}">
            <option value="" ${!currentWs ? "selected" : ""}>${esc(tr("未绑定工作区（仅讨论）", "No workspace (discussion only)"))}</option>
            ${workspaces
              .map(
                (w) =>
                  `<option value="${esc(w.canonical_path)}" ${currentWs === w.canonical_path ? "selected" : ""}>${esc(w.display_name)}</option>`,
              )
              .join("")}
          </select>
        </div>

        <div class="subtabs" role="group" aria-label="${esc(tr("群聊执行模式", "Room execution mode"))}">
          <button class="subtab ${currentMode === "read-only" ? "active" : ""}" type="button" data-action="set-room-mode" data-mode="read-only">
            ${esc(tr("只读讨论", "Read-only"))}
          </button>
          <button class="subtab ${currentMode === "workspace-write" ? "active" : ""}" type="button" data-action="set-room-mode" data-mode="workspace-write">
            ${esc(tr("受控写入", "Workspace Write"))}
          </button>
        </div>
      </section>

      <div class="chat-members-bar" aria-label="${esc(tr("点击快捷 @ 成员", "Quick mention members"))}">
        <span class="muted" style="font-size:12.5px;">${esc(tr("点击快捷 @：", "Quick @:"))}</span>
        ${
          currentMode === "read-only"
            ? `<button class="mention-chip" type="button" data-action="insert-mention" data-handle="all"><strong>@all</strong><span class="chip-kind">${esc(tr("全体并行", "All"))}</span></button>`
            : ""
        }
        ${members
          .map(
            (m) => `
          <button class="mention-chip" type="button" data-action="insert-mention" data-handle="${esc(m.handle)}" title="${esc(m.display_name)} (${m.online ? tr("在线", "Online") : tr("离线", "Offline")})">
            <span class="dot ${m.online ? "dot-success" : "dot-danger"}"></span>
            <span>@${esc(m.handle)}</span>
            <span class="chip-kind">${m.agent_kind === "api" ? "API" : "CLI"}</span>
          </button>
        `,
          )
          .join("")}
      </div>

      <section class="chat-feed-wrap" id="chat-feed-host">
        ${renderChatFeedInner({ messages, handoffs, members })}
      </section>

      <div class="chat-composer-wrap">
        <div class="chat-composer-box">
          <div id="mention-popover-host">
            ${renderMentionPopover({ members, query: mentionQuery, activeIndex: mentionActiveIdx, mode: currentMode })}
          </div>
          <textarea
            id="chat-composer-input"
            class="chat-textarea"
            rows="2"
            placeholder="${esc(
              tr(
                "输入 @antigravity / @codex / @claude / @workbuddy 下达指令，Enter 发送，Shift+Enter 换行…",
                "Mention @antigravity, @codex, @claude, or @workbuddy… Press Enter to send, Shift+Enter for newline",
              ),
            )}"
          >${esc(draft)}</textarea>
          <div class="chat-composer-foot">
            <span class="muted" style="font-size:12px;">
              ${esc(
                currentMode === "workspace-write"
                  ? tr("受控写入：多成员按 @ 顺序串行加锁执行，不自动 commit/push", "Workspace Write: multiple mentions run serially with lock; never auto-commits")
                  : tr("只读讨论：多个 @ 并行回复，不修改工作区文件", "Read-only: multiple @mentions reply in parallel without modifying files"),
              )}
            </span>
            <button class="btn btn-primary btn-sm" type="button" data-action="send-chat" ${sending ? "disabled" : ""}>
              ${ICONS.send}
              <span>${esc(sending ? tr("发送中…", "Sending…") : tr("发送", "Send"))}</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  `;
}
