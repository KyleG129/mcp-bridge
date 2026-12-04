/** Left fixed Sidebar (desktop) / slide-over Drawer (narrow screen). */

import { renderAgentAvatar } from "../components/agents/agent-avatar.js";
import { renderCrewBrandLockup } from "../components/brand/crew-logo.js";
import { esc } from "../components/common.js";
import { tr } from "../i18n.js";
import { ICONS } from "../icons.js";
import type { AgentHealthItem, ChatRoomItem, RouteId } from "../types.js";

export function renderSidebar(params: {
  route: RouteId;
  mobileOpen: boolean;
  agents: AgentHealthItem[];
  rooms: ChatRoomItem[];
  activeRoomId: string | null;
  pendingApprovalsCount: number;
  runningTasksCount: number;
  runningChatCount?: number;
  isHttp: boolean;
}): string {
  const {
    route,
    mobileOpen,
    agents,
    rooms,
    activeRoomId,
    pendingApprovalsCount,
    runningTasksCount,
    runningChatCount = 0,
    isHttp,
  } = params;

  const navItems: { id: RouteId; label: string; icon: string; badge?: number; warn?: boolean }[] = [
    { id: "overview", label: tr("总览", "Overview"), icon: ICONS.overview },
    {
      id: "chat",
      label: tr("协作群聊", "Group Chat"),
      icon: ICONS.chat,
      badge: runningChatCount > 0 ? runningChatCount : undefined,
    },
    { id: "workspaces", label: tr("工作区", "Workspaces"), icon: ICONS.workspaces },
    { id: "tasks", label: tr("任务与执行", "Tasks & Runs"), icon: ICONS.tasks, badge: runningTasksCount > 0 ? runningTasksCount : undefined },
    { id: "changes", label: tr("Git 变更审查", "Git Changes"), icon: ICONS.changes },
    {
      id: "approvals",
      label: tr("审批与审计", "Approvals & Audit"),
      icon: ICONS.approvals,
      badge: pendingApprovalsCount > 0 ? pendingApprovalsCount : undefined,
      warn: pendingApprovalsCount > 0,
    },
    { id: "settings", label: tr("设置", "Settings"), icon: ICONS.settings },
  ];

  const cliAgents = agents.filter((a) => a.agent_kind !== "api");
  const footerAgents: { id: string; handle: string; name: string; item: AgentHealthItem | undefined }[] =
    cliAgents.length > 0
      ? cliAgents.map((a) => ({ id: a.agent_id, handle: a.handle || a.agent_id, name: a.display_name, item: a }))
      : [
          { id: "antigravity", handle: "antigravity", name: "Antigravity", item: agents.find((a) => a.agent_id === "antigravity") },
          { id: "codex", handle: "codex", name: "Codex", item: agents.find((a) => a.agent_id === "codex") },
          { id: "claude", handle: "claude", name: "Claude Code", item: agents.find((a) => a.agent_id === "claude") },
          { id: "workbuddy", handle: "workbuddy", name: "WorkBuddy", item: agents.find((a) => a.agent_id === "workbuddy") },
        ];

  const renderRoomItem = (r: ChatRoomItem) => {
    const isCurrent = route === "chat" && activeRoomId === r.room_id;
    const isFav = Boolean(r.favorite);
    return `
      <div class="room-item ${isCurrent ? "active" : ""}">
        <button class="room-item-btn" type="button" data-action="open-chat-room" data-room-id="${esc(r.room_id)}" title="${esc(r.title)}">
          <div class="room-item-title-row">
            ${isFav ? `<span class="room-star-dot" aria-hidden="true">${ICONS.starFilled}</span>` : ""}
            <span class="cell-ellipsis">${esc(r.title)}</span>
          </div>
          ${r.last_message_preview ? `<div class="room-item-preview cell-ellipsis">${esc(r.last_message_preview)}</div>` : ""}
        </button>
        <div class="room-item-actions">
          <button class="room-icon-btn ${isFav ? "starred" : ""}" type="button" data-action="toggle-room-favorite" data-room-id="${esc(r.room_id)}" data-favorite="${isFav ? "1" : "0"}" title="${esc(isFav ? tr("取消收藏", "Unstar") : tr("收藏群聊", "Star room"))}" aria-label="${esc(tr("收藏", "Star"))}">${isFav ? ICONS.starFilled : ICONS.star}</button>
          <button class="room-icon-btn" type="button" data-action="open-rename-room-dialog" data-room-id="${esc(r.room_id)}" title="${esc(tr("重命名", "Rename"))}" aria-label="${esc(tr("重命名", "Rename"))}">${ICONS.edit}</button>
          <button class="room-icon-btn" type="button" data-action="open-delete-room-dialog" data-room-id="${esc(r.room_id)}" title="${esc(tr("删除群聊", "Delete room"))}" aria-label="${esc(tr("删除", "Delete"))}">${ICONS.trash}</button>
        </div>
      </div>
    `;
  };

  const renderMemberRow = (entry: { id: string; handle: string; name: string; item: AgentHealthItem | undefined }) => {
    const ok = entry.item ? entry.item.ok : false;
    const label = entry.item ? (ok ? tr("在线", "Online") : tr("离线", "Offline")) : tr("检测中", "Checking");
    const status = entry.item ? (ok ? "online" : "offline") : "offline";
    const clickAction = route === "chat" ? `data-action="insert-mention" data-handle="${esc(entry.handle)}"` : `data-action="open-model-dialog" data-agent="${esc(entry.id)}"`;
    const clickHint =
      route === "chat"
        ? tr(`点击将 @${entry.handle} 插入输入框`, `Click to insert @${entry.handle}`)
        : tr(`点击配置 ${entry.name}`, `Configure ${entry.name}`);
    return `
      <button class="agent-member-row" type="button" ${clickAction} title="${esc(clickHint)}">
        <span class="agent-mini-left">
          ${renderAgentAvatar({
            agentId: entry.id,
            displayName: entry.name,
            agentKind: entry.item?.agent_kind || "cli",
            providerType: entry.item?.provider_type,
            size: "sm",
            status,
          })}
          <span class="cell-ellipsis" style="font-weight:500;">${esc(entry.name)}</span>
        </span>
        <span class="muted" style="font-size:11.5px;flex-shrink:0;">${esc(label)}</span>
      </button>
    `;
  };

  return `
    ${mobileOpen ? '<div class="sidebar-scrim" data-action="close-mobile-nav"></div>' : ""}
    <aside class="sidebar ${mobileOpen ? "open" : ""}" aria-label="${esc(tr("主导航", "Primary navigation"))}">
      <div class="sidebar-header">
        <button class="brand-btn" type="button" data-action="navigate" data-route="chat" title="Crew — ${esc(tr("多智能体协作空间", "AI Agent Workspace"))}">
          ${renderCrewBrandLockup(28)}
        </button>
      </div>

      <div class="sidebar-cta">
        <button class="btn btn-primary" type="button" data-action="${isHttp ? "open-new-room-dialog" : "open-delegate-dialog"}">
          ${ICONS.plus}
          <span>${esc(isHttp ? tr("新建群聊", "New Room") : tr("新建委派任务", "New Delegation"))}</span>
        </button>
      </div>

      <div class="sidebar-scroll">
        ${
          isHttp && rooms.length > 0
            ? `
          <div class="sidebar-group">
            <div class="sidebar-group-title">${esc(tr("最近群聊", "Recent Rooms"))}</div>
            <div class="room-list">
              ${rooms.slice(0, 8).map(renderRoomItem).join("")}
            </div>
          </div>
          <div class="sidebar-divider"></div>
        `
            : ""
        }

        <nav class="sidebar-nav" aria-label="${esc(tr("功能导航", "Navigation"))}">
          ${navItems
            .map(
              (item) => `
            <button class="nav-item ${route === item.id ? "active" : ""}" type="button" data-action="navigate" data-route="${item.id}" ${route === item.id ? 'aria-current="page"' : ""}>
              <span class="nav-item-main">
                ${item.icon}
                <span>${esc(item.label)}</span>
              </span>
              ${item.badge !== undefined ? `<span class="nav-count ${item.warn ? "warn" : ""}">${item.badge}</span>` : ""}
            </button>
          `,
            )
            .join("")}
        </nav>
      </div>

      <div class="sidebar-footer">
        <div class="sidebar-footer-title">${esc(tr("成员", "Members"))}</div>
        <div class="member-list">
          ${footerAgents.map(renderMemberRow).join("")}
        </div>
      </div>
    </aside>
  `;
}
