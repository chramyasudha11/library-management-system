from __future__ import annotations

import hmac
import secrets

from flask import Flask, current_app, jsonify, request, session


CSRF_SESSION_KEY = "_csrf_token"
CSRF_HEADER_NAME = "X-CSRF-Token"
_UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def get_csrf_token() -> str:
    """Return or generate a per-session CSRF token."""
    token = session.get(CSRF_SESSION_KEY)
    if not isinstance(token, str) or not token:
        token = secrets.token_urlsafe(32)
        session[CSRF_SESSION_KEY] = token
    return token


def validate_csrf_token(candidate: str | None) -> bool:
    """Verify candidate token against the session CSRF token in constant time."""
    expected = session.get(CSRF_SESSION_KEY)
    if not isinstance(expected, str) or not expected:
        return False
    if not isinstance(candidate, str) or not candidate:
        return False
    return hmac.compare_digest(expected, candidate)


def init_security_middleware(app: Flask) -> None:
    """Register security headers, optional CSRF enforcement, and CSRF token endpoint."""

    @app.get("/api/auth/csrf-token")
    def csrf_token_endpoint():
        return jsonify({"csrf_token": get_csrf_token()}), 200

    @app.before_request
    def enforce_csrf_when_enabled():
        if not current_app.config.get("CSRF_ENFORCE", False):
            return None
        if request.method not in _UNSAFE_METHODS:
            return None
        candidate = request.headers.get(CSRF_HEADER_NAME) or request.form.get("csrf_token")
        if not validate_csrf_token(candidate):
            return (
                jsonify(
                    {
                        "error": "Forbidden",
                        "message": "Invalid or missing CSRF token.",
                        "status_code": 403,
                    }
                ),
                403,
            )
        return None

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "script-src 'self' https://cdn.jsdelivr.net;",
        )
        return response
