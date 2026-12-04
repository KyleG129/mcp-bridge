/** 顶部双端（Antigravity + Codex）实时额度监控与模型/推理等级选择器 */

import type { AgentHealthItem } from "../agent-selector/index.js";

export interface AgyQuotaBucket {
  id: string;
  name: string;
  window: string;
  remaining_percent: number | null;
  used_percent: number | null;
  reset_time?: string | null;
  description?: string;
}

export interface AgyQuotaGroup {
  name: string;
  description?: string;
  buckets: AgyQuotaBucket[];
}

export interface CodexQuotaWindow {
  used_percent: number;
  remaining_percent: number;
  window_minutes: number;
  resets_at?: string | number | null;
}

export interface DualQuotaPayload {
  leader_agent: string | null;
  antigravity: {
    selected_model: string | null;
    selected_effort: string | null;
    supported_reasoning_efforts: string[];
    models: { id: string; display_name: string }[];
    models_error?: string | null;
    quota?: {
      available: boolean;
      reason?: string;
      groups?: AgyQuotaGroup[];
      fetched_at?: number;
    } | null;
  };
  codex: {
    selected_model: string | null;
    selected_effort: string | null;
    configured_default_model?: string | null;
    configured_default_reasoning_effort?: string | null;
    models: {
      id: string;
      display_name: string;
      default_reasoning_effort?: string | null;
      supported_reasoning_efforts?: string[];
    }[];
    models_error?: string | null;
    quota?: {
      available: boolean;
      mode?: string;
      reason?: string;
      plan_type?: string | null;
      primary?: CodexQuotaWindow | null;
      secondary?: CodexQuotaWindow | null;
      fetched_at?: number;
    } | null;
  };
}

function esc(value: unknown): string {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function quotaTone(remaining: number | null | undefined): string {
  if (remaining == null) return "tone-mid";
  if (remaining >= 50) return "tone-high";
  if (remaining >= 20) return "tone-mid";
  return "tone-low";
}

function formatResetTime(raw: string | number | null | undefined): string {
  if (raw == null || raw === "") return "";
  let date: Date | null = null;
  if (typeof raw === "number") {
    const ms = raw > 1e12 ? raw : raw * 1000;
    date = new Date(ms);
  } else {
    const num = Number(raw);
    if (!Number.isNaN(num) && num > 1e8) {
      date = new Date(num > 1e12 ? num : num * 1000);
    } else {
      date = new Date(raw);
    }
  }
  if (!date || Number.isNaN(date.getTime()) || date.getUTCFullYear() <= 1971) return "";
  const diffMs = date.getTime() - Date.now();
  if (diffMs <= 0) return "即将重置";
  const mins = Math.floor(diffMs / 60000);
  const hours = Math.floor(mins / 60);
  const days = Math.floor(hours / 24);
  if (days >= 1) return `${days}天${hours % 24}小时后重置`;
  if (hours >= 1) return `${hours}小时${mins % 60}分后重置`;
  return `${Math.max(1, mins)}分钟后重置`;
}

function formatEffortLabel(effort: string): string {
  const map: Record<string, string> = {
    low: "低（Low）",
    medium: "中（Medium）",
    high: "高（High）",
    xhigh: "极高（XHigh）",
    max: "最大（Max）",
    ultra: "旗舰（Ultra）",
  };
  return map[effort] || effort;
}

function translateGroupName(name: string): string {
  const lower = name.toLowerCase();
  if (lower.includes("gemini")) return "Gemini 模型组";
  if (lower.includes("claude") || lower.includes("gpt")) return "Claude / GPT 模型组";
  return name;
}

function renderQuotaMeter(label: string, remaining: number | null, resetText: string): string {
  const pct = remaining == null ? 0 : Math.max(0, Math.min(100, remaining));
  const tone = quotaTone(remaining);
  return `
    <div class="meter-item">
      <div class="meter-head">
        <span class="meter-label">${esc(label)}</span>
        <span class="meter-meta">
          ${resetText ? `<span class="meter-reset">${esc(resetText)}</span>` : ""}
          <strong class="meter-pct ${tone}">${remaining == null ? "—" : `${pct}%`}</strong>
        </span>
      </div>
      <div class="meter-track" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100">
        <div class="meter-fill ${tone}" style="width:${pct}%"></div>
      </div>
    </div>
  `;
}

function renderAntigravityCard(
  leader: string | null,
  health: AgentHealthItem | undefined,
  data: DualQuotaPayload["antigravity"] | undefined,
  loading: boolean,
): string {
  const isLeader = leader === "antigravity";
  const online = health ? health.ok : true;
  const selectedModel = data?.selected_model || "";
  const selectedEffort = data?.selected_effort || "";
  const models = data?.models || [];
  const efforts = data?.supported_reasoning_efforts || ["low", "medium", "high", "xhigh", "max"];
  const quota = data?.quota;

  let quotaHtml = "";
  if (loading && !quota) {
    quotaHtml = '<div class="quota-empty">正在读取 Antigravity 实时额度...</div>';
  } else if (quota?.available && quota.groups && quota.groups.length > 0) {
    quotaHtml = quota.groups
      .map((grp) => {
        const b5h = grp.buckets.find((b) => b.window === "5h");
        const bWk = grp.buckets.find((b) => b.window === "weekly");
        return `
          <div class="quota-group">
            <div class="quota-group-title">${esc(translateGroupName(grp.name))}</div>
            <div class="meters-pair">
              ${b5h ? renderQuotaMeter("5小时剩余", b5h.remaining_percent, formatResetTime(b5h.reset_time)) : ""}
              ${bWk ? renderQuotaMeter("每周剩余", bWk.remaining_percent, formatResetTime(bWk.reset_time)) : ""}
            </div>
          </div>
        `;
      })
      .join("");
  } else {
    quotaHtml = `<div class="quota-empty">${esc(quota?.reason || "暂未获取到 Antigravity 订阅额度，请点击右上角刷新")}</div>`;
  }

  const modelOptions = [
    `<option value="" ${!selectedModel ? "selected" : ""}>跟随客户端默认模型</option>`,
    ...models.map(
      (m) =>
        `<option value="${esc(m.id)}" ${selectedModel === m.id ? "selected" : ""}>${esc(m.display_name || m.id)}</option>`,
    ),
  ].join("");

  const effortOptions = [
    `<option value="" ${!selectedEffort ? "selected" : ""}>默认推理等级</option>`,
    ...efforts.map(
      (e) => `<option value="${esc(e)}" ${selectedEffort === e ? "selected" : ""}>${esc(formatEffortLabel(e))}</option>`,
    ),
  ].join("");

  return `
    <article class="hero-card hero-agy ${isLeader ? "is-leader" : ""}">
      <div class="hero-top">
        <div class="hero-identity">
          <span class="brand-dot dot-agy"></span>
          <div>
            <div class="hero-title-row">
              <h3>Antigravity</h3>
              <span class="pill ${online ? "pill-ok" : "pill-err"}">${online ? "在线" : "离线"}</span>
              ${isLeader ? '<span class="pill pill-leader-agy">当前主控</span>' : '<span class="pill pill-role">执行方</span>'}
            </div>
            <div class="hero-sub">版本 ${esc(health?.version || "检测中")} · agy CLI</div>
          </div>
        </div>
        <button class="btn ${isLeader ? "btn-agy-active" : "btn-agy"}" data-action="select-leader" data-leader="antigravity" ${isLeader ? "disabled" : ""}>
          ${isLeader ? "已设为主控" : "设为主控"}
        </button>
      </div>

      <div class="quota-box">
        ${quotaHtml}
      </div>

      <div class="selector-grid">
        <label class="field">
          <span class="field-label">委派执行模型</span>
          <select class="select" data-model-agent="antigravity" data-field="model">
            ${modelOptions}
          </select>
        </label>
        <label class="field">
          <span class="field-label">推理强度</span>
          <select class="select" data-model-agent="antigravity" data-field="effort">
            ${effortOptions}
          </select>
        </label>
      </div>
      ${data?.models_error ? `<div class="inline-err">模型读取提示：${esc(data.models_error)}</div>` : ""}
    </article>
  `;
}

function renderCodexCard(
  leader: string | null,
  health: AgentHealthItem | undefined,
  data: DualQuotaPayload["codex"] | undefined,
  loading: boolean,
): string {
  const isLeader = leader === "codex";
  const online = health ? health.ok : true;
  const selectedModel = data?.selected_model || "";
  const selectedEffort = data?.selected_effort || "";
  const models = data?.models || [];
  const activeModelMeta = models.find((m) => m.id === (selectedModel || data?.configured_default_model));
  const efforts =
    activeModelMeta?.supported_reasoning_efforts && activeModelMeta.supported_reasoning_efforts.length > 0
      ? activeModelMeta.supported_reasoning_efforts
      : ["low", "medium", "high", "xhigh", "max", "ultra"];
  const quota = data?.quota;
  const planBadge = quota?.plan_type ? `ChatGPT ${quota.plan_type.toUpperCase()}` : "Codex App Server";

  let quotaHtml = "";
  if (loading && !quota) {
    quotaHtml = '<div class="quota-empty">正在读取 Codex 实时额度...</div>';
  } else if (quota?.available) {
    quotaHtml = `
      <div class="quota-group">
        <div class="quota-group-title">订阅额度窗口（${esc(planBadge)}）</div>
        <div class="meters-pair">
          ${quota.primary ? renderQuotaMeter("5小时剩余", quota.primary.remaining_percent, formatResetTime(quota.primary.resets_at)) : ""}
          ${quota.secondary ? renderQuotaMeter("每周剩余", quota.secondary.remaining_percent, formatResetTime(quota.secondary.resets_at)) : ""}
        </div>
      </div>
    `;
  } else {
    quotaHtml = `<div class="quota-empty">${esc(quota?.reason || "暂未获取到 Codex 订阅额度，请点击右上角刷新")}</div>`;
  }

  const defaultLabel = data?.configured_default_model
    ? `跟随默认（${data.configured_default_model}）`
    : "跟随 Codex 默认模型";
  const modelOptions = [
    `<option value="" ${!selectedModel ? "selected" : ""}>${esc(defaultLabel)}</option>`,
    ...models.map(
      (m) =>
        `<option value="${esc(m.id)}" ${selectedModel === m.id ? "selected" : ""}>${esc(m.display_name || m.id)}</option>`,
    ),
  ].join("");

  const defaultEffortLabel = data?.configured_default_reasoning_effort
    ? `跟随默认（${formatEffortLabel(data.configured_default_reasoning_effort)}）`
    : "跟随默认推理等级";
  const effortOptions = [
    `<option value="" ${!selectedEffort ? "selected" : ""}>${esc(defaultEffortLabel)}</option>`,
    ...efforts.map(
      (e) => `<option value="${esc(e)}" ${selectedEffort === e ? "selected" : ""}>${esc(formatEffortLabel(e))}</option>`,
    ),
  ].join("");

  return `
    <article class="hero-card hero-cdx ${isLeader ? "is-leader" : ""}">
      <div class="hero-top">
        <div class="hero-identity">
          <span class="brand-dot dot-cdx"></span>
          <div>
            <div class="hero-title-row">
              <h3>Codex</h3>
              <span class="pill ${online ? "pill-ok" : "pill-err"}">${online ? "在线" : "离线"}</span>
              ${isLeader ? '<span class="pill pill-leader-cdx">当前主控</span>' : '<span class="pill pill-role">执行方</span>'}
            </div>
            <div class="hero-sub">${esc(planBadge)} · ${models.length > 0 ? `${models.length} 个可用模型` : "App Server"}</div>
          </div>
        </div>
        <button class="btn ${isLeader ? "btn-cdx-active" : "btn-cdx"}" data-action="select-leader" data-leader="codex" ${isLeader ? "disabled" : ""}>
          ${isLeader ? "已设为主控" : "设为主控"}
        </button>
      </div>

      <div class="quota-box">
        ${quotaHtml}
      </div>

      <div class="selector-grid">
        <label class="field">
          <span class="field-label">委派执行模型</span>
          <select class="select" data-model-agent="codex" data-field="model">
            ${modelOptions}
          </select>
        </label>
        <label class="field">
          <span class="field-label">推理强度</span>
          <select class="select" data-model-agent="codex" data-field="effort">
            ${effortOptions}
          </select>
        </label>
      </div>
      ${data?.models_error ? `<div class="inline-err">模型读取提示：${esc(data.models_error)}</div>` : ""}
    </article>
  `;
}

export function renderQuotaAndModelsBar(
  leader: string | null,
  agents: AgentHealthItem[],
  quotas: DualQuotaPayload | null,
  loading: boolean,
): string {
  const agyHealth = agents.find((a) => a.agent_id === "antigravity");
  const cdxHealth = agents.find((a) => a.agent_id === "codex");

  return `
    <section class="panel hero-section">
      <div class="panel-header">
        <div>
          <h2>双端实时额度与模型配置</h2>
          <div class="subtitle">模型与推理等级选择后即时生效，自动应用于后续双向委派任务</div>
        </div>
        <button class="btn btn-fresh" data-action="refresh-quotas" ${loading ? "disabled" : ""}>
          ${loading ? "刷新中..." : "刷新双端额度"}
        </button>
      </div>
      <div class="hero-grid">
        ${renderAntigravityCard(leader, agyHealth, quotas?.antigravity, loading)}
        ${renderCodexCard(leader, cdxHealth, quotas?.codex, loading)}
      </div>
    </section>
  `;
}
