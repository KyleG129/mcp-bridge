/** Shared TypeScript interfaces matching real BridgeCoordinator API payloads. */

export type RouteId = "overview" | "chat" | "workspaces" | "tasks" | "changes" | "approvals" | "settings";
export type AgentName = "antigravity" | "codex" | "claude" | "workbuddy" | string;
export type AuditCategory = "all" | "tasks" | "approvals" | "permissions" | "models" | "locks";

export interface AgentHealthItem {
  agent_id: AgentName;
  handle?: string;
  display_name: string;
  adapter_type: string;
  agent_kind?: "cli" | "api";
  can_write_workspace?: boolean;
  enabled?: boolean;
  ok: boolean;
  binary_path?: string | null;
  version?: string | null;
  provider_type?: string;
  model?: string;
  api_key_env?: string;
  env_configured?: boolean;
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

export interface CustomAgentItem {
  agent_id: string;
  handle: string;
  display_name: string;
  provider_type: "openai_compatible" | "anthropic" | string;
  base_url: string;
  model: string;
  api_key_env: string;
  system_prompt?: string;
  enabled: boolean;
  env_configured: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface ChatMemberItem {
  agent_id: string;
  handle: string;
  aliases: string[];
  display_name: string;
  agent_kind: "cli" | "api";
  can_write_workspace: boolean;
  online: boolean;
  version?: string | null;
  selected_model?: string | null;
  provider_type?: string | null;
  api_key_env?: string | null;
  env_configured?: boolean | null;
}

export type ContextMode = "light" | "balanced" | "deep";

export interface ChatRoomItem {
  room_id: string;
  title: string;
  workspace_path?: string | null;
  default_mode: "read-only" | "workspace-write" | string;
  context_mode?: ContextMode | string;
  favorite?: boolean;
  last_message_preview?: string;
  created_at: string;
  updated_at: string;
}

export interface ChatMessageItem {
  message_id: string;
  room_id: string;
  sender_type: "user" | "agent" | "system";
  sender_id: string;
  sender_name: string;
  content: string;
  mentions: string[];
  task_id?: string | null;
  mode?: string | null;
  status: string;
  model_used?: string | null;
  error_message?: string | null;
  diff_files_count: number;
  duration_ms?: number | null;
  created_at: string;
  updated_at: string;
}

export interface ChatHandoffItem {
  handoff_id: string;
  room_id: string;
  source_message_id: string;
  from_agent: string;
  target_agent: string;
  suggested_prompt: string;
  suggested_mode: "read-only" | "workspace-write" | string;
  status: "pending" | "approved" | "dismissed" | string;
  dispatched_message_id?: string | null;
  created_at: string;
  decided_at?: string | null;
}

export interface ChatRoomsPayload {
  rooms: ChatRoomItem[];
  members: ChatMemberItem[];
}

export interface ChatMessagesPayload {
  room: ChatRoomItem;
  messages: ChatMessageItem[];
  handoffs: ChatHandoffItem[];
  members: ChatMemberItem[];
}

export interface ContextBreakdown {
  system: number;
  project_memory: number;
  room_summary: number;
  recent_messages: number;
  task_context: number;
  tool_output: number;
  total_estimated: number;
  input_budget: number | null;
  soft_cap: number;
  usage_ratio: number | null;
  status: "healthy" | "warning" | "compact_recommended" | "hard_guard" | "unknown" | string;
  token_count_quality: "exact" | "reported" | "estimated" | "unknown" | string;
  context_mode: ContextMode | string;
  context_owner: "crew" | "cli_native" | string;
  compaction_applied: boolean;
  compaction_reason: string | null;
  recent_messages_included: number;
  recent_messages_total: number;
}

export interface ContextAgentCapabilities {
  agent_id: string;
  handle: string;
  agent_kind: "cli" | "api" | string;
  context_owner: "crew" | "cli_native" | string;
  model: string | null;
  context_window_tokens: number | null;
  reserve_output_tokens: number | null;
  supports_native_session: boolean;
  supports_native_compact: boolean;
  supports_actual_usage: boolean;
  token_count_quality: string;
}

export interface RoomSummaryItem {
  summary_id: string;
  room_id: string;
  version: number;
  summary_text: string;
  covered_until_message_id: string | null;
  source_message_ids: string[];
  token_estimate: number;
  model_used: string | null;
  created_at: string;
}

export interface ContextUsageItem {
  usage_id: string;
  room_id: string;
  message_id: string | null;
  task_id: string | null;
  agent_handle: string;
  model_used: string | null;
  context_mode: string;
  input_tokens_actual: number | null;
  input_tokens_estimated: number;
  output_tokens_actual: number | null;
  output_tokens_estimated: number;
  breakdown: Record<string, unknown>;
  token_count_quality: string;
  compaction_applied: boolean;
  compaction_reason: string | null;
  created_at: string;
}

export interface ContextAgentView {
  agent_id: string;
  handle: string;
  display_name: string;
  agent_kind: "cli" | "api" | string;
  capabilities: ContextAgentCapabilities;
  estimated_breakdown: ContextBreakdown;
  last_usage: ContextUsageItem | null;
}

export interface RoomContextPayload {
  room_id: string;
  context_mode: ContextMode | string;
  policy: {
    warning_ratio: number;
    compact_ratio: number;
    hard_guard_ratio: number;
    recent_history_ratio: number;
    default_soft_cap_tokens: number;
    compact_cooldown_sec: number;
  };
  latest_summary: RoomSummaryItem | null;
  agents: ContextAgentView[];
  selected_agent: ContextAgentView | null;
  recent_usage: ContextUsageItem[];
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
  extra_agents?: Record<
    string,
    {
      selected_model?: string | null;
      selected_effort?: string | null;
      models: { id: string; display_name: string }[];
      supported_reasoning_efforts?: string[];
    }
  >;
}
