
"""Tests for agent-friendly CLI access."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from opencmo import storage
from opencmo.cli import _run_agent_command


@pytest.fixture
def db(tmp_path):
    db_path = tmp_path / "cli_agent.db"
    with patch.object(storage, "_DB_PATH", db_path), patch.object(storage, "_SCHEMA_READY_FOR", None):
        yield db_path


async def _seed_account(account_id: int, *, plan: str, status: str = "active") -> None:
    await storage.ensure_db()
    raw = await storage.get_db()
    try:
        await raw.execute(
            """INSERT OR REPLACE INTO accounts (
                   id, name, plan, status, trial_started_at, trial_ends_at,
                   max_projects, daily_scan_limit, monthly_report_limit
               ) VALUES (?, ?, ?, ?, datetime('now'), '2099-01-01 00:00:00', 10, 100, 20)""",
            (account_id, f"Account {account_id}", plan, status),
        )
        await raw.commit()
    finally:
        await raw.close()


@pytest.mark.asyncio
async def test_agent_cli_rejects_free_trial_accounts(db, capsys):
    await _seed_account(101, plan="free_trial")

    code = await _run_agent_command(["capabilities", "--account-id", "101"])
    payload = json.loads(capsys.readouterr().out)

    assert code == 2
    assert payload["ok"] is False
    assert payload["error"] == "plan_not_allowed"
    assert "pro" in payload["required_plans"]


@pytest.mark.asyncio
async def test_agent_cli_capabilities_returns_json_for_pro_accounts(db, capsys):
    await _seed_account(102, plan="pro")

    code = await _run_agent_command(["capabilities", "--account-id", "102"])
    payload = json.loads(capsys.readouterr().out)

    assert code == 0
    assert payload["ok"] is True
    assert payload["account"]["id"] == 102
    assert {item["name"] for item in payload["capabilities"]} >= {"capabilities", "status_summary"}
    assert all(item["output"].startswith("JSON object") for item in payload["capabilities"])


@pytest.mark.asyncio
async def test_agent_cli_status_returns_account_scoped_status(db, capsys):
    await _seed_account(103, plan="ultra")
    project_id = await storage.ensure_project("CLI Brand", "https://cli.example", "SaaS", account_id=103)

    code = await _run_agent_command(["status", "--account-id", "103"])
    payload = json.loads(capsys.readouterr().out)

    assert code == 0
    assert payload["ok"] is True
    assert payload["capability"] == "status_summary"
    assert payload["data"]["project_count"] == 1
    assert payload["data"]["projects"][0]["id"] == project_id


@pytest.mark.asyncio
async def test_agent_cli_uses_env_account_id_fallback(db, capsys, monkeypatch):
    await _seed_account(104, plan="enterprise")
    monkeypatch.setenv("OPENCMO_CLI_ACCOUNT_ID", "104")

    code = await _run_agent_command(["capabilities"])
    payload = json.loads(capsys.readouterr().out)

    assert code == 0
    assert payload["ok"] is True
    assert payload["account"]["id"] == 104


@pytest.mark.asyncio
async def test_agent_cli_rejects_inactive_accounts(db, capsys):
    await _seed_account(105, plan="pro", status="disabled")

    code = await _run_agent_command(["capabilities", "--account-id", "105"])
    payload = json.loads(capsys.readouterr().out)

    assert code == 2
    assert payload["ok"] is False
    assert payload["error"] == "account_inactive"


@pytest.mark.asyncio
async def test_agent_cli_help_returns_single_json_contract(capsys):
    code = await _run_agent_command(["help"])
    payload = json.loads(capsys.readouterr().out)

    assert code == 0
    assert payload["ok"] is True
    assert payload["usage"] == "opencmo agent <capabilities|status> --account-id <id>"
    assert payload["output"] == "All agent commands return a single JSON object on stdout."


@pytest.mark.asyncio
async def test_agent_cli_missing_and_invalid_account_errors_are_json(db, capsys):
    code = await _run_agent_command(["capabilities"])
    missing = json.loads(capsys.readouterr().out)

    assert code == 2
    assert missing["ok"] is False
    assert missing["error"] == "missing_account_id"
    assert "OPENCMO_CLI_ACCOUNT_ID" in missing["message"]

    code = await _run_agent_command(["capabilities", "--account-id", "not-a-number"])
    invalid = json.loads(capsys.readouterr().out)

    assert code == 2
    assert invalid["ok"] is False
    assert invalid["error"] == "invalid_account_id"


@pytest.mark.asyncio
async def test_agent_cli_unknown_command_returns_agent_friendly_json(db, capsys):
    await _seed_account(106, plan="pro")

    code = await _run_agent_command(["unknown", "--account-id", "106"])
    payload = json.loads(capsys.readouterr().out)

    assert code == 2
    assert payload["ok"] is False
    assert payload["error"] == "unknown_agent_command"
    assert payload["command"] == "unknown"
    assert payload["available_commands"] == ["capabilities", "status"]

