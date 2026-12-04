/** 4.2 工作区页面：干净的数据表 + 详情 Drawer 触发 */

import {
  agentDisplay,
  esc,
  formatShortTime,
  renderCopyBtn,
  renderEmptyState,
} from "../components/common.js";
import { tr } from "../i18n.js";
import type { BridgeStatusPayload, BridgeTaskItem } from "../types.js";

export function renderWorkspacesPage(params: {
  status: BridgeStatusPayload | null;
  history: BridgeTaskItem[];
}): string {
  const { status, history } = params;
  const workspaces = status?.workspaces || [];

  const lastActivityByWs = new Map<string, string>();
  for (const t of history) {
    if (t.workspace && !lastActivityByWs.has(t.workspace)) {
      lastActivityByWs.set(t.workspace, formatShortTime(t.finished_at || t.created_at));
    }
  }

  const rows = workspaces
    .map((w) => {
      const lastAct = lastActivityByWs.get(w.canonical_path) || "—";
      const lockBadge = w.locked
        ? `<span class="badge badge-warning">${esc(tr(`已锁定 · ${agentDisplay(w.lock?.owner_agent)}`, `Locked · ${agentDisplay(w.lock?.owner_agent)}`))}</span>`
        : `<span class="badge badge-neutral">${esc(tr("未锁定", "Unlocked"))}</span>`;
      return `
        <tr>
          <td><strong>${esc(w.display_name)}</strong></td>
          <td>
            <div style="display:flex;align-items:center;gap:6px;max-width:380px;">
              <span class="mono cell-ellipsis" title="${esc(w.canonical_path)}">${esc(w.canonical_path)}</span>
              ${renderCopyBtn(w.canonical_path, tr("复制路径", "Copy path"))}
            </div>
          </td>
          <td><span class="badge badge-success">${esc(tr("允许工作区内受控写入", "Controlled Workspace Write"))}</span></td>
          <td>${lockBadge}</td>
          <td class="muted num">${esc(lastAct)}</td>
          <td>
            <button class="btn btn-sm" type="button" data-action="open-workspace-drawer" data-ws-id="${esc(w.workspace_id)}">${esc(tr("详情", "Details"))}</button>
          </td>
        </tr>
      `;
    })
    .join("");

  return `
    <div class="page-head">
      <div>
        <h1 class="page-title">${esc(tr("工作区", "Workspaces"))}</h1>
        <p class="page-subtitle">${esc(tr("仅允许白名单内的登记目录执行受控写入；同一工作区同一时间只允许一个写入任务。", "Controlled writes are restricted to allowlisted directories, with one active write lock per workspace."))}</p>
      </div>
      <button class="btn btn-sm" type="button" data-action="check-env">${esc(tr("检查运行环境", "Check Environment"))}</button>
    </div>

    <section class="section">
      ${
        workspaces.length > 0
          ? `
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>${esc(tr("工作区", "Workspace"))}</th>
                <th>${esc(tr("路径", "Path"))}</th>
                <th>${esc(tr("写入权限", "Write Policy"))}</th>
                <th>${esc(tr("锁状态", "Lock Status"))}</th>
                <th>${esc(tr("最近活动", "Last Activity"))}</th>
                <th>${esc(tr("操作", "Action"))}</th>
              </tr>
            </thead>
            <tbody>${rows}</tbody>
          </table>
        </div>
      `
          : renderEmptyState(tr("尚未登记任何工作区。请在目标项目对话框运行 mcp-bridge，或在 bridge.toml 的 [workspaces].allowed 中添加路径。", "No workspaces registered yet. Run mcp-bridge in your project chat or add paths to [workspaces].allowed in bridge.toml."))
      }
    </section>

    <section class="section">
      <div class="section-head">
        <h2 class="section-title">${esc(tr("安全策略说明", "Security Policy"))}</h2>
      </div>
      <div class="kv-list" style="max-width:680px;">
        <div class="kv-row"><span class="kv-key">${esc(tr("配置文件", "Config File"))}</span><span class="mono">${esc(status?.config_path || "—")}</span></div>
        <div class="kv-row"><span class="kv-key">${esc(tr("目录边界校验", "Boundary Enforcement"))}</span><span>${esc(tr("严格拒绝 .. 路径穿越、符号链接越界与非白名单路径", "Strictly blocks .. traversal, out-of-bounds symlinks, and non-allowlisted paths"))}</span></div>
        <div class="kv-row"><span class="kv-key">${esc(tr("工作区外修改", "Out-of-Workspace Writes"))}</span><span>${esc(tr("默认拒绝，高风险操作走人工审批策略", "Denied by default; high-risk operations require explicit human approval"))}</span></div>
      </div>
    </section>
  `;
}
