import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Bot,
  CheckCircle2,
  FileText,
  MessageSquare,
  Play,
  RefreshCw,
  RotateCcw,
  Send,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useParams } from "react-router";
import {
  getWebsiteOpsStatus,
  listWebsiteOpsConversations,
  listWebsiteOpsMessages,
  listWebsiteOpsRuns,
  rollbackWebsiteOpsRun,
  runWebsiteOpsAction,
  runWebsiteOpsAutopilot,
  sendWebsiteOpsChat,
  type WebsiteOpsConversation,
  type WebsiteOpsMessage,
  type WebsiteOpsRun,
} from "../api/websiteOps";
import { ProjectTabs } from "../components/project/ProjectTabs";
import { useProject } from "../hooks/useProject";

function asText(value: unknown) {
  if (value == null || value === "") return "-";
  if (typeof value === "string") return value;
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

function bridgeStdout(payload: Record<string, unknown> | undefined) {
  const result = payload?.result;
  if (!result || typeof result !== "object") return undefined;
  return (result as { stdout?: unknown }).stdout;
}

function bridgeDuration(payload: Record<string, unknown> | undefined) {
  const result = payload?.result;
  if (!result || typeof result !== "object") return undefined;
  return (result as { duration_ms?: number }).duration_ms;
}

function statusTone(status?: string) {
  if (status === "completed" || status === "online") return "bg-emerald-50 text-emerald-700 ring-emerald-200";
  if (status === "failed" || status === "offline") return "bg-rose-50 text-rose-700 ring-rose-200";
  if (status === "rolled_back" || status === "running") return "bg-amber-50 text-amber-700 ring-amber-200";
  return "bg-slate-50 text-slate-600 ring-slate-200";
}

function MessageBubble({ message }: { message: WebsiteOpsMessage }) {
  const isTool = message.role === "tool";
  const isUser = message.role === "user";
  return (
    <div className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}>
      {!isUser && (
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-slate-950 text-white">
          {isTool ? <Activity size={16} /> : <Bot size={16} />}
        </div>
      )}
      <div className={`max-w-[82%] rounded-md border px-4 py-3 text-sm ${isUser ? "border-slate-900 bg-slate-950 text-white" : "border-slate-200 bg-white text-slate-800"}`}>
        <div className={`mb-1 flex items-center justify-between gap-3 text-xs ${isUser ? "text-slate-300" : "text-slate-500"}`}>
          <span>{message.agent}</span>
          <span>{message.created_at}</span>
        </div>
        <p className="whitespace-pre-wrap break-words leading-6">{message.content}</p>
      </div>
    </div>
  );
}

function RunRow({ run, onRollback }: { run: WebsiteOpsRun; onRollback: (runId: number) => void }) {
  return (
    <div className="grid gap-3 border-t border-slate-100 py-3 md:grid-cols-[160px_110px_1fr_96px] md:items-center">
      <div>
        <p className="font-mono text-xs text-slate-900">{run.action}</p>
        <p className="mt-1 text-xs text-slate-500">{run.created_at}</p>
      </div>
      <span className={`w-fit rounded-full px-2 py-1 text-xs ring-1 ${statusTone(run.status)}`}>{run.status}</span>
      <p className="min-w-0 truncate text-sm text-slate-600">{run.error || asText(bridgeStdout(run.result))}</p>
      {run.backup_ref ? (
        <button
          className="inline-flex items-center justify-center gap-1 rounded-md border border-slate-200 px-3 py-2 text-xs text-slate-700 hover:bg-slate-50"
          onClick={() => onRollback(run.id)}
        >
          <RotateCcw size={13} /> Rollback
        </button>
      ) : (
        <span className="text-xs text-slate-400">No backup</span>
      )}
    </div>
  );
}

const WEBSITE_OPS_PROJECT_ID = 2;

export function WebsiteOpsPage() {
  const routeProjectId = Number(useParams().id);
  const standalone = !Number.isFinite(routeProjectId);
  const projectId = standalone ? WEBSITE_OPS_PROJECT_ID : routeProjectId;
  const projectQuery = useProject(projectId);
  const queryClient = useQueryClient();
  const [selectedConversationId, setSelectedConversationId] = useState<number | null>(null);
  const [operatorMessage, setOperatorMessage] = useState("");

  const statusQuery = useQuery({
    queryKey: ["website-ops-status", projectId],
    queryFn: () => getWebsiteOpsStatus(projectId),
    enabled: Number.isFinite(projectId),
    refetchInterval: 30000,
  });
  const runsQuery = useQuery({
    queryKey: ["website-ops-runs", projectId],
    queryFn: () => listWebsiteOpsRuns(projectId),
    enabled: Number.isFinite(projectId),
  });
  const conversationsQuery = useQuery({
    queryKey: ["website-ops-conversations", projectId],
    queryFn: () => listWebsiteOpsConversations(projectId),
    enabled: Number.isFinite(projectId),
  });

  const conversations = conversationsQuery.data ?? statusQuery.data?.conversations ?? [];
  const activeConversationId = selectedConversationId ?? conversations[0]?.id ?? null;
  const messagesQuery = useQuery({
    queryKey: ["website-ops-messages", projectId, activeConversationId],
    queryFn: () => listWebsiteOpsMessages(projectId, activeConversationId as number),
    enabled: Number.isFinite(projectId) && activeConversationId != null,
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["website-ops-status", projectId] });
    queryClient.invalidateQueries({ queryKey: ["website-ops-runs", projectId] });
    queryClient.invalidateQueries({ queryKey: ["website-ops-conversations", projectId] });
    if (activeConversationId != null) {
      queryClient.invalidateQueries({ queryKey: ["website-ops-messages", projectId, activeConversationId] });
    }
  };

  const autopilotMutation = useMutation({
    mutationFn: () => runWebsiteOpsAutopilot(projectId),
    onSuccess: (result) => {
      if (result.conversation?.id) setSelectedConversationId(result.conversation.id);
      invalidate();
    },
  });
  const chatMutation = useMutation({
    mutationFn: (message: string) => sendWebsiteOpsChat(projectId, message),
    onSuccess: (result) => {
      if (result.conversation?.id) setSelectedConversationId(result.conversation.id);
      setOperatorMessage("");
      invalidate();
    },
  });
  const rollbackMutation = useMutation({
    mutationFn: (runId: number) => rollbackWebsiteOpsRun(projectId, runId),
    onSuccess: invalidate,
  });
  const actionMutation = useMutation({
    mutationFn: (action: string) => runWebsiteOpsAction(projectId, action, {}),
    onSuccess: invalidate,
  });

  const postsStdout = bridgeStdout(statusQuery.data?.posts);
  const posts = Array.isArray(postsStdout) ? (postsStdout as Array<Record<string, unknown>>) : [];
  const monitorText = asText(bridgeStdout(statusQuery.data?.monitor));
  const bridgeOnline = Boolean(statusQuery.data?.bridge?.ok);
  const hermesOnline = Boolean(statusQuery.data?.hermes?.ok);
  const runs = runsQuery.data ?? statusQuery.data?.recent_runs ?? [];
  const messages = messagesQuery.data ?? [];
  const latestConversation = conversations[0];

  const latestPublished = useMemo(() => {
    return runs.find((run) => run.action === "publish_post" && run.status === "completed");
  }, [runs]);

  const submitChat = () => {
    const message = operatorMessage.trim();
    if (!message || chatMutation.isPending) return;
    chatMutation.mutate(message);
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-8">
      <div className="mb-6 flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div>
          {standalone ? (
            <p className="text-sm text-slate-500">OpenCMO</p>
          ) : (
            <Link to={`/projects/${projectId}`} className="text-sm text-slate-500 hover:text-slate-900">
              {projectQuery.data?.brand_name ?? "Project"}
            </Link>
          )}
          <h1 className="mt-1 text-2xl font-semibold text-slate-950">官网运营</h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-500">
            Hermes 与 Website Agent 协作处理官网监控、发布、验证和回滚。
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => actionMutation.mutate("monitor_scan")}
            disabled={actionMutation.isPending}
            className="inline-flex items-center gap-2 rounded-md border border-slate-200 px-4 py-2 text-sm text-slate-800 hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw size={16} /> Scan
          </button>
          <button
            onClick={() => autopilotMutation.mutate()}
            disabled={autopilotMutation.isPending}
            className="inline-flex items-center gap-2 rounded-md bg-slate-950 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            <Play size={16} /> Run autopilot
          </button>
        </div>
      </div>

      {!standalone && <ProjectTabs projectId={projectId} />}

      <section className="mb-6 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-md border border-slate-200 bg-white p-4">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-medium text-slate-500">Bridge</p>
            {bridgeOnline ? <CheckCircle2 className="text-emerald-600" size={18} /> : <XCircle className="text-rose-600" size={18} />}
          </div>
          <p className={`mt-3 inline-flex rounded-full px-2 py-1 text-xs ring-1 ${statusTone(bridgeOnline ? "online" : "offline")}`}>
            {bridgeOnline ? "online" : "offline"}
          </p>
        </div>
        <div className="rounded-md border border-slate-200 bg-white p-4">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-medium text-slate-500">Hermes</p>
            <Bot size={18} className={hermesOnline ? "text-emerald-600" : "text-rose-600"} />
          </div>
          <p className={`mt-3 inline-flex rounded-full px-2 py-1 text-xs ring-1 ${statusTone(hermesOnline ? "online" : "offline")}`}>
            {hermesOnline ? "online" : "offline"}
          </p>
        </div>
        <div className="rounded-md border border-slate-200 bg-white p-4">
          <p className="text-xs font-medium text-slate-500">Autopilot</p>
          <p className="mt-3 inline-flex rounded-full bg-slate-950 px-2 py-1 text-xs text-white">full auto</p>
          <p className="mt-2 text-xs text-slate-500">{statusQuery.data?.autopilot?.loop ?? "monitor_to_publish"}</p>
        </div>
        <div className="rounded-md border border-slate-200 bg-white p-4">
          <p className="text-xs font-medium text-slate-500">Latest publish</p>
          <p className="mt-3 truncate text-sm font-medium text-slate-900">
            {latestPublished ? asText(latestPublished.payload?.slug) : "No completed publish"}
          </p>
          <p className="mt-1 text-xs text-slate-500">{latestPublished?.created_at ?? "-"}</p>
        </div>
      </section>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_420px]">
        <section className="min-w-0 space-y-6">
          <div className="rounded-md border border-slate-200 bg-white">
            <div className="flex flex-col gap-2 border-b border-slate-200 px-5 py-4 md:flex-row md:items-center md:justify-between">
              <div>
                <div className="flex items-center gap-2">
                  <MessageSquare size={18} />
                  <h2 className="text-base font-semibold text-slate-950">Agent conversation</h2>
                </div>
                <p className="mt-1 text-sm text-slate-500">
                  {latestConversation?.summary || "Run autopilot or send an operator request to start a conversation."}
                </p>
              </div>
              <select
                value={activeConversationId ?? ""}
                onChange={(event) => setSelectedConversationId(Number(event.target.value) || null)}
                className="rounded-md border border-slate-200 px-3 py-2 text-sm"
              >
                {conversations.length === 0 && <option value="">No conversations</option>}
                {conversations.map((conversation: WebsiteOpsConversation) => (
                  <option key={conversation.id} value={conversation.id}>
                    #{conversation.id} {conversation.status} - {conversation.title}
                  </option>
                ))}
              </select>
            </div>
            <div className="max-h-[620px] space-y-4 overflow-y-auto bg-slate-50 px-5 py-5">
              {messages.length === 0 ? (
                <div className="rounded-md border border-dashed border-slate-300 bg-white px-4 py-8 text-center text-sm text-slate-500">
                  No agent messages yet.
                </div>
              ) : (
                messages.map((message) => <MessageBubble key={message.id} message={message} />)
              )}
            </div>
            <div className="border-t border-slate-200 p-4">
              <div className="flex gap-2">
                <input
                  value={operatorMessage}
                  onChange={(event) => setOperatorMessage(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") submitChat();
                  }}
                  placeholder="Ask Hermes to inspect, plan, or operate the site"
                  className="min-w-0 flex-1 rounded-md border border-slate-200 px-3 py-2 text-sm"
                />
                <button
                  onClick={submitChat}
                  disabled={chatMutation.isPending || !operatorMessage.trim()}
                  className="inline-flex items-center gap-2 rounded-md bg-slate-950 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
                >
                  <Send size={16} /> Send
                </button>
              </div>
              {autopilotMutation.error || chatMutation.error ? (
                <p className="mt-2 text-sm text-rose-600">{String(autopilotMutation.error || chatMutation.error)}</p>
              ) : null}
            </div>
          </div>

          <div className="rounded-md border border-slate-200 bg-white p-5">
            <div className="mb-4 flex items-center gap-2">
              <FileText size={18} />
              <h2 className="text-base font-semibold text-slate-950">Current posts</h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[680px] text-left text-sm">
                <thead className="text-xs text-slate-500">
                  <tr>
                    <th className="py-2 pr-3">Title</th>
                    <th className="pr-3">Slug</th>
                    <th className="pr-3">Date</th>
                    <th>URL</th>
                  </tr>
                </thead>
                <tbody>
                  {posts.map((post) => (
                    <tr key={String(post.slug)} className="border-t border-slate-100">
                      <td className="py-2 pr-3">{asText(post.title)}</td>
                      <td className="pr-3 font-mono text-xs">{asText(post.slug)}</td>
                      <td className="pr-3">{asText(post.date)}</td>
                      <td className="max-w-[280px] truncate text-slate-500">{asText(post.url)}</td>
                    </tr>
                  ))}
                  {posts.length === 0 && (
                    <tr>
                      <td colSpan={4} className="border-t border-slate-100 py-6 text-center text-slate-500">
                        No posts returned by website-cli.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </section>

        <aside className="space-y-6">
          <div className="rounded-md border border-slate-200 bg-white p-5">
            <div className="mb-3 flex items-center gap-2">
              <ShieldCheck size={18} />
              <h2 className="text-base font-semibold text-slate-950">Monitor summary</h2>
            </div>
            <p className="max-h-56 overflow-y-auto whitespace-pre-wrap break-words text-sm leading-6 text-slate-700">{monitorText}</p>
            <p className="mt-3 text-xs text-slate-500">
              Last response time: {bridgeDuration(statusQuery.data?.monitor) ? `${bridgeDuration(statusQuery.data?.monitor)}ms` : "-"}
            </p>
          </div>

          <div className="rounded-md border border-slate-200 bg-white p-5">
            <div className="mb-3 flex items-center gap-2">
              <Activity size={18} />
              <h2 className="text-base font-semibold text-slate-950">Runs</h2>
            </div>
            <div>
              {runs.map((run) => (
                <RunRow key={run.id} run={run} onRollback={(runId) => rollbackMutation.mutate(runId)} />
              ))}
              {runs.length === 0 && <p className="py-6 text-center text-sm text-slate-500">No runs yet.</p>}
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
