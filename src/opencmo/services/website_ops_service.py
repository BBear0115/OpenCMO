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

UPDATE_ACTIONS = {"publish_post", "edit_post", "delete_post", "restore_backup", "upload_image"}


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
        return {"ok": False, "enabled": False, "error": "Website operations bridge action is disabled."}
    result = await execute_passthrough("hermes_health", {}, timeout=35)
    return {
        "ok": bool(result.get("ok")),
        "enabled": True,
        "stdout": result.get("result", {}).get("stdout") if isinstance(result, dict) else None,
        "stderr": result.get("result", {}).get("stderr") if isinstance(result, dict) else None,
        "error": result.get("error") if isinstance(result, dict) else None,
    }



def _content_ref_from_payload(action: str, payload: dict) -> str:
    for key in ("slug", "post_slug", "path", "url", "page", "content_ref"):
        value = str(payload.get(key) or "").strip()
        if value:
            return value
    return action


def _content_title_from_payload(payload: dict) -> str:
    for key in ("title", "summary", "headline"):
        value = str(payload.get(key) or "").strip()
        if value:
            return value
    return ""


async def _record_update_attribution(project_id: int, run: dict, action: str, payload: dict, source: str, result: dict | None) -> None:
    if action not in UPDATE_ACTIONS:
        return
    content_ref = _content_ref_from_payload(action, payload)
    title = _content_title_from_payload(payload)
    metadata = {"action": action, "payload": payload, "bridge_ok": bool(result.get("ok")) if isinstance(result, dict) else False}
    await website_ops_storage.record_content_version(
        project_id,
        run_id=run.get("id"),
        content_type="llms_txt" if "llms" in content_ref.lower() else ("article" if action == "publish_post" else "page"),
        content_ref=content_ref,
        title=title,
        update_source=source,
        metadata=metadata,
    )
    await website_ops_storage.record_attribution_event(
        project_id,
        run_id=run.get("id"),
        event_type="content_update",
        source=source,
        target=content_ref,
        content_ref=content_ref,
        channel="website_ops",
        metadata=metadata,
    )


def _events_summary(events: list[dict]) -> dict:
    counts: dict[str, int] = {}
    channels: dict[str, int] = {}
    for event in events:
        event_type = str(event.get("event_type") or "unknown")
        channel = str(event.get("channel") or event.get("source") or "unknown")
        counts[event_type] = counts.get(event_type, 0) + 1
        channels[channel] = channels.get(channel, 0) + 1
    return {"counts": counts, "channels": channels}


def build_attribution_chain(goal: dict | None, runs: list[dict], audience_monitor: dict, content_versions: list[dict], events: list[dict]) -> dict:
    latest_content = content_versions[0] if content_versions else None
    latest_lead = next((event for event in events if event.get("event_type") == "wecom_lead"), None)
    latest_reference = next((event for event in events if event.get("event_type") in {"ai_reference", "crawler_visit", "website_visit"}), None)
    update_count = len([run for run in runs if run.get("action") in UPDATE_ACTIONS and run.get("status") == "completed"])
    event_summary = _events_summary(events)
    crawler_count = int(((audience_monitor or {}).get("crawler") or {}).get("count") or event_summary["counts"].get("crawler_visit", 0) or 0)
    agent_count = int(((audience_monitor or {}).get("agent") or {}).get("count") or event_summary["counts"].get("ai_reference", 0) or 0)
    human_count = int(((audience_monitor or {}).get("human") or {}).get("count") or event_summary["counts"].get("website_visit", 0) or 0)
    lead_count = int(event_summary["counts"].get("wecom_lead", 0))
    missing = []
    if not goal:
        missing.append("website_goal")
    if not content_versions:
        missing.append("content_versions")
    if crawler_count <= 0 and agent_count <= 0:
        missing.append("ai_crawler_or_reference")
    if human_count <= 0:
        missing.append("website_visits")
    if lead_count <= 0:
        missing.append("wecom_leads")
    recommendations = []
    if "content_versions" in missing:
        recommendations.append("Publish or update one FAQ, case, service page, or llms.txt entry so attribution has a content source.")
    if "ai_crawler_or_reference" in missing:
        recommendations.append("Enable crawler/referrer logging and keep llms.txt plus FAQ pages discoverable.")
    if "wecom_leads" in missing:
        recommendations.append("Add a WeCom QR/form entry with source page and channel parameters.")
    if not recommendations:
        recommendations.append("Review page/channel contribution and use the strongest source for the next website update.")
    return {
        "ok": True,
        "summary": {
            "content_updates": update_count,
            "content_versions": len(content_versions),
            "ai_crawler_or_reference": crawler_count + agent_count,
            "website_visits": human_count,
            "wecom_leads": lead_count,
        },
        "latest_content": latest_content,
        "latest_reference": latest_reference,
        "latest_lead": latest_lead,
        "events": events[:12],
        "content_versions": content_versions[:8],
        "missing": missing,
        "recommendations": recommendations,
        "loop": "content_update -> ai_crawler/reference -> website_visit -> wecom_lead",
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


def _live_url_from_bridge_result(bridge_result: dict | None) -> str:
    stdout = _bridge_stdout(bridge_result)
    if isinstance(stdout, dict):
        return str(stdout.get("live_url") or "").strip()
    return ""


def _probe_public_url(url: str, timeout: int = 12) -> dict:
    if not url:
        return {"ok": False, "error": "missing_url"}
    req = urllib.request.Request(url, headers={"User-Agent": "OpenCMO Website Ops Reviewer/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(2048)
            status = int(getattr(resp, "status", 0) or resp.getcode() or 0)
            final_url = str(getattr(resp, "url", url) or url)
            return {"ok": 200 <= status < 400, "url": url, "final_url": final_url, "status": status, "sample_bytes": len(body)}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "url": url, "status": int(exc.code), "error": str(exc)}
    except Exception as exc:
        return {"ok": False, "url": url, "error": str(exc)}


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


def _plain_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False)
    except Exception:
        return str(value)


def _extract_replacement_expectations(operator_request: str, payload: dict | None = None) -> list[dict]:
    payload = payload or {}
    expectations: list[dict] = []
    pairs = [
        (payload.get("old_text"), payload.get("new_text")),
        (payload.get("from"), payload.get("to")),
        (payload.get("search"), payload.get("replace")),
        (payload.get("before"), payload.get("after")),
    ]
    for old, new in pairs:
        old_text = str(old or "").strip()
        new_text = str(new or "").strip()
        if old_text and new_text:
            expectations.append({"old": old_text, "new": new_text, "source": "payload"})

    request = str(operator_request or "")
    patterns = [
        r"把(.{1,80}?)(?:改成|改为|换成|替换成)(.{1,80})(?:$|[。；;，,\n])",
        r"将(.{1,80}?)(?:改成|改为|换成|替换成)(.{1,80})(?:$|[。；;，,\n])",
        r"(.{1,80}?)(?:替换为|替换成)(.{1,80})(?:$|[。；;，,\n])",
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, request):
            old_text = match.group(1).strip().strip("'\"`《》“”‘’")
            new_text = match.group(2).strip().strip("'\"`《》“”‘’")
            if old_text and new_text and old_text != new_text:
                expectations.append({"old": old_text, "new": new_text, "source": "operator_request"})
    deduped = []
    seen = set()
    for item in expectations:
        key = (item["old"], item["new"])
        if key not in seen:
            seen.add(key)
            deduped.append(item)
    return deduped


def _looks_like_website_update_request(message: str) -> bool:
    lowered = str(message or "").lower()
    negative_patterns = [
        r"不要.{0,16}(执行|更新|修改|改|发布|删除|上传|上线)",
        r"不(?:要)?执行.{0,12}(官网|网站|页面).{0,12}(更新|修改|改|发布|删除|上传|上线)",
        r"(只|仅).{0,8}(回复|回答|说明|检查|查看)",
        r"do not.{0,40}(update|change|publish|delete|upload|modify)",
    ]
    if any(re.search(pattern, lowered, flags=re.I) for pattern in negative_patterns):
        return False
    update_tokens = ["改", "替换", "更新", "发布", "删除", "新增", "上传", "上线", "修复", "改成", "改为", "change", "replace", "update", "publish", "delete", "upload", "fix"]
    website_tokens = ["官网", "页面", "网站", "html", "llms", "post", "文章", "blog", "website", "page"]
    return any(token in lowered for token in update_tokens) and any(token in lowered for token in website_tokens)


def _extract_action_requests(text: str) -> list[dict]:
    parsed = _json_from_text(text)
    candidates: list[Any] = []
    if isinstance(parsed.get("actions"), list):
        candidates.extend(parsed.get("actions") or [])
    if parsed.get("action"):
        candidates.append(parsed)
    requests: list[dict] = []
    for item in candidates:
        if not isinstance(item, dict):
            continue
        action = str(item.get("action") or "").strip()
        payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
        if action:
            requests.append({"action": action, "payload": payload})
    return requests


def _review_evidence_text(items: list[dict]) -> str:
    chunks = []
    for item in items:
        chunks.append(f"## {item.get('action')} ok={item.get('ok')}\n{_plain_text(item.get('stdout') or item.get('raw') or item)}")
    return "\n\n".join(chunks)


def _without_snapshot_lines(text: str) -> str:
    return "\n".join(line for line in str(text or "").splitlines() if "_opencmo_ops/snapshots/" not in line)


async def review_website_update(project_id: int, action: str, payload: dict, bridge_result: dict | None, *, operator_request: str = "", locale: str = "zh") -> dict:
    if action not in UPDATE_ACTIONS:
        return {"ok": True, "skipped": True, "reason": "not_website_update_action"}
    evidence: list[dict] = []
    public_probe: dict | None = None
    live_url = _live_url_from_bridge_result(bridge_result)
    if live_url and action in {"publish_post", "edit_post"}:
        public_probe = await asyncio.to_thread(_probe_public_url, live_url)
        evidence.append({"action": "public_url_check", "ok": bool(public_probe.get("ok")), "stdout": public_probe, "raw": public_probe})
    for probe_action, probe_payload, probe_timeout in [("health_check", {}, 35), ("list_posts", {}, 60), ("monitor_report", {}, 90)]:
        probe = await execute_passthrough(probe_action, probe_payload, timeout=probe_timeout)
        evidence.append({"action": probe_action, "ok": bool(probe.get("ok")) if isinstance(probe, dict) else False, "stdout": _bridge_stdout(probe) if isinstance(probe, dict) else None, "raw": probe})
    current_evidence_text = _without_snapshot_lines(_review_evidence_text(evidence))
    evidence_text = _review_evidence_text(evidence + [{"action": "bridge_result", "ok": bool(bridge_result.get("ok")) if isinstance(bridge_result, dict) else False, "raw": bridge_result}])
    reviewer_evidence_text = current_evidence_text if action == "delete_post" else evidence_text
    checks: list[dict] = []
    bridge_ok = bool(bridge_result.get("ok")) if isinstance(bridge_result, dict) else False
    checks.append({"name": "bridge_action_ok", "ok": bridge_ok, "detail": "Website bridge reported update action success." if bridge_ok else "Website bridge did not report success."})
    slug = str(payload.get("slug") or payload.get("post_slug") or "").strip()
    if action in {"publish_post", "edit_post"}:
        checks.append({
            "name": "content_locator_present",
            "ok": bool(slug or live_url),
            "detail": f"slug={slug or chr(45)} url={live_url or chr(45)}",
        })
    if slug and action in {"publish_post", "edit_post"}:
        checks.append({"name": "slug_visible_after_update", "ok": slug in evidence_text, "detail": f"slug={slug}"})
    if live_url and action in {"publish_post", "edit_post"}:
        status = public_probe.get("status") if isinstance(public_probe, dict) else None
        checks.append({"name": "public_url_reachable", "ok": bool(public_probe and public_probe.get("ok")), "detail": f"url={live_url} status={status}"})
    if action == "delete_post":
        checks.append({
            "name": "delete_slug_present",
            "ok": bool(slug),
            "detail": f"slug={slug or chr(45)}",
        })
    if slug and action == "delete_post":
        checks.append({"name": "slug_absent_after_delete", "ok": slug not in current_evidence_text, "detail": f"slug={slug}"})
    for item in _extract_replacement_expectations(operator_request, payload):
        old_present = item["old"] in current_evidence_text
        new_present = item["new"] in current_evidence_text
        checks.append({"name": "replacement_visible_after_update", "ok": new_present and not old_present, "detail": f"old={item['old']} old_present={old_present}; new={item['new']} new_present={new_present}"})
    deterministic_ok = all(item["ok"] for item in checks) if checks else bridge_ok
    reviewer_prompt = f"""
You are OpenCMO Website Ops Reviewer. Audit whether the website update was actually completed using only the evidence below.

Operator request:
{operator_request or '-'}

Action: {action}
Payload JSON:
{json.dumps(payload, ensure_ascii=False, indent=2)}

Deterministic checks:
{json.dumps(checks, ensure_ascii=False, indent=2)}

Evidence:
{reviewer_evidence_text[:12000]}

For delete_post, ignore backup/snapshot paths and treat a true slug_absent_after_delete deterministic check as proof the current site no longer contains the slug.
Return compact JSON only: {{"ok": true|false, "summary": "...", "missing": ["..."]}}. If evidence does not prove completion, ok must be false.
""".strip()
    reviewer = await execute_passthrough("hermes_oneshot", {"prompt": reviewer_prompt, "timeout": 120}, timeout=150)
    reviewer_json = _json_from_text(_text_from_bridge(reviewer))
    reviewer_ok = bool(reviewer_json.get("ok")) if reviewer_json else False
    ok = bool(deterministic_ok and reviewer_ok)
    summary = str(reviewer_json.get("summary") or "").strip() if reviewer_json else "Reviewer did not return structured JSON."
    if not summary:
        summary = "官网更新已通过审查。" if ok and locale == "zh" else "Website update review completed."
    return {"ok": ok, "agent": "OpenCMO Website Ops Reviewer", "deterministic_ok": deterministic_ok, "reviewer_ok": reviewer_ok, "summary": summary, "missing": reviewer_json.get("missing", []) if isinstance(reviewer_json.get("missing"), list) else [], "checks": checks, "evidence": evidence, "reviewer": reviewer}


async def execute_action(project_id: int, action: str, payload: dict, source: str = "manual", operator_request: str = "") -> dict:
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
    checks = checks if isinstance(checks, dict) else {}
    ok = bool(isinstance(result, dict) and result.get("ok"))
    review = None
    if ok and action in UPDATE_ACTIONS:
        review = await review_website_update(project_id, action, payload, result, operator_request=operator_request)
        checks["review"] = review
        ok = bool(review.get("ok"))
    backup_ref = _extract_backup_ref(result) if isinstance(result, dict) else ""
    error = "" if ok else str(result.get("error") if isinstance(result, dict) and result.get("error") else (review or result))
    updated = await website_ops_storage.update_website_ops_run(
        run["id"],
        status="completed" if ok else "failed",
        result=result if isinstance(result, dict) else {"raw": result},
        checks=checks,
        backup_ref=backup_ref,
        error=error,
    )
    if ok and updated:
        await _record_update_attribution(project_id, updated, action, payload, source, result if isinstance(result, dict) else None)
    return {"ok": ok, "run": updated, "bridge": result, "review": review}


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
    content_versions, attribution_events = await asyncio.gather(
        website_ops_storage.list_content_versions(project_id, limit=20),
        website_ops_storage.list_attribution_events(project_id, limit=50),
    )
    attribution = build_attribution_chain(goal_result.get("goal") if isinstance(goal_result, dict) else None, runs, audience_monitor, content_versions, attribution_events)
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
        "attribution": attribution,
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
        return payload, "OpenCMO Agent did not return structured content; publishing fallback monitor report."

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
    return payload, str(parsed.get("operator_note") or "OpenCMO Agent generated a publish-ready operations update.").strip()


def _normalize_project_site(url: str | None) -> str:
    value = str(url or "").lower().strip()
    value = value.removeprefix("https://").removeprefix("http://")
    value = value.removeprefix("www.").rstrip("/")
    return value.split("/", 1)[0]


def _preferred_account_project(projects: list[dict]) -> dict | None:
    site_counts: dict[str, int] = {}
    for project in projects:
        site = _normalize_project_site(project.get("url"))
        if site:
            site_counts[site] = site_counts.get(site, 0) + 1
    if not site_counts:
        return None

    dominant_site, dominant_count = max(site_counts.items(), key=lambda item: (item[1], item[0]))
    if dominant_count < 2:
        return None

    matches = [project for project in projects if _normalize_project_site(project.get("url")) == dominant_site]
    return min(matches, key=lambda project: int(project["id"])) if matches else None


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
        # The configured project is a global default. If the current account cannot
        # see it, keep resolving inside that account instead of leaking or failing.

    target_site = os.environ.get("OPENCMO_WEBSITE_OPS_SITE", "zhangxiaojiang.com").lower()
    normalized_target = _normalize_project_site(target_site)
    projects = await storage.list_projects(account_id=account_id)
    for project in projects:
        normalized_url = _normalize_project_site(project.get("url"))
        if normalized_target and normalized_target in normalized_url:
            return {
                "ok": True,
                "project_id": int(project["id"]),
                "target_site": target_site,
                "project": project,
            }

    preferred_project = _preferred_account_project(projects)
    if preferred_project:
        return {
            "ok": True,
            "project_id": int(preferred_project["id"]),
            "target_site": preferred_project.get("url") or target_site,
            "project": preferred_project,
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
        content=("启动全自动官网运营流程：监控、请求 OpenCMO 官网运营专家、发布并验证。" if locale == "zh" else "Starting full-auto website operations loop: monitor, ask the OpenCMO Website Ops Expert, publish, verify."),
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
        agent="OpenCMO Agent",
        content=hermes_text or "OpenCMO Agent returned no text.",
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


def _format_review_evidence_message(action: str, payload: dict, result: dict, review: dict, locale: str) -> str:
    run = result.get("run") if isinstance(result, dict) else None
    run = run if isinstance(run, dict) else {}
    checks = review.get("checks") if isinstance(review, dict) else []
    checks = checks if isinstance(checks, list) else []
    missing = review.get("missing") if isinstance(review, dict) else []
    missing = [str(item) for item in missing] if isinstance(missing, list) else []
    locator = _content_ref_from_payload(action, payload)
    summary = str(review.get("summary") or "").strip() if isinstance(review, dict) else ""
    ok = bool(review.get("ok")) if isinstance(review, dict) else False
    if locale == "zh":
        lines = ["官网更新已完成并通过审计。" if ok else "官网更新未通过审计，未标记为完成。"]
        lines.append(f"执行动作：{action}")
        if locator:
            lines.append(f"目标定位：{locator}")
        if run.get("id"):
            lines.append(f"运行记录：#{run['id']}（{run.get('status') or '-'}）")
        if checks:
            lines.append("验证依据：")
            for check in checks[:6]:
                name = str(check.get("name") or "check")
                state = "通过" if check.get("ok") else "未通过"
                detail = str(check.get("detail") or "").strip()
                lines.append(f"- {name}: {state}" + (f"（{detail}）" if detail else ""))
        if missing:
            lines.append("缺失证据：" + "、".join(missing))
        if summary:
            lines.append(f"审计结论：{summary}")
        return '\n'.join(lines)
    lines = ["Website update completed and passed audit." if ok else "Website update did not pass audit and was not marked complete."]
    lines.append(f"Action: {action}")
    if locator:
        lines.append(f"Target locator: {locator}")
    if run.get("id"):
        lines.append(f"Run record: #{run['id']} ({run.get('status') or '-'})")
    if checks:
        lines.append("Verification evidence:")
        for check in checks[:6]:
            name = str(check.get("name") or "check")
            state = "passed" if check.get("ok") else "failed"
            detail = str(check.get("detail") or "").strip()
            lines.append(f"- {name}: {state}" + (f" ({detail})" if detail else ""))
    if missing:
        lines.append("Missing evidence: " + ", ".join(missing))
    if summary:
        lines.append(f"Audit conclusion: {summary}")
    return '\n'.join(lines)


async def create_operator_message(project_id: int, message: str, locale: str = "zh", conversation_id: int | None = None) -> dict:
    locale = _normalize_website_ops_locale(locale)
    project = await storage.get_project(project_id)
    if not project:
        return {"ok": False, "error": "Project not found."}
    if conversation_id is not None:
        conversation = await website_ops_storage.get_website_ops_conversation(int(conversation_id))
        if not conversation or int(conversation["project_id"]) != int(project_id):
            return {"ok": False, "error": "Conversation not found."}
        conversation_id = int(conversation["id"])
        previous_messages = await website_ops_storage.list_website_ops_messages(conversation_id)
        await website_ops_storage.update_website_ops_conversation(conversation_id, status="running")
    else:
        recent_conversations = await website_ops_storage.list_website_ops_conversations(project_id, limit=1)
        if recent_conversations:
            conversation = recent_conversations[0]
            conversation_id = int(conversation["id"])
            previous_messages = await website_ops_storage.list_website_ops_messages(conversation_id)
            await website_ops_storage.update_website_ops_conversation(conversation_id, status="running")
        else:
            conversation = await website_ops_storage.create_website_ops_conversation(
                project_id,
                (f"OpenCMO 官网运营专家 {date.today().isoformat()}" if locale == "zh" else f"OpenCMO Website Ops Expert {date.today().isoformat()}"),
                "用户与 OpenCMO 官网运营专家持续对话" if locale == "zh" else "Direct OpenCMO Website Ops Expert conversation",
            )
            conversation_id = int(conversation["id"])
            previous_messages = []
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
    context_lines = []
    for item in previous_messages[-12:]:
        agent = str(item.get("agent") or item.get("role") or "message")
        content = str(item.get("content") or "").strip()
        if content:
            context_lines.append(f"{agent}: {content[:1200]}")
    conversation_context = "\n".join(context_lines) if context_lines else "-"
    prompt = f"""
You are OpenCMO Agent, the single user-facing website operations assistant for {target_site}.
The user only talks with OpenCMO Agent. Do not frame this as an agent group chat, do not introduce Hermes as a separate participant, and do not expose internal handoffs.
{_format_goal_for_prompt(goal)}

Conversation so far:
{conversation_context}

User request:
{message}

Respond in Chinese as OpenCMO Agent. Be concise and operational. If the user asks to publish, update, edit, delete, upload, fix, or otherwise change the website, you must include executable JSON in this exact shape: {{"actions":[{{"action":"publish_post|edit_post|delete_post|upload_image|restore_backup","payload":{{...}}}}]}}. For vague publish requests, choose publish_post and generate a concise title, slug, summary, and content from the request.
""".strip() if locale == "zh" else f"""
You are OpenCMO Agent, the single user-facing website operations assistant for {target_site}.
The user only talks with OpenCMO Agent. Do not frame this as an agent group chat, do not introduce Hermes as a separate participant, and do not expose internal handoffs.
{_format_goal_for_prompt(goal)}

Conversation so far:
{conversation_context}

User request:
{message}

Respond in English as OpenCMO Agent. Be concise and operational. If the user asks to publish, update, edit, delete, upload, fix, or otherwise change the website, you must include executable JSON in this exact shape: {{"actions":[{{"action":"publish_post|edit_post|delete_post|upload_image|restore_backup","payload":{{...}}}}]}}. For vague publish requests, choose publish_post and generate a concise title, slug, summary, and content from the request.
""".strip()
    hermes = await execute_passthrough("hermes_oneshot", {"prompt": prompt, "timeout": 120}, timeout=150)
    hermes_text = _text_from_bridge(hermes)
    hermes_ok = bool(hermes.get("ok")) if isinstance(hermes, dict) else False
    await website_ops_storage.add_website_ops_message(
        conversation_id,
        project_id,
        role="assistant",
        agent="OpenCMO Agent",
        content=hermes_text or "OpenCMO Agent returned no text.",
        metadata={"ok": hermes_ok, "channel": "direct_operator", "upstream": "hermes_oneshot"},
    )

    action_requests = _extract_action_requests(hermes_text)
    requested_update = _looks_like_website_update_request(message)
    if requested_update and hermes_ok and not action_requests:
        repair_prompt = f"""
You are OpenCMO Agent action parser for {target_site}.
The previous response did not include executable website actions.
Convert the user request into executable JSON only, with no prose.

Allowed actions: publish_post, edit_post, delete_post, upload_image, restore_backup.
For vague requests to publish or send a website update, use publish_post and infer a concise title, slug, summary, content, status=published, and author=OpenCMO.
For replace/edit requests, use edit_post with the most specific payload possible.

User request:
{message}

Return exactly: {{"actions":[{{"action":"publish_post","payload":{{...}}}}]}}
""".strip()
        repair = await execute_passthrough("hermes_oneshot", {"prompt": repair_prompt, "timeout": 120}, timeout=150)
        repair_text = _text_from_bridge(repair)
        repair_requests = _extract_action_requests(repair_text)
        await website_ops_storage.add_website_ops_message(
            conversation_id,
            project_id,
            role="assistant",
            agent="OpenCMO Agent",
            content=repair_text or "OpenCMO Agent returned no executable action.",
            metadata={"ok": bool(repair.get("ok")) if isinstance(repair, dict) else False, "channel": "direct_operator", "upstream": "hermes_action_repair"},
        )
        if repair_requests:
            action_requests = repair_requests
    action_results = []
    for item in action_requests:
        action = item["action"]
        payload = item["payload"]
        result = await execute_action(project_id, action, payload, source="direct_operator", operator_request=message)
        review = result.get("review") if isinstance(result, dict) else None
        action_results.append({"action": action, "payload": payload, "result": result})
        run_id = result.get("run", {}).get("id") if isinstance(result.get("run"), dict) else None
        await website_ops_storage.add_website_ops_message(
            conversation_id,
            project_id,
            role="tool",
            agent="Executor",
            run_id=run_id,
            content=("官网动作已执行并进入审查。" if locale == "zh" else "Website action executed and reviewed.") if result.get("ok") else ("官网动作执行或审查失败。" if locale == "zh" else "Website action execution or review failed."),
            metadata={"action": action, "payload": payload, "result": result},
        )
        if review is not None:
            await website_ops_storage.add_website_ops_message(
                conversation_id,
                project_id,
                role="assistant",
                agent="OpenCMO Website Ops Reviewer",
                run_id=run_id,
                content=_format_review_evidence_message(action, payload, result, review, locale),
                metadata={"review": review, "evidence_visible": True},
            )

    if requested_update and hermes_ok and not action_requests:
        review = {
            "ok": False,
            "agent": "OpenCMO Website Ops Reviewer",
            "summary": "未检测到可执行 website-cli action，也没有执行后证据；不能确认官网已更新。",
            "missing": ["executable_action", "post_update_evidence"],
        }
        await website_ops_storage.add_website_ops_message(
            conversation_id,
            project_id,
            role="assistant",
            agent="OpenCMO Website Ops Reviewer",
            content=review["summary"] if locale == "zh" else "No executable website-cli action or post-update evidence was found; the website update is not verified.",
            metadata={"review": review, "channel": "direct_operator"},
        )
        final_ok = False
        summary = "官网更新未验证" if locale == "zh" else "Website update not verified"
    else:
        actions_ok = all(item["result"].get("ok") for item in action_results) if action_results else True
        final_ok = bool(hermes_ok and actions_ok)
        if action_results:
            summary = ("官网动作已执行并通过审查" if final_ok else "官网动作审查失败") if locale == "zh" else ("Website actions executed and reviewed" if final_ok else "Website action review failed")
        else:
            summary = ("OpenCMO 官网运营专家已回复" if locale == "zh" else "OpenCMO Website Ops Expert answered") if hermes_ok else ("OpenCMO 官网运营专家请求失败" if locale == "zh" else "OpenCMO Website Ops Expert request failed")

    await website_ops_storage.update_website_ops_conversation(
        conversation_id,
        status="completed" if final_ok else "failed",
        summary=summary,
    )
    return {
        "ok": final_ok,
        "conversation": await website_ops_storage.get_website_ops_conversation(conversation_id),
        "messages": await website_ops_storage.list_website_ops_messages(conversation_id),
        "hermes": hermes,
        "actions": action_results,
    }
