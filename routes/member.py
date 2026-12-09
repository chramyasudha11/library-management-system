from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from database.db import get_db

from models.user import update_user, verify_user_password
from routes.auth import (
    _json_error,
    _validate_registration_password,
    member_required,
    serialize_user,
)


member_bp = Blueprint("member", __name__, url_prefix="/api/member")


@member_bp.get("/recommendations")
@member_required
def recommended_books():
    """Recommend available books using the member's borrowing-category history."""
    raw_limit = (request.args.get("limit") or "6").strip()
    try:
        limit = int(raw_limit)
    except ValueError:
        return _json_error(400, "Bad Request", "limit must be an integer.")
    if limit < 1 or limit > 20:
        return _json_error(400, "Bad Request", "limit must be between 1 and 20.")

    conn = get_db()
    rows = conn.execute(
        """
        WITH preferred_categories AS (
            SELECT b.category_id, COUNT(*) AS borrow_count
            FROM borrow_records br
            JOIN books b ON b.id = br.book_id
            WHERE br.user_id = ? AND b.category_id IS NOT NULL
            GROUP BY b.category_id
        ),
        popular_books AS (
            SELECT book_id, COUNT(*) AS borrow_count
            FROM borrow_records
            GROUP BY book_id
        )
        SELECT
            b.id, b.isbn, b.title, b.author, b.publisher,
            b.publication_year, b.category_id, c.name AS category,
            b.total_copies, b.available_copies, b.description,
            COALESCE(pc.borrow_count, 0) AS category_affinity,
            COALESCE(pb.borrow_count, 0) AS popularity
        FROM books b
        LEFT JOIN categories c ON c.id = b.category_id
        LEFT JOIN preferred_categories pc ON pc.category_id = b.category_id
        LEFT JOIN popular_books pb ON pb.book_id = b.id
        WHERE b.available_copies > 0
          AND NOT EXISTS (
              SELECT 1 FROM borrow_records mine
              WHERE mine.user_id = ? AND mine.book_id = b.id
          )
        ORDER BY
            CASE WHEN pc.category_id IS NULL THEN 1 ELSE 0 END,
            category_affinity DESC,
            popularity DESC,
            LOWER(b.title) ASC
        LIMIT ?;
        """,
        (g.current_user["id"], g.current_user["id"], limit),
    ).fetchall()
    return jsonify({"recommendations": [dict(row) for row in rows]}), 200


@member_bp.get("/reading-stats")
@member_required
def reading_statistics():
    """Return private reading and circulation statistics for the signed-in member."""
    conn = get_db()
    user_id = g.current_user["id"]
    summary = conn.execute(
        """
        SELECT
            COUNT(*) AS total_borrows,
            COALESCE(SUM(CASE WHEN status IN ('borrowed', 'overdue') THEN 1 ELSE 0 END), 0) AS active_borrows,
            COALESCE(SUM(CASE WHEN status = 'overdue' THEN 1 ELSE 0 END), 0) AS overdue_borrows,
            COALESCE(SUM(CASE WHEN status = 'returned' THEN 1 ELSE 0 END), 0) AS returned_borrows,
            COUNT(DISTINCT book_id) AS distinct_books
        FROM borrow_records
        WHERE user_id = ?;
        """,
        (user_id,),
    ).fetchone()
    favorite = conn.execute(
        """
        SELECT COALESCE(NULLIF(TRIM(c.name), ''), 'Uncategorized') AS category,
               COUNT(*) AS borrow_count
        FROM borrow_records br
        JOIN books b ON b.id = br.book_id
        LEFT JOIN categories c ON c.id = b.category_id
        WHERE br.user_id = ?
        GROUP BY COALESCE(NULLIF(TRIM(c.name), ''), 'Uncategorized')
        ORDER BY borrow_count DESC, category ASC
        LIMIT 1;
        """,
        (user_id,),
    ).fetchone()
    fine_total = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) AS unpaid_total FROM fines WHERE user_id = ? AND status = 'unpaid';",
        (user_id,),
    ).fetchone()
    return jsonify({
        "reading_stats": {
            "total_borrows": int(summary["total_borrows"]),
            "active_borrows": int(summary["active_borrows"]),
            "overdue_borrows": int(summary["overdue_borrows"]),
            "returned_borrows": int(summary["returned_borrows"]),
            "distinct_books": int(summary["distinct_books"]),
            "favorite_category": favorite["category"] if favorite else None,
            "unpaid_fines": round(float(fine_total["unpaid_total"]), 2),
        }
    }), 200


@member_bp.get("/profile")
@member_required
def own_profile():
    """Return the authenticated member's own profile."""
    return jsonify({"profile": serialize_user(g.current_user)}), 200


@member_bp.get("/profile/<int:user_id>")
@member_required
def member_profile_by_id(user_id: int):
    """Allow a member to view only their own profile by ID."""
    if user_id != g.current_user["id"]:
        return _json_error(
            403,
            "Forbidden",
            "You do not have permission to view another user's profile.",
        )
    return jsonify({"profile": serialize_user(g.current_user)}), 200


@member_bp.patch("/profile")
@member_required
def update_own_profile():
    """Allow an authenticated user to update their own full_name."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _json_error(400, "Bad Request", "Request body must be a JSON object.")

    if "role" in payload or "is_active" in payload:
        return _json_error(403, "Forbidden", "You cannot modify role or account status.")

    raw_name = payload.get("full_name")
    if not isinstance(raw_name, str) or not raw_name.strip():
        return _json_error(400, "Bad Request", "full_name is required.")

    try:
        updated = update_user(g.current_user["id"], full_name=raw_name)
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))

    return jsonify({"message": "Profile updated.", "profile": serialize_user(updated)}), 200


@member_bp.post("/change-password")
@member_required
def change_own_password():
    """Allow an authenticated user to change their password after verifying the current one."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _json_error(400, "Bad Request", "Request body must be a JSON object.")

    current_pw = payload.get("current_password")
    new_pw = payload.get("new_password")
    if not isinstance(current_pw, str) or not current_pw:
        return _json_error(400, "Bad Request", "current_password is required.")
    if not isinstance(new_pw, str) or not new_pw:
        return _json_error(400, "Bad Request", "new_password is required.")

    if not verify_user_password(g.current_user, current_pw):
        return _json_error(401, "Unauthorized", "Current password is incorrect.")

    try:
        valid_pw = _validate_registration_password(new_pw)
        update_user(g.current_user["id"], password=valid_pw)
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))

    return jsonify({"message": "Password updated successfully."}), 200


@member_bp.get("/due-digest")
@member_required
def member_due_digest():
    """Return the current member's active loans due within the requested window."""
    raw_days = (request.args.get("days") or "14").strip()
    try:
        days = int(raw_days)
    except ValueError:
        return _json_error(400, "Bad Request", "days must be an integer.")
    if days < 0 or days > 90:
        return _json_error(400, "Bad Request", "days must be between 0 and 90.")

    from datetime import date, timedelta
    today = date.today()
    cutoff = (today + timedelta(days=days)).isoformat()
    rows = get_db().execute(
        """
        SELECT br.id AS borrow_record_id, br.due_date, br.status,
               b.id AS book_id, b.title, b.author, b.isbn
        FROM borrow_records br
        JOIN books b ON b.id = br.book_id
        WHERE br.user_id = ?
          AND br.status IN ('borrowed', 'overdue')
          AND br.due_date <= ?
        ORDER BY br.due_date ASC, br.id ASC;
        """,
        (g.current_user["id"], cutoff),
    ).fetchall()
    loans = []
    for row in rows:
        item = dict(row)
        item["days_until_due"] = (date.fromisoformat(item["due_date"]) - today).days
        loans.append(item)
    return jsonify({
        "as_of": today.isoformat(),
        "window_days": days,
        "count": len(loans),
        "overdue_count": sum(1 for item in loans if item["days_until_due"] < 0),
        "loans": loans,
    }), 200
