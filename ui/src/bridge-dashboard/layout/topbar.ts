/** Lightweight Topbar with subtle breadcrumb, last sync time, and unified refresh. */

import { esc } from "../components/common.js";
import { getLang, tr } from "../i18n.js";
import { ICONS } from "../icons.js";
import type { RouteId } from "../types.js";

function routeTitle(route: RouteId): string {
  switch (route) {
    case "overview":
      return tr("总览", "Overview");
    case "chat":
      return tr("协作群聊", "Group Chat");
    case "workspaces":
      return tr("工作区", "Workspaces");
    case "tasks":
      return tr("任务与执行", "Tasks & Runs");
    case "changes":
      return tr("Git 变更审查", "Git Changes");
    case "approvals":
      return tr("审批与审计", "Approvals & Audit");
    case "settings":
      return tr("设置", "Settings");
    default:
      return tr("总览", "Overview");
  }
}

export function renderTopbar(params: {
  route: RouteId;
  refreshing: boolean;
  lastSyncedLabel: string;
  showActivityToggle?: boolean;
  activityOpen?: boolean;
  activityCount?: number;
}): string {
  const {
    route,
    refreshing,
    lastSyncedLabel,
    showActivityToggle = false,
    activityOpen = false,
    activityCount = 0,
  } = params;
  const lang = getLang();
  return `
    <header class="topbar">
      <div class="topbar-left">
        <button class="menu-btn" type="button" data-action="toggle-mobile-nav" aria-label="${esc(tr("打开导航菜单", "Open navigation menu"))}">
          ${ICONS.menu}
        </button>
        <nav class="breadcrumb" aria-label="${esc(tr("当前位置", "Breadcrumb"))}">
          <span>Crew</span>
          <span aria-hidden="true">/</span>
          <span class="breadcrumb-current">${esc(routeTitle(route))}</span>
        </nav>
      </div>
      <div class="topbar-right">
        <span class="sync-meta num">${esc(tr("最近同步：", "Last synced: "))}${esc(lastSyncedLabel)}</span>
        <button class="btn btn-sm" type="button" data-action="toggle-lang" aria-label="${esc(tr("切换为英文界面", "Switch to Chinese UI"))}" title="${esc(tr("中英文切换", "Switch language"))}">
          <span>${lang === "zh" ? "EN" : "中文"}</span>
        </button>
        <button class="btn btn-sm" type="button" data-action="refresh-global" ${refreshing ? "disabled" : ""} aria-label="${esc(tr("刷新全局状态与额度", "Refresh status and quotas"))}">
          ${ICONS.refresh}
          <span>${esc(refreshing ? tr("刷新中…", "Refreshing…") : tr("刷新", "Refresh"))}</span>
        </button>
        ${
          showActivityToggle
            ? `<button class="btn btn-sm ${activityOpen ? "btn-active-subtle" : ""}" type="button" data-action="toggle-activity" aria-pressed="${activityOpen ? "true" : "false"}" title="${esc(tr("展开或收起 Activity 面板", "Toggle Activity panel"))}">
                ${ICONS.panelRight}
                <span>Activity</span>
                ${activityCount > 0 ? `<span class="nav-count warn" style="margin-left:2px;">${activityCount}</span>` : ""}
              </button>`
            : ""
        }
      </div>
    </header>
  `;
}
