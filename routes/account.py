from __future__ import annotations

from flask import Blueprint, g, jsonify, render_template, request, session

from models.user import DuplicateEmailError, update_user, verify_user_password
from routes.auth import _json_error, _validate_registration_password, login_required, serialize_user

account_bp = Blueprint("account", __name__)


@account_bp.get("/account")
@login_required
def account_settings_page():
    return render_template("account_settings.html", user=serialize_user(g.current_user))


@account_bp.patch("/api/account/profile")
@login_required
def update_account_profile():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _json_error(400, "Bad Request", "Request body must be a JSON object.")
    current_password = payload.get("current_password")
    if not isinstance(current_password, str) or not verify_user_password(g.current_user, current_password):
        return _json_error(401, "Unauthorized", "Current password is incorrect.")
    full_name, email = payload.get("full_name"), payload.get("email")
    if full_name is None and email is None:
        return _json_error(400, "Bad Request", "Provide a full name or email to update.")
    try:
        updated = update_user(g.current_user["id"], full_name=full_name, email=email)
    except DuplicateEmailError:
        return _json_error(409, "Conflict", "That email address is already registered.")
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))
    if updated is None:
        return _json_error(404, "Not Found", "Account not found.")
    session["user_email"] = updated["email"]
    return jsonify({"message": "Profile updated.", "user": serialize_user(updated)}), 200


@account_bp.post("/api/account/password")
@login_required
def change_account_password():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _json_error(400, "Bad Request", "Request body must be a JSON object.")
    current_password, new_password = payload.get("current_password"), payload.get("new_password")
    if not isinstance(current_password, str) or not verify_user_password(g.current_user, current_password):
        return _json_error(401, "Unauthorized", "Current password is incorrect.")
    try:
        valid_password = _validate_registration_password(new_password)
        updated = update_user(g.current_user["id"], password=valid_password)
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))
    if updated is None:
        return _json_error(404, "Not Found", "Account not found.")
    session.clear()
    session["user_id"], session["user_email"], session["user_role"] = updated["id"], updated["email"], updated["role"]
    session.permanent = True
    return jsonify({"message": "Password changed successfully. You remain signed in."}), 200
