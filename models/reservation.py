from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import logging
from pathlib import Path
import sqlite3
from typing import Any, Iterator

from flask import has_app_context

from database.db import DatabaseError, db_connection, get_db


logger = logging.getLogger(__name__)

VALID_RESERVATION_STATUSES = ("pending", "ready", "fulfilled", "cancelled", "expired")
DEFAULT_HOLD_DAYS = 3


class ReservationError(DatabaseError):
    """Raised when a reservation rule is violated."""


class DuplicateReservationError(ReservationError):
    """Raised when a user already has an active reservation for the same book."""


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
            logger.exception("SQLite error during reservation operation.")
            raise DatabaseError("Reservation database operation failed.") from exc
        except Exception:
            if write:
                conn.rollback()
            raise
        return

    with db_connection(db_path=db_path) as conn:
        yield conn


_RESERVATION_SELECT = """
SELECT
    r.id,
    r.user_id,
    r.book_id,
    r.status,
    r.reserved_at,
    r.expires_at,
    r.fulfilled_at,
    u.full_name AS user_name,
    u.email AS user_email,
    b.title AS book_title,
    b.author AS book_author,
    b.available_copies,
    CASE
        WHEN r.status = 'pending' THEN (
            SELECT COUNT(*)
            FROM reservations earlier
            WHERE earlier.book_id = r.book_id
              AND earlier.status = 'pending'
              AND earlier.id <= r.id
        )
        ELSE NULL
    END AS queue_position
FROM reservations r
JOIN users u ON u.id = r.user_id
JOIN books b ON b.id = r.book_id
"""


def create_reservation(
    user_id: int,
    book_id: int,
    *,
    hold_days: int = DEFAULT_HOLD_DAYS,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Create a book reservation for an active user."""
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        raise ValueError("user_id must be a positive integer.")
    if isinstance(book_id, bool) or not isinstance(book_id, int) or book_id <= 0:
        raise ValueError("book_id must be a positive integer.")
    if isinstance(hold_days, bool) or not isinstance(hold_days, int) or hold_days < 1:
        raise ValueError("hold_days must be a positive integer.")

    with _managed_connection(db_path=db_path, write=True) as conn:
        user = conn.execute("SELECT id, is_active FROM users WHERE id = ?;", (user_id,)).fetchone()
        if user is None:
            raise ReservationError("User not found.")
        if not bool(user["is_active"]):
            raise ReservationError("Inactive users cannot reserve books.")

        book = conn.execute("SELECT id, available_copies FROM books WHERE id = ?;", (book_id,)).fetchone()
        if book is None:
            raise ReservationError("Book not found.")

        existing = conn.execute(
            """
            SELECT id FROM reservations
            WHERE user_id = ? AND book_id = ? AND status IN ('pending', 'ready');
            """,
            (user_id, book_id),
        ).fetchone()
        if existing is not None:
            raise DuplicateReservationError("User already has an active reservation for this book.")

        status = "ready" if int(book["available_copies"]) > 0 else "pending"
        expires_at = (
            (datetime.now(timezone.utc).date() + timedelta(days=hold_days)).isoformat()
            if status == "ready"
            else None
        )
        cur = conn.execute(
            """
            INSERT INTO reservations (user_id, book_id, status, expires_at)
            VALUES (?, ?, ?, ?);
            """,
            (user_id, book_id, status, expires_at),
        )
        row = conn.execute(f"{_RESERVATION_SELECT} WHERE r.id = ?;", (cur.lastrowid,)).fetchone()
        return dict(row)


def cancel_reservation(
    reservation_id: int,
    *,
    actor_user_id: int,
    is_staff: bool = False,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Cancel an active reservation (owner or staff)."""
    with _managed_connection(db_path=db_path, write=True) as conn:
        row = conn.execute(
            "SELECT id, user_id, status FROM reservations WHERE id = ?;",
            (reservation_id,),
        ).fetchone()
        if row is None:
            raise ReservationError("Reservation not found.")
        if not is_staff and int(row["user_id"]) != actor_user_id:
            raise PermissionError("You do not have permission to cancel this reservation.")
        if row["status"] not in ("pending", "ready"):
            raise ReservationError(f"Cannot cancel reservation with status '{row['status']}'.")

        conn.execute(
            "UPDATE reservations SET status = 'cancelled' WHERE id = ?;",
            (reservation_id,),
        )
        updated = conn.execute(f"{_RESERVATION_SELECT} WHERE r.id = ?;", (reservation_id,)).fetchone()
        return dict(updated)


def fulfill_reservation(
    reservation_id: int,
    *,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Mark a pending/ready reservation as fulfilled."""
    fulfilled_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _managed_connection(db_path=db_path, write=True) as conn:
        row = conn.execute(
            "SELECT id, status FROM reservations WHERE id = ?;",
            (reservation_id,),
        ).fetchone()
        if row is None:
            raise ReservationError("Reservation not found.")
        if row["status"] not in ("pending", "ready"):
            raise ReservationError(f"Cannot fulfill reservation with status '{row['status']}'.")

        conn.execute(
            "UPDATE reservations SET status = 'fulfilled', fulfilled_at = ? WHERE id = ?;",
            (fulfilled_at, reservation_id),
        )
        updated = conn.execute(f"{_RESERVATION_SELECT} WHERE r.id = ?;", (reservation_id,)).fetchone()
        return dict(updated)


def expire_reservations(
    as_of_date: str | None = None,
    *,
    db_path: str | Path | None = None,
) -> int:
    """Expire ready reservations whose hold window has elapsed."""
    cutoff = as_of_date or datetime.now(timezone.utc).date().isoformat()
    with _managed_connection(db_path=db_path, write=True) as conn:
        cur = conn.execute(
            """
            UPDATE reservations
            SET status = 'expired'
            WHERE status = 'ready' AND expires_at IS NOT NULL AND expires_at < ?;
            """,
            (cutoff,),
        )
        return int(cur.rowcount)


def list_reservations(
    *,
    user_id: int | None = None,
    book_id: int | None = None,
    status: str | None = None,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """List reservations with optional filters."""
    clauses: list[str] = []
    params: list[Any] = []
    if user_id is not None:
        clauses.append("r.user_id = ?")
        params.append(user_id)
    if book_id is not None:
        clauses.append("r.book_id = ?")
        params.append(book_id)
    if status is not None:
        if status not in VALID_RESERVATION_STATUSES:
            raise ValueError("Invalid reservation status.")
        clauses.append("r.status = ?")
        params.append(status)

    where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    with _managed_connection(db_path=db_path, write=False) as conn:
        rows = conn.execute(f"{_RESERVATION_SELECT}{where_sql} ORDER BY r.id ASC;", params).fetchall()
        return [dict(row) for row in rows]


def promote_next_reservation_for_book(
    book_id: int,
    *,
    hold_days: int = DEFAULT_HOLD_DAYS,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Promote the oldest pending reservation for book_id to 'ready' if a copy is available."""
    if isinstance(book_id, bool) or not isinstance(book_id, int) or book_id <= 0:
        raise ValueError("book_id must be a positive integer.")

    with _managed_connection(db_path=db_path, write=True) as conn:
        book = conn.execute(
            "SELECT id, title, available_copies FROM books WHERE id = ?;",
            (book_id,),
        ).fetchone()
        if book is None:
            raise ReservationError("Book not found.")
        if int(book["available_copies"]) <= 0:
            return None

        next_res = conn.execute(
            """
            SELECT id, user_id FROM reservations
            WHERE book_id = ? AND status = 'pending'
            ORDER BY id ASC
            LIMIT 1;
            """,
            (book_id,),
        ).fetchone()
        if next_res is None:
            return None

        expires_at = (datetime.now(timezone.utc).date() + timedelta(days=hold_days)).isoformat()
        conn.execute(
            """
            UPDATE reservations
            SET status = 'ready', expires_at = ?
            WHERE id = ?;
            """,
            (expires_at, next_res["id"]),
        )
        conn.execute(
            """
            INSERT INTO notifications (user_id, title, message, category)
            VALUES (?, ?, ?, 'reservation');
            """,
            (
                next_res["user_id"],
                f"Reservation Ready: {book['title']}",
                f"'{book['title']}' is now available for pickup until {expires_at}.",
            ),
        )
        promoted = conn.execute(
            f"{_RESERVATION_SELECT} WHERE r.id = ?;",
            (next_res["id"],),
        ).fetchone()
        return dict(promoted)
