/** Dual-transport API client: local HTTP (/api/*) + Antigravity MCP App (callServerTool). */

import { App } from "@modelcontextprotocol/ext-apps";
import { extractStructuredPayload } from "../shared.js";
import type {
  AgentName,
  AuditEventItem,
  BridgeDiffPayload,
  BridgeStatusPayload,
  BridgeTaskItem,
  DualQuotaPayload,
} from "./types.js";

export const IS_HTTP = window.location.protocol.startsWith("http");

let mcpApp: App | null = null;

export function setMcpApp(app: App): void {
  mcpApp = app;
}

async function httpGet<T>(path: string): Promise<T> {
  const res = await fetch(path, { cache: "no-store" });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data as T;
}

async function httpPost<T>(path: string, body: Record<string, unknown>): Promise<T> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data as T;
}

async function callBackend<T>(
  toolName: string,
  toolArgs: Record<string, unknown>,
  httpFallback: () => Promise<T>,
): Promise<T> {
  if (IS_HTTP) return httpFallback();
  if (!mcpApp) throw new Error("MCP App 尚未连接到宿主客户端。");
  const res = await mcpApp.callServerTool({ name: toolName, arguments: toolArgs });
  if (res?.isError) {
    const firstText = Array.isArray(res.content)
      ? res.content.find((c: { type?: string; text?: string }) => c.type === "text")?.text
      : "";
    throw new Error(firstText || `调用 ${toolName} 失败`);
  }
  const payload = extractStructuredPayload<T>(res);
  if (!payload) throw new Error(`工具 ${toolName} 未返回结构化数据。`);
  return payload;
}

export const bridgeApi = {
  getStatus(refreshAgents = false): Promise<BridgeStatusPayload> {
    return callBackend("bridge_status", { refresh_agents: refreshAgents }, () =>
      httpGet<BridgeStatusPayload>(`/api/status${refreshAgents ? "?refresh=1" : ""}`),
    );
  },

  getQuotas(force = false): Promise<DualQuotaPayload> {
    return callBackend("bridge_get_quotas", { force }, () =>
      httpGet<DualQuotaPayload>(`/api/quotas${force ? "?force=1" : ""}`),
    );
  },

  getTaskHistory(limit = 50): Promise<{ count: number; tasks: BridgeTaskItem[] }> {
    return callBackend("bridge_task_history", { limit }, () =>
      httpGet<{ count: number; tasks: BridgeTaskItem[] }>(`/api/tasks?limit=${limit}`),
    );
  },

  getTaskResult(taskId: string): Promise<BridgeTaskItem> {
    return callBackend("bridge_get_result", { task_id: taskId }, () =>
      httpGet<BridgeTaskItem>(`/api/tasks/${encodeURIComponent(taskId)}`),
    );
  },

  getTaskDiff(taskId: string): Promise<BridgeDiffPayload> {
    return callBackend("bridge_get_diff", { task_id: taskId }, () =>
      httpGet<BridgeDiffPayload>(`/api/tasks/${encodeURIComponent(taskId)}/diff`),
    );
  },

  getAuditLog(limit = 80): Promise<{ count: number; events: AuditEventItem[] }> {
    return callBackend("bridge_get_audit_log", { limit }, () =>
      httpGet<{ count: number; events: AuditEventItem[] }>(`/api/audit?limit=${limit}`),
    );
  },

  selectLeader(leader: AgentName): Promise<{ leader_agent: AgentName; executor_agent: AgentName }> {
    return callBackend("bridge_select_leader", { leader }, () =>
      httpPost<{ leader_agent: AgentName; executor_agent: AgentName }>("/api/leader", { leader }),
    );
  },

  setAgentModel(
    agentId: AgentName,
    model: string,
    reasoningEffort: string,
  ): Promise<{ agent_id: AgentName; model: string | null; reasoning_effort: string | null }> {
    return callBackend(
      "bridge_set_model",
      { agent_id: agentId, model, reasoning_effort: reasoningEffort },
      () => httpPost("/api/model", { agent_id: agentId, model, reasoning_effort: reasoningEffort }),
    );
  },

  delegateTask(payload: {
    target: AgentName;
    workspace: string;
    prompt: string;
    mode: "workspace-write" | "read-only";
    test_command?: string;
  }): Promise<BridgeTaskItem> {
    const args: Record<string, unknown> = {
      target: payload.target,
      workspace: payload.workspace,
      prompt: payload.prompt,
      mode: payload.mode,
      sync_wait_sec: 0,
    };
    if (payload.test_command?.trim()) args.test_command = payload.test_command.trim();
    return callBackend("bridge_delegate", args, () => httpPost<BridgeTaskItem>("/api/delegate", args));
  },

  requestRework(payload: {
    task_id: string;
    failure_reason: string;
    acceptance_criteria: string;
    test_command?: string;
  }): Promise<BridgeTaskItem & { handoff_to_user?: boolean; message?: string }> {
    const args: Record<string, unknown> = {
      task_id: payload.task_id,
      failure_reason: payload.failure_reason,
      acceptance_criteria: payload.acceptance_criteria,
      sync_wait_sec: 0,
    };
    if (payload.test_command?.trim()) args.test_command = payload.test_command.trim();
    return callBackend("bridge_request_rework", args, () => httpPost("/api/rework", args));
  },

  cancelTask(taskId: string): Promise<BridgeTaskItem> {
    return callBackend("bridge_cancel_task", { task_id: taskId }, () =>
      httpPost<BridgeTaskItem>("/api/tasks/cancel", { task_id: taskId }),
    );
  },

  respondApproval(
    approvalId: string,
    decision: "approve" | "reject" | "cancel",
    reason?: string,
  ): Promise<Record<string, unknown>> {
    const args: Record<string, unknown> = { approval_id: approvalId, decision };
    if (reason) args.reason = reason;
    return callBackend("bridge_respond_approval", args, () => httpPost("/api/approvals/respond", args));
  },
};
