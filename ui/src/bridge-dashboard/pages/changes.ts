/** 4.4 Git 变更审查页面：左侧文件列表 + 右侧统一/并排 Diff 阅读区 */

import {
  agentDisplay,
  esc,
  formatShortTime,
  renderCopyBtn,
  renderEmptyState,
  renderLoadingSkeleton,
} from "../components/common.js";
import { tr } from "../i18n.js";
import type { BridgeDiffPayload, BridgeTaskItem } from "../types.js";

function normalizeCode(status: string): "A" | "M" | "D" {
  const s = (status || "").toUpperCase();
  if (s.includes("?") || s.includes("A")) return "A";
  if (s.includes("D")) return "D";
  return "M";
}

function splitDiffByFile(diffText: string): { file: string; lines: string[] }[] {
  if (!diffText.trim()) return [];
  const rawLines = diffText.split("\n");
  const blocks: { file: string; lines: string[] }[] = [];
  let current: { file: string; lines: string[] } | null = null;

  for (const line of rawLines) {
    if (line.startsWith("diff --git ")) {
      const m = line.match(/b\/(.+)$/);
      current = { file: m ? m[1] : line, lines: [line] };
      blocks.push(current);
    } else if (line.startsWith("--- ") && (!current || current.lines.length > 3)) {
      current = { file: "", lines: [line] };
      blocks.push(current);
    } else if (line.startsWith("+++ ") && current && !current.file) {
      current.file = line.replace(/^\+\+\+\s+(b\/)?/, "").trim();
      current.lines.push(line);
    } else {
      if (!current) {
        current = { file: tr("全部变更", "All Changes"), lines: [] };
        blocks.push(current);
      }
      current.lines.push(line);
    }
  }
  return blocks;
}

function countDiffStats(lines: string[]): { added: number; removed: number } {
  let added = 0;
  let removed = 0;
  for (const l of lines) {
    if (l.startsWith("+") && !l.startsWith("+++")) added++;
    else if (l.startsWith("-") && !l.startsWith("---")) removed++;
  }
  return { added, removed };
}

function renderUnifiedLines(lines: string[]): string {
  return lines
    .map((line) => {
      let cls = "";
      if (line.startsWith("+") && !line.startsWith("+++")) cls = "add";
      else if (line.startsWith("-") && !line.startsWith("---")) cls = "del";
      else if (line.startsWith("@@")) cls = "hunk";
      else if (line.startsWith("diff ") || line.startsWith("--- ") || line.startsWith("+++ ")) cls = "meta";
      return `<div class="diff-line ${cls}">${esc(line || " ")}</div>`;
    })
    .join("");
}

function renderSplitLines(lines: string[]): string {
  const rows: string[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (line.startsWith("@@") || line.startsWith("diff ") || line.startsWith("--- ") || line.startsWith("+++ ")) {
      rows.push(`<tr><td colspan="2" class="diff-line ${line.startsWith("@@") ? "hunk" : "meta"}">${esc(line)}</td></tr>`);
      i++;
      continue;
    }
    if (line.startsWith("-")) {
      const dels: string[] = [];
      const adds: string[] = [];
      while (i < lines.length && lines[i].startsWith("-") && !lines[i].startsWith("---")) {
        dels.push(lines[i]);
        i++;
      }
      while (i < lines.length && lines[i].startsWith("+") && !lines[i].startsWith("+++")) {
        adds.push(lines[i]);
        i++;
      }
      const n = Math.max(dels.length, adds.length);
      for (let k = 0; k < n; k++) {
        const l = dels[k] ?? "";
        const r = adds[k] ?? "";
        rows.push(
          `<tr><td class="left ${l ? "del" : ""}">${esc(l)}</td><td class="${r ? "add" : ""}">${esc(r)}</td></tr>`,
        );
      }
      continue;
    }
    if (line.startsWith("+")) {
      rows.push(`<tr><td class="left"></td><td class="add">${esc(line)}</td></tr>`);
      i++;
      continue;
    }
    rows.push(`<tr><td class="left">${esc(line)}</td><td>${esc(line)}</td></tr>`);
    i++;
  }
  return `<table class="diff-split-table"><tbody>${rows.join("")}</tbody></table>`;
}

export function renderChangesPage(params: {
  history: BridgeTaskItem[];
  selectedTaskId: string | null;
  diff: BridgeDiffPayload | null;
  diffLoading: boolean;
  selectedFile: string | null;
  viewMode: "unified" | "split";
}): string {
  const { history, selectedTaskId, diff, diffLoading, selectedFile, viewMode } = params;

  const taskOptions = history
    .map((t) => {
      const count = t.changed_files_count ?? (t.changed_files || []).length;
      const label = `${t.task_id} · ${agentDisplay(t.leader_agent)} → ${agentDisplay(t.executor_agent)} · ${tr(`${count} 个文件`, `${count} files`)} · ${formatShortTime(t.created_at)}`;
      return `<option value="${esc(t.task_id)}" ${selectedTaskId === t.task_id ? "selected" : ""}>${esc(label)}</option>`;
    })
    .join("");

  const files = diff?.changed_files || [];
  const blocks = splitDiffByFile(diff?.diff_text || "");
  const activeLines =
    selectedFile && blocks.length > 0
      ? blocks
          .filter((b) => b.file === selectedFile || b.file.endsWith(`/${selectedFile}`) || selectedFile.endsWith(`/${b.file}`))
          .flatMap((b) => b.lines)
      : (diff?.diff_text || "").split("\n").filter((l, idx, arr) => !(arr.length === 1 && l === ""));

  const stats = countDiffStats(activeLines);
  const currentHeaderTitle =
    selectedFile ||
    (files.length > 0 ? tr(`全部变更（${files.length} 个文件）`, `All Changes (${files.length} files)`) : tr("无文件变更", "No File Changes"));

  return `
    <div class="page-head">
      <div>
        <h1 class="page-title">${esc(tr("Git 变更审查", "Git Changes Review"))}</h1>
        <p class="page-subtitle">${esc(tr("第一版不自动执行 git commit 或 push，所有代码修改由你审查后最终决定。", "Never runs git commit or push automatically. Review every change before deciding."))}</p>
      </div>
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
        ${
          history.length > 0
            ? `<select class="select" style="width:auto;min-width:290px;" data-action="select-diff-task">${taskOptions}</select>`
            : ""
        }
        ${
          selectedTaskId
            ? `<button class="btn" type="button" data-action="open-rework-dialog" data-task-id="${esc(selectedTaskId)}">${esc(tr("要求返工", "Request Rework"))}</button>`
            : ""
        }
      </div>
    </div>

    ${
      history.length === 0
        ? renderEmptyState(tr("暂无可审查的委派任务记录。", "No delegated tasks available to review."))
        : diffLoading && !diff
          ? `<div class="card">${renderLoadingSkeleton(5)}</div>`
          : !diff
            ? renderEmptyState(tr("请选择一个任务以加载 Git 变更详情。", "Select a task to load its Git diff."))
            : `
      ${
        (diff.out_of_workspace_files || []).length > 0
          ? `<div class="error-banner"><span>${esc(tr("检测到工作区越界文件：", "Out-of-workspace files detected: "))}${esc((diff.out_of_workspace_files || []).join(", "))}</span></div>`
          : ""
      }

      <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;font-size:13px;">
        <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
          <span>${esc(tr("分支：", "Branch: "))}<span class="mono">${esc(diff.branch || "—")}</span></span>
          ${diff.head_before ? `<span class="muted">${esc(tr("基准：", "Base: "))}<span class="mono">${esc(diff.head_before.slice(0, 8))}</span></span>` : ""}
          <span class="num">${esc(tr(`${files.length} 个文件已变更`, `${files.length} files changed`))}</span>
          <span class="num" style="color:var(--success);">+${stats.added}</span>
          <span class="num" style="color:var(--danger);">-${stats.removed}</span>
        </div>
        <div style="display:flex;align-items:center;gap:8px;">
          <div class="subtabs">
            <button class="subtab ${viewMode === "unified" ? "active" : ""}" type="button" data-action="set-diff-mode" data-mode="unified">${esc(tr("统一视图", "Unified"))}</button>
            <button class="subtab ${viewMode === "split" ? "active" : ""}" type="button" data-action="set-diff-mode" data-mode="split">${esc(tr("并排视图", "Split"))}</button>
          </div>
          ${diff.diff_text ? renderCopyBtn(diff.diff_text, tr("复制完整 Diff", "Copy full diff")) : ""}
        </div>
      </div>

      <div class="diff-layout">
        <div class="diff-files">
          <div class="diff-files-head">
            <span>${esc(tr("变更文件", "Changed Files"))}</span>
            <span class="num">${files.length}</span>
          </div>
          <div class="diff-file-list">
            <button class="diff-file-btn ${!selectedFile ? "active" : ""}" type="button" data-action="select-diff-file" data-file="">
              <span class="file-code">*</span>
              <span class="cell-ellipsis">${esc(tr("全部变更", "All Changes"))}</span>
            </button>
            ${
              files.length > 0
                ? files
                    .map((f) => {
                      const code = normalizeCode(f.status);
                      return `
                  <button class="diff-file-btn ${selectedFile === f.path ? "active" : ""}" type="button" data-action="select-diff-file" data-file="${esc(f.path)}" title="${esc(f.path)}">
                    <span class="file-code ${code}">${code}</span>
                    <span class="mono cell-ellipsis">${esc(f.path)}</span>
                  </button>
                `;
                    })
                    .join("")
                : `<div class="muted" style="padding:10px;font-size:12.5px;">${esc(tr("该任务无文件变更", "No file changes"))}</div>`
            }
          </div>
        </div>

        <div class="diff-pane">
          <div class="diff-pane-head">
            <span class="mono" style="font-weight:600;">${esc(currentHeaderTitle)}</span>
            <span class="muted" style="font-size:12px;">${esc(tr("只读审查 · 不自动提交", "Read-only review · No auto-commit"))}</span>
          </div>
          <div class="diff-body">
            ${
              activeLines.length > 0
                ? viewMode === "split"
                  ? renderSplitLines(activeLines)
                  : renderUnifiedLines(activeLines)
                : `<div style="padding:16px;" class="muted">${esc(tr("当前选择范围无文本差异内容。", "No text diff available for the current selection."))}</div>`
            }
          </div>
        </div>
      </div>
    `
    }
  `;
}
