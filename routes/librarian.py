from __future__ import annotations

from flask import Blueprint, g, jsonify, render_template

from routes.auth import librarian_required, serialize_user


librarian_bp = Blueprint("librarian", __name__)


@librarian_bp.get("/api/librarian/status")
@librarian_required
def librarian_status():
    """Return a protected librarian operations verification payload."""
    return (
        jsonify(
            {
                "status": "ok",
                "message": "Librarian access verified.",
                "user": serialize_user(g.current_user),
            }
        ),
        200,
    )


@librarian_bp.get("/librarian/operations")
@librarian_required
def librarian_operations():
    """Render the protected library operations landing page."""
    return render_template(
        "librarian_operations.html",
        user=serialize_user(g.current_user),
    )
