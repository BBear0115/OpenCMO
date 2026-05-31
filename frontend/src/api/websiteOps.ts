import { apiJson } from "./client";
import type { Locale } from "../i18n";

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


export interface WebsiteOpsGoal {
  project_id: number;
  background: string;
  business_intro: string;
  target_keywords: string[];
  service_regions: string[];
  core_pages: string[];
  updated_source: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface WebsiteOpsAudienceBucket {
  count: number;
  label: "human" | "agent" | "crawler" | "unknown";
  signals: string[];
}

export interface WebsiteOpsAudienceMonitor {
  ok: boolean;
  confidence: "low" | "medium" | "high";
  summary: string;
  human: WebsiteOpsAudienceBucket;
  agent: WebsiteOpsAudienceBucket;
  crawler: WebsiteOpsAudienceBucket;
  unknown: WebsiteOpsAudienceBucket;
  signals: string[];
}

export interface WebsiteOpsStatus {
  ok: boolean;
  bridge: Record<string, unknown>;
  hermes: Record<string, unknown>;
  recent_runs: WebsiteOpsRun[];
  conversations: WebsiteOpsConversation[];
  posts: Record<string, unknown>;
  monitor: Record<string, unknown>;
  audience_monitor?: WebsiteOpsAudienceMonitor;
  schedule?: WebsiteOpsScheduleResponse;
  goal?: WebsiteOpsGoal | null;
  autopilot: {
    enabled: boolean;
    target_site: string;
    mode: string;
    loop: string;
  };
}

export interface WebsiteOpsScheduleJob {
  id: number;
  project_id: number;
  job_type: string;
  locale: string;
  cron_expr: string;
  enabled: boolean;
  last_run_at: string | null;
  next_run_at: string | null;
}

export interface WebsiteOpsScheduleResponse {
  ok: boolean;
  job: WebsiteOpsScheduleJob | null;
  error?: string;
}

export interface WebsiteOpsDefaultProject {
  ok: boolean;
  project_id: number;
  target_site: string;
  project?: {
    id: number;
    brand_name: string;
    url: string;
  };
  error?: string;
}

export async function getWebsiteOpsDefaultProject() {
  return apiJson<WebsiteOpsDefaultProject>("/website-ops/default-project");
}

export async function getWebsiteOpsStatus(projectId: number) {
  return apiJson<WebsiteOpsStatus>(`/projects/${projectId}/website-ops/status`);
}


export async function getWebsiteOpsGoal(projectId: number) {
  return apiJson<{ ok: boolean; goal: WebsiteOpsGoal; error?: string }>("/projects/" + projectId + "/website-ops/goal");
}

export async function updateWebsiteOpsGoal(projectId: number, goal: Partial<WebsiteOpsGoal>) {
  return apiJson<{ ok: boolean; goal: WebsiteOpsGoal; error?: string }>(
    "/projects/" + projectId + "/website-ops/goal",
    { method: "PUT", body: JSON.stringify(goal) },
  );
}

export async function draftWebsiteOpsGoal(projectId: number, brief: string, locale: Locale = "zh") {
  return apiJson<{ ok: boolean; goal: WebsiteOpsGoal; hermes?: unknown; error?: string }>(
    "/projects/" + projectId + "/website-ops/goal/draft",
    { method: "POST", body: JSON.stringify({ brief, locale }) },
  );
}

export async function getWebsiteOpsSchedule(projectId: number) {
  return apiJson<WebsiteOpsScheduleResponse>(`/projects/${projectId}/website-ops/schedule`);
}

export async function updateWebsiteOpsSchedule(projectId: number, cronExpr: string, enabled: boolean, locale: Locale = "zh") {
  return apiJson<WebsiteOpsScheduleResponse>(
    `/projects/${projectId}/website-ops/schedule`,
    {
      method: "PUT",
      body: JSON.stringify({ cron_expr: cronExpr, enabled, locale }),
    },
  );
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

export async function runWebsiteOpsAutopilot(projectId: number, locale: Locale = "zh") {
  return apiJson<{
    ok: boolean;
    conversation?: WebsiteOpsConversation;
    messages?: WebsiteOpsMessage[];
    publish?: unknown;
    payload?: unknown;
    monitor?: unknown;
    hermes?: unknown;
    error?: string;
  }>(
    `/projects/${projectId}/website-ops/autopilot/run`,
    { method: "POST", body: JSON.stringify({ locale }) },
  );
}

export async function sendWebsiteOpsChat(projectId: number, message: string, locale: Locale = "zh", conversationId?: number | null) {
  return apiJson<{
    ok: boolean;
    conversation?: WebsiteOpsConversation;
    messages?: WebsiteOpsMessage[];
    hermes?: unknown;
    error?: string;
  }>(
    `/projects/${projectId}/website-ops/chat`,
    { method: "POST", body: JSON.stringify({ message, locale, conversation_id: conversationId ?? null }) },
  );
}

export async function rollbackWebsiteOpsRun(projectId: number, runId: number) {
  return apiJson<{ ok: boolean; error?: string }>(
    `/projects/${projectId}/website-ops/runs/${runId}/rollback`,
    { method: "POST", body: JSON.stringify({}) },
  );
}
