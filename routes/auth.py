from __future__ import annotations

from datetime import datetime, timedelta, timezone
from functools import wraps
import logging
import re
import time
from typing import Any

from flask import Blueprint, current_app, g, jsonify, render_template, request, session

from database.db import DatabaseError
from models.user import (
    VALID_ROLES,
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


def _get_attempt_store() -> dict[tuple[str, str], dict[str, float | int]]:
    return current_app.extensions.setdefault("login_attempts", {})


def _login_rate_key(email: str) -> tuple[str, str]:
    remote = request.remote_addr or "unknown"
    return (remote, email.strip().lower())


def _check_login_lockout(key: tuple[str, str]) -> int | None:
    store = _get_attempt_store()
    entry = store.get(key)
    if not entry:
        return None
    locked_until = float(entry.get("locked_until", 0.0))
    now = time.monotonic()
    if locked_until > now:
        return max(1, int(locked_until - now) + 1)
    if locked_until and locked_until <= now:
        store.pop(key, None)
    return None


def _record_failed_login(key: tuple[str, str]) -> None:
    max_attempts = int(current_app.config.get("LOGIN_MAX_ATTEMPTS", 5))
    lockout_seconds = int(current_app.config.get("LOGIN_LOCKOUT_SECONDS", 300))
    store = _get_attempt_store()
    entry = store.setdefault(key, {"count": 0, "locked_until": 0.0})
    entry["count"] = int(entry["count"]) + 1
    if entry["count"] >= max_attempts:
        entry["locked_until"] = time.monotonic() + lockout_seconds


def _clear_failed_login(key: tuple[str, str]) -> None:
    _get_attempt_store().pop(key, None)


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

    rate_key = _login_rate_key(raw_email)
    retry_after = _check_login_lockout(rate_key)
    if retry_after is not None:
        resp, status_code = _json_error(
            429,
            "Too Many Requests",
            "Too many failed login attempts. Please try again later.",
        )
        resp.headers["Retry-After"] = str(retry_after)
        return resp, status_code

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
        _record_failed_login(rate_key)
        return _json_error(401, "Unauthorized", "Invalid email or password.")

    if not user["is_active"]:
        return _json_error(
            403,
            "Forbidden",
            "Account is inactive. Please contact an administrator.",
        )

    _clear_failed_login(rate_key)
    session.clear()
    session["user_id"] = user["id"]
    session["user_email"] = user["email"]
    session["user_role"] = user["role"]
    session.permanent = True
    _refresh_session_expiry()

    return (
        jsonify(
            {
                "message": "Login successful.",
                "user": serialize_user(user),
            }
        ),
        200,
    )


def _is_session_expired() -> bool:
    """Return True if the current session carries an expired timestamp."""
    expires_at = session.get("expires_at")
    if expires_at is None:
        return False
    try:
        expiry_ts = float(expires_at)
    except (TypeError, ValueError):
        return True
    return datetime.now(timezone.utc).timestamp() > expiry_ts


def _refresh_session_expiry() -> None:
    """Set or slide the session expiration timestamp based on PERMANENT_SESSION_LIFETIME."""
    lifetime = current_app.config.get("PERMANENT_SESSION_LIFETIME")
    if isinstance(lifetime, timedelta):
        session["expires_at"] = (datetime.now(timezone.utc) + lifetime).timestamp()


@auth_bp.before_app_request
def enforce_session_expiration() -> None:
    """Clear expired authenticated sessions before handling any request."""
    if session.get("user_id") is not None and _is_session_expired():
        session.clear()


def get_authenticated_user() -> dict[str, Any] | None:
    """Return the currently authenticated active user, or None if unauthenticated/expired."""
    cached = getattr(g, "current_user", None)
    if cached is not None:
        return cached

    if _is_session_expired():
        session.clear()
        return None

    user_id = session.get("user_id")
    if user_id is None:
        return None

    try:
        user = get_user_by_id(user_id)
    except ValueError:
        session.clear()
        return None

    if user is None or not user["is_active"]:
        session.clear()
        return None

    if current_app.config.get("SESSION_REFRESH_EACH_REQUEST", True):
        _refresh_session_expiry()

    g.current_user = user
    return user


def _auth_error_response(
    status_code: int,
    title: str,
    api_message: str,
    html_message: str,
):
    """Return a JSON or HTML authentication/authorization error response."""
    if request.path.startswith("/api/"):
        return _json_error(status_code, title, api_message)
    best = request.accept_mimetypes.best_match(["application/json", "text/html"])
    if (
        best == "application/json"
        and request.accept_mimetypes[best] > request.accept_mimetypes["text/html"]
    ):
        return _json_error(status_code, title, api_message)
    return (
        render_template(
            "error.html",
            status_code=status_code,
            error_title=title,
            error_message=html_message,
        ),
        status_code,
    )


def login_required(view):
    """Require an active authenticated user session for the wrapped route."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        try:
            user = get_authenticated_user()
        except DatabaseError as exc:
            logger.exception("Database error while verifying session user: %s", exc)
            return _json_error(
                500,
                "Internal Server Error",
                "Unable to verify authentication status.",
            )

        if user is None:
            return _auth_error_response(
                401,
                "Unauthorized",
                "Authentication required.",
                "Authentication required. Please log in to continue.",
            )

        return view(*args, **kwargs)

    return wrapped


def role_required(*allowed_roles: str):
    """Require an authenticated user whose authoritative DB role is in allowed_roles."""
    if not allowed_roles:
        raise ValueError("At least one allowed role must be specified.")
    invalid_roles = [role for role in allowed_roles if role not in VALID_ROLES]
    if invalid_roles:
        raise ValueError(f"Invalid role(s) specified: {', '.join(invalid_roles)}.")

    allowed_set = frozenset(allowed_roles)

    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            user = get_authenticated_user()
            if user is None or user.get("role") not in allowed_set:
                return _auth_error_response(
                    403,
                    "Forbidden",
                    "Insufficient permissions to access this resource.",
                    "You do not have permission to access this resource.",
                )
            return view(*args, **kwargs)

        return wrapped

    return decorator


def admin_required(view):
    """Require an authenticated user with the Admin role."""
    return role_required("Admin")(view)


def librarian_required(view):
    """Require an authenticated Librarian or Admin user for library operations."""
    return role_required("Librarian", "Admin")(view)


def member_required(view):
    """Require an authenticated user with the Member role."""
    return role_required("Member")(view)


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
