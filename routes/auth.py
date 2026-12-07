from __future__ import annotations

from functools import wraps
import logging
import re
from typing import Any

from flask import Blueprint, g, jsonify, request, session

from database.db import DatabaseError
from models.user import (
    DuplicateEmailError,
    create_user,
    get_user_by_email,
    get_user_by_id,
    verify_user_password,
)
from security import validate_raw_password


logger = logging.getLogger(__name__)

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def _json_error(status_code: int, error: str, message: str):
    """Build a consistent JSON error response."""
    return (
        jsonify(
            {
                "error": error,
                "message": message,
                "status_code": status_code,
            }
        ),
        status_code,
    )


def serialize_user(user: dict[str, Any]) -> dict[str, Any]:
    """Return public user fields without sensitive credentials."""
    return {
        "id": user["id"],
        "full_name": user["full_name"],
        "email": user["email"],
        "role": user["role"],
        "is_active": bool(user["is_active"]),
        "created_at": user["created_at"],
        "updated_at": user["updated_at"],
    }


def _validate_registration_password(password: str) -> str:
    """Validate password length and complexity for public registration."""
    valid_password = validate_raw_password(password)
    if not re.search(r"[A-Z]", valid_password):
        raise ValueError("Password must include at least one uppercase letter.")
    if not re.search(r"[a-z]", valid_password):
        raise ValueError("Password must include at least one lowercase letter.")
    if not re.search(r"\d", valid_password):
        raise ValueError("Password must include at least one digit.")
    return valid_password


@auth_bp.post("/register")
def register():
    """Register a new Member account with validated credentials."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _json_error(400, "Bad Request", "Request body must be a JSON object.")

    raw_full_name = payload.get("full_name")
    raw_email = payload.get("email")
    raw_password = payload.get("password")

    if not isinstance(raw_full_name, str) or not raw_full_name.strip():
        return _json_error(400, "Bad Request", "Full name is required.")
    if not isinstance(raw_email, str) or not raw_email.strip():
        return _json_error(400, "Bad Request", "Email is required.")
    if not isinstance(raw_password, str) or not raw_password:
        return _json_error(400, "Bad Request", "Password is required.")

    if "role" in payload and payload["role"] is not None:
        requested_role = payload["role"]
        if not isinstance(requested_role, str) or requested_role.strip().lower() != "member":
            return _json_error(
                403,
                "Forbidden",
                "Self-registration is only permitted for Member accounts.",
            )

    try:
        valid_password = _validate_registration_password(raw_password)
        user = create_user(
            full_name=raw_full_name,
            email=raw_email,
            password=valid_password,
            role="Member",
        )
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))
    except DuplicateEmailError:
        return _json_error(409, "Conflict", "A user with this email already exists.")
    except DatabaseError as exc:
        logger.exception("Database error during registration: %s", exc)
        return _json_error(
            500,
            "Internal Server Error",
            "Unable to process registration at this time.",
        )

    return (
        jsonify(
            {
                "message": "Registration successful.",
                "user": serialize_user(user),
            }
        ),
        201,
    )


@auth_bp.post("/login")
def login():
    """Authenticate an active user by email and password and start a session."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _json_error(400, "Bad Request", "Request body must be a JSON object.")

    raw_email = payload.get("email")
    raw_password = payload.get("password")

    if not isinstance(raw_email, str) or not raw_email.strip():
        return _json_error(400, "Bad Request", "Email is required.")
    if not isinstance(raw_password, str) or not raw_password:
        return _json_error(400, "Bad Request", "Password is required.")

    try:
        user = get_user_by_email(raw_email)
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))
    except DatabaseError as exc:
        logger.exception("Database error during login lookup: %s", exc)
        return _json_error(
            500,
            "Internal Server Error",
            "Unable to process login at this time.",
        )

    if user is None or not verify_user_password(user, raw_password):
        return _json_error(401, "Unauthorized", "Invalid email or password.")

    if not user["is_active"]:
        return _json_error(
            403,
            "Forbidden",
            "Account is inactive. Please contact an administrator.",
        )

    session.clear()
    session["user_id"] = user["id"]
    session["user_email"] = user["email"]
    session["user_role"] = user["role"]
    session.permanent = True

    return (
        jsonify(
            {
                "message": "Login successful.",
                "user": serialize_user(user),
            }
        ),
        200,
    )


def login_required(view):
    """Require an active authenticated user session for the wrapped route."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        user_id = session.get("user_id")
        if user_id is None:
            return _json_error(401, "Unauthorized", "Authentication required.")

        try:
            user = get_user_by_id(user_id)
        except ValueError:
            session.clear()
            return _json_error(401, "Unauthorized", "Authentication required.")
        except DatabaseError as exc:
            logger.exception("Database error while verifying session user: %s", exc)
            return _json_error(
                500,
                "Internal Server Error",
                "Unable to verify authentication status.",
            )

        if user is None or not user["is_active"]:
            session.clear()
            return _json_error(401, "Unauthorized", "Authentication required.")

        g.current_user = user
        return view(*args, **kwargs)

    return wrapped


@auth_bp.post("/logout")
def logout():
    """Clear the current authenticated session safely."""
    session.clear()
    return jsonify({"message": "Logout successful."}), 200


@auth_bp.get("/me")
@login_required
def get_current_user():
    """Return the currently authenticated user's public profile."""
    return jsonify({"user": serialize_user(g.current_user)}), 200
