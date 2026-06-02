"""LLM call usage logging storage."""

from __future__ import annotations

from typing import Any

from opencmo.storage._db import get_db

_SELECT_COLUMNS = (
    "id, account_id, mode, provider_source, role, model_id, ai_model_id, "
    "status, prompt_tokens, completion_tokens, total_tokens, error, created_at"
)


def _row_to_dict(row: Any) -> dict:
    return {
        "id": row[0],
        "account_id": row[1],
        "mode": row[2],
        "provider_source": row[3],
        "role": row[4],
        "model_id": row[5],
        "ai_model_id": row[6],
        "status": row[7],
        "prompt_tokens": row[8],
        "completion_tokens": row[9],
        "total_tokens": row[10],
        "error": row[11],
        "created_at": row[12],
    }


async def record_llm_call(
    *,
    account_id: int | None,
    mode: str,
    provider_source: str,
    role: str = "default",
    model_id: str = "",
    ai_model_id: int | None = None,
    status: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    total_tokens: int = 0,
    error: str = "",
) -> int:
    db = await get_db()
    try:
        cursor = await db.execute(
            """INSERT INTO llm_call_logs (
                account_id, mode, provider_source, role, model_id, ai_model_id,
                status, prompt_tokens, completion_tokens, total_tokens, error
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                account_id,
                mode,
                provider_source,
                role,
                model_id,
                ai_model_id,
                status,
                int(prompt_tokens or 0),
                int(completion_tokens or 0),
                int(total_tokens or 0),
                (error or "")[:1000],
            ),
        )
        await db.commit()
        return int(cursor.lastrowid)
    finally:
        await db.close()


async def list_llm_call_logs(
    *,
    account_id: int | None = None,
    limit: int = 100,
) -> list[dict]:
    clauses: list[str] = []
    params: list[Any] = []
    if account_id is not None:
        clauses.append("account_id = ?")
        params.append(account_id)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    params.append(max(1, min(int(limit), 500)))
    db = await get_db()
    try:
        cursor = await db.execute(
            f"SELECT {_SELECT_COLUMNS} FROM llm_call_logs{where} ORDER BY id DESC LIMIT ?",
            params,
        )
        rows = await cursor.fetchall()
        return [_row_to_dict(row) for row in rows]
    finally:
        await db.close()


async def summarize_llm_usage(days: int = 7, limit: int = 10) -> dict:
    """Return aggregate LLM usage for admin cost and reliability monitoring."""
    window_days = max(1, min(int(days), 90))
    row_limit = max(1, min(int(limit), 50))
    db = await get_db()
    try:
        cursor = await db.execute(
            """SELECT
                   COUNT(*) AS total_calls,
                   SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) AS failed_calls,
                   COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens,
                   COALESCE(SUM(completion_tokens), 0) AS completion_tokens,
                   COALESCE(SUM(total_tokens), 0) AS total_tokens
               FROM llm_call_logs
               WHERE created_at >= datetime('now', ?)""",
            (f"-{window_days} days",),
        )
        totals_row = await cursor.fetchone()
        total_calls = int(totals_row[0] or 0) if totals_row else 0
        failed_calls = int(totals_row[1] or 0) if totals_row else 0
        totals = {
            "window_days": window_days,
            "total_calls": total_calls,
            "failed_calls": failed_calls,
            "failure_rate": (failed_calls / total_calls) if total_calls else 0,
            "prompt_tokens": int(totals_row[2] or 0) if totals_row else 0,
            "completion_tokens": int(totals_row[3] or 0) if totals_row else 0,
            "total_tokens": int(totals_row[4] or 0) if totals_row else 0,
        }

        cursor = await db.execute(
            """SELECT
                   l.account_id,
                   COALESCE(a.name, 'Unassigned') AS account_name,
                   COALESCE(a.plan, '') AS plan,
                   l.mode,
                   l.provider_source,
                   COUNT(*) AS call_count,
                   SUM(CASE WHEN l.status = 'failed' THEN 1 ELSE 0 END) AS failed_count,
                   COALESCE(SUM(l.total_tokens), 0) AS total_tokens,
                   MAX(l.created_at) AS last_called_at
               FROM llm_call_logs l
               LEFT JOIN accounts a ON a.id = l.account_id
               WHERE l.created_at >= datetime('now', ?)
               GROUP BY l.account_id, account_name, plan, l.mode, l.provider_source
               ORDER BY total_tokens DESC, call_count DESC
               LIMIT ?""",
            (f"-{window_days} days", row_limit),
        )
        account_rows = await cursor.fetchall()
        accounts = [
            {
                "account_id": row[0],
                "account_name": row[1],
                "plan": row[2],
                "mode": row[3],
                "provider_source": row[4],
                "call_count": int(row[5] or 0),
                "failed_count": int(row[6] or 0),
                "failure_rate": (int(row[6] or 0) / int(row[5] or 1)) if row[5] else 0,
                "total_tokens": int(row[7] or 0),
                "last_called_at": row[8],
            }
            for row in account_rows
        ]
        return {"totals": totals, "accounts": accounts}
    finally:
        await db.close()


async def get_daily_llm_usage(account_id: int | None) -> dict:
    """Return today's LLM calls/tokens for one account."""
    if account_id is None:
        return {"call_count": 0, "failed_count": 0, "total_tokens": 0}
    db = await get_db()
    try:
        cursor = await db.execute(
            """SELECT
                   COUNT(*) AS call_count,
                   SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) AS failed_count,
                   COALESCE(SUM(total_tokens), 0) AS total_tokens
               FROM llm_call_logs
               WHERE account_id = ?
                 AND created_at >= date('now')""",
            (account_id,),
        )
        row = await cursor.fetchone()
        return {
            "call_count": int(row[0] or 0) if row else 0,
            "failed_count": int(row[1] or 0) if row else 0,
            "total_tokens": int(row[2] or 0) if row else 0,
        }
    finally:
        await db.close()
