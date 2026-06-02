import { useNavigate } from "react-router";
import { AgentGrid } from "../components/chat/AgentGrid";
import { useI18n } from "../i18n";

export function AgentsPage() {
  const navigate = useNavigate();
  const { t } = useI18n();

  return (
    <div className="animate-in fade-in slide-in-from-bottom-4 duration-700 ease-out">
      <div className="mb-8">
        <p className="text-[11px] font-semibold uppercase tracking-[0.2em] text-indigo-500">
          {t("agentsPage.eyebrow")}
        </p>
        <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-950">
          {t("agentsPage.title")}
        </h1>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-500">
          {t("agentsPage.subtitle")}
        </p>
      </div>
      <AgentGrid
        showAll
        onSelect={(prompt, expertLabel) => {
          window.sessionStorage.setItem("opencmo_chat_draft", prompt);
          if (expertLabel) window.sessionStorage.setItem("opencmo_chat_expert", expertLabel);
          navigate("/chat");
        }}
      />
    </div>
  );
}
