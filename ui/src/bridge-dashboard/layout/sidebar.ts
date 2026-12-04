/** Left fixed Sidebar (desktop) / slide-over Drawer (narrow screen). */

import { esc } from "../components/common.js";
import { tr } from "../i18n.js";
import { ICONS } from "../icons.js";
import type { AgentHealthItem, RouteId } from "../types.js";

export function renderSidebar(params: {
  route: RouteId;
  mobileOpen: boolean;
  agents: AgentHealthItem[];
  pendingApprovalsCount: number;
  runningTasksCount: number;
}): string {
  const { route, mobileOpen, agents, pendingApprovalsCount, runningTasksCount } = params;
  const navItems: { id: RouteId; label: string; icon: string; badge?: number; warn?: boolean }[] = [
    { id: "overview", label: tr("总览", "Overview"), icon: ICONS.overview },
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

  const agy = agents.find((a) => a.agent_id === "antigravity");
  const cdx = agents.find((a) => a.agent_id === "codex");

  const renderAgentMini = (name: string, item: AgentHealthItem | undefined) => {
    const ok = item ? item.ok : false;
    const label = item ? (ok ? tr("在线", "Online") : tr("离线", "Offline")) : tr("检测中", "Checking");
    const dotCls = item ? (ok ? "dot-success" : "dot-danger") : "dot-muted";
    return `
      <div class="agent-mini-row">
        <span class="agent-mini-left">
          <span class="dot ${dotCls}"></span>
          <span>${esc(name)}</span>
        </span>
        <span class="muted" style="font-size:12px;">${esc(label)}</span>
      </div>
    `;
  };

  return `
    ${mobileOpen ? '<div class="sidebar-scrim" data-action="close-mobile-nav"></div>' : ""}
    <aside class="sidebar ${mobileOpen ? "open" : ""}" aria-label="${esc(tr("主导航", "Primary navigation"))}">
      <div class="sidebar-header">
        <button class="brand-btn" type="button" data-action="navigate" data-route="overview">
          <span class="brand-badge">${ICONS.logo}</span>
          <span>${esc(tr("双向 AI 协作", "MCP Bridge"))}</span>
        </button>
      </div>
      <div class="sidebar-cta">
        <button class="btn btn-primary" type="button" data-action="open-delegate-dialog">
          ${ICONS.plus}
          <span>${esc(tr("新建委派任务", "New Delegation"))}</span>
        </button>
      </div>
      <nav class="sidebar-nav">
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
      <div class="sidebar-footer">
        <div class="sidebar-footer-title">${esc(tr("运行环境状态", "Runtime Status"))}</div>
        ${renderAgentMini("Antigravity", agy)}
        ${renderAgentMini("Codex", cdx)}
      </div>
    </aside>
  `;
}
