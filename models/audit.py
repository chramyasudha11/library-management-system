from __future__ import annotations

from contextlib import contextmanager
import logging
from pathlib import Path
import sqlite3
from typing import Any, Iterator

from flask import has_app_context

from database.db import DatabaseError, db_connection, get_db


logger = logging.getLogger(__name__)


@contextmanager
def _managed_connection(
    db_path: str | Path | None = None,
    *,
    write: bool = False,
) -> Iterator[sqlite3.Connection]:
    if db_path is None and has_app_context():
        conn = get_db()
        try:
            yield conn
            if write:
                conn.commit()
        except sqlite3.Error as exc:
            if write:
                conn.rollback()
            logger.exception("SQLite error during audit operation.")
            raise DatabaseError("Audit database operation failed.") from exc
        except Exception:
            if write:
                conn.rollback()
            raise
        return

    with db_connection(db_path=db_path) as conn:
        yield conn


def record_audit_event(
    *,
    actor_user_id: int | None,
    action: str,
    target_type: str,
    target_id: int | None = None,
    details: str | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Persist a security/admin audit event."""
    if not isinstance(action, str) or not action.strip():
        raise ValueError("action is required.")
    if not isinstance(target_type, str) or not target_type.strip():
        raise ValueError("target_type is required.")

    with _managed_connection(db_path=db_path, write=True) as conn:
        cur = conn.execute(
            """
            INSERT INTO audit_logs (actor_user_id, action, target_type, target_id, details)
            VALUES (?, ?, ?, ?, ?);
            """,
            (actor_user_id, action.strip(), target_type.strip(), target_id, details),
        )
        row = conn.execute(
            "SELECT * FROM audit_logs WHERE id = ?;",
            (cur.lastrowid,),
        ).fetchone()
        return dict(row)


def list_audit_logs(
    *,
    action: str | None = None,
    target_type: str | None = None,
    limit: int = 100,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return recent audit log entries joined with actor email."""
    clauses: list[str] = []
    params: list[Any] = []
    if action is not None and action.strip():
        clauses.append("al.action = ?")
        params.append(action.strip())
    if target_type is not None and target_type.strip():
        clauses.append("al.target_type = ?")
        params.append(target_type.strip())

    where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    with _managed_connection(db_path=db_path, write=False) as conn:
        rows = conn.execute(
            f"""
            SELECT
                al.id,
                al.actor_user_id,
                u.email AS actor_email,
                al.action,
                al.target_type,
                al.target_id,
                al.details,
                al.created_at
            FROM audit_logs al
            LEFT JOIN users u ON u.id = al.actor_user_id
            {where_sql}
            ORDER BY al.id DESC
            LIMIT ?;
            """,
            params,
        ).fetchall()
        return [dict(row) for row in rows]
