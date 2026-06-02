import { apiJson } from "./client";

export interface SkillCheck { id: string; ok: boolean; message: string }
export interface PublishedSkill {
  id: string; name: string; description: string; status: string; visibility: string;
  use_cases: string[]; input_schema: Record<string, string>;
  output_schema: { format: string; contract: string };
  reference: { type: string; endpoint: string; source_path: string; source_url: string; source_commit: string; license: string };
  quality_checks: Array<{ id: string; description: string }>;
  management: { account_id: number | null; account_name?: string; plan?: string; enabled?: boolean; can_manage: boolean; can_reference_external: boolean; checks: SkillCheck[] };
  prompt_contract?: string;
}
export interface SkillsCatalog { ok: boolean; catalog: string; version: number; count: number; skills: PublishedSkill[] }
export function listSkills(): Promise<SkillsCatalog> { return apiJson<SkillsCatalog>("/skills"); }
export function getSkill(skillId: string): Promise<{ ok: boolean; skill: PublishedSkill }> { return apiJson<{ ok: boolean; skill: PublishedSkill }>("/skills/" + encodeURIComponent(skillId)); }


export interface SkillsManifest {
  ok: boolean;
  schema: string;
  catalog: string;
  version: number;
  auth: { required: boolean; type: string; can_reference_external: boolean; checks: SkillCheck[] };
  base_url: string;
  skills: Array<{
    id: string;
    name: string;
    description: string;
    status: string;
    visibility: string;
    endpoint: string;
    invoke_endpoint: string;
    reference_contract: { detail_endpoint: string; invoke_endpoint: string; method: string; auth: string; license: string; source_url: string; source_commit: string; enabled?: boolean };
    management?: PublishedSkill["management"];
    input_schema: Record<string, string>;
    output_schema: { format: string; contract: string };
    quality_checks: Array<{ id: string; description: string }>;
  }>;
}
export function getSkillsManifest(): Promise<SkillsManifest> { return apiJson<SkillsManifest>("/skills/manifest"); }


export interface SkillInvokePayload {
  project_id?: number | null;
  brief: string;
  locale?: string;
}

export interface SkillInvocation {
  skill_id: string;
  project: { id: number; brand_name: string; url: string; category: string } | null;
  locale: string;
  brief: string;
  prompt: string;
  output_contract: string;
  quality_checks: Array<{ id: string; description: string }>;
}


export function updateSkillManagement(skillId: string, enabled: boolean): Promise<{ ok: boolean; skill: PublishedSkill }> {
  return apiJson<{ ok: boolean; skill: PublishedSkill }>("/skills/" + encodeURIComponent(skillId) + "/management", {
    method: "PATCH",
    body: JSON.stringify({ enabled }),
  });
}

export function invokeSkill(skillId: string, payload: SkillInvokePayload): Promise<{ ok: boolean; skill: PublishedSkill; invocation: SkillInvocation }> {
  return apiJson<{ ok: boolean; skill: PublishedSkill; invocation: SkillInvocation }>("/skills/" + encodeURIComponent(skillId) + "/invoke", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
