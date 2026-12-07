from __future__ import annotations

from contextlib import contextmanager
import logging
import os
from pathlib import Path
import sqlite3
from typing import Iterator

from flask import Flask, current_app, g, has_app_context

from config import DEFAULT_DB_PATH, resolve_database_path


logger = logging.getLogger(__name__)
DEFAULT_SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


class DatabaseError(RuntimeError):
    """Raised when a SQLite connection or database operation fails."""


def get_database_path(db_path: str | Path | None = None) -> str:
    """Resolve the active SQLite database path from explicit input or Flask config."""
    if db_path is not None:
        raw = str(db_path).strip()
        if not raw:
            raise DatabaseError("Database path cannot be empty.")
        if raw == ":memory:":
            return raw
        resolved = resolve_database_path(raw)
        resolved.parent.mkdir(parents=True, exist_ok=True)
        return str(resolved)

    if has_app_context():
        configured_path = current_app.config.get("DATABASE_PATH")
        if configured_path:
            raw = str(configured_path).strip()
            if raw == ":memory:":
                return raw
            resolved = Path(raw)
            resolved.parent.mkdir(parents=True, exist_ok=True)
            return str(resolved)

        uri = str(current_app.config.get("SQLALCHEMY_DATABASE_URI", "")).strip()
        if uri == "sqlite:///:memory:":
            return ":memory:"
        if uri.startswith("sqlite:///"):
            resolved = Path(uri.removeprefix("sqlite:///"))
            resolved.parent.mkdir(parents=True, exist_ok=True)
            return str(resolved)

    resolved = resolve_database_path(os.environ.get("DATABASE_PATH"))
    if str(resolved) != ":memory:":
        resolved.parent.mkdir(parents=True, exist_ok=True)
    return str(resolved or DEFAULT_DB_PATH)


def create_connection(
    db_path: str | Path | None = None,
    timeout: float = 10.0,
) -> sqlite3.Connection:
    """Create a configured SQLite connection with Row factory and foreign keys enabled."""
    target_path = get_database_path(db_path)
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(
            target_path,
            timeout=timeout,
            detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn
    except sqlite3.Error as exc:
        if conn is not None:
            try:
                conn.close()
            except sqlite3.Error:
                pass
        logger.exception("Failed to open SQLite connection to %s", target_path)
        raise DatabaseError(f"Unable to connect to SQLite database at {target_path}.") from exc


def get_db() -> sqlite3.Connection:
    """Return the request-scoped SQLite connection, creating it if needed."""
    if not has_app_context():
        raise DatabaseError("get_db() requires an active Flask application context.")

    conn: sqlite3.Connection | None = g.get("_sqlite_db")
    if conn is None:
        conn = create_connection()
        g._sqlite_db = conn
    return conn


def close_db(exception: BaseException | None = None) -> None:
    """Close the request-scoped SQLite connection if one was opened."""
    if exception is not None:
        logger.debug("Closing SQLite connection after request exception: %s", exception)

    conn: sqlite3.Connection | None = g.pop("_sqlite_db", None)
    if conn is not None:
        try:
            conn.close()
        except sqlite3.Error as exc:
            logger.warning("Error while closing SQLite connection: %s", exc)


@contextmanager
def db_connection(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager that opens, commits/rolls back, and closes a SQLite connection."""
    conn = create_connection(db_path=db_path)
    try:
        yield conn
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        logger.exception("SQLite transaction failed and was rolled back.")
        raise DatabaseError("Database operation failed.") from exc
    except Exception:
        conn.rollback()
        raise
    finally:
        try:
            conn.close()
        except sqlite3.Error as exc:
            logger.warning("Error while closing SQLite connection: %s", exc)


def check_db_connection(db_path: str | Path | None = None) -> dict[str, object]:
    """Verify SQLite connectivity and foreign key enforcement."""
    try:
        conn = get_db() if (db_path is None and has_app_context()) else None
        if conn is not None:
            ping = conn.execute("SELECT 1 AS ok;").fetchone()
            fk_row = conn.execute("PRAGMA foreign_keys;").fetchone()
        else:
            with db_connection(db_path=db_path) as temp_conn:
                ping = temp_conn.execute("SELECT 1 AS ok;").fetchone()
                fk_row = temp_conn.execute("PRAGMA foreign_keys;").fetchone()
        return {
            "connected": bool(ping and ping["ok"] == 1),
            "foreign_keys": bool(fk_row and fk_row[0] == 1),
        }
    except sqlite3.Error as exc:
        logger.exception("Database connectivity check failed.")
        raise DatabaseError("Database connectivity check failed.") from exc


def init_db(
    db_path: str | Path | None = None,
    schema_path: str | Path | None = None,
) -> str:
    """Safely initialize the SQLite database schema without removing existing data."""
    target_schema = Path(schema_path) if schema_path is not None else DEFAULT_SCHEMA_PATH
    if not target_schema.is_file():
        raise DatabaseError(f"Database schema file not found: {target_schema}")

    try:
        schema_sql = target_schema.read_text(encoding="utf-8").strip()
    except OSError as exc:
        logger.exception("Failed to read database schema file: %s", target_schema)
        raise DatabaseError(f"Unable to read database schema file: {target_schema}") from exc

    if not schema_sql:
        raise DatabaseError(f"Database schema file is empty: {target_schema}")

    resolved_db_path = get_database_path(db_path)
    try:
        with db_connection(db_path=resolved_db_path) as conn:
            conn.executescript(schema_sql)
    except (DatabaseError, sqlite3.Error) as exc:
        logger.exception("Database initialization failed for %s", resolved_db_path)
        raise DatabaseError(f"Failed to initialize database at {resolved_db_path}.") from exc

    return resolved_db_path


def init_db_app(app: Flask) -> None:
    """Register database teardown handler and CLI command with the Flask app."""
    app.teardown_appcontext(close_db)

    @app.cli.command("init-db")
    def init_db_command() -> None:
        """Initialize the SQLite database tables."""
        db_file = init_db()
        print(f"Initialized database at {db_file}")
