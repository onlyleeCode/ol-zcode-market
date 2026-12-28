"""Read recent turns and write the session title in ZCode's local SQLite store.

The desktop app keeps its sessions in ~/.zcode/cli/db/db.sqlite. Writes are
conditional: a title is only replaced when the current source is first_input or
generated, so a manually renamed title is never overwritten.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path

# Runtime messages that are injected as user turns but are not real user input.
MODEL_ONLY_SOURCES = {
    "plugin_reference",
    "agent_listing_delta",
    "todo_reminder",
    "silent_turn_reminder",
    "model",
    "environment",
    "tool_search_announcement",
}


def db_path() -> Path:
    override = os.environ.get("OIL_ZCODE_DB")
    if override:
        return Path(override)
    return Path.home() / ".zcode" / "cli" / "db" / "db.sqlite"


def connect(read_only: bool = True, timeout: float = 5.0) -> sqlite3.Connection:
    path = db_path()
    if read_only:
        conn = sqlite3.connect(
            "file:" + path.as_posix() + "?mode=ro", uri=True, timeout=timeout
        )
    else:
        conn = sqlite3.connect(str(path), timeout=timeout)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def get_session(conn: sqlite3.Connection, sid: str):
    row = conn.execute(
        "SELECT id, title, title_source, title_message_id, parent_id, "
        "time_archived, time_deleted, project_id, directory "
        "FROM session WHERE id = ?",
        (sid,),
    ).fetchone()
    return dict(row) if row else None


def _text_from_parts(conn: sqlite3.Connection, message_id: str) -> str:
    chunks = []
    rows = conn.execute(
        "SELECT data FROM part WHERE message_id = ? ORDER BY sequence", (message_id,)
    )
    for row in rows:
        try:
            part = json.loads(row["data"])
        except ValueError:
            continue
        if part.get("type") == "text" and isinstance(part.get("text"), str):
            chunks.append(part["text"])
    return "\n".join(chunks).strip()


def _is_real_user(data: dict) -> bool:
    meta = data.get("metadata") or {}
    if not isinstance(meta, dict):
        return True
    if meta.get("visibility") == "model-only":
        return False
    if meta.get("runtimeMessage"):
        return False
    if meta.get("source") in MODEL_ONLY_SOURCES:
        return False
    return True


def recent_user_turns(conn: sqlite3.Connection, sid: str, limit: int = 6) -> list:
    placeholders = ",".join("?" for _ in MODEL_ONLY_SOURCES)
    rows = conn.execute(
        "SELECT id, time_created, data FROM message WHERE session_id = ? "
        "AND json_extract(data, '$.role') = 'user' "
        "AND coalesce(json_extract(data, '$.metadata.visibility'), '') != 'model-only' "
        "AND json_extract(data, '$.metadata.runtimeMessage') IS NULL "
        "AND coalesce(json_extract(data, '$.metadata.source'), '') NOT IN (%s) "
        "ORDER BY sequence DESC LIMIT ?" % placeholders,
        (sid, *sorted(MODEL_ONLY_SOURCES), max(1, limit) * 2),
    ).fetchall()
    turns = []
    for row in rows:
        try:
            data = json.loads(row["data"])
        except ValueError:
            continue
        if not _is_real_user(data):
            continue
        text = _text_from_parts(conn, row["id"])
        if not text:
            continue
        turns.append({"id": row["id"], "text": text, "created": row["time_created"]})
        if len(turns) >= limit:
            break
    turns.reverse()
    return turns


def last_user_message_id(conn: sqlite3.Connection, sid: str) -> str:
    turns = recent_user_turns(conn, sid, 1)
    return turns[-1]["id"] if turns else ""


def recent_titles(conn: sqlite3.Connection, project_id: str, exclude_sid: str, limit: int = 20) -> list:
    if not project_id:
        return []
    rows = conn.execute(
        "SELECT title FROM session WHERE project_id = ? AND id != ? "
        "AND title IS NOT NULL AND title != '' AND time_deleted IS NULL "
        "ORDER BY time_updated DESC LIMIT ?",
        (project_id, exclude_sid, limit),
    ).fetchall()
    return [row["title"] for row in rows]


def write_title(conn: sqlite3.Connection, sid: str, title: str, message_id: str) -> bool:
    now = int(time.time() * 1000)
    cursor = conn.execute(
        "UPDATE session SET title = ?, title_source = 'generated', "
        "title_message_id = ?, time_title_updated = ? "
        "WHERE id = ? AND coalesce(title_source, 'first_input') IN ('first_input', 'generated')",
        (title, message_id or None, now, sid),
    )
    conn.commit()
    return cursor.rowcount > 0
