from __future__ import annotations

from flask import Blueprint, g, jsonify, request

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
    items = list_user_notifications(g.current_user["id"], unread_only=unread_only)
    unread_count = sum(1 for item in items if not item["is_read"]) if not unread_only else len(items)
    return jsonify({"notifications": items, "unread_count": unread_count}), 200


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
