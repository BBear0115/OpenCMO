"""Report API router."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse

from opencmo import storage
from opencmo.background import service as bg_service
from opencmo.background.types import ACTIVE_STATUSES
from opencmo.web.auth import get_request_account_id, get_request_user_id
from opencmo.web.routers.tasks import serialize_background_task

router = APIRouter(prefix="/api/v1")


def _compat_status(status: str) -> str:
    if status in {"queued", "claimed"}:
        return "pending"
    if status == "cancel_requested":
        return "running"
    if status == "cancelled":
        return "failed"
    return status


def _progress_from_events(events: list[dict]) -> list[dict]:
    progress: list[dict] = []
    for event in events:
        if event["event_type"] != "progress":
            continue
        payload = event["payload"] or {}
        if payload:
            progress.append(payload)
            continue
        progress.append(
            {
                "phase": event["phase"],
                "status": event["status"],
                "summary": event["summary"],
            }
        )
    return progress


async def _wait_for_project_report_tasks(project_id: int, timeout_seconds: float = 30.0) -> None:
    deadline = asyncio.get_event_loop().time() + timeout_seconds
    while True:
        tasks = await bg_service.list_tasks(kind="report", limit=200)
        active = [
            task for task in tasks
            if task["project_id"] == project_id and task["status"] in ACTIVE_STATUSES
        ]
        if not active or asyncio.get_event_loop().time() >= deadline:
            return
        await asyncio.sleep(0.1)


@router.get("/projects/{project_id}/reports")
async def api_v1_reports(
    project_id: int,
    request: Request,
    kind: str | None = None,
    audience: str | None = None,
    locale: str | None = None,
):
    account_id = await get_request_account_id(request)
    project = await storage.get_project(project_id, account_id=account_id)
    if not project:
        return JSONResponse({"error": "Not found"}, status_code=404)
    # Removed blocking wait for active report tasks
    return JSONResponse(await storage.list_reports(project_id, kind=kind, audience=audience, locale=locale or "zh"))



@router.get("/projects/{project_id}/reports/latest")
async def api_v1_latest_reports(project_id: int, request: Request, locale: str | None = None):
    account_id = await get_request_account_id(request)
    project = await storage.get_project(project_id, account_id=account_id)
    if not project:
        return JSONResponse({"error": "Not found"}, status_code=404)
    # Removed blocking wait for active report tasks
    return JSONResponse(await storage.get_latest_reports(project_id, locale=locale or "zh"))



@router.get("/reports/{report_id}")
async def api_v1_report_detail(report_id: int, request: Request):
    report = await storage.get_report(report_id)
    if not report:
        return JSONResponse({"error": "Not found"}, status_code=404)
    account_id = await get_request_account_id(request)
    if not await storage.get_project(report["project_id"], account_id=account_id):
        return JSONResponse({"error": "Not found"}, status_code=404)
    return JSONResponse(report)


@router.api_route("/report-assets/{asset_id}.svg", methods=["GET", "HEAD"])
async def api_v1_report_asset(asset_id: str):
    from opencmo.report_charts import get_report_asset_path

    asset_path = get_report_asset_path(asset_id)
    if not asset_path or not asset_path.exists() or not asset_path.is_file():
        return JSONResponse({"error": "Not found"}, status_code=404)
    return FileResponse(asset_path, media_type="image/svg+xml")


@router.post("/projects/{project_id}/reports/{kind}/regenerate")
async def api_v1_regenerate_report(project_id: int, kind: str, request: Request):
    account_id = await get_request_account_id(request)
    project = await storage.get_project(project_id, account_id=account_id)
    if not project:
        return JSONResponse({"error": "Not found"}, status_code=404)
    ok, usage = await storage.check_monthly_report_quota(account_id)
    if not ok:
        return JSONResponse({"error": "monthly_report_quota_exceeded", "usage": usage}, status_code=429)

    body: dict = {}
    try:
        body = await request.json()
    except Exception:
        body = {}
    locale = storage.normalize_report_locale(
        request.query_params.get("locale") or body.get("locale")
    )

    payload: dict = {"project_id": project_id, "kind": kind, "locale": locale}

    task = await bg_service.enqueue_task(
        kind="report",
        project_id=project_id,
        payload=payload,
        dedupe_key=f"report:project:{project_id}:{kind}:{locale}",
    )
    await storage.record_usage_event(
        account_id,
        "report",
        user_id=get_request_user_id(request),
        project_id=project_id,
        metadata={"source": "report_regenerate", "kind": kind, "locale": locale, "task_id": task["task_id"]},
    )

    return JSONResponse({
        "task_id": task["task_id"],
        "project_id": project_id,
        "kind": kind,
        "locale": locale,
        "status": "pending",
    })


@router.get("/reports/tasks/{task_id}")
async def api_v1_report_task(task_id: str, request: Request):
    """Get the status and progress of a report generation task."""
    task = await bg_service.get_task(task_id)
    if task and task["kind"] == "report":
        account_id = await get_request_account_id(request)
        if not task.get("project_id") or not await storage.get_project(task["project_id"], account_id=account_id):
            return JSONResponse({"error": "Task not found"}, status_code=404)
        detail = await serialize_background_task(task)
        return JSONResponse(
            {
                "task_id": detail["task_id"],
                "project_id": detail["project_id"],
                "kind": detail["report_kind"],
                "locale": detail.get("locale"),
                "status": detail["status"],
                "progress": detail["progress"],
                "error": detail["error"],
                "created_at": detail["created_at"],
                "completed_at": detail["completed_at"],
            }
        )
    if not task:
        return JSONResponse({"error": "Task not found"}, status_code=404)
    return JSONResponse({"error": "Task not found"}, status_code=404)


@router.post("/projects/{project_id}/report")
async def api_v1_report(project_id: int, request: Request):
    from opencmo import service
    account_id = await get_request_account_id(request)
    project = await storage.get_project(project_id, account_id=account_id)
    if not project:
        return JSONResponse({"error": "Not found"}, status_code=404)
    ok, usage = await storage.check_monthly_report_quota(account_id)
    if not ok:
        return JSONResponse({"error": "monthly_report_quota_exceeded", "usage": usage}, status_code=429)
    body: dict = {}
    try:
        body = await request.json()
    except Exception:
        body = {}
    locale = storage.normalize_report_locale(
        request.query_params.get("locale") or body.get("locale")
    )
    result = await service.send_project_report(project_id, locale=locale)
    if result["ok"]:
        await storage.record_usage_event(
            account_id,
            "report",
            user_id=get_request_user_id(request),
            project_id=project_id,
            metadata={"source": "report_email", "locale": locale},
        )
        return JSONResponse(result)
    return JSONResponse(result, status_code=500)
