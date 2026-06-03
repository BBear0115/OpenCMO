import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { History, Plus } from "lucide-react";
import { useChat } from "../hooks/useChat";
import { useChatContext } from "../hooks/useChatContext";
import { useProjects } from "../hooks/useProjects";
import { ChatContainer } from "../components/chat/ChatContainer";
import { ChatSidebar } from "../components/chat/ChatSidebar";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { useI18n } from "../i18n";

function parseProjectId(value: string | null): number | null {
  if (!value) return null;
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

export function ChatPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [initialProjectId] = useState<number | null>(() =>
    parseProjectId(searchParams.get("project_id")),
  );
  const initialSessionId = searchParams.get("session_id");
  const didApplyDefaultProject = useRef(false);
  const [mobileHistoryOpen, setMobileHistoryOpen] = useState(false);
  const chat = useChat(initialProjectId);
  const { data: projects } = useProjects();
  const { data: chatContext } = useChatContext(chat.projectId);
  const { t } = useI18n();
  const activeProject =
    projects?.find((project) => project.id === chat.projectId) ?? null;
  const currentProjectLabel =
    activeProject?.brand_name ??
    (chat.projectId != null ? `#${chat.projectId}` : t("chat.noProjectSelected"));
  const brandSessions = chat.sessions.filter((session) => session.project_id === chat.projectId).slice(0, 4);

  useEffect(() => {
    if (didApplyDefaultProject.current) return;
    if (initialProjectId != null || chat.projectId != null) return;
    const firstProject = projects?.[0];
    if (!firstProject) return;

    didApplyDefaultProject.current = true;
    void chat.selectProject(firstProject.id);
  }, [chat, chat.projectId, initialProjectId, projects]);

  useEffect(() => {
    if (!chat.sessionReady) return;
    const expertLabel = window.sessionStorage.getItem("opencmo_chat_expert");
    if (!expertLabel) return;
    window.sessionStorage.removeItem("opencmo_chat_expert");
    chat.selectAgent(expertLabel);
  }, [chat]);

  useEffect(() => {
    if (!chat.sessionReady || !initialSessionId || chat.sessionId === initialSessionId) return;
    if (!chat.sessions.some((session) => session.id === initialSessionId)) return;
    void chat.loadSession(initialSessionId);
  }, [chat, initialSessionId]);

  useEffect(() => {
    if (!chat.sessionReady) return;
    const currentProjectId = parseProjectId(searchParams.get("project_id"));
    if (currentProjectId === chat.projectId) return;

    const nextParams = new URLSearchParams(searchParams);
    if (chat.projectId != null) {
      nextParams.set("project_id", String(chat.projectId));
    } else {
      nextParams.delete("project_id");
    }
    setSearchParams(nextParams, { replace: true });
  }, [chat.projectId, chat.sessionReady, searchParams, setSearchParams]);

  if (!chat.sessionReady) return <LoadingSpinner />;

  return (
    <div className="flex h-[calc(100vh-7rem)] overflow-hidden">
      <ChatSidebar
        sessions={chat.sessions}
        activeSessionId={chat.sessionId}
        onSelect={chat.loadSession}
        onDelete={chat.removeSession}
        onNewChat={() => {
          void chat.resetChat();
        }}
        mobileOpen={mobileHistoryOpen}
        onCloseMobile={() => setMobileHistoryOpen(false)}
        showDesktop={false}
      />
      <div className="flex flex-1 flex-col min-w-0">
        <div className="mb-3 flex items-center gap-2 lg:hidden">
          <button
            type="button"
            onClick={() => setMobileHistoryOpen(true)}
            className="flex h-10 items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 text-sm font-medium text-slate-700 shadow-sm transition hover:border-slate-300 hover:text-slate-900"
          >
            <History size={16} />
            {t("chat.history")}
          </button>
          <button
            type="button"
            onClick={() => {
              void chat.resetChat();
            }}
            className="flex h-10 items-center gap-2 rounded-xl bg-slate-900 px-3 text-sm font-medium text-white shadow-sm transition hover:bg-slate-800"
          >
            <Plus size={16} />
            {t("chat.newChat")}
          </button>
        </div>
        <div className="mb-4 shrink-0 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.2em] text-indigo-500">
                {t("chat.currentProject")}
              </p>
              <h1 className="mt-1 text-lg font-semibold text-slate-900">
                {currentProjectLabel}
              </h1>
              <p className="mt-1 text-sm text-slate-500">
                {t("chat.projectHint")}
              </p>
              {chat.projectId != null ? (
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => { void chat.resetChat(chat.projectId); }}
                    className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-slate-900 px-3 text-xs font-semibold text-white"
                  >
                    <Plus size={13} />
                    {t("chat.newChat")}
                  </button>
                  {brandSessions.map((session) => (
                    <button
                      key={session.id}
                      type="button"
                      onClick={() => { void chat.loadSession(session.id); }}
                      className={`inline-flex h-8 max-w-[180px] items-center rounded-lg border px-3 text-xs font-medium ${
                        session.id === chat.sessionId ? "border-indigo-200 bg-indigo-50 text-indigo-700" : "border-slate-200 text-slate-600 hover:bg-slate-50"
                      }`}
                    >
                      <span className="truncate">{session.title || t("chat.newChat")}</span>
                    </button>
                  ))}
                </div>
              ) : null}
            </div>

            <label className="flex w-full max-w-sm flex-col gap-1 text-sm text-slate-500">
              <span>{t("chat.selectProject")}</span>
              <select
                value={chat.projectId ?? ""}
                onChange={(event) => {
                  void chat.selectProject(parseProjectId(event.target.value));
                }}
                className="rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-700 outline-none transition focus:border-indigo-400 focus:ring-2 focus:ring-indigo-100"
              >
                {(projects ?? []).map((project) => (
                  <option key={project.id} value={project.id}>
                    {project.brand_name}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>
        <ChatContainer
          messages={chat.messages}
          isStreaming={chat.isStreaming}
          currentAgent={chat.currentAgent}
          sendMessage={chat.sendMessage}
          hasMessages={chat.messages.length > 0}
          projectId={chat.projectId}
          projectContext={chatContext ?? null}
          projects={projects ?? []}
          onSelectProject={(projectId) => { void chat.selectProject(projectId); }}
          onSelectAgent={chat.selectAgent}
        />
      </div>
    </div>
  );
}
