import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Copy,
  ExternalLink,
  Globe2,
  Link as LinkIcon,
  MessageSquare,
  History,
  Mic,
  MicOff,
  Paperclip,
  Plus,
  Sparkles,
  RefreshCw,
  RotateCcw,
  Send,
  Wand2,
  ShieldCheck,
  X,
  XCircle,
} from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { type ChangeEvent, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { structureVoiceTranscript } from "../api/chat";
import { createMonitor } from "../api/monitors";
import { getProject, listProjects } from "../api/projects";
import {
  draftWebsiteOpsGoal,
  getWebsiteOpsDefaultProject,
  getWebsiteOpsStatus,
  listWebsiteOpsConversations,
  listWebsiteOpsMessages,
  listWebsiteOpsRuns,
  rollbackWebsiteOpsRun,
  runWebsiteOpsAction,
  sendWebsiteOpsChat,
  updateWebsiteOpsGoal,
  updateWebsiteOpsSchedule,
  type WebsiteOpsAudienceMonitor,
  type WebsiteOpsAttribution,
  type WebsiteOpsConversation,
  type WebsiteOpsMessage,
  type WebsiteOpsRun,
} from "../api/websiteOps";
import { ProjectTabs } from "../components/project/ProjectTabs";
import { useI18n } from "../i18n";
import type { Project } from "../types";

type SpeechRecognitionEventLike = Event & {
  resultIndex: number;
  results: ArrayLike<{
    isFinal: boolean;
    0: { transcript: string };
  }>;
};

type SpeechRecognitionErrorEventLike = Event & {
  error?: string;
};

type SpeechRecognitionLike = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
};

type SpeechRecognitionConstructor = new () => SpeechRecognitionLike;

type ChatImageAttachment = { name: string; type: string; size: number };
type ChatFileAttachment = { name: string; type: string; size: number; textPreview: string };

declare global {
  interface Window {
    SpeechRecognition?: SpeechRecognitionConstructor;
    webkitSpeechRecognition?: SpeechRecognitionConstructor;
  }
}

function normalizeSpeechLocale(locale: string) {
  if (locale.startsWith("zh")) return "zh-CN";
  if (locale.startsWith("es")) return "es-ES";
  return "en-US";
}

function asText(value: unknown): string {
  if (value == null || value === "") return "-";
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  if (Array.isArray(value)) return value.map(asText).filter((item) => item !== "-").join("\n");
  if (typeof value === "object") {
    const record = value as Record<string, unknown>;
    for (const key of ["raw", "summary", "message", "stdout", "text", "error"]) {
      if (typeof record[key] === "string" && record[key]) return record[key];
    }
    return Object.entries(record)
      .filter(([, item]) => item != null && item !== "")
      .map(([key, item]) => `${key}: ${asText(item)}`)
      .join("\n") || "-";
  }
  return String(value);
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

function normalizeWebsiteUrl(value: string) {
  const trimmed = value.trim();
  if (!trimmed) return "";
  return trimmed.includes("://") ? trimmed : `https://${trimmed}`;
}

function deriveBrandFromUrl(value: string) {
  try {
    const host = new URL(normalizeWebsiteUrl(value)).hostname.replace(/^www\./, "");
    const label = host.split(".")[0] || host;
    return label ? label.charAt(0).toUpperCase() + label.slice(1) : "";
  } catch {
    return "";
  }
}

function postUrl(post: Record<string, unknown>) {
  return asText(post.url ?? post.href ?? post.permalink ?? post.link);
}

function cronToBeijingTime(cronExpr?: string | null) {
  const [minute, hour] = (cronExpr ?? "").split(" ");
  const utcHour = Number(hour);
  const minuteNumber = Number(minute);
  if (!Number.isFinite(utcHour) || !Number.isFinite(minuteNumber)) return "09:00";
  const beijingHour = (utcHour + 8) % 24;
  return `${String(beijingHour).padStart(2, "0")}:${String(minuteNumber).padStart(2, "0")}`;
}

function beijingTimeToUtcCron(value: string) {
  const [hour = "9", minute = "0"] = value.split(":");
  const beijingHour = Number(hour);
  const minuteNumber = Number(minute);
  if (!Number.isFinite(beijingHour) || !Number.isFinite(minuteNumber)) return "0 1 * * *";
  const utcHour = (beijingHour + 16) % 24;
  return `${Math.max(0, Math.min(59, minuteNumber))} ${utcHour} * * *`;
}

const websiteOpsCopy = {
  en: {
    loading: "Loading Website Ops project...",
    noProject: "No Website Ops project is configured.",
    title: "AI Native Brand Website",
    subtitle: "Operate the AI-native brand website through a continuous agent conversation backed by real tools, verification, and rollback evidence.",
    currentSite: "Current site",
    chooseSite: "Choose a site",
    addWebsite: "Add Website",
    addWebsiteTitle: "Add website",
    addWebsiteBody: "Create a monitored website and open its Website Ops workspace.",
    websiteUrl: "Website URL",
    websiteUrlPlaceholder: "https://example.com",
    brandName: "Brand name",
    brandNamePlaceholder: "Optional, inferred from domain",
    cancel: "Cancel",
    creating: "Creating...",
    createWebsite: "Create website",
    createError: "Could not create website.",
    scan: "Scan",
    fullAuto: "full auto",
    latestPublish: "Latest publish",
    noCompletedPublish: "No completed publish",
    agentName: "OpenCMO Website Ops Expert",
    agentConversation: "AI Website Agent · OpenCMO Website Ops Expert",
    conversationHint: "Keep one continuous website conversation. Tool calls, reviews, and verification stay traceable in the flow.",
    noConversations: "No conversations",
    noMessages: "No OpenCMO Website Ops Expert messages yet.",
    chatPlaceholder: "Ask the OpenCMO Website Ops Expert to inspect, plan, publish, edit, verify, or roll back",
    send: "Send",
    websiteLinks: "Website links",
    linkCount: "{{count}} links",
    collapse: "Collapse",
    expandAll: "Show all",
    open: "Open",
    copy: "Copy",
    copied: "Copied",
    noLinks: "No website links returned by website-cli.",
    dailyAutomation: "Daily automation",
    automationSettings: "Automation settings",
    publishTime: "Publish time",
    contentDirection: "Content direction",
    contentDirectionPlaceholder: "Describe the topic, audience, tone, constraints, or paste a brief.",
    goalSettings: "Requirement background",
    goalHint: "Defines what Website Ops should optimize for across hosting, GEO, SEO, crawler monitoring, attribution, and WeCom leads.",
    businessIntro: "Business intro",
    targetKeywords: "Target keywords",
    serviceRegions: "Service regions",
    corePages: "Core pages",
    aiDraftGoal: "AI draft",
    aiDraftGoalTitle: "Draft requirement background",
    aiDraftGoalHint: "Write a few plain sentences. The OpenCMO Website Ops Expert will expand them into a structured requirement background.",
    aiDraftGoalPlaceholder: "Example: Build customer website hosting, automatic GEO content updates, crawler monitoring, and WeCom lead attribution.",
    generateGoal: "Generate draft",
    applyingDraft: "Generating...",
    saveGoal: "Save background",
    goalSaved: "Background saved",
    uploadBrief: "Upload brief",
    fileLoaded: "File loaded",
    saveAutomation: "Save automation",
    savingAutomation: "Saving...",
    automationSaved: "Automation updated",
    automationHint: "Scheduled Website Ops will monitor, plan, publish, verify, and keep rollback coverage automatically.",
    status: "Status",
    enabled: "enabled",
    notEnabled: "not enabled",
    cron: "Cron",
    lastRun: "Last run",
    monitorSummary: "Monitor summary",
    lastResponseTime: "Last response time",
    runs: "Runs",
    noRuns: "No runs yet.",
    rollback: "Rollback",
    noBackup: "No backup",
    analyticsTitle: "Monitoring & Ops overview",
    analyticsSubtitle: "Signals from the website bridge, runs, schedule, monitor summary, audience split, and publishing history.",
    healthOverview: "Health overview",
    runOutcome: "Run outcomes",
    responseTime: "Response time",
    contentOps: "Content operations",
    opsPipeline: "Operating pipeline",
    strategyBoard: "Strategy board",
    monitorData: "Audience monitor",
    referrers: "Refs",
    genuineClicks: "Genuine clicks",
    suspiciousFiltered: "Suspicious filtered",
    latestSignal: "Latest signal",
    publishSuccessRate: "Publish success",
    publishedContent: "Published content",
    linkInventory: "Link inventory",
    scheduleHealth: "Schedule",
    contentCadence: "Content cadence",
    monitoringRisk: "Monitoring risk",
    contentGap: "Content gap",
    rollbackSafety: "Rollback safety",
    completed: "Completed",
    failed: "Failed",
    rolledBack: "Rolled back",
    running: "Running",
    pending: "Pending",
    healthy: "Healthy",
    attention: "Needs attention",
    unavailable: "Unavailable",
    monitorStage: "Monitor",
    planStage: "Plan",
    publishStage: "Publish",
    verifyStage: "Verify",
    rollbackStage: "Rollback",
    noChartData: "No chart data yet.",
    audienceSplit: "Audience split",
    humanVisits: "Human",
    agentVisits: "Agent",
    crawlerVisits: "Crawler",
    unknownVisits: "Unknown",
    audienceConfidence: "Confidence",
    detectedSignals: "Detected signals",
    attributionTitle: "Attribution loop",
    attributionSubtitle: "Content, crawler/reference, website visit, and WeCom lead signals connected for review.",
    attributionContent: "Content versions",
    attributionAI: "AI/crawler signals",
    attributionVisits: "Website visits",
    attributionLeads: "WeCom leads",
    attributionNext: "Next optimization",
    tabOverview: "Overview",
    tabAgent: "AI Website Agent · OpenCMO Website Ops Expert",
    tabGenerate: "Generation Ops",
    tabMonitor: "Monitoring Attribution",
    tabRollback: "Ops & Rollback",
    tabEvolution: "Self-evolution",
    historyTasks: "Task history",
    activeTasks: "Active {{count}}",
    recentTasks: "Recent tasks",
    pendingTasks: "Pending confirmation",
    viewAllTasks: "View all tasks",
    currentPolicy: "Approval reserved: direct execution now",
    modelDefault: "Default model",
    skillEntry: "Skills",
    attachImage: "Upload image",
    attachFile: "Attach file",
    voiceInput: "Voice",
    voiceFinish: "Finish",
    voiceRecording: "Recording. Speak naturally.",
    voiceListening: "Listening...",
    voiceTranscribing: "Transcribing in real time...",
    voiceStructuring: "Structuring transcript...",
    voiceDone: "Structured transcript is ready. Review and send when ready.",
    voiceDoneFallback: "Transcript cleaned locally. Review and send when ready.",
    voiceFailed: "Voice input failed. Try again.",
    voiceUnsupported: "Voice input is not supported in this browser.",
    voicePermissionDenied: "Microphone permission was denied.",
    voiceNoSpeech: "No speech was detected.",
    voiceStructureFailed: "Could not structure the transcript. Original transcript was kept.",
    brandSpace: "Brand space",
    emptyAgentTitle: "Start operating this website",
    emptyAgentBody: "Ask for an inspection, an optimization idea, a publish task, or a verification follow-up.",
  },
  zh: {
    loading: "正在加载官网运营项目...",
    noProject: "未配置官网运营项目。",
    title: "AI原生品牌官网",
    subtitle: "围绕同一个官网持续对话，OpenCMO 官网运营专家在背后调用真实工具完成检查、修改、验证与回滚。",
    currentSite: "当前官网",
    chooseSite: "选择官网",
    addWebsite: "添加官网",
    addWebsiteTitle: "添加官网",
    addWebsiteBody: "创建一个被监控的官网，并打开它的官网运营工作区。",
    websiteUrl: "官网 URL",
    websiteUrlPlaceholder: "https://example.com",
    brandName: "品牌名",
    brandNamePlaceholder: "可选，默认从域名推断",
    cancel: "取消",
    creating: "创建中...",
    createWebsite: "创建官网",
    createError: "官网创建失败。",
    scan: "扫描",
    fullAuto: "全自动",
    latestPublish: "最近发布",
    noCompletedPublish: "暂无已完成发布",
    agentName: "OpenCMO 官网运营专家",
    agentConversation: "AI官网智能体 · OpenCMO 官网运营专家",
    conversationHint: "围绕同一官网持续追问、修改和验证；工具调用与审计结果会写回对话流。",
    noConversations: "暂无对话",
    noMessages: "暂无 OpenCMO 官网运营专家消息。",
    chatPlaceholder: "让 OpenCMO 官网运营专家检查、规划、发布、修改、验证或回滚官网",
    send: "发送",
    websiteLinks: "官网链接",
    linkCount: "{{count}} 个链接",
    collapse: "收起",
    expandAll: "展开全部",
    open: "打开",
    copy: "复制",
    copied: "已复制",
    noLinks: "website-cli 未返回官网链接。",
    dailyAutomation: "每日自动化",
    automationSettings: "自动化设置",
    publishTime: "发布时间",
    contentDirection: "内容方向",
    contentDirectionPlaceholder: "输入主题、受众、语气、限制，或粘贴大体方向。",
    goalSettings: "需求背景",
    goalHint: "定义官网运营要围绕托管、GEO、SEO、爬虫监控、归因和企微线索持续优化的目标。",
    businessIntro: "业务介绍",
    targetKeywords: "目标关键词",
    serviceRegions: "服务区域",
    corePages: "核心页面",
    aiDraftGoal: "AI 编写",
    aiDraftGoalTitle: "编写需求背景",
    aiDraftGoalHint: "输入几句基本说明，OpenCMO 官网运营专家会扩写成结构化的需求背景。生成后你可以再编辑并保存。",
    aiDraftGoalPlaceholder: "例如：我们要给客户托管官网，自动更新 GEO 内容，监控大模型爬虫，并打通企微线索归因。",
    generateGoal: "生成草稿",
    applyingDraft: "生成中...",
    saveGoal: "保存需求背景",
    goalSaved: "需求背景已保存",
    uploadBrief: "上传内容文件",
    fileLoaded: "文件已读取",
    saveAutomation: "保存自动化",
    savingAutomation: "保存中...",
    automationSaved: "自动化已更新",
    automationHint: "排程触发后会自动监控、规划、发布、验证并保留回滚。",
    status: "状态",
    enabled: "已启用",
    notEnabled: "未启用",
    cron: "Cron",
    lastRun: "上次运行",
    monitorSummary: "监控摘要",
    lastResponseTime: "上次响应时间",
    runs: "运行记录",
    noRuns: "暂无运行记录。",
    rollback: "回滚",
    noBackup: "无备份",
    analyticsTitle: "监控与运营总览",
    analyticsSubtitle: "基于官网桥接、运行记录、排程、监控摘要、人/Agent/爬虫分类和发布历史生成。",
    healthOverview: "健康总览",
    runOutcome: "运行结果",
    responseTime: "响应耗时",
    contentOps: "内容运营",
    opsPipeline: "运营流程",
    strategyBoard: "策略看板",
    monitorData: "访问监控",
    referrers: "来源数",
    genuineClicks: "真实点击",
    suspiciousFiltered: "已过滤可疑",
    latestSignal: "最新信号",
    publishSuccessRate: "发布成功率",
    publishedContent: "已发布内容",
    linkInventory: "链接库存",
    scheduleHealth: "排程",
    contentCadence: "内容节奏",
    monitoringRisk: "监控风险",
    contentGap: "内容缺口",
    rollbackSafety: "回滚安全",
    completed: "完成",
    failed: "失败",
    rolledBack: "已回滚",
    running: "运行中",
    pending: "待处理",
    healthy: "健康",
    attention: "需关注",
    unavailable: "不可用",
    monitorStage: "监控",
    planStage: "方案",
    publishStage: "发布",
    verifyStage: "验证",
    rollbackStage: "回滚",
    noChartData: "暂无图表数据。",
    audienceSplit: "访问者分类",
    humanVisits: "人类",
    agentVisits: "Agent",
    crawlerVisits: "爬虫",
    unknownVisits: "未知",
    audienceConfidence: "置信度",
    detectedSignals: "识别信号",
    attributionTitle: "归因链路",
    attributionSubtitle: "把内容、爬虫/AI 引用、官网访问和企微线索连成可复盘链路。",
    attributionContent: "内容版本",
    attributionAI: "AI/爬虫信号",
    attributionVisits: "官网访问",
    attributionLeads: "企微线索",
    attributionNext: "下一步优化",
    tabOverview: "总览",
    tabAgent: "AI官网智能体 · OpenCMO 官网运营专家",
    tabGenerate: "生成运营",
    tabMonitor: "监控归因",
    tabRollback: "运维回滚",
    tabEvolution: "自进化建议",
    historyTasks: "历史任务",
    activeTasks: "进行中 {{count}}",
    recentTasks: "最近任务",
    pendingTasks: "待确认任务",
    viewAllTasks: "查看全部任务",
    currentPolicy: "审批节点已预留：当前策略为直接执行",
    modelDefault: "默认模型",
    skillEntry: "技能",
    attachImage: "上传图片",
    attachFile: "上传附件",
    voiceInput: "语音",
    voiceFinish: "完成",
    voiceRecording: "录音中，可以自然表达。",
    voiceListening: "正在收听...",
    voiceTranscribing: "实时转写中...",
    voiceStructuring: "正在结构化整理...",
    voiceDone: "整理完成，可检查后手动发送。",
    voiceDoneFallback: "已用本地规则清理，可检查后手动发送。",
    voiceFailed: "语音输入失败，请重试。",
    voiceUnsupported: "当前浏览器不支持语音输入。",
    voicePermissionDenied: "麦克风权限被拒绝。",
    voiceNoSpeech: "没有检测到语音。",
    voiceStructureFailed: "结构化整理失败，已保留原始转写。",
    brandSpace: "品牌空间",
    emptyAgentTitle: "开始运营这个官网",
    emptyAgentBody: "可以让智能体检查状态、生成优化建议、发布内容，或追问验证结果。",
  },
} as const;

type WebsiteOpsCopy = Record<keyof typeof websiteOpsCopy.en, string>;

function copyText(template: string, values: Record<string, string | number>) {
  return Object.entries(values).reduce((text, [key, value]) => text.replaceAll(`{{${key}}}`, String(value)), template);
}

function normalizeWebsiteOpsDisplayText(value: string | null | undefined, copy: WebsiteOpsCopy) {
  return (value ?? "")
    .replaceAll("Hermes", copy.agentName)
    .replaceAll("AI官网智能体", copy.agentName)
    .replaceAll("AI Website Agent", copy.agentName)
    .replaceAll("OpenCMO Agent", copy.agentName)
    .replaceAll("OpenCMO Website Ops Reviewer", copy.agentName)
    .replaceAll("Website Agent", copy.agentName);
}

function MessageBubble({ message, copy }: { message: WebsiteOpsMessage; copy: WebsiteOpsCopy }) {
  const isTool = message.role === "tool";
  const isUser = message.role === "user";
  const displayAgent = isUser ? "You" : copy.agentName;
  return (
    <div className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}>
      {!isUser && (
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-slate-950 text-white">
          {isTool ? <Activity size={16} /> : <Bot size={16} />}
        </div>
      )}
      <div className={`max-w-[82%] rounded-md border px-4 py-3 text-sm ${isUser ? "border-slate-900 bg-slate-950 text-white" : "border-slate-200 bg-white text-slate-800"}`}>
        <div className={`mb-1 flex items-center justify-between gap-3 text-xs ${isUser ? "text-slate-300" : "text-slate-500"}`}>
          <span>{displayAgent}</span>
          <span>{message.created_at}</span>
        </div>
        <p className="whitespace-pre-wrap break-words leading-6">{isUser ? message.content : normalizeWebsiteOpsDisplayText(message.content, copy)}</p>
      </div>
    </div>
  );
}

function RunRow({ run, onRollback, copy }: { run: WebsiteOpsRun; onRollback: (runId: number) => void; copy: WebsiteOpsCopy }) {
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
          <RotateCcw size={13} /> {copy.rollback}
        </button>
      ) : (
        <span className="text-xs text-slate-400">{copy.noBackup}</span>
      )}
    </div>
  );
}

function WebsiteLinkList({ posts, copy }: { posts: Array<Record<string, unknown>>; copy: WebsiteOpsCopy }) {
  const [expanded, setExpanded] = useState(false);
  const [copiedUrl, setCopiedUrl] = useState<string | null>(null);
  const visiblePosts = expanded ? posts : posts.slice(0, 5);

  const handleCopy = async (url: string) => {
    await navigator.clipboard.writeText(url);
    setCopiedUrl(url);
    window.setTimeout(() => setCopiedUrl(null), 1500);
  };

  return (
    <div className="rounded-md border border-slate-200 bg-white p-5">
      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-2">
          <LinkIcon size={18} />
          <div>
            <h2 className="text-base font-semibold text-slate-950">{copy.websiteLinks}</h2>
            <p className="mt-0.5 text-xs text-slate-500">{copyText(copy.linkCount, { count: posts.length })}</p>
          </div>
        </div>
        {posts.length > 5 && (
          <button onClick={() => setExpanded((value) => !value)} className="inline-flex items-center justify-center gap-2 rounded-md border border-slate-200 px-3 py-2 text-sm text-slate-700 hover:bg-slate-50">
            {expanded ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
            {expanded ? copy.collapse : copy.expandAll}
          </button>
        )}
      </div>

      {posts.length === 0 ? (
        <div className="rounded-md border border-dashed border-slate-300 px-4 py-8 text-center text-sm text-slate-500">{copy.noLinks}</div>
      ) : (
        <div className="divide-y divide-slate-100">
          {visiblePosts.map((post, index) => {
            const url = postUrl(post);
            const title = asText(post.title ?? post.slug ?? url);
            return (
              <div key={`${String(post.slug ?? url)}-${index}`} className="grid gap-3 py-3 md:grid-cols-[minmax(0,1fr)_110px_112px] md:items-center">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-slate-900">{title}</p>
                  <p className="mt-1 truncate font-mono text-xs text-slate-500">{asText(post.slug)}</p>
                  <p className="mt-1 break-all text-xs text-slate-500 md:hidden">{url}</p>
                </div>
                <p className="text-xs text-slate-500">{asText(post.date)}</p>
                <div className="flex items-center gap-2">
                  {url !== "-" && (
                    <a href={url} target="_blank" rel="noreferrer" className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-200 text-slate-700 hover:bg-slate-50" title={copy.open}>
                      <ExternalLink size={14} />
                    </a>
                  )}
                  {url !== "-" && (
                    <button onClick={() => handleCopy(url)} className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-200 text-slate-700 hover:bg-slate-50" title={copiedUrl === url ? copy.copied : copy.copy}>
                      <Copy size={14} />
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}


function extractNumber(text: string, pattern: RegExp) {
  const match = text.match(pattern);
  return match ? Number(match[1]) : null;
}

function parseReferrerMonitor(text: string) {
  return {
    totalRefs: extractNumber(text, /(\d+)\s+total refs/i),
    external: extractNumber(text, /\((\d+)\s+external/i),
    noise: extractNumber(text, /(\d+)\s+noise/i),
    suspicious: extractNumber(text, /(\d+)\s+suspicious filtered/i),
    genuineClicks: extractNumber(text, /(\d+)\s+genuine clicks/i),
    latest: text.match(/Latest:\s*([^\n]+)/i)?.[1] ?? null,
  };
}

function runCounts(runs: WebsiteOpsRun[]) {
  return {
    completed: runs.filter((run) => run.status === "completed").length,
    failed: runs.filter((run) => run.status === "failed").length,
    rolledBack: runs.filter((run) => run.status === "rolled_back").length,
    running: runs.filter((run) => run.status === "running" || run.status === "queued").length,
  };
}

function percent(numerator: number, denominator: number) {
  if (!denominator) return "-";
  return `${Math.round((numerator / denominator) * 100)}%`;
}

function MiniMetric({ label, value, tone = "slate" }: { label: string; value: string | number; tone?: "slate" | "emerald" | "amber" | "rose" }) {
  const tones = {
    slate: "bg-slate-50 text-slate-700 ring-slate-200",
    emerald: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    amber: "bg-amber-50 text-amber-700 ring-amber-200",
    rose: "bg-rose-50 text-rose-700 ring-rose-200",
  } as const;
  return (
    <div className={`rounded-md px-3 py-2 ring-1 ${tones[tone]}`}>
      <p className="text-xs opacity-75">{label}</p>
      <p className="mt-1 text-lg font-semibold">{value}</p>
    </div>
  );
}

function HealthOverview({ copy, bridgeOnline, hermesOnline, scheduleEnabled, monitorAvailable }: { copy: WebsiteOpsCopy; bridgeOnline: boolean; hermesOnline: boolean; scheduleEnabled: boolean; monitorAvailable: boolean }) {
  const items = [
    { label: "Bridge", ok: bridgeOnline },
    { label: copy.agentName, ok: hermesOnline },
    { label: copy.monitorData, ok: monitorAvailable },
    { label: copy.scheduleHealth, ok: scheduleEnabled },
  ];
  return (
    <div className="rounded-md border border-slate-200 bg-white p-5">
      <h2 className="text-base font-semibold text-slate-950">{copy.healthOverview}</h2>
      <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {items.map((item) => (
          <div key={item.label} className="flex items-center justify-between rounded-md border border-slate-100 px-3 py-3">
            <span className="text-sm text-slate-600">{item.label}</span>
            <span className={`rounded-full px-2 py-1 text-xs ring-1 ${statusTone(item.ok ? "online" : "offline")}`}>{item.ok ? copy.healthy : copy.attention}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function RunOutcomeChart({ copy, runs }: { copy: WebsiteOpsCopy; runs: WebsiteOpsRun[] }) {
  const counts = runCounts(runs);
  const data = [
    { name: copy.completed, value: counts.completed, color: "#059669" },
    { name: copy.failed, value: counts.failed, color: "#e11d48" },
    { name: copy.rolledBack, value: counts.rolledBack, color: "#d97706" },
    { name: copy.running, value: counts.running, color: "#475569" },
  ];
  const hasData = data.some((item) => item.value > 0);
  return (
    <div className="rounded-md border border-slate-200 bg-white p-5">
      <div className="mb-4 flex items-center justify-between gap-3">
        <h2 className="text-base font-semibold text-slate-950">{copy.runOutcome}</h2>
        <span className="text-xs text-slate-500">{runs.length}</span>
      </div>
      {hasData ? (
        <ResponsiveContainer width="100%" height={220}>
          <BarChart data={data}>
            <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
            <XAxis dataKey="name" tick={{ fontSize: 11 }} stroke="#94a3b8" />
            <YAxis allowDecimals={false} tick={{ fontSize: 11 }} stroke="#94a3b8" />
            <Tooltip contentStyle={{ borderRadius: 8, border: "1px solid #e2e8f0", fontSize: 12 }} />
            <Bar dataKey="value" radius={[4, 4, 0, 0]}>{data.map((entry) => <Cell key={entry.name} fill={entry.color} />)}</Bar>
          </BarChart>
        </ResponsiveContainer>
      ) : (
        <div className="flex h-[220px] items-center justify-center rounded-md border border-dashed border-slate-200 text-sm text-slate-500">{copy.noChartData}</div>
      )}
    </div>
  );
}

function OpsPipeline({ copy, bridgeOnline, hermesOnline, latestPublished, monitorAvailable, hasRollback }: { copy: WebsiteOpsCopy; bridgeOnline: boolean; hermesOnline: boolean; latestPublished?: WebsiteOpsRun; monitorAvailable: boolean; hasRollback: boolean }) {
  const stages = [
    { label: copy.monitorStage, ok: bridgeOnline && monitorAvailable },
    { label: copy.planStage, ok: hermesOnline },
    { label: copy.publishStage, ok: Boolean(latestPublished) },
    { label: copy.verifyStage, ok: bridgeOnline && Boolean(latestPublished) },
    { label: copy.rollbackStage, ok: hasRollback },
  ];
  return (
    <div className="rounded-md border border-slate-200 bg-white p-5">
      <h2 className="text-base font-semibold text-slate-950">{copy.opsPipeline}</h2>
      <div className="mt-4 grid gap-2 sm:grid-cols-5">
        {stages.map((stage) => (
          <div key={stage.label} className="rounded-md border border-slate-100 p-3">
            <p className="text-sm font-medium text-slate-900">{stage.label}</p>
            <p className={`mt-2 inline-flex rounded-full px-2 py-1 text-xs ring-1 ${statusTone(stage.ok ? "online" : "running")}`}>{stage.ok ? copy.completed : copy.pending}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

function ContentOpsPanel({ copy, posts, runs, latestPublished }: { copy: WebsiteOpsCopy; posts: Array<Record<string, unknown>>; runs: WebsiteOpsRun[]; latestPublished?: WebsiteOpsRun }) {
  const publishRuns = runs.filter((run) => run.action === "publish_post");
  const publishOk = publishRuns.filter((run) => run.status === "completed").length;
  return (
    <div className="rounded-md border border-slate-200 bg-white p-5">
      <h2 className="text-base font-semibold text-slate-950">{copy.contentOps}</h2>
      <div className="mt-4 grid gap-3 sm:grid-cols-3">
        <MiniMetric label={copy.publishSuccessRate} value={percent(publishOk, publishRuns.length)} tone={publishOk ? "emerald" : "slate"} />
        <MiniMetric label={copy.publishedContent} value={publishOk} tone="slate" />
        <MiniMetric label={copy.linkInventory} value={posts.length} tone={posts.length ? "emerald" : "amber"} />
      </div>
      <div className="mt-4 rounded-md border border-slate-100 p-3">
        <p className="text-xs text-slate-500">{copy.latestPublish}</p>
        <p className="mt-1 truncate text-sm font-medium text-slate-900">{latestPublished ? asText(latestPublished.payload?.title ?? latestPublished.payload?.slug) : copy.noCompletedPublish}</p>
      </div>
    </div>
  );
}

function StrategyBoard({ copy, bridgeOnline, hermesOnline, scheduleEnabled, posts, runs }: { copy: WebsiteOpsCopy; bridgeOnline: boolean; hermesOnline: boolean; scheduleEnabled: boolean; posts: Array<Record<string, unknown>>; runs: WebsiteOpsRun[] }) {
  const counts = runCounts(runs);
  const cards = [
    { title: copy.contentCadence, status: scheduleEnabled ? copy.healthy : copy.attention, tone: scheduleEnabled ? "emerald" : "amber" },
    { title: copy.monitoringRisk, status: bridgeOnline ? copy.healthy : copy.attention, tone: bridgeOnline ? "emerald" : "rose" },
    { title: copy.contentGap, status: posts.length >= 5 ? copy.healthy : copy.attention, tone: posts.length >= 5 ? "emerald" : "amber" },
    { title: copy.rollbackSafety, status: counts.rolledBack || runs.some((run) => run.backup_ref) ? copy.healthy : copy.pending, tone: runs.some((run) => run.backup_ref) ? "emerald" : "slate" },
    { title: copy.agentName, status: hermesOnline ? copy.healthy : copy.attention, tone: hermesOnline ? "emerald" : "rose" },
  ] as const;
  return (
    <div className="rounded-md border border-slate-200 bg-white p-5">
      <h2 className="text-base font-semibold text-slate-950">{copy.strategyBoard}</h2>
      <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-5">
        {cards.map((card) => <MiniMetric key={card.title} label={card.title} value={card.status} tone={card.tone} />)}
      </div>
    </div>
  );
}

function MonitoringDataPanel({ copy, monitorText, monitorDuration, postsDuration, audienceMonitor }: { copy: WebsiteOpsCopy; monitorText: string; monitorDuration?: number; postsDuration?: number; audienceMonitor?: WebsiteOpsAudienceMonitor }) {
  const referrer = parseReferrerMonitor(monitorText);
  const signalText = audienceMonitor?.signals?.length ? audienceMonitor.signals.join(" / ") : referrer.latest ?? "-";
  return (
    <div className="rounded-md border border-slate-200 bg-white p-5">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-base font-semibold text-slate-950">{copy.monitorData}</h2>
        <span className="rounded-full bg-slate-50 px-2 py-1 text-xs text-slate-600 ring-1 ring-slate-200">{copy.audienceConfidence}: {audienceMonitor?.confidence ?? "-"}</span>
      </div>
      <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <MiniMetric label={copy.humanVisits} value={audienceMonitor?.human?.count ?? referrer.genuineClicks ?? "-"} tone={audienceMonitor?.human?.count ? "emerald" : "slate"} />
        <MiniMetric label={copy.agentVisits} value={audienceMonitor?.agent?.count ?? "-"} tone={audienceMonitor?.agent?.count ? "emerald" : "slate"} />
        <MiniMetric label={copy.crawlerVisits} value={audienceMonitor?.crawler?.count ?? referrer.suspicious ?? "-"} tone={audienceMonitor?.crawler?.count ? "amber" : "slate"} />
        <MiniMetric label={copy.unknownVisits} value={audienceMonitor?.unknown?.count ?? "-"} />
      </div>
      <div className="mt-4 grid gap-3 sm:grid-cols-3">
        <MiniMetric label={copy.referrers} value={referrer.totalRefs ?? "-"} />
        <MiniMetric label={copy.genuineClicks} value={referrer.genuineClicks ?? "-"} tone={referrer.genuineClicks ? "emerald" : "slate"} />
        <MiniMetric label={copy.responseTime} value={monitorDuration ? `${monitorDuration}ms` : postsDuration ? `${postsDuration}ms` : "-"} />
      </div>
      <p className="mt-3 text-xs text-slate-500">{copy.detectedSignals}: {signalText}</p>
    </div>
  );
}

function AttributionPanel({ copy, attribution }: { copy: WebsiteOpsCopy; attribution?: WebsiteOpsAttribution }) {
  const summary = attribution?.summary;
  const recommendations = attribution?.recommendations ?? [];
  return (
    <div className="rounded-md border border-slate-200 bg-white p-5">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-950">{copy.attributionTitle}</h2>
          <p className="mt-1 text-sm text-slate-500">{copy.attributionSubtitle}</p>
        </div>
        <span className="rounded-full bg-slate-50 px-2 py-1 text-xs text-slate-600 ring-1 ring-slate-200">{attribution?.loop ?? "content_update -> ai_crawler/reference -> website_visit -> wecom_lead"}</span>
      </div>
      <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <MiniMetric label={copy.attributionContent} value={summary?.content_versions ?? 0} tone={summary?.content_versions ? "emerald" : "slate"} />
        <MiniMetric label={copy.attributionAI} value={summary?.ai_crawler_or_reference ?? 0} tone={summary?.ai_crawler_or_reference ? "emerald" : "amber"} />
        <MiniMetric label={copy.attributionVisits} value={summary?.website_visits ?? 0} tone={summary?.website_visits ? "emerald" : "slate"} />
        <MiniMetric label={copy.attributionLeads} value={summary?.wecom_leads ?? 0} tone={summary?.wecom_leads ? "emerald" : "amber"} />
      </div>
      <div className="mt-4 rounded-md border border-slate-100 p-3">
        <p className="text-xs font-medium text-slate-500">{copy.attributionNext}</p>
        <p className="mt-1 text-sm leading-6 text-slate-700">{recommendations[0] ?? "-"}</p>
      </div>
    </div>
  );
}


function AnalyticsSection({ copy, posts, runs, monitorText, monitorDuration, postsDuration, audienceMonitor, attribution, bridgeOnline, hermesOnline, scheduleEnabled, latestPublished }: { copy: WebsiteOpsCopy; posts: Array<Record<string, unknown>>; runs: WebsiteOpsRun[]; monitorText: string; monitorDuration?: number; postsDuration?: number; audienceMonitor?: WebsiteOpsAudienceMonitor; attribution?: WebsiteOpsAttribution; bridgeOnline: boolean; hermesOnline: boolean; scheduleEnabled: boolean; latestPublished?: WebsiteOpsRun }) {
  const monitorAvailable = monitorText !== "-";
  return (
    <section className="mb-6 space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-slate-950">{copy.analyticsTitle}</h2>
        <p className="mt-1 text-sm text-slate-500">{copy.analyticsSubtitle}</p>
      </div>
      <HealthOverview copy={copy} bridgeOnline={bridgeOnline} hermesOnline={hermesOnline} scheduleEnabled={scheduleEnabled} monitorAvailable={monitorAvailable} />
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_380px]">
        <RunOutcomeChart copy={copy} runs={runs} />
        <MonitoringDataPanel copy={copy} monitorText={monitorText} monitorDuration={monitorDuration} postsDuration={postsDuration} audienceMonitor={audienceMonitor} />
      </div>
      <ContentOpsPanel copy={copy} posts={posts} runs={runs} latestPublished={latestPublished} />
      <AttributionPanel copy={copy} attribution={attribution} />
      <OpsPipeline copy={copy} bridgeOnline={bridgeOnline} hermesOnline={hermesOnline} latestPublished={latestPublished} monitorAvailable={monitorAvailable} hasRollback={runs.some((run) => Boolean(run.backup_ref) || run.action === "restore_backup")} />
      <StrategyBoard copy={copy} bridgeOnline={bridgeOnline} hermesOnline={hermesOnline} scheduleEnabled={scheduleEnabled} posts={posts} runs={runs} />
    </section>
  );
}

function AddWebsiteDrawer({ copy, locale, onClose, onCreated }: { copy: WebsiteOpsCopy; locale: string; onClose: () => void; onCreated: (projectId: number) => void }) {
  const queryClient = useQueryClient();
  const [url, setUrl] = useState("");
  const [brand, setBrand] = useState("");
  const createMutation = useMutation({
    mutationFn: () => createMonitor({ url: normalizeWebsiteUrl(url), brand: brand.trim() || deriveBrandFromUrl(url), cron_expr: "0 9 * * *", locale }),
    onSuccess: (result) => {
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["website-ops-default-project"] });
      onCreated(result.project_id);
    },
  });

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-slate-950/30">
      <button className="absolute inset-0 cursor-default" aria-label={copy.cancel} onClick={onClose} />
      <aside className="relative flex h-full w-full max-w-md flex-col bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <div>
            <h2 className="text-base font-semibold text-slate-950">{copy.addWebsiteTitle}</h2>
            <p className="mt-1 text-sm text-slate-500">{copy.addWebsiteBody}</p>
          </div>
          <button onClick={onClose} className="rounded-md p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900"><X size={18} /></button>
        </div>
        <form className="flex flex-1 flex-col gap-4 p-5" onSubmit={(event) => { event.preventDefault(); if (!url.trim() || createMutation.isPending) return; createMutation.mutate(); }}>
          <label className="grid gap-1.5 text-sm">
            <span className="font-medium text-slate-700">{copy.websiteUrl}</span>
            <input value={url} onChange={(event) => setUrl(event.target.value)} placeholder={copy.websiteUrlPlaceholder} className="rounded-md border border-slate-200 px-3 py-2 text-sm outline-none focus:border-slate-400" autoFocus />
          </label>
          <label className="grid gap-1.5 text-sm">
            <span className="font-medium text-slate-700">{copy.brandName}</span>
            <input value={brand} onChange={(event) => setBrand(event.target.value)} placeholder={copy.brandNamePlaceholder} className="rounded-md border border-slate-200 px-3 py-2 text-sm outline-none focus:border-slate-400" />
          </label>
          {createMutation.error ? <p className="text-sm text-rose-600">{copy.createError} {String(createMutation.error)}</p> : null}
          <div className="mt-auto flex justify-end gap-2 border-t border-slate-100 pt-4">
            <button type="button" onClick={onClose} className="rounded-md border border-slate-200 px-4 py-2 text-sm text-slate-700 hover:bg-slate-50">{copy.cancel}</button>
            <button type="submit" disabled={!url.trim() || createMutation.isPending} className="rounded-md bg-slate-950 px-4 py-2 text-sm font-medium text-white disabled:opacity-50">{createMutation.isPending ? copy.creating : copy.createWebsite}</button>
          </div>
        </form>
      </aside>
    </div>
  );
}

export function WebsiteOpsPage() {
  const { locale } = useI18n();
  const uiLocale = locale === "zh" ? "zh" : "en";
  const copy = websiteOpsCopy[uiLocale];
  const navigate = useNavigate();
  const routeProjectId = Number(useParams().id);
  const standalone = !Number.isFinite(routeProjectId);
  const [selectedConversationId, setSelectedConversationId] = useState<number | null>(null);
  const [operatorMessage, setOperatorMessage] = useState("");
  const [pendingMessages, setPendingMessages] = useState<WebsiteOpsMessage[]>([]);
  const [operatorBusy, setOperatorBusy] = useState(false);
  const [attachedImages, setAttachedImages] = useState<ChatImageAttachment[]>([]);
  const [attachedFiles, setAttachedFiles] = useState<ChatFileAttachment[]>([]);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<"overview" | "agent" | "generate" | "monitor" | "rollback" | "evolution">("agent");
  const [publishTime, setPublishTime] = useState("09:00");
  const [contentDirection, setContentDirection] = useState("");
  const [contentFileName, setContentFileName] = useState("");
  const [automationSaved, setAutomationSaved] = useState(false);
  const [goalBackground, setGoalBackground] = useState("");
  const [businessIntro, setBusinessIntro] = useState("");
  const [targetKeywords, setTargetKeywords] = useState("");
  const [serviceRegions, setServiceRegions] = useState("");
  const [corePages, setCorePages] = useState("");
  const [goalSaved, setGoalSaved] = useState(false);
  const [goalDraftOpen, setGoalDraftOpen] = useState(false);
  const [goalDraftBrief, setGoalDraftBrief] = useState("");
  const [voiceState, setVoiceState] = useState<"idle" | "recording" | "structuring" | "done" | "error">("idle");
  const [voiceStatus, setVoiceStatus] = useState("");
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const finalTranscriptRef = useRef("");
  const interimTranscriptRef = useRef("");
  const manualStopRef = useRef(false);

  const queryClient = useQueryClient();
  const projectsQuery = useQuery({ queryKey: ["projects"], queryFn: listProjects });
  const defaultProjectQuery = useQuery({ queryKey: ["website-ops-default-project"], queryFn: getWebsiteOpsDefaultProject, enabled: standalone });
  const projectId = standalone ? defaultProjectQuery.data?.project_id : routeProjectId;
  const projectQuery = useQuery({ queryKey: ["project", projectId], queryFn: () => getProject(projectId as number), enabled: Number.isFinite(projectId) });
  const projects = projectsQuery.data ?? [];

  const statusQuery = useQuery({ queryKey: ["website-ops-status", projectId], queryFn: () => getWebsiteOpsStatus(projectId as number), enabled: Number.isFinite(projectId), refetchInterval: 30000 });
  const runsQuery = useQuery({ queryKey: ["website-ops-runs", projectId], queryFn: () => listWebsiteOpsRuns(projectId as number), enabled: Number.isFinite(projectId) });
  const conversationsQuery = useQuery({ queryKey: ["website-ops-conversations", projectId], queryFn: () => listWebsiteOpsConversations(projectId as number), enabled: Number.isFinite(projectId), refetchInterval: operatorBusy ? 2000 : false });
  const conversations = conversationsQuery.data ?? statusQuery.data?.conversations ?? [];
  const activeConversationId = selectedConversationId ?? conversations[0]?.id ?? null;
  const conversationContextReady = conversationsQuery.isFetched || statusQuery.isFetched;
  const messagesQuery = useQuery({ queryKey: ["website-ops-messages", projectId, activeConversationId], queryFn: () => listWebsiteOpsMessages(projectId as number, activeConversationId as number), enabled: Number.isFinite(projectId) && activeConversationId != null, refetchInterval: operatorBusy ? 2000 : false });

  const invalidate = () => {
    if (!Number.isFinite(projectId)) return;
    queryClient.invalidateQueries({ queryKey: ["website-ops-status", projectId] });
    queryClient.invalidateQueries({ queryKey: ["website-ops-runs", projectId] });
    queryClient.invalidateQueries({ queryKey: ["website-ops-conversations", projectId] });
    if (activeConversationId != null) queryClient.invalidateQueries({ queryKey: ["website-ops-messages", projectId, activeConversationId] });
  };

  useEffect(() => () => recognitionRef.current?.abort(), []);

  useEffect(() => {
    setSelectedConversationId(null);
    setPendingMessages([]);
    setOperatorBusy(false);
  }, [projectId]);

  const applyVoiceTranscript = () => {
    const transcript = `${finalTranscriptRef.current} ${interimTranscriptRef.current}`.trim();
    setOperatorMessage(transcript);
  };

  const finishVoiceInput = async () => {
    const transcript = `${finalTranscriptRef.current} ${interimTranscriptRef.current}`.trim();
    interimTranscriptRef.current = "";
    if (!transcript) {
      setVoiceState("error");
      setVoiceStatus(copy.voiceNoSpeech);
      return;
    }
    setVoiceState("structuring");
    setVoiceStatus(copy.voiceStructuring);
    try {
      const result = await structureVoiceTranscript(transcript, locale);
      setOperatorMessage(result.structured_text || transcript);
      setVoiceState("done");
      setVoiceStatus(result.fallback ? copy.voiceDoneFallback : copy.voiceDone);
    } catch {
      setOperatorMessage(transcript);
      setVoiceState("error");
      setVoiceStatus(copy.voiceStructureFailed);
    }
  };

  const stopVoiceInput = () => {
    if (!recognitionRef.current) return;
    manualStopRef.current = true;
    recognitionRef.current.stop();
    setVoiceStatus(copy.voiceStructuring);
  };

  const startVoiceInput = () => {
    if (operatorBusy || voiceState === "structuring") return;
    const Recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition;
    if (!Recognition) {
      setVoiceState("error");
      setVoiceStatus(copy.voiceUnsupported);
      return;
    }
    finalTranscriptRef.current = "";
    interimTranscriptRef.current = "";
    manualStopRef.current = false;
    const recognition = new Recognition();
    recognitionRef.current = recognition;
    recognition.lang = normalizeSpeechLocale(locale);
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.onresult = (event) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const result = event.results[i];
        const alternative = result?.[0];
        if (!result || !alternative) continue;
        const chunk = alternative.transcript;
        if (result.isFinal) {
          finalTranscriptRef.current = `${finalTranscriptRef.current} ${chunk}`.trim();
        } else {
          interim += chunk;
        }
      }
      interimTranscriptRef.current = interim.trim();
      applyVoiceTranscript();
      setVoiceStatus(copy.voiceTranscribing);
    };
    recognition.onerror = (event) => {
      setVoiceState("error");
      setVoiceStatus(event.error === "not-allowed" ? copy.voicePermissionDenied : copy.voiceFailed);
    };
    recognition.onend = () => {
      recognitionRef.current = null;
      if (manualStopRef.current) void finishVoiceInput();
    };
    try {
      recognition.start();
      setVoiceState("recording");
      setVoiceStatus(copy.voiceRecording);
      setOperatorMessage("");
    } catch {
      setVoiceState("error");
      setVoiceStatus(copy.voiceFailed);
    }
  };

  const voiceBusy = voiceState === "recording" || voiceState === "structuring";

  const chatMutation = useMutation({ mutationFn: (message: string) => sendWebsiteOpsChat(projectId as number, message, locale, activeConversationId), onSuccess: (result) => { if (result.conversation?.id) setSelectedConversationId(result.conversation.id); setOperatorMessage(""); setAttachedImages([]); setAttachedFiles([]); setVoiceState("idle"); setVoiceStatus(""); invalidate(); }, onError: () => { setOperatorBusy(false); setPendingMessages((items) => items.map((item) => item.role === "assistant" ? { ...item, content: "发送失败，请稍后重试。", metadata: { ...item.metadata, pending: false, error: true } } : item)); } });
  const rollbackMutation = useMutation({ mutationFn: (runId: number) => rollbackWebsiteOpsRun(projectId as number, runId), onSuccess: invalidate });
  const actionMutation = useMutation({ mutationFn: (action: string) => runWebsiteOpsAction(projectId as number, action, { locale }), onSuccess: invalidate });

  const postsStdout = bridgeStdout(statusQuery.data?.posts);
  const posts = Array.isArray(postsStdout) ? (postsStdout as Array<Record<string, unknown>>) : [];
  const monitorText = asText(bridgeStdout(statusQuery.data?.monitor));
  const bridgeOnline = Boolean(statusQuery.data?.bridge?.ok);
  const hermesOnline = Boolean(statusQuery.data?.hermes?.ok);
  const runs = runsQuery.data ?? statusQuery.data?.recent_runs ?? [];
  const loadedMessages = messagesQuery.data ?? [];
  const messages = useMemo(() => {
    if (!pendingMessages.length) return loadedMessages;
    const loadedKeys = new Set(loadedMessages.map((item) => `${item.role}\n${item.content}`));
    return [
      ...loadedMessages,
      ...pendingMessages.filter((item) => !loadedKeys.has(`${item.role}\n${item.content}`)),
    ];
  }, [loadedMessages, pendingMessages]);

  useEffect(() => {
    if (!pendingMessages.length || !loadedMessages.length) return;
    const pendingUser = pendingMessages.find((item) => item.role === "user");
    if (!pendingUser) return;
    const userIndex = loadedMessages.findIndex((item) => item.role === "user" && item.content === pendingUser.content);
    if (userIndex < 0) return;
    const hasAssistantAfterUser = loadedMessages.slice(userIndex + 1).some((item) => item.role === "assistant" || item.role === "tool");
    if (hasAssistantAfterUser) {
      setPendingMessages([]);
      setOperatorBusy(false);
    }
  }, [loadedMessages, pendingMessages]);

  const latestConversation = conversations[0];
  const scheduleJob = statusQuery.data?.schedule?.job ?? null;
  const latestPublished = useMemo(() => runs.find((run) => run.action === "publish_post" && run.status === "completed"), [runs]);
  const monitorDuration = bridgeDuration(statusQuery.data?.monitor);
  const postsDuration = bridgeDuration(statusQuery.data?.posts);
  const scheduleEnabled = Boolean(scheduleJob?.enabled);
  const audienceMonitor = statusQuery.data?.audience_monitor;
  const attribution = statusQuery.data?.attribution;
  const activeTaskCount = runs.filter((run) => run.status === "running" || run.status === "queued").length;
  const pendingTaskCount = runs.filter((run) => run.status === "queued").length;
  const websiteTabs = [
    { id: "overview" as const, label: copy.tabOverview },
    { id: "agent" as const, label: copy.tabAgent },
    { id: "generate" as const, label: copy.tabGenerate },
    { id: "monitor" as const, label: copy.tabMonitor },
    { id: "rollback" as const, label: copy.tabRollback },
    { id: "evolution" as const, label: copy.tabEvolution },
  ];

  useEffect(() => {
    if (scheduleJob?.cron_expr) setPublishTime(cronToBeijingTime(scheduleJob.cron_expr));
  }, [scheduleJob?.cron_expr]);

  useEffect(() => {
    const goal = statusQuery.data?.goal;
    if (!goal) return;
    setGoalBackground(goal.background || "");
    setBusinessIntro(goal.business_intro || "");
    setTargetKeywords((goal.target_keywords || []).join("\n"));
    setServiceRegions((goal.service_regions || []).join("\n"));
    setCorePages((goal.core_pages || []).join("\n"));
  }, [statusQuery.data?.goal]);

  const automationMutation = useMutation({
    mutationFn: async () => {
      const schedule = await updateWebsiteOpsSchedule(projectId as number, beijingTimeToUtcCron(publishTime), true, locale);
      const brief = contentDirection.trim();
      if (brief) {
        const prefix = uiLocale === "zh" ? "自动化内容方向：" : "Automation content brief:";
        await sendWebsiteOpsChat(projectId as number, `${prefix}\n${brief}`, locale);
      }
      return schedule;
    },
    onSuccess: () => {
      setAutomationSaved(true);
      window.setTimeout(() => setAutomationSaved(false), 1800);
      invalidate();
    },
  });

  const goalMutation = useMutation({
    mutationFn: () => updateWebsiteOpsGoal(projectId as number, {
      background: goalBackground,
      business_intro: businessIntro,
      target_keywords: targetKeywords.split(/[,，\n]+/).map((item) => item.trim()).filter(Boolean),
      service_regions: serviceRegions.split(/[,，\n]+/).map((item) => item.trim()).filter(Boolean),
      core_pages: corePages.split(/[,，\n]+/).map((item) => item.trim()).filter(Boolean),
      updated_source: "operator",
    }),
    onSuccess: () => {
      setGoalSaved(true);
      window.setTimeout(() => setGoalSaved(false), 1800);
      invalidate();
    },
  });

  const goalDraftMutation = useMutation({
    mutationFn: () => draftWebsiteOpsGoal(projectId as number, goalDraftBrief, locale),
    onSuccess: (result) => {
      const goal = result.goal;
      setGoalBackground(goal.background || "");
      setBusinessIntro(goal.business_intro || "");
      setTargetKeywords((goal.target_keywords || []).join("\n"));
      setServiceRegions((goal.service_regions || []).join("\n"));
      setCorePages((goal.core_pages || []).join("\n"));
      setGoalDraftOpen(false);
    },
  });

  const handleContentFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    const text = await file.text();
    setContentFileName(file.name);
    setContentDirection((current) => [current.trim(), `[${file.name}]\n${text.slice(0, 12000)}`].filter(Boolean).join("\n\n"));
    event.target.value = "";
  };

  const handleChatImageAttachment = (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? []).filter((file) => file.type.startsWith("image/"));
    if (files.length) {
      setAttachedImages(files.map((file) => ({ name: file.name, type: file.type || "image/*", size: file.size })));
    }
    event.target.value = "";
  };

  const handleChatFileAttachment = async (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? []).filter((file) => !file.type.startsWith("image/"));
    const attachments = await Promise.all(files.map(async (file) => ({
      name: file.name,
      type: file.type || "application/octet-stream",
      size: file.size,
      textPreview: file.type.startsWith("text/") || /\.(txt|md|markdown|json|csv)$/i.test(file.name) ? (await file.text()).slice(0, 6000) : "",
    })));
    if (attachments.length) {
      setAttachedFiles(attachments);
    }
    event.target.value = "";
  };

  const clearChatImageAttachment = (name: string) => {
    setAttachedImages((items) => items.filter((item) => item.name !== name));
  };

  const clearChatFileAttachment = (name: string) => {
    setAttachedFiles((items) => items.filter((item) => item.name !== name));
  };
  const submitChat = () => {
    const message = operatorMessage.trim();
    if (!message || chatMutation.isPending || !conversationContextReady || !Number.isFinite(projectId)) return;
    const imageContext = attachedImages.length ? "\n\n[图片附件]\n" + attachedImages.map((item) => "- " + item.name + " (" + item.type + ", " + Math.round(item.size / 1024) + " KB)").join("\n") : "";
    const fileContext = attachedFiles.length ? "\n\n[文件附件]\n" + attachedFiles.map((item) => "- " + item.name + " (" + item.type + ", " + Math.round(item.size / 1024) + " KB)" + (item.textPreview ? "\n" + item.textPreview : "")).join("\n") : "";
    const fullMessage = message + imageContext + fileContext;
    const now = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    const tempBase = -Date.now();
    setPendingMessages([
      {
        id: tempBase,
        conversation_id: activeConversationId ?? 0,
        project_id: projectId as number,
        run_id: null,
        role: "user",
        agent: "You",
        content: fullMessage,
        metadata: { pending: true },
        created_at: now,
      },
      {
        id: tempBase - 1,
        conversation_id: activeConversationId ?? 0,
        project_id: projectId as number,
        run_id: null,
        role: "assistant",
        agent: copy.agentName,
        content: "思考中，正在连接官网运营通道...",
        metadata: { pending: true },
        created_at: now,
      },
    ]);
    setOperatorBusy(true);
    setOperatorMessage("");
    setAttachedImages([]);
    setAttachedFiles([]);
    setVoiceState("idle");
    setVoiceStatus("");
    chatMutation.mutate(fullMessage);
    window.setTimeout(() => {
      queryClient.invalidateQueries({ queryKey: ["website-ops-conversations", projectId] });
      if (activeConversationId != null) queryClient.invalidateQueries({ queryKey: ["website-ops-messages", projectId, activeConversationId] });
    }, 800);
  };

  if (standalone && defaultProjectQuery.isLoading) return <div className="flex min-h-[420px] items-center justify-center text-sm text-slate-500">{copy.loading}</div>;

  if (!Number.isFinite(projectId)) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-10">
        <div className="rounded-md border border-rose-200 bg-rose-50 p-5 text-sm text-rose-700">{defaultProjectQuery.data?.error || copy.noProject}</div>
        <button onClick={() => setDrawerOpen(true)} className="mt-4 inline-flex items-center gap-2 rounded-md bg-slate-950 px-4 py-2 text-sm font-medium text-white"><Plus size={16} /> {copy.addWebsite}</button>
        {goalDraftOpen && (<div className="fixed inset-0 z-40 flex items-center justify-center bg-slate-950/30 px-4"><button className="absolute inset-0 cursor-default" aria-label={copy.cancel} onClick={() => setGoalDraftOpen(false)} /><div className="relative w-full max-w-2xl rounded-md bg-white shadow-xl"><div className="flex items-center justify-between border-b border-slate-200 px-5 py-4"><div><h2 className="text-base font-semibold text-slate-950">{copy.aiDraftGoalTitle}</h2><p className="mt-1 text-sm text-slate-500">{copy.aiDraftGoalHint}</p></div><button onClick={() => setGoalDraftOpen(false)} className="rounded-md p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900"><X size={18} /></button></div><div className="p-5"><textarea value={goalDraftBrief} onChange={(event) => setGoalDraftBrief(event.target.value)} rows={6} placeholder={copy.aiDraftGoalPlaceholder} className="w-full resize-none rounded-md border border-slate-200 px-3 py-2 text-sm leading-6 outline-none focus:border-slate-400" />{goalDraftMutation.error ? <p className="mt-2 text-sm text-rose-600">{String(goalDraftMutation.error)}</p> : null}<div className="mt-4 flex justify-end gap-2"><button type="button" onClick={() => setGoalDraftOpen(false)} className="rounded-md border border-slate-200 px-4 py-2 text-sm text-slate-700 hover:bg-slate-50">{copy.cancel}</button><button type="button" onClick={() => goalDraftMutation.mutate()} disabled={goalDraftMutation.isPending || !goalDraftBrief.trim()} className="inline-flex items-center gap-2 rounded-md bg-slate-950 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"><Bot size={15} /> {goalDraftMutation.isPending ? copy.applyingDraft : copy.generateGoal}</button></div></div></div></div>)}
      {drawerOpen && <AddWebsiteDrawer copy={copy} locale={locale} onClose={() => setDrawerOpen(false)} onCreated={(id) => navigate(`/projects/${id}/website-ops`)} />}
      </div>
    );
  }

  const resolvedProjectId = projectId as number;
  const activeProject = projectQuery.data;

  return (
    <div className="mx-auto max-w-7xl px-4 py-8">
      <div className="mb-6 flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div>
          {standalone ? <p className="text-sm text-slate-500">OpenCMO</p> : <Link to={`/projects/${resolvedProjectId}`} className="text-sm text-slate-500 hover:text-slate-900">{activeProject?.brand_name ?? "Project"}</Link>}
          <h1 className="mt-1 text-2xl font-semibold text-slate-950">{copy.title}</h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-500">{copy.subtitle}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <label className="inline-flex items-center gap-2 rounded-md border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700"><Globe2 size={16} /><span className="text-xs text-slate-500">{copy.currentSite}</span><select value={resolvedProjectId} onChange={(event) => navigate(`/projects/${Number(event.target.value)}/website-ops`)} className="max-w-[220px] bg-transparent text-sm font-medium text-slate-900 outline-none" aria-label={copy.chooseSite}>{projects.map((project: Project) => <option key={project.id} value={project.id}>{project.brand_name} - {project.url}</option>)}{projects.length === 0 && <option value={resolvedProjectId}>{activeProject?.brand_name ?? copy.chooseSite}</option>}</select></label>
          <button onClick={() => setDrawerOpen(true)} className="inline-flex items-center gap-2 rounded-md border border-slate-200 px-4 py-2 text-sm text-slate-800 hover:bg-slate-50"><Plus size={16} /> {copy.addWebsite}</button>
          <button onClick={() => actionMutation.mutate("monitor_scan")} disabled={actionMutation.isPending} className="inline-flex items-center gap-2 rounded-md border border-slate-200 px-4 py-2 text-sm text-slate-800 hover:bg-slate-50 disabled:opacity-50"><RefreshCw size={16} /> {copy.scan}</button>
        </div>
      </div>

      {!standalone && <ProjectTabs projectId={resolvedProjectId} />}

      <div className="mb-6 flex flex-col gap-3 border-b border-slate-200 md:flex-row md:items-center md:justify-between">
        <div className="flex gap-1 overflow-x-auto pb-2">
          {websiteTabs.map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`whitespace-nowrap rounded-md px-3 py-2 text-sm font-medium ${activeTab === tab.id ? "bg-slate-950 text-white" : "text-slate-600 hover:bg-slate-100 hover:text-slate-950"}`}
            >
              {tab.label}
            </button>
          ))}
        </div>
        <button onClick={() => setHistoryOpen(true)} className="mb-2 inline-flex items-center justify-center gap-2 rounded-md border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 hover:bg-slate-50">
          <History size={16} /> {copy.historyTasks}
          <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{copyText(copy.activeTasks, { count: activeTaskCount })}</span>
        </button>
      </div>

      {activeTab === "overview" && <>
      <section className="mb-6 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-md border border-slate-200 bg-white p-4"><div className="flex items-center justify-between gap-2"><p className="text-xs font-medium text-slate-500">Bridge</p>{bridgeOnline ? <CheckCircle2 className="text-emerald-600" size={18} /> : <XCircle className="text-rose-600" size={18} />}</div><p className={`mt-3 inline-flex rounded-full px-2 py-1 text-xs ring-1 ${statusTone(bridgeOnline ? "online" : "offline")}`}>{bridgeOnline ? "online" : "offline"}</p></div>
        <div className="rounded-md border border-slate-200 bg-white p-4"><div className="flex items-center justify-between gap-2"><p className="text-xs font-medium text-slate-500">{copy.agentName}</p><Bot size={18} className={hermesOnline ? "text-emerald-600" : "text-rose-600"} /></div><p className={`mt-3 inline-flex rounded-full px-2 py-1 text-xs ring-1 ${statusTone(hermesOnline ? "online" : "offline")}`}>{hermesOnline ? "online" : "offline"}</p></div>
        <div className="rounded-md border border-slate-200 bg-white p-4"><p className="text-xs font-medium text-slate-500">Autopilot</p><p className="mt-3 inline-flex rounded-full bg-slate-950 px-2 py-1 text-xs text-white">{copy.fullAuto}</p><p className="mt-2 text-xs text-slate-500">{statusQuery.data?.autopilot?.loop ?? "monitor_to_publish"}</p></div>
        <div className="rounded-md border border-slate-200 bg-white p-4"><p className="text-xs font-medium text-slate-500">{copy.latestPublish}</p><p className="mt-3 truncate text-sm font-medium text-slate-900">{latestPublished ? asText(latestPublished.payload?.slug) : copy.noCompletedPublish}</p><p className="mt-1 text-xs text-slate-500">{latestPublished?.created_at ?? "-"}</p></div>
      </section>

      <AnalyticsSection copy={copy} posts={posts} runs={runs} monitorText={monitorText} monitorDuration={monitorDuration} postsDuration={postsDuration} audienceMonitor={audienceMonitor} attribution={attribution} bridgeOnline={bridgeOnline} hermesOnline={hermesOnline} scheduleEnabled={scheduleEnabled} latestPublished={latestPublished} />
      </>}

      {activeTab === "agent" && <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_420px]">
        <section className="min-w-0 space-y-6">
          <div className="rounded-md border border-slate-200 bg-white">
            <div className="flex flex-col gap-2 border-b border-slate-200 px-5 py-4 md:flex-row md:items-center md:justify-between"><div><div className="flex items-center gap-2"><MessageSquare size={18} /><h2 className="text-base font-semibold text-slate-950">{copy.agentConversation}</h2></div><p className="mt-1 text-sm text-slate-500">{normalizeWebsiteOpsDisplayText(latestConversation?.summary, copy) || copy.conversationHint}</p></div><select value={activeConversationId ?? ""} onChange={(event) => setSelectedConversationId(Number(event.target.value) || null)} className="rounded-md border border-slate-200 px-3 py-2 text-sm">{conversations.length === 0 && <option value="">{copy.noConversations}</option>}{conversations.map((conversation: WebsiteOpsConversation) => <option key={conversation.id} value={conversation.id}>#{conversation.id} {conversation.status} - {normalizeWebsiteOpsDisplayText(conversation.title, copy)}</option>)}</select></div>
            <div className="max-h-[620px] space-y-4 overflow-y-auto bg-slate-50 px-5 py-5">{messages.length === 0 ? <div className="rounded-md border border-dashed border-slate-300 bg-white px-4 py-8 text-center text-sm text-slate-500">{copy.noMessages}</div> : messages.map((message) => <MessageBubble key={message.id} message={message} copy={copy} />)}</div>
            <div className="border-t border-slate-200 p-4">
              <div className="rounded-md border border-slate-200 bg-white p-2 focus-within:border-slate-400">
                {voiceStatus ? (
                  <div className="mb-2 flex items-center justify-between gap-3 rounded-md bg-slate-50 px-3 py-2 text-xs text-slate-500">
                    <span className={voiceState === "error" ? "text-rose-600" : voiceState === "recording" ? "text-indigo-600" : "text-slate-500"}>
                      {voiceStatus}
                    </span>
                    {voiceState === "recording" ? (
                      <button type="button" onClick={stopVoiceInput} className="inline-flex items-center gap-1 rounded-md bg-slate-950 px-2 py-1 font-medium text-white">
                        <Wand2 size={13} /> {copy.voiceFinish}
                      </button>
                    ) : null}
                  </div>
                ) : null}
                {attachedImages.length ? <div className="mb-2 flex flex-wrap gap-2 px-2">{attachedImages.map((item) => <span key={item.name} className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-1 text-xs text-slate-700"><Paperclip size={12} />{item.name}<button type="button" onClick={() => clearChatImageAttachment(item.name)} className="rounded-sm p-0.5 text-slate-500 hover:bg-white hover:text-slate-900" aria-label={copy.cancel}><X size={12} /></button></span>)}</div> : null}
                {attachedFiles.length ? <div className="mb-2 flex flex-wrap gap-2 px-2">{attachedFiles.map((item) => <span key={item.name} className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-1 text-xs text-slate-700"><Paperclip size={12} />{item.name}<button type="button" onClick={() => clearChatFileAttachment(item.name)} className="rounded-sm p-0.5 text-slate-500 hover:bg-white hover:text-slate-900" aria-label={copy.cancel}><X size={12} /></button></span>)}</div> : null}
                <textarea
                  value={operatorMessage}
                  onChange={(event) => setOperatorMessage(event.target.value)}
                  onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); submitChat(); } }}
                  placeholder={voiceState === "recording" ? copy.voiceListening : copy.chatPlaceholder}
                  rows={3}
                  disabled={voiceState === "structuring"}
                  className="w-full resize-none border-0 px-2 py-2 text-sm leading-6 outline-none disabled:opacity-50"
                />
                <div className="flex flex-col gap-2 border-t border-slate-100 pt-2 md:flex-row md:items-center md:justify-between">
                  <div className="flex flex-wrap items-center gap-2">
                    <button type="button" className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-50"><Bot size={14} /> {copy.agentConversation}</button>
                    <button type="button" className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-50"><Sparkles size={14} /> {copy.modelDefault}</button>
                    <label className="inline-flex cursor-pointer items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-50"><Paperclip size={14} /> {copy.attachImage}<input type="file" accept="image/*" multiple onChange={handleChatImageAttachment} className="sr-only" /></label>
                    <label className="inline-flex cursor-pointer items-center gap-1 rounded-md border border border-slate-200 px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-50"><Paperclip size={14} /> {copy.attachFile}<input type="file" multiple onChange={handleChatFileAttachment} className="sr-only" /></label>
                    <button type="button" className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-50"><Sparkles size={14} /> {copy.skillEntry}</button>
                    <span className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1.5 text-xs text-slate-700"><Globe2 size={14} /> {copy.brandSpace}: {activeProject?.brand_name ?? copy.chooseSite}</span>
                    <span className="inline-flex items-center rounded-md bg-emerald-50 px-2.5 py-1.5 text-xs text-emerald-700 ring-1 ring-emerald-200">{copy.currentPolicy}</span>
                  </div>
                  <div className="flex items-center justify-end gap-2">
                    <button
                      type="button"
                      onClick={voiceState === "recording" ? stopVoiceInput : startVoiceInput}
                      disabled={operatorBusy || voiceState === "structuring"}
                      className={`inline-flex h-9 w-9 items-center justify-center rounded-md border border-slate-200 hover:bg-slate-50 disabled:opacity-50 ${voiceState === "recording" ? "bg-indigo-600 text-white" : "text-slate-700"}`}
                      title={voiceState === "recording" ? copy.voiceFinish : copy.voiceInput}
                      aria-label={voiceState === "recording" ? copy.voiceFinish : copy.voiceInput}
                    >
                      {voiceState === "recording" ? <MicOff size={16} /> : <Mic size={16} />}
                    </button>
                    <button onClick={submitChat} disabled={operatorBusy || voiceBusy || !conversationContextReady || !operatorMessage.trim()} className="inline-flex h-9 items-center gap-2 rounded-md bg-slate-950 px-4 text-sm font-medium text-white disabled:opacity-50"><Send size={16} /> {copy.send}</button>
                  </div>
                </div>
              </div>
              {chatMutation.error && !operatorBusy ? <p className="mt-2 text-sm text-rose-600">{String(chatMutation.error)}</p> : null}
            </div>
          </div>
          <WebsiteLinkList posts={posts} copy={copy} />
        </section>
        <aside className="space-y-6">
          <div className="rounded-md border border-slate-200 bg-white p-5">
            <div className="mb-3 flex items-center justify-between gap-3"><div className="flex items-center gap-2"><Globe2 size={18} /><h2 className="text-base font-semibold text-slate-950">{copy.goalSettings}</h2></div><button onClick={() => setGoalDraftOpen(true)} className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-50"><Bot size={13} /> {copy.aiDraftGoal}</button></div>
            <p className="mb-4 text-sm leading-6 text-slate-500">{copy.goalHint}</p>
            <label className="block text-sm font-medium text-slate-700">{copy.goalSettings}<textarea value={goalBackground} onChange={(event) => setGoalBackground(event.target.value)} rows={8} className="mt-2 w-full resize-none rounded-md border border-slate-200 px-3 py-2 text-sm leading-6" /></label>
            <label className="mt-4 block text-sm font-medium text-slate-700">{copy.businessIntro}<textarea value={businessIntro} onChange={(event) => setBusinessIntro(event.target.value)} rows={3} className="mt-2 w-full resize-none rounded-md border border-slate-200 px-3 py-2 text-sm leading-6" /></label>
            <label className="mt-4 block text-sm font-medium text-slate-700">{copy.targetKeywords}<textarea value={targetKeywords} onChange={(event) => setTargetKeywords(event.target.value)} rows={3} className="mt-2 w-full resize-none rounded-md border border-slate-200 px-3 py-2 text-sm leading-6" /></label>
            <label className="mt-4 block text-sm font-medium text-slate-700">{copy.serviceRegions}<textarea value={serviceRegions} onChange={(event) => setServiceRegions(event.target.value)} rows={2} className="mt-2 w-full resize-none rounded-md border border-slate-200 px-3 py-2 text-sm leading-6" /></label>
            <label className="mt-4 block text-sm font-medium text-slate-700">{copy.corePages}<textarea value={corePages} onChange={(event) => setCorePages(event.target.value)} rows={4} className="mt-2 w-full resize-none rounded-md border border-slate-200 px-3 py-2 text-sm leading-6" /></label>
            <button onClick={() => goalMutation.mutate()} disabled={goalMutation.isPending || !goalBackground.trim()} className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-md bg-slate-950 px-3 py-2 text-sm font-medium text-white disabled:opacity-50"><RefreshCw size={15} /> {goalMutation.isPending ? copy.savingAutomation : copy.saveGoal}</button>
            {goalSaved ? <p className="mt-2 text-sm text-emerald-700">{copy.goalSaved}</p> : null}
            {goalMutation.error ? <p className="mt-2 text-sm text-rose-600">{String(goalMutation.error)}</p> : null}
          </div>
          <div className="rounded-md border border-slate-200 bg-white p-5">
            <div className="mb-3 flex items-center gap-2"><RefreshCw size={18} /><h2 className="text-base font-semibold text-slate-950">{copy.automationSettings}</h2></div>
            <p className="mb-4 text-sm leading-6 text-slate-500">{copy.automationHint}</p>
            <div className="space-y-2 text-sm text-slate-700"><p>{copy.status}: {scheduleJob?.enabled ? copy.enabled : copy.notEnabled}</p><p>{copy.cron}: <span className="font-mono">{scheduleJob?.cron_expr ?? "0 1 * * *"}</span></p><p>{copy.lastRun}: {scheduleJob?.last_run_at ?? "-"}</p></div>
            <label className="mt-4 block text-sm font-medium text-slate-700">{copy.publishTime}<input type="time" value={publishTime} onChange={(event) => setPublishTime(event.target.value)} className="mt-2 w-full rounded-md border border-slate-200 px-3 py-2 text-sm" /></label>
            <label className="mt-4 block text-sm font-medium text-slate-700">{copy.contentDirection}<textarea value={contentDirection} onChange={(event) => setContentDirection(event.target.value)} rows={7} placeholder={copy.contentDirectionPlaceholder} className="mt-2 w-full resize-none rounded-md border border-slate-200 px-3 py-2 text-sm leading-6" /></label>
            <label className="mt-3 inline-flex cursor-pointer items-center gap-2 rounded-md border border-slate-200 px-3 py-2 text-sm text-slate-800 hover:bg-slate-50"><Copy size={15} /> {copy.uploadBrief}<input type="file" accept=".txt,.md,.markdown,text/plain,text/markdown" onChange={handleContentFile} className="sr-only" /></label>
            {contentFileName ? <p className="mt-2 text-xs text-slate-500">{copy.fileLoaded}: {contentFileName}</p> : null}
            <button onClick={() => automationMutation.mutate()} disabled={automationMutation.isPending} className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-md bg-slate-950 px-3 py-2 text-sm font-medium text-white disabled:opacity-50"><RefreshCw size={15} /> {automationMutation.isPending ? copy.savingAutomation : copy.saveAutomation}</button>
            {automationSaved ? <p className="mt-2 text-sm text-emerald-700">{copy.automationSaved}</p> : null}
            {automationMutation.error ? <p className="mt-2 text-sm text-rose-600">{String(automationMutation.error)}</p> : null}
          </div>
          <div className="rounded-md border border-slate-200 bg-white p-5"><div className="mb-3 flex items-center gap-2"><ShieldCheck size={18} /><h2 className="text-base font-semibold text-slate-950">{copy.monitorSummary}</h2></div><p className="max-h-56 overflow-y-auto whitespace-pre-wrap break-words text-sm leading-6 text-slate-700">{monitorText}</p><p className="mt-3 text-xs text-slate-500">{copy.lastResponseTime}: {bridgeDuration(statusQuery.data?.monitor) ? `${bridgeDuration(statusQuery.data?.monitor)}ms` : "-"}</p></div>
          <div className="rounded-md border border-slate-200 bg-white p-5"><div className="mb-3 flex items-center gap-2"><Activity size={18} /><h2 className="text-base font-semibold text-slate-950">{copy.runs}</h2></div><div>{runs.map((run) => <RunRow key={run.id} run={run} onRollback={(runId) => rollbackMutation.mutate(runId)} copy={copy} />)}{runs.length === 0 && <p className="py-6 text-center text-sm text-slate-500">{copy.noRuns}</p>}</div></div>
        </aside>
      </div>}

      {activeTab === "generate" && <div className="grid gap-6 xl:grid-cols-2">
        <div className="rounded-md border border-slate-200 bg-white p-5"><div className="mb-3 flex items-center gap-2"><Globe2 size={18} /><h2 className="text-base font-semibold text-slate-950">{copy.goalSettings}</h2></div><p className="mb-4 text-sm leading-6 text-slate-500">{copy.goalHint}</p><label className="block text-sm font-medium text-slate-700">{copy.goalSettings}<textarea value={goalBackground} onChange={(event) => setGoalBackground(event.target.value)} rows={8} className="mt-2 w-full resize-none rounded-md border border-slate-200 px-3 py-2 text-sm leading-6" /></label><button onClick={() => goalMutation.mutate()} disabled={goalMutation.isPending || !goalBackground.trim()} className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-md bg-slate-950 px-3 py-2 text-sm font-medium text-white disabled:opacity-50"><RefreshCw size={15} /> {goalMutation.isPending ? copy.savingAutomation : copy.saveGoal}</button></div>
        <div className="rounded-md border border-slate-200 bg-white p-5"><div className="mb-3 flex items-center gap-2"><RefreshCw size={18} /><h2 className="text-base font-semibold text-slate-950">{copy.automationSettings}</h2></div><p className="mb-4 text-sm leading-6 text-slate-500">{copy.automationHint}</p><label className="block text-sm font-medium text-slate-700">{copy.contentDirection}<textarea value={contentDirection} onChange={(event) => setContentDirection(event.target.value)} rows={8} placeholder={copy.contentDirectionPlaceholder} className="mt-2 w-full resize-none rounded-md border border-slate-200 px-3 py-2 text-sm leading-6" /></label><button onClick={() => automationMutation.mutate()} disabled={automationMutation.isPending} className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-md bg-slate-950 px-3 py-2 text-sm font-medium text-white disabled:opacity-50"><RefreshCw size={15} /> {automationMutation.isPending ? copy.savingAutomation : copy.saveAutomation}</button></div>
      </div>}

      {activeTab === "monitor" && <div className="space-y-6"><MonitoringDataPanel copy={copy} monitorText={monitorText} monitorDuration={monitorDuration} postsDuration={postsDuration} audienceMonitor={audienceMonitor} /><AttributionPanel copy={copy} attribution={attribution} /><WebsiteLinkList posts={posts} copy={copy} /></div>}
      {activeTab === "rollback" && <div className="rounded-md border border-slate-200 bg-white p-5"><div className="mb-3 flex items-center gap-2"><Activity size={18} /><h2 className="text-base font-semibold text-slate-950">{copy.runs}</h2></div><div>{runs.map((run) => <RunRow key={run.id} run={run} onRollback={(runId) => rollbackMutation.mutate(runId)} copy={copy} />)}{runs.length === 0 && <p className="py-6 text-center text-sm text-slate-500">{copy.noRuns}</p>}</div></div>}
      {activeTab === "evolution" && <div className="space-y-6"><OpsPipeline copy={copy} bridgeOnline={bridgeOnline} hermesOnline={hermesOnline} latestPublished={latestPublished} monitorAvailable={monitorText !== "-"} hasRollback={runs.some((run) => Boolean(run.backup_ref) || run.action === "restore_backup")} /><StrategyBoard copy={copy} bridgeOnline={bridgeOnline} hermesOnline={hermesOnline} scheduleEnabled={scheduleEnabled} posts={posts} runs={runs} /></div>}

      {historyOpen && <div className="fixed inset-0 z-40 flex justify-end bg-slate-950/30"><button className="absolute inset-0 cursor-default" aria-label={copy.cancel} onClick={() => setHistoryOpen(false)} /><aside className="relative flex h-full w-full max-w-md flex-col bg-white shadow-xl"><div className="flex items-center justify-between border-b border-slate-200 px-5 py-4"><div><h2 className="text-base font-semibold text-slate-950">{copy.historyTasks}</h2><p className="mt-1 text-sm text-slate-500">{copyText(copy.activeTasks, { count: activeTaskCount })} · {copy.pendingTasks} {pendingTaskCount}</p></div><button onClick={() => setHistoryOpen(false)} className="rounded-md p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900"><X size={18} /></button></div><div className="flex-1 overflow-y-auto p-5"><h3 className="text-sm font-semibold text-slate-900">{copy.recentTasks}</h3><div className="mt-3 divide-y divide-slate-100">{runs.slice(0, 10).map((run) => <RunRow key={run.id} run={run} onRollback={(runId) => rollbackMutation.mutate(runId)} copy={copy} />)}{runs.length === 0 && <p className="py-6 text-center text-sm text-slate-500">{copy.noRuns}</p>}</div></div><button onClick={() => { setHistoryOpen(false); setActiveTab("evolution"); }} className="m-5 inline-flex items-center justify-center rounded-md bg-slate-950 px-4 py-2 text-sm font-medium text-white">{copy.viewAllTasks}</button></aside></div>}
      {drawerOpen && <AddWebsiteDrawer copy={copy} locale={locale} onClose={() => setDrawerOpen(false)} onCreated={(id) => navigate(`/projects/${id}/website-ops`)} />}
    </div>
  );
}
