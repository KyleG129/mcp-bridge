/** Modal Dialogs: ConfirmLeader, ModelConfig, NewDelegateTask, ReworkRequest. */

import { agentDisplay, esc } from "./common.js";
import { tr } from "../i18n.js";
import { ICONS } from "../icons.js";
import type { AgentName, BridgeStatusPayload, CustomAgentItem, DualQuotaPayload } from "../types.js";

export function renderConfirmLeaderDialog(params: {
  targetLeader: AgentName;
  submitting: boolean;
  error: string | null;
}): string {
  const { targetLeader, submitting, error } = params;
  const targetName = agentDisplay(targetLeader);
  const execName = targetLeader === "antigravity" ? "Codex" : "Antigravity";
  return `
    <div class="backdrop" data-action="close-dialog">
      <div class="dialog" role="dialog" aria-modal="true" data-stop-propagation="1">
        <div class="dialog-head">
          <h3 class="dialog-title">${esc(tr("确认切换主控", "Confirm Leader Switch"))}</h3>
          <button class="icon-btn" type="button" data-action="close-dialog" aria-label="${esc(tr("关闭弹窗", "Close dialog"))}">${ICONS.close}</button>
        </div>
        <div class="dialog-body">
          <p style="margin:0 0 10px;">${tr(`确定将当前主控切换为 <strong>${esc(targetName)}</strong> 吗？`, `Switch the active leader agent to <strong>${esc(targetName)}</strong>?`)}</p>
          <p class="muted" style="margin:0;font-size:13px;">
            ${tr(
              `切换后，后续新建委派任务的方向将变为 <strong>${esc(targetName)} → ${esc(execName)}</strong>。正在运行中的历史任务不会被中断。`,
              `Future delegated tasks will run from <strong>${esc(targetName)} → ${esc(execName)}</strong>. Currently running tasks will not be interrupted.`,
            )}
          </p>
          ${error ? `<div class="error-banner" style="margin-top:14px;">${esc(error)}</div>` : ""}
        </div>
        <div class="dialog-foot">
          <button class="btn" type="button" data-action="close-dialog" ${submitting ? "disabled" : ""}>${esc(tr("取消", "Cancel"))}</button>
          <button class="btn btn-primary" type="button" data-action="submit-leader" data-leader="${targetLeader}" ${submitting ? "disabled" : ""}>
            ${esc(submitting ? tr("切换中…", "Switching…") : tr("确认切换主控", "Switch Leader"))}
          </button>
        </div>
      </div>
    </div>
  `;
}

export function renderModelConfigDialog(params: {
  agentId: AgentName;
  quotas: DualQuotaPayload | null;
  submitting: boolean;
  error: string | null;
}): string {
  const { agentId, quotas, submitting, error } = params;
  const title = tr(`${agentDisplay(agentId)} 模型配置`, `${agentDisplay(agentId)} Model Settings`);

  let modelOptions = "";
  let effortOptions = "";

  if (agentId === "antigravity") {
    const agy = quotas?.antigravity;
    const selModel = agy?.selected_model || "";
    const selEffort = agy?.selected_effort || "";
    const models = agy?.models || [];
    const efforts = agy?.supported_reasoning_efforts || ["low", "medium", "high", "xhigh", "max"];
    modelOptions = [
      `<option value="" ${!selModel ? "selected" : ""}>${esc(tr("跟随客户端默认模型", "Use client default model"))}</option>`,
      ...models.map((m) => `<option value="${esc(m.id)}" ${selModel === m.id ? "selected" : ""}>${esc(m.display_name || m.id)}</option>`),
    ].join("");
    effortOptions = [
      `<option value="" ${!selEffort ? "selected" : ""}>${esc(tr("默认推理强度", "Default reasoning effort"))}</option>`,
      ...efforts.map((e) => `<option value="${esc(e)}" ${selEffort === e ? "selected" : ""}>${esc(e.toUpperCase())}</option>`),
    ].join("");
  } else if (agentId === "codex") {
    const cdx = quotas?.codex;
    const selModel = cdx?.selected_model || "";
    const selEffort = cdx?.selected_effort || "";
    const models = cdx?.models || [];
    const defaultModelLabel = cdx?.configured_default_model
      ? tr(`跟随默认（${cdx.configured_default_model}）`, `Use default (${cdx.configured_default_model})`)
      : tr("跟随 Codex 默认模型", "Use Codex default model");
    const efforts = ["low", "medium", "high", "xhigh", "max", "ultra"];
    modelOptions = [
      `<option value="" ${!selModel ? "selected" : ""}>${esc(defaultModelLabel)}</option>`,
      ...models.map((m) => `<option value="${esc(m.id)}" ${selModel === m.id ? "selected" : ""}>${esc(m.display_name || m.id)}</option>`),
    ].join("");
    effortOptions = [
      `<option value="" ${!selEffort ? "selected" : ""}>${esc(tr("跟随默认推理强度", "Use default reasoning effort"))}</option>`,
      ...efforts.map((e) => `<option value="${esc(e)}" ${selEffort === e ? "selected" : ""}>${esc(e.toUpperCase())}</option>`),
    ].join("");
  } else {
    const extra = quotas?.extra_agents?.[agentId];
    const selModel = extra?.selected_model || "";
    const selEffort = extra?.selected_effort || "";
    const models = extra?.models || [];
    const efforts = extra?.supported_reasoning_efforts || ["low", "medium", "high"];
    modelOptions = [
      `<option value="" ${!selModel ? "selected" : ""}>${esc(tr("跟随客户端默认模型", "Use client default model"))}</option>`,
      ...models.map((m) => `<option value="${esc(m.id)}" ${selModel === m.id ? "selected" : ""}>${esc(m.display_name || m.id)}</option>`),
    ].join("");
    effortOptions = [
      `<option value="" ${!selEffort ? "selected" : ""}>${esc(tr("默认推理强度", "Default reasoning effort"))}</option>`,
      ...efforts.map((e) => `<option value="${esc(e)}" ${selEffort === e ? "selected" : ""}>${esc(e.toUpperCase())}</option>`),
    ].join("");
  }

  return `
    <div class="backdrop" data-action="close-dialog">
      <div class="dialog" role="dialog" aria-modal="true" data-stop-propagation="1">
        <div class="dialog-head">
          <h3 class="dialog-title">${esc(title)}</h3>
          <button class="icon-btn" type="button" data-action="close-dialog" aria-label="${esc(tr("关闭弹窗", "Close dialog"))}">${ICONS.close}</button>
        </div>
        <form id="model-config-form" data-agent="${agentId}">
          <div class="dialog-body form-stack">
            <div class="field">
              <label for="mc-model">${esc(tr("委派执行模型", "Delegation Model"))}</label>
              <select id="mc-model" name="model" class="select">${modelOptions}</select>
            </div>
            <div class="field">
              <label for="mc-effort">${esc(tr("推理强度", "Reasoning Effort"))}</label>
              <select id="mc-effort" name="effort" class="select">${effortOptions}</select>
            </div>
            <p class="muted" style="margin:0;font-size:12.5px;">${esc(tr(`保存后写入本地 SQLite 状态库，作为后续委派给 ${agentDisplay(agentId)} 的默认配置。`, `Saved to the local SQLite store as the default for tasks delegated to ${agentDisplay(agentId)}.`))}</p>
            ${error ? `<div class="error-banner">${esc(error)}</div>` : ""}
          </div>
          <div class="dialog-foot">
            <button class="btn" type="button" data-action="close-dialog" ${submitting ? "disabled" : ""}>${esc(tr("取消", "Cancel"))}</button>
            <button class="btn btn-primary" type="submit" ${submitting ? "disabled" : ""}>${esc(submitting ? tr("保存中…", "Saving…") : tr("保存配置", "Save Settings"))}</button>
          </div>
        </form>
      </div>
    </div>
  `;
}

export function renderDelegateDialog(params: {
  status: BridgeStatusPayload | null;
  submitting: boolean;
  error: string | null;
}): string {
  const { status, submitting, error } = params;
  const leader = status?.leader_agent;
  const target: AgentName | null =
    leader === "antigravity" ? "codex" : leader === "codex" ? "antigravity" : null;
  const workspaces = status?.workspaces || [];

  return `
    <div class="backdrop" data-action="close-dialog">
      <div class="dialog dialog-lg" role="dialog" aria-modal="true" data-stop-propagation="1">
        <div class="dialog-head">
          <h3 class="dialog-title">${esc(tr("新建委派任务", "New Delegated Task"))}</h3>
          <button class="icon-btn" type="button" data-action="close-dialog" aria-label="${esc(tr("关闭弹窗", "Close dialog"))}">${ICONS.close}</button>
        </div>
        <form id="delegate-form">
          <div class="dialog-body form-stack">
            ${
              !leader
                ? `<div class="error-banner">${esc(tr("尚未选择当前主控。请先在总览页手动指定 Antigravity 或 Codex 作为主控。", "No leader agent selected. Please select Antigravity or Codex on the Overview page first."))}</div>`
                : `<div class="kv-row"><span class="kv-key">${esc(tr("委派方向", "Direction"))}</span><strong>${esc(agentDisplay(leader))} → ${esc(agentDisplay(target))}</strong></div>`
            }
            <input type="hidden" name="target" value="${esc(target || "")}" />
            <div class="field">
              <label for="dg-ws">${esc(tr("目标工作区（仅限白名单）", "Target Workspace (Allowlisted Only)"))}</label>
              <select id="dg-ws" name="workspace" class="select" ${workspaces.length === 0 ? "disabled" : ""}>
                ${
                  workspaces.length > 0
                    ? workspaces.map((w) => `<option value="${esc(w.canonical_path)}">${esc(w.display_name)} (${esc(w.canonical_path)})</option>`).join("")
                    : `<option value="">${esc(tr("尚未登记工作区", "No registered workspaces"))}</option>`
                }
              </select>
            </div>
            <div class="field">
              <label for="dg-mode">${esc(tr("执行权限模式", "Execution Permission Mode"))}</label>
              <select id="dg-mode" name="mode" class="select">
                <option value="workspace-write">${esc(tr("工作区内受控写入（workspace-write）", "Controlled workspace write (workspace-write)"))}</option>
                <option value="read-only">${esc(tr("只读审查 / 分析（read-only）", "Read-only review / analysis (read-only)"))}</option>
              </select>
            </div>
            <div class="field">
              <label for="dg-prompt">${esc(tr("任务目标与要求（自动封装为结构化 Task Brief）", "Task Objective & Requirements (Wrapped as Structured Task Brief)"))}</label>
              <textarea id="dg-prompt" name="prompt" class="textarea" placeholder="${esc(tr("描述需要实现的功能、修改范围与验收标准…", "Describe the goal, allowed scope, and acceptance criteria…"))}" required></textarea>
            </div>
            <div class="field">
              <label for="dg-test">${esc(tr("完成后验证命令（可选，仅允许白名单命令）", "Verification Command (Optional, Allowlisted Commands Only)"))}</label>
              <input id="dg-test" name="test_command" class="input mono" placeholder="${esc(tr("例如：python -m unittest discover -s tests", "e.g. python -m unittest discover -s tests"))}" />
            </div>
            ${error ? `<div class="error-banner">${esc(error)}</div>` : ""}
          </div>
          <div class="dialog-foot">
            <button class="btn" type="button" data-action="close-dialog" ${submitting ? "disabled" : ""}>${esc(tr("取消", "Cancel"))}</button>
            <button class="btn btn-primary" type="submit" ${submitting || !leader || workspaces.length === 0 ? "disabled" : ""}>
              ${esc(submitting ? tr("委派中…", "Delegating…") : tr("确认委派", "Delegate Task"))}
            </button>
          </div>
        </form>
      </div>
    </div>
  `;
}

export function renderReworkDialog(params: {
  taskId: string;
  submitting: boolean;
  error: string | null;
}): string {
  const { taskId, submitting, error } = params;
  return `
    <div class="backdrop" data-action="close-dialog">
      <div class="dialog dialog-lg" role="dialog" aria-modal="true" data-stop-propagation="1">
        <div class="dialog-head">
          <h3 class="dialog-title">${esc(tr("发起受控返工", "Request Controlled Rework"))} · <span class="mono">${esc(taskId)}</span></h3>
          <button class="icon-btn" type="button" data-action="close-dialog" aria-label="${esc(tr("关闭弹窗", "Close dialog"))}">${ICONS.close}</button>
        </div>
        <form id="rework-form" data-task-id="${esc(taskId)}">
          <div class="dialog-body form-stack">
            <p class="muted" style="margin:0;font-size:13px;">${esc(tr("最多允许 2 轮自动返工，且禁止为通过测试而删除或弱化验收条件。", "Up to 2 automatic rework rounds are allowed; deleting tests or weakening acceptance criteria is strictly forbidden."))}</p>
            <div class="field">
              <label for="rw-reason">${esc(tr("明确失败原因 / 审查意见", "Failure Reason / Review Feedback"))}</label>
              <textarea id="rw-reason" name="failure_reason" class="textarea" placeholder="${esc(tr("指出需要修复的具体问题…", "Specify the exact issues to fix…"))}" required></textarea>
            </div>
            <div class="field">
              <label for="rw-criteria">${esc(tr("验收标准", "Acceptance Criteria"))}</label>
              <input id="rw-criteria" name="acceptance_criteria" class="input" placeholder="${esc(tr("例如：所有单元测试通过且无越界改动", "e.g. All unit tests pass with zero out-of-workspace edits"))}" required />
            </div>
            ${error ? `<div class="error-banner">${esc(error)}</div>` : ""}
          </div>
          <div class="dialog-foot">
            <button class="btn" type="button" data-action="close-dialog" ${submitting ? "disabled" : ""}>${esc(tr("取消", "Cancel"))}</button>
            <button class="btn btn-primary" type="submit" ${submitting ? "disabled" : ""}>${esc(submitting ? tr("提交中…", "Submitting…") : tr("确认发起返工", "Start Rework"))}</button>
          </div>
        </form>
      </div>
    </div>
  `;
}

export function renderCustomAgentDialog(params: {
  editing: CustomAgentItem | null;
  submitting: boolean;
  error: string | null;
}): string {
  const { editing, submitting, error } = params;
  return `
    <div class="backdrop" data-action="close-dialog">
      <div class="dialog dialog-lg" role="dialog" aria-modal="true" data-stop-propagation="1">
        <div class="dialog-head">
          <h3 class="dialog-title">${esc(editing ? tr("编辑 API 模型成员", "Edit API Model") : tr("添加自定义 API 模型成员", "Add Custom API Model"))}</h3>
          <button class="icon-btn" type="button" data-action="close-dialog" aria-label="${esc(tr("关闭弹窗", "Close dialog"))}">${ICONS.close}</button>
        </div>
        <form id="custom-agent-form" data-agent-id="${esc(editing?.agent_id || "")}">
          <div class="dialog-body form-stack">
            <p class="muted" style="margin:0;font-size:12.5px;">
              ${esc(tr("安全铁律：此处只填写本机环境变量名（如 DEEPSEEK_API_KEY），绝不保存明文 API Key。API 成员在群聊中默认以只读顾问模式参与讨论与审查。", "Security guarantee: enter ONLY an environment variable name (e.g. DEEPSEEK_API_KEY), never a raw key. API models participate in read-only advisory mode."))}
            </p>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
              <div class="field">
                <label for="ca-handle">${esc(tr("群聊 @ 句柄（小写字母/数字）", "@Handle (lowercase)"))}</label>
                <input id="ca-handle" name="handle" class="input mono" value="${esc(editing?.handle || "")}" placeholder="deepseek" required />
              </div>
              <div class="field">
                <label for="ca-name">${esc(tr("显示名称", "Display Name"))}</label>
                <input id="ca-name" name="display_name" class="input" value="${esc(editing?.display_name || "")}" placeholder="DeepSeek R1" required />
              </div>
            </div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
              <div class="field">
                <label for="ca-provider">${esc(tr("接口协议", "API Protocol"))}</label>
                <select id="ca-provider" name="provider_type" class="select">
                  <option value="openai_compatible" ${(editing?.provider_type || "openai_compatible") === "openai_compatible" ? "selected" : ""}>OpenAI Compatible</option>
                  <option value="anthropic" ${editing?.provider_type === "anthropic" ? "selected" : ""}>Anthropic Messages</option>
                </select>
              </div>
              <div class="field">
                <label for="ca-model">${esc(tr("模型 ID", "Model ID"))}</label>
                <input id="ca-model" name="model" class="input mono" value="${esc(editing?.model || "")}" placeholder="deepseek-reasoner" required />
              </div>
            </div>
            <div class="field">
              <label for="ca-url">${esc(tr("Base URL（远程必须为 https://，本机允许 http://127.0.0.1）", "Base URL (https:// required for remote, http://localhost allowed locally)"))}</label>
              <input id="ca-url" name="base_url" class="input mono" value="${esc(editing?.base_url || "")}" placeholder="https://api.deepseek.com" required />
            </div>
            <div class="field">
              <label for="ca-env">${esc(tr("API Key 环境变量名（本地 Ollama 可留空）", "API Key Env Var Name (optional for local Ollama)"))}</label>
              <input id="ca-env" name="api_key_env" class="input mono" value="${esc(editing?.api_key_env || "")}" placeholder="DEEPSEEK_API_KEY" />
            </div>
            <div class="field">
              <label for="ca-sys">${esc(tr("角色提示词（可选）", "System Prompt (Optional)"))}</label>
              <textarea id="ca-sys" name="system_prompt" class="textarea" rows="2" placeholder="${esc(tr("例如：你擅长架构审查与性能分析，请给出简洁具体的改进建议。", "e.g. Focus on architecture review and edge-case analysis."))}">${esc(editing?.system_prompt || "")}</textarea>
            </div>
            ${error ? `<div class="error-banner">${esc(error)}</div>` : ""}
          </div>
          <div class="dialog-foot">
            <button class="btn" type="button" data-action="close-dialog" ${submitting ? "disabled" : ""}>${esc(tr("取消", "Cancel"))}</button>
            <button class="btn btn-primary" type="submit" ${submitting ? "disabled" : ""}>${esc(submitting ? tr("保存中…", "Saving…") : tr("保存成员", "Save Agent"))}</button>
          </div>
        </form>
      </div>
    </div>
  `;
}

export function renderNewRoomDialog(params: {
  status: BridgeStatusPayload | null;
  submitting: boolean;
  error: string | null;
}): string {
  const { status, submitting, error } = params;
  const workspaces = status?.workspaces || [];
  return `
    <div class="backdrop" data-action="close-dialog">
      <div class="dialog" role="dialog" aria-modal="true" data-stop-propagation="1">
        <div class="dialog-head">
          <h3 class="dialog-title">${esc(tr("新建协作群聊", "New Group Chat Room"))}</h3>
          <button class="icon-btn" type="button" data-action="close-dialog" aria-label="${esc(tr("关闭弹窗", "Close dialog"))}">${ICONS.close}</button>
        </div>
        <form id="new-room-form">
          <div class="dialog-body form-stack">
            <div class="field">
              <label for="nr-title">${esc(tr("群聊名称", "Room Title"))}</label>
              <input id="nr-title" name="title" class="input" placeholder="${esc(tr("例如：后端重构讨论群", "e.g. Backend Refactor Room"))}" required />
            </div>
            <div class="field">
              <label for="nr-ws">${esc(tr("绑定工作区（可选，仅限白名单）", "Bound Workspace (Optional, Allowlist Only)"))}</label>
              <select id="nr-ws" name="workspace_path" class="select">
                <option value="">${esc(tr("暂不绑定（仅讨论）", "None (discussion only)"))}</option>
                ${workspaces.map((w) => `<option value="${esc(w.canonical_path)}">${esc(w.display_name)}</option>`).join("")}
              </select>
            </div>
            <div class="field">
              <label for="nr-mode">${esc(tr("默认模式", "Default Mode"))}</label>
              <select id="nr-mode" name="default_mode" class="select">
                <option value="read-only">${esc(tr("只读讨论（read-only）", "Read-only discussion"))}</option>
                <option value="workspace-write">${esc(tr("受控写入（workspace-write）", "Controlled workspace write"))}</option>
              </select>
            </div>
            ${error ? `<div class="error-banner">${esc(error)}</div>` : ""}
          </div>
          <div class="dialog-foot">
            <button class="btn" type="button" data-action="close-dialog" ${submitting ? "disabled" : ""}>${esc(tr("取消", "Cancel"))}</button>
            <button class="btn btn-primary" type="submit" ${submitting ? "disabled" : ""}>${esc(submitting ? tr("创建中…", "Creating…") : tr("创建群聊", "Create Room"))}</button>
          </div>
        </form>
      </div>
    </div>
  `;
}

export function renderRenameRoomDialog(params: {
  roomId: string;
  currentTitle: string;
  submitting: boolean;
  error: string | null;
}): string {
  const { roomId, currentTitle, submitting, error } = params;
  return `
    <div class="backdrop" data-action="close-dialog">
      <div class="dialog" role="dialog" aria-modal="true" data-stop-propagation="1">
        <div class="dialog-head">
          <h3 class="dialog-title">${esc(tr("重命名群聊", "Rename Room"))}</h3>
          <button class="icon-btn" type="button" data-action="close-dialog" aria-label="${esc(tr("关闭弹窗", "Close dialog"))}">${ICONS.close}</button>
        </div>
        <form id="rename-room-form" data-room-id="${esc(roomId)}">
          <div class="dialog-body form-stack">
            <div class="field">
              <label for="rr-title">${esc(tr("新名称", "New Title"))}</label>
              <input id="rr-title" name="title" class="input" value="${esc(currentTitle)}" required />
            </div>
            ${error ? `<div class="error-banner">${esc(error)}</div>` : ""}
          </div>
          <div class="dialog-foot">
            <button class="btn" type="button" data-action="close-dialog" ${submitting ? "disabled" : ""}>${esc(tr("取消", "Cancel"))}</button>
            <button class="btn btn-primary" type="submit" ${submitting ? "disabled" : ""}>${esc(submitting ? tr("保存中…", "Saving…") : tr("保存", "Save"))}</button>
          </div>
        </form>
      </div>
    </div>
  `;
}

export function renderDeleteRoomDialog(params: {
  roomId: string;
  roomTitle: string;
  submitting: boolean;
  error: string | null;
}): string {
  const { roomId, roomTitle, submitting, error } = params;
  return `
    <div class="backdrop" data-action="close-dialog">
      <div class="dialog" role="dialog" aria-modal="true" data-stop-propagation="1">
        <div class="dialog-head">
          <h3 class="dialog-title">${esc(tr("删除群聊确认", "Delete Room"))}</h3>
          <button class="icon-btn" type="button" data-action="close-dialog" aria-label="${esc(tr("关闭弹窗", "Close dialog"))}">${ICONS.close}</button>
        </div>
        <div class="dialog-body">
          <p style="margin:0 0 10px;">${tr(`确定删除群聊 <strong>${esc(roomTitle)}</strong> 吗？`, `Delete room <strong>${esc(roomTitle)}</strong>?`)}</p>
          <p class="muted" style="margin:0;font-size:13px;">
            ${esc(tr("此操作仅移除该群聊记录，绝不会删除任何本地工作区文件、历史任务或安全审计记录。", "This only removes the chat thread. Local workspace files, task records, and security audit logs are never deleted."))}
          </p>
          ${error ? `<div class="error-banner" style="margin-top:12px;">${esc(error)}</div>` : ""}
        </div>
        <div class="dialog-foot">
          <button class="btn" type="button" data-action="close-dialog" ${submitting ? "disabled" : ""}>${esc(tr("取消", "Cancel"))}</button>
          <button class="btn btn-danger" type="button" data-action="confirm-delete-room" data-room-id="${esc(roomId)}" ${submitting ? "disabled" : ""}>${esc(submitting ? tr("删除中…", "Deleting…") : tr("确认删除", "Delete Room"))}</button>
        </div>
      </div>
    </div>
  `;
}
