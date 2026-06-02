"""Cross-account route isolation checks for project scoped APIs."""

from __future__ import annotations

import asyncio
import json

import pytest
from starlette.requests import Request

from opencmo import storage
from opencmo.web.routers.blog_gen import api_v1_blog_drafts
from opencmo.web.routers.quick_actions import api_v1_action_feed
from opencmo.web.routers.report import api_v1_latest_reports


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "_DB_PATH", tmp_path / "route_isolation.db", raising=False)
    monkeypatch.setattr(storage, "_SCHEMA_READY_FOR", None, raising=False)


class _RouteRequest(Request):
    def __init__(self, *, account_id: int, method: str = "GET", payload: dict | None = None):
        super().__init__({"type": "http", "method": method, "path": "/", "headers": []})
        self._payload = payload or {}
        self.state.current_account = {"id": account_id, "name": f"Account {account_id}", "status": "active"}
        self.state.current_user = {"id": account_id, "role": "user"}
        self.state.is_admin = False

    async def json(self):
        return self._payload


async def _seed_account(account_id: int) -> None:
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


def _json(response):
    return json.loads(response.body.decode())


def _owned_project() -> int:
    run(_seed_account(1))
    run(_seed_account(2))
    return run(storage.ensure_project("Owned", "https://owned.example", "testing", account_id=1))


def test_latest_reports_is_account_scoped():
    response = run(api_v1_latest_reports(_owned_project(), _RouteRequest(account_id=2)))

    assert response.status_code == 404
    assert _json(response)["error"] == "Not found"


def test_blog_drafts_are_account_scoped():
    response = run(api_v1_blog_drafts(_owned_project(), _RouteRequest(account_id=2)))

    assert response.status_code == 404
    assert _json(response)["error"] == "Not found"


def test_action_feed_is_account_scoped():
    response = run(api_v1_action_feed(_owned_project(), _RouteRequest(account_id=2)))

    assert response.status_code == 404
    assert _json(response)["error"] == "Not found"
