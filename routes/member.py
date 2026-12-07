from __future__ import annotations

from flask import Blueprint, g, jsonify

from routes.auth import _json_error, member_required, serialize_user


member_bp = Blueprint("member", __name__, url_prefix="/api/member")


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
