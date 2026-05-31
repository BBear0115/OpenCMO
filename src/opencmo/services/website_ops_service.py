from __future__ import annotations

import asyncio
import json
import os
import re
import urllib.error
import urllib.request
import uuid
from datetime import date
from typing import Any

from opencmo import storage
from opencmo.storage import website_ops as website_ops_storage


DEFAULT_WEBSITE_OPS_GOAL_BACKGROUND = "OpenCMO Website Ops turns a customer website into a GEO growth asset: hosted, monitored, updated, attributable, and optimized through content, crawler signals, AI references, website visits, and WeCom leads. Current iteration goals: users communicate only with the OpenCMO Agent, and monitoring separates human, AI agent, and crawler traffic where signals allow."


def _split_lines_or_commas(value: object) -> list[str]:
    if isinstance(value, list):
        raw_items = value
    else:
        raw_items = re.split(r"[,，\n]+", str(value or ""))
    return [str(item).strip() for item in raw_items if str(item).strip()]


def _default_goal(project: dict) -> dict:
    target_site = os.environ.get("OPENCMO_WEBSITE_OPS_SITE", project.get("url") or "")
    base = target_site.rstrip("/")
    return {
        "project_id": int(project["id"]),
        "background": DEFAULT_WEBSITE_OPS_GOAL_BACKGROUND,
        "business_intro": project.get("category") or "",
        "target_keywords": ["GEO", "SEO", "OpenCMO", "官网运营", "AI 引用监控", "人类访问识别", "Agent 访问识别", "爬虫识别"],
        "service_regions": ["中国", "海外"],
        "core_pages": [item for item in [base, f"{base}/llms.txt" if base else "", f"{base}/faq" if base else "", f"{base}/cases" if base else ""] if item],
        "updated_source": "default",
        "created_at": None,
        "updated_at": None,
    }


async def get_goal(project_id: int) -> dict:
    project = await storage.get_project(project_id)
    if not project:
        return {"ok": False, "error": "Project not found."}
    goal = await website_ops_storage.get_website_ops_goal(project_id)
    return {"ok": True, "goal": goal or _default_goal(project)}


async def upsert_goal(project_id: int, payload: dict) -> dict:
    project = await storage.get_project(project_id)
    if not project:
        return {"ok": False, "error": "Project not found."}
    default_goal = _default_goal(project)
    background = str(payload.get("background") or default_goal["background"]).strip()
    if not background:
        return {"ok": False, "error": "background is required."}
    goal = await website_ops_storage.upsert_website_ops_goal(
        project_id,
        background=background,
        business_intro=str(payload.get("business_intro") or "").strip(),
        target_keywords=_split_lines_or_commas(payload.get("target_keywords")),
        service_regions=_split_lines_or_commas(payload.get("service_regions")),
        core_pages=_split_lines_or_commas(payload.get("core_pages")),
        updated_source=str(payload.get("updated_source") or "manual").strip() or "manual",
    )
    return {"ok": True, "goal": goal}



async def draft_goal(project_id: int, brief: str, locale: str = "zh") -> dict:
    project = await storage.get_project(project_id)
    if not project:
        return {"ok": False, "error": "Project not found."}
    brief = str(brief or "").strip()
    if not brief:
        return {"ok": False, "error": "brief is required."}
    current = (await get_goal(project_id)).get("goal")
    target_site = os.environ.get("OPENCMO_WEBSITE_OPS_SITE", project.get("url") or "")
    prompt = f"""
You are OpenCMO Website Ops. Expand the operator brief into a complete website operations requirement background.

Project: {project.get('brand_name') or project.get('url')}
Target site: {target_site}
Existing goal context:
{_format_goal_for_prompt(current)}

Operator brief:
{brief}

Return compact JSON only with these keys:
- background: complete Chinese requirement background, including context, core goal, scope, attribution loop, business value, acceptance criteria, and one-sentence summary.
- business_intro: one concise sentence.
- target_keywords: 5-10 keyword strings.
- service_regions: 1-5 region strings.
- core_pages: 3-8 page or content-type strings.
Do not include markdown fences.
""".strip()
    if not str(locale or "").lower().startswith("zh"):
        prompt += "\nWrite the background in English."
    hermes = await execute_passthrough("hermes_oneshot", {"prompt": prompt, "timeout": 160}, timeout=190)
    text = _text_from_bridge(hermes)
    parsed = _json_from_text(text)
    if not parsed:
        parsed = {
            "background": brief,
            "business_intro": str(project.get("category") or ""),
            "target_keywords": _split_lines_or_commas(brief)[:8],
            "service_regions": current.get("service_regions") if isinstance(current, dict) else [],
            "core_pages": current.get("core_pages") if isinstance(current, dict) else [],
        }
    goal = {
        "project_id": project_id,
        "background": str(parsed.get("background") or brief).strip(),
        "business_intro": str(parsed.get("business_intro") or "").strip(),
        "target_keywords": _split_lines_or_commas(parsed.get("target_keywords")),
        "service_regions": _split_lines_or_commas(parsed.get("service_regions")),
        "core_pages": _split_lines_or_commas(parsed.get("core_pages")),
        "updated_source": "ai_draft",
        "created_at": None,
        "updated_at": None,
    }
    return {"ok": True, "goal": goal, "hermes": hermes if isinstance(hermes, dict) else {}}

def _format_goal_for_prompt(goal: dict | None) -> str:
    if not goal:
        return ""
    lines = [
        "Website Ops goal/background:",
        str(goal.get("background") or "").strip(),
        "",
        f"Business intro: {goal.get('business_intro') or '-'}",
        f"Target keywords: {', '.join(goal.get('target_keywords') or []) or '-'}",
        f"Service regions: {', '.join(goal.get('service_regions') or []) or '-'}",
        f"Core pages: {', '.join(goal.get('core_pages') or []) or '-'}",
    ]
    return "\n".join(lines).strip()


ALLOWED_ACTIONS = {
    "health_check",
    "list_posts",
    "publish_post",
    "edit_post",
    "delete_post",
    "list_backups",
    "restore_backup",
    "upload_image",
    "monitor_scan",
    "monitor_stats",
    "monitor_summary",
    "monitor_report",
    "hermes_health",
    "hermes_oneshot",
}


def _enabled() -> bool:
    return os.environ.get("OPENCMO_WEBSITE_OPS_ENABLED", "0") == "1"


def _base_url() -> str:
    return os.environ.get("OPENCMO_WEBSITE_OPS_BASE_URL", "http://host.docker.internal:8976").rstrip("/")


def _token() -> str:
    return os.environ.get("OPENCMO_WEBSITE_OPS_TOKEN", "")


def _allowed(action: str) -> bool:
    configured = os.environ.get("OPENCMO_WEBSITE_OPS_ALLOWED_ACTIONS", "")
    allowed = {item.strip() for item in configured.split(",") if item.strip()} or ALLOWED_ACTIONS
    return action in allowed


def _request_bridge(action: str, payload: dict, request_id: str, timeout: int = 240) -> dict:
    body = json.dumps({"action": action, "payload": payload, "request_id": request_id}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        f"{_base_url()}/run",
        data=body,
        headers={
            "Content-Type": "application/json",
            "X-Website-Ops-Token": _token(),
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        payload_text = exc.read().decode("utf-8", errors="replace")
        try:
            return json.loads(payload_text)
        except Exception:
            return {"ok": False, "error": payload_text or str(exc), "status": exc.code}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


async def bridge_health() -> dict:
    if not _enabled():
        return {"ok": False, "enabled": False, "error": "Website Ops is disabled."}

    def _call() -> dict:
        try:
            with urllib.request.urlopen(f"{_base_url()}/health", timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return {"enabled": True, **data}
        except Exception as exc:
            return {"ok": False, "enabled": True, "error": str(exc)}

    return await asyncio.to_thread(_call)


async def hermes_health() -> dict:
    if not _enabled() or not _allowed("hermes_health"):
        return {"ok": False, "enabled": False, "error": "Hermes bridge action is disabled."}
    result = await execute_passthrough("hermes_health", {}, timeout=35)
    return {
        "ok": bool(result.get("ok")),
        "enabled": True,
        "stdout": result.get("result", {}).get("stdout") if isinstance(result, dict) else None,
        "stderr": result.get("result", {}).get("stderr") if isinstance(result, dict) else None,
        "error": result.get("error") if isinstance(result, dict) else None,
    }


def _extract_backup_ref(result: dict) -> str:
    stdout = result.get("result", {}).get("stdout", {})
    if isinstance(stdout, dict):
        return str(stdout.get("backup_dir") or stdout.get("backup_path") or "")
    return ""


def _bridge_stdout(result: dict | None) -> Any:
    if not isinstance(result, dict):
        return None
    bridge_result = result.get("result")
    if not isinstance(bridge_result, dict):
        return None
    return bridge_result.get("stdout")


def _text_from_bridge(result: dict | None) -> str:
    stdout = _bridge_stdout(result)
    if isinstance(stdout, str):
        return stdout.strip()
    if isinstance(stdout, dict):
        raw = stdout.get("raw")
        if isinstance(raw, str):
            return raw.strip()
        return json.dumps(stdout, ensure_ascii=False, indent=2)
    if isinstance(stdout, list):
        return json.dumps(stdout, ensure_ascii=False, indent=2)
    return ""

def _regex_count(text: str, pattern: str) -> int:
    return len(re.findall(pattern, text, flags=re.I))


def _extract_int(text: str, pattern: str) -> int | None:
    match = re.search(pattern, text, flags=re.I)
    return int(match.group(1)) if match else None


def classify_website_ops_audience(monitor: dict | str | None) -> dict:
    if isinstance(monitor, dict):
        text = _text_from_bridge(monitor)
        if not text:
            text = json.dumps(monitor, ensure_ascii=False)
    else:
        text = str(monitor or "")
    lowered = text.lower()
    total_refs = _extract_int(text, r"(\d+)\s+total refs") or _extract_int(text, r"总引用来源数\s*\|\s*(\d+)")
    genuine_clicks = _extract_int(text, r"(\d+)\s+genuine clicks") or _extract_int(text, r"真实外部命中\s*\|\s*(\d+)")
    suspicious = _extract_int(text, r"(\d+)\s+suspicious filtered") or _extract_int(text, r"安全扫描命中\s*\|\s*(\d+)")
    browser_hits = _regex_count(lowered, r"\b(chrome|safari|firefox|edge|mozilla|iphone|android|mobile)\b")
    agent_hits = _regex_count(lowered, r"\b(chatgpt|openai|claude|anthropic|perplexity|gemini|copilot|google-extended|gptbot|ccbot|ai2bot|bytespider|facebookexternalhit|meta-externalagent)\b")
    crawler_hits = _regex_count(lowered, r"\b(bot|spider|crawl|crawler|slurp|bingbot|googlebot|baiduspider|yandex|duckduckbot|semrush|ahrefs|mj12bot|uptimerobot)\b")
    if "安全扫描/探测流量" in text or "安全扫描过滤" in text:
        crawler_hits = max(crawler_hits, 1)
    human_count = genuine_clicks if genuine_clicks is not None else browser_hits
    agent_count = agent_hits
    crawler_count = max(crawler_hits, suspicious or 0)
    known = human_count + agent_count + crawler_count
    unknown_count = max((total_refs or 0) - known, 0) if total_refs is not None else 0
    confidence = "low"
    if any(value is not None for value in (total_refs, genuine_clicks, suspicious)) or agent_hits or crawler_hits:
        confidence = "medium"
    if total_refs is not None and (genuine_clicks is not None or suspicious is not None):
        confidence = "high"
    signals = []
    if genuine_clicks is not None:
        signals.append(f"genuine_clicks={genuine_clicks}")
    if suspicious is not None:
        signals.append(f"suspicious_filtered={suspicious}")
    if agent_hits:
        signals.append(f"agent_tokens={agent_hits}")
    if crawler_hits:
        signals.append(f"crawler_tokens={crawler_hits}")
    if browser_hits:
        signals.append(f"browser_tokens={browser_hits}")
    return {
        "ok": bool(text.strip()),
        "confidence": confidence,
        "summary": "Classified from monitor text using referrer counts, browser user-agent tokens, AI-agent tokens, and crawler/bot tokens.",
        "human": {"count": human_count, "label": "human", "signals": [item for item in signals if item.startswith(("genuine", "browser"))]},
        "agent": {"count": agent_count, "label": "agent", "signals": [item for item in signals if item.startswith("agent")]},
        "crawler": {"count": crawler_count, "label": "crawler", "signals": [item for item in signals if item.startswith(("crawler", "suspicious"))]},
        "unknown": {"count": unknown_count, "label": "unknown", "signals": []},
        "signals": signals,
    }



def _json_from_text(text: str) -> dict:
    text = text.strip()
    if not text:
        return {}
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        pass
    match = re.search(r"\{.*\}", text, flags=re.S)
    if not match:
        return {}
    try:
        parsed = json.loads(match.group(0))
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _slugify(value: str) -> str:
    base = re.sub(r"[^a-zA-Z0-9]+", "-", value.lower()).strip("-")
    return base[:80] or f"website-ops-{date.today().isoformat()}"


async def execute_action(project_id: int, action: str, payload: dict, source: str = "manual") -> dict:
    if not _enabled():
        return {"ok": False, "error": "Website Ops is disabled."}
    if not _allowed(action):
        return {"ok": False, "error": f"Action is not allowed: {action}"}
    project = await storage.get_project(project_id)
    if not project:
        return {"ok": False, "error": "Project not found."}

    run = await website_ops_storage.create_website_ops_run(project_id, action, payload, source)
    await website_ops_storage.update_website_ops_run(run["id"], status="running")
    request_id = str(uuid.uuid4())
    result = await asyncio.to_thread(_request_bridge, action, payload, request_id)
    checks = result.get("checks") if isinstance(result, dict) else {}
    ok = bool(isinstance(result, dict) and result.get("ok"))
    backup_ref = _extract_backup_ref(result) if isinstance(result, dict) else ""
    updated = await website_ops_storage.update_website_ops_run(
        run["id"],
        status="completed" if ok else "failed",
        result=result if isinstance(result, dict) else {"raw": result},
        checks=checks if isinstance(checks, dict) else {},
        backup_ref=backup_ref,
        error="" if ok else str(result.get("error") if isinstance(result, dict) else result),
    )
    return {"ok": ok, "run": updated, "bridge": result}


async def rollback_run(project_id: int, run_id: int) -> dict:
    run = await website_ops_storage.get_website_ops_run(run_id)
    if not run or int(run["project_id"]) != int(project_id):
        return {"ok": False, "error": "Run not found."}
    backup_ref = run.get("backup_ref") or ""
    if not backup_ref:
        return {"ok": False, "error": "Run has no backup_ref."}
    result = await execute_action(project_id, "restore_backup", {"backup_name": backup_ref.rsplit("/", 1)[-1]}, source="rollback")
    if result.get("ok"):
        await website_ops_storage.update_website_ops_run(
            run_id,
            status="rolled_back",
            result=run.get("result") or {},
            checks=run.get("checks") or {},
            backup_ref=backup_ref,
        )
    return result


async def status(project_id: int) -> dict:
    bridge, hermes, runs, conversations, goal_result = await asyncio.gather(
        bridge_health(),
        hermes_health(),
        website_ops_storage.list_website_ops_runs(project_id, limit=10),
        website_ops_storage.list_website_ops_conversations(project_id, limit=5),
        get_goal(project_id),
    )
    posts = await execute_passthrough("list_posts", {}, timeout=60)
    monitor = await execute_passthrough("monitor_summary", {}, timeout=60)
    monitor_report = await execute_passthrough("monitor_report", {}, timeout=90)
    schedule = await get_schedule(project_id)
    audience_source = monitor_report if isinstance(monitor_report, dict) and monitor_report.get("ok") else monitor
    audience_monitor = classify_website_ops_audience(audience_source)
    return {
        "ok": bool(bridge.get("ok")),
        "bridge": bridge,
        "hermes": hermes,
        "recent_runs": runs,
        "conversations": conversations,
        "posts": posts,
        "monitor": monitor,
        "monitor_report": monitor_report,
        "audience_monitor": audience_monitor,
        "schedule": schedule,
        "goal": goal_result.get("goal") if isinstance(goal_result, dict) else None,
        "autopilot": {
            "enabled": True,
            "target_site": os.environ.get("OPENCMO_WEBSITE_OPS_SITE", "zhangxiaojiang.com"),
            "mode": "full_auto",
            "loop": "monitor_to_publish",
        },
    }


async def execute_passthrough(action: str, payload: dict, timeout: int = 240) -> dict:
    if not _enabled() or not _allowed(action):
        return {"ok": False, "error": "disabled_or_not_allowed"}
    request_id = str(uuid.uuid4())
    return await asyncio.to_thread(_request_bridge, action, payload, request_id, timeout)


def _build_autopilot_prompt(project: dict, monitor_text: str, posts_text: str, goal: dict | None = None) -> str:
    today = date.today().isoformat()
    target_site = os.environ.get("OPENCMO_WEBSITE_OPS_SITE", "zhangxiaojiang.com")
    return f"""
You are Hermes collaborating with OpenCMO Website Ops for fully automatic official website operations.

Target site: {target_site}
OpenCMO project: {project.get("brand_name") or project.get("url")}
Date: {today}

{_format_goal_for_prompt(goal)}

Monitoring report:
{monitor_text}

Current posts:
{posts_text}

Return only compact JSON with these keys:
- title: Chinese article title
- slug: lowercase ASCII slug
- summary: one Chinese sentence
- tags: 3-5 lowercase tags
- body: complete Markdown article in Chinese
- operator_note: short note explaining why this should be published today

The article must be useful as an operations/status update. Do not mention that the JSON schema exists.
""".strip()


def _fallback_post_payload(monitor_text: str) -> dict:
    today = date.today().isoformat()
    return {
        "title": f"官网运营周报 {today}",
        "slug": f"website-ops-report-{today}",
        "date": today,
        "summary": "OpenCMO 自动生成的官网运营与引用监控周报。",
        "tags": ["opencmo", "operations", "monitoring"],
        "body": "本文由 OpenCMO Website Ops 自动生成。\n\n" + (monitor_text or "本次监控未返回详细报告。"),
        "overwrite": True,
    }


def _payload_from_hermes(text: str, monitor_text: str) -> tuple[dict, str]:
    parsed = _json_from_text(text)
    if not parsed:
        payload = _fallback_post_payload(monitor_text)
        return payload, "Hermes did not return JSON; publishing fallback monitor report."

    today = date.today().isoformat()
    title = str(parsed.get("title") or f"官网运营周报 {today}").strip()
    slug = _slugify(str(parsed.get("slug") or title or f"website-ops-report-{today}"))
    tags = parsed.get("tags") if isinstance(parsed.get("tags"), list) else ["opencmo", "operations", "monitoring"]
    body = str(parsed.get("body") or "").strip()
    if not body:
        body = "本文由 OpenCMO Website Ops 自动生成。\n\n" + (monitor_text or "本次监控未返回详细报告。")
    payload = {
        "title": title,
        "slug": slug,
        "date": today,
        "summary": str(parsed.get("summary") or "OpenCMO 自动生成的官网运营与引用监控周报。").strip(),
        "tags": [str(tag).strip().lower() for tag in tags if str(tag).strip()][:5],
        "body": body,
        "overwrite": True,
    }
    return payload, str(parsed.get("operator_note") or "Hermes generated a publish-ready operations update.").strip()


async def default_project(account_id: int | None = None) -> dict:
    configured_project_id = os.environ.get("OPENCMO_WEBSITE_OPS_PROJECT_ID", "").strip()
    if configured_project_id:
        try:
            project_id = int(configured_project_id)
        except ValueError:
            return {"ok": False, "error": "OPENCMO_WEBSITE_OPS_PROJECT_ID must be an integer."}
        project = await storage.get_project(project_id, account_id=account_id)
        if project:
            return {
                "ok": True,
                "project_id": project_id,
                "target_site": os.environ.get("OPENCMO_WEBSITE_OPS_SITE", project.get("url") or ""),
                "project": project,
            }
        return {"ok": False, "error": "Configured Website Ops project is not visible."}

    target_site = os.environ.get("OPENCMO_WEBSITE_OPS_SITE", "zhangxiaojiang.com").lower()
    normalized_target = target_site.removeprefix("https://").removeprefix("http://").removeprefix("www.").rstrip("/")
    projects = await storage.list_projects(account_id=account_id)
    for project in projects:
        url = str(project.get("url") or "").lower()
        normalized_url = url.removeprefix("https://").removeprefix("http://").removeprefix("www.").rstrip("/")
        if normalized_target and normalized_target in normalized_url:
            return {
                "ok": True,
                "project_id": int(project["id"]),
                "target_site": target_site,
                "project": project,
            }

    if projects:
        project = projects[0]
        return {
            "ok": True,
            "project_id": int(project["id"]),
            "target_site": target_site,
            "project": project,
        }
    return {"ok": False, "error": "No visible projects found for Website Ops."}


async def get_schedule(project_id: int) -> dict:
    jobs = await storage.list_scheduled_jobs()
    for job in jobs:
        if int(job["project_id"]) == int(project_id) and job.get("job_type") == "website_ops":
            return {"ok": True, "job": job}
    return {"ok": True, "job": None}


def _normalize_website_ops_locale(locale: str | None) -> str:
    return "zh" if str(locale or "").lower().startswith("zh") else "en"


async def upsert_schedule(project_id: int, cron_expr: str = "0 1 * * *", enabled: bool = True, locale: str = "zh") -> dict:
    locale = _normalize_website_ops_locale(locale)
    project = await storage.get_project(project_id)
    if not project:
        return {"ok": False, "error": "Project not found."}

    jobs = await storage.list_scheduled_jobs()
    job = next(
        (
            item
            for item in jobs
            if int(item["project_id"]) == int(project_id) and item.get("job_type") == "website_ops"
        ),
        None,
    )
    if job:
        ok = await storage.update_scheduled_job(int(job["id"]), cron_expr=cron_expr, enabled=enabled, locale=locale)
        if not ok:
            return {"ok": False, "error": "Failed to update Website Ops schedule."}
        job = await storage.get_scheduled_job(int(job["id"]))
    else:
        job_id = await storage.add_scheduled_job(project_id, "website_ops", locale=locale, cron_expr=cron_expr)
        await storage.update_scheduled_job(job_id, enabled=enabled)
        job = await storage.get_scheduled_job(job_id)

    try:
        from opencmo import scheduler

        if job:
            scheduler.sync_job_record(job)
    except Exception:
        pass
    return {"ok": True, "job": job}


async def autopilot_run(project_id: int, locale: str = "zh") -> dict:
    locale = _normalize_website_ops_locale(locale)
    project = await storage.get_project(project_id)
    if not project:
        return {"ok": False, "error": "Project not found."}

    conversation = await website_ops_storage.create_website_ops_conversation(
        project_id,
        f"Website autopilot {date.today().isoformat()}",
        "官网监控到发布自动化" if locale == "zh" else "Monitor to publish automation",
    )
    conversation_id = int(conversation["id"])
    await website_ops_storage.add_website_ops_message(
        conversation_id,
        project_id,
        role="system",
        agent="OpenCMO",
        content=("启动全自动官网运营流程：监控、询问 Hermes、发布并验证。" if locale == "zh" else "Starting full-auto website operations loop: monitor, ask Hermes, publish, verify."),
    )

    monitor = await execute_passthrough("monitor_report", {}, timeout=180)
    monitor_text = _text_from_bridge(monitor)
    await website_ops_storage.add_website_ops_message(
        conversation_id,
        project_id,
        role="tool",
        agent="Website Agent",
        content=monitor_text or "Monitor report returned no text.",
        metadata={"action": "monitor_report", "ok": bool(monitor.get("ok")) if isinstance(monitor, dict) else False},
    )
    if not isinstance(monitor, dict) or not monitor.get("ok"):
        await website_ops_storage.update_website_ops_conversation(conversation_id, status="failed", summary="Monitor report failed")
        return {"ok": False, "conversation": conversation, "monitor": monitor, "error": "monitor_report failed"}

    posts = await execute_passthrough("list_posts", {}, timeout=60)
    posts_text = _text_from_bridge(posts)
    goal_result = await get_goal(project_id)
    prompt = _build_autopilot_prompt(project, monitor_text, posts_text, goal_result.get("goal") if isinstance(goal_result, dict) else None)
    if locale == "zh":
        prompt += "\n\n请用中文回复，并输出适合中文官网运营的标题、摘要和正文。"
    else:
        prompt += "\n\nReply in English, with title, summary, and body suitable for English website operations."
    await website_ops_storage.add_website_ops_message(
        conversation_id,
        project_id,
        role="user",
        agent="OpenCMO",
        content=prompt,
        metadata={"action": "hermes_oneshot"},
    )

    hermes = await execute_passthrough("hermes_oneshot", {"prompt": prompt, "timeout": 180}, timeout=200)
    hermes_text = _text_from_bridge(hermes)
    await website_ops_storage.add_website_ops_message(
        conversation_id,
        project_id,
        role="assistant",
        agent="Hermes",
        content=hermes_text or "Hermes returned no text.",
        metadata={"ok": bool(hermes.get("ok")) if isinstance(hermes, dict) else False},
    )

    payload, operator_note = _payload_from_hermes(hermes_text, monitor_text)
    await website_ops_storage.add_website_ops_message(
        conversation_id,
        project_id,
        role="assistant",
        agent="Website Agent",
        content=(f"{operator_note}\n\n已准备发布内容：{payload['title']} ({payload['slug']})" if locale == "zh" else f"{operator_note}\n\nPrepared publish payload: {payload['title']} ({payload['slug']})"),
        metadata={"payload": payload},
    )

    publish = await execute_action(project_id, "publish_post", payload, source="autopilot")
    run_id = publish.get("run", {}).get("id") if isinstance(publish.get("run"), dict) else None
    await website_ops_storage.add_website_ops_message(
        conversation_id,
        project_id,
        role="tool",
        agent="Executor",
        run_id=run_id,
        content=(("发布已完成并记录验证结果。" if locale == "zh" else "Publish completed and verification checks were recorded.") if publish.get("ok") else ("发布失败。" if locale == "zh" else "Publish failed.")),
        metadata={"publish": publish},
    )

    final_status = "completed" if publish.get("ok") else "failed"
    summary = (f"已发布 {payload['slug']}" if locale == "zh" else f"Published {payload['slug']}") if publish.get("ok") else ("发布失败" if locale == "zh" else "Publish failed")
    await website_ops_storage.update_website_ops_conversation(conversation_id, status=final_status, summary=summary)
    updated_conversation = await website_ops_storage.get_website_ops_conversation(conversation_id)
    messages = await website_ops_storage.list_website_ops_messages(conversation_id)
    return {
        "ok": bool(publish.get("ok")),
        "conversation": updated_conversation,
        "messages": messages,
        "monitor": monitor,
        "hermes": hermes,
        "publish": publish,
        "payload": payload,
    }


async def create_operator_message(project_id: int, message: str, locale: str = "zh") -> dict:
    locale = _normalize_website_ops_locale(locale)
    project = await storage.get_project(project_id)
    if not project:
        return {"ok": False, "error": "Project not found."}
    conversation = await website_ops_storage.create_website_ops_conversation(
        project_id,
        f"OpenCMO Agent request {date.today().isoformat()}",
        "用户与 OpenCMO Agent 直连对话" if locale == "zh" else "Direct OpenCMO Agent conversation",
    )
    conversation_id = int(conversation["id"])
    await website_ops_storage.add_website_ops_message(
        conversation_id,
        project_id,
        role="user",
        agent="User",
        content=message,
        metadata={"channel": "direct_operator"},
    )
    goal = (await get_goal(project_id)).get("goal")
    target_site = os.environ.get("OPENCMO_WEBSITE_OPS_SITE", "zhangxiaojiang.com")
    prompt = f"""
You are OpenCMO Agent, the single user-facing website operations assistant for {target_site}.
The user only talks with OpenCMO Agent. Do not frame this as an agent group chat, do not introduce Hermes as a separate participant, and do not expose internal handoffs.
{_format_goal_for_prompt(goal)}

User request:
{message}

Respond in Chinese as OpenCMO Agent. Be concise and operational. If a website-cli action should run, name the action and payload in JSON.
""".strip() if locale == "zh" else f"""
You are OpenCMO Agent, the single user-facing website operations assistant for {target_site}.
The user only talks with OpenCMO Agent. Do not frame this as an agent group chat, do not introduce Hermes as a separate participant, and do not expose internal handoffs.
{_format_goal_for_prompt(goal)}

User request:
{message}

Respond in English as OpenCMO Agent. Be concise and operational. If a website-cli action should run, name the action and payload in JSON.
""".strip()
    hermes = await execute_passthrough("hermes_oneshot", {"prompt": prompt, "timeout": 120}, timeout=150)
    hermes_text = _text_from_bridge(hermes)
    await website_ops_storage.add_website_ops_message(
        conversation_id,
        project_id,
        role="assistant",
        agent="OpenCMO Agent",
        content=hermes_text or "OpenCMO Agent returned no text.",
        metadata={"ok": bool(hermes.get("ok")) if isinstance(hermes, dict) else False, "channel": "direct_operator", "upstream": "hermes_oneshot"},
    )
    await website_ops_storage.update_website_ops_conversation(
        conversation_id,
        status="completed" if hermes.get("ok") else "failed",
        summary=("OpenCMO Agent 已回复" if locale == "zh" else "OpenCMO Agent answered") if hermes.get("ok") else ("OpenCMO Agent 请求失败" if locale == "zh" else "OpenCMO Agent request failed"),
    )
    return {
        "ok": bool(hermes.get("ok")),
        "conversation": await website_ops_storage.get_website_ops_conversation(conversation_id),
        "messages": await website_ops_storage.list_website_ops_messages(conversation_id),
        "hermes": hermes,
    }
