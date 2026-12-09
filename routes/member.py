from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from models.user import update_user, verify_user_password
from routes.auth import (
    _json_error,
    _validate_registration_password,
    member_required,
    serialize_user,
)


member_bp = Blueprint("member", __name__, url_prefix="/api/member")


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
