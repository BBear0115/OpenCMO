from __future__ import annotations

import json

from opencmo.storage._db import get_db


async def _ensure_column(db, table: str, column: str, definition: str) -> None:
    cursor = await db.execute(f"PRAGMA table_info({table})")
    rows = await cursor.fetchall()
    if column not in {row[1] for row in rows}:
        await db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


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
                approval_required INTEGER NOT NULL DEFAULT 0,
                approval_status TEXT NOT NULL DEFAULT 'not_required',
                approval_policy TEXT NOT NULL DEFAULT 'not_required',
                error TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                completed_at TEXT
            )
            """
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_website_ops_runs_project_created ON website_ops_runs(project_id, created_at DESC)"
        )
        await _ensure_column(db, "website_ops_runs", "approval_required", "INTEGER NOT NULL DEFAULT 0")
        await _ensure_column(db, "website_ops_runs", "approval_status", "TEXT NOT NULL DEFAULT 'not_required'")
        await _ensure_column(db, "website_ops_runs", "approval_policy", "TEXT NOT NULL DEFAULT 'not_required'")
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
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS website_ops_content_versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL REFERENCES projects(id),
                run_id INTEGER REFERENCES website_ops_runs(id),
                content_type TEXT NOT NULL DEFAULT 'page',
                content_ref TEXT NOT NULL DEFAULT '',
                title TEXT NOT NULL DEFAULT '',
                update_source TEXT NOT NULL DEFAULT 'manual',
                metadata_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_website_ops_content_versions_project_created ON website_ops_content_versions(project_id, created_at DESC)"
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS website_ops_attribution_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL REFERENCES projects(id),
                run_id INTEGER REFERENCES website_ops_runs(id),
                event_type TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT '',
                target TEXT NOT NULL DEFAULT '',
                content_ref TEXT NOT NULL DEFAULT '',
                channel TEXT NOT NULL DEFAULT '',
                metadata_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_website_ops_attr_project_created ON website_ops_attribution_events(project_id, created_at DESC)"
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS website_ops_goals (
                project_id INTEGER PRIMARY KEY REFERENCES projects(id),
                background TEXT NOT NULL DEFAULT '',
                business_intro TEXT NOT NULL DEFAULT '',
                target_keywords_json TEXT NOT NULL DEFAULT '[]',
                service_regions_json TEXT NOT NULL DEFAULT '[]',
                core_pages_json TEXT NOT NULL DEFAULT '[]',
                updated_source TEXT NOT NULL DEFAULT 'manual',
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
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
        "approval_required": bool(row[9]),
        "approval_status": row[10] or "not_required",
        "approval_policy": row[11] or "not_required",
        "error": row[12] or "",
        "created_at": row[13],
        "completed_at": row[14],
    }


def _approval_node_for_action(action: str) -> tuple[int, str, str]:
    update_actions = {"publish_post", "edit_post", "delete_post", "restore_backup", "upload_image"}
    if action in update_actions:
        return 0, "skipped", "direct_execution_reserved"
    return 0, "not_required", "not_required"


async def create_website_ops_run(project_id: int, action: str, payload: dict, source: str) -> dict:
    await ensure_website_ops_schema()
    approval_required, approval_status, approval_policy = _approval_node_for_action(action)
    db = await get_db()
    try:
        cursor = await db.execute(
            """
            INSERT INTO website_ops_runs (
                project_id, action, status, source, payload_json,
                approval_required, approval_status, approval_policy
            )
            VALUES (?, ?, 'queued', ?, ?, ?, ?, ?)
            """,
            (project_id, action, source, json.dumps(payload, ensure_ascii=False), approval_required, approval_status, approval_policy),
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
                   backup_ref, checks_json, approval_required, approval_status,
                   approval_policy, error, created_at, completed_at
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
                   backup_ref, checks_json, approval_required, approval_status,
                   approval_policy, error, created_at, completed_at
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


def _goal_row_to_dict(row) -> dict:
    return {
        "project_id": row[0],
        "background": row[1] or "",
        "business_intro": row[2] or "",
        "target_keywords": json.loads(row[3] or "[]"),
        "service_regions": json.loads(row[4] or "[]"),
        "core_pages": json.loads(row[5] or "[]"),
        "updated_source": row[6] or "manual",
        "created_at": row[7],
        "updated_at": row[8],
    }


async def get_website_ops_goal(project_id: int) -> dict | None:
    await ensure_website_ops_schema()
    db = await get_db()
    try:
        cursor = await db.execute(
            """
            SELECT project_id, background, business_intro, target_keywords_json,
                   service_regions_json, core_pages_json, updated_source, created_at, updated_at
              FROM website_ops_goals
             WHERE project_id = ?
            """,
            (project_id,),
        )
        row = await cursor.fetchone()
        return _goal_row_to_dict(row) if row else None
    finally:
        await db.close()



def _content_version_row_to_dict(row) -> dict:
    return {
        "id": row[0],
        "project_id": row[1],
        "run_id": row[2],
        "content_type": row[3] or "page",
        "content_ref": row[4] or "",
        "title": row[5] or "",
        "update_source": row[6] or "manual",
        "metadata": json.loads(row[7] or "{}"),
        "created_at": row[8],
    }


def _attribution_event_row_to_dict(row) -> dict:
    return {
        "id": row[0],
        "project_id": row[1],
        "run_id": row[2],
        "event_type": row[3] or "",
        "source": row[4] or "",
        "target": row[5] or "",
        "content_ref": row[6] or "",
        "channel": row[7] or "",
        "metadata": json.loads(row[8] or "{}"),
        "created_at": row[9],
    }


async def record_content_version(
    project_id: int,
    *,
    run_id: int | None = None,
    content_type: str = "page",
    content_ref: str = "",
    title: str = "",
    update_source: str = "manual",
    metadata: dict | None = None,
) -> dict:
    await ensure_website_ops_schema()
    db = await get_db()
    try:
        cursor = await db.execute(
            """
            INSERT INTO website_ops_content_versions
                (project_id, run_id, content_type, content_ref, title, update_source, metadata_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project_id,
                run_id,
                str(content_type or "page"),
                str(content_ref or ""),
                str(title or ""),
                str(update_source or "manual"),
                json.dumps(metadata or {}, ensure_ascii=False),
            ),
        )
        await db.commit()
        version_id = cursor.lastrowid
        cursor = await db.execute(
            """
            SELECT id, project_id, run_id, content_type, content_ref, title, update_source, metadata_json, created_at
              FROM website_ops_content_versions
             WHERE id = ?
            """,
            (version_id,),
        )
        row = await cursor.fetchone()
        return _content_version_row_to_dict(row)
    finally:
        await db.close()


async def list_content_versions(project_id: int, limit: int = 20) -> list[dict]:
    await ensure_website_ops_schema()
    db = await get_db()
    try:
        cursor = await db.execute(
            """
            SELECT id, project_id, run_id, content_type, content_ref, title, update_source, metadata_json, created_at
              FROM website_ops_content_versions
             WHERE project_id = ?
             ORDER BY created_at DESC, id DESC
             LIMIT ?
            """,
            (project_id, limit),
        )
        rows = await cursor.fetchall()
        return [_content_version_row_to_dict(row) for row in rows]
    finally:
        await db.close()


async def record_attribution_event(
    project_id: int,
    *,
    event_type: str,
    run_id: int | None = None,
    source: str = "",
    target: str = "",
    content_ref: str = "",
    channel: str = "",
    metadata: dict | None = None,
) -> dict:
    await ensure_website_ops_schema()
    db = await get_db()
    try:
        cursor = await db.execute(
            """
            INSERT INTO website_ops_attribution_events
                (project_id, run_id, event_type, source, target, content_ref, channel, metadata_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project_id,
                run_id,
                str(event_type or "unknown"),
                str(source or ""),
                str(target or ""),
                str(content_ref or ""),
                str(channel or ""),
                json.dumps(metadata or {}, ensure_ascii=False),
            ),
        )
        await db.commit()
        event_id = cursor.lastrowid
        cursor = await db.execute(
            """
            SELECT id, project_id, run_id, event_type, source, target, content_ref, channel, metadata_json, created_at
              FROM website_ops_attribution_events
             WHERE id = ?
            """,
            (event_id,),
        )
        row = await cursor.fetchone()
        return _attribution_event_row_to_dict(row)
    finally:
        await db.close()


async def list_attribution_events(project_id: int, limit: int = 50) -> list[dict]:
    await ensure_website_ops_schema()
    db = await get_db()
    try:
        cursor = await db.execute(
            """
            SELECT id, project_id, run_id, event_type, source, target, content_ref, channel, metadata_json, created_at
              FROM website_ops_attribution_events
             WHERE project_id = ?
             ORDER BY created_at DESC, id DESC
             LIMIT ?
            """,
            (project_id, limit),
        )
        rows = await cursor.fetchall()
        return [_attribution_event_row_to_dict(row) for row in rows]
    finally:
        await db.close()

async def upsert_website_ops_goal(
    project_id: int,
    *,
    background: str,
    business_intro: str = "",
    target_keywords: list[str] | None = None,
    service_regions: list[str] | None = None,
    core_pages: list[str] | None = None,
    updated_source: str = "manual",
) -> dict:
    await ensure_website_ops_schema()
    keywords = [str(item).strip() for item in (target_keywords or []) if str(item).strip()]
    regions = [str(item).strip() for item in (service_regions or []) if str(item).strip()]
    pages = [str(item).strip() for item in (core_pages or []) if str(item).strip()]
    db = await get_db()
    try:
        await db.execute(
            """
            INSERT INTO website_ops_goals
                (project_id, background, business_intro, target_keywords_json, service_regions_json, core_pages_json, updated_source)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(project_id) DO UPDATE SET
                background = excluded.background,
                business_intro = excluded.business_intro,
                target_keywords_json = excluded.target_keywords_json,
                service_regions_json = excluded.service_regions_json,
                core_pages_json = excluded.core_pages_json,
                updated_source = excluded.updated_source,
                updated_at = datetime('now')
            """,
            (
                project_id,
                background,
                business_intro,
                json.dumps(keywords, ensure_ascii=False),
                json.dumps(regions, ensure_ascii=False),
                json.dumps(pages, ensure_ascii=False),
                updated_source,
            ),
        )
        await db.commit()
    finally:
        await db.close()
    goal = await get_website_ops_goal(project_id)
    if goal is None:
        raise RuntimeError("Website ops goal was not saved")
    return goal

