from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

from flask import Blueprint, g, jsonify, request

from database.db import get_db
from routes.auth import _json_error, login_required, role_required


circulation_bp = Blueprint("circulation", __name__, url_prefix="/api/circulation")

DEFAULT_LOAN_DAYS = 14
MAX_ACTIVE_BORROWS = 5

_RECORD_SELECT = """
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


def _parse_positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{field} must be a positive integer.")
    return value


def _resolve_due_date(payload: dict[str, Any]) -> str:
    raw_due = payload.get("due_date")
    if raw_due is not None:
        if not isinstance(raw_due, str) or not raw_due.strip():
            raise ValueError("due_date must be a YYYY-MM-DD string.")
        cleaned = raw_due.strip()
        date.fromisoformat(cleaned)
        return cleaned

    raw_days = payload.get("loan_days", DEFAULT_LOAN_DAYS)
    days = _parse_positive_int(raw_days, "loan_days")
    if days > 365:
        raise ValueError("loan_days cannot exceed 365.")
    return (datetime.now(timezone.utc).date() + timedelta(days=days)).isoformat()


def _sync_overdue(conn) -> int:
    today_iso = datetime.now(timezone.utc).date().isoformat()
    cursor = conn.execute(
        """
        UPDATE borrow_records
        SET status = 'overdue'
        WHERE status = 'borrowed' AND due_date < ?;
        """,
        (today_iso,),
    )
    return int(cursor.rowcount)


@circulation_bp.post("/issue")
@role_required("Admin", "Librarian")
def issue_book_endpoint():
    """Issue a book copy to an active user (Admin or Librarian only)."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _json_error(400, "Bad Request", "Request body must be a JSON object.")

    try:
        user_id = _parse_positive_int(payload.get("user_id"), "user_id")
        book_id = _parse_positive_int(payload.get("book_id"), "book_id")
        due_date = _resolve_due_date(payload)
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))

    conn = get_db()
    user = conn.execute("SELECT id, is_active FROM users WHERE id = ?;", (user_id,)).fetchone()
    if user is None:
        return _json_error(404, "Not Found", "User not found.")
    if not bool(user["is_active"]):
        return _json_error(400, "Bad Request", "Inactive users cannot borrow books.")

    book = conn.execute("SELECT id, available_copies FROM books WHERE id = ?;", (book_id,)).fetchone()
    if book is None:
        return _json_error(404, "Not Found", "Book not found.")
    if int(book["available_copies"]) <= 0:
        return _json_error(409, "Conflict", "No available copies remaining for this book.")

    duplicate = conn.execute(
        """
        SELECT id FROM borrow_records
        WHERE user_id = ? AND book_id = ? AND status IN ('borrowed', 'overdue');
        """,
        (user_id, book_id),
    ).fetchone()
    if duplicate is not None:
        return _json_error(409, "Conflict", "User already has an active borrow for this book.")

    active = conn.execute(
        """
        SELECT COUNT(*) AS cnt FROM borrow_records
        WHERE user_id = ? AND status IN ('borrowed', 'overdue');
        """,
        (user_id,),
    ).fetchone()
    if active and int(active["cnt"]) >= MAX_ACTIVE_BORROWS:
        return _json_error(
            409,
            "Conflict",
            f"User has reached the maximum of {MAX_ACTIVE_BORROWS} active borrows.",
        )

    conn.execute(
        "UPDATE books SET available_copies = available_copies - 1 WHERE id = ? AND available_copies > 0;",
        (book_id,),
    )
    cursor = conn.execute(
        "INSERT INTO borrow_records (user_id, book_id, due_date, status) VALUES (?, ?, ?, 'borrowed');",
        (user_id, book_id, due_date),
    )
    conn.commit()

    created = conn.execute(f"{_RECORD_SELECT} WHERE br.id = ?;", (cursor.lastrowid,)).fetchone()
    return jsonify({"message": "Book issued.", "record": dict(created)}), 201


@circulation_bp.post("/return/<int:record_id>")
@role_required("Admin", "Librarian")
def return_book_endpoint(record_id: int):
    """Return a borrowed book and restore its available copy count."""
    conn = get_db()
    record = conn.execute(
        "SELECT id, book_id, status FROM borrow_records WHERE id = ?;",
        (record_id,),
    ).fetchone()
    if record is None:
        return _json_error(404, "Not Found", "Borrow record not found.")
    if record["status"] == "returned":
        return _json_error(409, "Conflict", "Book has already been returned.")

    returned_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        "UPDATE borrow_records SET status = 'returned', returned_at = ? WHERE id = ?;",
        (returned_at, record_id),
    )
    conn.execute(
        "UPDATE books SET available_copies = MIN(total_copies, available_copies + 1) WHERE id = ?;",
        (record["book_id"],),
    )
    conn.commit()

    updated = conn.execute(f"{_RECORD_SELECT} WHERE br.id = ?;", (record_id,)).fetchone()
    return jsonify({"message": "Book returned.", "record": dict(updated)}), 200


@circulation_bp.get("/records")
@role_required("Admin", "Librarian")
def list_records_endpoint():
    """List borrow records with optional status, user_id, and book_id filters."""
    status = (request.args.get("status") or "").strip()
    user_id_raw = (request.args.get("user_id") or "").strip()
    book_id_raw = (request.args.get("book_id") or "").strip()

    clauses: list[str] = []
    params: list[Any] = []
    if status:
        if status not in ("borrowed", "returned", "overdue"):
            return _json_error(400, "Bad Request", "Invalid status filter.")
        clauses.append("br.status = ?")
        params.append(status)
    if user_id_raw:
        try:
            clauses.append("br.user_id = ?")
            params.append(_parse_positive_int(int(user_id_raw), "user_id"))
        except ValueError:
            return _json_error(400, "Bad Request", "user_id must be a positive integer.")
    if book_id_raw:
        try:
            clauses.append("br.book_id = ?")
            params.append(_parse_positive_int(int(book_id_raw), "book_id"))
        except ValueError:
            return _json_error(400, "Bad Request", "book_id must be a positive integer.")

    conn = get_db()
    if _sync_overdue(conn) > 0:
        conn.commit()

    where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(f"{_RECORD_SELECT}{where_sql} ORDER BY br.id DESC;", params).fetchall()
    return jsonify({"records": [dict(row) for row in rows]}), 200


@circulation_bp.get("/overdue")
@role_required("Admin", "Librarian")
def list_overdue_endpoint():
    """Synchronize and return all overdue borrow records."""
    conn = get_db()
    updated = _sync_overdue(conn)
    if updated > 0:
        conn.commit()
    rows = conn.execute(
        f"{_RECORD_SELECT} WHERE br.status = 'overdue' ORDER BY br.due_date ASC;"
    ).fetchall()
    return jsonify({"updated": updated, "records": [dict(row) for row in rows]}), 200


@circulation_bp.get("/my-borrows")
@login_required
def my_borrows_endpoint():
    """Return the authenticated user's own borrow records."""
    conn = get_db()
    if _sync_overdue(conn) > 0:
        conn.commit()
    status = (request.args.get("status") or "").strip().lower()
    if status and status not in {"borrowed", "returned", "overdue"}:
        return _json_error(400, "Bad Request", "status must be borrowed, returned, or overdue.")
    where_sql = "WHERE br.user_id = ?"
    params: list[Any] = [g.current_user["id"]]
    if status:
        where_sql += " AND br.status = ?"
        params.append(status)
    rows = conn.execute(
        f"{_RECORD_SELECT} {where_sql} ORDER BY br.id DESC;",
        params,
    ).fetchall()
    return jsonify({"records": [dict(row) for row in rows]}), 200


@circulation_bp.post("/renew/<int:record_id>")
@login_required
def renew_borrow_endpoint(record_id: int):
    """Extend due_date for an active, non-overdue borrow without pending reservations."""
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return _json_error(400, "Bad Request", "Request body must be a JSON object.")

    raw_extra = payload.get("extra_days", 7)
    try:
        extra_days = _parse_positive_int(raw_extra, "extra_days")
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))
    if extra_days > 30:
        return _json_error(400, "Bad Request", "extra_days cannot exceed 30.")

    conn = get_db()
    if _sync_overdue(conn) > 0:
        conn.commit()

    record = conn.execute(
        "SELECT id, user_id, book_id, due_date, status FROM borrow_records WHERE id = ?;",
        (record_id,),
    ).fetchone()
    if record is None:
        return _json_error(404, "Not Found", "Borrow record not found.")

    is_staff = g.current_user["role"] in ("Admin", "Librarian")
    if not is_staff and int(record["user_id"]) != g.current_user["id"]:
        return _json_error(403, "Forbidden", "You can only renew your own borrow records.")

    if record["status"] != "borrowed":
        return _json_error(
            409,
            "Conflict",
            f"Cannot renew borrow record with status '{record['status']}'.",
        )

    pending_res = conn.execute(
        """
        SELECT id FROM reservations
        WHERE book_id = ? AND status = 'pending' AND user_id != ?
        LIMIT 1;
        """,
        (record["book_id"], record["user_id"]),
    ).fetchone()
    if pending_res is not None:
        return _json_error(
            409,
            "Conflict",
            "Book has pending reservations and cannot be renewed.",
        )

    new_due_date = (date.fromisoformat(record["due_date"]) + timedelta(days=extra_days)).isoformat()
    conn.execute(
        "UPDATE borrow_records SET due_date = ? WHERE id = ?;",
        (new_due_date, record_id),
    )
    conn.commit()

    updated = conn.execute(f"{_RECORD_SELECT} WHERE br.id = ?;", (record_id,)).fetchone()
    return jsonify({"message": "Borrow renewed.", "record": dict(updated)}), 200


@circulation_bp.post("/return-batch")
@role_required("Admin", "Librarian")
def batch_return_books_endpoint():
    """Return multiple active loans atomically after validating every record."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _json_error(400, "Bad Request", "Request body must be a JSON object.")
    ids = payload.get("record_ids")
    if not isinstance(ids, list) or not ids or len(ids) > 50:
        return _json_error(400, "Bad Request", "record_ids must contain 1 to 50 record IDs.")
    if any(isinstance(value, bool) or not isinstance(value, int) or value <= 0 for value in ids):
        return _json_error(400, "Bad Request", "Every record ID must be a positive integer.")
    if len(set(ids)) != len(ids):
        return _json_error(400, "Bad Request", "Duplicate record IDs are not allowed.")

    conn = get_db()
    try:
        conn.execute("BEGIN IMMEDIATE;")
        placeholders = ",".join("?" for _ in ids)
        records = conn.execute(
            f"SELECT id, book_id, status FROM borrow_records WHERE id IN ({placeholders});",
            ids,
        ).fetchall()
        found = {int(row["id"]): row for row in records}
        missing = [record_id for record_id in ids if record_id not in found]
        inactive = [record_id for record_id in ids if record_id in found and found[record_id]["status"] == "returned"]
        if missing or inactive:
            conn.rollback()
            return _json_error(
                409, "Conflict",
                {"missing_record_ids": missing, "already_returned_ids": inactive,
                 "message": "No records were changed; resolve the listed records and retry."},
            )

        returned_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        for record_id in ids:
            book_id = int(found[record_id]["book_id"])
            conn.execute(
                "UPDATE borrow_records SET status = 'returned', returned_at = ? WHERE id = ?;",
                (returned_at, record_id),
            )
            conn.execute(
                "UPDATE books SET available_copies = MIN(total_copies, available_copies + 1) WHERE id = ?;",
                (book_id,),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return jsonify({"message": "Books returned.", "returned_count": len(ids),
                    "record_ids": ids, "returned_at": returned_at}), 200
