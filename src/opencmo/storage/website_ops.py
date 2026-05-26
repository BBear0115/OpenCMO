from __future__ import annotations

import json

from opencmo.storage._db import get_db


async def ensure_website_ops_schema() -> None:
    db = await get_db()
    try:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS website_ops_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL REFERENCES projects(id),
                action TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued',
                source TEXT NOT NULL DEFAULT 'manual',
                payload_json TEXT NOT NULL DEFAULT '{}',
                result_json TEXT NOT NULL DEFAULT '{}',
                backup_ref TEXT NOT NULL DEFAULT '',
                checks_json TEXT NOT NULL DEFAULT '{}',
                error TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                completed_at TEXT
            )
            """
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_website_ops_runs_project_created ON website_ops_runs(project_id, created_at DESC)"
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS website_ops_conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL REFERENCES projects(id),
                title TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'running',
                summary TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_website_ops_conversations_project_updated ON website_ops_conversations(project_id, updated_at DESC)"
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS website_ops_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL REFERENCES website_ops_conversations(id),
                project_id INTEGER NOT NULL REFERENCES projects(id),
                run_id INTEGER REFERENCES website_ops_runs(id),
                role TEXT NOT NULL,
                agent TEXT NOT NULL,
                content TEXT NOT NULL,
                metadata_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_website_ops_messages_conversation_created ON website_ops_messages(conversation_id, created_at, id)"
        )
        await db.commit()
    finally:
        await db.close()


def _row_to_dict(row) -> dict:
    return {
        "id": row[0],
        "project_id": row[1],
        "action": row[2],
        "status": row[3],
        "source": row[4],
        "payload": json.loads(row[5] or "{}"),
        "result": json.loads(row[6] or "{}"),
        "backup_ref": row[7] or "",
        "checks": json.loads(row[8] or "{}"),
        "error": row[9] or "",
        "created_at": row[10],
        "completed_at": row[11],
    }


async def create_website_ops_run(project_id: int, action: str, payload: dict, source: str) -> dict:
    await ensure_website_ops_schema()
    db = await get_db()
    try:
        cursor = await db.execute(
            """
            INSERT INTO website_ops_runs (project_id, action, status, source, payload_json)
            VALUES (?, ?, 'queued', ?, ?)
            """,
            (project_id, action, source, json.dumps(payload, ensure_ascii=False)),
        )
        await db.commit()
        run_id = cursor.lastrowid
    finally:
        await db.close()
    return await get_website_ops_run(run_id)  # type: ignore[arg-type]


async def update_website_ops_run(
    run_id: int,
    *,
    status: str,
    result: dict | None = None,
    checks: dict | None = None,
    backup_ref: str = "",
    error: str = "",
) -> dict | None:
    await ensure_website_ops_schema()
    db = await get_db()
    try:
        await db.execute(
            """
            UPDATE website_ops_runs
               SET status = ?,
                   result_json = ?,
                   checks_json = ?,
                   backup_ref = ?,
                   error = ?,
                   completed_at = CASE WHEN ? IN ('completed', 'failed', 'rolled_back') THEN datetime('now') ELSE completed_at END
             WHERE id = ?
            """,
            (
                status,
                json.dumps(result or {}, ensure_ascii=False),
                json.dumps(checks or {}, ensure_ascii=False),
                backup_ref,
                error,
                status,
                run_id,
            ),
        )
        await db.commit()
    finally:
        await db.close()
    return await get_website_ops_run(run_id)


async def get_website_ops_run(run_id: int) -> dict | None:
    await ensure_website_ops_schema()
    db = await get_db()
    try:
        cursor = await db.execute(
            """
            SELECT id, project_id, action, status, source, payload_json, result_json,
                   backup_ref, checks_json, error, created_at, completed_at
              FROM website_ops_runs WHERE id = ?
            """,
            (run_id,),
        )
        row = await cursor.fetchone()
        return _row_to_dict(row) if row else None
    finally:
        await db.close()


async def list_website_ops_runs(project_id: int, limit: int = 50) -> list[dict]:
    await ensure_website_ops_schema()
    db = await get_db()
    try:
        cursor = await db.execute(
            """
            SELECT id, project_id, action, status, source, payload_json, result_json,
                   backup_ref, checks_json, error, created_at, completed_at
              FROM website_ops_runs
             WHERE project_id = ?
             ORDER BY created_at DESC
             LIMIT ?
            """,
            (project_id, limit),
        )
        rows = await cursor.fetchall()
        return [_row_to_dict(row) for row in rows]
    finally:
        await db.close()


def _conversation_row_to_dict(row) -> dict:
    return {
        "id": row[0],
        "project_id": row[1],
        "title": row[2] or "",
        "status": row[3] or "",
        "summary": row[4] or "",
        "created_at": row[5],
        "updated_at": row[6],
    }


def _message_row_to_dict(row) -> dict:
    return {
        "id": row[0],
        "conversation_id": row[1],
        "project_id": row[2],
        "run_id": row[3],
        "role": row[4],
        "agent": row[5],
        "content": row[6],
        "metadata": json.loads(row[7] or "{}"),
        "created_at": row[8],
    }


async def create_website_ops_conversation(project_id: int, title: str, summary: str = "") -> dict:
    await ensure_website_ops_schema()
    db = await get_db()
    try:
        cursor = await db.execute(
            """
            INSERT INTO website_ops_conversations (project_id, title, summary)
            VALUES (?, ?, ?)
            """,
            (project_id, title, summary),
        )
        await db.commit()
        conversation_id = cursor.lastrowid
    finally:
        await db.close()
    conversation = await get_website_ops_conversation(conversation_id)  # type: ignore[arg-type]
    if conversation is None:
        raise RuntimeError("Website ops conversation was not created")
    return conversation


async def update_website_ops_conversation(
    conversation_id: int,
    *,
    status: str | None = None,
    summary: str | None = None,
) -> dict | None:
    await ensure_website_ops_schema()
    db = await get_db()
    try:
        if status is not None and summary is not None:
            await db.execute(
                """
                UPDATE website_ops_conversations
                   SET status = ?, summary = ?, updated_at = datetime('now')
                 WHERE id = ?
                """,
                (status, summary, conversation_id),
            )
        elif status is not None:
            await db.execute(
                "UPDATE website_ops_conversations SET status = ?, updated_at = datetime('now') WHERE id = ?",
                (status, conversation_id),
            )
        elif summary is not None:
            await db.execute(
                "UPDATE website_ops_conversations SET summary = ?, updated_at = datetime('now') WHERE id = ?",
                (summary, conversation_id),
            )
        await db.commit()
    finally:
        await db.close()
    return await get_website_ops_conversation(conversation_id)


async def get_website_ops_conversation(conversation_id: int) -> dict | None:
    await ensure_website_ops_schema()
    db = await get_db()
    try:
        cursor = await db.execute(
            """
            SELECT id, project_id, title, status, summary, created_at, updated_at
              FROM website_ops_conversations
             WHERE id = ?
            """,
            (conversation_id,),
        )
        row = await cursor.fetchone()
        return _conversation_row_to_dict(row) if row else None
    finally:
        await db.close()


async def list_website_ops_conversations(project_id: int, limit: int = 20) -> list[dict]:
    await ensure_website_ops_schema()
    db = await get_db()
    try:
        cursor = await db.execute(
            """
            SELECT id, project_id, title, status, summary, created_at, updated_at
              FROM website_ops_conversations
             WHERE project_id = ?
             ORDER BY updated_at DESC, id DESC
             LIMIT ?
            """,
            (project_id, limit),
        )
        rows = await cursor.fetchall()
        return [_conversation_row_to_dict(row) for row in rows]
    finally:
        await db.close()


async def add_website_ops_message(
    conversation_id: int,
    project_id: int,
    *,
    role: str,
    agent: str,
    content: str,
    run_id: int | None = None,
    metadata: dict | None = None,
) -> dict:
    await ensure_website_ops_schema()
    db = await get_db()
    try:
        cursor = await db.execute(
            """
            INSERT INTO website_ops_messages
                (conversation_id, project_id, run_id, role, agent, content, metadata_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                conversation_id,
                project_id,
                run_id,
                role,
                agent,
                content,
                json.dumps(metadata or {}, ensure_ascii=False),
            ),
        )
        await db.execute(
            "UPDATE website_ops_conversations SET updated_at = datetime('now') WHERE id = ?",
            (conversation_id,),
        )
        await db.commit()
        message_id = cursor.lastrowid
    finally:
        await db.close()
    message = await get_website_ops_message(message_id)  # type: ignore[arg-type]
    if message is None:
        raise RuntimeError("Website ops message was not created")
    return message


async def get_website_ops_message(message_id: int) -> dict | None:
    await ensure_website_ops_schema()
    db = await get_db()
    try:
        cursor = await db.execute(
            """
            SELECT id, conversation_id, project_id, run_id, role, agent, content, metadata_json, created_at
              FROM website_ops_messages
             WHERE id = ?
            """,
            (message_id,),
        )
        row = await cursor.fetchone()
        return _message_row_to_dict(row) if row else None
    finally:
        await db.close()


async def list_website_ops_messages(conversation_id: int) -> list[dict]:
    await ensure_website_ops_schema()
    db = await get_db()
    try:
        cursor = await db.execute(
            """
            SELECT id, conversation_id, project_id, run_id, role, agent, content, metadata_json, created_at
              FROM website_ops_messages
             WHERE conversation_id = ?
             ORDER BY created_at, id
            """,
            (conversation_id,),
        )
        rows = await cursor.fetchall()
        return [_message_row_to_dict(row) for row in rows]
    finally:
        await db.close()
