/** 已登记工作区与跨进程写入锁状态面板（清新高对比中文版） */

export interface AgentHealthItem {
  agent_id: string;
  display_name: string;
  adapter_type: string;
  ok: boolean;
  binary_path?: string | null;
  version?: string | null;
  health?: {
    configured_default_model?: string | null;
    configured_default_reasoning_effort?: string | null;
    model_count?: number;
    error?: string;
    errors?: string[];
  } | null;
}

export interface WorkspaceItem {
  workspace_id: string;
  canonical_path: string;
  display_name: string;
  locked: boolean;
  lock?: {
    owner_task_id: string;
    owner_agent: string;
    owner_pid: number;
    lock_acquired_at: string;
  } | null;
}

function esc(value: unknown): string {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function formatAgentLabel(id: string | null): string {
  if (id === "antigravity") return "Antigravity";
  if (id === "codex") return "Codex";
  return "未选择";
}

export function renderAgentSelector(
  leader: string | null,
  agents: AgentHealthItem[],
  workspaces: WorkspaceItem[],
): string {
  const lockedCount = workspaces.filter((w) => w.locked).length;

  const wsRows =
    workspaces.length === 0
      ? '<div class="empty-state">尚未登记允许协作的工作区。在目标项目对话框中调用 <strong>mcp-bridge</strong> 即可一键登记。</div>'
      : workspaces
          .map((w) => {
            const lockBadge = w.locked
              ? `<span class="pill pill-warn">写入锁占用 · ${esc(formatAgentLabel(w.lock?.owner_agent || null))}（${esc(w.lock?.owner_task_id)}）</span>`
              : '<span class="pill pill-ok">空闲可写</span>';
            return `
              <div class="ws-row">
                <div class="ws-info">
                  <strong class="ws-name">${esc(w.display_name)}</strong>
                  <div class="ws-path mono">${esc(w.canonical_path)}</div>
                </div>
                <div>${lockBadge}</div>
              </div>
            `;
          })
          .join("");

  const envSummary = agents
    .map(
      (a) => `
      <div class="env-chip">
        <strong>${esc(a.display_name)}</strong>
        <span class="mono truncate" title="${esc(a.binary_path || "")}">${esc(a.binary_path || "未检测到路径")}</span>
      </div>
    `,
    )
    .join("");

  return `
    <section class="panel">
      <div class="panel-header">
        <div>
          <h2>工作区白名单与写入锁</h2>
          <div class="subtitle">当前主控：<strong>${esc(formatAgentLabel(leader))}</strong> · 已登记 ${workspaces.length} 个工作区 · 锁定中 ${lockedCount} 个</div>
        </div>
        <button class="btn" data-action="refresh-agents">检查运行环境</button>
      </div>
      <div class="ws-list">${wsRows}</div>
      <div class="env-strip">${envSummary}</div>
    </section>
  `;
}
