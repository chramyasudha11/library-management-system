"""Routes package for Flask blueprints and request handlers."""

from routes.admin import admin_bp
from routes.auth import (
    admin_required,
    auth_bp,
    get_authenticated_user,
    librarian_required,
    login_required,
    member_required,
    role_required,
)
from routes.librarian import librarian_bp
from routes.member import member_bp

__all__ = [
    "admin_bp",
    "admin_required",
    "auth_bp",
    "get_authenticated_user",
    "librarian_bp",
    "librarian_required",
    "login_required",
    "member_bp",
    "member_required",
    "role_required",
]
