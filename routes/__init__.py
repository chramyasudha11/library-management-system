"""Routes package for Flask blueprints and request handlers."""

from routes.auth import auth_bp, get_authenticated_user, login_required

__all__ = ["auth_bp", "get_authenticated_user", "login_required"]
