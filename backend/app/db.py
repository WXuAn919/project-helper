from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import get_settings


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    settings = get_settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(settings.db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_url TEXT NOT NULL UNIQUE,
                repo_hash TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL,
                local_path TEXT NOT NULL,
                report TEXT,
                summary_json TEXT,
                index_json TEXT,
                error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_projects_hash ON projects(repo_hash)")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_chat_project ON chat_messages(project_id, id)")
        conn.commit()


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    settings = get_settings()
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    data = dict(row)
    for key in ("summary_json", "index_json"):
        if data.get(key):
            data[key] = json.loads(data[key])
        else:
            data[key] = None
    return data


def get_project_by_url(repo_url: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM projects WHERE repo_url = ?", (repo_url,)).fetchone()
        return row_to_dict(row)


def get_project(project_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return row_to_dict(row)


def list_projects() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, repo_url, repo_hash, status, local_path, report, summary_json,
                   error, created_at, updated_at
            FROM projects
            ORDER BY updated_at DESC
            """
        ).fetchall()
        return [row_to_dict(row) for row in rows if row is not None]


def upsert_project(
    *,
    repo_url: str,
    repo_hash: str,
    local_path: Path,
    status: str,
    report: str | None = None,
    summary: dict[str, Any] | None = None,
    index: dict[str, Any] | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    now = utc_now()
    summary_json = json.dumps(summary, ensure_ascii=False) if summary is not None else None
    index_json = json.dumps(index, ensure_ascii=False) if index is not None else None
    with get_conn() as conn:
        existing = conn.execute("SELECT id FROM projects WHERE repo_url = ?", (repo_url,)).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE projects
                SET status = ?, local_path = ?, report = COALESCE(?, report),
                    summary_json = COALESCE(?, summary_json),
                    index_json = COALESCE(?, index_json),
                    error = ?, updated_at = ?
                WHERE repo_url = ?
                """,
                (status, str(local_path), report, summary_json, index_json, error, now, repo_url),
            )
            project_id = existing["id"]
        else:
            cursor = conn.execute(
                """
                INSERT INTO projects (
                    repo_url, repo_hash, status, local_path, report, summary_json,
                    index_json, error, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    repo_url,
                    repo_hash,
                    status,
                    str(local_path),
                    report,
                    summary_json,
                    index_json,
                    error,
                    now,
                    now,
                ),
            )
            project_id = cursor.lastrowid
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return row_to_dict(row) or {}


def add_chat_message(project_id: int, role: str, content: str) -> dict[str, Any]:
    now = utc_now()
    with get_conn() as conn:
        cursor = conn.execute(
            """
            INSERT INTO chat_messages (project_id, role, content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (project_id, role, content, now),
        )
        row = conn.execute("SELECT * FROM chat_messages WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return dict(row)


def list_chat_messages(project_id: int, limit: int = 200) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, project_id, role, content, created_at
            FROM chat_messages
            WHERE project_id = ?
            ORDER BY id ASC
            LIMIT ?
            """,
            (project_id, limit),
        ).fetchall()
        return [dict(row) for row in rows]
