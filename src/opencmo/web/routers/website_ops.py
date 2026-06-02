from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import JSONResponse

from opencmo import storage
from opencmo.services import website_ops_service
from opencmo.storage import website_ops as website_ops_storage
from opencmo.web.auth import get_request_account_id

router = APIRouter(prefix="/api/v1")


_ALLOWED_ATTRIBUTION_EVENT_TYPES = {
    "content_update",
    "crawler_visit",
    "ai_reference",
    "website_visit",
    "wecom_lead",
}


def _normalize_attribution_event_body(body: dict) -> tuple[dict | None, str | None]:
    event_type = str(body.get("event_type") or "").strip().lower()
    if event_type not in _ALLOWED_ATTRIBUTION_EVENT_TYPES:
        return None, "event_type must be one of: " + ", ".join(sorted(_ALLOWED_ATTRIBUTION_EVENT_TYPES))
    source = str(body.get("source") or body.get("referrer") or body.get("user_agent") or "").strip()
    target = str(body.get("target") or body.get("url") or body.get("page") or "").strip()
    content_ref = str(body.get("content_ref") or body.get("page") or body.get("url") or target or source).strip()
    channel = str(body.get("channel") or body.get("platform") or event_type).strip().lower() or event_type
    if not source and not target and not content_ref:
        return None, "source, target, or content_ref is required"
    metadata = dict(body)
    metadata["event_type"] = event_type
    metadata["channel"] = channel
    return {
        "event_type": event_type,
        "source": source,
        "target": target,
        "content_ref": content_ref,
        "channel": channel,
        "metadata": metadata,
    }, None


async def _project_visible(project_id: int, request: Request) -> bool:
    account_id = await get_request_account_id(request)
    return await storage.get_project(project_id, account_id=account_id) is not None


@router.get("/projects/{project_id}/website-ops/status")
async def api_v1_website_ops_status(project_id: int, request: Request):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    return JSONResponse(await website_ops_service.status(project_id))


@router.get("/projects/{project_id}/website-ops/goal")
async def api_v1_website_ops_goal(project_id: int, request: Request):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    return JSONResponse(await website_ops_service.get_goal(project_id))


@router.put("/projects/{project_id}/website-ops/goal")
async def api_v1_update_website_ops_goal(project_id: int, request: Request):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    body = await request.json()
    result = await website_ops_service.upsert_goal(project_id, body if isinstance(body, dict) else {})
    return JSONResponse(result, status_code=200 if result.get("ok") else 400)



@router.post("/projects/{project_id}/website-ops/goal/draft")
async def api_v1_draft_website_ops_goal(project_id: int, request: Request):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    body = await request.json()
    brief = str(body.get("brief") or "").strip() if isinstance(body, dict) else ""
    locale = str(body.get("locale") or "zh").strip().lower() if isinstance(body, dict) else "zh"
    result = await website_ops_service.draft_goal(project_id, brief, locale=locale)
    return JSONResponse(result, status_code=200 if result.get("ok") else 400)

@router.get("/projects/{project_id}/website-ops/schedule")
async def api_v1_website_ops_schedule(project_id: int, request: Request):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    return JSONResponse(await website_ops_service.get_schedule(project_id))


@router.put("/projects/{project_id}/website-ops/schedule")
async def api_v1_update_website_ops_schedule(project_id: int, request: Request):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    body = await request.json()
    cron_expr = str(body.get("cron_expr") or "0 1 * * *").strip()
    raw_enabled = body.get("enabled", True)
    enabled = str(raw_enabled).strip().lower() not in {"0", "false", "no", "off"}
    locale = str(body.get("locale") or "zh").strip().lower()
    result = await website_ops_service.upsert_schedule(project_id, cron_expr=cron_expr, enabled=enabled, locale=locale)
    return JSONResponse(result, status_code=200 if result.get("ok") else 400)


@router.get("/website-ops/default-project")
async def api_v1_website_ops_default_project(request: Request):
    account_id = await get_request_account_id(request)
    result = await website_ops_service.default_project(account_id=account_id)
    return JSONResponse(result, status_code=200 if result.get("ok") else 404)


@router.get("/projects/{project_id}/website-ops/posts")
async def api_v1_website_ops_posts(project_id: int, request: Request):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    return JSONResponse(await website_ops_service.execute_passthrough("list_posts", {}))


@router.get("/projects/{project_id}/website-ops/runs")
async def api_v1_website_ops_runs(project_id: int, request: Request, limit: int = 50):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    return JSONResponse(await website_ops_storage.list_website_ops_runs(project_id, limit=limit))


@router.get("/projects/{project_id}/website-ops/conversations")
async def api_v1_website_ops_conversations(project_id: int, request: Request, limit: int = 20):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    return JSONResponse(await website_ops_storage.list_website_ops_conversations(project_id, limit=limit))


@router.get("/projects/{project_id}/website-ops/conversations/{conversation_id}/messages")
async def api_v1_website_ops_conversation_messages(project_id: int, conversation_id: int, request: Request):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    conversation = await website_ops_storage.get_website_ops_conversation(conversation_id)
    if not conversation or int(conversation["project_id"]) != int(project_id):
        return JSONResponse({"error": "Conversation not found"}, status_code=404)
    return JSONResponse(await website_ops_storage.list_website_ops_messages(conversation_id))


@router.get("/projects/{project_id}/website-ops/monitor")
async def api_v1_website_ops_monitor(project_id: int, request: Request):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    return JSONResponse(await website_ops_service.execute_passthrough("monitor_stats", {}))


@router.post("/projects/{project_id}/website-ops/attribution-events")
async def api_v1_website_ops_attribution_event(project_id: int, request: Request):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    body = await request.json()
    if not isinstance(body, dict):
        return JSONResponse({"error": "payload must be an object"}, status_code=400)
    normalized, error = _normalize_attribution_event_body(body)
    if error or normalized is None:
        return JSONResponse({"error": error or "invalid attribution event"}, status_code=400)
    event = await website_ops_storage.record_attribution_event(project_id, **normalized)
    return JSONResponse({"ok": True, "event": event})


@router.post("/projects/{project_id}/website-ops/wecom-leads")
async def api_v1_website_ops_wecom_lead(project_id: int, request: Request):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    body = await request.json()
    if not isinstance(body, dict):
        return JSONResponse({"error": "payload must be an object"}, status_code=400)
    source = str(body.get("source") or body.get("source_page") or body.get("content_ref") or "").strip()
    if not source:
        return JSONResponse({"error": "source_page is required"}, status_code=400)
    content_ref = str(body.get("content_ref") or source).strip()
    channel = str(body.get("channel") or "wecom").strip().lower() or "wecom"
    target = str(body.get("target") or "wecom").strip() or "wecom"
    metadata = dict(body)
    metadata["source_page"] = source
    metadata["channel"] = channel
    event = await website_ops_storage.record_attribution_event(
        project_id,
        event_type="wecom_lead",
        source=source,
        target=target,
        content_ref=content_ref,
        channel=channel,
        metadata=metadata,
    )
    return JSONResponse({"ok": True, "event": event})


@router.post("/projects/{project_id}/website-ops/actions")
async def api_v1_website_ops_action(project_id: int, request: Request):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    body = await request.json()
    action = str(body.get("action", "")).strip()
    payload = body.get("payload") or {}
    source = str(body.get("source") or "manual")
    if not action:
        return JSONResponse({"error": "action is required"}, status_code=400)
    if not isinstance(payload, dict):
        return JSONResponse({"error": "payload must be an object"}, status_code=400)
    result = await website_ops_service.execute_action(project_id, action, payload, source=source)
    return JSONResponse(result, status_code=200 if result.get("ok") else 400)


@router.post("/projects/{project_id}/website-ops/autopilot/run")
async def api_v1_website_ops_autopilot(project_id: int, request: Request):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    body = await request.json()
    locale = str(body.get("locale") or "zh").strip().lower()
    result = await website_ops_service.autopilot_run(project_id, locale=locale)
    return JSONResponse(result, status_code=200 if result.get("ok") else 400)


@router.post("/projects/{project_id}/website-ops/chat")
async def api_v1_website_ops_chat_route(project_id: int, request: Request, background_tasks: BackgroundTasks):
    return await api_v1_website_ops_chat(project_id, request, background_tasks=background_tasks)


async def api_v1_website_ops_chat(project_id: int, request: Request, background_tasks: BackgroundTasks | None = None):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    body = await request.json()
    message = str(body.get("message") or "").strip()
    locale = str(body.get("locale") or "zh").strip().lower()
    raw_conversation_id = body.get("conversation_id")
    conversation_id = None
    if raw_conversation_id not in (None, ""):
        try:
            conversation_id = int(raw_conversation_id)
        except (TypeError, ValueError):
            return JSONResponse({"error": "conversation_id must be an integer"}, status_code=400)
        conversation = await website_ops_storage.get_website_ops_conversation(conversation_id)
        if not conversation or int(conversation["project_id"]) != int(project_id):
            return JSONResponse({"error": "Conversation not found"}, status_code=404)
    if not message:
        return JSONResponse({"error": "message is required"}, status_code=400)
    if bool(body.get("async")):
        if background_tasks is None:
            result = await website_ops_service.create_operator_message(project_id, message, locale=locale, conversation_id=conversation_id)
            return JSONResponse(result, status_code=200 if result.get("ok") else 400)
        background_tasks.add_task(
            website_ops_service.create_operator_message,
            project_id,
            message,
            locale,
            conversation_id,
        )
        return JSONResponse(
            {"ok": True, "accepted": True, "conversation_id": conversation_id},
            status_code=202,
        )
    result = await website_ops_service.create_operator_message(project_id, message, locale=locale, conversation_id=conversation_id)
    return JSONResponse(result, status_code=200 if result.get("ok") else 400)


@router.post("/projects/{project_id}/website-ops/runs/{run_id}/rollback")
async def api_v1_website_ops_rollback(project_id: int, run_id: int, request: Request):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    result = await website_ops_service.rollback_run(project_id, run_id)
    return JSONResponse(result, status_code=200 if result.get("ok") else 400)
