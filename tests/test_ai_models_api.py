"""API checks for platform AI model administration."""

from __future__ import annotations

import asyncio
import json

import pytest
from starlette.requests import Request

from opencmo import storage
from opencmo.web.routers.ai_models import (
    api_v1_create_ai_model,
    api_v1_delete_ai_model,
    api_v1_list_ai_models,
    api_v1_update_ai_model,
)


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "_DB_PATH", tmp_path / "ai_models_api.db", raising=False)
    monkeypatch.setattr(storage, "_SCHEMA_READY_FOR", None, raising=False)


class _AiModelRequest(Request):
    def __init__(self, payload: dict | None = None, *, is_admin: bool = False, query_string: bytes = b""):
        super().__init__({
            "type": "http",
            "method": "POST",
            "path": "/api/v1/ai-models",
            "headers": [],
            "query_string": query_string,
        })
        self._payload = payload or {}
        self.state.current_account = {"id": 1, "name": "Account", "status": "active"}
        self.state.current_user = {"id": 1, "role": "admin" if is_admin else "user"}
        self.state.is_admin = is_admin

    async def json(self):
        return self._payload


def run(coro):
    return asyncio.run(coro)


def _json(response):
    return json.loads(response.body.decode())


def test_ai_model_admin_routes_reject_non_admin_users():
    model_id = run(storage.add_ai_model(role="default", name="Platform", model_id="gpt", api_key="sk-platform"))
    user_request = _AiModelRequest(is_admin=False)

    responses = [
        run(api_v1_list_ai_models(user_request)),
        run(api_v1_create_ai_model(user_request)),
        run(api_v1_update_ai_model(model_id, user_request)),
        run(api_v1_delete_ai_model(model_id, user_request)),
    ]

    assert all(response.status_code == 403 for response in responses)
    assert all(_json(response)["error_code"] == "admin_required" for response in responses)
    assert run(storage.get_ai_model(model_id)) is not None


def test_ai_model_admin_list_masks_api_key_and_can_filter_enabled_models():
    run(storage.add_ai_model(role="default", name="Enabled", model_id="gpt", api_key="sk-enabled", enabled=True))
    run(storage.add_ai_model(role="default", name="Disabled", model_id="gpt-disabled", api_key="sk-disabled", enabled=False))

    response = run(api_v1_list_ai_models(_AiModelRequest(is_admin=True, query_string=b"role=default&enabled_only=1")))

    assert response.status_code == 200
    payload = _json(response)
    assert [row["name"] for row in payload] == ["Enabled"]
    assert payload[0]["api_key_set"] is True
    assert "api_key" not in payload[0]


def test_ai_model_admin_can_create_update_and_delete_model():
    create = run(api_v1_create_ai_model(_AiModelRequest({
        "role": "default",
        "name": "DeepSeek",
        "model_id": "deepseek-chat",
        "api_key": "sk-user",
        "base_url": "https://api.deepseek.com/v1",
        "daily_limit": 25,
    }, is_admin=True)))
    assert create.status_code == 200
    model_id = _json(create)["id"]

    update = run(api_v1_update_ai_model(model_id, _AiModelRequest({"enabled": False, "daily_limit": 10}, is_admin=True)))
    assert update.status_code == 200
    row = run(storage.get_ai_model(model_id))
    assert row["enabled"] is False
    assert row["daily_limit"] == 10

    delete = run(api_v1_delete_ai_model(model_id, _AiModelRequest(is_admin=True)))
    assert delete.status_code == 200
    assert run(storage.get_ai_model(model_id)) is None
