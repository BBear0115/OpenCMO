"""Chat API router (SSE streaming)."""

from __future__ import annotations

import asyncio
import json
import logging
import re

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.responses import StreamingResponse

from opencmo import storage
from opencmo.opportunities import build_project_opportunity_snapshot
from opencmo.web.auth import get_request_account_id, get_request_user_id

router = APIRouter(prefix="/api/v1")
logger = logging.getLogger(__name__)

_STREAM_FIRST_EVENT_TIMEOUT_SECONDS = 120.0
_STREAM_IDLE_EVENT_TIMEOUT_SECONDS = 20.0
_MARKETING_REVIEW_TIMEOUT_SECONDS = 30.0


_BLOG_LIST_ARTICLES = [
    ("what-is-a-cmo", "CMO 是做什么的？职责、核心指标，以及 AI 为什么会改变这个角色"),
    ("what-is-product-marketing", "什么是产品营销？职责、典型工作，以及它到底放在哪一层"),
    ("what-is-go-to-market-strategy", "什么是 Go-to-Market Strategy？GTM、营销战略和执行到底怎么区分"),
    ("what-is-brand-positioning", "什么是品牌定位？团队如何定义市场真正记住的那句话"),
    ("demand-generation-vs-lead-generation", "Demand Generation 和 Lead Generation 有什么区别？B2B 团队到底该优化什么"),
    ("ai-cmo-workspace", "为什么我们拒绝再做一个营销仪表盘"),
    ("visibility-operating-system", "为什么 SEO、GEO、SERP 和社区信号必须放进同一个战情室"),
    ("crawler-readable-brand-surface", "怎样让 Google、AI agent 和真实用户读到同一个品牌故事"),
    ("inside-opencmo-workspace", "OpenCMO 里到底有什么：从监控、报告到增长执行的完整链路"),
    ("opencmo-vs-mautic-posthog", "OpenCMO vs Mautic vs PostHog：它们分别解决哪一层可见度问题"),
    ("who-should-use-opencmo", "谁应该用 OpenCMO，以及它从什么时候开始值得"),
    ("first-30-days-with-opencmo", "前 30 天怎么用 OpenCMO：一份可执行的上手路线"),
]


def _is_blog_list_query(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message.lower())
    if not any(token in normalized for token in ("博客", "blog", "文章", "post")):
        return False
    return any(token in normalized for token in ("有哪些", "哪几篇", "几篇", "列表", "列出", "查看", "多少"))


def _blog_list_response(locale: str = "zh") -> str:
    site_prefix = "https://www.aidcmo.com/zh/blog"
    lines = [f"官网目前有 {len(_BLOG_LIST_ARTICLES)} 篇博客："]
    for index, (slug, title) in enumerate(_BLOG_LIST_ARTICLES, start=1):
        lines.append(f"{index}. [{title}]({site_prefix}/{slug})")
    return "\n".join(lines)


def _is_website_ops_query(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message.lower())
    scope_tokens = (
        "官网", "网站", "站点", "页面", "博客", "blog", "post", "文章",
        "zhangxiaojiang", "aidcmo", "opencmo官网",
    )
    action_tokens = (
        "运营", "监控", "检查", "健康", "状态", "访问", "流量", "爬虫", "引用", "ai引用",
        "发布", "更新", "修改", "编辑", "删除", "上传", "恢复", "备份", "上线", "下线",
        "list_posts", "monitor", "websiteops", "website-ops",
    )
    return any(token in normalized for token in scope_tokens) and any(token in normalized for token in action_tokens)


def _is_website_ops_status_query(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message.lower())
    read_tokens = ("监控", "状态", "健康", "检查", "访问", "流量", "引用", "爬虫", "agent", "crawler", "monitor")
    write_tokens = ("发布", "更新", "修改", "编辑", "删除", "上传", "恢复", "备份", "上线", "下线", "执行")
    if any(token in normalized for token in ("不要执行更新", "不要更新", "不执行更新", "不要执行", "不需要更新")):
        return any(token in normalized for token in read_tokens)
    return any(token in normalized for token in read_tokens) and not any(token in normalized for token in write_tokens)


def _format_website_ops_status_response(result: dict, locale: str = "zh") -> str:
    if not isinstance(result, dict):
        return "官网监控状态读取失败。"

    bridge = result.get("bridge") if isinstance(result.get("bridge"), dict) else {}
    hermes = result.get("hermes") if isinstance(result.get("hermes"), dict) else {}
    posts = result.get("posts") if isinstance(result.get("posts"), dict) else {}
    monitor = result.get("monitor") if isinstance(result.get("monitor"), dict) else {}
    monitor_report = result.get("monitor_report") if isinstance(result.get("monitor_report"), dict) else {}
    audience = result.get("audience_monitor") if isinstance(result.get("audience_monitor"), dict) else {}
    attribution = result.get("attribution") if isinstance(result.get("attribution"), dict) else {}
    schedule = result.get("schedule") if isinstance(result.get("schedule"), dict) else {}
    autopilot = result.get("autopilot") if isinstance(result.get("autopilot"), dict) else {}

    lines = ["张小姜官网运营状态："]
    lines.append(f"- Website Ops Bridge：{'启用' if bridge.get('enabled') else '未启用'}（ok={bool(bridge.get('ok'))}）")
    if bridge.get("error"):
        lines.append(f"  原因：{bridge.get('error')}")
    lines.append(f"- Hermes Action：{'启用' if hermes.get('enabled') else '未启用'}（ok={bool(hermes.get('ok'))}）")
    if hermes.get("error"):
        lines.append(f"  原因：{hermes.get('error')}")
    lines.append(f"- 文章列表：{'可用' if posts.get('ok') else '不可用'}")
    lines.append(f"- 监控数据：{'可用' if monitor.get('ok') else '不可用'}")
    lines.append(f"- 监控报告：{'可用' if monitor_report.get('ok') else '不可用'}")

    if audience.get("ok"):
        human = (audience.get("human") or {}).get("count", 0)
        agent = (audience.get("agent") or {}).get("count", 0)
        crawler = (audience.get("crawler") or {}).get("count", 0)
        unknown = (audience.get("unknown") or {}).get("count", 0)
        lines.append(f"- 访问识别：human={human}，agent={agent}，crawler={crawler}，unknown={unknown}（confidence={audience.get('confidence') or '-'}）")

    if isinstance(attribution.get("summary"), dict):
        summary = attribution["summary"]
        lines.append(
            "- 归因闭环："
            f"内容更新 {summary.get('content_updates', 0)}，"
            f"AI 引用/爬虫 {summary.get('ai_crawler_or_reference', 0)}，"
            f"网站访问 {summary.get('website_visits', 0)}，"
            f"企微线索 {summary.get('wecom_leads', 0)}"
        )
    if isinstance(schedule.get("job"), dict):
        lines.append(f"- 定时任务：已配置（enabled={schedule['job'].get('enabled')}）")
    else:
        lines.append("- 定时任务：未配置")
    if autopilot:
        lines.append(f"- 自动运营：{'启用' if autopilot.get('enabled') else '未启用'}（mode={autopilot.get('mode') or '-'}）")

    conversations = result.get("conversations") if isinstance(result.get("conversations"), list) else []
    if conversations:
        latest = conversations[0]
        lines.append(f"- 最近运营会话：#{latest.get('id')} {latest.get('status') or '-'}，{latest.get('updated_at') or '-'}")

    if not bridge.get("enabled") or not hermes.get("enabled"):
        lines.append("\n当前结论：官网项目已绑定，但服务器上的 Website Ops bridge/Hermes action 处于未启用状态；聊天框可以读取运营状态，但发布、更新、监控明细等动作需要先开启对应环境开关。")

    return "\n".join(lines)


def _coerce_mapping(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except Exception:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _format_website_ops_chat_response(result: dict, locale: str = "zh") -> str:
    messages = result.get("messages") if isinstance(result, dict) else None
    if not isinstance(messages, list):
        return str(result.get("error") or "官网运营请求失败。") if isinstance(result, dict) else "官网运营请求失败。"

    lines = ["已通过官网运营通道处理。"]
    conversation = result.get("conversation") if isinstance(result, dict) else None
    if isinstance(conversation, dict) and conversation.get("id"):
        lines.append(f"会话记录：#{conversation['id']}（{conversation.get('status') or '-'}）")

    visible: list[tuple[str, str]] = []
    for item in messages:
        if isinstance(item, str):
            content = item.strip()
            if content:
                visible.append(("OpenCMO Website Ops", content))
            continue
        if not isinstance(item, dict):
            continue
        if str(item.get("role") or "") == "user":
            continue
        content = str(item.get("content") or "").strip()
        if not content:
            continue
        visible.append((str(item.get("agent") or item.get("role") or "OpenCMO Agent"), content))

    for agent, content in visible[-4:]:
        clipped = content if len(content) <= 1800 else content[:1800].rstrip() + "..."
        lines.append(f"\n**{agent}**\n{clipped}")

    actions = result.get("actions") if isinstance(result, dict) else None
    if isinstance(actions, list) and actions:
        lines.append("\n执行记录：")
        for item in actions:
            item = _coerce_mapping(item)
            if not item:
                continue
            action = item.get("action") or "action"
            result_value = _coerce_mapping(item.get("result"))
            run = _coerce_mapping(result_value.get("run"))
            status = run.get("status") if isinstance(run, dict) else None
            run_id = run.get("id") if isinstance(run, dict) else None
            suffix = f"，run #{run_id}" if run_id else ""
            lines.append(f"- {action}: {status or '-'}{suffix}")

    return "\n".join(lines).strip()


@router.get("/chat/context/{project_id}")
async def api_v1_chat_context(project_id: int, request: Request):
    """Return structured project context for the Chat UI."""
    account_id = await get_request_account_id(request)
    project = await storage.get_project(project_id, account_id=account_id)
    if not project:
        return JSONResponse({"error": "Project not found"}, status_code=404)

    # Latest scan scores
    latest = await storage.get_latest_scans(project_id)

    # Graph data for competitors, keywords, gaps
    graph = await storage.get_graph_data(project_id)
    nodes = graph.get("nodes", [])
    snapshot = await build_project_opportunity_snapshot(project_id)


    competitors = [
        {"label": n["label"], "url": n.get("url", "")}
        for n in nodes if n.get("type") == "competitor"
    ][:6]

    keywords = [
        n["label"]
        for n in nodes if n.get("type") == "keyword"
    ][:10]

    brand_kw_set = {n["label"].lower() for n in nodes if n.get("type") == "keyword"}
    keyword_gaps = [
        n["label"]
        for n in nodes
        if n.get("type") == "competitor_keyword" and n["label"].lower() not in brand_kw_set
    ][:5]

    # Latest findings from most recent scan run
    from opencmo.storage._db import get_db
    findings = []
    try:
        db = await get_db()
        cursor = await db.execute(
            """SELECT f.domain, f.severity, f.title
               FROM scan_findings f
               JOIN scan_runs r ON r.id = f.run_id
               WHERE r.project_id = ?
               ORDER BY r.id DESC, f.id
               LIMIT 4""",
            (project_id,),
        )
        rows = await cursor.fetchall()
        findings = [
            {"domain": row[0], "severity": row[1], "title": row[2]}
            for row in rows
        ]
        await db.close()
    except Exception:
        pass


    # Scores
    seo = latest.get("seo")
    geo = latest.get("geo")
    community = latest.get("community")
    serp = latest.get("serp", [])

    ctx = {
        "project": {
            "id": project["id"],
            "brand_name": project["brand_name"],
            "url": project["url"],
            "category": project["category"],
        },
        "scores": {
            "seo": seo.get("score") if seo else None,
            "geo": geo.get("score") if geo else None,
            "community_hits": community.get("total_hits") if community else None,
            "serp_tracked": len(serp),
            "serp_top10": sum(1 for s in serp if (s.get("position") or 999) <= 10),
        },
        "keywords": keywords,
        "competitors": competitors,
        "keyword_gaps": keyword_gaps,
        "findings": findings,
        "top_opportunities": [
            {
                "type": item["type"],
                "domain": item["domain"],
                "title": item["title"],
                "priority": item["priority"],
                "score": item["score"],
            }
            for item in snapshot["opportunities"]["top"][:3]
        ],
        "topic_clusters": [
            {
                "name": item["name"],
                "opportunity_score": item["opportunity_score"],
                "gap_keywords": item["gap_keywords"][:3],
            }
            for item in snapshot["cluster_summary"]["top_clusters"][:3]
        ],
        "cluster_gaps": snapshot["cluster_summary"]["gap_keywords"][:5],
    }
    return JSONResponse(ctx)


def _get_item_name(item) -> str:
    """Safely extract tool/handoff name from a RunItem."""
    raw = getattr(item, "raw_item", None)
    if raw is not None and hasattr(raw, "name"):
        return raw.name
    return getattr(item, "title", None) or "unknown"


def _extract_assistant_text(items: list[dict]) -> str:
    """Best-effort extraction of the last assistant text from persisted run items."""
    for item in reversed(items):
        if not isinstance(item, dict) or item.get("role") != "assistant":
            continue
        content = item.get("content", "")
        if isinstance(content, str) and content.strip():
            return content.strip()
        if isinstance(content, list):
            parts = []
            for piece in content:
                if isinstance(piece, dict):
                    text = piece.get("text")
                    if isinstance(text, str) and text:
                        parts.append(text)
            joined = "".join(parts).strip()
            if joined:
                return joined
    return ""


def _content_to_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for piece in content:
            if isinstance(piece, dict):
                text = piece.get("text")
                if not isinstance(text, str):
                    text = piece.get("content") if isinstance(piece.get("content"), str) else ""
                if text:
                    parts.append(text)
            elif isinstance(piece, str):
                parts.append(piece)
        return "".join(parts)
    return ""


def _sanitize_chat_input_items(items: list) -> list[dict]:
    """Keep persisted chat history compatible with Agents SDK input."""
    sanitized: list[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        if role not in {"system", "user", "assistant"}:
            continue
        content = _content_to_text(item.get("content", "")).strip()
        if not content:
            continue
        sanitized.append({"role": role, "content": content})
    return sanitized


@router.post("/chat/sessions")
async def api_v1_chat_session_create(request: Request):
    from opencmo.web import chat_sessions
    body_bytes = await request.body()
    account_id = await get_request_account_id(request)
    try:
        body = json.loads(body_bytes) if body_bytes else {}
    except json.JSONDecodeError:
        return JSONResponse({"error": "Invalid JSON body"}, status_code=400)

    raw_project_id = body.get("project_id")
    project_id: int | None = None
    if raw_project_id is not None:
        try:
            project_id = int(raw_project_id)
        except (TypeError, ValueError):
            return JSONResponse({"error": "project_id must be an integer"}, status_code=400)
        project = await storage.get_project(project_id, account_id=account_id)
        if not project:
            return JSONResponse({"error": "Project not found"}, status_code=404)

    session_id = await chat_sessions.create_session(project_id=project_id, account_id=account_id)
    return JSONResponse({"session_id": session_id, "project_id": project_id}, status_code=201)


@router.get("/chat/sessions")
async def api_v1_chat_sessions_list(request: Request):
    from opencmo.web import chat_sessions
    account_id = await get_request_account_id(request)
    sessions = await chat_sessions.list_sessions(account_id=account_id)
    return JSONResponse(sessions)


@router.get("/chat/sessions/{session_id}/messages")
async def api_v1_chat_session_messages(session_id: str, request: Request):
    from opencmo.web import chat_sessions
    account_id = await get_request_account_id(request)
    messages = await chat_sessions.get_session_messages(session_id, account_id=account_id)
    if messages is None:
        return JSONResponse({"error": "Session not found"}, status_code=404)
    return JSONResponse(messages)


@router.delete("/chat/sessions/{session_id}")
async def api_v1_chat_session_delete(session_id: str, request: Request):
    from opencmo.web import chat_sessions
    account_id = await get_request_account_id(request)
    ok = await chat_sessions.delete_session(session_id, account_id=account_id)
    if not ok:
        return JSONResponse({"error": "Not found"}, status_code=404)
    return JSONResponse({"ok": True})


_LOCALE_NAMES = {
    "en": "English",
    "zh": "Chinese (Simplified)",
    "ja": "Japanese",
    "ko": "Korean",
    "es": "Spanish",
}

_GLOBAL_CONTENT_MARKERS = (
    "write",
    "draft",
    "generate",
    "create",
    "rewrite",
    "polish",
    "post",
    "thread",
    "tweet",
    "article",
    "launch copy",
    "maker comment",
    "content",
    "文案",
    "写",
    "生成",
    "改写",
    "润色",
    "发帖",
    "帖子",
    "文章",
    "回答",
    "笔记",
)

_STRATEGY_MARKERS = (
    "strategy",
    "plan",
    "distribution",
    "campaign",
    "渠道",
    "策略",
    "规划",
    "分发",
    "矩阵",
)

_MULTI_PLATFORM_MARKERS = (
    "all platforms",
    "multi-channel",
    "cross-channel",
    "comprehensive",
    "full platform",
    "全平台",
    "多平台",
    "全渠道",
    "矩阵",
)

_PLATFORM_SPECS = (
    {
        "agent_attr": "twitter_expert",
        "platform_markers": ("twitter", "twitter/x", "x/", "x平台", "推特", "tweet", "thread", "推文", "线程"),
        "platform_regexes": (r"(?<![a-z0-9])x(?![a-z0-9])",),
        "content_markers": ("tweet", "thread", "推文", "线程"),
    },
    {
        "agent_attr": "linkedin_expert",
        "platform_markers": ("linkedin", "领英"),
        "content_markers": ("post", "帖子", "内容", "文案"),
    },
    {
        "agent_attr": "reddit_expert",
        "platform_markers": ("reddit", "subreddit"),
        "platform_regexes": (r"(?<![a-z0-9])r/[a-z0-9_]+",),
        "content_markers": ("post", "title", "body", "帖子", "发帖", "标题", "正文"),
        "exclude_markers": ("monitor", "scan", "discussion", "comment", "reply", "社区", "监控", "评论", "回复", "讨论"),
    },
    {
        "agent_attr": "producthunt_expert",
        "platform_markers": ("product hunt", "producthunt"),
        "content_markers": ("launch", "tagline", "maker comment", "gallery", "发布", "上线", "slogan"),
    },
    {
        "agent_attr": "zhihu_expert",
        "platform_markers": ("知乎", "zhihu"),
        "content_markers": ("文章", "回答", "问答", "专栏", "标题", "正文"),
    },
    {
        "agent_attr": "xiaohongshu_expert",
        "platform_markers": ("小红书", "xiaohongshu", "red note", "rednote", "xiaohongshu / red"),
        "content_markers": ("笔记", "封面", "正文", "标题", "tags", "标签"),
    },
    {
        "agent_attr": "hackernews_expert",
        "platform_markers": ("hacker news", "hackernews", "show hn"),
        "content_markers": ("show hn", "title", "body", "帖子", "标题", "正文"),
    },
    {
        "agent_attr": "v2ex_expert",
        "platform_markers": ("v2ex",),
        "content_markers": ("帖子", "标题", "正文", "文案"),
    },
    {
        "agent_attr": "juejin_expert",
        "platform_markers": ("掘金", "juejin"),
        "content_markers": ("文章", "标题", "正文", "教程"),
    },
    {
        "agent_attr": "jike_expert",
        "platform_markers": ("即刻", "jike"),
        "content_markers": ("动态", "帖子", "文案", "内容"),
    },
    {
        "agent_attr": "wechat_expert",
        "platform_markers": ("微信公众号", "微信公众", "wechat"),
        "content_markers": ("文章", "标题", "正文", "推文"),
    },
    {
        "agent_attr": "oschina_expert",
        "platform_markers": ("oschina", "开源中国"),
        "content_markers": ("文章", "项目介绍", "帖子", "标题", "正文"),
    },
    {
        "agent_attr": "gitcode_expert",
        "platform_markers": ("gitcode", "csdn"),
        "content_markers": ("文章", "项目介绍", "仓库介绍", "标题", "正文"),
    },
    {
        "agent_attr": "sspai_expert",
        "platform_markers": ("少数派", "sspai"),
        "content_markers": ("文章", "标题", "正文", "评测"),
    },
    {
        "agent_attr": "infoq_expert",
        "platform_markers": ("infoq",),
        "content_markers": ("文章", "标题", "正文", "投稿"),
    },
    {
        "agent_attr": "devto_expert",
        "platform_markers": ("dev.to", "devto"),
        "content_markers": ("article", "post", "title", "body", "文章", "标题", "正文"),
    },
    {
        "agent_attr": "ruanyifeng_expert",
        "platform_markers": ("阮一峰", "周刊投稿", "ruanyifeng"),
        "content_markers": ("投稿", "title", "body", "标题", "正文"),
    },
)


def _contains_any(text: str, markers: tuple[str, ...]) -> bool:
    return any(marker in text for marker in markers)


def _matches_platform(text: str, spec: dict) -> bool:
    if _contains_any(text, tuple(spec.get("platform_markers", ()))):
        return True
    return any(re.search(pattern, text) for pattern in spec.get("platform_regexes", ()))


def _normalize_message_for_routing(message: str) -> str:
    lowered = message.lower()
    lowered = re.sub(r"\s+", " ", lowered)
    return lowered


def _resolve_direct_platform_agent(message: str):
    normalized = _normalize_message_for_routing(message)
    if _contains_any(normalized, _MULTI_PLATFORM_MARKERS):
        return None

    matches = []
    for spec in _PLATFORM_SPECS:
        if _matches_platform(normalized, spec):
            matches.append(spec)
    if len(matches) != 1:
        return None

    spec = matches[0]
    if _contains_any(normalized, tuple(spec.get("exclude_markers", ()))):
        return None

    content_markers = tuple(spec.get("content_markers", ())) + _GLOBAL_CONTENT_MARKERS
    if not _contains_any(normalized, content_markers):
        return None

    if _contains_any(normalized, _STRATEGY_MARKERS) and not _contains_any(normalized, tuple(spec.get("content_markers", ()))):
        return None

    from importlib import import_module

    agent_modules = {
        "twitter_expert": ("opencmo.agents.twitter", "twitter_expert"),
        "linkedin_expert": ("opencmo.agents.linkedin", "linkedin_expert"),
        "reddit_expert": ("opencmo.agents.reddit", "reddit_expert"),
        "producthunt_expert": ("opencmo.agents.producthunt", "producthunt_expert"),
        "zhihu_expert": ("opencmo.agents.zhihu", "zhihu_expert"),
        "xiaohongshu_expert": ("opencmo.agents.xiaohongshu", "xiaohongshu_expert"),
        "hackernews_expert": ("opencmo.agents.hackernews", "hackernews_expert"),
        "v2ex_expert": ("opencmo.agents.v2ex", "v2ex_expert"),
        "juejin_expert": ("opencmo.agents.juejin", "juejin_expert"),
        "jike_expert": ("opencmo.agents.jike", "jike_expert"),
        "wechat_expert": ("opencmo.agents.wechat", "wechat_expert"),
        "oschina_expert": ("opencmo.agents.oschina", "oschina_expert"),
        "gitcode_expert": ("opencmo.agents.gitcode", "gitcode_expert"),
        "sspai_expert": ("opencmo.agents.sspai", "sspai_expert"),
        "infoq_expert": ("opencmo.agents.infoq", "infoq_expert"),
        "devto_expert": ("opencmo.agents.devto", "devto_expert"),
        "ruanyifeng_expert": ("opencmo.agents.ruanyifeng", "ruanyifeng_expert"),
    }
    module_name, attr = agent_modules[spec["agent_attr"]]
    return getattr(import_module(module_name), attr)



_VOICE_FILLER_PATTERNS = (
    r"\b(um+|uh+|like|you know|kind of|sort of)\b",
    r"\b(就是|然后然后|然后呢|那个|这个|嗯+|啊+|呃+|额+|嘛|吧)\b",
)


def _dedupe_adjacent_voice_tokens(text: str) -> str:
    tokens = text.split()
    if not tokens:
        return text
    deduped: list[str] = []
    for token in tokens:
        if deduped and token == deduped[-1]:
            continue
        deduped.append(token)
    return " ".join(deduped)


def _clean_voice_transcript_fallback(text: str) -> str:
    normalized = re.sub(r"\s+", " ", text).strip()
    for pattern in _VOICE_FILLER_PATTERNS:
        normalized = re.sub(pattern, "", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"([，,。.!?？])\s*\1+", r"\1", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip(" ,，。")
    normalized = _dedupe_adjacent_voice_tokens(normalized)
    return normalized or text.strip()


@router.post("/chat/voice/structure")
async def api_v1_chat_voice_structure(request: Request):
    body = await request.json()
    transcript = str(body.get("transcript") or "").strip()
    locale = str(body.get("locale") or "en").strip().lower()
    if not transcript:
        return JSONResponse({"error": "transcript is required"}, status_code=400)
    if len(transcript) > 8000:
        return JSONResponse({"error": "transcript is too long"}, status_code=400)

    lang = "Chinese" if locale.startswith("zh") else "English"
    system = (
        "You clean spoken dictation for an AI marketing workbench. "
        "Remove filler words, repeated phrases, and messy oral fragments. "
        "Keep the original intent, facts, constraints, platform names, URLs, product names, and requested actions. "
        "Do not answer the request. Return only the rewritten user input."
    )
    user = (
        f"Language: {lang}\n"
        "Rewrite this transcript into concise, structured text suitable to send as an AI task. "
        "Do not add new requirements.\n\n"
        f"Transcript:\n{transcript}"
    )

    try:
        from opencmo import llm

        structured = (await llm.chat_completion(system, user, temperature=0.1, timeout=20)).strip()
        structured = structured.strip("\"'` \n")
        if not structured:
            raise ValueError("empty structured transcript")
        fallback = False
    except Exception as exc:
        logger.warning("Voice transcript structuring fell back to local cleanup: %s", exc)
        structured = _clean_voice_transcript_fallback(transcript)
        fallback = True

    return JSONResponse({
        "ok": True,
        "original_text": transcript,
        "structured_text": structured,
        "changed": structured != transcript,
        "fallback": fallback,
    })

@router.post("/chat")
async def api_v1_chat(request: Request):
    from opencmo.web import chat_sessions
    body = await request.json()
    session_id = body.get("session_id", "")
    message = body.get("message", "").strip()
    account_id = await get_request_account_id(request)
    user_id = get_request_user_id(request)

    if not message:
        return JSONResponse({"error": "message is required"}, status_code=400)

    session = await storage.get_chat_session(session_id, account_id=account_id)
    if session is None:
        return JSONResponse({"error": "Invalid session_id"}, status_code=404)
    raw_project_id = body.get("project_id")
    if raw_project_id is not None and session.get("project_id") is not None:
        try:
            requested_project_id = int(raw_project_id)
        except (TypeError, ValueError):
            return JSONResponse({"error": "project_id must be an integer"}, status_code=400)
        if requested_project_id != int(session["project_id"]):
            return JSONResponse({"error": "Session belongs to a different project"}, status_code=409)
    input_items = _sanitize_chat_input_items(json.loads(session["input_items"]))

    locale = body.get("locale", "en")
    if _is_blog_list_query(message):
        final_output = _blog_list_response(locale)
        updated_items = [*input_items, {"role": "user", "content": message}, {"role": "assistant", "content": final_output}]
        await chat_sessions.update_session(session_id, updated_items, account_id=account_id)
        await storage.record_usage_event(
            account_id,
            "ai_chat",
            user_id=user_id,
            project_id=session.get("project_id"),
            metadata={"session_id": session_id, "agent_name": "CMO Agent", "fast_path": "blog_list"},
        )

        async def blog_list_stream():
            yield 'data: {"type": "reasoning"}\n\n'
            yield f"data: {json.dumps({'type': 'done', 'agent_name': 'CMO Agent', 'final_output': final_output, 'review_applied': False, 'review_profile': None, 'review_weak_points': []})}\n\n"

        return StreamingResponse(blog_list_stream(), media_type="text/event-stream")

    if _is_website_ops_query(message):
        from opencmo.services import website_ops_service

        async def website_ops_stream():
            project_id_for_ops = None
            yield "data: {\"type\": \"reasoning\"}\n\n"
            try:
                default_project = await website_ops_service.default_project(account_id=account_id)
                if not default_project:
                    raise RuntimeError("未找到默认官网项目，请先在官网运营界面绑定项目。")
                project_id_for_ops = int(default_project.get("project_id") or default_project.get("project", {}).get("id"))
                if _is_website_ops_status_query(message):
                    yield f"data: {json.dumps({'type': 'tool_call', 'name': 'website_ops_status'}, ensure_ascii=False)}\n\n"
                    ops_status = await website_ops_service.status(project_id_for_ops)
                    yield f"data: {json.dumps({'type': 'tool_done'}, ensure_ascii=False)}\n\n"
                    final_output = _format_website_ops_status_response(ops_status, locale=locale)
                    updated_items = [
                        *input_items,
                        {"role": "user", "content": message},
                        {"role": "assistant", "content": final_output, "agent": "OpenCMO Website Ops"},
                    ]
                    await chat_sessions.update_session(session_id, updated_items, account_id=account_id)
                    await storage.record_usage_event(
                        account_id,
                        "ai_chat",
                        user_id=user_id,
                        project_id=project_id_for_ops,
                        metadata={"session_id": session_id, "agent_name": "OpenCMO Website Ops", "tool": "website_ops_status"},
                    )
                    payload = {
                        "type": "done",
                        "agent_name": "OpenCMO Website Ops",
                        "final_output": final_output,
                        "review_applied": False,
                        "review_profile": None,
                        "review_weak_points": [],
                    }
                    yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                    return
                yield f"data: {json.dumps({'type': 'tool_call', 'name': 'website_ops_hermes'}, ensure_ascii=False)}\n\n"
                ops_result = await website_ops_service.create_operator_message(
                    project_id_for_ops,
                    message,
                    locale=locale,
                )
                yield f"data: {json.dumps({'type': 'tool_done'}, ensure_ascii=False)}\n\n"
                final_output = _format_website_ops_chat_response(ops_result, locale=locale)
                updated_items = [
                    *input_items,
                    {"role": "user", "content": message},
                    {"role": "assistant", "content": final_output, "agent": "OpenCMO Website Ops"},
                ]
                await chat_sessions.update_session(session_id, updated_items, account_id=account_id)
                await storage.record_usage_event(
                    account_id,
                    "ai_chat",
                    user_id=user_id,
                    project_id=project_id_for_ops,
                    metadata={"session_id": session_id, "agent_name": "OpenCMO Website Ops", "tool": "website_ops_hermes"},
                )
                payload = {
                    "type": "done",
                    "agent_name": "OpenCMO Website Ops",
                    "final_output": final_output,
                    "review_applied": False,
                    "review_profile": None,
                    "review_weak_points": [],
                }
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            except Exception as exc:
                logger.exception("Website ops chat route failed")
                await storage.record_usage_event(
                    account_id,
                    "ai_chat",
                    user_id=user_id,
                    project_id=project_id_for_ops,
                    metadata={"session_id": session_id, "agent_name": "OpenCMO Website Ops", "tool": "website_ops_hermes", "success": False},
                )
                payload = {
                    "type": "error",
                    "message": str(exc) or "官网运营请求失败。",
                    "agent_name": "OpenCMO Website Ops",
                }
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

        return StreamingResponse(website_ops_stream(), media_type="text/event-stream")

    if body.get("project_id") is None and session.get("project_id") is not None:
        body["project_id"] = session["project_id"]

    context_item = None
    # Inject project context from knowledge graph
    from opencmo.context import build_project_context, resolve_chat_project
    project_id = await resolve_chat_project(body, account_id=account_id)
    if project_id:
        if not await storage.get_project(project_id, account_id=account_id):
            return JSONResponse({"error": "Project not found"}, status_code=404)
        ctx = await build_project_context(project_id, depth="full")
        if ctx:
            input_items.insert(0, {"role": "system", "content": f"[Project Context]\n{ctx}"})
            context_item = input_items[0]

    # Inject locale-aware system prompt
    lang_name = _LOCALE_NAMES.get(locale, "English")
    locale_prompt = {
        "role": "system",
        "content": f"[Language Preference]\nThe user's interface language is {lang_name}. You MUST respond in {lang_name}. All your output — analysis, recommendations, content drafts, and explanations — should be written in {lang_name}.",
    }
    insert_index = 1 if context_item is not None else 0
    input_items.insert(insert_index, locale_prompt)

    input_items.append({"role": "user", "content": message})

    async def event_stream():
        yield "data: {\"type\": \"reasoning\"}\n\n"
        try:
            from agents import Agent, Runner

            from opencmo.marketing_review import review_marketing_output_with_metadata

            selected_agent = _resolve_direct_platform_agent(message)
            if selected_agent is None:
                try:
                    from opencmo.agents.cmo import cmo_agent
                except ModuleNotFoundError as exc:
                    logger.warning("Full CMO agent unavailable; using lightweight fallback: %s", exc)
                    cmo_agent = Agent(
                        name="CMO Agent",
                        instructions="You are OpenCMO's AI marketing workbench assistant. Answer clearly and practically.",
                    )
                selected_agent = cmo_agent
            result = Runner.run_streamed(selected_agent, input_items, max_turns=15)
            output_chunks: list[str] = []
            stream_timed_out = False
            stream = result.stream_events()
            try:
                while True:
                    timeout = (
                        _STREAM_IDLE_EVENT_TIMEOUT_SECONDS
                        if output_chunks
                        else _STREAM_FIRST_EVENT_TIMEOUT_SECONDS
                    )
                    try:
                        event = await asyncio.wait_for(anext(stream), timeout=timeout)
                    except StopAsyncIteration:
                        break
                    except asyncio.TimeoutError:
                        if output_chunks:
                            stream_timed_out = True
                            logger.warning(
                                "Chat stream idle timeout after %.1fs; finalizing partial output "
                                "(session_id=%s, agent=%s)",
                                timeout,
                                session_id,
                                selected_agent.name,
                            )
                            result.cancel()
                            break
                        raise TimeoutError(
                            f"Chat stream timed out before first output after {timeout:.0f}s"
                        )

                    if event.type == "raw_response_event":
                        data = event.data
                        if hasattr(data, "type") and data.type == "response.output_text.delta":
                            delta = data.delta or ""
                            if delta:
                                output_chunks.append(delta)
                            yield f"data: {json.dumps({'type': 'delta', 'content': delta})}\n\n"
                    elif event.type == "agent_updated_stream_event":
                        yield f"data: {json.dumps({'type': 'agent', 'name': event.new_agent.name})}\n\n"
                    elif event.type == "run_item_stream_event":
                        name = event.name
                        if name == "tool_called":
                            yield f"data: {json.dumps({'type': 'tool_call', 'name': _get_item_name(event.item)})}\n\n"
                        elif name == "tool_output":
                            yield f"data: {json.dumps({'type': 'tool_done'})}\n\n"
                        elif name == "handoff_requested":
                            yield f"data: {json.dumps({'type': 'handoff', 'target': _get_item_name(event.item)})}\n\n"
                        elif name == "handoff_occured":
                            yield f"data: {json.dumps({'type': 'handoff_done'})}\n\n"
                        elif name == "tool_search_called":
                            yield f"data: {json.dumps({'type': 'tool_search'})}\n\n"
                        elif name == "tool_search_output_created":
                            yield f"data: {json.dumps({'type': 'tool_search_done'})}\n\n"
                        elif name == "message_output_created":
                            yield f"data: {json.dumps({'type': 'message_created'})}\n\n"
                        elif name == "reasoning_item_created":
                            yield f"data: {json.dumps({'type': 'reasoning'})}\n\n"
            finally:
                await stream.aclose()

            # Stream finished — persist session state
            updated_items = result.to_input_list()
            # Strip injected system prompts (locale + context) before persisting
            injected_contents = {locale_prompt["content"]}
            if context_item:
                injected_contents.add(context_item["content"])
            while (
                updated_items
                and isinstance(updated_items[0], dict)
                and updated_items[0].get("role") == "system"
                and updated_items[0].get("content") in injected_contents
            ):
                updated_items = updated_items[1:]
            updated_items = _sanitize_chat_input_items(updated_items)
            agent_name = result.last_agent.name if result.last_agent else "CMO Agent"
            raw_output = ""
            if isinstance(result.final_output, str):
                raw_output = result.final_output.strip()
            if not raw_output and output_chunks:
                raw_output = "".join(output_chunks).strip()
            if not raw_output:
                raw_output = _extract_assistant_text(updated_items)
            try:
                review_result = await asyncio.wait_for(
                    review_marketing_output_with_metadata(
                        agent_name=agent_name,
                        user_message=message,
                        output_text=raw_output,
                    ),
                    timeout=_MARKETING_REVIEW_TIMEOUT_SECONDS,
                )
            except Exception as exc:
                logger.warning(
                    "Marketing review skipped after failure/timeout (session_id=%s, agent=%s): %s",
                    session_id,
                    agent_name,
                    exc,
                )
                review_result = {
                    "final_output": raw_output,
                    "review_applied": False,
                    "profile": None,
                    "weak_points": [],
                }
            final_output = review_result["final_output"]
            assistant_updated = False
            for item in reversed(updated_items):
                if isinstance(item, dict) and item.get("role") == "assistant":
                    item["content"] = final_output
                    assistant_updated = True
                    break
            if final_output and not assistant_updated:
                updated_items.append({"role": "assistant", "content": final_output})
            await chat_sessions.update_session(session_id, updated_items, account_id=account_id)
            await storage.record_usage_event(
                account_id,
                "ai_chat",
                user_id=user_id,
                project_id=project_id,
                metadata={"session_id": session_id, "agent_name": agent_name},
            )
            yield f"data: {json.dumps({'type': 'done', 'agent_name': agent_name, 'final_output': final_output, 'review_applied': review_result['review_applied'], 'review_profile': review_result['profile'], 'review_weak_points': review_result['weak_points'], 'stream_timed_out': stream_timed_out})}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
