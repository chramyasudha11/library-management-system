"""Routes package for Flask blueprints and request handlers."""

from routes.admin import admin_bp
from routes.auth import (
    admin_required,
    auth_bp,
    get_authenticated_user,
    login_required,
    role_required,
)

__all__ = [
    "admin_bp",
    "admin_required",
    "auth_bp",
    "get_authenticated_user",
    "login_required",
    "role_required",
]
