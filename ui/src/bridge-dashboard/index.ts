/** 双向 AI 编程协作工作台主入口（ChatGPT 风格克制中性工作台 · HTTP & MCP App 双传输） */

import { App } from "@modelcontextprotocol/ext-apps";
import { extractStructuredPayload } from "../shared.js";
import { bridgeApi, IS_HTTP, setMcpApp } from "./api.js";
import { agentDisplay, esc } from "./components/common.js";
import { applyDocumentLang, toggleLang, tr } from "./i18n.js";
import { renderActivityPanel, renderActivityPanelInner } from "./components/activity/activity-panel.js";
import {
  renderConfirmLeaderDialog,
  renderCustomAgentDialog,
  renderDelegateDialog,
  renderDeleteRoomDialog,
  renderModelConfigDialog,
  renderNewRoomDialog,
  renderRenameRoomDialog,
  renderReworkDialog,
} from "./components/dialogs.js";
import { renderTaskDetailDrawer, renderWorkspaceDetailDrawer } from "./components/drawers.js";
import { renderSidebar } from "./layout/sidebar.js";
import { renderTopbar } from "./layout/topbar.js";
import { renderApprovalsAuditPage } from "./pages/approvals.js";
import { renderChangesPage } from "./pages/changes.js";
import { renderChatFeedInner, renderChatPage, renderMentionPopover } from "./pages/chat.js";
import { renderOverviewPage } from "./pages/overview.js";
import { renderSettingsPage } from "./pages/settings.js";
import { renderTasksPage } from "./pages/tasks.js";
import { renderWorkspacesPage } from "./pages/workspaces.js";
import { APP_STYLES } from "./styles.js";
import type {
  AgentName,
  AuditCategory,
  AuditEventItem,
  BridgeDiffPayload,
  BridgeStatusPayload,
  BridgeTaskItem,
  ChatHandoffItem,
  ChatMemberItem,
  ChatMessageItem,
  ChatRoomItem,
  ContextMode,
  CustomAgentItem,
  DualQuotaPayload,
  RoomContextPayload,
  RouteId,
} from "./types.js";

type ActiveDialog =
  | { kind: "confirm-leader"; targetLeader: AgentName }
  | { kind: "model-config"; agentId: AgentName }
  | { kind: "delegate" }
  | { kind: "rework"; taskId: string }
  | { kind: "custom-agent"; editing: CustomAgentItem | null }
  | { kind: "new-room" }
  | { kind: "rename-room"; roomId: string; currentTitle: string }
  | { kind: "delete-room"; roomId: string; roomTitle: string }
  | null;

type ActiveDrawer =
  | { kind: "task"; taskId: string; data: BridgeTaskItem | null; loading: boolean }
  | { kind: "workspace"; workspaceId: string }
  | null;

function loadSavedRoomId(): string | null {
  try {
    return window.localStorage.getItem("crew_last_room_id") || null;
  } catch {
    return null;
  }
}

function saveLastRoomId(roomId: string | null): void {
  try {
    if (roomId) window.localStorage.setItem("crew_last_room_id", roomId);
  } catch {
    // ignore storage errors
  }
}

const state: {
  route: RouteId;
  mobileNavOpen: boolean;
  activityOpen: boolean;
  status: BridgeStatusPayload | null;
  quotas: DualQuotaPayload | null;
  quotasLoading: boolean;
  history: BridgeTaskItem[];
  auditEvents: AuditEventItem[];
  refreshing: boolean;
  lastSyncedAt: Date | null;
  globalError: string | null;

  // Git 变更审查页状态
  diffTaskId: string | null;
  diffData: BridgeDiffPayload | null;
  diffLoading: boolean;
  diffSelectedFile: string | null;
  diffViewMode: "unified" | "split";

  // 审批与审计页状态
  approvalSubtab: "approvals" | "audit";
  auditFilter: AuditCategory;
  expandedAuditIds: Set<string>;

  // 协作群聊与自定义 API 成员状态
  customAgents: CustomAgentItem[];
  chatRooms: ChatRoomItem[];
  activeRoomId: string | null;
  chatMessages: ChatMessageItem[];
  chatHandoffs: ChatHandoffItem[];
  chatMembers: ChatMemberItem[];
  chatDraft: string;
  chatSending: boolean;
  mentionQuery: string | null;
  mentionActiveIdx: number;

  // Context Inspector 状态
  roomContext: RoomContextPayload | null;
  contextInspectorOpen: boolean;
  contextAgentId: string | null;
  contextCompactConfirm: boolean;
  contextCompacting: boolean;

  // 弹窗与抽屉
  dialog: ActiveDialog;
  dialogSubmitting: boolean;
  dialogError: string | null;
  drawer: ActiveDrawer;

  toast: { message: string; isError: boolean } | null;
} = {
  route: IS_HTTP ? "chat" : "overview",
  mobileNavOpen: false,
  activityOpen: typeof window !== "undefined" ? window.innerWidth >= 1400 : true,
  status: null,
  quotas: null,
  quotasLoading: true,
  history: [],
  auditEvents: [],
  refreshing: false,
  lastSyncedAt: null,
  globalError: null,

  diffTaskId: null,
  diffData: null,
  diffLoading: false,
  diffSelectedFile: null,
  diffViewMode: "unified",

  approvalSubtab: "approvals",
  auditFilter: "all",
  expandedAuditIds: new Set<string>(),

  customAgents: [],
  chatRooms: [],
  activeRoomId: loadSavedRoomId(),
  chatMessages: [],
  chatHandoffs: [],
  chatMembers: [],
  chatDraft: "",
  chatSending: false,
  mentionQuery: null,
  mentionActiveIdx: 0,

  roomContext: null,
  contextInspectorOpen: true,
  contextAgentId: null,
  contextCompactConfirm: false,
  contextCompacting: false,

  dialog: null,
  dialogSubmitting: false,
  dialogError: null,
  drawer: null,

  toast: null,
};

let toastTimer: number | null = null;

function showToast(message: string, isError = false): void {
  state.toast = { message, isError };
  render();
  if (toastTimer !== null) window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => {
    state.toast = null;
    render();
  }, 2800);
}

function formatSyncTime(d: Date | null): string {
  if (!d) return tr("尚未同步", "Not synced yet");
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

function renderActivePage(): string {
  switch (state.route) {
    case "overview":
      return renderOverviewPage({
        status: state.status,
        quotas: state.quotas,
        quotasLoading: state.quotasLoading,
        history: state.history,
      });
    case "chat": {
      const activeRoom = state.chatRooms.find((r) => r.room_id === state.activeRoomId) || state.chatRooms[0] || null;
      return renderChatPage({
        status: state.status,
        rooms: state.chatRooms,
        activeRoom,
        messages: state.chatMessages,
        handoffs: state.chatHandoffs,
        members: state.chatMembers,
        draft: state.chatDraft,
        sending: state.chatSending,
        mentionQuery: state.mentionQuery,
        mentionActiveIdx: state.mentionActiveIdx,
        isHttp: IS_HTTP,
      });
    }
    case "workspaces":
      return renderWorkspacesPage({ status: state.status, history: state.history });
    case "tasks":
      return renderTasksPage({ status: state.status, history: state.history });
    case "changes":
      return renderChangesPage({
        history: state.history,
        selectedTaskId: state.diffTaskId,
        diff: state.diffData,
        diffLoading: state.diffLoading,
        selectedFile: state.diffSelectedFile,
        viewMode: state.diffViewMode,
      });
    case "approvals":
      return renderApprovalsAuditPage({
        subtab: state.approvalSubtab,
        approvals: state.status?.pending_approvals || [],
        auditEvents: state.auditEvents,
        auditFilter: state.auditFilter,
        expandedEventIds: state.expandedAuditIds,
      });
    case "settings":
      return renderSettingsPage({
        status: state.status,
        quotas: state.quotas,
        customAgents: state.customAgents,
        isHttp: IS_HTTP,
      });
    default:
      return "";
  }
}

function renderOverlays(): string {
  let html = "";
  if (state.drawer) {
    if (state.drawer.kind === "task") {
      html += renderTaskDetailDrawer({
        taskId: state.drawer.taskId,
        task: state.drawer.data,
        loading: state.drawer.loading,
      });
    } else if (state.drawer.kind === "workspace") {
      const ws = state.status?.workspaces.find((w) => w.workspace_id === state.drawer?.workspaceId);
      if (ws) {
        html += renderWorkspaceDetailDrawer({ workspace: ws, recentTasks: state.history });
      }
    }
  }
  if (state.dialog) {
    if (state.dialog.kind === "confirm-leader") {
      html += renderConfirmLeaderDialog({
        targetLeader: state.dialog.targetLeader,
        submitting: state.dialogSubmitting,
        error: state.dialogError,
      });
    } else if (state.dialog.kind === "model-config") {
      html += renderModelConfigDialog({
        agentId: state.dialog.agentId,
        quotas: state.quotas,
        submitting: state.dialogSubmitting,
        error: state.dialogError,
      });
    } else if (state.dialog.kind === "delegate") {
      html += renderDelegateDialog({
        status: state.status,
        submitting: state.dialogSubmitting,
        error: state.dialogError,
      });
    } else if (state.dialog.kind === "rework") {
      html += renderReworkDialog({
        taskId: state.dialog.taskId,
        submitting: state.dialogSubmitting,
        error: state.dialogError,
      });
    } else if (state.dialog.kind === "custom-agent") {
      html += renderCustomAgentDialog({
        editing: state.dialog.editing,
        submitting: state.dialogSubmitting,
        error: state.dialogError,
      });
    } else if (state.dialog.kind === "new-room") {
      html += renderNewRoomDialog({
        status: state.status,
        submitting: state.dialogSubmitting,
        error: state.dialogError,
      });
    } else if (state.dialog.kind === "rename-room") {
      html += renderRenameRoomDialog({
        roomId: state.dialog.roomId,
        currentTitle: state.dialog.currentTitle,
        submitting: state.dialogSubmitting,
        error: state.dialogError,
      });
    } else if (state.dialog.kind === "delete-room") {
      html += renderDeleteRoomDialog({
        roomId: state.dialog.roomId,
        roomTitle: state.dialog.roomTitle,
        submitting: state.dialogSubmitting,
        error: state.dialogError,
      });
    }
  }
  if (state.toast) {
    html += `<div class="toast ${state.toast.isError ? "err" : ""}">${esc(state.toast.message)}</div>`;
  }
  return html;
}

function render(): void {
  const root = document.getElementById("app");
  if (!root) return;

  // Preserve scroll & composer cursor/draft across full re-renders (e.g., EN/中文 toggle!)
  const prevScrollEl = document.getElementById("chat-scroll-host");
  const prevScrollTop = prevScrollEl ? prevScrollEl.scrollTop : null;
  const prevTa = document.getElementById("chat-composer-input") as HTMLTextAreaElement | null;
  const wasComposerFocused = prevTa !== null && document.activeElement === prevTa;
  const prevSelStart = prevTa ? prevTa.selectionStart : null;
  const prevSelEnd = prevTa ? prevTa.selectionEnd : null;
  if (prevTa) {
    state.chatDraft = prevTa.value;
  }

  const runningChatCount = state.chatMessages.filter(
    (m) => m.sender_type === "agent" && (m.status === "queued" || m.status === "running" || m.status === "waiting_approval"),
  ).length;
  const pendingHandoffsCount = state.chatHandoffs.filter((h) => h.status === "pending").length;
  const activityBadgeCount =
    runningChatCount +
    (state.status?.active_tasks || []).length +
    (state.status?.pending_approvals || []).length +
    pendingHandoffsCount;

  const isChatRoute = state.route === "chat" && IS_HTTP;

  root.innerHTML = `
    <div class="app-shell">
      ${renderSidebar({
        route: state.route,
        mobileOpen: state.mobileNavOpen,
        agents: state.status?.agents || [],
        rooms: state.chatRooms,
        activeRoomId: state.activeRoomId,
        pendingApprovalsCount: (state.status?.pending_approvals || []).length,
        runningTasksCount: (state.status?.active_tasks || []).length,
        runningChatCount,
        isHttp: IS_HTTP,
      })}
      <div class="main-col">
        ${renderTopbar({
          route: state.route,
          refreshing: state.refreshing,
          lastSyncedLabel: formatSyncTime(state.lastSyncedAt),
          showActivityToggle: isChatRoute,
          activityOpen: state.activityOpen,
          activityCount: activityBadgeCount,
        })}
        ${
          isChatRoute
            ? `
          <div class="crew-workspace-body">
            <main class="crew-chat-main">
              ${
                state.globalError
                  ? `<div style="padding:12px 24px 0;"><div class="error-banner"><span>${esc(tr("数据加载异常：", "Failed to load data: "))}${esc(state.globalError)}</span><button class="btn btn-sm" type="button" data-action="refresh-global">${esc(tr("重试", "Retry"))}</button></div></div>`
                  : ""
              }
              ${renderActivePage()}
            </main>
            ${renderActivityPanel({
              open: state.activityOpen,
              status: state.status,
              messages: state.chatMessages,
              handoffs: state.chatHandoffs,
              members: state.chatMembers,
              history: state.history,
              auditEvents: state.auditEvents,
              roomContext: state.roomContext,
              contextInspectorOpen: state.contextInspectorOpen,
              contextAgentId: state.contextAgentId,
              contextCompactConfirm: state.contextCompactConfirm,
              contextCompacting: state.contextCompacting,
            })}
          </div>
        `
            : `
          <main class="main-scroll">
            <div class="main-inner">
              ${
                state.globalError
                  ? `<div class="error-banner"><span>${esc(tr("数据加载异常：", "Failed to load data: "))}${esc(state.globalError)}</span><button class="btn btn-sm" type="button" data-action="refresh-global">${esc(tr("重试", "Retry"))}</button></div>`
                  : ""
              }
              ${renderActivePage()}
            </div>
          </main>
        `
        }
      </div>
    </div>
    ${renderOverlays()}
  `;

  if (prevScrollTop !== null) {
    const nextScrollEl = document.getElementById("chat-scroll-host");
    if (nextScrollEl) nextScrollEl.scrollTop = prevScrollTop;
  }
  if (wasComposerFocused) {
    const nextTa = document.getElementById("chat-composer-input") as HTMLTextAreaElement | null;
    if (nextTa) {
      nextTa.focus();
      if (prevSelStart !== null && prevSelEnd !== null) {
        nextTa.setSelectionRange(prevSelStart, prevSelEnd);
      }
    }
  }
}

async function loadCoreData(refreshAgents = false): Promise<void> {
  state.refreshing = true;
  if (state.route !== "chat" || !document.getElementById("chat-composer-input")) {
    render();
  }
  try {
    state.globalError = null;
    const [status, tasksRes, auditRes, customRes] = await Promise.all([
      bridgeApi.getStatus(refreshAgents),
      bridgeApi.getTaskHistory(50),
      bridgeApi.getAuditLog(80),
      IS_HTTP ? bridgeApi.listCustomAgents().catch(() => ({ count: 0, agents: [] })) : Promise.resolve({ count: 0, agents: [] }),
    ]);
    state.status = status;
    state.history = tasksRes.tasks || [];
    state.auditEvents = auditRes.events || [];
    state.customAgents = customRes.agents || [];
    state.lastSyncedAt = new Date();
  } catch (err) {
    state.globalError = err instanceof Error ? err.message : String(err);
  } finally {
    state.refreshing = false;
    // Avoid disrupting composer typing while user is in Group Chat
    const focused = document.activeElement?.id === "chat-composer-input";
    if (!(state.route === "chat" && focused)) {
      render();
    }
  }
}

async function loadChatRoomsAndMessages(patchFeedOnly = false): Promise<void> {
  if (!IS_HTTP) return;
  try {
    const roomsRes = await bridgeApi.listChatRooms();
    state.chatRooms = roomsRes.rooms || [];
    state.chatMembers = roomsRes.members || [];
    if (!state.activeRoomId || !state.chatRooms.some((r) => r.room_id === state.activeRoomId)) {
      state.activeRoomId = state.chatRooms[0]?.room_id || null;
    }
    saveLastRoomId(state.activeRoomId);
    if (state.activeRoomId) {
      const [msgRes, ctxRes] = await Promise.all([
        bridgeApi.getChatMessages(state.activeRoomId, 80),
        bridgeApi.getRoomContext(state.activeRoomId, state.contextAgentId).catch(() => null),
      ]);
      state.chatMessages = msgRes.messages || [];
      state.chatHandoffs = msgRes.handoffs || [];
      if (msgRes.members) state.chatMembers = msgRes.members;
      if (ctxRes) state.roomContext = ctxRes;
      const idx = state.chatRooms.findIndex((r) => r.room_id === msgRes.room.room_id);
      if (idx >= 0) state.chatRooms[idx] = { ...state.chatRooms[idx], ...msgRes.room };
    } else {
      state.roomContext = null;
    }
    if (patchFeedOnly && state.route === "chat") {
      const host = document.getElementById("chat-feed-host");
      if (host) {
        host.innerHTML = renderChatFeedInner({
          messages: state.chatMessages,
          handoffs: state.chatHandoffs,
          members: state.chatMembers,
        });
      }
      const actHost = document.getElementById("activity-panel-host");
      if (actHost) {
        actHost.innerHTML = renderActivityPanelInner({
          status: state.status,
          messages: state.chatMessages,
          handoffs: state.chatHandoffs,
          members: state.chatMembers,
          history: state.history,
          auditEvents: state.auditEvents,
          roomContext: state.roomContext,
          contextInspectorOpen: state.contextInspectorOpen,
          contextAgentId: state.contextAgentId,
          contextCompactConfirm: state.contextCompactConfirm,
          contextCompacting: state.contextCompacting,
        });
      }
      if (host) return;
    }
    render();
  } catch (err) {
    if (!patchFeedOnly) {
      showToast(`${tr("加载群聊失败：", "Failed to load group chat: ")}${err instanceof Error ? err.message : String(err)}`, true);
    }
  }
}

function activeChatRoom(): ChatRoomItem | null {
  return state.chatRooms.find((r) => r.room_id === state.activeRoomId) || state.chatRooms[0] || null;
}

function patchMentionPopover(): void {
  const host = document.getElementById("mention-popover-host");
  if (!host) return;
  const room = activeChatRoom();
  host.innerHTML = renderMentionPopover({
    members: state.chatMembers,
    query: state.mentionQuery,
    activeIndex: state.mentionActiveIdx,
    mode: room?.default_mode || "read-only",
  });
}

function insertMentionIntoComposer(handle: string, replacePartial = false): void {
  const ta = document.getElementById("chat-composer-input") as HTMLTextAreaElement | null;
  if (!ta) {
    state.chatDraft = `${state.chatDraft}${state.chatDraft && !state.chatDraft.endsWith(" ") ? " " : ""}@${handle} `;
    render();
    return;
  }
  const val = ta.value;
  const pos = ta.selectionStart ?? val.length;
  let nextVal = "";
  let nextPos = pos;
  if (replacePartial) {
    const before = val.slice(0, pos);
    const after = val.slice(pos);
    const replaced = before.replace(/@[A-Za-z0-9_-]*$/, `@${handle} `);
    nextVal = replaced + after;
    nextPos = replaced.length;
  } else {
    const before = val.slice(0, pos);
    const after = val.slice(pos);
    const prefix = before && !/\s$/.test(before) ? " " : "";
    const insertion = `${prefix}@${handle} `;
    nextVal = before + insertion + after;
    nextPos = before.length + insertion.length;
  }
  ta.value = nextVal;
  state.chatDraft = nextVal;
  state.mentionQuery = null;
  state.mentionActiveIdx = 0;
  patchMentionPopover();
  const sendBtn = document.getElementById("chat-send-btn") as HTMLButtonElement | null;
  if (sendBtn) sendBtn.disabled = nextVal.trim().length === 0 || state.chatSending;
  ta.focus();
  ta.setSelectionRange(nextPos, nextPos);
}

async function submitChatMessage(): Promise<void> {
  if (!IS_HTTP || state.chatSending) return;
  const room = activeChatRoom();
  if (!room) return;
  const ta = document.getElementById("chat-composer-input") as HTMLTextAreaElement | null;
  const content = (ta ? ta.value : state.chatDraft).trim();
  if (!content) return;

  state.chatSending = true;
  state.mentionQuery = null;
  render();
  try {
    const res = await bridgeApi.sendChatMessage(room.room_id, {
      content,
      mode: room.default_mode,
      workspace_path: room.workspace_path || "",
    });
    state.chatDraft = "";
    const taNow = document.getElementById("chat-composer-input") as HTMLTextAreaElement | null;
    if (taNow) taNow.value = "";
    const slashCmd = typeof res.slash_command === "string" ? res.slash_command : null;
    if (slashCmd) {
      if (res.context) state.roomContext = res.context as RoomContextPayload;
      if (slashCmd === "context") {
        state.activityOpen = true;
        state.contextInspectorOpen = true;
        showToast(tr("已打开上下文检查器 (Context Inspector)", "Opened Context Inspector"));
      } else if (slashCmd === "context_mode") {
        const nextMode = String(res.context_mode || "balanced");
        showToast(tr(`已切换上下文模式为 ${nextMode}`, `Context mode switched to ${nextMode}`));
        await loadChatRoomsAndMessages(false);
      } else if (slashCmd === "compact") {
        const comp = (res.compaction || {}) as { compacted?: boolean; summary?: { version?: number }; reason?: string };
        state.activityOpen = true;
        state.contextInspectorOpen = true;
        if (comp.compacted) {
          showToast(tr(`已生成摘要 v${comp.summary?.version ?? 1}（未删除任何原始消息）`, `Generated Room Summary v${comp.summary?.version ?? 1} (raw history preserved)`));
        } else {
          showToast(tr(`当前无需压缩：${comp.reason || "暂无可压缩消息"}`, `No compaction needed: ${comp.reason || "no messages"}`));
        }
        await loadChatRoomsAndMessages(false);
      }
    } else {
      await loadChatRoomsAndMessages(false);
    }
    const taAfter = document.getElementById("chat-composer-input") as HTMLTextAreaElement | null;
    if (taAfter) taAfter.focus();
  } catch (err) {
    showToast(`${tr("发送失败：", "Send failed: ")}${err instanceof Error ? err.message : String(err)}`, true);
  } finally {
    state.chatSending = false;
    render();
  }
}

async function loadQuotas(force = false): Promise<void> {
  state.quotasLoading = true;
  render();
  try {
    state.quotas = await bridgeApi.getQuotas(force);
  } catch (err) {
    // 部分数据失败时不清空页面，仅提示错误
    if (force) showToast(`${tr("刷新额度失败：", "Failed to refresh quotas: ")}${err instanceof Error ? err.message : String(err)}`, true);
  } finally {
    state.quotasLoading = false;
    render();
  }
}

async function loadDiffForTask(taskId: string): Promise<void> {
  state.diffTaskId = taskId;
  state.diffSelectedFile = null;
  state.diffLoading = true;
  render();
  try {
    state.diffData = await bridgeApi.getTaskDiff(taskId);
  } catch (err) {
    state.diffData = null;
    showToast(`${tr("加载 Git 差异失败：", "Failed to load Git diff: ")}${err instanceof Error ? err.message : String(err)}`, true);
  } finally {
    state.diffLoading = false;
    render();
  }
}

async function openTaskDrawer(taskId: string): Promise<void> {
  const existing = state.history.find((t) => t.task_id === taskId) || state.status?.active_tasks.find((t) => t.task_id === taskId) || null;
  state.drawer = { kind: "task", taskId, data: existing, loading: true };
  render();
  try {
    const full = await bridgeApi.getTaskResult(taskId);
    if (state.drawer?.kind === "task" && state.drawer.taskId === taskId) {
      state.drawer = { kind: "task", taskId, data: full, loading: false };
      render();
    }
  } catch (err) {
    if (state.drawer?.kind === "task" && state.drawer.taskId === taskId) {
      state.drawer.loading = false;
      render();
    }
    showToast(`${tr("读取任务详情失败：", "Failed to load task details: ")}${err instanceof Error ? err.message : String(err)}`, true);
  }
}

function navigate(route: RouteId): void {
  state.route = route;
  state.mobileNavOpen = false;
  if (route === "chat") {
    void loadChatRoomsAndMessages(false);
  } else if (route === "changes" && !state.diffTaskId && state.history.length > 0) {
    const withFiles = state.history.find((t) => (t.changed_files_count ?? 0) > 0) || state.history[0];
    if (withFiles) void loadDiffForTask(withFiles.task_id);
  }
  render();
}

async function copyToClipboard(text: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(text);
    showToast(tr("已复制到剪贴板", "Copied to clipboard"));
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    ta.remove();
    showToast(tr("已复制到剪贴板", "Copied to clipboard"));
  }
}

async function mount(): Promise<void> {
  applyDocumentLang();
  const styleEl = document.createElement("style");
  styleEl.textContent = APP_STYLES;
  document.head.appendChild(styleEl);

  const root = document.getElementById("app");
  if (!root) return;

  window.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") {
      if (state.dialog && !state.dialogSubmitting) {
        state.dialog = null;
        state.dialogError = null;
        render();
      } else if (state.drawer) {
        state.drawer = null;
        render();
      } else if (state.mobileNavOpen) {
        state.mobileNavOpen = false;
        render();
      }
    }
  });

  root.addEventListener("click", async (ev) => {
    const rawTarget = ev.target as HTMLElement | null;
    if (!rawTarget) return;

    // Clicking backdrop closes dialog/drawer, while clicks inside dialog/drawer NEVER bubble to backdrop
    if (rawTarget.dataset.backdrop === "dialog") {
      if (!state.dialogSubmitting) {
        state.dialog = null;
        state.dialogError = null;
        render();
      }
      return;
    }
    if (rawTarget.dataset.backdrop === "drawer") {
      state.drawer = null;
      render();
      return;
    }

    const btn = rawTarget.closest("[data-action]") as HTMLElement | null;
    if (!btn) return;
    const action = btn.dataset.action;

    if (action === "close-dialog") {
      if (!state.dialogSubmitting) {
        state.dialog = null;
        state.dialogError = null;
        render();
      }
    } else if (action === "close-drawer") {
      state.drawer = null;
      render();
    } else if (action === "navigate") {
      navigate((btn.dataset.route as RouteId) || "overview");
    } else if (action === "toggle-lang") {
      toggleLang();
      render();
    } else if (action === "toggle-mobile-nav") {
      state.mobileNavOpen = !state.mobileNavOpen;
      render();
    } else if (action === "close-mobile-nav") {
      state.mobileNavOpen = false;
      render();
    } else if (action === "refresh-global") {
      await Promise.all([loadCoreData(false), loadQuotas(true)]);
      showToast(tr("状态与额度已刷新", "Status & quotas refreshed"));
    } else if (action === "check-env") {
      await loadCoreData(true);
      showToast(tr("运行环境检查完成", "Environment check complete"));
    } else if (action === "copy-text") {
      await copyToClipboard(btn.dataset.copy || "");
    } else if (action === "confirm-leader") {
      const targetLeader = btn.dataset.leader as AgentName;
      state.dialog = { kind: "confirm-leader", targetLeader };
      state.dialogError = null;
      render();
    } else if (action === "submit-leader") {
      if (state.dialogSubmitting) return;
      const leader = btn.dataset.leader as AgentName;
      state.dialogSubmitting = true;
      state.dialogError = null;
      render();
      try {
        await bridgeApi.selectLeader(leader);
        state.dialog = null;
        await loadCoreData(false);
        showToast(tr(`已切换主控为 ${agentDisplay(leader)}`, `Leader switched to ${agentDisplay(leader)}`));
      } catch (err) {
        state.dialogError = err instanceof Error ? err.message : String(err);
      } finally {
        state.dialogSubmitting = false;
        render();
      }
    } else if (action === "open-model-dialog") {
      const agentId = btn.dataset.agent as AgentName;
      state.dialog = { kind: "model-config", agentId };
      state.dialogError = null;
      render();
    } else if (action === "open-delegate-dialog") {
      state.dialog = { kind: "delegate" };
      state.dialogError = null;
      state.mobileNavOpen = false;
      render();
    } else if (action === "open-rework-dialog") {
      const taskId = btn.dataset.taskId || "";
      state.drawer = null;
      state.dialog = { kind: "rework", taskId };
      state.dialogError = null;
      render();
    } else if (action === "open-task-drawer") {
      await openTaskDrawer(btn.dataset.taskId || "");
    } else if (action === "open-workspace-drawer") {
      state.drawer = { kind: "workspace", workspaceId: btn.dataset.wsId || "" };
      render();
    } else if (action === "open-task-diff") {
      const taskId = btn.dataset.taskId || "";
      state.drawer = null;
      state.route = "changes";
      await loadDiffForTask(taskId);
    } else if (action === "select-diff-file") {
      state.diffSelectedFile = btn.dataset.file || null;
      render();
    } else if (action === "set-diff-mode") {
      state.diffViewMode = btn.dataset.mode === "split" ? "split" : "unified";
      render();
    } else if (action === "set-approval-tab") {
      state.approvalSubtab = btn.dataset.subtab === "audit" ? "audit" : "approvals";
      render();
    } else if (action === "set-audit-filter") {
      state.auditFilter = (btn.dataset.filter as AuditCategory) || "all";
      render();
    } else if (action === "toggle-audit-json") {
      const id = btn.dataset.eventId || "";
      if (state.expandedAuditIds.has(id)) state.expandedAuditIds.delete(id);
      else state.expandedAuditIds.add(id);
      render();
    } else if (action === "cancel-task") {
      const taskId = btn.dataset.taskId || "";
      try {
        await bridgeApi.cancelTask(taskId);
        state.drawer = null;
        await loadCoreData(false);
        showToast(tr(`已取消任务 ${taskId}`, `Task ${taskId} cancelled`));
      } catch (err) {
        showToast(`${tr("取消任务失败：", "Failed to cancel task: ")}${err instanceof Error ? err.message : String(err)}`, true);
      }
    } else if (action === "respond-approval") {
      const approvalId = btn.dataset.approvalId || "";
      const decision = btn.dataset.decision as "approve" | "reject" | "cancel";
      try {
        await bridgeApi.respondApproval(approvalId, decision);
        await loadCoreData(false);
        showToast(
          decision === "approve"
            ? tr("已批准该操作", "Operation approved")
            : decision === "reject"
              ? tr("已拒绝该操作", "Operation rejected")
              : tr("已中止本轮任务", "Task aborted"),
        );
      } catch (err) {
        showToast(`${tr("审批操作失败：", "Approval action failed: ")}${err instanceof Error ? err.message : String(err)}`, true);
      }
    } else if (action === "open-custom-agent-dialog") {
      state.dialog = { kind: "custom-agent", editing: null };
      state.dialogError = null;
      render();
    } else if (action === "edit-custom-agent") {
      const aid = btn.dataset.agentId || "";
      const found = state.customAgents.find((a) => a.agent_id === aid) || null;
      state.dialog = { kind: "custom-agent", editing: found };
      state.dialogError = null;
      render();
    } else if (action === "delete-custom-agent") {
      const aid = btn.dataset.agentId || "";
      try {
        await bridgeApi.deleteCustomAgent(aid);
        await Promise.all([loadCoreData(false), loadChatRoomsAndMessages(false)]);
        showToast(tr("已删除自定义 API 成员", "Custom API model deleted"));
      } catch (err) {
        showToast(`${tr("删除失败：", "Delete failed: ")}${err instanceof Error ? err.message : String(err)}`, true);
      }
    } else if (action === "test-custom-agent") {
      const aid = btn.dataset.agentId || "";
      showToast(tr("正在测试连接…", "Testing connection…"));
      try {
        const res = await bridgeApi.testCustomAgent(aid);
        if (res.ok) {
          showToast(tr(`连接成功 (${res.latency_ms ?? 0}ms · ${res.model || ""})`, `Connected (${res.latency_ms ?? 0}ms · ${res.model || ""})`));
        } else {
          showToast(`${tr("连接失败：", "Connection failed: ")}${res.error || "error"}`, true);
        }
      } catch (err) {
        showToast(`${tr("测试失败：", "Test failed: ")}${err instanceof Error ? err.message : String(err)}`, true);
      }
    } else if (action === "open-new-room-dialog") {
      state.dialog = { kind: "new-room" };
      state.dialogError = null;
      render();
    } else if (action === "open-chat-room") {
      const rid = btn.dataset.roomId || "";
      if (rid) {
        state.activeRoomId = rid;
        saveLastRoomId(rid);
        state.route = "chat";
        state.mobileNavOpen = false;
        await loadChatRoomsAndMessages(false);
      }
    } else if (action === "toggle-room-favorite") {
      const rid = btn.dataset.roomId || "";
      const nextFav = btn.dataset.favorite !== "1";
      if (rid) {
        try {
          await bridgeApi.updateChatRoom(rid, { favorite: nextFav });
          await loadChatRoomsAndMessages(false);
        } catch (err) {
          showToast(`${tr("操作失败：", "Action failed: ")}${err instanceof Error ? err.message : String(err)}`, true);
        }
      }
    } else if (action === "open-rename-room-dialog") {
      const rid = btn.dataset.roomId || "";
      const found = state.chatRooms.find((r) => r.room_id === rid);
      if (found) {
        state.dialog = { kind: "rename-room", roomId: found.room_id, currentTitle: found.title };
        state.dialogError = null;
        render();
      }
    } else if (action === "open-delete-room-dialog") {
      const rid = btn.dataset.roomId || "";
      const found = state.chatRooms.find((r) => r.room_id === rid);
      if (found) {
        state.dialog = { kind: "delete-room", roomId: found.room_id, roomTitle: found.title };
        state.dialogError = null;
        render();
      }
    } else if (action === "confirm-delete-room") {
      if (state.dialogSubmitting) return;
      const rid = btn.dataset.roomId || "";
      state.dialogSubmitting = true;
      state.dialogError = null;
      render();
      try {
        await bridgeApi.deleteChatRoom(rid);
        state.dialog = null;
        if (state.activeRoomId === rid) state.activeRoomId = null;
        await loadChatRoomsAndMessages(false);
        showToast(tr("群聊已删除", "Room deleted"));
      } catch (err) {
        state.dialogError = err instanceof Error ? err.message : String(err);
      } finally {
        state.dialogSubmitting = false;
        render();
      }
    } else if (action === "toggle-activity") {
      state.activityOpen = !state.activityOpen;
      render();
    } else if (action === "toggle-context-inspector") {
      state.contextInspectorOpen = !state.contextInspectorOpen;
      state.contextCompactConfirm = false;
      render();
    } else if (action === "set-context-mode") {
      const room = activeChatRoom();
      const mode = (btn.dataset.mode || "balanced") as ContextMode;
      if (room) {
        try {
          const res = await bridgeApi.setRoomContextMode(room.room_id, mode);
          state.roomContext = res.context;
          const idx = state.chatRooms.findIndex((r) => r.room_id === room.room_id);
          if (idx >= 0) state.chatRooms[idx] = { ...state.chatRooms[idx], ...res.room };
          render();
          showToast(tr(`已切换上下文模式：${mode}`, `Context mode: ${mode}`));
        } catch (err) {
          showToast(`${tr("切换上下文模式失败：", "Failed to switch context mode: ")}${err instanceof Error ? err.message : String(err)}`, true);
        }
      }
    } else if (action === "ask-compact-context") {
      state.contextCompactConfirm = true;
      render();
    } else if (action === "cancel-compact-context") {
      state.contextCompactConfirm = false;
      render();
    } else if (action === "confirm-compact-context") {
      const room = activeChatRoom();
      if (room && !state.contextCompacting) {
        state.contextCompacting = true;
        render();
        try {
          const res = (await bridgeApi.compactRoomContext(room.room_id, true)) as {
            compacted?: boolean;
            reason?: string;
            summary?: { version?: number };
          };
          state.contextCompactConfirm = false;
          state.roomContext = await bridgeApi.getRoomContext(room.room_id, state.contextAgentId);
          await loadCoreData(false);
          if (res.compacted) {
            showToast(tr(`已生成房间摘要 v${res.summary?.version ?? 1}（历史消息完整保留）`, `Room Summary v${res.summary?.version ?? 1} created (history preserved)`));
          } else {
            showToast(tr(`未执行压缩：${res.reason || "暂无消息"}`, `Skipped compaction: ${res.reason || "no messages"}`));
          }
        } catch (err) {
          showToast(`${tr("压缩失败：", "Compaction failed: ")}${err instanceof Error ? err.message : String(err)}`, true);
        } finally {
          state.contextCompacting = false;
          render();
        }
      }
    } else if (action === "trigger-mention-picker") {
      const ta = document.getElementById("chat-composer-input") as HTMLTextAreaElement | null;
      if (ta) {
        const val = ta.value;
        const pos = ta.selectionStart ?? val.length;
        const before = val.slice(0, pos);
        const after = val.slice(pos);
        const prefix = before && !/\s$/.test(before) ? " " : "";
        ta.value = `${before}${prefix}@${after}`;
        state.chatDraft = ta.value;
        const nextPos = before.length + prefix.length + 1;
        ta.focus();
        ta.setSelectionRange(nextPos, nextPos);
      }
      state.mentionQuery = "";
      state.mentionActiveIdx = 0;
      patchMentionPopover();
    } else if (action === "set-room-mode") {
      const room = activeChatRoom();
      const mode = btn.dataset.mode === "workspace-write" ? "workspace-write" : "read-only";
      if (room) {
        try {
          await bridgeApi.updateChatRoom(room.room_id, { default_mode: mode });
          await loadChatRoomsAndMessages(false);
        } catch (err) {
          showToast(`${tr("切换模式失败：", "Failed to switch mode: ")}${err instanceof Error ? err.message : String(err)}`, true);
        }
      }
    } else if (action === "insert-mention") {
      insertMentionIntoComposer(btn.dataset.handle || "", false);
    } else if (action === "pick-mention") {
      insertMentionIntoComposer(btn.dataset.handle || "", true);
    } else if (action === "send-chat") {
      await submitChatMessage();
    } else if (action === "cancel-chat-msg") {
      const mid = btn.dataset.messageId || "";
      try {
        await bridgeApi.cancelChatMessage(mid);
        await loadChatRoomsAndMessages(true);
        showToast(tr("已取消该成员回复", "Agent reply cancelled"));
      } catch (err) {
        showToast(`${tr("取消失败：", "Cancel failed: ")}${err instanceof Error ? err.message : String(err)}`, true);
      }
    } else if (action === "approve-handoff") {
      const hid = btn.dataset.handoffId || "";
      try {
        await bridgeApi.approveHandoff(hid);
        await loadChatRoomsAndMessages(false);
        showToast(tr("已批准接力并派发任务", "Handoff approved and dispatched"));
      } catch (err) {
        showToast(`${tr("接力失败：", "Handoff failed: ")}${err instanceof Error ? err.message : String(err)}`, true);
      }
    } else if (action === "dismiss-handoff") {
      const hid = btn.dataset.handoffId || "";
      try {
        await bridgeApi.dismissHandoff(hid);
        await loadChatRoomsAndMessages(true);
        showToast(tr("已忽略该接力建议", "Handoff dismissed"));
      } catch (err) {
        showToast(`${tr("操作失败：", "Action failed: ")}${err instanceof Error ? err.message : String(err)}`, true);
      }
    }
  });

  root.addEventListener("input", (ev) => {
    const ta = ev.target as HTMLTextAreaElement | null;
    if (!ta || ta.id !== "chat-composer-input") return;
    state.chatDraft = ta.value;
    const sendBtn = document.getElementById("chat-send-btn") as HTMLButtonElement | null;
    if (sendBtn) sendBtn.disabled = ta.value.trim().length === 0 || state.chatSending;
    const before = ta.value.slice(0, ta.selectionStart ?? ta.value.length);
    const m = before.match(/(?:^|[\s(（])@([A-Za-z0-9_-]*)$/);
    state.mentionQuery = m ? m[1] : null;
    state.mentionActiveIdx = 0;
    patchMentionPopover();
  });

  root.addEventListener("keydown", (ev) => {
    const ta = ev.target as HTMLTextAreaElement | null;
    if (!ta || ta.id !== "chat-composer-input") return;
    if (ev.isComposing) return;

    if (state.mentionQuery !== null) {
      const opts = Array.from(root.querySelectorAll<HTMLButtonElement>("#mention-popover-host .mention-option"));
      if (opts.length > 0) {
        if (ev.key === "ArrowDown") {
          ev.preventDefault();
          state.mentionActiveIdx = (state.mentionActiveIdx + 1) % opts.length;
          patchMentionPopover();
          return;
        }
        if (ev.key === "ArrowUp") {
          ev.preventDefault();
          state.mentionActiveIdx = (state.mentionActiveIdx - 1 + opts.length) % opts.length;
          patchMentionPopover();
          return;
        }
        if (ev.key === "Enter" || ev.key === "Tab") {
          ev.preventDefault();
          const chosen = opts[Math.min(state.mentionActiveIdx, opts.length - 1)]?.dataset.handle;
          if (chosen) insertMentionIntoComposer(chosen, true);
          return;
        }
        if (ev.key === "Escape") {
          ev.preventDefault();
          state.mentionQuery = null;
          patchMentionPopover();
          return;
        }
      }
    }

    if (ev.key === "Enter" && !ev.shiftKey) {
      ev.preventDefault();
      void submitChatMessage();
    }
  });

  root.addEventListener("change", async (ev) => {
    const target = ev.target as HTMLElement | null;
    const selDiff = target?.closest("select[data-action='select-diff-task']") as HTMLSelectElement | null;
    if (selDiff && selDiff.value) {
      void loadDiffForTask(selDiff.value);
      return;
    }
    const selRoom = target?.closest("select[data-action='select-chat-room']") as HTMLSelectElement | null;
    if (selRoom && selRoom.value) {
      state.activeRoomId = selRoom.value;
      await loadChatRoomsAndMessages(false);
      return;
    }
    const selWs = target?.closest("select[data-action='change-room-workspace']") as HTMLSelectElement | null;
    if (selWs) {
      const room = activeChatRoom();
      if (room) {
        try {
          await bridgeApi.updateChatRoom(room.room_id, { workspace_path: selWs.value });
          await loadChatRoomsAndMessages(false);
        } catch (err) {
          showToast(`${tr("切换工作区失败：", "Failed to switch workspace: ")}${err instanceof Error ? err.message : String(err)}`, true);
        }
      }
      return;
    }
    const selCtxAgent = target?.closest("select[data-action='select-context-agent']") as HTMLSelectElement | null;
    if (selCtxAgent) {
      state.contextAgentId = selCtxAgent.value || null;
      render();
      return;
    }
  });

  root.addEventListener("submit", async (ev) => {
    const form = ev.target as HTMLFormElement | null;
    if (!form) return;
    ev.preventDefault();
    if (state.dialogSubmitting) return;

    if (form.id === "model-config-form") {
      const agentId = form.dataset.agent as AgentName;
      const fd = new FormData(form);
      const model = String(fd.get("model") || "");
      const effort = String(fd.get("effort") || "");
      state.dialogSubmitting = true;
      state.dialogError = null;
      render();
      try {
        await bridgeApi.setAgentModel(agentId, model, effort);
        if (state.quotas) {
          if (agentId === "antigravity" || agentId === "codex") {
            state.quotas[agentId].selected_model = model || null;
            state.quotas[agentId].selected_effort = effort || null;
          } else if (state.quotas.extra_agents?.[agentId]) {
            state.quotas.extra_agents[agentId].selected_model = model || null;
            state.quotas.extra_agents[agentId].selected_effort = effort || null;
          }
        }
        state.dialog = null;
        await loadCoreData(false);
        showToast(tr(`已保存 ${agentDisplay(agentId)} 模型配置`, `Saved ${agentDisplay(agentId)} model settings`));
      } catch (err) {
        state.dialogError = err instanceof Error ? err.message : String(err);
      } finally {
        state.dialogSubmitting = false;
        render();
      }
    } else if (form.id === "delegate-form") {
      const fd = new FormData(form);
      const target = String(fd.get("target") || "") as AgentName;
      const workspace = String(fd.get("workspace") || "");
      const mode = String(fd.get("mode") || "workspace-write") as "workspace-write" | "read-only";
      const prompt = String(fd.get("prompt") || "").trim();
      const test_command = String(fd.get("test_command") || "").trim();
      if (!prompt) {
        state.dialogError = tr("请输入任务目标说明。", "Please enter a task objective.");
        render();
        return;
      }
      state.dialogSubmitting = true;
      state.dialogError = null;
      render();
      try {
        const created = await bridgeApi.delegateTask({ target, workspace, prompt, mode, test_command });
        state.dialog = null;
        state.route = "tasks";
        await loadCoreData(false);
        showToast(tr(`已创建委派任务 ${created.task_id}`, `Delegated task ${created.task_id} created`));
      } catch (err) {
        state.dialogError = err instanceof Error ? err.message : String(err);
      } finally {
        state.dialogSubmitting = false;
        render();
      }
    } else if (form.id === "rework-form") {
      const taskId = form.dataset.taskId || "";
      const fd = new FormData(form);
      const failure_reason = String(fd.get("failure_reason") || "").trim();
      const acceptance_criteria = String(fd.get("acceptance_criteria") || "").trim();
      state.dialogSubmitting = true;
      state.dialogError = null;
      render();
      try {
        const res = await bridgeApi.requestRework({ task_id: taskId, failure_reason, acceptance_criteria });
        state.dialog = null;
        await loadCoreData(false);
        if (res.handoff_to_user) {
          showToast(res.message || tr("已达最大自动返工轮次，请人工介入", "Max auto-rework rounds reached; manual intervention required"), true);
        } else {
          state.route = "tasks";
          showToast(tr(`已发起返工任务 ${res.task_id}`, `Rework task ${res.task_id} started`));
        }
      } catch (err) {
        state.dialogError = err instanceof Error ? err.message : String(err);
      } finally {
        state.dialogSubmitting = false;
        render();
      }
    } else if (form.id === "custom-agent-form") {
      const fd = new FormData(form);
      const agent_id = form.dataset.agentId || undefined;
      state.dialogSubmitting = true;
      state.dialogError = null;
      render();
      try {
        await bridgeApi.upsertCustomAgent({
          agent_id,
          handle: String(fd.get("handle") || ""),
          display_name: String(fd.get("display_name") || ""),
          provider_type: String(fd.get("provider_type") || "openai_compatible"),
          base_url: String(fd.get("base_url") || ""),
          model: String(fd.get("model") || ""),
          api_key_env: String(fd.get("api_key_env") || ""),
          system_prompt: String(fd.get("system_prompt") || ""),
          enabled: true,
        });
        state.dialog = null;
        await Promise.all([loadCoreData(false), loadChatRoomsAndMessages(false)]);
        showToast(tr("已保存自定义 API 成员", "Custom API model saved"));
      } catch (err) {
        state.dialogError = err instanceof Error ? err.message : String(err);
      } finally {
        state.dialogSubmitting = false;
        render();
      }
    } else if (form.id === "new-room-form") {
      const fd = new FormData(form);
      state.dialogSubmitting = true;
      state.dialogError = null;
      render();
      try {
        const created = await bridgeApi.createChatRoom({
          title: String(fd.get("title") || ""),
          workspace_path: String(fd.get("workspace_path") || ""),
          default_mode: String(fd.get("default_mode") || "read-only"),
        });
        state.dialog = null;
        state.activeRoomId = created.room_id;
        state.route = "chat";
        await loadChatRoomsAndMessages(false);
        showToast(tr(`已创建群聊「${created.title}」`, `Created room "${created.title}"`));
      } catch (err) {
        state.dialogError = err instanceof Error ? err.message : String(err);
      } finally {
        state.dialogSubmitting = false;
        render();
      }
    } else if (form.id === "rename-room-form") {
      const rid = form.dataset.roomId || "";
      const fd = new FormData(form);
      const title = String(fd.get("title") || "").trim();
      if (!title) return;
      state.dialogSubmitting = true;
      state.dialogError = null;
      render();
      try {
        await bridgeApi.updateChatRoom(rid, { title });
        state.dialog = null;
        await loadChatRoomsAndMessages(false);
        showToast(tr("群聊已重命名", "Room renamed"));
      } catch (err) {
        state.dialogError = err instanceof Error ? err.message : String(err);
      } finally {
        state.dialogSubmitting = false;
        render();
      }
    }
  });

  render();

  if (IS_HTTP) {
    await Promise.all([loadCoreData(false), loadQuotas(false), loadChatRoomsAndMessages(false)]);
    window.setInterval(() => {
      if (!document.hidden && !state.dialog) void loadCoreData(false);
    }, 8000);
    window.setInterval(() => {
      if (!document.hidden) void loadQuotas(false);
    }, 60000);
    window.setInterval(() => {
      if (document.hidden || state.route !== "chat") return;
      const hasActive = state.chatMessages.some(
        (m) => m.sender_type === "agent" && (m.status === "queued" || m.status === "running" || m.status === "waiting_approval"),
      );
      if (hasActive) void loadChatRoomsAndMessages(true);
    }, 2500);
  } else {
    const app = new App({ name: "双向 AI 编程协作控制台", version: "2.2.0" });
    setMcpApp(app);
    app.ontoolresult = (result) => {
      const sc = extractStructuredPayload<BridgeStatusPayload>(result);
      if (sc && "agents" in sc) {
        state.status = sc;
        state.history = sc.recent_tasks || [];
        state.lastSyncedAt = new Date();
        render();
      }
    };
    await app.connect();
    await Promise.all([loadCoreData(false), loadQuotas(false)]);
    window.setInterval(() => {
      if (!document.hidden && !state.dialog) void loadCoreData(false);
    }, 8000);
  }
}

void mount();
