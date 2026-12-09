from __future__ import annotations

from flask import Blueprint, g, render_template

from routes.auth import librarian_required

return_desk_bp = Blueprint("return_desk", __name__)


@return_desk_bp.get("/returns-desk")
@librarian_required
def return_desk_page():
    return render_template("return_desk.html", user=g.current_user)
