"""Tests for performance route account isolation."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import patch

import pytest
from starlette.requests import Request

from opencmo import storage
from opencmo.web.routers.performance import api_v1_add_manual_tracking, api_v1_performance


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "_DB_PATH", tmp_path / "performance.db", raising=False)
    monkeypatch.setattr(storage, "_SCHEMA_READY_FOR", None, raising=False)


class _BodyRequest(Request):
    def __init__(self, payload: dict | None = None, *, account_id: int):
        super().__init__({"type": "http", "method": "POST", "path": "/", "headers": []})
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


def test_performance_project_read_is_account_scoped():
    run(_seed_account(1))
    run(_seed_account(2))
    project_id = run(storage.ensure_project("Owned", "https://owned.example", "testing", account_id=1))

    response = run(api_v1_performance(project_id, _BodyRequest(account_id=2)))

    assert response.status_code == 404
    assert _json(response)["error"] == "Not found"


def test_manual_tracking_create_is_account_scoped():
    run(_seed_account(1))
    run(_seed_account(2))
    project_id = run(storage.ensure_project("Owned", "https://owned.example", "testing", account_id=1))

    response = run(api_v1_add_manual_tracking(
        project_id,
        _BodyRequest({"url": "https://example.com/post", "platform": "blog"}, account_id=2),
    ))

    assert response.status_code == 404
    assert _json(response)["error"] == "Project not found"
