import { apiJson } from "./client";

export interface WebsiteOpsRun {
  id: number;
  project_id: number;
  action: string;
  status: "queued" | "running" | "completed" | "failed" | "rolled_back";
  source: string;
  payload: Record<string, unknown>;
  result: Record<string, unknown>;
  backup_ref: string;
  checks: Record<string, unknown>;
  error: string;
  created_at: string;
  completed_at: string | null;
}

export interface WebsiteOpsConversation {
  id: number;
  project_id: number;
  title: string;
  status: "running" | "completed" | "failed";
  summary: string;
  created_at: string;
  updated_at: string;
}

export interface WebsiteOpsMessage {
  id: number;
  conversation_id: number;
  project_id: number;
  run_id: number | null;
  role: "system" | "user" | "assistant" | "tool";
  agent: string;
  content: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface WebsiteOpsStatus {
  ok: boolean;
  bridge: Record<string, unknown>;
  hermes: Record<string, unknown>;
  recent_runs: WebsiteOpsRun[];
  conversations: WebsiteOpsConversation[];
  posts: Record<string, unknown>;
  monitor: Record<string, unknown>;
  autopilot: {
    enabled: boolean;
    target_site: string;
    mode: string;
    loop: string;
  };
}

export async function getWebsiteOpsStatus(projectId: number) {
  return apiJson<WebsiteOpsStatus>(`/projects/${projectId}/website-ops/status`);
}

export async function listWebsiteOpsRuns(projectId: number) {
  return apiJson<WebsiteOpsRun[]>(`/projects/${projectId}/website-ops/runs`);
}

export async function listWebsiteOpsConversations(projectId: number) {
  return apiJson<WebsiteOpsConversation[]>(`/projects/${projectId}/website-ops/conversations`);
}

export async function listWebsiteOpsMessages(projectId: number, conversationId: number) {
  return apiJson<WebsiteOpsMessage[]>(
    `/projects/${projectId}/website-ops/conversations/${conversationId}/messages`,
  );
}

export async function runWebsiteOpsAction(
  projectId: number,
  action: string,
  payload: Record<string, unknown>,
  source = "manual",
) {
  return apiJson<{ ok: boolean; run?: WebsiteOpsRun; bridge?: unknown; error?: string }>(
    `/projects/${projectId}/website-ops/actions`,
    {
      method: "POST",
      body: JSON.stringify({ action, payload, source }),
    },
  );
}

export async function runWebsiteOpsAutopilot(projectId: number) {
  return apiJson<{
    ok: boolean;
    conversation?: WebsiteOpsConversation;
    messages?: WebsiteOpsMessage[];
    publish?: unknown;
    monitor?: unknown;
    hermes?: unknown;
    error?: string;
  }>(
    `/projects/${projectId}/website-ops/autopilot/run`,
    { method: "POST", body: JSON.stringify({}) },
  );
}

export async function sendWebsiteOpsChat(projectId: number, message: string) {
  return apiJson<{
    ok: boolean;
    conversation?: WebsiteOpsConversation;
    messages?: WebsiteOpsMessage[];
    hermes?: unknown;
    error?: string;
  }>(
    `/projects/${projectId}/website-ops/chat`,
    { method: "POST", body: JSON.stringify({ message }) },
  );
}

export async function rollbackWebsiteOpsRun(projectId: number, runId: number) {
  return apiJson<{ ok: boolean; error?: string }>(
    `/projects/${projectId}/website-ops/runs/${runId}/rollback`,
    { method: "POST", body: JSON.stringify({}) },
  );
}
