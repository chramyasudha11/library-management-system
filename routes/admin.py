
from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from database.db import get_db
from models.backup import check_database_integrity, create_sqlite_backup
from models.audit import list_audit_logs, record_audit_event
from models.user import (
    VALID_ROLES,
    DuplicateEmailError,
    create_user,
    get_all_users,
    get_user_by_id,
    update_user,
)
from routes.auth import _json_error, admin_required, serialize_user


admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@admin_bp.get("/status")
@admin_required
def admin_status():
    """Return a minimal Admin-only verification payload."""
    return (
        jsonify(
            {
                "status": "ok",
                "message": "Admin access verified.",
                "admin": serialize_user(g.current_user),
            }
        ),
        200,
    )


@admin_bp.get("/users")
@admin_required
def list_users_endpoint():
    """List all users, optionally filtered by role and/or active_only."""
    role = (request.args.get("role") or "").strip() or None
    active_only = (
        (request.args.get("active_only") or "").strip().lower()
        in {"1", "true", "yes"}
    )

    if role is not None and role not in VALID_ROLES:
        return _json_error(
            400, "Bad Request", f"Invalid role filter: {role}."
        )

    users = get_all_users(role=role, active_only=active_only)

    return jsonify(
        {"users": [serialize_user(u) for u in users]}
    ), 200


@admin_bp.post("/users")
@admin_required
def create_user_endpoint():
    """Create a user account with an explicit role (Admin only)."""
    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return _json_error(
            400, "Bad Request", "Request body must be a JSON object."
        )

    full_name = payload.get("full_name")
    email = payload.get("email")
    password = payload.get("password")
    role = payload.get("role", "Member")
    is_active = payload.get("is_active", True)

    try:
        created = create_user(
            full_name=full_name,
            email=email,
            password=password,
            role=role,
            is_active=is_active,
        )
    except DuplicateEmailError:
        return _json_error(
            409, "Conflict", "A user with this email already exists."
        )
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))

    record_audit_event(
        actor_user_id=g.current_user["id"],
        action="admin.user.create",
        target_type="user",
        target_id=created["id"],
        details=f"Created {created['role']} account {created['email']}",
    )

    return jsonify(
        {"message": "User created.", "user": serialize_user(created)}
    ), 201


@admin_bp.patch("/users/<int:user_id>")
@admin_required
def update_user_endpoint(user_id: int):
    """Update user role, active status, or full_name (Admin only)."""
    payload = request.get_json(silent=True)

    if not isinstance(payload, dict) or not payload:
        return _json_error(
            400,
            "Bad Request",
            "Request body must be a non-empty JSON object.",
        )

    existing = get_user_by_id(user_id)

    if existing is None:
        return _json_error(404, "Not Found", "User not found.")

    if user_id == g.current_user["id"]:
        if payload.get("is_active") is False:
            return _json_error(
                400,
                "Bad Request",
                "Administrators cannot deactivate their own account.",
            )

        if "role" in payload and payload["role"] != "Admin":
            return _json_error(
                400,
                "Bad Request",
                "Administrators cannot demote their own role.",
            )

    try:
        updated = update_user(
            user_id,
            full_name=payload.get("full_name"),
            role=payload.get("role"),
            is_active=payload.get("is_active"),
        )
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))

    record_audit_event(
        actor_user_id=g.current_user["id"],
        action="admin.user.update",
        target_type="user",
        target_id=updated["id"],
        details=(
            f"Updated user {updated['email']} "
            f"(role={updated['role']}, active={updated['is_active']})"
        ),
    )

    return jsonify(
        {"message": "User updated.", "user": serialize_user(updated)}
    ), 200


@admin_bp.get("/stats")
@admin_required
def admin_stats():
    """Return system-wide user, catalog, and circulation statistics."""
    conn = get_db()

    user_rows = conn.execute(
        "SELECT role, COUNT(*) AS cnt FROM users GROUP BY role;"
    ).fetchall()

    users_by_role = {
        row["role"]: int(row["cnt"]) for row in user_rows
    }

    book_row = conn.execute(
        """
        SELECT
            COUNT(*) AS total_titles,
            COALESCE(SUM(total_copies), 0) AS total_copies,
            COALESCE(SUM(available_copies), 0) AS available_copies
        FROM books;
        """
    ).fetchone()

    borrow_row = conn.execute(
        """
        SELECT
            SUM(CASE WHEN status = 'borrowed' THEN 1 ELSE 0 END) AS active_borrows,
            SUM(CASE WHEN status = 'overdue' THEN 1 ELSE 0 END) AS overdue_borrows,
            SUM(CASE WHEN status = 'returned' THEN 1 ELSE 0 END) AS returned_borrows
        FROM borrow_records;
        """
    ).fetchone()

    return (
        jsonify(
            {
                "users": {
                    "total": sum(users_by_role.values()),
                    "by_role": users_by_role,
                },
                "books": {
                    "total_titles": int(book_row["total_titles"]),
                    "total_copies": int(book_row["total_copies"]),
                    "available_copies": int(book_row["available_copies"]),
                },
                "circulation": {
                    "active_borrows": int(
                        borrow_row["active_borrows"] or 0
                    ),
                    "overdue_borrows": int(
                        borrow_row["overdue_borrows"] or 0
                    ),
                    "returned_borrows": int(
                        borrow_row["returned_borrows"] or 0
                    ),
                },
            }
        ),
        200,
    )


@admin_bp.get("/members/<int:user_id>/activity")
@admin_required
def member_activity_detail_endpoint(user_id: int):
    """Return a member's borrowing, reservation, fine, and notification overview."""
    conn = get_db()
    member = conn.execute(
        "SELECT id, full_name, email, created_at, is_active FROM users WHERE id = ? AND role = 'Member';",
        (user_id,),
    ).fetchone()
    if member is None:
        return _json_error(404, "Not Found", "Member not found.")
    borrow_summary = conn.execute(
        """SELECT COUNT(*) AS total,
                  SUM(CASE WHEN status IN ('borrowed', 'overdue') THEN 1 ELSE 0 END) AS active,
                  SUM(CASE WHEN status = 'overdue' THEN 1 ELSE 0 END) AS overdue,
                  SUM(CASE WHEN status = 'returned' THEN 1 ELSE 0 END) AS returned
           FROM borrow_records WHERE user_id = ?;""", (user_id,)
    ).fetchone()
    recent_borrows = conn.execute(
        """SELECT br.id, b.title AS book_title, br.borrowed_at, br.due_date,
                  br.returned_at, br.status
           FROM borrow_records br JOIN books b ON b.id = br.book_id
           WHERE br.user_id = ? ORDER BY br.id DESC LIMIT 10;""", (user_id,)
    ).fetchall()
    reservation_summary = conn.execute(
        """SELECT COUNT(*) AS total,
                  SUM(CASE WHEN status IN ('pending', 'ready') THEN 1 ELSE 0 END) AS active
           FROM reservations WHERE user_id = ?;""", (user_id,)
    ).fetchone()
    fine_summary = conn.execute(
        """SELECT COUNT(*) AS total,
                  COALESCE(SUM(CASE WHEN status = 'unpaid' THEN amount ELSE 0 END), 0) AS unpaid_amount,
                  SUM(CASE WHEN status = 'unpaid' THEN 1 ELSE 0 END) AS unpaid_count
           FROM fines WHERE user_id = ?;""", (user_id,)
    ).fetchone()
    unread = conn.execute(
        "SELECT COUNT(*) AS total FROM notifications WHERE user_id = ? AND is_read = 0;", (user_id,)
    ).fetchone()
    return jsonify({
        "member": dict(member),
        "borrowing": {key: int(borrow_summary[key] or 0) for key in ("total", "active", "overdue", "returned")},
        "reservations": {key: int(reservation_summary[key] or 0) for key in ("total", "active")},
        "fines": {"total": int(fine_summary["total"] or 0), "unpaid_count": int(fine_summary["unpaid_count"] or 0), "unpaid_amount": float(fine_summary["unpaid_amount"] or 0)},
        "unread_notifications": int(unread["total"] or 0),
        "recent_borrows": [dict(row) for row in recent_borrows],
    }), 200


@admin_bp.post("/backup")
@admin_required
def create_backup_endpoint():
    """Create a SQLite database backup (Admin only)."""
    backup_dir = current_app.config.get("BACKUP_DIR")

    meta = create_sqlite_backup(backup_dir=backup_dir)

    return jsonify(
        {"message": "Backup created.", "backup": meta}
    ), 201


@admin_bp.get("/db-integrity")
@admin_required
def db_integrity_endpoint():
    """Verify SQLite integrity and foreign key consistency (Admin only)."""
    result = check_database_integrity()

    status_code = 200 if result["ok"] else 500

    return jsonify(result), status_code


@admin_bp.get("/audit-logs")
@admin_required
def get_audit_logs_endpoint():
    """Return recent audit log entries (Admin only)."""
    action = (request.args.get("action") or "").strip() or None
    raw_limit = (request.args.get("limit") or "100").strip()

    try:
        limit = int(raw_limit)
    except ValueError:
        return _json_error(
            400, "Bad Request", "limit must be an integer."
        )

    if limit < 1 or limit > 500:
        return _json_error(
            400,
            "Bad Request",
            "limit must be between 1 and 500.",
        )

    logs = list_audit_logs(action=action, limit=limit)

    return jsonify({"audit_logs": logs}), 200
