/** 4.6 设置页面：仅展示后端真实支持的模型默认配置、主控模式、运行环境与安全策略 */

import { agentDisplay, effortDisplay, esc, renderCopyBtn } from "../components/common.js";
import { tr } from "../i18n.js";
import { ICONS } from "../icons.js";
import type { BridgeStatusPayload, DualQuotaPayload } from "../types.js";

export function renderSettingsPage(params: {
  status: BridgeStatusPayload | null;
  quotas: DualQuotaPayload | null;
}): string {
  const { status, quotas } = params;
  const sec = status?.security || {};
  const agents = status?.agents || [];

  const agyModel = quotas?.antigravity?.selected_model || tr("客户端默认模型", "Client default model");
  const agyEffort = effortDisplay(quotas?.antigravity?.selected_effort);
  const cdxModel = quotas?.codex?.selected_model || quotas?.codex?.configured_default_model || tr("默认模型", "Default model");
  const cdxEffort = effortDisplay(quotas?.codex?.selected_effort || quotas?.codex?.configured_default_reasoning_effort);

  return `
    <div class="page-head">
      <div>
        <h1 class="page-title">${esc(tr("设置", "Settings"))}</h1>
        <p class="page-subtitle">${esc(tr("管理默认委派模型、主控策略，以及查看当前生效的本地运行环境与安全配置。", "Manage default delegation models, leader policy, and active local runtime & security settings."))}</p>
      </div>
      <button class="btn btn-sm" type="button" data-action="check-env">${esc(tr("重新检查环境", "Re-check Environment"))}</button>
    </div>

    <section class="card section">
      <div class="section-head">
        <div>
          <h2 class="section-title">${esc(tr("默认委派模型与推理强度", "Default Delegation Models & Effort"))}</h2>
          <div class="section-sub">${esc(tr("当委派任务未显式指定模型时，自动使用这里的配置。", "Used automatically whenever a delegated task does not override the model."))}</div>
        </div>
      </div>
      <div class="list-clean">
        <div class="list-row">
          <div class="list-row-main">
            <strong>Antigravity</strong>
            <div class="list-row-sub">${esc(tr("模型：", "Model: "))}${esc(agyModel)} · ${esc(tr("推理强度：", "Effort: "))}${esc(agyEffort)}</div>
          </div>
          <button class="btn btn-sm" type="button" data-action="open-model-dialog" data-agent="antigravity">${ICONS.sliders}${esc(tr("配置", "Configure"))}</button>
        </div>
        <div class="list-row">
          <div class="list-row-main">
            <strong>Codex</strong>
            <div class="list-row-sub">${esc(tr("模型：", "Model: "))}${esc(cdxModel)} · ${esc(tr("推理强度：", "Effort: "))}${esc(cdxEffort)}</div>
          </div>
          <button class="btn btn-sm" type="button" data-action="open-model-dialog" data-agent="codex">${ICONS.sliders}${esc(tr("配置", "Configure"))}</button>
        </div>
      </div>
    </section>

    <section class="card section">
      <div class="section-head">
        <div>
          <h2 class="section-title">${esc(tr("主控模式", "Leader Policy"))}</h2>
          <div class="section-sub">${esc(tr("当前主控严格由用户手动指定，禁止 Agent 自动抢占或覆盖。", "The active leader is strictly user-selected and can never be auto-overridden by an agent."))}</div>
        </div>
      </div>
      <div class="kv-row">
        <span class="kv-key">${esc(tr("当前主控", "Active Leader"))}</span>
        <span class="kv-val">
          <strong>${esc(agentDisplay(status?.leader_agent))}</strong>
          <button class="btn btn-sm" type="button" data-action="confirm-leader" data-leader="${status?.leader_agent === "antigravity" ? "codex" : "antigravity"}">
            ${esc(tr(`切换为 ${status?.leader_agent === "antigravity" ? "Codex" : "Antigravity"}`, `Switch to ${status?.leader_agent === "antigravity" ? "Codex" : "Antigravity"}`))}
          </button>
        </span>
      </div>
    </section>

    <section class="card section">
      <div class="section-head">
        <h2 class="section-title">${esc(tr("运行环境状态", "Runtime Environment"))}</h2>
      </div>
      <div class="list-clean">
        ${agents
          .map(
            (a) => `
          <div class="list-row">
            <div class="list-row-main">
              <div class="list-row-top">
                <span class="dot ${a.ok ? "dot-success" : "dot-danger"}"></span>
                <strong>${esc(a.display_name)}</strong>
                <span class="badge ${a.ok ? "badge-success" : "badge-danger"}">${esc(a.ok ? tr("在线", "Online") : tr("离线", "Offline"))}</span>
                <span class="muted" style="font-size:12.5px;">${esc(a.version || tr("版本未知", "Version unknown"))}</span>
              </div>
              <div class="list-row-sub mono" title="${esc(a.binary_path || "")}">${esc(a.binary_path || tr("未定位到可执行文件", "Executable not found"))}</div>
            </div>
            ${a.binary_path ? renderCopyBtn(a.binary_path, tr("复制程序路径", "Copy binary path")) : ""}
          </div>
        `,
          )
          .join("")}
      </div>
    </section>

    <section class="card section">
      <div class="section-head">
        <div>
          <h2 class="section-title">${esc(tr("工作区安全策略（来自 bridge.toml）", "Workspace Security Policy (from bridge.toml)"))}</h2>
          <div class="section-sub">${esc(tr("安全策略由本地配置文件集中管控，前端只读展示，不允许绕过。", "Centrally enforced from your local config file; read-only in the console."))}</div>
        </div>
      </div>
      <div class="kv-list">
        <div class="kv-row"><span class="kv-key">${esc(tr("配置文件路径", "Config File"))}</span><span class="kv-val"><span class="mono">${esc(status?.config_path || "—")}</span>${status?.config_path ? renderCopyBtn(status.config_path) : ""}</span></div>
        <div class="kv-row"><span class="kv-key">${esc(tr("状态数据库", "State Database"))}</span><span class="kv-val"><span class="mono">${esc(status?.db_path || "—")}</span>${status?.db_path ? renderCopyBtn(status.db_path) : ""}</span></div>
        <div class="kv-row"><span class="kv-key">${esc(tr("默认执行模式", "Default Mode"))}</span><span>${esc(sec.default_mode || "workspace-write")}</span></div>
        <div class="kv-row"><span class="kv-key">${esc(tr("仅允许白名单工作区", "Allowlisted Workspaces Only"))}</span><span>${esc(sec.allow_workspace_only !== false ? tr("是", "Yes") : tr("否", "No"))}</span></div>
        <div class="kv-row"><span class="kv-key">${esc(tr("允许递归委派", "Recursive Delegation"))}</span><span>${esc(sec.allow_recursive_delegation ? tr("是", "Yes") : tr("否（严格限制单层）", "No (strictly single-hop)"))}</span></div>
        <div class="kv-row"><span class="kv-key">${esc(tr("Codex 审批策略", "Codex Approval Policy"))}</span><span class="mono">${esc(sec.codex_approval_policy || "on-request")}</span></div>
        <div class="kv-row"><span class="kv-key">${esc(tr("最大自动返工轮次", "Max Auto-Rework Rounds"))}</span><span class="num">${esc(tr(`${sec.max_rework_rounds ?? 2} 轮`, `${sec.max_rework_rounds ?? 2} rounds`))}</span></div>
      </div>
    </section>
  `;
}
