import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from opencmo import storage
from opencmo.storage import website_ops as website_ops_storage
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



def test_classify_website_ops_audience_splits_human_agent_and_crawler():
    monitor = {
        "ok": True,
        "result": {
            "stdout": "12 total refs (8 external, 2 noise). 5 genuine clicks. 3 suspicious filtered. Latest: ChatGPT referral, Claude agent, Googlebot crawler, Chrome browser."
        },
    }

    result = website_ops_service.classify_website_ops_audience(monitor)

    assert result["ok"] is True
    assert result["confidence"] == "high"
    assert result["human"]["count"] == 5
    assert result["agent"]["count"] >= 2
    assert result["crawler"]["count"] >= 3
    assert "genuine_clicks=5" in result["signals"]


def test_operator_message_is_direct_opencmo_agent_conversation(monkeypatch):
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))
    captured = {}

    async def fake_passthrough(action, payload, timeout=240):
        captured["prompt"] = payload.get("prompt", "")
        return {"ok": True, "result": {"stdout": "我是 OpenCMO Agent，已收到你的官网运营要求。"}}

    with patch.object(website_ops_service, "execute_passthrough", new=AsyncMock(side_effect=fake_passthrough)):
        result = run(website_ops_service.create_operator_message(project_id, "只和 OpenCMO Agent 沟通"))

    assert result["ok"] is True
    assert result["messages"][0]["agent"] == "User"
    assert result["messages"][1]["agent"] == "OpenCMO Agent"
    assert result["messages"][1]["metadata"]["channel"] == "direct_operator"
    assert "Do not frame this as an agent group chat" in captured["prompt"]


def test_operator_update_claim_without_action_is_failed(monkeypatch):
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))

    async def fake_passthrough(action, payload, timeout=240):
        assert action == "hermes_oneshot"
        return {"ok": True, "result": {"stdout": '全部完成，搜索结果已无"瘦子模型屋"。'}}

    with patch.object(website_ops_service, "execute_passthrough", new=AsyncMock(side_effect=fake_passthrough)):
        result = run(website_ops_service.create_operator_message(project_id, "把官网页面提到的，瘦子模型屋改成泉哥说AI"))

    assert result["ok"] is False
    assert result["conversation"]["status"] == "failed"
    assert result["conversation"]["summary"] == "官网更新未验证"
    assert result["messages"][-1]["agent"] == "OpenCMO Website Ops Reviewer"
    assert "不能确认官网已更新" in result["messages"][-1]["content"]


def test_execute_action_fails_run_when_update_review_fails(monkeypatch):
    monkeypatch.setenv("OPENCMO_WEBSITE_OPS_ENABLED", "1")
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))

    def fake_request_bridge(action, payload, request_id, timeout=240):
        assert action == "publish_post"
        return {"ok": True, "checks": {"bridge": "ok"}, "result": {"stdout": "published"}}

    async def fake_review(project_id_arg, action, payload, bridge_result, operator_request="", locale="zh"):
        assert project_id_arg == project_id
        assert action == "publish_post"
        return {"ok": False, "summary": "发布后证据不足", "checks": [{"name": "slug_visible_after_update", "ok": False}]}

    with patch.object(website_ops_service, "_request_bridge", side_effect=fake_request_bridge), \
         patch.object(website_ops_service, "review_website_update", new=AsyncMock(side_effect=fake_review)):
        result = run(website_ops_service.execute_action(project_id, "publish_post", {"slug": "missing-post"}, source="manual"))

    assert result["ok"] is False
    assert result["run"]["status"] == "failed"
    assert result["run"]["checks"]["review"]["summary"] == "发布后证据不足"


def test_operator_status_check_with_negative_update_wording_is_allowed(monkeypatch):
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))

    async def fake_passthrough(action, payload, timeout=240):
        assert action == "hermes_oneshot"
        return {"ok": True, "result": {"stdout": "官网运营健康状态正常，未执行任何更新。"}}

    with patch.object(website_ops_service, "execute_passthrough", new=AsyncMock(side_effect=fake_passthrough)):
        result = run(website_ops_service.create_operator_message(project_id, "请只回复官网运营健康状态，不要执行任何官网更新。"))

    assert result["ok"] is True
    assert result["conversation"]["status"] == "completed"
    assert all(message["agent"] != "OpenCMO Website Ops Reviewer" for message in result["messages"])



def test_delete_review_ignores_backup_snapshot_slug(monkeypatch):
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))

    async def fake_passthrough(action, payload, timeout=240):
        if action == "health_check":
            return {"ok": True, "result": {"stdout": {"live_dir_exists": True}}}
        if action == "list_posts":
            return {"ok": True, "result": {"stdout": {"entries": ["index.html", "opencmo-posts/"]}}}
        if action == "monitor_report":
            return {"ok": True, "result": {"stdout": {"safe_boundary": True}}}
        if action == "hermes_oneshot":
            prompt = payload.get("prompt", "")
            assert '\"name\": \"slug_absent_after_delete\"' in prompt
            assert '\"ok\": true' in prompt
            assert "_opencmo_ops/snapshots/" not in prompt
            return {"ok": True, "result": {"stdout": '{"ok": true, "summary": "deleted", "missing": []}'}}
        raise AssertionError(f"unexpected action: {action}")

    bridge_result = {
        "ok": True,
        "result": {
            "stdout": {
                "deleted": ["/www/wwwroot/xuquan-ai/_opencmo_ops/posts/smoke.md"],
                "backup_dir": "/www/wwwroot/xuquan-ai/_opencmo_ops/snapshots/20260531-before-delete/posts/smoke.md",
            }
        },
    }

    with patch.object(website_ops_service, "execute_passthrough", new=AsyncMock(side_effect=fake_passthrough)):
        result = run(website_ops_service.review_website_update(project_id, "delete_post", {"slug": "smoke"}, bridge_result, operator_request="删除测试文章"))

    assert result["ok"] is True
    assert result["deterministic_ok"] is True



def test_operator_fuzzy_update_repairs_missing_action(monkeypatch):
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))
    calls = []

    async def fake_passthrough(action, payload, timeout=240):
        assert action == "hermes_oneshot"
        calls.append(payload.get("prompt", ""))
        if len(calls) == 1:
            return {"ok": True, "result": {"stdout": "可以，已帮你安排一条官网运营小更新。"}}
        return {
            "ok": True,
            "result": {
                "stdout": (
                    '{"actions":[{"action":"publish_post","payload":'
                    '{"title":"聊天框模糊需求测试","slug":"fuzzy-chat-test",'
                    '"summary":"测试","content":"测试内容","status":"published","author":"OpenCMO"}}]}'
                )
            },
        }

    async def fake_execute_action(project_id_arg, action, payload, source="manual", operator_request=""):
        assert project_id_arg == project_id
        assert action == "publish_post"
        assert payload["slug"] == "fuzzy-chat-test"
        assert source == "direct_operator"
        return {
            "ok": True,
            "run": {"id": 123, "status": "completed"},
            "review": {"ok": True, "agent": "OpenCMO Website Ops Reviewer", "summary": "verified"},
        }

    with patch.object(website_ops_service, "execute_passthrough", new=AsyncMock(side_effect=fake_passthrough)), \
         patch.object(website_ops_service, "execute_action", new=AsyncMock(side_effect=fake_execute_action)):
        result = run(website_ops_service.create_operator_message(project_id, "官网能不能顺手发一条运营小更新，能发就发"))

    assert result["ok"] is True
    assert result["conversation"]["status"] == "completed"
    assert result["actions"][0]["action"] == "publish_post"
    assert any((message.get("metadata") or {}).get("upstream") == "hermes_action_repair" for message in result["messages"])
    assert result["messages"][-1]["agent"] == "OpenCMO Website Ops Reviewer"



def test_operator_message_can_continue_existing_conversation(monkeypatch):
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))

    async def fake_passthrough(action, payload, timeout=240):
        assert action == "hermes_oneshot"
        return {"ok": True, "result": {"stdout": "收到，我会基于上一轮继续处理。"}}

    with patch.object(website_ops_service, "execute_passthrough", new=AsyncMock(side_effect=fake_passthrough)):
        first = run(website_ops_service.create_operator_message(project_id, "先检查官网状态"))
        conversation_id = first["conversation"]["id"]
        second = run(website_ops_service.create_operator_message(project_id, "继续基于刚才的结果说说", conversation_id=conversation_id))

    assert second["ok"] is True
    assert second["conversation"]["id"] == conversation_id
    assert len([message for message in second["messages"] if message["role"] == "user"]) == 2
    assert len(run(website_ops_storage.list_website_ops_conversations(project_id))) == 1
