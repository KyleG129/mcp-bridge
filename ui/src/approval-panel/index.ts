/** 待人工审批队列与安全审计事件面板（清新高对比中文版） */

export interface ApprovalItem {
  approval_id: string;
  task_id: string;
  agent_id: string;
  operation: string;
  details: string;
  risk_level: string;
  status: string;
  requested_at: string;
}

export interface AuditEventItem {
  event_id: string;
  task_id?: string | null;
  agent_id?: string | null;
  event_type: string;
  details: Record<string, unknown>;
  created_at: string;
}

function esc(value: unknown): string {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function riskLabel(risk: string): string {
  if (risk === "high") return "高风险";
  if (risk === "medium") return "中风险";
  if (risk === "low") return "低风险";
  return risk;
}

function eventTypeLabel(evt: string): string {
  const map: Record<string, string> = {
    leader_selected: "切换主控",
    agent_model_selected: "切换模型配置",
    task_delegated: "发起委派",
    task_finished: "任务完成",
    task_failed: "任务失败",
    task_cancelled: "任务取消",
    task_recovered_interrupted: "重启中断恢复",
    lock_acquired: "获取写入锁",
    lock_released: "释放写入锁",
    lock_reclaimed_stale: "回收过期锁",
    delegation_denied: "拒绝越权委派",
    codex_permission_evaluated: "Codex 权限核验",
    approval_requested: "发起审批",
    approval_responded: "审批决策",
    workspace_violation_detected: "越界告警",
    workspace_test_run: "工作区测试",
    rework_limit_reached: "返工达上限",
  };
  return map[evt] || evt;
}

export function renderApprovalPanel(approvals: ApprovalItem[], auditEvents: AuditEventItem[]): string {
  const approvalCards =
    approvals.length === 0
      ? '<div class="empty-state">暂无待审批操作，当前全部执行均符合安全策略。</div>'
      : approvals
          .map(
            (a) => `
        <div class="subcard approval-card">
          <div class="row-between">
            <div class="row-gap">
              <strong class="mono">${esc(a.approval_id)}</strong>
              <span class="pill pill-warn">${esc(riskLabel(a.risk_level))}</span>
              <span class="subtitle mono">任务 ${esc(a.task_id)} · ${esc(a.agent_id)}</span>
            </div>
            <span class="subtitle mono">${esc(a.requested_at)}</span>
          </div>
          <div class="op-title mono">操作：${esc(a.operation)}</div>
          <pre class="stat-box mono">${esc(a.details)}</pre>
          <div class="actions">
            <button class="btn btn-cdx-active" data-action="respond-approval" data-approval-id="${esc(a.approval_id)}" data-decision="approve">批准执行</button>
            <button class="btn btn-danger" data-action="respond-approval" data-approval-id="${esc(a.approval_id)}" data-decision="reject">拒绝</button>
            <button class="btn" data-action="respond-approval" data-approval-id="${esc(a.approval_id)}" data-decision="cancel">中止本轮任务</button>
          </div>
        </div>
      `,
          )
          .join("");

  const auditRows =
    auditEvents.length === 0
      ? '<div class="empty-state">暂无安全审计事件记录。</div>'
      : auditEvents
          .slice(0, 25)
          .map(
            (e) => `
        <div class="audit-row">
          <span class="audit-time mono">${esc(e.created_at.replace("T", " ").replace("+00:00", ""))}</span>
          <span class="pill pill-file">${esc(eventTypeLabel(e.event_type))}</span>
          <span class="audit-agent">${esc(e.agent_id || "bridge")}</span>
          <span class="audit-detail mono truncate" title="${esc(JSON.stringify(e.details))}">${esc(JSON.stringify(e.details))}</span>
        </div>
      `,
          )
          .join("");

  return `
    <section class="panel">
      <div class="panel-header">
        <div>
          <h2>人工审批与安全审计</h2>
          <div class="subtitle">高风险命令、工作区外修改与权限升级均在此拦截确认</div>
        </div>
        <span class="pill ${approvals.length > 0 ? "pill-warn" : "pill-ok"}">${approvals.length} 项待审批</span>
      </div>
      <div class="subpanel">
        <h3>待审批队列</h3>
        ${approvalCards}
      </div>
      <div class="subpanel">
        <h3>近期审计记录</h3>
        <div class="audit-list">${auditRows}</div>
      </div>
    </section>
  `;
}
