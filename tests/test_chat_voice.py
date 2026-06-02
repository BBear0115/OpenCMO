"""Tests for voice transcript structuring."""

import json

import pytest
from starlette.requests import Request

from opencmo.web.routers.chat import api_v1_chat_voice_structure


class _BodyRequest(Request):
    def __init__(self, payload: dict):
        super().__init__({"type": "http", "method": "POST", "path": "/api/v1/chat/voice/structure", "headers": []})
        self._payload = payload

    async def json(self):
        return self._payload


def _json(response):
    return json.loads(response.body.decode("utf-8"))


@pytest.mark.asyncio
async def test_voice_structure_uses_llm_when_available(monkeypatch):
    async def fake_completion(system, user, **kwargs):
        assert "Do not answer" in system
        assert "Transcript:" in user
        return "请帮我为 OpenCMO 制定知乎内容策略，重点突出 GEO 和官网运营。"

    from opencmo import llm
    monkeypatch.setattr(llm, "chat_completion", fake_completion)

    response = await api_v1_chat_voice_structure(_BodyRequest({
        "locale": "zh",
        "transcript": "嗯就是帮我帮我做一个 OpenCMO 的知乎内容策略啊，重点是 GEO 和官网运营",
    }))
    payload = _json(response)

    assert response.status_code == 200
    assert payload["ok"] is True
    assert payload["fallback"] is False
    assert payload["structured_text"].startswith("请帮我")


@pytest.mark.asyncio
async def test_voice_structure_falls_back_to_local_cleanup(monkeypatch):
    async def fail_completion(*args, **kwargs):
        raise RuntimeError("no model")

    from opencmo import llm
    monkeypatch.setattr(llm, "chat_completion", fail_completion)

    response = await api_v1_chat_voice_structure(_BodyRequest({
        "locale": "zh",
        "transcript": "嗯 就是 帮我 帮我 写 一个 Twitter 帖子 啊",
    }))
    payload = _json(response)

    assert response.status_code == 200
    assert payload["fallback"] is True
    assert "嗯" not in payload["structured_text"]
    assert "啊" not in payload["structured_text"]
    assert "帮我 帮我" not in payload["structured_text"]


@pytest.mark.asyncio
async def test_voice_structure_rejects_empty_transcript():
    response = await api_v1_chat_voice_structure(_BodyRequest({"transcript": "  "}))

    assert response.status_code == 400
    assert _json(response)["error"] == "transcript is required"


@pytest.mark.asyncio
async def test_voice_structure_rejects_overlong_transcript():
    response = await api_v1_chat_voice_structure(_BodyRequest({"transcript": "x" * 8001}))

    assert response.status_code == 400
    assert _json(response)["error"] == "transcript is too long"

