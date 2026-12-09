from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timezone
import logging
from pathlib import Path
import sqlite3
from typing import Any, Iterator

from flask import has_app_context

from database.db import DatabaseError, db_connection, get_db


logger = logging.getLogger(__name__)

DEFAULT_FINE_RATE_PER_DAY = 1.00
VALID_FINE_STATUSES = ("unpaid", "paid", "waived")


class FineError(DatabaseError):
    """Raised on invalid fine state transitions or missing records."""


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
            logger.exception("SQLite error during fine operation.")
            raise DatabaseError("Fine database operation failed.") from exc
        except Exception:
            if write:
                conn.rollback()
            raise
        return

    with db_connection(db_path=db_path) as conn:
        yield conn


def _parse_iso_date(raw_value: str) -> date:
    return date.fromisoformat(raw_value.strip()[:10])


def calculate_fine_amount(
    due_date_str: str,
    reference_date_str: str | None = None,
    rate_per_day: float = DEFAULT_FINE_RATE_PER_DAY,
) -> tuple[int, float]:
    """Return (days_overdue, fine_amount) rounded to 2 decimal places."""
    if rate_per_day < 0:
        raise ValueError("rate_per_day must be non-negative.")
    due_d = _parse_iso_date(due_date_str)
    ref_d = (
        datetime.now(timezone.utc).date()
        if reference_date_str is None
        else _parse_iso_date(reference_date_str)
    )
    days_overdue = max(0, (ref_d - due_d).days)
    amount = round(days_overdue * float(rate_per_day), 2)
    return days_overdue, amount


_FINE_SELECT = """
SELECT
    f.id,
    f.borrow_record_id,
    f.user_id,
    f.days_overdue,
    f.amount,
    f.status,
    f.notes,
    f.assessed_at,
    f.resolved_at,
    u.full_name AS user_name,
    u.email AS user_email,
    b.title AS book_title,
    br.due_date
FROM fines f
JOIN users u ON u.id = f.user_id
JOIN borrow_records br ON br.id = f.borrow_record_id
JOIN books b ON b.id = br.book_id
"""


def assess_overdue_fines(
    *,
    as_of_date: str | None = None,
    rate_per_day: float = DEFAULT_FINE_RATE_PER_DAY,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Create or update unpaid fines for all overdue or late-returned borrow records."""
    ref_date = as_of_date or datetime.now(timezone.utc).date().isoformat()
    _parse_iso_date(ref_date)

    with _managed_connection(db_path=db_path, write=True) as conn:
        rows = conn.execute(
            """
            SELECT id, user_id, due_date, returned_at, status
            FROM borrow_records
            WHERE due_date < ? OR (returned_at IS NOT NULL AND substr(returned_at, 1, 10) > due_date);
            """,
            (ref_date,),
        ).fetchall()

        touched_ids: list[int] = []
        for rec in rows:
            effective_ref = (
                rec["returned_at"][:10]
                if rec["status"] == "returned" and rec["returned_at"]
                else ref_date
            )
            days_overdue, amount = calculate_fine_amount(
                rec["due_date"],
                reference_date_str=effective_ref,
                rate_per_day=rate_per_day,
            )
            if days_overdue <= 0:
                continue

            existing = conn.execute(
                "SELECT id, status FROM fines WHERE borrow_record_id = ?;",
                (rec["id"],),
            ).fetchone()
            if existing is None:
                cur = conn.execute(
                    """
                    INSERT INTO fines (borrow_record_id, user_id, days_overdue, amount, status)
                    VALUES (?, ?, ?, ?, 'unpaid');
                    """,
                    (rec["id"], rec["user_id"], days_overdue, amount),
                )
                touched_ids.append(int(cur.lastrowid))
            elif existing["status"] == "unpaid":
                conn.execute(
                    """
                    UPDATE fines
                    SET days_overdue = ?, amount = ?
                    WHERE id = ?;
                    """,
                    (days_overdue, amount, existing["id"]),
                )
                touched_ids.append(int(existing["id"]))

        if not touched_ids:
            return []
        placeholders = ",".join("?" for _ in touched_ids)
        result = conn.execute(
            f"{_FINE_SELECT} WHERE f.id IN ({placeholders}) ORDER BY f.id DESC;",
            touched_ids,
        ).fetchall()
        return [dict(row) for row in result]


def _resolve_fine(
    fine_id: int,
    new_status: str,
    notes: str | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    if isinstance(fine_id, bool) or not isinstance(fine_id, int) or fine_id <= 0:
        raise ValueError("fine_id must be a positive integer.")

    resolved_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _managed_connection(db_path=db_path, write=True) as conn:
        existing = conn.execute(
            "SELECT id, status FROM fines WHERE id = ?;",
            (fine_id,),
        ).fetchone()
        if existing is None:
            raise FineError("Fine record not found.")
        if existing["status"] != "unpaid":
            raise FineError(f"Fine is already {existing['status']}.")

        conn.execute(
            """
            UPDATE fines
            SET status = ?, notes = COALESCE(?, notes), resolved_at = ?
            WHERE id = ?;
            """,
            (new_status, notes, resolved_at, fine_id),
        )
        updated = conn.execute(f"{_FINE_SELECT} WHERE f.id = ?;", (fine_id,)).fetchone()
        return dict(updated)


def pay_fine(
    fine_id: int,
    *,
    notes: str | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Mark an unpaid fine as paid."""
    return _resolve_fine(fine_id, "paid", notes=notes, db_path=db_path)


def waive_fine(
    fine_id: int,
    *,
    notes: str | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Waive an unpaid fine."""
    return _resolve_fine(fine_id, "waived", notes=notes, db_path=db_path)


def list_fines(
    *,
    user_id: int | None = None,
    status: str | None = None,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """List fines with optional user_id and status filters."""
    clauses: list[str] = []
    params: list[Any] = []
    if user_id is not None:
        clauses.append("f.user_id = ?")
        params.append(user_id)
    if status is not None:
        if status not in VALID_FINE_STATUSES:
            raise ValueError(f"status must be one of: {', '.join(VALID_FINE_STATUSES)}.")
        clauses.append("f.status = ?")
        params.append(status)

    where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    with _managed_connection(db_path=db_path, write=False) as conn:
        rows = conn.execute(f"{_FINE_SELECT}{where_sql} ORDER BY f.id DESC;", params).fetchall()
        return [dict(row) for row in rows]
