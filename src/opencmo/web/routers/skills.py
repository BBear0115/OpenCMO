"""Skill publication and management metadata API."""

from __future__ import annotations

import json

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from opencmo import storage
from opencmo.marketing_skills import get_marketing_skill, list_marketing_skills

from opencmo.web.auth import get_current_account, get_request_account_id, request_has_valid_bearer

router = APIRouter(prefix="/api/v1")

_DISABLED_SKILLS_KEY = "OPENCMO_DISABLED_SKILL_IDS"


async def _disabled_skill_ids(account: dict | None) -> set[str]:
    if not account or not account.get("id"):
        return set()
    raw = await storage.get_account_setting(int(account["id"]), _DISABLED_SKILLS_KEY)
    if not raw:
        return set()
    try:
        values = json.loads(raw)
    except json.JSONDecodeError:
        return set()
    if not isinstance(values, list):
        return set()
    return {str(value).strip() for value in values if str(value).strip()}


async def _set_disabled_skill_ids(account: dict, skill_ids: set[str]) -> None:
    clean = sorted({str(skill_id).strip() for skill_id in skill_ids if str(skill_id).strip()})
    if clean:
        await storage.set_account_setting(int(account["id"]), _DISABLED_SKILLS_KEY, json.dumps(clean, ensure_ascii=False))
    else:
        await storage.delete_account_setting(int(account["id"]), _DISABLED_SKILLS_KEY)


def _account_payload(account: dict | None, *, skill_disabled: bool = False) -> dict:
    if not account:
        return {
            "account_id": None,
            "can_manage": False,
            "can_reference_external": False,
            "checks": [{"id": "account", "ok": False, "message": "Account context is required."}],
        }

    is_active = account.get("status") == "active"
    can_reference = is_active and not skill_disabled
    return {
        "account_id": account.get("id"),
        "account_name": account.get("name"),
        "plan": account.get("plan"),
        "enabled": not skill_disabled,
        "can_manage": is_active,
        "can_reference_external": can_reference,
        "checks": [
            {"id": "account_active", "ok": is_active, "message": "Account must be active."},
            {"id": "skill_status", "ok": not skill_disabled, "message": "Skill is enabled for this account." if not skill_disabled else "Skill is disabled for this account."},
            {"id": "reference_contract", "ok": True, "message": "Skill metadata includes stable input, output, and endpoint contracts."},
        ],
    }



async def _skill_account_context(request: Request) -> tuple[dict | None, JSONResponse | None]:
    """Require a logged-in workspace account or an authorized agent bridge."""
    account = get_current_account(request)
    if account:
        return account, None
    if request_has_valid_bearer(request):
        account_id = await get_request_account_id(request)
        return await storage.get_account(account_id), None
    return None, JSONResponse(
        {"error": "Authentication required", "error_code": "auth_required"},
        status_code=401,
    )

def _with_account_context(skill: dict, account: dict | None, disabled_ids: set[str] | None = None) -> dict:
    payload = dict(skill)
    skill_disabled = skill.get("id") in (disabled_ids or set())
    if skill_disabled:
        payload["status"] = "disabled"
    payload["management"] = _account_payload(account, skill_disabled=skill_disabled)
    return payload


@router.get("/skills")
async def api_v1_skills(request: Request):
    """List published OpenCMO skills with account-scoped management checks."""
    account, error = await _skill_account_context(request)
    if error:
        return error
    disabled_ids = await _disabled_skill_ids(account)
    skills = [_with_account_context(skill.to_public_dict(), account, disabled_ids) for skill in list_marketing_skills()]
    return JSONResponse({
        "ok": True,
        "catalog": "opencmo-skills",
        "version": 1,
        "count": len(skills),
        "skills": skills,
    })


@router.get("/skills/manifest")
async def api_v1_skills_manifest(request: Request):
    """Return a standard discovery manifest for external agent workbenches."""
    account, error = await _skill_account_context(request)
    if error:
        return error
    disabled_ids = await _disabled_skill_ids(account)
    account_context = _account_payload(account)
    skills = [skill.to_public_dict() for skill in list_marketing_skills()]
    manifest_skills = []
    for skill in skills:
        endpoint = skill["reference"]["endpoint"]
        invoke_endpoint = f"{endpoint}/invoke"
        skill_disabled = skill["id"] in disabled_ids
        manifest_skills.append({
            "id": skill["id"],
            "name": skill["name"],
            "description": skill["description"],
            "status": "disabled" if skill_disabled else skill["status"],
            "visibility": skill["visibility"],
            "endpoint": endpoint,
            "invoke_endpoint": invoke_endpoint,
            "reference_contract": {
                "detail_endpoint": endpoint,
                "invoke_endpoint": invoke_endpoint,
                "method": "POST",
                "auth": skill["reference"].get("auth", "OpenCMO session or agent bridge credential"),
                "license": skill["reference"].get("license", "MIT"),
                "source_url": skill["reference"].get("source_url", ""),
                "source_commit": skill["reference"].get("source_commit", ""),
                "enabled": not skill_disabled,
            },
            "management": _account_payload(account, skill_disabled=skill_disabled),
            "input_schema": skill["input_schema"],
            "output_schema": skill["output_schema"],
            "quality_checks": skill["quality_checks"],
        })
    return JSONResponse({
        "ok": True,
        "schema": "opencmo.skill_manifest.v1",
        "catalog": "opencmo-skills",
        "version": 1,
        "auth": {
            "required": True,
            "type": "opencmo_session_or_agent_bridge",
            "can_reference_external": account_context["can_reference_external"],
            "checks": account_context["checks"],
        },
        "base_url": str(request.base_url).rstrip("/"),
        "skills": manifest_skills,
    })


@router.get("/skills/{skill_id}")
async def api_v1_skill_detail(skill_id: str, request: Request):
    """Return one published Skill contract for external AI workbench integration."""
    try:
        skill = get_marketing_skill(skill_id)
    except ValueError as exc:
        return JSONResponse({"error": str(exc), "error_code": "skill_not_found"}, status_code=404)

    account, error = await _skill_account_context(request)
    if error:
        return error
    disabled_ids = await _disabled_skill_ids(account)
    payload = _with_account_context(skill.to_public_dict(), account, disabled_ids)
    payload["prompt_contract"] = skill.as_prompt_block()
    return JSONResponse({"ok": True, "skill": payload})


@router.patch("/skills/{skill_id}/management")
async def api_v1_skill_management(skill_id: str, request: Request):
    """Enable or disable a published Skill for the active workspace account."""
    try:
        skill = get_marketing_skill(skill_id)
    except ValueError as exc:
        return JSONResponse({"error": str(exc), "error_code": "skill_not_found"}, status_code=404)

    account, error = await _skill_account_context(request)
    if error:
        return error
    if not account or account.get("status") != "active":
        return JSONResponse({"error": "Active account required", "error_code": "account_inactive"}, status_code=403)

    body = await request.json()
    if not isinstance(body, dict) or not isinstance(body.get("enabled"), bool):
        return JSONResponse({"error": "enabled must be a boolean", "error_code": "invalid_payload"}, status_code=400)

    disabled_ids = await _disabled_skill_ids(account)
    if body["enabled"]:
        disabled_ids.discard(skill.id)
    else:
        disabled_ids.add(skill.id)
    await _set_disabled_skill_ids(account, disabled_ids)

    payload = _with_account_context(skill.to_public_dict(), account, disabled_ids)
    payload["prompt_contract"] = skill.as_prompt_block()
    return JSONResponse({"ok": True, "skill": payload})


@router.post("/skills/{skill_id}/invoke")
async def api_v1_skill_invoke(skill_id: str, request: Request):
    """Build an account-scoped Skill invocation preview for agent/workbench use."""
    try:
        skill = get_marketing_skill(skill_id)
    except ValueError as exc:
        return JSONResponse({"error": str(exc), "error_code": "skill_not_found"}, status_code=404)

    account, error = await _skill_account_context(request)
    if error:
        return error
    if not account or account.get("status") != "active":
        return JSONResponse({"error": "Active account required", "error_code": "account_inactive"}, status_code=403)
    disabled_ids = await _disabled_skill_ids(account)
    if skill.id in disabled_ids:
        return JSONResponse({"error": "Skill is disabled for this account", "error_code": "skill_disabled"}, status_code=403)

    body = await request.json()
    if not isinstance(body, dict):
        return JSONResponse({"error": "payload must be an object", "error_code": "invalid_payload"}, status_code=400)
    brief = str(body.get("brief") or "").strip()
    if not brief:
        return JSONResponse({"error": "brief is required", "error_code": "brief_required"}, status_code=400)
    locale = str(body.get("locale") or "zh").strip().lower() or "zh"
    raw_project_id = body.get("project_id")
    project = None
    if raw_project_id not in (None, ""):
        try:
            project_id = int(raw_project_id)
        except (TypeError, ValueError):
            return JSONResponse({"error": "project_id must be an integer", "error_code": "invalid_project_id"}, status_code=400)
        project = await storage.get_project(project_id, account_id=int(account["id"]))
        if not project:
            return JSONResponse({"error": "Project not found", "error_code": "project_not_found"}, status_code=404)

    skill_payload = _with_account_context(skill.to_public_dict(), account, disabled_ids)
    prompt_contract = skill.as_prompt_block()
    project_context = {
        "id": project.get("id"),
        "brand_name": project.get("brand_name"),
        "url": project.get("url"),
        "category": project.get("category"),
    } if project else None
    invocation = {
        "skill_id": skill.id,
        "project": project_context,
        "locale": locale,
        "brief": brief,
        "prompt": "\n\n".join([
            prompt_contract,
            f"Locale: {locale}",
            f"Project: {project_context or 'No project context supplied'}",
            f"Brief: {brief}",
        ]),
        "output_contract": skill.output_contract.strip(),
        "quality_checks": skill_payload["quality_checks"],
    }
    return JSONResponse({"ok": True, "skill": skill_payload, "invocation": invocation})
