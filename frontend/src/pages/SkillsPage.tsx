import { useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { CheckCircle2, Copy, ExternalLink, Library, Play, ShieldCheck, ToggleLeft, ToggleRight } from "lucide-react";
import { getSkillsManifest, invokeSkill, listSkills, updateSkillManagement, type SkillInvocation } from "../api/skills";
import { listProjects } from "../api/projects";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { useI18n } from "../i18n";

function Badge({ ok, label }: { ok: boolean; label: string }) {
  const cls = "inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-semibold " + (ok ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700");
  return <span className={cls}><CheckCircle2 size={12} />{label}</span>;
}

function InvocationPreview({ invocation }: { invocation: SkillInvocation }) {
  return <div className="space-y-3 rounded-xl bg-slate-50 p-3 text-xs text-slate-700"><pre className="max-h-72 overflow-auto whitespace-pre-wrap rounded-lg bg-white p-3 leading-5 text-slate-700">{invocation.prompt}</pre><div className="grid gap-3 md:grid-cols-2"><div className="rounded-lg bg-white p-3"><p className="font-semibold text-slate-900">Output contract</p><p className="mt-1 leading-5">{invocation.output_contract}</p></div><div className="rounded-lg bg-white p-3"><p className="font-semibold text-slate-900">Quality checks</p>{invocation.quality_checks.map((check) => <p key={check.id} className="mt-1 leading-5"><span className="font-semibold">{check.id}</span>: {check.description}</p>)}</div></div></div>;
}

export function SkillsPage() {
  const { t } = useI18n();
  const query = useQuery({ queryKey: ["skills"], queryFn: listSkills });
  const manifestQuery = useQuery({ queryKey: ["skills-manifest"], queryFn: getSkillsManifest });
  const projectsQuery = useQuery({ queryKey: ["projects", "skills"], queryFn: listProjects });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [brief, setBrief] = useState("");
  const [projectId, setProjectId] = useState("");
  const [locale, setLocale] = useState("zh");
  const [invocation, setInvocation] = useState<SkillInvocation | null>(null);
  const skills = query.data?.skills ?? [];
  const selected = useMemo(() => skills.find((skill) => skill.id === selectedId) ?? skills[0] ?? null, [selectedId, skills]);
  const canInvoke = Boolean(selected?.management.can_manage && selected?.management.can_reference_external && brief.trim());
  const selectedEnabled = selected?.management.enabled !== false;
  const managementMutation = useMutation({
    mutationFn: async ({ skillId, enabled }: { skillId: string; enabled: boolean }) => updateSkillManagement(skillId, enabled),
    onSuccess: () => {
      query.refetch();
      manifestQuery.refetch();
      setInvocation(null);
    },
  });
  const invokeMutation = useMutation({
    mutationFn: async () => {
      if (!selected) throw new Error("No skill selected");
      return invokeSkill(selected.id, { brief: brief.trim(), locale, project_id: projectId ? Number(projectId) : null });
    },
    onSuccess: (payload) => setInvocation(payload.invocation),
  });

  if (query.isLoading) return <LoadingSpinner />;
  if (query.error) return <ErrorAlert message={query.error.message} />;
  const reference = selected ? "GET " + selected.reference.endpoint : "";
  const invokeReference = selected ? "POST " + selected.reference.endpoint + "/invoke" : "";
  const manifestReference = "GET /api/v1/skills/manifest";
  return (
    <div className="animate-in fade-in slide-in-from-bottom-4 duration-700 ease-out">
      <div className="mb-8 flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div><div className="mb-3 inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-semibold text-slate-500 shadow-sm"><Library size={14} />{query.data?.catalog}</div><h1 className="text-2xl font-bold tracking-tight text-zinc-900">{t("skills.title")}</h1><p className="mt-1 max-w-2xl text-sm text-zinc-500">{t("skills.subtitle")}</p></div>
        <div className="grid grid-cols-2 gap-3 sm:flex"><div className="rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-sm"><p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-400">{t("skills.published")}</p><p className="mt-1 text-xl font-bold text-slate-900">{skills.length}</p></div><div className="rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-sm"><p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-400">{t("skills.referenceReady")}</p><p className="mt-1 text-xl font-bold text-slate-900">{skills.filter((skill) => skill.management.can_reference_external).length}</p></div></div>
      </div>
      <div className="grid gap-6 xl:grid-cols-[360px_1fr]">
        <section className="space-y-3">{skills.map((skill) => { const active = selected?.id === skill.id; return <button key={skill.id} onClick={() => { setSelectedId(skill.id); setInvocation(null); }} className={("w-full rounded-2xl border bg-white p-4 text-left shadow-sm transition " + (active ? "border-slate-900 ring-2 ring-slate-900/5" : "border-slate-200 hover:border-slate-300 hover:bg-slate-50"))}><div className="flex items-start justify-between gap-3"><div className="min-w-0"><h2 className="truncate text-sm font-semibold text-slate-950">{skill.name}</h2><p className="mt-1 line-clamp-2 text-xs leading-5 text-slate-500">{skill.description}</p></div><Badge ok={skill.status === "available"} label={skill.status} /></div></button>; })}</section>
        {selected && <section className="space-y-5">
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"><div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between"><div><h2 className="text-xl font-bold tracking-tight text-slate-950">{selected.name}</h2><p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">{selected.description}</p><div className="mt-4 flex flex-wrap gap-2"><Badge ok={selected.management.can_manage} label={t("skills.manageable")} /><Badge ok={selected.management.can_reference_external} label={t("skills.externalReady")} /><span className="rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-semibold text-slate-600">{selected.reference.license}</span></div></div><div className="flex shrink-0 flex-wrap gap-2"><button type="button" disabled={!selected.management.can_manage || managementMutation.isPending} onClick={() => managementMutation.mutate({ skillId: selected.id, enabled: !selectedEnabled })} className="inline-flex items-center justify-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50">{selectedEnabled ? <ToggleRight size={16} /> : <ToggleLeft size={16} />}{selectedEnabled ? t("skills.disableManagement") : t("skills.enableManagement")}</button><a href={selected.reference.source_url} target="_blank" rel="noreferrer" className="inline-flex items-center justify-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50">{t("skills.source")}<ExternalLink size={14} /></a></div></div></div>
          <div className="grid gap-5 lg:grid-cols-2"><div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"><h3 className="mb-3 text-sm font-semibold text-slate-900">{t("skills.reference")}</h3><div className="space-y-2"><div className="flex items-center gap-2 rounded-xl bg-slate-950 px-3 py-2 text-sm text-white"><code className="min-w-0 flex-1 truncate">{reference}</code><button onClick={async () => { await navigator.clipboard?.writeText(reference); setCopied(true); window.setTimeout(() => setCopied(false), 1600); }} className="rounded-md p-1.5 text-slate-300 hover:bg-white/10 hover:text-white" aria-label={t("skills.copy")}><Copy size={14} /></button></div><div className="flex items-center gap-2 rounded-xl bg-slate-100 px-3 py-2 text-sm text-slate-800"><code className="min-w-0 flex-1 truncate">{invokeReference}</code><span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-semibold text-slate-500">invoke</span></div><div className="flex items-center gap-2 rounded-xl bg-slate-100 px-3 py-2 text-sm text-slate-800"><code className="min-w-0 flex-1 truncate">{manifestReference}</code><span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-semibold text-slate-500">{manifestQuery.data?.schema ?? "manifest"}</span></div></div><p className="mt-2 text-xs text-slate-500">{copied ? t("skills.copied") : t("skills.referenceHint")}</p></div><div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"><div className="mb-3 flex items-center gap-2"><ShieldCheck size={16} className="text-slate-500" /><h3 className="text-sm font-semibold text-slate-900">{t("skills.checks")}</h3></div><div className="space-y-2">{selected.management.checks.map((check) => <div key={check.id} className="rounded-xl bg-slate-50 px-3 py-2"><p className="text-xs font-semibold text-slate-800">{check.id}</p><p className="text-xs leading-5 text-slate-500">{check.message}</p></div>)}</div></div></div>
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"><div className="mb-4 flex items-start justify-between gap-4"><div><h3 className="text-sm font-semibold text-slate-900">{t("skills.invokeTitle")}</h3><p className="mt-1 text-xs leading-5 text-slate-500">{t("skills.invokeHint")}</p></div><Play size={16} className="mt-1 text-slate-400" /></div><div className="grid gap-3 lg:grid-cols-[1fr_120px]"><select value={projectId} onChange={(event) => setProjectId(event.target.value)} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700"><option value="">{t("skills.noProjectContext")}</option>{(projectsQuery.data ?? []).map((project) => <option key={project.id} value={project.id}>{project.brand_name}</option>)}</select><select value={locale} onChange={(event) => setLocale(event.target.value)} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700"><option value="zh">中文</option><option value="en">English</option></select></div><label className="mt-3 block text-xs font-semibold text-slate-600">{t("skills.brief")}</label><textarea value={brief} onChange={(event) => setBrief(event.target.value)} placeholder={t("skills.briefPlaceholder")} rows={4} className="mt-2 w-full resize-none rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm leading-6 text-slate-800 outline-none focus:border-slate-400" /><div className="mt-3 flex items-center justify-between gap-3"><p className="text-xs text-slate-500">{projectId ? t("skills.projectContext") : t("skills.noProjectContext")}</p><button disabled={!canInvoke || invokeMutation.isPending} onClick={() => invokeMutation.mutate()} className="inline-flex items-center gap-2 rounded-lg bg-slate-950 px-3 py-2 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:bg-slate-300"><Play size={14} />{invokeMutation.isPending ? t("skills.invoking") : t("skills.invoke")}</button></div>{invokeMutation.error && <p className="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">{String(invokeMutation.error)}</p>}{invocation && <div className="mt-4"><InvocationPreview invocation={invocation} /></div>}</div>
          <div className="grid gap-5 lg:grid-cols-2"><div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"><h3 className="mb-3 text-sm font-semibold text-slate-900">{t("skills.input")}</h3><div className="space-y-2">{Object.entries(selected.input_schema).map(([key, value]) => <div key={key} className="rounded-xl bg-slate-50 px-3 py-2"><p className="text-xs font-semibold text-slate-800">{key}</p><p className="mt-1 text-xs leading-5 text-slate-500">{value}</p></div>)}</div></div><div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"><h3 className="mb-3 text-sm font-semibold text-slate-900">{t("skills.output")}</h3><p className="rounded-xl bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-700">{selected.output_schema.format}</p><p className="mt-3 text-sm leading-6 text-slate-600">{selected.output_schema.contract}</p></div></div>
        </section>}
      </div>
    </div>
  );
}
