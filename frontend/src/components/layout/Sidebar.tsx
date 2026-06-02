import { useState } from "react";
import { Link, useLocation } from "react-router";
import {
  LayoutDashboard,
  MessageSquare,
  CheckSquare,
  FolderOpen,
  ShieldCheck,
  Globe2,
  Library,
  UsersRound,
  Settings,
  X,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { listProjects } from "../../api/projects";
import { listSessions } from "../../api/chat";
import { useSettings } from "../../hooks/useSettings";
import { getEffectiveKeyStatus } from "../../api/userKeys";
import { useI18n } from "../../i18n";
import type { TranslationKey } from "../../i18n";
import { SettingsDialog } from "../settings/SettingsDialog";
import { useAuth } from "../auth/useAuth";

const NAV: { to: string; labelKey: TranslationKey; icon: typeof LayoutDashboard }[] = [
  { to: "/console", labelKey: "nav.dashboard", icon: LayoutDashboard },
  { to: "/approvals", labelKey: "nav.approvals", icon: CheckSquare },
  { to: "/chat", labelKey: "nav.aiChat", icon: MessageSquare },
  { to: "/agents", labelKey: "nav.agents", icon: UsersRound },
  { to: "/website-ops", labelKey: "nav.websiteOps", icon: Globe2 },
  { to: "/skills", labelKey: "nav.skills", icon: Library },
];

export function Sidebar({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const { pathname } = useLocation();
  const { t } = useI18n();
  const { isAdmin, user, account } = useAuth();
  const [showSettings, setShowSettings] = useState(false);
  const settingsQuery = useSettings();
  const keyStatus = getEffectiveKeyStatus(settingsQuery.data);
  const needsSetup = !keyStatus.effective.llm;
  const { data: projects } = useQuery({
    queryKey: ["projects"],
    queryFn: listProjects,
  });
  const { data: chatSessions } = useQuery({
    queryKey: ["chat-sessions"],
    queryFn: listSessions,
  });

  return (
    <>
      <aside
        className={`fixed inset-y-0 left-0 z-30 flex w-64 transform flex-col bg-[#f9f9f9] border-r border-[#ececec] transition-transform lg:static lg:translate-x-0 ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-14 items-center justify-between px-4 mt-2">
          <Link to="/console" className="leading-tight" onClick={onClose}>
            <span className="block text-lg font-semibold tracking-tight text-slate-800">OpenCMO</span>
            <span className="block text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-400">OPC版</span>
          </Link>
          <button className="text-slate-400 hover:text-slate-800 transition-colors lg:hidden" onClick={onClose}>
            <X size={20} />
          </button>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {[...NAV, ...(isAdmin ? [{ to: "/admin", labelKey: "trial.adminNav" as TranslationKey, icon: ShieldCheck }] : [])].map(({ to, labelKey, icon: Icon }) => {
            const active = to === "/console" ? pathname === to || pathname === "/workspace" : pathname.startsWith(to);
            return (
              <Link
                key={to}
                to={to}
                onClick={onClose}
                className={`flex items-center gap-3 rounded-lg px-3 py-2 text-[14px] font-medium transition-all duration-200 ${
                  active
                    ? "bg-black/[0.04] text-slate-900"
                    : "text-slate-600 hover:bg-black/[0.03] hover:text-slate-900 active:scale-[0.98]"
                }`}
              >
                <Icon size={18} className={`transition-colors ${active ? "text-slate-800" : "text-slate-500"}`} />
                {t(labelKey)}
              </Link>
            );
          })}
        </nav>

        {projects && projects.length > 0 && (
          <div className="pt-4 pb-2 px-3">
            <p className="mb-1.5 px-3 text-[11px] font-semibold text-slate-400">
              {t("nav.projects")}
            </p>
            <div className="space-y-0.5">
              {projects.map((p) => {
                const sessions = (chatSessions ?? []).filter((session) => session.project_id === p.id).slice(0, 2);
                return (
                  <div key={p.id}>
                    <Link
                      to={`/projects/${p.id}`}
                      onClick={onClose}
                      className={`group flex items-center gap-2 rounded-lg px-3 py-1.5 text-[13px] transition-all duration-200 ${
                        pathname === `/projects/${p.id}`
                          ? "bg-black/[0.04] text-slate-900 font-medium"
                          : "text-slate-600 hover:bg-black/[0.03] hover:text-slate-900"
                      }`}
                    >
                      <FolderOpen size={14} className="transition-colors text-slate-400 group-hover:text-slate-600" />
                      <span className="truncate">{p.brand_name}</span>
                    </Link>
                    <div className="ml-6 mt-0.5 space-y-0.5 border-l border-slate-200 pl-2">
                      <Link
                        to={`/chat?project_id=${p.id}`}
                        onClick={onClose}
                        className="block truncate rounded-md px-2 py-1 text-[12px] text-slate-500 hover:bg-black/[0.03] hover:text-slate-900"
                      >
                        {t("chat.newChat")}
                      </Link>
                      {sessions.map((session) => (
                        <Link
                          key={session.id}
                          to={`/chat?project_id=${p.id}&session_id=${session.id}`}
                          onClick={onClose}
                          className="block truncate rounded-md px-2 py-1 text-[12px] text-slate-500 hover:bg-black/[0.03] hover:text-slate-900"
                          title={session.title || t("chat.newChat")}
                        >
                          {session.title || t("chat.newChat")}
                        </Link>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Settings button at bottom */}
        <div className="p-3 mb-2">
          <div className="mb-2 rounded-lg bg-white px-3 py-2 text-xs text-slate-500 ring-1 ring-slate-200">
            {user ? (
              <>
                <p className="truncate font-semibold text-slate-800">{user.name || user.email}</p>
                <p className="truncate">{user.email}</p>
                <div className="mt-2 flex items-center justify-between gap-2 border-t border-slate-100 pt-2">
                  <span className="truncate">{account?.name || t("account.accountMissing")}</span>
                  <span className="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold uppercase text-slate-600">{user.role}</span>
                </div>
              </>
            ) : (
              <p className="font-medium text-amber-700">{t("account.identityUnavailable")}</p>
            )}
          </div>
          <button
            onClick={() => setShowSettings(true)}
            className="group flex w-full items-center gap-3 rounded-lg px-3 py-2 text-[14px] font-medium text-slate-600 transition-all duration-200 hover:bg-black/[0.03] hover:text-slate-900 active:scale-[0.98]"
          >
            <span className="relative">
              <Settings size={18} className="transition-transform group-hover:rotate-45 text-slate-500 group-hover:text-slate-700" />
              {needsSetup && (
                <span className="absolute -top-0.5 -right-0.5 h-2 w-2 rounded-full bg-rose-500" />
              )}
            </span>
            {t("settings.title")}
          </button>
        </div>
      </aside>

      {showSettings && <SettingsDialog onClose={() => setShowSettings(false)} />}
    </>
  );
}
