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

DEFAULT_LOAN_DAYS = 14
DEFAULT_MAX_ACTIVE_BORROWS = 5
VALID_BORROW_STATUSES = ("borrowed", "returned", "overdue")


class BorrowError(DatabaseError):
    """Base error for borrow and return domain rule violations."""


class BookUnavailableError(BorrowError):
    """Raised when no copies of a book are available to issue."""


class DuplicateBorrowError(BorrowError):
    """Raised when a user already has an active borrow for the same book."""


class BorrowLimitError(BorrowError):
    """Raised when a user has reached their active borrow limit."""


def _validate_positive_int(value: int, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{field_name} must be a positive integer.")
    return value


def calculate_due_date(
    loan_days: int = DEFAULT_LOAN_DAYS,
    from_date: date | datetime | None = None,
) -> str:
    """Calculate an ISO-8601 YYYY-MM-DD due date."""
    valid_days = _validate_positive_int(loan_days, "loan_days")
    if valid_days > 365:
        raise ValueError("loan_days cannot exceed 365.")
    if from_date is None:
        base_date = datetime.now(timezone.utc).date()
    elif isinstance(from_date, datetime):
        base_date = from_date.date()
    elif isinstance(from_date, date):
        base_date = from_date
    else:
        raise ValueError("from_date must be a date, datetime, or None.")
    return (base_date + timedelta(days=valid_days)).isoformat()


def _normalize_due_date(raw_due_date: str | None, loan_days: int) -> str:
    if raw_due_date is None:
        return calculate_due_date(loan_days=loan_days)
    if not isinstance(raw_due_date, str) or not raw_due_date.strip():
        raise ValueError("due_date must be a valid YYYY-MM-DD date string.")
    cleaned = raw_due_date.strip()
    try:
        date.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError("due_date must be in YYYY-MM-DD format.") from exc
    return cleaned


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
            logger.exception("SQLite error during borrow operation.")
            raise DatabaseError("Borrow database operation failed.") from exc
        except Exception:
            if write:
                conn.rollback()
            raise
        return

    with db_connection(db_path=db_path) as conn:
        yield conn


_JOINED_SELECT = """
SELECT
    br.id,
    br.user_id,
    br.book_id,
    br.borrowed_at,
    br.due_date,
    br.returned_at,
    br.status,
    u.full_name AS user_name,
    u.email AS user_email,
    b.title AS book_title,
    b.author AS book_author,
    b.isbn AS book_isbn
FROM borrow_records br
JOIN users u ON u.id = br.user_id
JOIN books b ON b.id = br.book_id
"""


def get_borrow_record(
    record_id: int,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Fetch a single borrow record with joined user and book metadata."""
    valid_id = _validate_positive_int(record_id, "record_id")
    with _managed_connection(db_path=db_path, write=False) as conn:
        row = conn.execute(
            f"{_JOINED_SELECT} WHERE br.id = ?;",
            (valid_id,),
        ).fetchone()
        return dict(row) if row is not None else None


def issue_book(
    user_id: int,
    book_id: int,
    *,
    loan_days: int = DEFAULT_LOAN_DAYS,
    due_date: str | None = None,
    max_active_borrows: int = DEFAULT_MAX_ACTIVE_BORROWS,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Issue a book copy to an active user in an atomic transaction."""
    valid_user_id = _validate_positive_int(user_id, "user_id")
    valid_book_id = _validate_positive_int(book_id, "book_id")
    valid_max = _validate_positive_int(max_active_borrows, "max_active_borrows")
    resolved_due_date = _normalize_due_date(due_date, loan_days)

    with _managed_connection(db_path=db_path, write=True) as conn:
        user = conn.execute(
            "SELECT id, is_active FROM users WHERE id = ?;",
            (valid_user_id,),
        ).fetchone()
        if user is None:
            raise BorrowError("User not found.")
        if not bool(user["is_active"]):
            raise BorrowError("Inactive users cannot borrow books.")

        book = conn.execute(
            "SELECT id, available_copies FROM books WHERE id = ?;",
            (valid_book_id,),
        ).fetchone()
        if book is None:
            raise BorrowError("Book not found.")
        if int(book["available_copies"]) <= 0:
            raise BookUnavailableError("No available copies remaining for this book.")

        duplicate = conn.execute(
            """
            SELECT id FROM borrow_records
            WHERE user_id = ? AND book_id = ? AND status IN ('borrowed', 'overdue');
            """,
            (valid_user_id, valid_book_id),
        ).fetchone()
        if duplicate is not None:
            raise DuplicateBorrowError("User already has an active borrow for this book.")

        active_row = conn.execute(
            """
            SELECT COUNT(*) AS active_count FROM borrow_records
            WHERE user_id = ? AND status IN ('borrowed', 'overdue');
            """,
            (valid_user_id,),
        ).fetchone()
        if active_row and int(active_row["active_count"]) >= valid_max:
            raise BorrowLimitError(f"User has reached the maximum of {valid_max} active borrows.")

        conn.execute(
            """
            UPDATE books
            SET available_copies = available_copies - 1
            WHERE id = ? AND available_copies > 0;
            """,
            (valid_book_id,),
        )
        cursor = conn.execute(
            """
            INSERT INTO borrow_records (user_id, book_id, due_date, status)
            VALUES (?, ?, ?, 'borrowed');
            """,
            (valid_user_id, valid_book_id, resolved_due_date),
        )
        row = conn.execute(
            f"{_JOINED_SELECT} WHERE br.id = ?;",
            (cursor.lastrowid,),
        ).fetchone()
        if row is None:
            raise DatabaseError("Failed to retrieve created borrow record.")
        return dict(row)


def return_book(
    record_id: int,
    *,
    returned_at: str | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Return a borrowed book and restore its available copy count."""
    valid_id = _validate_positive_int(record_id, "record_id")
    timestamp = returned_at or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    with _managed_connection(db_path=db_path, write=True) as conn:
        record = conn.execute(
            "SELECT id, book_id, status FROM borrow_records WHERE id = ?;",
            (valid_id,),
        ).fetchone()
        if record is None:
            raise BorrowError("Borrow record not found.")
        if record["status"] == "returned":
            raise BorrowError("Book has already been returned.")

        conn.execute(
            """
            UPDATE borrow_records
            SET status = 'returned', returned_at = ?
            WHERE id = ?;
            """,
            (timestamp, valid_id),
        )
        conn.execute(
            """
            UPDATE books
            SET available_copies = MIN(total_copies, available_copies + 1)
            WHERE id = ?;
            """,
            (record["book_id"],),
        )
        updated = conn.execute(
            f"{_JOINED_SELECT} WHERE br.id = ?;",
            (valid_id,),
        ).fetchone()
        if updated is None:
            raise DatabaseError("Failed to retrieve updated borrow record.")
        return dict(updated)


def sync_overdue_records(
    as_of_date: str | None = None,
    db_path: str | Path | None = None,
) -> int:
    """Mark active borrowed records past their due_date as overdue."""
    cutoff = as_of_date or datetime.now(timezone.utc).date().isoformat()
    date.fromisoformat(cutoff)
    with _managed_connection(db_path=db_path, write=True) as conn:
        cursor = conn.execute(
            """
            UPDATE borrow_records
            SET status = 'overdue'
            WHERE status = 'borrowed' AND due_date < ?;
            """,
            (cutoff,),
        )
        return int(cursor.rowcount)


def list_borrow_records(
    *,
    user_id: int | None = None,
    book_id: int | None = None,
    status: str | None = None,
    overdue_only: bool = False,
    limit: int = 100,
    offset: int = 0,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """List borrow records with optional filters."""
    clauses: list[str] = []
    params: list[Any] = []

    if user_id is not None:
        clauses.append("br.user_id = ?")
        params.append(_validate_positive_int(user_id, "user_id"))
    if book_id is not None:
        clauses.append("br.book_id = ?")
        params.append(_validate_positive_int(book_id, "book_id"))
    if status is not None:
        if status not in VALID_BORROW_STATUSES:
            raise ValueError(f"status must be one of: {', '.join(VALID_BORROW_STATUSES)}.")
        clauses.append("br.status = ?")
        params.append(status)
    if overdue_only:
        clauses.append("br.status = 'overdue'")

    where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"{_JOINED_SELECT}{where_sql} ORDER BY br.id DESC LIMIT ? OFFSET ?;"
    params.extend([limit, offset])

    with _managed_connection(db_path=db_path, write=False) as conn:
        rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]
