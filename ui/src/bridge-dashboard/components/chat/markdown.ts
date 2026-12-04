/** Safe, readable Markdown renderer for Crew Agent messages (headings, lists, tables, copyable code blocks, @mentions). */

import { tr } from "../../i18n.js";
import { ICONS } from "../../icons.js";
import { esc } from "../common.js";

function renderInline(raw: string): string {
  let html = esc(raw);
  html = html.replace(/`([^`]+)`/g, '<code class="md-inline-code">$1</code>');
  html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  html = html.replace(/(^|[\s(（])(@[A-Za-z0-9][A-Za-z0-9_-]{0,23})/g, '$1<span class="mention-inline">$2</span>');
  return html;
}

function isTableDivider(line: string): boolean {
  return /^\|?(\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?$/.test(line.trim());
}

function splitTableRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((c) => c.trim());
}

export function renderChatMarkdown(source: string): string {
  const text = (source || "").replace(/\r\n/g, "\n").trim();
  if (!text) return "";

  const segments = text.split(/```/);
  const parts: string[] = [];

  segments.forEach((seg, idx) => {
    if (idx % 2 === 1) {
      const nl = seg.indexOf("\n");
      const lang = nl >= 0 ? seg.slice(0, nl).trim() : "";
      const code = (nl >= 0 ? seg.slice(nl + 1) : seg).replace(/\n$/, "");
      parts.push(`
        <div class="md-codeblock">
          <div class="md-codeblock-head">
            <span class="mono">${esc(lang || "code")}</span>
            <button class="btn btn-ghost btn-sm" type="button" data-action="copy-text" data-copy="${esc(code)}" title="${esc(tr("复制代码", "Copy code"))}">
              ${ICONS.copy}
              <span>${esc(tr("复制", "Copy"))}</span>
            </button>
          </div>
          <pre class="md-pre"><code>${esc(code)}</code></pre>
        </div>
      `);
      return;
    }

    const lines = seg.split("\n");
    let i = 0;
    let para: string[] = [];
    let ulItems: string[] = [];
    let olItems: string[] = [];

    const flushPara = () => {
      if (!para.length) return;
      parts.push(`<p class="md-p">${para.map(renderInline).join("<br/>")}</p>`);
      para = [];
    };
    const flushUl = () => {
      if (!ulItems.length) return;
      parts.push(`<ul class="md-list">${ulItems.map((it) => `<li>${renderInline(it)}</li>`).join("")}</ul>`);
      ulItems = [];
    };
    const flushOl = () => {
      if (!olItems.length) return;
      parts.push(`<ol class="md-list">${olItems.map((it) => `<li>${renderInline(it)}</li>`).join("")}</ol>`);
      olItems = [];
    };
    const flushAll = () => {
      flushPara();
      flushUl();
      flushOl();
    };

    while (i < lines.length) {
      const line = lines[i];
      const trimmed = line.trim();
      if (!trimmed) {
        flushAll();
        i++;
        continue;
      }

      // Markdown table
      if (trimmed.includes("|") && i + 1 < lines.length && isTableDivider(lines[i + 1])) {
        flushAll();
        const headers = splitTableRow(trimmed);
        i += 2;
        const rows: string[][] = [];
        while (i < lines.length && lines[i].trim().includes("|")) {
          rows.push(splitTableRow(lines[i]));
          i++;
        }
        parts.push(`
          <div class="table-wrap md-table-wrap">
            <table>
              <thead><tr>${headers.map((h) => `<th>${renderInline(h)}</th>`).join("")}</tr></thead>
              <tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${renderInline(c)}</td>`).join("")}</tr>`).join("")}</tbody>
            </table>
          </div>
        `);
        continue;
      }

      const h = trimmed.match(/^(#{1,3})\s+(.+)$/);
      if (h) {
        flushAll();
        parts.push(`<div class="md-heading md-h${h[1].length}">${renderInline(h[2])}</div>`);
        i++;
        continue;
      }

      const ul = trimmed.match(/^[-*+]\s+(.+)$/);
      if (ul) {
        flushPara();
        flushOl();
        ulItems.push(ul[1]);
        i++;
        continue;
      }

      const ol = trimmed.match(/^\d+\.\s+(.+)$/);
      if (ol) {
        flushPara();
        flushUl();
        olItems.push(ol[1]);
        i++;
        continue;
      }

      flushUl();
      flushOl();
      para.push(trimmed);
      i++;
    }
    flushAll();
  });

  return `<div class="md-content">${parts.join("")}</div>`;
}
