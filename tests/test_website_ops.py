import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from opencmo import storage
from opencmo.services import website_ops_service


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "_DB_PATH", tmp_path / "test.db", raising=False)
    monkeypatch.setattr(storage, "_SCHEMA_READY_FOR", None, raising=False)


def run(coro):
    return asyncio.run(coro)


def test_website_ops_autopilot_publishes_and_records_run(monkeypatch):
    monkeypatch.setenv("OPENCMO_WEBSITE_OPS_SITE", "zhangxiaojiang.com")
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))

    async def fake_passthrough(action, payload, timeout=240):
        if action == "monitor_report":
            return {"ok": True, "result": {"stdout": "Site is healthy. Latest blog is older than 7 days."}}
        if action == "list_posts":
            return {"ok": True, "result": {"stdout": [{"title": "Old post", "slug": "old-post"}]}}
        if action == "hermes_oneshot":
            return {
                "ok": True,
                "result": {
                    "stdout": (
                        '{"title":"官网运营周报","slug":"website-ops-weekly",'
                        '"summary":"官网运行正常。","tags":["ops","monitoring"],'
                        '"body":"# 官网运营周报\\n\\n官网运行正常。",'
                        '"operator_note":"Ready for review."}'
                    )
                },
            }
        raise AssertionError(f"unexpected action: {action}")

    async def fake_execute_action(project_id_arg, action, payload, source="manual"):
        assert project_id_arg == project_id
        assert action == "publish_post"
        assert source == "autopilot"
        assert payload["slug"] == "website-ops-weekly"
        return {"ok": True, "run": {"id": None, "backup_ref": "blog-1"}, "bridge": {"ok": True}}

    with patch.object(website_ops_service, "execute_passthrough", new=AsyncMock(side_effect=fake_passthrough)), \
         patch.object(website_ops_service, "execute_action", new=AsyncMock(side_effect=fake_execute_action)) as execute_action:
        result = run(website_ops_service.autopilot_run(project_id))

    assert result["ok"] is True
    assert result["publish"]["ok"] is True
    assert result["payload"]["slug"] == "website-ops-weekly"
    execute_action.assert_awaited_once()


def test_default_project_prefers_configured_project(monkeypatch):
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))
    run(storage.ensure_project("Other", "https://example.com", "saas"))
    monkeypatch.setenv("OPENCMO_WEBSITE_OPS_PROJECT_ID", str(project_id))
    monkeypatch.setenv("OPENCMO_WEBSITE_OPS_SITE", "zhangxiaojiang.com")

    result = run(website_ops_service.default_project())

    assert result["ok"] is True
    assert result["project_id"] == project_id
    assert result["target_site"] == "zhangxiaojiang.com"


def test_upsert_schedule_creates_daily_website_ops_job(monkeypatch):
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))

    with patch("opencmo.scheduler.sync_job_record", return_value=True) as sync_job_record:
        result = run(website_ops_service.upsert_schedule(project_id, cron_expr="0 1 * * *", enabled=True))

    assert result["ok"] is True
    assert result["job"]["project_id"] == project_id
    assert result["job"]["job_type"] == "website_ops"
    assert result["job"]["cron_expr"] == "0 1 * * *"
    assert result["job"]["enabled"] is True
    sync_job_record.assert_called_once()
