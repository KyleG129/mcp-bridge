/** Round 3 Refined Design System: Clear typography scale, wide centered canvas, restrained neutral tokens. */

export const APP_STYLES = `
:root {
  /* 页面与表面 */
  --app-bg: #ffffff;
  --sidebar-bg: #f9f9f9;
  --surface: #ffffff;
  --surface-secondary: #f7f7f8;
  --surface-hover: #f1f1f2;

  /* 文字颜色（精确遵循规范） */
  --text-primary: #202123;
  --text-secondary: #5f6368;
  --text-muted: #777d84;
  --text-disabled: #9aa0a6;
  --text-inverse: #ffffff;

  /* 边框 */
  --border-subtle: #e7e7e9;
  --border-hover: #d5d5d8;

  /* 品牌主色：克制中性深色 */
  --accent: #202123;
  --accent-hover: #343541;
  --accent-soft: #f1f1f2;

  /* 语义状态色 */
  --success: #16845b;
  --success-bg: #eaf6f0;
  --warning: #a66a12;
  --warning-bg: #fff5df;
  --danger: #c43d3d;
  --danger-bg: #fff0f0;
  --danger-track: #f8dada;
  --info: #2563a6;
  --info-bg: #edf5ff;

  /* 字体家族 */
  --font-sans: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
  --font-mono: "SFMono-Regular", Consolas, "Liberation Mono", monospace;

  /* 字号系统 */
  --fs-page-title: 26px;
  --fs-section-title: 17px;
  --fs-card-title: 16px;
  --fs-body: 14px;
  --fs-body-sm: 13px;
  --fs-metric: 22px;
  --fs-quota-pct: 15px;
  --fs-caption: 12px;
  --fs-mono: 12.5px;

  /* 间距与尺寸 Token */
  --sidebar-width: 232px;
  --topbar-height: 54px;
  --content-max-width: 1320px;
  --page-gutter: 32px;
  --section-gap: 30px;
  --card-gap: 18px;
  --card-pad: 20px;

  /* 圆角与阴影 */
  --radius-sm: 6px;
  --radius-md: 8px;
  --radius-card: 12px;
  --shadow-popover: 0 10px 28px rgba(0, 0, 0, 0.10), 0 1px 3px rgba(0, 0, 0, 0.06);
  --focus-ring: 0 0 0 2px #ffffff, 0 0 0 4px #2563a6;
}

@media (min-width: 1600px) {
  :root {
    --content-max-width: 1360px;
  }
}

* { box-sizing: border-box; }

html, body {
  margin: 0;
  padding: 0;
  min-height: 100%;
  background: var(--app-bg);
  color: var(--text-primary);
  font-family: var(--font-sans);
  font-size: var(--fs-body);
  line-height: 1.55;
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;
}

button, input, select, textarea {
  font-family: var(--font-sans);
  font-size: var(--fs-body);
  color: var(--text-primary);
}

button:focus-visible,
input:focus-visible,
select:focus-visible,
textarea:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.mono {
  font-family: var(--font-mono);
  font-size: var(--fs-mono);
  line-height: 1.5;
}

.num {
  font-variant-numeric: tabular-nums;
}

.icon {
  flex-shrink: 0;
  display: inline-block;
  vertical-align: middle;
}

/* ===== 应用主骨架（左侧固定导航 + 右侧可用空间内居中） ===== */
.app-shell {
  display: flex;
  min-height: 100vh;
  background: var(--app-bg);
}

.sidebar {
  width: var(--sidebar-width);
  flex: 0 0 var(--sidebar-width);
  background: var(--sidebar-bg);
  border-right: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
  position: sticky;
  top: 0;
  height: 100vh;
  z-index: 20;
}

.sidebar-header {
  height: var(--topbar-height);
  padding: 0 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.brand-btn {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  padding: 4px 4px 4px 2px;
  cursor: pointer;
  color: var(--text-primary);
  font-weight: 600;
  font-size: 15px;
  letter-spacing: -0.01em;
}

.brand-badge {
  width: 28px;
  height: 28px;
  border-radius: 7px;
  background: var(--accent);
  color: var(--text-inverse);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.sidebar-cta {
  padding: 6px 12px 14px;
}

.sidebar-cta .btn-primary {
  width: 100%;
  justify-content: center;
  height: 36px;
}

.sidebar-nav {
  flex: 1;
  overflow-y: auto;
  padding: 2px 10px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.nav-item {
  height: 40px;
  padding: 0 12px;
  border: 0;
  border-radius: var(--radius-md);
  background: transparent;
  color: var(--text-secondary);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  cursor: pointer;
  font-size: 14px;
  font-weight: 500;
  text-align: left;
  transition: background 120ms ease, color 120ms ease;
}

.nav-item-main {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.nav-item:hover {
  background: var(--surface-hover);
  color: var(--text-primary);
}

.nav-item.active {
  background: #ececef;
  color: var(--text-primary);
  font-weight: 600;
}

.nav-count {
  font-size: 12px;
  padding: 1px 7px;
  border-radius: 999px;
  background: #e4e4e7;
  color: var(--text-primary);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.nav-count.warn {
  background: var(--warning-bg);
  color: var(--warning);
}

.sidebar-footer {
  border-top: 1px solid var(--border-subtle);
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.sidebar-footer-title {
  font-size: 12px;
  color: var(--text-muted);
  font-weight: 600;
}

.agent-mini-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13px;
  color: var(--text-primary);
}

.agent-mini-left {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

/* 右侧主区域 */
.main-col {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.topbar {
  height: var(--topbar-height);
  padding: 0 var(--page-gutter);
  border-bottom: 1px solid var(--border-subtle);
  background: var(--surface);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  position: sticky;
  top: 0;
  z-index: 10;
}

.topbar-left {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.menu-btn {
  display: none;
  width: 34px;
  height: 34px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-subtle);
  background: var(--surface);
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
.menu-btn:hover { background: var(--surface-hover); }

.breadcrumb {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--text-secondary);
}
.breadcrumb-current {
  color: var(--text-primary);
  font-weight: 600;
}

.topbar-right {
  display: flex;
  align-items: center;
  gap: 14px;
}

.sync-meta {
  font-size: 12.5px;
  color: var(--text-muted);
  white-space: nowrap;
}

/* 主内容在侧边栏右侧的可用空间中居中 */
.main-scroll {
  flex: 1;
  padding: 26px 0 48px;
}

.main-inner {
  width: min(calc(100% - 2 * var(--page-gutter)), var(--content-max-width));
  margin-inline: auto;
  display: flex;
  flex-direction: column;
  gap: var(--section-gap);
}

/* ===== 页面与区块标题层级 ===== */
.page-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.page-title {
  margin: 0;
  font-size: var(--fs-page-title);
  font-weight: 650;
  letter-spacing: -0.02em;
  line-height: 1.3;
  color: var(--text-primary);
  text-wrap: balance;
}

.page-subtitle {
  margin: 6px 0 0;
  font-size: var(--fs-body);
  color: var(--text-secondary);
  line-height: 1.5;
}

.page-head-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.section {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.section-title {
  margin: 0;
  font-size: var(--fs-section-title);
  font-weight: 600;
  line-height: 1.4;
  color: var(--text-primary);
  letter-spacing: -0.01em;
}

.section-sub {
  font-size: var(--fs-body-sm);
  color: var(--text-muted);
}

/* ===== 紧凑协作关系条（唯一主控切换入口） ===== */
.collab-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 14px 20px;
  background: var(--surface-secondary);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-card);
}

.collab-bar-main {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.collab-route {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  font-size: 14.5px;
  color: var(--text-primary);
}

.collab-meta {
  font-size: var(--fs-body-sm);
  color: var(--text-secondary);
}

/* ===== 按钮规范（Primary 36px / Secondary 34-36px / Text 32px / Icon 32px） ===== */
.btn {
  height: 36px;
  padding: 0 14px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-hover);
  background: var(--surface);
  color: var(--text-primary);
  font-size: 13.5px;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  white-space: nowrap;
  transition: background 120ms ease, border-color 120ms ease, opacity 120ms ease;
}
.btn:hover:not(:disabled) {
  background: var(--surface-hover);
  border-color: #c2c2c8;
}
.btn:disabled {
  opacity: 0.45;
  color: var(--text-disabled);
  cursor: not-allowed;
}

.btn-primary {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--text-inverse);
}
.btn-primary:hover:not(:disabled) {
  background: var(--accent-hover);
  border-color: var(--accent-hover);
}

.btn-danger {
  background: var(--surface);
  border-color: #e6b6b6;
  color: var(--danger);
}
.btn-danger:hover:not(:disabled) {
  background: var(--danger-bg);
  border-color: var(--danger);
}

.btn-ghost {
  height: 32px;
  padding: 0 10px;
  border-color: transparent;
  background: transparent;
  color: var(--text-secondary);
  font-size: 13px;
}
.btn-ghost:hover:not(:disabled) {
  background: var(--surface-hover);
  color: var(--text-primary);
}

.btn-sm {
  height: 34px;
  padding: 0 12px;
  font-size: 13px;
}

.icon-btn {
  width: 32px;
  height: 32px;
  padding: 0;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background 120ms ease, color 120ms ease;
}
.icon-btn:hover {
  background: var(--surface-hover);
  color: var(--text-primary);
}

/* ===== 状态标签（克制浅底 + 深字，避免大量黑色实心块） ===== */
.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  display: inline-block;
  flex-shrink: 0;
}
.dot-success { background: var(--success); }
.dot-danger { background: var(--danger); }
.dot-muted { background: var(--text-muted); }

.badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 12.5px;
  font-weight: 500;
  line-height: 1.45;
  white-space: nowrap;
}
.badge-neutral { background: var(--surface-hover); color: var(--text-secondary); }
.badge-leader { background: var(--info-bg); color: var(--info); font-weight: 600; }
.badge-success { background: var(--success-bg); color: var(--success); }
.badge-warning { background: var(--warning-bg); color: var(--warning); }
.badge-danger { background: var(--danger-bg); color: var(--danger); }
.badge-info { background: var(--info-bg); color: var(--info); }

/* ===== 卡片基类（轻边框、无阴影、Hover 边框轻微加深） ===== */
.card {
  background: var(--surface);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-card);
  padding: var(--card-pad);
  box-shadow: none;
  transition: border-color 140ms ease;
}
.card:hover {
  border-color: var(--border-hover);
}

/* ===== 4.1 Agent 状态区（纯 Agent 自身信息，对称轻盈） ===== */
.agent-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--card-gap);
  align-items: start;
}

.agent-card {
  background: var(--surface);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-card);
  padding: 20px 22px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  transition: border-color 140ms ease;
}
.agent-card:hover {
  border-color: var(--border-hover);
}

.agent-card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.agent-name-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.agent-name {
  margin: 0;
  font-size: var(--fs-card-title);
  font-weight: 600;
  line-height: 1.4;
  color: var(--text-primary);
}

.agent-version {
  font-size: var(--fs-body-sm);
  color: var(--text-secondary);
  margin-top: 2px;
}

.agent-badges {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.agent-spec-row {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(0, 0.85fr);
  gap: 16px;
  padding: 12px 14px;
  background: var(--surface-secondary);
  border-radius: var(--radius-md);
}

.meta-label {
  font-size: var(--fs-caption);
  color: var(--text-muted);
  margin-bottom: 3px;
}

.meta-value {
  font-size: var(--fs-body);
  font-weight: 500;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.agent-card-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.card-foot-meta {
  font-size: var(--fs-body-sm);
  color: var(--text-muted);
}

/* ===== 4.3 独立模型额度区（自适应 2 列网格，不造空卡片） ===== */
.quota-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--card-gap);
  align-items: start;
}

.quota-card {
  background: var(--surface);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-card);
  padding: var(--card-pad);
  display: flex;
  flex-direction: column;
  gap: 16px;
  transition: border-color 140ms ease;
}
.quota-card:hover {
  border-color: var(--border-hover);
}

.quota-card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.quota-card-title {
  margin: 0;
  font-size: var(--fs-card-title);
  font-weight: 600;
  line-height: 1.4;
  color: var(--text-primary);
}

.quota-card-owner {
  font-size: var(--fs-body-sm);
  color: var(--text-secondary);
  margin-top: 2px;
}

.quota-meters-stack {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.quota-item {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.quota-item-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 10px;
}

.quota-item-label {
  font-size: var(--fs-body);
  font-weight: 500;
  color: var(--text-primary);
}

.quota-item-right {
  display: inline-flex;
  align-items: baseline;
  gap: 8px;
}

.quota-pct {
  font-size: var(--fs-quota-pct);
  font-weight: 600;
  color: var(--text-primary);
  font-variant-numeric: tabular-nums;
}
.quota-pct.warn { color: var(--warning); }
.quota-pct.danger { color: var(--danger); }

.quota-state-text {
  font-size: var(--fs-caption);
  font-weight: 600;
}
.quota-state-text.warn { color: var(--warning); }
.quota-state-text.danger { color: var(--danger); }

.quota-track {
  height: 8px;
  background: #ececef;
  border-radius: 999px;
  overflow: hidden;
}
.quota-track.exhausted {
  background: var(--danger-track);
}

.quota-fill {
  height: 100%;
  border-radius: 999px;
  background: var(--accent);
  transition: width 240ms ease;
}
.quota-fill.ok { background: var(--success); }
.quota-fill.warn { background: var(--warning); }
.quota-fill.danger { background: var(--danger); }

.quota-item-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: var(--fs-body-sm);
  color: var(--text-secondary);
}

.quota-hint {
  font-size: var(--fs-caption);
  color: var(--text-secondary);
  padding-top: 10px;
  border-top: 1px solid var(--border-subtle);
}

/* ===== 7. 工作区与任务摘要 ===== */
.overview-split {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.35fr);
  gap: var(--card-gap);
  align-items: start;
}

.ws-hero-name {
  margin: 0;
  font-size: 18px;
  font-weight: 600;
  color: var(--text-primary);
}

.kv-list {
  display: flex;
  flex-direction: column;
  gap: 11px;
}

.kv-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  font-size: var(--fs-body);
}

.kv-key { color: var(--text-secondary); flex-shrink: 0; }
.kv-val {
  color: var(--text-primary);
  min-width: 0;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.path-inline {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 340px;
}

/* 关键数值统计条 */
.stat-strip {
  display: flex;
  align-items: center;
  gap: 28px;
  flex-wrap: wrap;
}

.stat-item {
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.stat-label { font-size: var(--fs-body-sm); color: var(--text-secondary); }
.stat-num {
  font-size: var(--fs-metric);
  font-weight: 600;
  line-height: 1.2;
  color: var(--text-primary);
}
.stat-num.danger { color: var(--danger); }
.stat-num.warning { color: var(--warning); }
.stat-num.success { color: var(--success); }

/* 列表行与数据表 */
.list-clean {
  border-top: 1px solid var(--border-subtle);
}

.list-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 14px 6px;
  border-bottom: 1px solid var(--border-subtle);
  transition: background 120ms ease;
}
.list-row:hover { background: var(--surface-secondary); }

.list-row-main {
  min-width: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.list-row-top {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.list-row-sub {
  font-size: 13.5px;
  color: var(--text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.table-wrap {
  overflow-x: auto;
  border-top: 1px solid var(--border-subtle);
}

table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--fs-body);
}

th {
  text-align: left;
  padding: 11px 12px;
  font-size: var(--fs-body-sm);
  font-weight: 600;
  color: var(--text-secondary);
  border-bottom: 1px solid var(--border-subtle);
  white-space: nowrap;
}

td {
  padding: 13px 12px;
  border-bottom: 1px solid var(--border-subtle);
  vertical-align: middle;
  color: var(--text-primary);
}

tbody tr:hover td { background: var(--surface-secondary); }

.cell-ellipsis {
  max-width: 300px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.err-text { color: var(--danger); }
.muted { color: var(--text-secondary); }
.subtle { color: var(--text-muted); }

.empty-state-box {
  padding: 16px 18px;
  border-radius: var(--radius-md);
  background: var(--surface-secondary);
  border: 1px solid var(--border-subtle);
  font-size: var(--fs-body);
  color: var(--text-secondary);
}

.error-banner {
  padding: 12px 16px;
  border-radius: var(--radius-md);
  background: var(--danger-bg);
  border: 1px solid #f2c8c8;
  color: var(--danger);
  font-size: var(--fs-body-sm);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.skeleton {
  height: 14px;
  border-radius: 6px;
  background: linear-gradient(90deg, #f2f2f4 25%, #e8e8ec 50%, #f2f2f4 75%);
  background-size: 200% 100%;
  animation: shimmer 1.4s infinite;
}
@keyframes shimmer {
  0% { background-position: 200% 0; }
  100% { background-position: -200% 0; }
}

/* Git 变更审查双栏 */
.diff-layout {
  display: grid;
  grid-template-columns: 260px minmax(0, 1fr);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-card);
  overflow: hidden;
  min-height: 460px;
}

.diff-files {
  background: var(--sidebar-bg);
  border-right: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
}

.diff-files-head {
  padding: 12px 14px;
  font-size: var(--fs-body-sm);
  font-weight: 600;
  color: var(--text-secondary);
  border-bottom: 1px solid var(--border-subtle);
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.diff-file-list {
  flex: 1;
  overflow-y: auto;
  padding: 6px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.diff-file-btn {
  border: 0;
  background: transparent;
  border-radius: var(--radius-sm);
  padding: 8px 10px;
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  text-align: left;
  width: 100%;
  color: var(--text-primary);
}
.diff-file-btn:hover { background: var(--surface-hover); }
.diff-file-btn.active { background: #ececef; font-weight: 600; }

.file-code {
  width: 18px;
  text-align: center;
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 700;
  flex-shrink: 0;
}
.file-code.A { color: var(--success); }
.file-code.M { color: var(--info); }
.file-code.D { color: var(--danger); }

.diff-pane {
  display: flex;
  flex-direction: column;
  min-width: 0;
  background: var(--surface);
}

.diff-pane-head {
  padding: 10px 16px;
  border-bottom: 1px solid var(--border-subtle);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.diff-body {
  flex: 1;
  overflow: auto;
  padding: 10px 0;
  font-family: var(--font-mono);
  font-size: var(--fs-mono);
  line-height: 1.55;
}

.diff-line {
  padding: 0 16px;
  white-space: pre;
  min-height: 20px;
}
.diff-line.add { background: #eefaf3; color: #14532d; }
.diff-line.del { background: #fef1f1; color: #991b1b; }
.diff-line.hunk { background: var(--surface-secondary); color: var(--info); padding-top: 3px; padding-bottom: 3px; }
.diff-line.meta { color: var(--text-secondary); font-weight: 600; }

.diff-split-table {
  width: 100%;
  border-collapse: collapse;
  font-family: var(--font-mono);
  font-size: 12.5px;
}
.diff-split-table td {
  padding: 1px 10px;
  border-bottom: 0;
  white-space: pre-wrap;
  word-break: break-all;
  width: 50%;
  vertical-align: top;
}
.diff-split-table td.left { border-right: 1px solid var(--border-subtle); }
.diff-split-table td.add { background: #eefaf3; color: #14532d; }
.diff-split-table td.del { background: #fef1f1; color: #991b1b; }

/* 审批与审计时间线 */
.subtabs {
  display: inline-flex;
  gap: 3px;
  padding: 3px;
  background: var(--surface-secondary);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
}

.subtab {
  border: 0;
  background: transparent;
  padding: 6px 14px;
  border-radius: 6px;
  font-size: var(--fs-body-sm);
  font-weight: 500;
  color: var(--text-secondary);
  cursor: pointer;
}
.subtab:hover { color: var(--text-primary); }
.subtab.active {
  background: var(--surface);
  color: var(--text-primary);
  font-weight: 600;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.06);
}

.filter-pills {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.filter-pill {
  border: 1px solid var(--border-subtle);
  background: var(--surface);
  color: var(--text-secondary);
  border-radius: 999px;
  padding: 5px 13px;
  font-size: var(--fs-body-sm);
  font-weight: 500;
  cursor: pointer;
  transition: background 120ms ease, color 120ms ease;
}
.filter-pill:hover { background: var(--surface-hover); color: var(--text-primary); }
.filter-pill.active {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--text-inverse);
}

.timeline {
  border-top: 1px solid var(--border-subtle);
}

.timeline-item {
  display: grid;
  grid-template-columns: 128px minmax(0, 1fr) auto;
  gap: 10px 16px;
  padding: 14px 6px;
  border-bottom: 1px solid var(--border-subtle);
  align-items: start;
  transition: background 120ms ease;
}
.timeline-item:hover { background: var(--surface-secondary); }

.timeline-time {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--text-muted);
  padding-top: 2px;
  white-space: nowrap;
}

.timeline-title {
  font-size: var(--fs-body);
  font-weight: 600;
  color: var(--text-primary);
}

.timeline-summary {
  font-size: var(--fs-body-sm);
  color: var(--text-secondary);
  margin-top: 3px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.json-box {
  margin-top: 8px;
  padding: 12px 14px;
  background: var(--surface-secondary);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  font-family: var(--font-mono);
  font-size: 12.5px;
  overflow-x: auto;
  white-space: pre-wrap;
  word-break: break-word;
  color: var(--text-primary);
}

/* 表单控件 */
.form-stack {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.field label {
  font-size: var(--fs-body-sm);
  font-weight: 500;
  color: var(--text-primary);
}

.input, .select, .textarea {
  width: 100%;
  border: 1px solid var(--border-hover);
  border-radius: var(--radius-md);
  background: var(--surface);
  color: var(--text-primary);
  padding: 0 12px;
  transition: border-color 120ms ease;
}

.input, .select { height: 38px; }
.textarea {
  min-height: 108px;
  padding: 10px 12px;
  resize: vertical;
  line-height: 1.55;
}

.input:hover, .select:hover, .textarea:hover { border-color: #b4b4bc; }
.input:focus, .select:focus, .textarea:focus { border-color: var(--accent); }

/* 弹窗 Dialog 与 右侧 Drawer */
.backdrop {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.34);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  z-index: 50;
}

.dialog {
  width: 100%;
  max-width: 480px;
  background: var(--surface);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-card);
  box-shadow: var(--shadow-popover);
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.dialog-lg { max-width: 560px; }

.dialog-head {
  padding: 16px 20px;
  border-bottom: 1px solid var(--border-subtle);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.dialog-title {
  margin: 0;
  font-size: var(--fs-card-title);
  font-weight: 600;
}

.dialog-body {
  padding: 20px;
  overflow-y: auto;
  max-height: 70vh;
}

.dialog-foot {
  padding: 14px 20px;
  border-top: 1px solid var(--border-subtle);
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  background: var(--surface-secondary);
}

.drawer-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.28);
  display: flex;
  justify-content: flex-end;
  z-index: 45;
}

.drawer {
  width: min(540px, 94vw);
  height: 100%;
  background: var(--surface);
  border-left: 1px solid var(--border-subtle);
  box-shadow: var(--shadow-popover);
  display: flex;
  flex-direction: column;
}

.drawer-body {
  flex: 1;
  overflow-y: auto;
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.toast {
  position: fixed;
  bottom: 24px;
  right: 24px;
  padding: 10px 16px;
  border-radius: var(--radius-md);
  background: var(--accent);
  color: var(--text-inverse);
  font-size: var(--fs-body-sm);
  box-shadow: var(--shadow-popover);
  z-index: 60;
}
.toast.err { background: var(--danger); }

/* ===== 响应式断点（统一全路由） ===== */
@media (max-width: 1599px) {
  :root { --page-gutter: 28px; }
}

@media (max-width: 1365px) {
  :root {
    --page-gutter: 22px;
    --card-gap: 16px;
  }
}

/* 768–1099px：保留左侧导航，双列在空间不足时优雅切单列 */
@media (max-width: 1099px) {
  :root {
    --sidebar-width: 212px;
    --page-gutter: 20px;
    --card-gap: 16px;
  }
  .overview-split { grid-template-columns: 1fr; }
  .diff-layout { grid-template-columns: 200px minmax(0, 1fr); }
}

@media (max-width: 960px) {
  .agent-grid, .quota-grid { grid-template-columns: 1fr; }
}

/* < 768px：抽屉导航 + 全单列 */
@media (max-width: 767px) {
  :root { --page-gutter: 16px; }
  .sidebar {
    position: fixed;
    left: 0;
    top: 0;
    bottom: 0;
    width: 240px;
    transform: translateX(-100%);
    transition: transform 180ms ease;
    box-shadow: var(--shadow-popover);
  }
  .sidebar.open { transform: translateX(0); }
  .sidebar-scrim {
    position: fixed;
    inset: 0;
    background: rgba(0, 0, 0, 0.26);
    z-index: 15;
  }
  .menu-btn { display: inline-flex; }
  .agent-grid, .quota-grid, .overview-split, .diff-layout { grid-template-columns: 1fr; }
  .diff-files { border-right: 0; border-bottom: 1px solid var(--border-subtle); max-height: 200px; }
  .timeline-item { grid-template-columns: minmax(0, 1fr); gap: 6px; }
  .path-inline { max-width: 200px; }
}

/* ===== Crew 品牌标志 & Framed Official Agent Avatar (§2 & §3) ===== */
.crew-lockup {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}

.crew-mark,
.crew-app-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
}
.crew-mark svg,
.crew-app-icon svg {
  width: 100%;
  height: 100%;
  display: block;
}

.crew-wordmark {
  font-size: 16px;
  font-weight: 600;
  letter-spacing: -0.02em;
  color: var(--text-primary);
}

.agent-avatar-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
}

.agent-avatar-wrap.stacked {
  margin-left: 0;
}

.agent-avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  border: 1px solid var(--border-subtle);
  background: #ffffff;
  color: #171717;
  box-shadow: 0 1px 1px rgba(0, 0, 0, 0.03);
}

.agent-avatar img {
  object-fit: contain;
  display: block;
}

.agent-avatar-xs { width: 28px; height: 28px; border-radius: 8px; }
.agent-avatar-xs img, .agent-avatar-xs .avatar-node-icon svg { width: 18px; height: 18px; }
.agent-avatar-xs .avatar-monogram { font-size: 10.5px; }

.agent-avatar-sm { width: 30px; height: 30px; border-radius: 8px; }
.agent-avatar-sm img, .agent-avatar-sm .avatar-node-icon svg { width: 19px; height: 19px; }
.agent-avatar-sm .avatar-monogram { font-size: 11px; }

.agent-avatar-md { width: 32px; height: 32px; border-radius: 9px; }
.agent-avatar-md img, .agent-avatar-md .avatar-node-icon svg { width: 20px; height: 20px; }
.agent-avatar-md .avatar-monogram { font-size: 11.5px; }

.agent-avatar-lg { width: 36px; height: 36px; border-radius: 10px; }
.agent-avatar-lg img, .agent-avatar-lg .avatar-node-icon svg { width: 23px; height: 23px; }
.agent-avatar-lg .avatar-monogram { font-size: 12.5px; }

.agent-avatar-xl { width: 48px; height: 48px; border-radius: 12px; }
.agent-avatar-xl img, .agent-avatar-xl .avatar-node-icon svg { width: 30px; height: 30px; }
.agent-avatar-xl .avatar-monogram { font-size: 15px; }

.avatar-node-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.avatar-monogram {
  font-weight: 600;
  letter-spacing: -0.02em;
  color: #3a3d42;
  user-select: none;
}

/* 状态点位于头像右下角外侧，绝不遮挡 Logo 本体 */
.avatar-status-dot {
  position: absolute;
  right: -2px;
  bottom: -2px;
  width: 9px;
  height: 9px;
  border-radius: 50%;
  border: 2px solid var(--surface);
  box-sizing: content-box;
}
.avatar-status-dot.status-online { background: #1c8c62; }
.avatar-status-dot.status-offline { background: #a8adb4; }
.avatar-status-dot.status-error { background: #c43d3d; }

/* ===== Crew 三栏工作台骨架、最近群聊、消息流、Markdown 与 Activity 面板 (§4-§9) ===== */
.sidebar-scroll {
  flex: 1 1 auto;
  overflow-y: auto;
  padding: 0 10px 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.sidebar-group-title {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--text-muted);
  padding: 6px 10px 4px;
  letter-spacing: 0.02em;
}

.sidebar-divider {
  height: 1px;
  background: var(--border-subtle);
  margin: 4px 8px;
}

.room-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.room-item {
  position: relative;
  display: flex;
  align-items: center;
  border-radius: var(--radius-md);
  transition: background 120ms ease;
}
.room-item:hover {
  background: var(--surface-hover);
}
.room-item.active {
  background: var(--accent-soft);
}

.room-item-btn {
  flex: 1 1 auto;
  min-width: 0;
  border: 0;
  background: transparent;
  padding: 7px 10px;
  text-align: left;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.room-item-title-row {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 13.5px;
  font-weight: 500;
  color: var(--text-primary);
}
.room-item.active .room-item-title-row {
  font-weight: 600;
}

.room-star-dot {
  color: #b07d1a;
  display: inline-flex;
  flex-shrink: 0;
}

.room-item-preview {
  font-size: 11.5px;
  color: var(--text-muted);
}

.room-item-actions {
  display: none;
  align-items: center;
  gap: 2px;
  padding-right: 6px;
  flex-shrink: 0;
}
.room-item:hover .room-item-actions,
.room-item:focus-within .room-item-actions {
  display: flex;
}

.room-icon-btn {
  width: 22px;
  height: 22px;
  border: 0;
  border-radius: 5px;
  background: transparent;
  color: var(--text-muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  padding: 0;
}
.room-icon-btn:hover {
  background: rgba(0, 0, 0, 0.06);
  color: var(--text-primary);
}
.room-icon-btn.starred {
  color: #b07d1a;
}

.member-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.agent-member-row {
  width: 100%;
  border: 0;
  border-radius: var(--radius-md);
  background: transparent;
  padding: 5px 6px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  cursor: pointer;
  text-align: left;
  transition: background 120ms ease;
}
.agent-member-row:hover {
  background: var(--surface-hover);
}

.btn-active-subtle {
  background: var(--accent-soft);
  border-color: var(--border-hover);
}

/* 三栏主工作区容器（Chat 页面启用，Activity 折叠时自动扩展聊天区） */
.crew-workspace-body {
  flex: 1 1 auto;
  min-height: 0;
  display: flex;
  overflow: hidden;
  position: relative;
}

.crew-chat-main {
  flex: 1 1 520px;
  min-width: 0;
  display: flex;
  flex-direction: column;
  height: calc(100vh - var(--topbar-height));
  background: var(--app-bg);
}

.crew-chat-shell {
  flex: 1 1 auto;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.room-header {
  flex: 0 0 auto;
  padding: 12px 24px;
  border-bottom: 1px solid var(--border-subtle);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  background: var(--app-bg);
}

.room-header-left {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
  min-width: 0;
}

.room-title-row {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.room-title {
  margin: 0;
  font-size: 19px;
  font-weight: 600;
  letter-spacing: -0.02em;
  color: var(--text-primary);
}

.room-meta-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.avatar-stack {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}

.avatar-overflow-pill {
  margin-left: 4px;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--text-secondary);
  background: var(--surface-secondary);
  border: 1px solid var(--border-subtle);
  border-radius: 6px;
  padding: 1px 6px;
}

.room-header-controls {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.room-ws-select {
  width: auto;
  min-width: 170px;
  max-width: 240px;
  height: 32px;
  padding: 0 10px;
  font-size: 13px;
}

.crew-chat-scroll {
  flex: 1 1 auto;
  overflow-y: auto;
  padding: 24px 24px 16px;
}

.crew-chat-feed {
  max-width: 780px;
  width: 100%;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 22px;
}

.chat-welcome {
  max-width: 580px;
  margin: 56px auto 24px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
}

.chat-welcome-mark {
  width: 56px;
  height: 56px;
  border-radius: 14px;
  border: 1px solid var(--border-subtle);
  background: var(--surface-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.chat-welcome-title {
  margin: 4px 0 0;
  font-size: 21px;
  font-weight: 600;
  letter-spacing: -0.02em;
  color: var(--text-primary);
}

.chat-welcome-sub {
  margin: 0;
  font-size: 14px;
  line-height: 1.65;
  color: var(--text-secondary);
}

.chat-welcome-chips {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
}

.mention-chip {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 34px;
  padding: 0 12px 0 5px;
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  background: var(--surface);
  color: var(--text-primary);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: background 120ms ease, border-color 120ms ease;
}
.mention-chip:hover {
  background: var(--surface-hover);
  border-color: var(--border-hover);
}
.mention-chip .chip-kind {
  font-size: 11px;
  color: var(--text-muted);
  font-weight: 400;
}

.chat-msg-user-row {
  display: flex;
  justify-content: flex-end;
}

.chat-msg-user {
  max-width: min(640px, 85%);
  background: var(--surface-secondary);
  border: 1px solid var(--border-subtle);
  border-radius: 16px 16px 4px 16px;
  padding: 12px 16px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.chat-msg-user-text {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 14.5px;
  line-height: 1.65;
  color: var(--text-primary);
}

.mention-inline {
  display: inline-block;
  padding: 0 6px;
  border-radius: 5px;
  background: var(--accent-soft);
  color: var(--text-primary);
  font-weight: 600;
  font-size: 13px;
}

.chat-msg-meta {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  font-size: 11.5px;
  color: var(--text-muted);
}

/* Agent 消息：自然阅读流（左侧 Framed Official Logo + 右侧干净正文） */
.crew-agent-turn {
  display: flex;
  align-items: flex-start;
  gap: 14px;
}

.crew-agent-avatar-col {
  padding-top: 2px;
  flex: 0 0 auto;
}

.crew-agent-body-col {
  flex: 1 1 auto;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.chat-msg-agent-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.chat-msg-agent-who {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.crew-agent-name {
  font-size: 14.5px;
  font-weight: 600;
  color: var(--text-primary);
}

.crew-agent-prose {
  font-size: 14.5px;
  line-height: 1.7;
  color: var(--text-primary);
}

.md-content {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.md-p { margin: 0; word-break: break-word; }
.md-heading { font-weight: 600; color: var(--text-primary); margin-top: 4px; }
.md-h1 { font-size: 17px; }
.md-h2 { font-size: 15.5px; }
.md-h3 { font-size: 14.5px; }
.md-list { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 4px; }
.md-inline-code {
  font-family: var(--font-mono);
  font-size: 12.5px;
  padding: 1px 5px;
  border-radius: 5px;
  background: var(--surface-secondary);
  border: 1px solid var(--border-subtle);
}
.md-codeblock {
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  overflow: hidden;
  background: var(--surface-secondary);
}
.md-codeblock-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 5px 10px;
  border-bottom: 1px solid var(--border-subtle);
  font-size: 12px;
  color: var(--text-secondary);
}
.md-pre {
  margin: 0;
  padding: 12px 14px;
  overflow-x: auto;
  font-family: var(--font-mono);
  font-size: 12.5px;
  line-height: 1.55;
  color: var(--text-primary);
}
.md-table-wrap { margin: 4px 0; }

.crew-agent-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding-top: 4px;
}

.handoff-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 14px;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-card);
  background: var(--surface-secondary);
  margin-top: 4px;
}

.handoff-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.handoff-title {
  font-size: 13.5px;
  font-weight: 600;
  color: var(--text-primary);
}

.handoff-meta-grid {
  display: flex;
  align-items: center;
  gap: 16px;
  font-size: 12.5px;
  color: var(--text-secondary);
}

.handoff-prompt {
  font-size: 13px;
  color: var(--text-primary);
  white-space: pre-wrap;
  word-break: break-word;
}

.handoff-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 2px;
}

/* Composer 底部固定居中多行输入盒（圆角 20px） */
.crew-composer-dock {
  flex: 0 0 auto;
  padding: 8px 24px 18px;
  background: var(--app-bg);
}

.crew-composer-box {
  position: relative;
  max-width: 780px;
  width: 100%;
  margin: 0 auto;
  background: var(--surface);
  border: 1px solid var(--border-hover);
  border-radius: 20px;
  padding: 12px 14px 10px;
  box-shadow: 0 2px 10px rgba(0, 0, 0, 0.04);
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.crew-composer-box:focus-within {
  border-color: var(--accent);
}

.chat-textarea {
  width: 100%;
  min-height: 44px;
  max-height: 180px;
  border: 0;
  resize: none;
  background: transparent;
  color: var(--text-primary);
  font-size: 14.5px;
  line-height: 1.55;
  padding: 2px 4px;
}
.chat-textarea:focus {
  outline: none;
  box-shadow: none;
}

.chat-composer-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.mention-popover {
  position: absolute;
  left: 14px;
  bottom: calc(100% + 8px);
  width: min(380px, calc(100% - 28px));
  max-height: 280px;
  overflow-y: auto;
  background: var(--surface);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-card);
  box-shadow: var(--shadow-popover);
  padding: 6px;
  z-index: 40;
}

.mention-option {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 10px;
  border: 0;
  border-radius: var(--radius-md);
  background: transparent;
  cursor: pointer;
  text-align: left;
}
.mention-option:hover,
.mention-option.active {
  background: var(--surface-hover);
}

/* 右侧 Activity 活动中心面板（280–320px，窄屏切抽屉） */
.activity-scrim {
  display: none;
}

.activity-panel {
  width: 304px;
  flex: 0 0 304px;
  height: calc(100vh - var(--topbar-height));
  background: var(--sidebar-bg);
  border-left: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
  z-index: 18;
}

.activity-panel-head {
  height: 48px;
  padding: 0 16px;
  border-bottom: 1px solid var(--border-subtle);
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex: 0 0 auto;
}

.activity-panel-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
}

.activity-panel-body {
  flex: 1 1 auto;
  overflow-y: auto;
  padding: 14px 14px 24px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.activity-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.activity-sec-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.activity-sec-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
  letter-spacing: 0.01em;
}

.activity-empty {
  font-size: 12.5px;
  color: var(--text-muted);
  padding: 10px 12px;
  border: 1px dashed var(--border-subtle);
  border-radius: var(--radius-md);
  background: var(--surface);
}

.activity-stack {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.activity-card {
  background: var(--surface);
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.activity-card-top {
  display: flex;
  align-items: center;
  gap: 8px;
}

.activity-card-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
}

.activity-card-sub {
  font-size: 12px;
  color: var(--text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.activity-card-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 2px;
}

.activity-agent-group {
  background: var(--surface);
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.activity-agent-head {
  display: flex;
  align-items: center;
  gap: 8px;
}

.activity-steps {
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding-left: 4px;
}

.activity-step-row {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 12.5px;
  color: var(--text-secondary);
}

.activity-step-text {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.act-glyph {
  width: 14px;
  text-align: center;
  font-size: 12px;
  font-weight: 700;
  flex-shrink: 0;
}
.act-glyph.done { color: var(--success); }
.act-glyph.running { color: var(--info); }
.act-glyph.fail { color: var(--danger); }
.act-glyph.queued { color: var(--text-muted); }

.activity-audit-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  background: var(--surface);
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  padding: 8px 10px;
}

.activity-audit-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
  padding: 3px 0;
}
.activity-audit-label {
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* Context Inspector inside right Activity panel */
.activity-sec-toggle {
  width: 100%;
  border: 0;
  background: transparent;
  padding: 2px 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  cursor: pointer;
  text-align: left;
}
.activity-sec-toggle:hover .activity-sec-title { color: var(--text-primary); }
.ctx-collapsed-meta {
  font-size: 11.5px;
  color: var(--text-muted);
}

.ctx-card {
  background: var(--surface);
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.ctx-top-row {
  display: flex;
  align-items: center;
  gap: 6px;
}
.ctx-agent-select {
  width: 100%;
  height: 30px;
  font-size: 12.5px;
  padding: 0 8px;
}

.ctx-mode-row {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 3px;
  padding: 2px;
  background: var(--surface-secondary);
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
}
.ctx-mode-btn {
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  font-size: 11.5px;
  font-weight: 500;
  padding: 4px 4px;
  border-radius: 6px;
  cursor: pointer;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.ctx-mode-btn:hover { color: var(--text-primary); }
.ctx-mode-btn.active {
  background: var(--surface);
  color: var(--text-primary);
  font-weight: 600;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.06);
}

.ctx-usage-block {
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.ctx-usage-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 6px;
  font-size: 12px;
}
.ctx-usage-label { color: var(--text-secondary); }
.ctx-usage-val { color: var(--text-primary); font-weight: 600; font-size: 12px; }
.ctx-reported-line { font-size: 11.5px; color: var(--text-secondary); }

.ctx-bar-track {
  width: 100%;
  height: 5px;
  border-radius: 999px;
  background: var(--surface-secondary);
  overflow: hidden;
}
.ctx-bar-fill {
  height: 100%;
  border-radius: 999px;
  background: #52525b;
}
.ctx-bar-fill.warn { background: var(--warning); }
.ctx-bar-fill.danger { background: var(--danger); }

.ctx-breakdown {
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding-top: 6px;
  border-top: 1px solid var(--border-subtle);
}
.ctx-bd-row {
  display: grid;
  grid-template-columns: 88px minmax(0, 1fr) 44px;
  align-items: center;
  gap: 6px;
  font-size: 11.5px;
}
.ctx-bd-name {
  color: var(--text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ctx-bd-bar {
  height: 4px;
  border-radius: 999px;
  background: var(--surface-secondary);
  overflow: hidden;
}
.ctx-bd-fill {
  height: 100%;
  border-radius: 999px;
  background: #a1a1aa;
}
.ctx-bd-num {
  text-align: right;
  color: var(--text-primary);
  font-size: 11.5px;
}

.ctx-meta-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px 10px;
  padding-top: 6px;
  border-top: 1px solid var(--border-subtle);
  font-size: 11.5px;
}
.ctx-meta-item {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}
.ctx-meta-item span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ctx-status-ok { color: var(--success); font-weight: 600; }
.ctx-status-warn { color: var(--warning); font-weight: 600; }
.ctx-status-danger { color: var(--danger); font-weight: 600; }
.ctx-status-muted { color: var(--text-secondary); font-weight: 500; }

.ctx-actions-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-top: 4px;
}
.ctx-confirm-box {
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--surface-secondary);
  border: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.ctx-confirm-text {
  font-size: 11.5px;
  line-height: 1.45;
  color: var(--text-secondary);
}

@media (max-width: 1199px) {
  .activity-scrim {
    display: block;
    position: fixed;
    inset: 0;
    background: rgba(0, 0, 0, 0.22);
    z-index: 25;
  }
  .activity-panel {
    position: fixed;
    right: 0;
    top: var(--topbar-height);
    bottom: 0;
    height: auto;
    z-index: 30;
    box-shadow: var(--shadow-popover);
  }
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { transition: none !important; animation: none !important; }
}
`;
