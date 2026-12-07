from __future__ import annotations

from datetime import datetime, timezone
import logging
import os
from typing import Any

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException


APP_TITLE = "Library Management System"
SERVICE_NAME = "library-management-system"


def _wants_json_response() -> bool:
    """Return True when the client prefers JSON over HTML."""
    if request.path.startswith("/health"):
        return True
    best = request.accept_mimetypes.best_match(["application/json", "text/html"])
    return (
        best == "application/json"
        and request.accept_mimetypes[best] > request.accept_mimetypes["text/html"]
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


def parse_port(raw_port: str | None, default: int = 5000) -> int:
    """Validate and parse a TCP port from configuration."""
    if raw_port is None or raw_port.strip() == "":
        return default
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise ValueError(f"Invalid FLASK_PORT value: {raw_port!r}") from exc
    if not 1 <= port <= 65535:
        raise ValueError(f"FLASK_PORT must be between 1 and 65535, got {port}")
    return port


def parse_debug_flag(raw_debug: str | None) -> bool:
    """Parse boolean debug flag safely from an environment string."""
    if not raw_debug:
        return False
    return raw_debug.strip().lower() in {"1", "true", "yes", "on"}


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Create and configure the Flask application instance."""
    load_dotenv()
    app = Flask(__name__)
    app.config.from_mapping(
        APP_TITLE=APP_TITLE,
        SERVICE_NAME=SERVICE_NAME,
        JSON_SORT_KEYS=False,
    )
    if test_config:
        app.config.update(test_config)

    if not app.logger.handlers:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        )

    @app.get("/")
    def home():
        return render_template("index.html")

    @app.get("/health")
    def health_check():
        return (
            jsonify(
                {
                    "status": "ok",
                    "service": app.config["SERVICE_NAME"],
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            ),
            200,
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
    host = os.environ.get("FLASK_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = parse_port(os.environ.get("FLASK_PORT"))
    debug = parse_debug_flag(os.environ.get("FLASK_DEBUG"))
    app.run(host=host, port=port, debug=debug)
