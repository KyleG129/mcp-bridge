/** Shared UI helpers: escaping, status badges, clean preview formatting, a11y helpers. */

import { tr } from "../i18n.js";
import { ICONS } from "../icons.js";

export function esc(value: unknown): string {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

export function agentDisplay(id: string | null | undefined): string {
  if (!id) return tr("未选择", "Not selected");
  if (id === "antigravity") return "Antigravity";
  if (id === "codex") return "Codex";
  if (id === "claude") return "Claude Code";
  if (id === "workbuddy") return "WorkBuddy";
  if (id === "group_chat") return tr("协作群聊", "Group Chat");
  if (id === "user") return tr("用户", "You");
  if (id.startsWith("api_")) return id.slice(4);
  return id;
}

export function effortDisplay(effort: string | null | undefined): string {
  if (!effort) return tr("默认", "Default");
  const map: Record<string, string> = {
    low: "Low",
    medium: "Medium",
    high: "High",
    xhigh: "XHigh",
    max: "Max",
    ultra: "Ultra",
  };
  return map[effort.toLowerCase()] || effort;
}

export function renderTaskStatusBadge(status: string): string {
  const map: Record<string, [string, string]> = {
    queued: [tr("排队中", "Queued"), "badge-neutral"],
    running: [tr("执行中", "Running"), "badge-info"],
    waiting_approval: [tr("待审批", "Waiting Approval"), "badge-warning"],
    cancelling: [tr("取消中", "Cancelling"), "badge-warning"],
    completed: [tr("已完成", "Completed"), "badge-success"],
    failed: [tr("失败", "Failed"), "badge-danger"],
    cancelled: [tr("已取消", "Cancelled"), "badge-neutral"],
    interrupted: [tr("已中断", "Interrupted"), "badge-warning"],
  };
  const [label, cls] = map[status] || [status, "badge-neutral"];
  return `<span class="badge ${cls}">${esc(label)}</span>`;
}

export function renderModeBadge(mode: string): string {
  if (mode === "read-only") return `<span class="badge badge-neutral">${esc(tr("只读", "Read-only"))}</span>`;
  return `<span class="badge badge-success">${esc(tr("允许写入", "Workspace Write"))}</span>`;
}

/** Strip raw Markdown markup for single-line summary previews (raw content stays intact in Drawer). */
export function cleanSummaryPreview(raw: string | null | undefined): string {
  if (!raw) return "—";
  return raw
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/[*_`#>~]+/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

/** Extract clean, human-readable error message from backend/Codex exceptions without losing truth. */
export function summarizeError(raw: string | null | undefined): string {
  if (!raw) return "";
  let cleaned = raw.trim();
  const msgMatch = cleaned.match(/['"]message['"]\s*:\s*['"]([^'"]+)['"]/);
  if (msgMatch && msgMatch[1]) {
    cleaned = msgMatch[1].replace(/\s*\(https?:\/\/[^)]+\)/g, "").trim();
  }
  const lower = cleaned.toLowerCase();
  if (lower.includes("usage limit") || lower.includes("rate limit") || lower.includes("quota")) {
    return `${tr("额度不足：", "Quota exhausted: ")}${cleaned}`;
  }
  if (lower.includes("timed out") || lower.includes("timeout")) {
    return `${tr("执行超时：", "Timed out: ")}${cleaned}`;
  }
  if (lower.includes("locked")) {
    return `${tr("工作区已锁定：", "Workspace locked: ")}${cleaned}`;
  }
  if (lower.includes("allowlist") || lower.includes("outside workspace")) {
    return `${tr("权限受限：", "Permission restricted: ")}${cleaned}`;
  }
  return cleaned;
}

export function formatShortTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 19).replace("T", " ");
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function formatTimelineStamp(iso: string | null | undefined): string {
  if (!iso) return "-- --:--:--";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(5, 19).replace("T", " ");
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

export function formatResetCountdown(raw: string | number | null | undefined): string {
  if (raw == null || raw === "") return "";
  let date: Date | null = null;
  if (typeof raw === "number") {
    date = new Date(raw > 1e12 ? raw : raw * 1000);
  } else {
    const n = Number(raw);
    date = !Number.isNaN(n) && n > 1e8 ? new Date(n > 1e12 ? n : n * 1000) : new Date(raw);
  }
  if (!date || Number.isNaN(date.getTime()) || date.getUTCFullYear() <= 1971) return "";
  const diffMs = date.getTime() - Date.now();
  if (diffMs <= 0) return tr("即将重置", "Resets soon");
  const mins = Math.floor(diffMs / 60000);
  const hours = Math.floor(mins / 60);
  const days = Math.floor(hours / 24);
  if (days >= 1) return tr(`${days}天${hours % 24}小时后重置`, `Resets in ${days}d ${hours % 24}h`);
  if (hours >= 1) return tr(`${hours}小时${mins % 60}分后重置`, `Resets in ${hours}h ${mins % 60}m`);
  return tr(`${Math.max(1, mins)}分钟后重置`, `Resets in ${Math.max(1, mins)}m`);
}

export function renderCopyBtn(text: string, title?: string): string {
  const label = title || tr("复制", "Copy");
  return `<button class="icon-btn" type="button" data-action="copy-text" data-copy="${esc(text)}" title="${esc(label)}" aria-label="${esc(label)}">${ICONS.copy}</button>`;
}

export function renderEmptyState(message: string): string {
  return `<div class="empty-state-box">${esc(message)}</div>`;
}

export function renderLoadingSkeleton(lines = 3): string {
  return `<div class="kv-list">${Array.from({ length: lines }, (_, i) => `<div class="skeleton" style="width:${92 - i * 14}%"></div>`).join("")}</div>`;
}
