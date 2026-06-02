"""Tests for published Skill metadata endpoints."""

import json

import pytest
from starlette.requests import Request

from opencmo import storage
from opencmo.web.routers.skills import api_v1_skill_detail, api_v1_skill_invoke, api_v1_skill_management, api_v1_skills, api_v1_skills_manifest


class _BodyRequest(Request):
    def __init__(self, payload: dict, account: dict | None = None):
        super().__init__({"type": "http", "method": "POST", "path": "/api/v1/skills/ai_seo/invoke", "headers": []})
        self._payload = payload
        self.state.current_account = account
        self.state.current_user = {"id": 1, "role": "user"} if account else None
        self.state.is_admin = False

    async def json(self):
        return self._payload


def _request(account: dict | None = None) -> Request:
    request = Request({"type": "http", "method": "GET", "path": "/api/v1/skills", "headers": []})
    request.state.current_account = account
    request.state.current_user = {"id": 1, "role": "user"} if account else None
    request.state.is_admin = False
    return request


def _account(plan: str = "pro", status: str = "active") -> dict:
    return {"id": 42, "name": "Skill Account", "plan": plan, "status": status}


async def _seed_account(account_id: int, *, plan: str = "pro", status: str = "active") -> None:
    await storage.ensure_db()
    db = await storage.get_db()
    try:
        await db.execute(
            """INSERT OR REPLACE INTO accounts (
                   id, name, plan, status, trial_started_at, trial_ends_at,
                   max_projects, daily_scan_limit, monthly_report_limit
               ) VALUES (?, ?, ?, ?, datetime('now'), '2099-01-01 00:00:00', 10, 100, 20)""",
            (account_id, f"Account {account_id}", plan, status),
        )
        await db.commit()
    finally:
        await db.close()


def _json(response):
    return json.loads(response.body.decode("utf-8"))


@pytest.mark.asyncio
async def test_skills_catalog_exposes_management_contract():
    resp = await api_v1_skills(_request(_account()))

    assert resp.status_code == 200
    payload = _json(resp)
    assert payload["ok"] is True
    assert payload["catalog"] == "opencmo-skills"
    assert payload["count"] >= 1
    ai_seo = next(skill for skill in payload["skills"] if skill["id"] == "ai_seo")
    assert ai_seo["status"] == "available"
    assert ai_seo["input_schema"]["project_id"]
    assert ai_seo["output_schema"]["contract"]
    assert ai_seo["reference"]["endpoint"] == "/api/v1/skills/ai_seo"
    assert ai_seo["management"]["can_manage"] is True
    assert any(check["id"] == "reference_contract" and check["ok"] for check in ai_seo["management"]["checks"])


@pytest.mark.asyncio
async def test_skill_detail_returns_prompt_contract_and_404():
    resp = await api_v1_skill_detail("content_strategy", _request(_account()))
    missing = await api_v1_skill_detail("not-real", _request(_account()))

    assert resp.status_code == 200
    payload = _json(resp)
    assert payload["ok"] is True
    assert payload["skill"]["id"] == "content_strategy"
    assert "Skill Output Contract" in payload["skill"]["prompt_contract"]
    assert missing.status_code == 404
    assert _json(missing)["error_code"] == "skill_not_found"


@pytest.mark.asyncio
async def test_skills_manifest_supports_external_discovery():
    resp = await api_v1_skills_manifest(_request(_account()))

    assert resp.status_code == 200
    payload = _json(resp)
    assert payload["schema"] == "opencmo.skill_manifest.v1"
    assert payload["auth"]["required"] is True
    assert payload["auth"]["can_reference_external"] is True
    skill = next(item for item in payload["skills"] if item["id"] == "ai_seo")
    assert skill["endpoint"] == "/api/v1/skills/ai_seo"
    assert skill["invoke_endpoint"] == "/api/v1/skills/ai_seo/invoke"
    assert skill["reference_contract"]["detail_endpoint"] == "/api/v1/skills/ai_seo"
    assert skill["reference_contract"]["invoke_endpoint"] == "/api/v1/skills/ai_seo/invoke"
    assert skill["reference_contract"]["method"] == "POST"
    assert skill["reference_contract"]["auth"] == "OpenCMO session or agent bridge credential"
    assert skill["input_schema"]["brief"]
    assert skill["quality_checks"]


@pytest.mark.asyncio
async def test_skills_api_requires_account_context():
    resp = await api_v1_skills(_request())
    detail = await api_v1_skill_detail("ai_seo", _request())
    manifest = await api_v1_skills_manifest(_request())

    assert resp.status_code == 401
    assert detail.status_code == 401
    assert manifest.status_code == 401
    assert _json(resp)["error_code"] == "auth_required"


@pytest.mark.asyncio
async def test_skill_invoke_builds_account_scoped_prompt(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "_DB_PATH", tmp_path / "skills.db", raising=False)
    monkeypatch.setattr(storage, "_SCHEMA_READY_FOR", None, raising=False)
    account = _account()
    await _seed_account(account["id"])
    project_id = await storage.ensure_project("Skill Brand", "https://skill.example", "SaaS", account_id=account["id"])

    resp = await api_v1_skill_invoke("ai_seo", _BodyRequest({
        "project_id": project_id,
        "brief": "Create an answer-engine landing page.",
        "locale": "en",
    }, account))
    payload = _json(resp)

    assert resp.status_code == 200
    assert payload["ok"] is True
    assert payload["skill"]["id"] == "ai_seo"
    assert payload["invocation"]["project"]["brand_name"] == "Skill Brand"
    assert "Skill Output Contract" in payload["invocation"]["prompt"]
    assert "Create an answer-engine landing page." in payload["invocation"]["prompt"]
    assert payload["invocation"]["quality_checks"]


@pytest.mark.asyncio
async def test_skill_invoke_rejects_cross_account_project(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "_DB_PATH", tmp_path / "skills-cross.db", raising=False)
    monkeypatch.setattr(storage, "_SCHEMA_READY_FOR", None, raising=False)
    await _seed_account(99)
    project_id = await storage.ensure_project("Other Brand", "https://other.example", "SaaS", account_id=99)

    resp = await api_v1_skill_invoke("ai_seo", _BodyRequest({
        "project_id": project_id,
        "brief": "Use another account project.",
    }, _account()))

    assert resp.status_code == 404
    assert _json(resp)["error_code"] == "project_not_found"


@pytest.mark.asyncio
async def test_skill_invoke_requires_active_account_and_brief():
    inactive = await api_v1_skill_invoke("ai_seo", _BodyRequest({"brief": "x"}, _account(status="disabled")))
    missing_brief = await api_v1_skill_invoke("ai_seo", _BodyRequest({"brief": " "}, _account()))

    assert inactive.status_code == 403
    assert _json(inactive)["error_code"] == "account_inactive"
    assert missing_brief.status_code == 400
    assert _json(missing_brief)["error_code"] == "brief_required"

@pytest.mark.asyncio
async def test_skill_management_disable_controls_catalog_manifest_and_invoke(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "_DB_PATH", tmp_path / "skills-management.db", raising=False)
    monkeypatch.setattr(storage, "_SCHEMA_READY_FOR", None, raising=False)
    account = _account()
    await _seed_account(account["id"])

    disabled = await api_v1_skill_management("ai_seo", _BodyRequest({"enabled": False}, account))
    assert disabled.status_code == 200
    disabled_payload = _json(disabled)
    assert disabled_payload["skill"]["status"] == "disabled"
    assert disabled_payload["skill"]["management"]["enabled"] is False
    assert disabled_payload["skill"]["management"]["can_reference_external"] is False

    catalog = _json(await api_v1_skills(_request(account)))
    assert next(skill for skill in catalog["skills"] if skill["id"] == "ai_seo")["status"] == "disabled"

    detail = _json(await api_v1_skill_detail("ai_seo", _request(account)))
    assert detail["skill"]["status"] == "disabled"

    manifest = _json(await api_v1_skills_manifest(_request(account)))
    manifest_skill = next(skill for skill in manifest["skills"] if skill["id"] == "ai_seo")
    assert manifest_skill["status"] == "disabled"
    assert manifest_skill["reference_contract"]["enabled"] is False
    assert manifest_skill["management"]["can_reference_external"] is False

    rejected = await api_v1_skill_invoke("ai_seo", _BodyRequest({"brief": "Use this disabled skill."}, account))
    assert rejected.status_code == 403
    assert _json(rejected)["error_code"] == "skill_disabled"

    enabled = await api_v1_skill_management("ai_seo", _BodyRequest({"enabled": True}, account))
    assert enabled.status_code == 200
    assert _json(enabled)["skill"]["management"]["enabled"] is True

    invoked = await api_v1_skill_invoke("ai_seo", _BodyRequest({"brief": "Use this enabled skill."}, account))
    assert invoked.status_code == 200
    assert _json(invoked)["skill"]["management"]["can_reference_external"] is True


@pytest.mark.asyncio
async def test_skill_management_validates_account_and_payload(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "_DB_PATH", tmp_path / "skills-management-invalid.db", raising=False)
    monkeypatch.setattr(storage, "_SCHEMA_READY_FOR", None, raising=False)
    await _seed_account(42)

    missing_account = await api_v1_skill_management("ai_seo", _BodyRequest({"enabled": False}))
    inactive = await api_v1_skill_management("ai_seo", _BodyRequest({"enabled": False}, _account(status="disabled")))
    invalid = await api_v1_skill_management("ai_seo", _BodyRequest({"enabled": "no"}, _account()))

    assert missing_account.status_code == 401
    assert _json(missing_account)["error_code"] == "auth_required"
    assert inactive.status_code == 403
    assert _json(inactive)["error_code"] == "account_inactive"
    assert invalid.status_code == 400
    assert _json(invalid)["error_code"] == "invalid_payload"

