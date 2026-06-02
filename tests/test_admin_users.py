
"""Tests for admin user pagination and search."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from starlette.requests import Request

from opencmo import storage
from opencmo.web.app import api_v1_admin_users


@pytest.fixture
def db(tmp_path):
    db_path = tmp_path / "admin_users.db"
    with patch.object(storage, "_DB_PATH", db_path), patch.object(storage, "_SCHEMA_READY_FOR", None):
        yield db_path


def _admin_request(*, is_admin: bool) -> Request:
    request = Request({"type": "http", "method": "GET", "path": "/api/v1/admin/users", "headers": []})
    request.state.current_user = {"id": 1, "role": "admin" if is_admin else "user"}
    request.state.is_admin = is_admin
    return request


def _json(response):
    import json

    return json.loads(response.body.decode("utf-8"))


async def _insert_user(email: str, name: str, *, last_login_at: str | None = None) -> None:
    await storage.ensure_db()
    raw = await storage.get_db()
    try:
        await raw.execute(
            """INSERT INTO users (email, password_hash, name, role, status, last_login_at)
               VALUES (?, 'hash', ?, 'user', 'active', ?)""",
            (email, name, last_login_at),
        )
        await raw.commit()
    finally:
        await raw.close()


@pytest.mark.asyncio
async def test_list_admin_users_paginates_and_searches(db):
    await _insert_user("alpha@example.com", "Alpha", last_login_at="2099-01-03 00:00:00")
    await _insert_user("beta@example.com", "Beta", last_login_at="2099-01-02 00:00:00")
    await _insert_user("gamma@example.com", "Gamma", last_login_at="2099-01-01 00:00:00")

    first_page = await storage.list_admin_users(page=1, page_size=2)
    second_page = await storage.list_admin_users(page=2, page_size=2)
    search = await storage.list_admin_users(page=1, page_size=20, query="alp")

    assert first_page["total"] >= 3
    assert first_page["total_pages"] >= 2
    assert [user["email"] for user in first_page["users"]] == ["alpha@example.com", "beta@example.com"]
    assert second_page["users"][0]["email"] == "gamma@example.com"
    assert search["total"] == 1
    assert search["users"][0]["name"] == "Alpha"


@pytest.mark.asyncio
async def test_list_admin_users_clamps_page_size_and_normalizes_page(db):
    for index in range(105):
        await _insert_user(f"bulk-{index:03d}@example.com", f"Bulk {index:03d}")

    result = await storage.list_admin_users(page=0, page_size=500)

    assert result["page"] == 1
    assert result["page_size"] == 100
    assert len(result["users"]) == 100
    assert result["total"] >= 105
    assert result["total_pages"] >= 2


@pytest.mark.asyncio
async def test_list_admin_users_searches_email_and_name_case_insensitively(db):
    await _insert_user("case-email@example.com", "No Match")
    await _insert_user("nomatch@example.com", "Case Name")

    email_search = await storage.list_admin_users(query="CASE-EMAIL")
    name_search = await storage.list_admin_users(query="case name")

    assert [user["email"] for user in email_search["users"]] == ["case-email@example.com"]
    assert [user["email"] for user in name_search["users"]] == ["nomatch@example.com"]

@pytest.mark.asyncio
async def test_admin_users_api_requires_admin_context(db):
    await _insert_user("blocked@example.com", "Blocked")

    response = await api_v1_admin_users(_admin_request(is_admin=False))

    assert response.status_code == 403
    assert _json(response)["error"] == "Forbidden"


@pytest.mark.asyncio
async def test_admin_users_api_returns_paginated_search_payload(db):
    await _insert_user("alpha-route@example.com", "Alpha Route", last_login_at="2099-01-03 00:00:00")
    await _insert_user("beta-route@example.com", "Beta Route", last_login_at="2099-01-02 00:00:00")
    await _insert_user("gamma-route@example.com", "Gamma Route", last_login_at="2099-01-01 00:00:00")

    response = await api_v1_admin_users(_admin_request(is_admin=True), page=1, page_size=2, q="route")
    payload = _json(response)

    assert response.status_code == 200
    assert payload["page"] == 1
    assert payload["page_size"] == 2
    assert payload["total"] == 3
    assert payload["total_pages"] == 2
    assert payload["query"] == "route"
    assert [user["email"] for user in payload["users"]] == ["alpha-route@example.com", "beta-route@example.com"]


@pytest.mark.asyncio
async def test_admin_users_api_clamps_page_size_for_view_all(db):
    for index in range(101):
        await _insert_user(f"route-bulk-{index:03d}@example.com", f"Route Bulk {index:03d}")

    response = await api_v1_admin_users(_admin_request(is_admin=True), page=0, page_size=999)
    payload = _json(response)

    assert response.status_code == 200
    assert payload["page"] == 1
    assert payload["page_size"] == 100
    assert len(payload["users"]) == 100
    assert payload["total_pages"] >= 2

