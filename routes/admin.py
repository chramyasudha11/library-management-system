from __future__ import annotations

from flask import Blueprint, g, jsonify

from routes.auth import admin_required, serialize_user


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
