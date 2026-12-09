
from __future__ import annotations

from datetime import datetime, timezone
import logging
import os
from typing import Any

from dotenv import load_dotenv
from flask import Flask, g, jsonify, redirect, render_template, request, url_for
from werkzeug.exceptions import HTTPException

from config import get_config, parse_debug_flag, parse_port
from database.db import DatabaseError, check_db_connection, init_db, init_db_app
from models.user import provision_initial_admin

from routes.admin import admin_bp
from routes.auth import (
    admin_required,
    auth_bp,
    get_authenticated_user,
    member_required,
    serialize_user,
)
from routes.books import books_bp
from routes.categories import categories_bp
from routes.circulation import circulation_bp
from routes.fines import fines_bp
from routes.reservations import reservations_bp
from routes.notifications import notifications_bp
from routes.reports import reports_bp
from routes.librarian import librarian_bp
from routes.member import member_bp
from routes.privacy import privacy_bp
from routes.scanner import scanner_bp
from routes.library_hours import hours_bp
from routes.shelves import shelves_bp
from routes.support import support_bp
from routes.digital_resources import digital_bp
from routes.maintenance import maintenance_bp
from routes.challenges import challenges_bp
from routes.rooms import rooms_bp
from routes.renewals import renewals_bp
from routes.acquisitions import acquisitions_bp
from routes.membership import membership_bp
from routes.reading_lists import reading_lists_bp
from routes.privacy import privacy_bp
from routes.scanner import scanner_bp
from routes.library_hours import hours_bp
from routes.shelves import shelves_bp
from routes.support import support_bp
from routes.digital_resources import digital_bp
from routes.maintenance import maintenance_bp
from routes.challenges import challenges_bp
from routes.rooms import rooms_bp
from routes.renewals import renewals_bp
from routes.acquisitions import acquisitions_bp
from routes.membership import membership_bp
from routes.reading_lists import reading_lists_bp
from routes.reviews import reviews_bp
from routes.events import events_bp
from routes.fine_settlements import fine_settlements_bp
from routes.return_desk import return_desk_bp
from routes.reading_history import reading_history_bp
from routes.inventory import inventory_bp
from routes.account import account_bp
from security_middleware import init_security_middleware


def _wants_json_response() -> bool:
    """Return True when the client prefers JSON over HTML."""
    if request.path.startswith("/health") or request.path.startswith("/api/"):
        return True

    best = request.accept_mimetypes.best_match(
        ["application/json", "text/html"]
    )

    return (
        best == "application/json"
        and request.accept_mimetypes[best]
        > request.accept_mimetypes["text/html"]
    )


def _error_response(status_code: int, title: str, message: str):
    """Build a consistent JSON or HTML error response."""
    if _wants_json_response():
        return (
            jsonify(
                {
                    "error": title,
                    "message": message,
                    "status_code": status_code,
                }
            ),
            status_code,
        )

    return (
        render_template(
            "error.html",
            status_code=status_code,
            error_title=title,
            error_message=message,
        ),
        status_code,
    )


def create_app(
    test_config: dict[str, Any] | None = None,
    config_name: str | None = None,
) -> Flask:
    """Create and configure the Flask application instance."""
    load_dotenv()

    if (
        config_name is None
        and test_config
        and test_config.get("TESTING")
        and not os.environ.get("FLASK_ENV")
        and not os.environ.get("APP_ENV")
    ):
        config_name = "testing"

    config_obj = get_config(config_name)

    app = Flask(__name__)
    app.config.from_object(config_obj)

    if test_config:
        app.config.update(test_config)

    config_obj.validate(app.config)

    init_db_app(app)

    with app.app_context():
        init_db()
        provision_initial_admin(
            email=app.config.get("INITIAL_ADMIN_EMAIL"),
            password=app.config.get("INITIAL_ADMIN_PASSWORD"),
            full_name=app.config.get("INITIAL_ADMIN_NAME"),
        )

    # Register all application blueprints.
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(books_bp)
    app.register_blueprint(categories_bp)
    app.register_blueprint(circulation_bp)
    app.register_blueprint(fines_bp)
    app.register_blueprint(reservations_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(librarian_bp)
    app.register_blueprint(member_bp)
    app.register_blueprint(privacy_bp)
    app.register_blueprint(scanner_bp)
    app.register_blueprint(hours_bp)
    app.register_blueprint(shelves_bp)
    app.register_blueprint(support_bp)
    app.register_blueprint(digital_bp)
    app.register_blueprint(maintenance_bp)
    app.register_blueprint(challenges_bp)
    app.register_blueprint(rooms_bp)
    app.register_blueprint(renewals_bp)
    app.register_blueprint(acquisitions_bp)
    app.register_blueprint(membership_bp)
    app.register_blueprint(reading_lists_bp)
    app.register_blueprint(privacy_bp)
    app.register_blueprint(scanner_bp)
    app.register_blueprint(hours_bp)
    app.register_blueprint(shelves_bp)
    app.register_blueprint(support_bp)
    app.register_blueprint(digital_bp)
    app.register_blueprint(maintenance_bp)
    app.register_blueprint(challenges_bp)
    app.register_blueprint(rooms_bp)
    app.register_blueprint(renewals_bp)
    app.register_blueprint(acquisitions_bp)
    app.register_blueprint(membership_bp)
    app.register_blueprint(reading_lists_bp)
    app.register_blueprint(reviews_bp)
    app.register_blueprint(events_bp)
    app.register_blueprint(fine_settlements_bp)
    app.register_blueprint(return_desk_bp)
    app.register_blueprint(reading_history_bp)
    app.register_blueprint(inventory_bp)
    app.register_blueprint(account_bp)
    init_security_middleware(app)

    if not app.logger.handlers:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        )

    @app.context_processor
    def inject_authenticated_user():
        return {"authenticated_user": get_authenticated_user()}

    @app.get("/")
    def home():
        return render_template("index.html")

    def _redirect_for_role(role: str):
        role_targets = {
            "Admin": url_for("admin_landing"),
            "Librarian": url_for("librarian.librarian_operations"),
            "Member": url_for("member_landing"),
        }

        return redirect(role_targets.get(role, url_for("home")))

    @app.get("/login")
    def login_page():
        user = get_authenticated_user()

        if user is not None:
            return _redirect_for_role(user["role"])

        return render_template("login.html")

    @app.get("/register")
    def register_page():
        user = get_authenticated_user()

        if user is not None:
            return _redirect_for_role(user["role"])

        return render_template("register.html")

    @app.get("/admin")
    @admin_required
    def admin_landing():
        return render_template(
            "admin_dashboard.html",
            user=serialize_user(g.current_user),
        )

    @app.get("/member")
    @member_required
    def member_landing():
        return render_template(
            "member_dashboard.html",
            user=serialize_user(g.current_user),
        )

    @app.get("/health")
    def health_check():
        try:
            db_status = check_db_connection()

            return (
                jsonify(
                    {
                        "status": "ok",
                        "service": app.config["SERVICE_NAME"],
                        "database": (
                            "connected"
                            if db_status["connected"]
                            else "unavailable"
                        ),
                        "foreign_keys": db_status["foreign_keys"],
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    }
                ),
                200,
            )

        except DatabaseError as exc:
            app.logger.error("Health check database failure: %s", exc)

            return (
                jsonify(
                    {
                        "status": "error",
                        "service": app.config["SERVICE_NAME"],
                        "database": "unavailable",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    }
                ),
                503,
            )

    @app.errorhandler(404)
    def handle_not_found(_error: HTTPException):
        return _error_response(
            404,
            "Page Not Found",
            "The requested resource could not be found.",
        )

    @app.errorhandler(405)
    def handle_method_not_allowed(_error: HTTPException):
        return _error_response(
            405,
            "Method Not Allowed",
            "The HTTP method used is not supported for this endpoint.",
        )

    @app.errorhandler(HTTPException)
    def handle_http_exception(error: HTTPException):
        status_code = error.code or 500

        return _error_response(
            status_code,
            error.name or "Request Error",
            error.description or "An HTTP error occurred while processing the request.",
        )

    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception):
        app.logger.exception("Unhandled application error: %s", error)

        return _error_response(
            500,
            "Internal Server Error",
            "An unexpected server error occurred. Please try again later.",
        )

    return app


app = create_app()


if __name__ == "__main__":
    app.run(
        host=app.config["FLASK_HOST"],
        port=app.config["FLASK_PORT"],
        debug=app.config["DEBUG"],
    )
