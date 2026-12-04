/** Crew Group Chat page (spec §7 & §9): Room Header + ChatGPT-style Reading Feed + Framed Official Logos + Composer. */

import { renderAgentAvatar } from "../components/agents/agent-avatar.js";
import { renderCrewMark } from "../components/brand/crew-logo.js";
import { renderChatMarkdown } from "../components/chat/markdown.js";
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

function highlightUserMentions(raw: string): string {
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
    return `
      <div class="chat-welcome">
        <div class="chat-welcome-mark">${renderCrewMark(36)}</div>
        <h2 class="chat-welcome-title">${esc(tr("一个空间，多个 AI，协同完成工作。", "One workspace. Many agents."))}</h2>
        <p class="chat-welcome-sub">
          ${esc(
            tr(
              "在下方输入 @antigravity、@codex、@claude、@workbuddy 或自定义 API 成员即可开始分工。只读讨论并行响应，受控写入自动串行加锁并记录 Git 变更。",
              "Mention @antigravity, @codex, @claude, @workbuddy, or any custom API model below. Read-only replies run in parallel; workspace writes serialize safely with locks and Git diff auditing.",
            ),
          )}
        </p>
        <div class="chat-welcome-chips">
          ${members
            .slice(0, 5)
            .map(
              (m) => `
            <button class="mention-chip" type="button" data-action="insert-mention" data-handle="${esc(m.handle)}">
              ${renderAgentAvatar({
                agentId: m.agent_id,
                displayName: m.display_name,
                agentKind: m.agent_kind,
                providerType: m.provider_type,
                size: "xs",
                status: m.online ? "online" : "offline",
              })}
              <span>@${esc(m.handle)}</span>
              <span class="chip-kind">${m.agent_kind === "api" ? `API · ${esc(tr("只读", "Read-only"))}` : "CLI"}</span>
            </button>
          `,
            )
            .join("")}
        </div>
      </div>
    `;
  }

  return messages
    .map((m) => {
      if (m.sender_type === "user") {
        return `
          <div class="chat-msg-user-row">
            <div class="chat-msg-user">
              <p class="chat-msg-user-text">${highlightUserMentions(m.content)}</p>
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
          const fromName = memberById.get(h.from_agent)?.display_name || agentDisplay(h.from_agent);
          const targetName = memberById.get(h.target_agent)?.display_name || agentDisplay(h.target_agent);
          const modeLabel =
            h.suggested_mode === "workspace-write"
              ? tr("受控写入", "Workspace Write")
              : tr("只读讨论", "Read-only");
          const actionArea =
            h.status === "pending"
              ? `
                <div class="handoff-actions">
                  <button class="btn btn-primary btn-sm" type="button" data-action="approve-handoff" data-handoff-id="${esc(h.handoff_id)}">${esc(tr("批准接力", "Approve Handoff"))}</button>
                  <button class="btn btn-sm" type="button" data-action="dismiss-handoff" data-handoff-id="${esc(h.handoff_id)}">${esc(tr("忽略", "Dismiss"))}</button>
                </div>
              `
              : h.status === "approved"
                ? `<span class="badge badge-success">${esc(tr("已批准接力", "Approved"))}</span>`
                : `<span class="badge badge-neutral">${esc(tr("已忽略", "Dismissed"))}</span>`;

          return `
            <div class="handoff-card">
              <div class="handoff-head">
                <span class="handoff-title">${esc(tr(`建议交由 ${targetName} 继续`, `Suggested handoff to ${targetName}`))}</span>
                <span class="badge badge-neutral">${esc(modeLabel)}</span>
              </div>
              <div class="handoff-meta-grid">
                <span>${esc(tr("来源：", "From: "))}<strong>${esc(fromName)}</strong></span>
                <span>${esc(tr("目标：", "Target: "))}<strong>${esc(targetName)}</strong></span>
              </div>
              <div class="handoff-prompt">${esc(h.suggested_prompt)}</div>
              ${actionArea}
            </div>
          `;
        })
        .join("");

      return `
        <article class="crew-agent-turn">
          <div class="crew-agent-avatar-col">
            ${renderAgentAvatar({
              agentId: m.sender_id,
              displayName: m.sender_name || agentDisplay(m.sender_id),
              agentKind: isApi ? "api" : "cli",
              providerType: member?.provider_type,
              size: "lg",
              status: m.status === "failed" ? "error" : member?.online === false ? "offline" : "online",
            })}
          </div>
          <div class="crew-agent-body-col">
            <div class="chat-msg-agent-head">
              <div class="chat-msg-agent-who">
                <strong class="crew-agent-name">${esc(m.sender_name || agentDisplay(m.sender_id))}</strong>
                <span class="badge badge-neutral">${isApi ? `API · ${esc(tr("只读", "Read-only"))}` : "CLI"}</span>
                ${m.model_used ? `<span class="mono muted" style="font-size:12px;">${esc(m.model_used)}</span>` : ""}
                ${renderTaskStatusBadge(m.status)}
              </div>
              <div class="muted num" style="font-size:12px;">
                ${dur ? `${esc(dur)} · ` : ""}${esc(formatShortTime(m.created_at))}
              </div>
            </div>

            ${
              m.error_message
                ? `<div class="error-banner" style="margin:6px 0 0;"><span>${esc(summarizeError(m.error_message))}</span></div>`
                : m.content
                  ? `<div class="crew-agent-prose">${renderChatMarkdown(m.content)}</div>`
                  : isActive
                    ? `<div class="muted" style="font-size:14px;margin-top:4px;">${esc(m.status === "queued" ? tr("排队中，等待执行…", "Queued, waiting to run…") : tr("正在执行中…", "Working on response…"))}</div>`
                    : `<div class="muted" style="font-size:14px;">—</div>`
            }

            ${handoffHtml}

            ${
              isActive || m.task_id || m.diff_files_count > 0 || m.status === "waiting_approval"
                ? `
              <div class="crew-agent-actions">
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
                ${
                  m.task_id
                    ? `<button class="btn btn-ghost btn-sm" type="button" data-action="open-task-drawer" data-task-id="${esc(m.task_id)}">${esc(tr("任务详情", "Task Details"))}</button>`
                    : ""
                }
                ${
                  isActive
                    ? `<button class="btn btn-danger btn-sm" type="button" data-action="cancel-chat-msg" data-message-id="${esc(m.message_id)}">${esc(tr("取消", "Cancel"))}</button>`
                    : ""
                }
              </div>
            `
                : ""
            }
          </div>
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
  const options: {
    handle: string;
    label: string;
    meta: string;
    online: boolean;
    agentId: string;
    agentKind: "cli" | "api";
    providerType?: string | null;
    isAll?: boolean;
  }[] = [];

  if (mode === "read-only" && ("all".startsWith(q) || q === "")) {
    options.push({
      handle: "all",
      label: tr("全体在线成员", "All Online Agents"),
      meta: tr("仅只读并行讨论", "Read-only parallel"),
      online: true,
      agentId: "all",
      agentKind: "cli",
      isAll: true,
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
        meta:
          m.agent_kind === "api"
            ? `API · ${tr("只读", "Read-only")}`
            : `CLI · ${tr("可写", "Read/Write")}`,
        online: m.online,
        agentId: m.agent_id,
        agentKind: m.agent_kind,
        providerType: m.provider_type,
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
          <span style="display:flex;align-items:center;gap:10px;min-width:0;">
            ${
              opt.isAll
                ? `<span class="agent-avatar agent-avatar-md" style="font-size:12px;font-weight:600;">@</span>`
                : renderAgentAvatar({
                    agentId: opt.agentId,
                    displayName: opt.label,
                    agentKind: opt.agentKind,
                    providerType: opt.providerType,
                    size: "md",
                    status: opt.online ? "online" : "offline",
                  })
            }
            <span style="min-width:0;">
              <span style="display:block;font-weight:600;font-size:13.5px;">@${esc(opt.handle)}</span>
              <span class="muted" style="display:block;font-size:12px;">${esc(opt.label)}</span>
            </span>
          </span>
          <span class="muted" style="font-size:11.5px;flex-shrink:0;">${esc(opt.meta)}</span>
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
          <p class="page-subtitle">${esc(tr("Crew 群聊工作台需要在本地 Web 控制台（http://127.0.0.1:8765）中使用。", "Crew Group Chat is available in the local Web Console (http://127.0.0.1:8765)."))}</p>
        </div>
      </div>
      ${renderEmptyState(tr("请运行 start_console.cmd 或 python run_server.py --web-ui 打开浏览器控制台以使用 Crew 群聊。", "Run start_console.cmd or `python run_server.py --web-ui` to open Crew in your browser."))}
    `;
  }

  const workspaces = status?.workspaces || [];
  const currentMode = activeRoom?.default_mode || "read-only";
  const currentWs = activeRoom?.workspace_path || "";
  const shownAvatars = members.slice(0, 4);
  const overflowCount = Math.max(0, members.length - shownAvatars.length);
  const canSend = draft.trim().length > 0 && !sending;

  return `
    <div class="crew-chat-shell">
      <header class="room-header">
        <div class="room-header-left">
          <div class="room-title-row">
            <h1 class="room-title">${esc(activeRoom?.title || tr("默认协作群", "Default Room"))}</h1>
            ${
              activeRoom
                ? `
              <button class="icon-btn" type="button" data-action="open-rename-room-dialog" data-room-id="${esc(activeRoom.room_id)}" title="${esc(tr("重命名群聊", "Rename room"))}" aria-label="${esc(tr("重命名群聊", "Rename room"))}">${ICONS.edit}</button>
              <button class="icon-btn" type="button" data-action="toggle-room-favorite" data-room-id="${esc(activeRoom.room_id)}" data-favorite="${activeRoom.favorite ? "1" : "0"}" title="${esc(activeRoom.favorite ? tr("取消收藏", "Unstar room") : tr("收藏群聊", "Star room"))}" aria-label="${esc(tr("收藏", "Star"))}">${activeRoom.favorite ? ICONS.starFilled : ICONS.star}</button>
            `
                : ""
            }
          </div>
          <div class="room-meta-row">
            <span class="avatar-stack" aria-label="${esc(tr("群聊成员", "Room members"))}">
              ${shownAvatars
                .map((m) =>
                  renderAgentAvatar({
                    agentId: m.agent_id,
                    displayName: m.display_name,
                    agentKind: m.agent_kind,
                    providerType: m.provider_type,
                    size: "xs",
                    status: m.online ? "online" : "offline",
                    stacked: true,
                  }),
                )
                .join("")}
              ${overflowCount > 0 ? `<span class="avatar-overflow-pill">+${overflowCount}</span>` : ""}
            </span>
            <span class="muted" style="font-size:12.5px;">${esc(tr(`${members.length} 位成员`, `${members.length} agents`))}</span>
          </div>
        </div>

        <div class="room-header-controls">
          <select class="select room-ws-select" data-action="change-room-workspace" aria-label="${esc(tr("绑定工作区", "Bound workspace"))}">
            <option value="" ${!currentWs ? "selected" : ""}>${esc(tr("未绑定工作区（仅讨论）", "No workspace (discussion only)"))}</option>
            ${workspaces
              .map(
                (w) =>
                  `<option value="${esc(w.canonical_path)}" ${currentWs === w.canonical_path ? "selected" : ""}>${esc(w.display_name)}</option>`,
              )
              .join("")}
          </select>

          <div class="subtabs" role="group" aria-label="${esc(tr("群聊执行模式", "Room execution mode"))}">
            <button class="subtab ${currentMode === "read-only" ? "active" : ""}" type="button" data-action="set-room-mode" data-mode="read-only">
              ${esc(tr("只读", "Read-only"))}
            </button>
            <button class="subtab ${currentMode === "workspace-write" ? "active" : ""}" type="button" data-action="set-room-mode" data-mode="workspace-write">
              ${esc(tr("受控写入", "Write"))}
            </button>
          </div>
        </div>
      </header>

      <div class="crew-chat-scroll" id="chat-scroll-host">
        <section class="crew-chat-feed" id="chat-feed-host">
          ${renderChatFeedInner({ messages, handoffs, members })}
        </section>
      </div>

      <div class="crew-composer-dock">
        <div class="crew-composer-box">
          <div id="mention-popover-host">
            ${renderMentionPopover({ members, query: mentionQuery, activeIndex: mentionActiveIdx, mode: currentMode })}
          </div>
          <textarea
            id="chat-composer-input"
            class="chat-textarea"
            rows="2"
            placeholder="${esc(
              tr(
                "输入消息，用 @ 呼叫 Antigravity、Codex、Claude Code 或 WorkBuddy…",
                "Message Crew… Use @ to mention Antigravity, Codex, Claude Code, or WorkBuddy",
              ),
            )}"
          >${esc(draft)}</textarea>
          <div class="chat-composer-foot">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <button class="btn btn-ghost btn-sm" type="button" data-action="trigger-mention-picker" title="${esc(tr("选择要 @ 的成员", "Pick agent to mention"))}">
                ${ICONS.atSign}
                <span>${esc(tr("成员", "Mention"))}</span>
              </button>
              <span class="muted" style="font-size:12px;">
                ${esc(
                  currentMode === "workspace-write"
                    ? tr("受控写入 · 多 @ 串行加锁 · 绝不自动 commit", "Write mode · serialized lock · never auto-commits")
                    : tr("只读讨论 · 支持 @all 并行", "Read-only · @all parallel supported"),
                )}
              </span>
            </div>
            <button class="btn btn-primary btn-sm" id="chat-send-btn" type="button" data-action="send-chat" ${canSend ? "" : "disabled"}>
              ${ICONS.send}
              <span>${esc(sending ? tr("发送中…", "Sending…") : tr("发送", "Send"))}</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  `;
}
