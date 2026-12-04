/** Framed Official Agent Logo Avatar component (Crew spec §3).
 *
 * Official unmodified vendor assets:
 * - Antigravity: official agy logo.svg
 * - Codex: official OpenAI blossom-black.svg
 * - Claude Code: official Anthropic claude-app 64px PNG
 * - WorkBuddy: neutral monogram placeholder ("WB") until official brand SVG/PNG is provided (never fabricated)
 * - Custom API: neutral model node icon or initials inside the identical framed container
 */

import antigravitySvg from "../../assets/agents/antigravity.svg";
import claudePng from "../../assets/agents/claude.png";
import codexSvg from "../../assets/agents/codex.svg";
import workbuddyPng from "../../assets/agents/workbuddy.png";
import { tr } from "../../i18n.js";
import { esc } from "../common.js";

export type AvatarSize = "xs" | "sm" | "md" | "lg" | "xl";
export type AvatarStatus = "online" | "offline" | "error" | "none";

const GENERIC_API_NODE_SVG = `<svg viewBox="0 0 24 24" fill="none" stroke="#171717" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M12 3v4M12 17v4M3 12h4M17 12h4M5.6 5.6l2.8 2.8M15.6 15.6l2.8 2.8M18.4 5.6l-2.8 2.8M8.4 15.6l-2.8 2.8"/></svg>`;

function svgToDataUri(svgText: string): string {
  return `data:image/svg+xml;utf8,${encodeURIComponent(svgText.trim())}`;
}

const OFFICIAL_LOGOS: Record<string, { src: string; alt: string }> = {
  antigravity: { src: svgToDataUri(antigravitySvg), alt: "Antigravity" },
  codex: { src: svgToDataUri(codexSvg), alt: "Codex" },
  claude: { src: claudePng, alt: "Claude Code" },
  workbuddy: { src: workbuddyPng, alt: "WorkBuddy" },
};

function initialsFor(name: string, agentId: string): string {
  if (agentId === "workbuddy") return "WB";
  const clean = (name || agentId || "?").replace(/^api_/i, "").trim();
  const parts = clean.split(/[\s_-]+/).filter(Boolean);
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
  return clean.slice(0, 2).toUpperCase();
}

export function renderAgentAvatar(params: {
  agentId: string;
  displayName?: string;
  agentKind?: "cli" | "api";
  providerType?: string | null;
  size?: AvatarSize;
  status?: AvatarStatus;
  stacked?: boolean;
}): string {
  const {
    agentId,
    displayName = agentId,
    agentKind = "cli",
    providerType,
    size = "lg",
    status = "none",
    stacked = false,
  } = params;

  const key = (agentId || "").toLowerCase();
  const official = OFFICIAL_LOGOS[key];

  let innerHtml = "";
  let extraTitle = "";

  if (official) {
    innerHtml = `<img src="${official.src}" alt="${esc(official.alt)}" draggable="false" />`;
  } else if (agentKind === "api" && providerType === "anthropic") {
    innerHtml = `<img src="${claudePng}" alt="Anthropic" draggable="false" />`;
  } else if (agentKind === "api") {
    innerHtml = `<span class="avatar-node-icon" aria-hidden="true">${GENERIC_API_NODE_SVG}</span>`;
  } else {
    // Neutral monogram placeholder (e.g. WorkBuddy pending official SVG/PNG asset)
    const mono = initialsFor(displayName, key);
    innerHtml = `<span class="avatar-monogram" aria-hidden="true">${esc(mono)}</span>`;
    if (key === "workbuddy") {
      extraTitle = tr("（官方 Logo 待补齐）", " (official logo pending)");
    }
  }

  const statusLabel =
    status === "online"
      ? tr("在线", "Online")
      : status === "error"
        ? tr("异常", "Error")
        : status === "offline"
          ? tr("离线", "Offline")
          : "";
  const titleAttr = `${displayName}${extraTitle}${statusLabel ? ` · ${statusLabel}` : ""}`;

  return `
    <span class="agent-avatar-wrap ${stacked ? "stacked" : ""}" title="${esc(titleAttr)}">
      <span class="agent-avatar agent-avatar-${size}">
        ${innerHtml}
      </span>
      ${
        status !== "none"
          ? `<span class="avatar-status-dot status-${status}" role="img" aria-label="${esc(statusLabel)}"></span>`
          : ""
      }
    </span>
  `;
}
