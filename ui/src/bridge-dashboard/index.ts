/** 双向 AI 编程协作工作台主入口（ChatGPT 风格克制中性工作台 · HTTP & MCP App 双传输） */

import { App } from "@modelcontextprotocol/ext-apps";
import { extractStructuredPayload } from "../shared.js";
import { bridgeApi, IS_HTTP, setMcpApp } from "./api.js";
import { agentDisplay, esc } from "./components/common.js";
import { applyDocumentLang, toggleLang, tr } from "./i18n.js";
import {
  renderConfirmLeaderDialog,
  renderDelegateDialog,
  renderModelConfigDialog,
  renderReworkDialog,
} from "./components/dialogs.js";
import { renderTaskDetailDrawer, renderWorkspaceDetailDrawer } from "./components/drawers.js";
import { renderSidebar } from "./layout/sidebar.js";
import { renderTopbar } from "./layout/topbar.js";
import { renderApprovalsAuditPage } from "./pages/approvals.js";
import { renderChangesPage } from "./pages/changes.js";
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
  DualQuotaPayload,
  RouteId,
} from "./types.js";

type ActiveDialog =
  | { kind: "confirm-leader"; targetLeader: AgentName }
  | { kind: "model-config"; agentId: AgentName }
  | { kind: "delegate" }
  | { kind: "rework"; taskId: string }
  | null;

type ActiveDrawer =
  | { kind: "task"; taskId: string; data: BridgeTaskItem | null; loading: boolean }
  | { kind: "workspace"; workspaceId: string }
  | null;

const state: {
  route: RouteId;
  mobileNavOpen: boolean;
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

  // 弹窗与抽屉
  dialog: ActiveDialog;
  dialogSubmitting: boolean;
  dialogError: string | null;
  drawer: ActiveDrawer;

  toast: { message: string; isError: boolean } | null;
} = {
  route: "overview",
  mobileNavOpen: false,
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
      return renderSettingsPage({ status: state.status, quotas: state.quotas });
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

  root.innerHTML = `
    <div class="app-shell">
      ${renderSidebar({
        route: state.route,
        mobileOpen: state.mobileNavOpen,
        agents: state.status?.agents || [],
        pendingApprovalsCount: (state.status?.pending_approvals || []).length,
        runningTasksCount: (state.status?.active_tasks || []).length,
      })}
      <div class="main-col">
        ${renderTopbar({
          route: state.route,
          refreshing: state.refreshing,
          lastSyncedLabel: formatSyncTime(state.lastSyncedAt),
        })}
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
      </div>
    </div>
    ${renderOverlays()}
  `;
}

async function loadCoreData(refreshAgents = false): Promise<void> {
  state.refreshing = true;
  render();
  try {
    state.globalError = null;
    const [status, tasksRes, auditRes] = await Promise.all([
      bridgeApi.getStatus(refreshAgents),
      bridgeApi.getTaskHistory(50),
      bridgeApi.getAuditLog(80),
    ]);
    state.status = status;
    state.history = tasksRes.tasks || [];
    state.auditEvents = auditRes.events || [];
    state.lastSyncedAt = new Date();
  } catch (err) {
    state.globalError = err instanceof Error ? err.message : String(err);
  } finally {
    state.refreshing = false;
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
  if (route === "changes" && !state.diffTaskId && state.history.length > 0) {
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

    // Clicking backdrop closes dialog/drawer, while clicks inside dialog/drawer do not
    if (rawTarget.dataset.action === "close-dialog") {
      if (!state.dialogSubmitting) {
        state.dialog = null;
        state.dialogError = null;
        render();
      }
      return;
    }
    if (rawTarget.dataset.action === "close-drawer") {
      state.drawer = null;
      render();
      return;
    }

    const btn = rawTarget.closest("[data-action]") as HTMLElement | null;
    if (!btn) return;
    const action = btn.dataset.action;

    if (action === "navigate") {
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
    }
  });

  root.addEventListener("change", (ev) => {
    const sel = (ev.target as HTMLElement | null)?.closest("select[data-action='select-diff-task']") as HTMLSelectElement | null;
    if (sel && sel.value) {
      void loadDiffForTask(sel.value);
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
          state.quotas[agentId].selected_model = model || null;
          state.quotas[agentId].selected_effort = effort || null;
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
    }
  });

  render();

  if (IS_HTTP) {
    await Promise.all([loadCoreData(false), loadQuotas(false)]);
    window.setInterval(() => {
      if (!document.hidden && !state.dialog) void loadCoreData(false);
    }, 8000);
    window.setInterval(() => {
      if (!document.hidden) void loadQuotas(false);
    }, 60000);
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
