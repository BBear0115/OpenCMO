import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
import sys


import pytest
from starlette.requests import Request

import opencmo
from opencmo import storage
from opencmo.storage import website_ops as website_ops_storage
from opencmo.services import website_ops_service
from opencmo.web.routers.chat import _format_website_ops_chat_response
from opencmo.web.routers.website_ops import api_v1_website_ops_attribution_event, api_v1_website_ops_chat, api_v1_website_ops_wecom_lead


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "_DB_PATH", tmp_path / "test.db", raising=False)
    monkeypatch.setattr(storage, "_SCHEMA_READY_FOR", None, raising=False)




class _WebsiteOpsChatRequest(Request):
    def __init__(self, payload: dict, *, account_id: int | None = None):
        super().__init__({"type": "http", "method": "POST", "path": "/api/v1/projects/1/website-ops/chat", "headers": []})
        self._payload = payload
        self.state.current_account = {"id": account_id, "name": "Account", "status": "active"} if account_id is not None else None
        self.state.current_user = {"id": 1, "role": "user"} if account_id is not None else None
        self.state.is_admin = False

    async def json(self):
        return self._payload

class _WebsiteOpsBodyRequest(Request):
    def __init__(self, payload: dict, *, account_id: int | None = None):
        super().__init__({"type": "http", "method": "POST", "path": "/api/v1/projects/1/website-ops/wecom-leads", "headers": []})
        self._payload = payload
        self.state.current_account = {"id": account_id, "name": "Account", "status": "active"} if account_id is not None else None
        self.state.current_user = {"id": 1, "role": "user"} if account_id is not None else None
        self.state.is_admin = False

    async def json(self):
        return self._payload


async def _seed_test_account(account_id: int) -> None:
    await storage.ensure_db()
    db = await storage.get_db()
    try:
        await db.execute(
            """INSERT OR REPLACE INTO accounts (
                   id, name, plan, status, trial_started_at, trial_ends_at,
                   max_projects, daily_scan_limit, monthly_report_limit
               ) VALUES (?, ?, 'pro', 'active', datetime('now'), '2099-01-01 00:00:00', 10, 100, 20)""",
            (account_id, f"Account {account_id}"),
        )
        await db.commit()
    finally:
        await db.close()

def run(coro):
    return asyncio.run(coro)


def test_website_ops_chat_formatter_tolerates_string_items():
    result = {
        "messages": [
            "OpenCMO 官网运营专家已收到请求。",
            {"role": "assistant", "agent": "OpenCMO Agent", "content": "官网状态正常。"},
        ],
        "actions": [
            '{"action":"monitor_summary","result":"ok"}',
            {"action": "health_check", "result": {"run": {"id": 42, "status": "completed"}}},
        ],
    }

    output = _format_website_ops_chat_response(result)

    assert "OpenCMO 官网运营专家已收到请求。" in output
    assert "官网状态正常。" in output
    assert "monitor_summary" in output
    assert "health_check: completed，run #42" in output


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


def test_website_post_approval_preview_does_not_require_social_publishers():
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))

    from opencmo.services import approval_service

    approval = run(approval_service.create_approval(
        project_id,
        "website_post",
        {"project_id": project_id, "title": "Post", "slug": "post", "body": "Post body"},
        title="Post",
    ))

    assert approval["channel"] == "website"
    assert approval["approval_type"] == "website_post"
    assert approval["preview"]["slug"] == "post"


def test_website_post_approval_rejects_non_numeric_project_id():
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))
    approval = run(storage.create_approval(
        project_id,
        "website",
        "website_post",
        "Post body",
        {
            "project_id": "not-a-number",
            "title": "Post",
            "slug": "post",
            "body": "Post body",
        },
        {"title": "Post", "slug": "post"},
    ))

    from opencmo.services import approval_service

    result = run(approval_service.approve_approval(approval["id"]))

    assert result["ok"] is False
    assert result["error"] == "website_post payload requires numeric project_id."
    stored = run(storage.get_approval(approval["id"]))
    assert stored["status"] == "failed"
    assert stored["publish_result"]["error"] == "website_post payload requires numeric project_id."


def test_default_project_prefers_configured_project(monkeypatch):
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))
    run(storage.ensure_project("Other", "https://example.com", "saas"))
    monkeypatch.setenv("OPENCMO_WEBSITE_OPS_PROJECT_ID", str(project_id))
    monkeypatch.setenv("OPENCMO_WEBSITE_OPS_SITE", "zhangxiaojiang.com")

    result = run(website_ops_service.default_project())

    assert result["ok"] is True
    assert result["project_id"] == project_id
    assert result["target_site"] == "zhangxiaojiang.com"


def test_default_project_falls_back_to_current_account_when_configured_project_is_hidden(monkeypatch):
    run(_seed_test_account(1101))
    run(_seed_test_account(1102))
    configured_project_id = run(storage.ensure_project("Zhang Xiaojiang", "https://zhangxiaojiang.me", "portfolio", account_id=1101))
    account_project_id = run(storage.ensure_project("Xu Quan", "https://xuquan-ai.com", "saas", account_id=1102))
    run(storage.ensure_project("Xu Quan GEO", "https://xuquan-ai.com", "marketing", account_id=1102))
    run(storage.ensure_project("Other Customer", "https://www.sanhuagroup.com/", "infra", account_id=1102))
    monkeypatch.setenv("OPENCMO_WEBSITE_OPS_PROJECT_ID", str(configured_project_id))
    monkeypatch.setenv("OPENCMO_WEBSITE_OPS_SITE", "zhangxiaojiang.me")

    result = run(website_ops_service.default_project(account_id=1102))

    assert result["ok"] is True
    assert result["project_id"] == account_project_id
    assert result["project"]["account_id"] == 1102
    assert result["project"]["url"] == "https://xuquan-ai.com"


def test_upsert_schedule_creates_daily_website_ops_job(monkeypatch):
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))
    sync_job_record = Mock(return_value=True)
    scheduler_stub = SimpleNamespace(sync_job_record=sync_job_record)
    monkeypatch.setitem(sys.modules, "opencmo.scheduler", scheduler_stub)
    monkeypatch.setattr(opencmo, "scheduler", scheduler_stub, raising=False)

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


def test_operator_message_is_direct_business_agent_conversation(monkeypatch):
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))
    captured = {}

    async def fake_passthrough(action, payload, timeout=240):
        captured["prompt"] = payload.get("prompt", "")
        return {"ok": True, "result": {"stdout": "我是 OpenCMO 官网运营专家，已收到你的官网运营要求。"}}

    with patch.object(website_ops_service, "execute_passthrough", new=AsyncMock(side_effect=fake_passthrough)):
        result = run(website_ops_service.create_operator_message(project_id, "只和 OpenCMO 官网运营专家沟通"))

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







def test_failed_update_review_does_not_record_content_or_attribution(monkeypatch):
    monkeypatch.setenv("OPENCMO_WEBSITE_OPS_ENABLED", "1")
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))

    def fake_request_bridge(action, payload, request_id, timeout=240):
        assert action == "publish_post"
        return {"ok": True, "checks": {"bridge": "ok"}, "result": {"stdout": "published"}}

    async def fake_review(project_id_arg, action, payload, bridge_result, operator_request="", locale="zh"):
        return {
            "ok": False,
            "summary": "发布后证据不足",
            "checks": [
                {"name": "bridge_action_ok", "ok": True},
                {"name": "slug_visible_after_update", "ok": False},
            ],
        }

    with patch.object(website_ops_service, "_request_bridge", side_effect=fake_request_bridge), \
         patch.object(website_ops_service, "review_website_update", new=AsyncMock(side_effect=fake_review)):
        result = run(website_ops_service.execute_action(project_id, "publish_post", {"title": "Ghost", "slug": "ghost"}, source="manual"))

    assert result["ok"] is False
    assert result["run"]["status"] == "failed"
    assert run(website_ops_storage.list_content_versions(project_id)) == []
    assert run(website_ops_storage.list_attribution_events(project_id)) == []

def test_review_rejects_publish_without_verifiable_locator(monkeypatch):
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))

    async def fake_passthrough(action, payload, timeout=240):
        if action == "hermes_oneshot":
            return {"ok": True, "result": {"stdout": '{"ok": true, "summary": "looks done", "missing": []}'}}
        return {"ok": True, "result": {"stdout": "site healthy but no new slug evidence"}}

    with patch.object(website_ops_service, "execute_passthrough", new=AsyncMock(side_effect=fake_passthrough)):
        review = run(website_ops_service.review_website_update(
            project_id,
            "publish_post",
            {"title": "No locator"},
            {"ok": True, "result": {"stdout": "published"}},
            operator_request="发布一篇文章",
        ))

    assert review["ok"] is False
    locator_check = next(item for item in review["checks"] if item["name"] == "content_locator_present")
    assert locator_check["ok"] is False


def test_review_rejects_delete_without_slug(monkeypatch):
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))

    async def fake_passthrough(action, payload, timeout=240):
        if action == "hermes_oneshot":
            return {"ok": True, "result": {"stdout": '{"ok": true, "summary": "deleted", "missing": []}'}}
        return {"ok": True, "result": {"stdout": "site healthy"}}

    with patch.object(website_ops_service, "execute_passthrough", new=AsyncMock(side_effect=fake_passthrough)):
        review = run(website_ops_service.review_website_update(
            project_id,
            "delete_post",
            {},
            {"ok": True, "result": {"stdout": "deleted"}},
            operator_request="删除刚才那篇文章",
        ))

    assert review["ok"] is False
    slug_check = next(item for item in review["checks"] if item["name"] == "delete_slug_present")
    assert slug_check["ok"] is False


def test_update_runs_keep_reserved_approval_node(monkeypatch):
    monkeypatch.setenv("OPENCMO_WEBSITE_OPS_ENABLED", "1")
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))

    def fake_request_bridge(action, payload, request_id, timeout=240):
        return {"ok": True, "checks": {"bridge": "ok"}, "result": {"stdout": {"live_url": "https://example.com/new-post"}}}

    async def fake_review(project_id_arg, action, payload, bridge_result, operator_request="", locale="zh"):
        return {"ok": True, "summary": "verified", "checks": [{"name": "bridge_action_ok", "ok": True}]}

    with patch.object(website_ops_service, "_request_bridge", side_effect=fake_request_bridge), \
         patch.object(website_ops_service, "review_website_update", new=AsyncMock(side_effect=fake_review)):
        result = run(website_ops_service.execute_action(project_id, "publish_post", {"slug": "new-post"}, source="manual"))

    assert result["ok"] is True
    run_record = result["run"]
    assert run_record["approval_required"] is False
    assert run_record["approval_status"] == "skipped"
    assert run_record["approval_policy"] == "direct_execution_reserved"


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
            "run": {"id": None, "status": "completed"},
            "review": {"ok": True, "agent": "OpenCMO Website Ops Reviewer", "summary": "verified", "checks": [{"name": "bridge_action_ok", "ok": True}]},
        }

    with patch.object(website_ops_service, "execute_passthrough", new=AsyncMock(side_effect=fake_passthrough)), \
         patch.object(website_ops_service, "execute_action", new=AsyncMock(side_effect=fake_execute_action)):
        result = run(website_ops_service.create_operator_message(project_id, "官网能不能顺手发一条运营小更新，能发就发"))

    assert result["ok"] is True
    assert result["conversation"]["status"] == "completed"
    assert result["actions"][0]["action"] == "publish_post"
    assert any((message.get("metadata") or {}).get("upstream") == "hermes_action_repair" for message in result["messages"])
    assert result["messages"][-1]["agent"] == "OpenCMO Website Ops Reviewer"
    assert result["messages"][-1]["metadata"]["evidence_visible"] is True
    assert "验证依据" in result["messages"][-1]["content"]
    assert "bridge_action_ok" in result["messages"][-1]["content"]





def test_operator_conversation_uses_business_agent_title(monkeypatch):
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))

    async def fake_passthrough(action, payload, timeout=240):
        return {"ok": True, "result": {"stdout": "收到，我会继续检查官网运营状态。"}}

    with patch.object(website_ops_service, "execute_passthrough", new=AsyncMock(side_effect=fake_passthrough)):
        result = run(website_ops_service.create_operator_message(project_id, "检查官网状态"))

    assert result["ok"] is True
    assert result["conversation"]["title"].startswith("OpenCMO 官网运营专家 ")
    assert "OpenCMO Agent request" not in result["conversation"]["title"]
    assert "AI官网智能体" not in result["conversation"]["title"]
    assert result["conversation"]["summary"] == "OpenCMO 官网运营专家已回复"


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


def test_operator_message_without_conversation_id_continues_latest_conversation(monkeypatch):
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))

    async def fake_passthrough(action, payload, timeout=240):
        assert action == "hermes_oneshot"
        return {"ok": True, "result": {"stdout": "收到，我会沿用同一个官网会话继续处理。"}}

    with patch.object(website_ops_service, "execute_passthrough", new=AsyncMock(side_effect=fake_passthrough)):
        first = run(website_ops_service.create_operator_message(project_id, "先检查官网状态"))
        conversation_id = first["conversation"]["id"]
        second = run(website_ops_service.create_operator_message(project_id, "不用新开会话，继续刚才的问题"))

    assert second["ok"] is True
    assert second["conversation"]["id"] == conversation_id
    assert len([message for message in second["messages"] if message["role"] == "user"]) == 2
    assert len(run(website_ops_storage.list_website_ops_conversations(project_id))) == 1


def test_completed_update_records_content_version_and_attribution(monkeypatch):
    monkeypatch.setenv("OPENCMO_WEBSITE_OPS_ENABLED", "1")
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))

    def fake_request_bridge(action, payload, request_id, timeout=240):
        return {"ok": True, "checks": {"bridge": "ok"}, "result": {"stdout": {"live_url": "https://zhangxiaojiang.com/blog/weekly"}}}

    async def fake_review(project_id_arg, action, payload, bridge_result, operator_request="", locale="zh"):
        return {"ok": True, "summary": "verified", "checks": [{"name": "bridge_action_ok", "ok": True}]}

    with patch.object(website_ops_service, "_request_bridge", side_effect=fake_request_bridge), \
         patch.object(website_ops_service, "review_website_update", new=AsyncMock(side_effect=fake_review)):
        result = run(website_ops_service.execute_action(project_id, "publish_post", {"title": "Weekly", "slug": "weekly"}, source="manual"))

    assert result["ok"] is True
    versions = run(website_ops_storage.list_content_versions(project_id))
    events = run(website_ops_storage.list_attribution_events(project_id))
    assert versions[0]["content_ref"] == "weekly"
    assert versions[0]["title"] == "Weekly"
    assert events[0]["event_type"] == "content_update"
    assert events[0]["content_ref"] == "weekly"


def test_attribution_chain_includes_wecom_leads_and_recommendations():
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio"))
    run(website_ops_storage.record_content_version(project_id, content_ref="/faq", title="FAQ", update_source="manual"))
    run(website_ops_storage.record_attribution_event(project_id, event_type="wecom_lead", source="/faq", target="wecom", content_ref="/faq", channel="wecom"))

    events = run(website_ops_storage.list_attribution_events(project_id))
    versions = run(website_ops_storage.list_content_versions(project_id))
    chain = website_ops_service.build_attribution_chain(
        {"background": "x"},
        [],
        {"human": {"count": 3}, "agent": {"count": 1}, "crawler": {"count": 2}},
        versions,
        events,
    )

    assert chain["summary"]["content_versions"] == 1
    assert chain["summary"]["ai_crawler_or_reference"] == 3
    assert chain["summary"]["website_visits"] == 3
    assert chain["summary"]["wecom_leads"] == 1
    assert "wecom_leads" not in chain["missing"]



def test_attribution_event_route_records_ai_crawler_reference_and_visit_events():
    run(_seed_test_account(804))
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio", account_id=804))

    for payload in [
        {"event_type": "crawler_visit", "user_agent": "GPTBot", "page": "/llms.txt", "channel": "openai"},
        {"event_type": "ai_reference", "source": "ChatGPT", "target": "/faq", "content_ref": "/faq", "platform": "chatgpt"},
        {"event_type": "website_visit", "referrer": "https://chat.openai.com/", "url": "/faq", "channel": "ai_referral"},
    ]:
        response = run(api_v1_website_ops_attribution_event(project_id, _WebsiteOpsBodyRequest(payload, account_id=804)))
        assert response.status_code == 200

    events = run(website_ops_storage.list_attribution_events(project_id))
    assert {event["event_type"] for event in events} == {"crawler_visit", "ai_reference", "website_visit"}
    chain = website_ops_service.build_attribution_chain(
        {"background": "x"},
        [],
        {"human": {"count": 0}, "agent": {"count": 0}, "crawler": {"count": 0}},
        [],
        events,
    )
    assert chain["summary"]["ai_crawler_or_reference"] == 2
    assert chain["summary"]["website_visits"] == 1
    assert "ai_crawler_or_reference" not in chain["missing"]
    assert "website_visits" not in chain["missing"]


def test_attribution_event_route_rejects_cross_account_and_invalid_event_type():
    run(_seed_test_account(805))
    run(_seed_test_account(806))
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio", account_id=805))

    cross_account = run(api_v1_website_ops_attribution_event(project_id, _WebsiteOpsBodyRequest({
        "event_type": "crawler_visit",
        "user_agent": "GPTBot",
    }, account_id=806)))
    invalid_type = run(api_v1_website_ops_attribution_event(project_id, _WebsiteOpsBodyRequest({
        "event_type": "unknown",
        "source": "ChatGPT",
    }, account_id=805)))

    assert cross_account.status_code == 404
    assert invalid_type.status_code == 400
    assert run(website_ops_storage.list_attribution_events(project_id)) == []

def test_wecom_lead_route_records_attribution_for_visible_project():
    run(_seed_test_account(701))
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio", account_id=701))

    response = run(api_v1_website_ops_wecom_lead(project_id, _WebsiteOpsBodyRequest({
        "source_page": "/faq",
        "keyword": "GEO",
        "channel": "wecom",
    }, account_id=701)))

    assert response.status_code == 200
    events = run(website_ops_storage.list_attribution_events(project_id))
    assert events[0]["event_type"] == "wecom_lead"
    assert events[0]["source"] == "/faq"
    assert events[0]["channel"] == "wecom"


def test_wecom_lead_route_rejects_cross_account_project():
    run(_seed_test_account(801))
    run(_seed_test_account(802))
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio", account_id=801))

    response = run(api_v1_website_ops_wecom_lead(project_id, _WebsiteOpsBodyRequest({
        "source_page": "/faq",
    }, account_id=802)))

    assert response.status_code == 404


def test_wecom_lead_route_rejects_missing_source_page():
    run(_seed_test_account(803))
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio", account_id=803))

    response = run(api_v1_website_ops_wecom_lead(project_id, _WebsiteOpsBodyRequest({
        "keyword": "GEO",
        "channel": "wecom",
    }, account_id=803)))

    assert response.status_code == 400
    assert run(website_ops_storage.list_attribution_events(project_id)) == []


def test_website_ops_chat_rejects_malformed_conversation_id():
    run(_seed_test_account(901))
    project_id = run(storage.ensure_project("Website", "https://zhangxiaojiang.com", "portfolio", account_id=901))

    response = run(api_v1_website_ops_chat(project_id, _WebsiteOpsChatRequest({
        "message": "继续检查",
        "conversation_id": "not-a-number",
    }, account_id=901)))

    assert response.status_code == 400


def test_website_ops_chat_rejects_cross_project_conversation_id():
    run(_seed_test_account(902))
    first_project = run(storage.ensure_project("Website A", "https://a.example", "portfolio", account_id=902))
    second_project = run(storage.ensure_project("Website B", "https://b.example", "portfolio", account_id=902))
    conversation = run(website_ops_storage.create_website_ops_conversation(first_project, "A", "summary"))

    response = run(api_v1_website_ops_chat(second_project, _WebsiteOpsChatRequest({
        "message": "继续检查",
        "conversation_id": conversation["id"],
    }, account_id=902)))

    assert response.status_code == 404


def test_review_evidence_message_exposes_minimum_verification_basis():
    message = website_ops_service._format_review_evidence_message(
        "publish_post",
        {"slug": "weekly"},
        {"run": {"id": 42, "status": "completed"}},
        {
            "ok": True,
            "summary": "verified",
            "checks": [
                {"name": "bridge_action_ok", "ok": True, "detail": "bridge accepted"},
                {"name": "slug_visible_after_update", "ok": True, "detail": "slug=weekly"},
            ],
            "missing": [],
        },
        "zh",
    )

    assert "官网更新已完成并通过审计" in message
    assert "执行动作：publish_post" in message
    assert "目标定位：weekly" in message
    assert "运行记录：#42（completed）" in message
    assert "验证依据" in message
    assert "bridge_action_ok: 通过" in message
    assert "slug_visible_after_update: 通过" in message
    assert "审计结论：verified" in message
