from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from database.db import get_db

from models.notification import (
    generate_due_and_overdue_notifications,
    list_user_notifications,
    mark_all_read,
    mark_notification_read,
)
from routes.auth import _json_error, login_required, role_required


notifications_bp = Blueprint("notifications", __name__, url_prefix="/api/notifications")


@notifications_bp.get("")
@login_required
def get_my_notifications():
    """Return notifications and unread count for the authenticated user."""
    unread_only = (request.args.get("unread_only") or "").strip().lower() in {"1", "true", "yes"}
    raw_limit = (request.args.get("limit") or "20").strip()
    raw_before = (request.args.get("before_id") or "").strip()
    try:
        limit = int(raw_limit)
        before_id = int(raw_before) if raw_before else None
        if limit < 1 or limit > 100:
            raise ValueError("limit must be between 1 and 100.")
        if before_id is not None and before_id < 1:
            raise ValueError("before_id must be a positive integer.")
        items = list_user_notifications(
            g.current_user["id"],
            unread_only=unread_only,
            limit=limit + 1,
            before_id=before_id,
        )
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))

    has_more = len(items) > limit
    items = items[:limit]
    conn = get_db()
    unread_count = conn.execute(
        "SELECT COUNT(*) AS total FROM notifications WHERE user_id = ? AND is_read = 0;",
        (g.current_user["id"],),
    ).fetchone()["total"]
    next_cursor = items[-1]["id"] if has_more and items else None
    return jsonify({
        "notifications": items,
        "unread_count": int(unread_count),
        "has_more": has_more,
        "next_cursor": next_cursor,
    }), 200


@notifications_bp.post("/<int:notification_id>/read")
@login_required
def mark_read_endpoint(notification_id: int):
    """Mark one of the authenticated user's notifications as read."""
    updated = mark_notification_read(notification_id, user_id=g.current_user["id"])
    if updated is None:
        return _json_error(404, "Not Found", "Notification not found.")
    return jsonify({"message": "Notification marked as read.", "notification": updated}), 200


@notifications_bp.post("/read-all")
@login_required
def mark_all_read_endpoint():
    """Mark all unread notifications for the authenticated user as read."""
    count = mark_all_read(g.current_user["id"])
    return jsonify({"message": "All notifications marked as read.", "updated": count}), 200


@notifications_bp.post("/generate-reminders")
@role_required("Admin", "Librarian")
def generate_reminders_endpoint():
    """Generate due-soon and overdue notifications across active borrows."""
    payload = request.get_json(silent=True) or {}
    as_of_date = payload.get("as_of_date") if isinstance(payload, dict) else None
    try:
        created = generate_due_and_overdue_notifications(as_of_date=as_of_date)
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))
    return jsonify({"created": created}), 200
