/** Lightweight bilingual (Simplified Chinese / English) runtime i18n for MCP Bridge Console. */

export type Lang = "zh" | "en";

const STORAGE_KEY = "mcp_bridge_lang";

function loadInitialLang(): Lang {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved === "en" || saved === "zh") return saved;
  } catch {
    // Ignore storage restriction inside sandboxed MCP App webviews.
  }
  return "zh";
}

let currentLang: Lang = loadInitialLang();

export function getLang(): Lang {
  return currentLang;
}

export function applyDocumentLang(): void {
  if (typeof document !== "undefined") {
    document.documentElement.lang = currentLang === "zh" ? "zh-CN" : "en";
    document.title = currentLang === "zh" ? "双向 AI 协作工作台 · MCP Bridge" : "MCP Bridge · Bidirectional AI Console";
  }
}

export function setLang(lang: Lang): void {
  currentLang = lang;
  try {
    window.localStorage.setItem(STORAGE_KEY, lang);
  } catch {
    // Ignore storage restriction inside sandboxed webviews.
  }
  applyDocumentLang();
}

export function toggleLang(): Lang {
  setLang(currentLang === "zh" ? "en" : "zh");
  return currentLang;
}

/** Return localized string for the active language (Simplified Chinese / English). */
export function tr(zh: string, en: string): string {
  return currentLang === "zh" ? zh : en;
}
