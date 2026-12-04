/** Shared TypeScript interfaces matching real BridgeCoordinator API payloads. */

export type RouteId = "overview" | "workspaces" | "tasks" | "changes" | "approvals" | "settings";
export type AgentName = "antigravity" | "codex";
export type AuditCategory = "all" | "tasks" | "approvals" | "permissions" | "models" | "locks";

export interface AgentHealthItem {
  agent_id: AgentName | string;
  display_name: string;
  adapter_type: string;
  ok: boolean;
  binary_path?: string | null;
  version?: string | null;
  health?: {
    configured_default_model?: string | null;
    configured_default_reasoning_effort?: string | null;
    model_count?: number;
    auth_mode?: string;
    protocol?: string;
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
    heartbeat_at?: string;
    lease_expires_at?: string;
    owner_alive?: boolean;
  } | null;
}

export interface BridgeTaskItem {
  task_id: string;
  parent_task_id?: string | null;
  leader_agent: string;
  executor_agent: string;
  workspace: string;
  workspace_id?: string;
  mode: string;
  status: string;
  model?: string | null;
  reasoning_effort?: string | null;
  session_id?: string | null;
  thread_id?: string | null;
  conversation_id?: string | null;
  rework_round?: number;
  max_rework_rounds?: number;
  progress_note?: string | null;
  created_at?: string;
  started_at?: string | null;
  finished_at?: string | null;
  updated_at?: string | null;
  changed_files_count?: number;
  changed_files?: { path: string; status: string }[];
  diff_stat?: string;
  result_summary?: string | null;
  error_message?: string | null;
  test_result?: {
    command?: string;
    passed?: boolean;
    exit_code?: number;
    duration_ms?: number;
    stdout?: string;
    stderr?: string;
  } | null;
  result?: Record<string, unknown> | null;
}

export interface BridgeDiffPayload {
  task_id: string;
  workspace?: string;
  status?: string;
  branch?: string | null;
  head_before?: string | null;
  head_after?: string | null;
  pre_existing_dirty?: string[];
  changed_files: { path: string; status: string }[];
  added_files?: string[];
  modified_files?: string[];
  deleted_files?: string[];
  out_of_workspace_files?: string[];
  diff_stat?: string;
  diff_text?: string;
}

export interface ApprovalItem {
  approval_id: string;
  task_id: string;
  agent_id: string;
  operation: string;
  details: string;
  risk_level: string;
  status: string;
  decision_reason?: string | null;
  requested_at: string;
  responded_at?: string | null;
}

export interface AuditEventItem {
  event_id: string;
  task_id?: string | null;
  agent_id?: string | null;
  event_type: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface BridgeStatusPayload {
  leader_agent: AgentName | null;
  config_path: string;
  db_path: string;
  preferences?: Record<string, { model: string | null; reasoning_effort: string | null }>;
  security?: {
    default_mode?: string;
    allow_workspace_only?: boolean;
    allow_recursive_delegation?: boolean;
    require_git_audit?: boolean;
    max_rework_rounds?: number;
    codex_approval_policy?: string;
  };
  agents: AgentHealthItem[];
  workspaces: WorkspaceItem[];
  active_tasks: BridgeTaskItem[];
  pending_approvals: ApprovalItem[];
  recent_tasks: BridgeTaskItem[];
}

export interface AgyQuotaBucket {
  id: string;
  name: string;
  window: string;
  remaining_percent: number | null;
  used_percent: number | null;
  reset_time?: string | null;
  description?: string;
}

export interface AgyQuotaGroup {
  name: string;
  description?: string;
  buckets: AgyQuotaBucket[];
}

export interface CodexQuotaWindow {
  used_percent: number;
  remaining_percent: number;
  window_minutes: number;
  resets_at?: string | number | null;
}

export interface DualQuotaPayload {
  leader_agent: AgentName | null;
  antigravity: {
    selected_model: string | null;
    selected_effort: string | null;
    supported_reasoning_efforts: string[];
    models: { id: string; display_name: string }[];
    models_error?: string | null;
    quota?: {
      available: boolean;
      reason?: string;
      groups?: AgyQuotaGroup[];
      fetched_at?: number;
    } | null;
  };
  codex: {
    selected_model: string | null;
    selected_effort: string | null;
    configured_default_model?: string | null;
    configured_default_reasoning_effort?: string | null;
    models: {
      id: string;
      display_name: string;
      default_reasoning_effort?: string | null;
      supported_reasoning_efforts?: string[];
    }[];
    models_error?: string | null;
    quota?: {
      available: boolean;
      mode?: string;
      reason?: string;
      plan_type?: string | null;
      primary?: CodexQuotaWindow | null;
      secondary?: CodexQuotaWindow | null;
      fetched_at?: number;
    } | null;
  };
}
