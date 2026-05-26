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
    bridge, hermes, runs, conversations = await asyncio.gather(
        bridge_health(),
        hermes_health(),
        website_ops_storage.list_website_ops_runs(project_id, limit=10),
        website_ops_storage.list_website_ops_conversations(project_id, limit=5),
    )
    posts = await execute_passthrough("list_posts", {}, timeout=60)
    monitor = await execute_passthrough("monitor_summary", {}, timeout=60)
    return {
        "ok": bool(bridge.get("ok")),
        "bridge": bridge,
        "hermes": hermes,
        "recent_runs": runs,
        "conversations": conversations,
        "posts": posts,
        "monitor": monitor,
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


def _build_autopilot_prompt(project: dict, monitor_text: str, posts_text: str) -> str:
    today = date.today().isoformat()
    return f"""
You are Hermes collaborating with OpenCMO Website Ops for fully automatic website operations.

Target site: zhangxiaojiang.com
OpenCMO project: {project.get("brand_name") or project.get("url")}
Date: {today}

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
        return payload, "Hermes did not return JSON; published fallback monitor report."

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


async def autopilot_run(project_id: int) -> dict:
    project = await storage.get_project(project_id)
    if not project:
        return {"ok": False, "error": "Project not found."}

    conversation = await website_ops_storage.create_website_ops_conversation(
        project_id,
        f"Website autopilot {date.today().isoformat()}",
        "Monitor to publish automation",
    )
    conversation_id = int(conversation["id"])
    await website_ops_storage.add_website_ops_message(
        conversation_id,
        project_id,
        role="system",
        agent="OpenCMO",
        content="Starting full-auto website operations loop: monitor, ask Hermes, publish, verify.",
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
    prompt = _build_autopilot_prompt(project, monitor_text, posts_text)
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
        content=f"{operator_note}\n\nPrepared publish payload: {payload['title']} ({payload['slug']})",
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
        content="Publish completed and verification checks were recorded." if publish.get("ok") else "Publish failed.",
        metadata={"publish": publish},
    )

    final_status = "completed" if publish.get("ok") else "failed"
    summary = f"Published {payload['slug']}" if publish.get("ok") else "Publish failed"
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
    }


async def create_operator_message(project_id: int, message: str) -> dict:
    project = await storage.get_project(project_id)
    if not project:
        return {"ok": False, "error": "Project not found."}
    conversation = await website_ops_storage.create_website_ops_conversation(
        project_id,
        f"Operator request {date.today().isoformat()}",
        "Manual Website Ops conversation",
    )
    conversation_id = int(conversation["id"])
    await website_ops_storage.add_website_ops_message(
        conversation_id,
        project_id,
        role="user",
        agent="Operator",
        content=message,
    )
    prompt = f"""
You are Hermes working with OpenCMO Website Ops for zhangxiaojiang.com.
The operator asks:
{message}

Respond with a concise operational answer. If an action should be run, name the website-cli action and payload in JSON.
""".strip()
    hermes = await execute_passthrough("hermes_oneshot", {"prompt": prompt, "timeout": 120}, timeout=150)
    hermes_text = _text_from_bridge(hermes)
    await website_ops_storage.add_website_ops_message(
        conversation_id,
        project_id,
        role="assistant",
        agent="Hermes",
        content=hermes_text or "Hermes returned no text.",
        metadata={"ok": bool(hermes.get("ok")) if isinstance(hermes, dict) else False},
    )
    await website_ops_storage.update_website_ops_conversation(
        conversation_id,
        status="completed" if hermes.get("ok") else "failed",
        summary="Operator request answered" if hermes.get("ok") else "Hermes request failed",
    )
    return {
        "ok": bool(hermes.get("ok")),
        "conversation": await website_ops_storage.get_website_ops_conversation(conversation_id),
        "messages": await website_ops_storage.list_website_ops_messages(conversation_id),
        "hermes": hermes,
    }
