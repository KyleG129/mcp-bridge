/** 活跃任务、历史记录与清新高对比 Git 差异查看器 */

export interface BridgeTaskItem {
  task_id: string;
  leader_agent: string;
  executor_agent: string;
  workspace: string;
  mode: string;
  status: string;
  model?: string | null;
  reasoning_effort?: string | null;
  rework_round?: number;
  progress_note?: string | null;
  created_at?: string;
  finished_at?: string | null;
  changed_files_count?: number;
  changed_files?: { path: string; status: string }[];
  result_summary?: string | null;
  error_message?: string | null;
}

export interface BridgeDiffPayload {
  task_id: string;
  branch?: string | null;
  head_before?: string | null;
  head_after?: string | null;
  changed_files: { path: string; status: string }[];
  out_of_workspace_files?: string[];
  diff_stat?: string;
  diff_text?: string;
}

function esc(value: unknown): string {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function statusClass(status: string): string {
  if (status === "completed") return "pill-ok";
  if (status === "running" || status === "queued") return "pill-leader-agy";
  if (status === "waiting_approval") return "pill-warn";
  return "pill-err";
}

function statusLabel(status: string): string {
  const map: Record<string, string> = {
    queued: "排队中",
    running: "执行中",
    waiting_approval: "待审批",
    cancelling: "取消中",
    completed: "已完成",
    failed: "失败",
    cancelled: "已取消",
    interrupted: "已中断",
  };
  return map[status] || status;
}

function modeLabel(mode: string): string {
  if (mode === "workspace-write") return "受控写入";
  if (mode === "read-only") return "只读审查";
  return mode;
}

function renderDiffLines(diffText: string): string {
  if (!diffText) return '<div class="empty-state">该任务没有产生代码行变更。</div>';
  const html = diffText
    .split("\n")
    .map((line) => {
      let cls = "diff-ctx";
      if (line.startsWith("+") && !line.startsWith("+++")) cls = "diff-add";
      else if (line.startsWith("-") && !line.startsWith("---")) cls = "diff-del";
      else if (line.startsWith("@@") || line.startsWith("diff ")) cls = "diff-hunk";
      return `<div class="${cls}">${esc(line)}</div>`;
    })
    .join("");
  return `<pre class="diff-viewer mono">${html}</pre>`;
}

export function renderTaskMonitor(
  activeTasks: BridgeTaskItem[],
  historyTasks: BridgeTaskItem[],
  selectedDiff: BridgeDiffPayload | null,
): string {
  const activeHtml =
    activeTasks.length === 0
      ? '<div class="empty-state">当前没有运行中的委派任务。</div>'
      : activeTasks
          .map(
            (t) => `
        <div class="subcard task-row">
          <div class="row-between">
            <div class="row-gap">
              <strong class="mono">${esc(t.task_id)}</strong>
              <span class="pill ${statusClass(t.status)}">${esc(statusLabel(t.status))}</span>
              <span class="route-tag">${esc(t.leader_agent)} &rarr; ${esc(t.executor_agent)}</span>
            </div>
            <button class="btn btn-danger btn-sm" data-action="cancel-task" data-task-id="${esc(t.task_id)}">取消任务</button>
          </div>
          <div class="meta-line mono">目录：${esc(t.workspace)} · 模式：${esc(modeLabel(t.mode))} · 模型：${esc(t.model || "默认")}</div>
          <div class="progress-line">当前进度：${esc(t.progress_note || "正在执行")}</div>
        </div>
      `,
          )
          .join("");

  const historyRows =
    historyTasks.length === 0
      ? '<tr><td colspan="6" class="empty-cell">暂无历史委派任务记录。</td></tr>'
      : historyTasks
          .map(
            (t) => `
        <tr>
          <td class="mono nowrap">${esc(t.task_id)}</td>
          <td class="nowrap">${esc(t.leader_agent)} &rarr; ${esc(t.executor_agent)}</td>
          <td class="nowrap"><span class="pill ${statusClass(t.status)}">${esc(statusLabel(t.status))}</span></td>
          <td class="mono nowrap">${esc(t.model || "默认")}</td>
          <td class="summary-cell" title="${esc(t.result_summary || t.error_message || "")}">${esc((t.result_summary || t.error_message || "—").slice(0, 80))}</td>
          <td class="nowrap">
            <button class="btn btn-sm" data-action="view-diff" data-task-id="${esc(t.task_id)}">查看差异（${esc(t.changed_files_count ?? (t.changed_files || []).length)}）</button>
          </td>
        </tr>
      `,
          )
          .join("");

  const diffPanel = selectedDiff
    ? `
      <div class="subpanel">
        <div class="row-between">
          <h3>Git 变更明细 · <span class="mono">${esc(selectedDiff.task_id)}</span></h3>
          <span class="pill pill-role mono">分支：${esc(selectedDiff.branch || "无")}</span>
        </div>
        ${
          (selectedDiff.out_of_workspace_files || []).length > 0
            ? `<div class="inline-err">检测到工作区越界改动：${esc((selectedDiff.out_of_workspace_files || []).join(", "))}</div>`
            : ""
        }
        <div class="file-pills">
          ${
            (selectedDiff.changed_files || []).length > 0
              ? (selectedDiff.changed_files || [])
                  .map((f) => `<span class="pill pill-file mono">${esc(f.status)} ${esc(f.path)}</span>`)
                  .join("")
              : '<span class="subtitle">本次无文件变更</span>'
          }
        </div>
        ${selectedDiff.diff_stat ? `<pre class="stat-box mono">${esc(selectedDiff.diff_stat)}</pre>` : ""}
        ${renderDiffLines(selectedDiff.diff_text || "")}
      </div>
    `
    : "";

  return `
    <section class="panel">
      <div class="panel-header">
        <div>
          <h2>委派任务与 Git 变更审计</h2>
          <div class="subtitle">运行中 ${activeTasks.length} 项 · 历史记录 ${historyTasks.length} 条</div>
        </div>
        <button class="btn" data-action="refresh-all">刷新任务</button>
      </div>
      <div class="subpanel">
        <h3>正在执行</h3>
        ${activeHtml}
      </div>
      <div class="subpanel">
        <h3>历史记录</h3>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>任务编号</th>
                <th>委派方向</th>
                <th>状态</th>
                <th>模型</th>
                <th>结果摘要 / 错误</th>
                <th>变更</th>
              </tr>
            </thead>
            <tbody>${historyRows}</tbody>
          </table>
        </div>
      </div>
      ${diffPanel}
    </section>
  `;
}
