"""Tests for LLM usage logging."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from opencmo import llm, storage


@pytest.fixture
def db(tmp_path):
    db_path = tmp_path / "llm_usage.db"
    with patch.object(storage, "_DB_PATH", db_path),          patch.object(storage, "_SCHEMA_READY_FOR", None):
        yield db_path


async def _seed_account(account_id: int, plan: str = "free_trial") -> None:
    await storage.ensure_db()
    raw = await storage.get_db()
    try:
        await raw.execute(
            """INSERT OR IGNORE INTO accounts (id, name, plan, status, trial_ends_at)
               VALUES (?, ?, ?, 'active', '2099-01-01 00:00:00')""",
            (account_id, f"Account {account_id}", plan),
        )
        await raw.commit()
    finally:
        await raw.close()


@pytest.mark.asyncio
async def test_record_and_list_llm_call_logs(db):
    await _seed_account(123)
    await storage.record_llm_call(
        account_id=123,
        mode="platform_credit",
        provider_source="platform",
        role="default",
        model_id="platform-model",
        status="success",
        prompt_tokens=10,
        completion_tokens=5,
        total_tokens=15,
    )

    rows = await storage.list_llm_call_logs(account_id=123)
    assert len(rows) == 1
    assert rows[0]["account_id"] == 123
    assert rows[0]["mode"] == "platform_credit"
    assert rows[0]["provider_source"] == "platform"
    assert rows[0]["status"] == "success"
    assert rows[0]["total_tokens"] == 15


@pytest.mark.asyncio
async def test_chat_completion_messages_records_success_usage(db):
    await _seed_account(456, plan="pro")
    response = MagicMock()
    response.choices = [MagicMock()]
    response.choices[0].message.content = " ok "
    response.usage = SimpleNamespace(prompt_tokens=7, completion_tokens=3, total_tokens=10)
    client = MagicMock()
    client.chat.completions.create = AsyncMock(return_value=response)

    acct_token = llm.set_current_account_id(456)
    snap_token = llm.set_current_account_settings({"OPENCMO_MODEL_CALL_MODE": "byok"})
    try:
        with patch.object(llm, "get_openai_client", new_callable=AsyncMock, return_value=client),              patch.object(llm, "get_model", new_callable=AsyncMock, return_value="byok-model"):
            result = await llm.chat_completion_messages(
                [{"role": "user", "content": "hello"}],
                role="chat",
            )
    finally:
        llm.reset_current_account_settings(snap_token)
        llm.reset_current_account_id(acct_token)

    assert result == "ok"
    rows = await storage.list_llm_call_logs(account_id=456)
    assert len(rows) == 1
    assert rows[0]["mode"] == "byok"
    assert rows[0]["provider_source"] == "byok"
    assert rows[0]["role"] == "chat"
    assert rows[0]["model_id"] == "byok-model"
    assert rows[0]["status"] == "success"
    assert rows[0]["total_tokens"] == 10


@pytest.mark.asyncio
async def test_chat_completion_messages_records_provider_failure_usage(db):
    await _seed_account(457, plan="pro")
    client = MagicMock()
    client.chat.completions.create = AsyncMock(side_effect=RuntimeError("provider credential expired"))

    acct_token = llm.set_current_account_id(457)
    snap_token = llm.set_current_account_settings({"OPENCMO_MODEL_CALL_MODE": "byok", "OPENAI_API_KEY": "sk-user"})
    try:
        with patch.object(llm, "get_openai_client", new_callable=AsyncMock, return_value=client), \
             patch.object(llm, "get_model", new_callable=AsyncMock, return_value="byok-model"), \
             patch.object(llm, "_call_with_retry", new_callable=AsyncMock, side_effect=RuntimeError("provider credential expired")):
            with pytest.raises(RuntimeError, match="provider credential expired"):
                await llm.chat_completion_messages(
                    [{"role": "user", "content": "hello"}],
                    role="chat",
                )
    finally:
        llm.reset_current_account_settings(snap_token)
        llm.reset_current_account_id(acct_token)

    rows = await storage.list_llm_call_logs(account_id=457)
    assert len(rows) == 1
    assert rows[0]["mode"] == "byok"
    assert rows[0]["provider_source"] == "byok"
    assert rows[0]["role"] == "chat"
    assert rows[0]["model_id"] == "byok-model"
    assert rows[0]["status"] == "failed"
    assert "provider credential expired" in rows[0]["error"]
    assert await storage.get_daily_llm_usage(457) == {"call_count": 1, "failed_count": 1, "total_tokens": 0}


@pytest.mark.asyncio
async def test_failover_records_failed_and_successful_model_attempts(db):
    primary = await storage.add_ai_model(role="default", name="A", model_id="m-a", failover_priority=10)
    backup = await storage.add_ai_model(role="default", name="B", model_id="m-b", failover_priority=20)
    attempts = {"count": 0}

    async def fake_completion(*args, **kwargs):
        attempts["count"] += 1
        if attempts["count"] == 1:
            await storage.record_llm_call(
                account_id=None,
                mode="platform_credit",
                provider_source="ai_model",
                role=kwargs.get("role", "default"),
                model_id=kwargs["model_override"],
                ai_model_id=kwargs.get("ai_model_id"),
                status="failed",
                error="provider failed",
            )
            raise RuntimeError("provider failed")
        await storage.record_llm_call(
            account_id=None,
            mode="platform_credit",
            provider_source="ai_model",
            role=kwargs.get("role", "default"),
            model_id=kwargs["model_override"],
            ai_model_id=kwargs.get("ai_model_id"),
            status="success",
        )
        return "backup"

    with patch.object(llm, "chat_completion_messages", side_effect=fake_completion):
        assert await llm.chat_completion_with_failover("default", system="s", user="u") == "backup"

    rows = await storage.list_llm_call_logs(limit=10)
    by_model = {row["ai_model_id"]: row for row in rows}
    assert by_model[primary]["status"] == "failed"
    assert by_model[backup]["status"] == "success"

@pytest.mark.asyncio
async def test_summarize_llm_usage_groups_by_account_and_mode(db):
    await _seed_account(789)
    await storage.record_llm_call(
        account_id=789,
        mode="platform_credit",
        provider_source="platform",
        role="default",
        model_id="gpt-4o-mini",
        status="success",
        prompt_tokens=11,
        completion_tokens=4,
        total_tokens=15,
    )
    await storage.record_llm_call(
        account_id=789,
        mode="platform_credit",
        provider_source="platform",
        role="default",
        model_id="gpt-4o-mini",
        status="failed",
        error="timeout",
    )

    summary = await storage.summarize_llm_usage(days=7, limit=5)

    assert summary["totals"]["window_days"] == 7
    assert summary["totals"]["total_calls"] == 2
    assert summary["totals"]["failed_calls"] == 1
    assert summary["totals"]["failure_rate"] == 0.5
    assert summary["totals"]["total_tokens"] == 15
    assert len(summary["accounts"]) == 1
    row = summary["accounts"][0]
    assert row["account_id"] == 789
    assert row["account_name"] == "Account 789"
    assert row["mode"] == "platform_credit"
    assert row["provider_source"] == "platform"
    assert row["call_count"] == 2
    assert row["failed_count"] == 1
    assert row["failure_rate"] == 0.5
    assert row["total_tokens"] == 15



@pytest.mark.asyncio
async def test_free_trial_byok_is_blocked_and_recorded(db):
    await _seed_account(901)
    acct_token = llm.set_current_account_id(901)
    snap_token = llm.set_current_account_settings({
        "OPENCMO_MODEL_CALL_MODE": "byok",
        "OPENAI_API_KEY": "sk-user",
    })
    try:
        with pytest.raises(llm.LLMAccessError, match="BYOK model access requires"):
            await llm.chat_completion_messages([{"role": "user", "content": "hello"}], role="chat")
    finally:
        llm.reset_current_account_settings(snap_token)
        llm.reset_current_account_id(acct_token)

    rows = await storage.list_llm_call_logs(account_id=901)
    assert rows[0]["status"] == "failed"
    assert rows[0]["mode"] == "byok"
    assert "BYOK model access requires" in rows[0]["error"]


@pytest.mark.asyncio
async def test_free_trial_platform_credit_daily_quota_is_blocked(db, monkeypatch):
    await _seed_account(902)
    monkeypatch.setenv("OPENCMO_FREE_DAILY_LLM_TOKENS", "10")
    await storage.record_llm_call(
        account_id=902,
        mode="platform_credit",
        provider_source="platform",
        role="chat",
        model_id="platform-model",
        status="success",
        total_tokens=10,
    )
    acct_token = llm.set_current_account_id(902)
    snap_token = llm.set_current_account_settings({"OPENCMO_MODEL_CALL_MODE": "platform_credit"})
    try:
        with pytest.raises(llm.LLMAccessError, match="daily token quota exceeded"):
            await llm.chat_completion_messages([{"role": "user", "content": "hello"}], role="chat", model_override="platform-model")
    finally:
        llm.reset_current_account_settings(snap_token)
        llm.reset_current_account_id(acct_token)

    rows = await storage.list_llm_call_logs(account_id=902)
    assert rows[0]["status"] == "failed"
    assert "daily token quota exceeded" in rows[0]["error"]


@pytest.mark.asyncio
async def test_byok_provider_failure_does_not_affect_other_account_platform_credit_call(db):
    await _seed_account(458, plan="pro")
    await _seed_account(459, plan="free_trial")

    failed_client = MagicMock()
    failed_client.chat.completions.create = AsyncMock(side_effect=RuntimeError("tenant A credential expired"))
    acct_token = llm.set_current_account_id(458)
    snap_token = llm.set_current_account_settings({"OPENCMO_MODEL_CALL_MODE": "byok", "OPENAI_API_KEY": "sk-tenant-a"})
    try:
        with patch.object(llm, "get_openai_client", new_callable=AsyncMock, return_value=failed_client), \
             patch.object(llm, "get_model", new_callable=AsyncMock, return_value="tenant-a-model"), \
             patch.object(llm, "_call_with_retry", new_callable=AsyncMock, side_effect=RuntimeError("tenant A credential expired")):
            with pytest.raises(RuntimeError, match="tenant A credential expired"):
                await llm.chat_completion_messages([{"role": "user", "content": "hello A"}], role="chat")
    finally:
        llm.reset_current_account_settings(snap_token)
        llm.reset_current_account_id(acct_token)

    response = MagicMock()
    response.choices = [MagicMock()]
    response.choices[0].message.content = " platform ok "
    response.usage = SimpleNamespace(prompt_tokens=2, completion_tokens=3, total_tokens=5)
    platform_client = MagicMock()
    platform_client.chat.completions.create = AsyncMock(return_value=response)
    acct_token = llm.set_current_account_id(459)
    snap_token = llm.set_current_account_settings({"OPENCMO_MODEL_CALL_MODE": "platform_credit", "OPENAI_API_KEY": "should-not-be-used"})
    try:
        with patch.object(llm, "get_openai_client", new_callable=AsyncMock, return_value=platform_client), \
             patch.object(llm, "get_model", new_callable=AsyncMock, return_value="platform-model"), \
             patch.object(llm, "_call_with_retry", new_callable=AsyncMock, return_value=response):
            result = await llm.chat_completion_messages([{"role": "user", "content": "hello B"}], role="chat")
    finally:
        llm.reset_current_account_settings(snap_token)
        llm.reset_current_account_id(acct_token)

    assert result == "platform ok"
    tenant_a_rows = await storage.list_llm_call_logs(account_id=458)
    tenant_b_rows = await storage.list_llm_call_logs(account_id=459)
    assert len(tenant_a_rows) == 1
    assert tenant_a_rows[0]["status"] == "failed"
    assert tenant_a_rows[0]["mode"] == "byok"
    assert tenant_a_rows[0]["provider_source"] == "byok"
    assert "tenant A credential expired" in tenant_a_rows[0]["error"]
    assert len(tenant_b_rows) == 1
    assert tenant_b_rows[0]["status"] == "success"
    assert tenant_b_rows[0]["mode"] == "platform_credit"
    assert tenant_b_rows[0]["provider_source"] == "platform"
    assert tenant_b_rows[0]["model_id"] == "platform-model"
    assert tenant_b_rows[0]["total_tokens"] == 5

