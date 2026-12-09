from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
import logging
from pathlib import Path
import sqlite3
from typing import Any, Iterator

from flask import has_app_context

from database.db import DatabaseError, db_connection, get_db


logger = logging.getLogger(__name__)

VALID_NOTIFICATION_CATEGORIES = ("due_soon", "overdue", "fine", "reservation", "system")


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
            logger.exception("SQLite error during notification operation.")
            raise DatabaseError("Notification database operation failed.") from exc
        except Exception:
            if write:
                conn.rollback()
            raise
        return

    with db_connection(db_path=db_path) as conn:
        yield conn


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["is_read"] = bool(data["is_read"])
    return data


def create_notification(
    user_id: int,
    title: str,
    message: str,
    *,
    category: str = "system",
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Create a notification for a user."""
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        raise ValueError("user_id must be a positive integer.")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title is required.")
    if not isinstance(message, str) or not message.strip():
        raise ValueError("message is required.")
    if category not in VALID_NOTIFICATION_CATEGORIES:
        raise ValueError("Invalid notification category.")

    with _managed_connection(db_path=db_path, write=True) as conn:
        cur = conn.execute(
            """
            INSERT INTO notifications (user_id, title, message, category)
            VALUES (?, ?, ?, ?);
            """,
            (user_id, title.strip(), message.strip(), category),
        )
        row = conn.execute(
            "SELECT * FROM notifications WHERE id = ?;",
            (cur.lastrowid,),
        ).fetchone()
        return _row_to_dict(row)


def list_user_notifications(
    user_id: int,
    *,
    unread_only: bool = False,
    limit: int | None = None,
    before_id: int | None = None,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return a newest-first notification page, optionally before a notification ID."""
    clauses = ["user_id = ?"]
    params: list[Any] = [user_id]
    if unread_only:
        clauses.append("is_read = 0")
    if before_id is not None:
        if isinstance(before_id, bool) or not isinstance(before_id, int) or before_id <= 0:
            raise ValueError("before_id must be a positive integer.")
        clauses.append("id < ?")
        params.append(before_id)
    where_sql = " AND ".join(clauses)
    limit_sql = ""
    if limit is not None:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1 or limit > 101:
            raise ValueError("limit must be between 1 and 101.")
        limit_sql = " LIMIT ?"
        params.append(limit)
    with _managed_connection(db_path=db_path, write=False) as conn:
        rows = conn.execute(
            f"SELECT * FROM notifications WHERE {where_sql} ORDER BY id DESC{limit_sql};",
            params,
        ).fetchall()
        return [_row_to_dict(row) for row in rows]


def mark_notification_read(
    notification_id: int,
    *,
    user_id: int,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Mark a single notification owned by user_id as read."""
    with _managed_connection(db_path=db_path, write=True) as conn:
        row = conn.execute(
            "SELECT * FROM notifications WHERE id = ? AND user_id = ?;",
            (notification_id, user_id),
        ).fetchone()
        if row is None:
            return None
        conn.execute(
            "UPDATE notifications SET is_read = 1 WHERE id = ?;",
            (notification_id,),
        )
        updated = conn.execute(
            "SELECT * FROM notifications WHERE id = ?;",
            (notification_id,),
        ).fetchone()
        return _row_to_dict(updated)


def mark_all_read(user_id: int, *, db_path: str | Path | None = None) -> int:
    """Mark all unread notifications for user_id as read."""
    with _managed_connection(db_path=db_path, write=True) as conn:
        cur = conn.execute(
            "UPDATE notifications SET is_read = 1 WHERE user_id = ? AND is_read = 0;",
            (user_id,),
        )
        return int(cur.rowcount)


def generate_due_and_overdue_notifications(
    *,
    as_of_date: str | None = None,
    due_soon_days: int = 2,
    db_path: str | Path | None = None,
) -> int:
    """Generate due-soon and overdue notifications for active borrows."""
    ref_date = (
        datetime.now(timezone.utc).date()
        if as_of_date is None
        else date.fromisoformat(as_of_date)
    )
    soon_cutoff = (ref_date + timedelta(days=due_soon_days)).isoformat()
    ref_iso = ref_date.isoformat()

    created = 0
    with _managed_connection(db_path=db_path, write=True) as conn:
        rows = conn.execute(
            """
            SELECT br.id, br.user_id, br.due_date, b.title
            FROM borrow_records br
            JOIN books b ON b.id = br.book_id
            WHERE br.status IN ('borrowed', 'overdue') AND br.due_date <= ?;
            """,
            (soon_cutoff,),
        ).fetchall()

        for rec in rows:
            is_overdue = rec["due_date"] < ref_iso
            category = "overdue" if is_overdue else "due_soon"
            title = (
                f"Overdue Book: {rec['title']}"
                if is_overdue
                else f"Book Due Soon: {rec['title']}"
            )
            message = (
                f"'{rec['title']}' was due on {rec['due_date']}. Please return it to avoid additional fines."
                if is_overdue
                else f"'{rec['title']}' is due on {rec['due_date']}."
            )
            existing = conn.execute(
                """
                SELECT id FROM notifications
                WHERE user_id = ? AND category = ? AND title = ? AND is_read = 0;
                """,
                (rec["user_id"], category, title),
            ).fetchone()
            if existing is None:
                conn.execute(
                    """
                    INSERT INTO notifications (user_id, title, message, category)
                    VALUES (?, ?, ?, ?);
                    """,
                    (rec["user_id"], title, message, category),
                )
                created += 1

    return created
