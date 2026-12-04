/** 第三轮精修总览页：清晰协作关系条 + 独立 Agent 状态区 + 独立模型额度区 + 工作区与任务摘要 */

import { renderAgentAvatar } from "../components/agents/agent-avatar.js";
import {
  agentDisplay,
  cleanSummaryPreview,
  effortDisplay,
  esc,
  formatResetCountdown,
  formatShortTime,
  renderCopyBtn,
  renderEmptyState,
  renderLoadingSkeleton,
  renderTaskStatusBadge,
  summarizeError,
} from "../components/common.js";
import { tr } from "../i18n.js";
import { ICONS } from "../icons.js";
import type {
  AgentHealthItem,
  AgentName,
  BridgeStatusPayload,
  BridgeTaskItem,
  DualQuotaPayload,
} from "../types.js";

interface NormalizedQuotaCard {
  title: string;
  owner: string;
  available: boolean;
  reason?: string;
  fiveHour?: { remaining: number | null; resetRaw?: string | number | null };
  weekly?: { remaining: number | null; resetRaw?: string | number | null };
}

function quotaSeverity(rem: number | null): "ok" | "warn" | "danger" | "none" {
  if (rem == null) return "none";
  if (rem === 0) return "danger";
  if (rem < 15) return "warn";
  return "ok";
}

function renderSingleQuotaMeter(
  label: string,
  rem: number | null,
  resetRaw: string | number | null | undefined,
): string {
  const sev = quotaSeverity(rem);
  const pct = rem == null ? 0 : Math.max(0, Math.min(100, rem));
  const resetText = formatResetCountdown(resetRaw);
  const footText =
    resetText ||
    (rem === 100
      ? tr("当前窗口满额可用", "Full quota available")
      : rem === 0
        ? tr("等待当前窗口重置", "Waiting for window reset")
        : tr("实时窗口", "Live window"));
  const stateLabel = sev === "danger" ? tr("已耗尽", "Exhausted") : sev === "warn" ? tr("偏低", "Low") : "";

  return `
    <div class="quota-item">
      <div class="quota-item-head">
        <span class="quota-item-label">${esc(label)}</span>
        <span class="quota-item-right">
          ${stateLabel ? `<span class="quota-state-text ${sev}">${esc(stateLabel)}</span>` : ""}
          <span class="quota-pct ${sev === "warn" || sev === "danger" ? sev : ""}">${rem == null ? esc(tr("暂不可用", "N/A")) : `${pct}%`}</span>
        </span>
      </div>
      <div class="quota-track ${sev === "danger" ? "exhausted" : ""}" role="progressbar" aria-label="${esc(label)}" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100">
        <div class="quota-fill ${sev === "none" ? "" : sev}" style="width:${pct}%"></div>
      </div>
      <div class="quota-item-foot">
        <span class="num">${esc(footText)}</span>
      </div>
    </div>
  `;
}

function buildQuotaCards(quotas: DualQuotaPayload | null): NormalizedQuotaCard[] {
  if (!quotas) return [];
  const cards: NormalizedQuotaCard[] = [];

  const agyQuota = quotas.antigravity?.quota;
  if (agyQuota?.available && agyQuota.groups && agyQuota.groups.length > 0) {
    for (const grp of agyQuota.groups) {
      const b5h = grp.buckets.find((b) => b.window === "5h");
      const bWk = grp.buckets.find((b) => b.window === "weekly");
      const title = grp.name.toLowerCase().includes("gemini")
        ? tr("Gemini 模型组", "Gemini Models")
        : grp.name.toLowerCase().includes("claude") || grp.name.toLowerCase().includes("gpt")
          ? tr("Claude / GPT 模型组", "Claude / GPT Models")
          : grp.name;
      cards.push({
        title,
        owner: "Antigravity",
        available: true,
        fiveHour: b5h ? { remaining: b5h.remaining_percent, resetRaw: b5h.reset_time } : undefined,
        weekly: bWk ? { remaining: bWk.remaining_percent, resetRaw: bWk.reset_time } : undefined,
      });
    }
  } else {
    cards.push({
      title: tr("Antigravity 模型额度", "Antigravity Quota"),
      owner: "Antigravity",
      available: false,
      reason: agyQuota?.reason || tr("暂不可用", "Unavailable"),
    });
  }

  const cdxQuota = quotas.codex?.quota;
  const cdxTitle = cdxQuota?.plan_type
    ? `ChatGPT ${cdxQuota.plan_type.charAt(0).toUpperCase()}${cdxQuota.plan_type.slice(1)}`
    : tr("Codex 订阅额度", "Codex Quota");
  const cdxCard: NormalizedQuotaCard = cdxQuota?.available
    ? {
        title: cdxTitle,
        owner: "Codex",
        available: true,
        fiveHour: cdxQuota.primary
          ? { remaining: cdxQuota.primary.remaining_percent, resetRaw: cdxQuota.primary.resets_at }
          : undefined,
        weekly: cdxQuota.secondary
          ? { remaining: cdxQuota.secondary.remaining_percent, resetRaw: cdxQuota.secondary.resets_at }
          : undefined,
      }
    : {
        title: cdxTitle,
        owner: "Codex",
        available: false,
        reason: cdxQuota?.reason || tr("暂不可用", "Unavailable"),
      };

  if (cards.length >= 1) {
    cards.splice(1, 0, cdxCard);
  } else {
    cards.push(cdxCard);
  }
  return cards;
}

function renderQuotaCard(card: NormalizedQuotaCard): string {
  const isExhausted = card.fiveHour?.remaining === 0 || card.weekly?.remaining === 0;
  const isLow =
    !isExhausted &&
    ((card.fiveHour?.remaining != null && card.fiveHour.remaining < 15) ||
      (card.weekly?.remaining != null && card.weekly.remaining < 15));

  const statusBadge = !card.available
    ? `<span class="badge badge-neutral">${esc(tr("暂不可用", "Unavailable"))}</span>`
    : isExhausted
      ? `<span class="badge badge-danger">${esc(tr("已耗尽", "Exhausted"))}</span>`
      : isLow
        ? `<span class="badge badge-warning">${esc(tr("额度偏低", "Low Quota"))}</span>`
        : `<span class="badge badge-success">${esc(tr("正常", "Healthy"))}</span>`;

  return `
    <article class="quota-card">
      <div class="quota-card-head">
        <div>
          <h3 class="quota-card-title">${esc(card.title)}</h3>
          <div class="quota-card-owner">${esc(tr("所属：", "Provider: "))}${esc(card.owner)}</div>
        </div>
        ${statusBadge}
      </div>
      ${
        card.available
          ? `
        <div class="quota-meters-stack">
          ${card.fiveHour ? renderSingleQuotaMeter(tr("5 小时剩余", "5-Hour Remaining"), card.fiveHour.remaining, card.fiveHour.resetRaw) : ""}
          ${card.weekly ? renderSingleQuotaMeter(tr("每周剩余", "Weekly Remaining"), card.weekly.remaining, card.weekly.resetRaw) : ""}
        </div>
        ${isExhausted ? `<div class="quota-hint">${esc(tr("当前窗口额度已用尽，可等待窗口重置或改用另一端模型继续协作。", "Quota exhausted for this window. Wait for reset or switch to the other agent."))}</div>` : ""}
      `
          : `<div class="muted" style="font-size:13px;">${esc(card.reason || tr("额度数据暂不可用", "Quota data unavailable"))}</div>`
      }
    </article>
  `;
}

function renderAgentStatusCard(params: {
  agentId: AgentName;
  title: string;
  leader: AgentName | null;
  health?: AgentHealthItem;
  quotas: DualQuotaPayload | null;
  status: BridgeStatusPayload;
}): string {
  const { agentId, title, leader, health, quotas, status } = params;
  const isLeader = leader === agentId;
  const isApi = health?.agent_kind === "api" || agentId.startsWith("api_");
  const online = health ? health.ok : false;
  const versionText = health?.version
    ? agentId === "codex"
      ? health.version.split(" ")[0]
      : isApi
        ? health.version
        : tr(`版本 ${health.version}`, `v${health.version}`)
    : isApi
      ? tr("API 成员", "API Agent")
      : tr("未安装 / 离线", "Not installed / Offline");

  let modelLabel = tr("跟随默认", "Default");
  let effortLabel = tr("默认", "Default");
  let modelCountLabel = "";

  if (agentId === "antigravity") {
    const agy = quotas?.antigravity;
    const selModel = agy?.selected_model;
    const found = agy?.models?.find((m) => m.id === selModel);
    modelLabel = found?.display_name || selModel || tr("客户端默认模型", "Client default model");
    effortLabel = effortDisplay(agy?.selected_effort);
    modelCountLabel = agy?.models?.length ? tr(`${agy.models.length} 个可用模型`, `${agy.models.length} models`) : "agy CLI";
  } else if (agentId === "codex") {
    const cdx = quotas?.codex;
    const selModel = cdx?.selected_model;
    const found = cdx?.models?.find((m) => m.id === selModel);
    modelLabel = found?.display_name || selModel || cdx?.configured_default_model || tr("默认模型", "Default model");
    effortLabel = effortDisplay(cdx?.selected_effort || cdx?.configured_default_reasoning_effort);
    modelCountLabel = cdx?.models?.length ? tr(`${cdx.models.length} 个可用模型`, `${cdx.models.length} models`) : "App Server";
  } else if (isApi) {
    modelLabel = health?.model || tr("自定义模型", "Custom model");
    effortLabel = tr("只读顾问", "Read-only");
    modelCountLabel = `@${health?.handle || agentId}`;
  } else {
    const extra = quotas?.extra_agents?.[agentId];
    const pref = status.preferences?.[agentId];
    modelLabel = extra?.selected_model || pref?.model || tr("客户端默认模型", "Client default model");
    effortLabel = effortDisplay(extra?.selected_effort || pref?.reasoning_effort);
    modelCountLabel = `@${health?.handle || agentId} · CLI`;
  }

  return `
    <article class="agent-card">
      <div class="agent-card-head">
        <div style="display:flex;align-items:center;gap:12px;min-width:0;">
          ${renderAgentAvatar({
            agentId,
            displayName: title,
            agentKind: isApi ? "api" : "cli",
            providerType: health?.provider_type,
            size: "lg",
            status: online ? "online" : "offline",
          })}
          <div style="min-width:0;">
            <div class="agent-name-row">
              <h3 class="agent-name">${esc(title)}</h3>
            </div>
            <div class="agent-version">${esc(versionText)}</div>
          </div>
        </div>
        <div class="agent-badges">
          ${
            isApi
              ? '<span class="badge badge-neutral">API</span>'
              : leader && (agentId === "antigravity" || agentId === "codex")
                ? isLeader
                  ? `<span class="badge badge-leader">${esc(tr("主控", "Leader"))}</span>`
                  : `<span class="badge badge-neutral">${esc(tr("执行方", "Executor"))}</span>`
                : '<span class="badge badge-neutral">CLI</span>'
          }
          <span class="badge ${online ? "badge-success" : "badge-danger"}">${esc(online ? tr("在线", "Online") : tr("离线", "Offline"))}</span>
        </div>
      </div>

      <div class="agent-spec-row">
        <div>
          <div class="meta-label">${esc(tr("当前模型", "Active Model"))}</div>
          <div class="meta-value" title="${esc(modelLabel)}">${esc(modelLabel)}</div>
        </div>
        <div>
          <div class="meta-label">${esc(isApi ? tr("群聊权限", "Chat Role") : tr("推理强度", "Reasoning Effort"))}</div>
          <div class="meta-value">${esc(effortLabel)}</div>
        </div>
      </div>

      <div class="agent-card-footer">
        ${
          isApi
            ? `<button class="btn btn-sm" type="button" data-action="navigate" data-route="settings">${ICONS.sliders}<span>${esc(tr("成员设置", "Manage"))}</span></button>`
            : `<button class="btn btn-sm" type="button" data-action="open-model-dialog" data-agent="${esc(agentId)}">${ICONS.sliders}<span>${esc(tr("模型配置", "Configure Model"))}</span></button>`
        }
        <span class="card-foot-meta num">${esc(modelCountLabel)}</span>
      </div>
    </article>
  `;
}

export function renderOverviewPage(params: {
  status: BridgeStatusPayload | null;
  quotas: DualQuotaPayload | null;
  quotasLoading: boolean;
  history: BridgeTaskItem[];
}): string {
  const { status, quotas, quotasLoading, history } = params;
  if (!status) {
    return `<div class="card">${renderLoadingSkeleton(4)}</div>`;
  }

  const leader = status.leader_agent;
  const executor: AgentName | null =
    leader === "antigravity" ? "codex" : leader === "codex" ? "antigravity" : null;
  const agyHealth = status.agents.find((a) => a.agent_id === "antigravity");
  const cdxHealth = status.agents.find((a) => a.agent_id === "codex");

  const quotaCards = buildQuotaCards(quotas);
  const primaryWs = status.workspaces[0];
  const runningCount = status.active_tasks.length;
  const pendingApprovals = status.pending_approvals || [];
  const failedTasks = history.filter((t) => t.status === "failed");
  const recentTasks = history.slice(0, 4);

  const pendingItems: string[] = [];
  for (const apr of pendingApprovals.slice(0, 3)) {
    pendingItems.push(`
      <div class="list-row">
        <div class="list-row-main">
          <div class="list-row-top">
            <span class="badge badge-warning">${esc(tr("待审批", "Pending Approval"))}</span>
            <strong>${esc(apr.operation)}</strong>
            <span class="muted" style="font-size:13px;">${esc(agentDisplay(apr.agent_id))}</span>
          </div>
          <div class="list-row-sub">${esc(cleanSummaryPreview(apr.details))}</div>
        </div>
        <button class="btn btn-sm" type="button" data-action="navigate" data-route="approvals">${esc(tr("去处理", "Review"))}</button>
      </div>
    `);
  }
  for (const ft of failedTasks.slice(0, 2)) {
    pendingItems.push(`
      <div class="list-row">
        <div class="list-row-main">
          <div class="list-row-top">
            <span class="badge badge-danger">${esc(tr("失败", "Failed"))}</span>
            <span class="mono">${esc(ft.task_id)}</span>
            <span class="muted" style="font-size:13px;">${esc(agentDisplay(ft.leader_agent))} → ${esc(agentDisplay(ft.executor_agent))}</span>
          </div>
          <div class="list-row-sub err-text" title="${esc(ft.error_message || "")}">${esc(summarizeError(ft.error_message || tr("执行失败", "Execution failed")))}</div>
        </div>
        <button class="btn btn-sm" type="button" data-action="open-task-drawer" data-task-id="${esc(ft.task_id)}">${esc(tr("查看详情", "Details"))}</button>
      </div>
    `);
  }

  return `
    <div class="page-head">
      <div>
        <h1 class="page-title">${esc(tr("总览", "Overview"))}</h1>
        <p class="page-subtitle">${esc(tr("Crew 多智能体协作空间状态总览：成员在线状态、真实模型额度、白名单工作区与任务审计。", "Crew workspace overview: live agent status, model quotas, allowlisted workspaces, and task audit."))}</p>
      </div>
    </div>

    <section class="collab-bar" aria-label="${esc(tr("主控协作关系", "Leader-executor relationship"))}">
      <div class="collab-bar-main">
        <div class="collab-route">
          ${
            leader
              ? `<span>${esc(tr("当前主控：", "Leader: "))}<strong>${esc(agentDisplay(leader))}</strong></span><span class="muted">→</span><span>${esc(tr("执行方：", "Executor: "))}<strong>${esc(agentDisplay(executor))}</strong></span>`
              : `<span>${esc(tr("尚未指定当前主控，请手动选择 Antigravity 或 Codex", "No leader selected. Manually choose Antigravity or Codex."))}</span>`
          }
        </div>
        <div class="collab-meta">${esc(tr("手动主控模式 · 切换主控仅影响后续新建委派方向", "Manual leader mode · Switching only affects future delegations"))}</div>
      </div>
      <div class="page-head-actions">
        ${
          leader === "antigravity"
            ? `<button class="btn btn-sm" type="button" data-action="confirm-leader" data-leader="codex">${esc(tr("切换主控", "Switch Leader"))}</button>`
            : leader === "codex"
              ? `<button class="btn btn-sm" type="button" data-action="confirm-leader" data-leader="antigravity">${esc(tr("切换主控", "Switch Leader"))}</button>`
              : `<button class="btn btn-primary btn-sm" type="button" data-action="confirm-leader" data-leader="antigravity">${esc(tr("设 Antigravity 为主控", "Set Antigravity as Leader"))}</button><button class="btn btn-sm" type="button" data-action="confirm-leader" data-leader="codex">${esc(tr("设 Codex 为主控", "Set Codex as Leader"))}</button>`
        }
      </div>
    </section>

    <section class="section" aria-label="${esc(tr("Agent 状态", "Agent Status"))}">
      <div class="section-head">
        <h2 class="section-title">${esc(tr("Agent 状态", "Agent Status"))}</h2>
        <span class="section-sub">${esc(tr("本地实时连接与默认委派模型", "Live local connections & default delegation models"))}</span>
      </div>
      <div class="agent-grid">
        ${status.agents
          .filter((a) => a.enabled !== false)
          .map((a) =>
            renderAgentStatusCard({
              agentId: a.agent_id,
              title: a.display_name,
              leader,
              health: a,
              quotas,
              status,
            }),
          )
          .join("")}
      </div>
    </section>

    <section class="section" aria-label="${esc(tr("模型额度", "Model Quotas"))}">
      <div class="section-head">
        <h2 class="section-title">${esc(tr("模型额度", "Model Quotas"))}</h2>
        <span class="section-sub">${esc(tr("来自本机 agy usage 与 Codex App Server", "Live from local agy usage & Codex App Server"))}</span>
      </div>
      ${
        quotasLoading && quotaCards.length === 0
          ? `<div class="quota-grid"><div class="card">${renderLoadingSkeleton(4)}</div><div class="card">${renderLoadingSkeleton(4)}</div></div>`
          : `<div class="quota-grid">${quotaCards.map(renderQuotaCard).join("")}</div>`
      }
    </section>

    <section class="overview-split" aria-label="${esc(tr("当前工作区与任务摘要", "Workspace and task summary"))}">
      <div class="card section">
        <div class="section-head">
          <h2 class="section-title">${esc(tr("当前工作区", "Active Workspace"))}</h2>
          <button class="btn btn-ghost" type="button" data-action="navigate" data-route="workspaces">
            ${esc(tr(`全部工作区（${status.workspaces.length}）`, `All Workspaces (${status.workspaces.length})`))}${ICONS.chevronRight}
          </button>
        </div>
        ${
          primaryWs
            ? `
          <h3 class="ws-hero-name">${esc(primaryWs.display_name)}</h3>
          <div class="kv-list">
            <div class="kv-row">
              <span class="kv-key">${esc(tr("工作区名称", "Workspace Name"))}</span>
              <span class="kv-val"><strong>${esc(primaryWs.display_name)}</strong></span>
            </div>
            <div class="kv-row">
              <span class="kv-key">${esc(tr("本地路径", "Local Path"))}</span>
              <span class="kv-val">
                <span class="mono path-inline" title="${esc(primaryWs.canonical_path)}">${esc(primaryWs.canonical_path)}</span>
                ${renderCopyBtn(primaryWs.canonical_path, tr("复制完整路径", "Copy full path"))}
              </span>
            </div>
            <div class="kv-row">
              <span class="kv-key">${esc(tr("写入权限", "Write Permission"))}</span>
              <span class="badge badge-success">${esc(tr("允许工作区内受控写入", "Controlled Workspace Write"))}</span>
            </div>
            <div class="kv-row">
              <span class="kv-key">${esc(tr("锁状态", "Lock Status"))}</span>
              ${
                primaryWs.locked
                  ? `<span class="badge badge-warning">${esc(tr(`已锁定（${agentDisplay(primaryWs.lock?.owner_agent)}）`, `Locked (${agentDisplay(primaryWs.lock?.owner_agent)})`))}</span>`
                  : `<span class="badge badge-neutral">${esc(tr("未锁定", "Unlocked"))}</span>`
              }
            </div>
          </div>
          <div style="display:flex;gap:10px;margin-top:4px;">
            <button class="btn btn-sm" type="button" data-action="open-workspace-drawer" data-ws-id="${esc(primaryWs.workspace_id)}">${esc(tr("工作区详情", "Workspace Details"))}</button>
            <button class="btn btn-sm" type="button" data-action="check-env">${esc(tr("检查环境", "Check Env"))}</button>
          </div>
        `
            : renderEmptyState(tr("尚未登记工作区。请在项目对话框调用 mcp-bridge 或编辑 bridge.toml。", "No workspace registered yet. Invoke mcp-bridge in your project chat or edit bridge.toml."))
        }
      </div>

      <div class="card section">
        <div class="section-head">
          <h2 class="section-title">${esc(tr("任务摘要", "Task Summary"))}</h2>
          <button class="btn btn-ghost" type="button" data-action="navigate" data-route="tasks">
            ${esc(tr("查看全部", "View All"))}${ICONS.chevronRight}
          </button>
        </div>
        <div class="stat-strip">
          <div class="stat-item"><span class="stat-label">${esc(tr("运行中", "Running"))}</span><span class="stat-num num">${runningCount}</span></div>
          <div class="stat-item"><span class="stat-label">${esc(tr("待审批", "Pending"))}</span><span class="stat-num num ${pendingApprovals.length > 0 ? "warning" : ""}">${pendingApprovals.length}</span></div>
          <div class="stat-item"><span class="stat-label">${esc(tr("最近失败", "Failed"))}</span><span class="stat-num num ${failedTasks.length > 0 ? "danger" : ""}">${failedTasks.length}</span></div>
        </div>
        ${
          recentTasks.length > 0
            ? `<div class="list-clean">${recentTasks
                .map((t) => {
                  const preview =
                    t.status === "failed"
                      ? summarizeError(t.error_message || tr("执行失败", "Execution failed"))
                      : cleanSummaryPreview(t.result_summary);
                  return `
              <div class="list-row">
                <div class="list-row-main">
                  <div class="list-row-top">
                    <span class="mono">${esc(t.task_id)}</span>
                    ${renderTaskStatusBadge(t.status)}
                    <span class="muted" style="font-size:13px;">${esc(agentDisplay(t.leader_agent))} → ${esc(agentDisplay(t.executor_agent))}</span>
                    <span class="subtle num" style="font-size:12px;">${esc(formatShortTime(t.created_at))}</span>
                  </div>
                  <div class="list-row-sub ${t.status === "failed" ? "err-text" : ""}" title="${esc(t.error_message || t.result_summary || "")}">
                    ${esc(preview)}
                  </div>
                </div>
                <button class="btn btn-sm" type="button" data-action="open-task-drawer" data-task-id="${esc(t.task_id)}">${esc(tr("详情", "Details"))}</button>
              </div>
            `;
                })
                .join("")}</div>`
            : renderEmptyState(tr("暂无委派任务记录。", "No delegated tasks yet."))
        }
      </div>
    </section>

    <section class="section" aria-label="${esc(tr("待处理事项", "Action Required"))}">
      <div class="section-head">
        <h2 class="section-title">${esc(tr("待处理事项", "Action Required"))}</h2>
        ${pendingItems.length > 0 ? `<span class="badge badge-warning">${esc(tr(`${pendingItems.length} 项`, `${pendingItems.length} items`))}</span>` : ""}
      </div>
      ${pendingItems.length > 0 ? `<div class="list-clean">${pendingItems.join("")}</div>` : renderEmptyState(tr("目前没有需要处理的事项。", "All clear — nothing requires your attention."))}
    </section>
  `;
}
