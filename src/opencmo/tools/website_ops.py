"""Website Ops tool for CMO <-> Hermes collaboration."""

from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

from agents import function_tool

import opencmo.services.website_ops_service as website_ops_service


def _bridge_text(result: dict[str, Any] | None) -> str:
    if not isinstance(result, dict):
        return ""
    bridge_result = result.get("result")
    if not isinstance(bridge_result, dict):
        return ""
    stdout = bridge_result.get("stdout")
    if isinstance(stdout, str):
        return stdout.strip()
    if isinstance(stdout, dict):
        raw = stdout.get("raw")
        if isinstance(raw, str):
            return raw.strip()
        return json.dumps(stdout, ensure_ascii=False)
    if isinstance(stdout, list):
        return json.dumps(stdout, ensure_ascii=False)
    return ""


def _json_from_text(text: str) -> dict[str, Any]:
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
    return base[:80] or f"cmo-hermes-ops-{date.today().isoformat()}"


def _publish_payload(parsed: dict[str, Any], goal: str, monitor_text: str) -> dict[str, Any]:
    today = date.today().isoformat()
    title = str(parsed.get("title") or f"OpenCMO Hermes Website Ops Smoke Test {today}").strip()
    slug = _slugify(str(parsed.get("slug") or f"cmo-hermes-ops-{today}"))
    tags_raw = parsed.get("tags") if isinstance(parsed.get("tags"), list) else []
    tags = [str(tag).strip().lower() for tag in tags_raw if str(tag).strip()][:5]
    if not tags:
        tags = ["opencmo", "hermes", "operations"]
    summary = str(parsed.get("summary") or "OpenCMO CMO agent and Hermes completed a website operations test.").strip()
    body = str(parsed.get("body") or "").strip()
    if not body:
        body = (
            f"# {title}\n\n"
            "This post was generated during an OpenCMO CMO and Hermes website operations smoke test.\n\n"
            f"Goal: {goal}\n\n"
            f"Monitor summary:\n\n{monitor_text or 'No monitor summary returned.'}\n"
        )
    return {
        "title": title,
        "slug": slug,
        "date": today,
        "summary": summary,
        "tags": tags,
        "body": body,
        "overwrite": True,
    }


@function_tool
async def run_website_ops_with_hermes(goal: str, publish: bool = False) -> str:
    """Coordinate website operations with Hermes through the Website Ops bridge.

    Use this when the CMO must operate the official website, talk to Hermes,
    monitor the site, list current posts, or publish an operations post.

    Args:
        goal: The operator goal for Hermes and Website Ops.
        publish: Set true only when the user explicitly asks to publish to the official website.
    """
    bridge = await website_ops_service.bridge_health()
    if not bridge.get("ok"):
        return json.dumps({"ok": False, "stage": "bridge_health", "bridge": bridge}, ensure_ascii=False)

    posts = await website_ops_service.execute_passthrough("list_posts", {}, timeout=60)
    monitor = await website_ops_service.execute_passthrough("monitor_summary", {}, timeout=80)
    posts_text = _bridge_text(posts)
    monitor_text = _bridge_text(monitor)

    if publish:
        prompt = f"""
You are Hermes collaborating with the OpenCMO CMO Agent and Website Ops.
The operator wants to publish an official website operations post.

Goal:
{goal}

Current posts:
{posts_text}

Current monitoring summary:
{monitor_text}

Return only compact JSON with keys: title, slug, summary, tags, body, operator_note.
Write the post in Chinese if the goal is Chinese. The body must be complete Markdown and should mention that this is an OpenCMO/Hermes website operations collaboration smoke test when the goal is a test.
""".strip()
    else:
        prompt = f"""
You are Hermes collaborating with the OpenCMO CMO Agent and Website Ops.

Goal:
{goal}

Current posts:
{posts_text}

Current monitoring summary:
{monitor_text}

Give a concise operations answer with recommended next actions. Do not claim that changes were made unless they were requested.
""".strip()

    hermes = await website_ops_service.execute_passthrough(
        "hermes_oneshot",
        {"prompt": prompt, "timeout": 180},
        timeout=210,
    )
    hermes_text = _bridge_text(hermes)

    response: dict[str, Any] = {
        "ok": bool(hermes.get("ok")) if isinstance(hermes, dict) else False,
        "bridge_ok": bool(bridge.get("ok")),
        "posts_ok": bool(posts.get("ok")) if isinstance(posts, dict) else False,
        "monitor_ok": bool(monitor.get("ok")) if isinstance(monitor, dict) else False,
        "hermes_ok": bool(hermes.get("ok")) if isinstance(hermes, dict) else False,
        "monitor_summary": monitor_text,
        "hermes_response": hermes_text,
    }

    if publish:
        parsed = _json_from_text(hermes_text)
        payload = _publish_payload(parsed, goal, monitor_text)
        default_project = await website_ops_service.default_project()
        project_id = int(default_project.get("project_id") or 0)
        if project_id <= 0:
            response.update({"publish_ok": False, "publish_error": default_project.get("error") or "No Website Ops project"})
            response["ok"] = False
            return json.dumps(response, ensure_ascii=False, indent=2)
        publish_result = await website_ops_service.execute_action(
            project_id,
            "publish_post",
            payload,
            source="cmo_agent",
        )
        response.update(
            {
                "publish_ok": bool(publish_result.get("ok")) if isinstance(publish_result, dict) else False,
                "published_slug": payload["slug"],
                "published_title": payload["title"],
                "publish_result": publish_result,
            }
        )
        response["ok"] = bool(response["hermes_ok"] and response["publish_ok"])

    return json.dumps(response, ensure_ascii=False, indent=2)
