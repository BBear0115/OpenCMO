from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from opencmo import storage
from opencmo.services import website_ops_service
from opencmo.storage import website_ops as website_ops_storage
from opencmo.web.auth import get_request_account_id

router = APIRouter(prefix="/api/v1")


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
async def api_v1_website_ops_chat(project_id: int, request: Request):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    body = await request.json()
    message = str(body.get("message") or "").strip()
    locale = str(body.get("locale") or "zh").strip().lower()
    raw_conversation_id = body.get("conversation_id")
    conversation_id = int(raw_conversation_id) if raw_conversation_id not in (None, "") else None
    if not message:
        return JSONResponse({"error": "message is required"}, status_code=400)
    result = await website_ops_service.create_operator_message(project_id, message, locale=locale, conversation_id=conversation_id)
    return JSONResponse(result, status_code=200 if result.get("ok") else 400)


@router.post("/projects/{project_id}/website-ops/runs/{run_id}/rollback")
async def api_v1_website_ops_rollback(project_id: int, run_id: int, request: Request):
    if not await _project_visible(project_id, request):
        return JSONResponse({"error": "Project not found"}, status_code=404)
    result = await website_ops_service.rollback_run(project_id, run_id)
    return JSONResponse(result, status_code=200 if result.get("ok") else 400)
