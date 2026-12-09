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
