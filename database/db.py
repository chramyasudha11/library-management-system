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


_BOOKS_REQUIRED_COLUMNS = {
    "id",
    "isbn",
    "title",
    "author",
    "publisher",
    "publication_year",
    "category_id",
    "total_copies",
    "available_copies",
    "description",
    "created_at",
    "updated_at",
}

_CATEGORIES_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT,
    created_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP),
    updated_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP)
);
"""

_BOOKS_TABLE_SQL = """
CREATE TABLE {table_name} (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    isbn TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    author TEXT NOT NULL,
    publisher TEXT,
    publication_year INTEGER,
    category_id INTEGER,
    total_copies INTEGER NOT NULL DEFAULT 0 CHECK (total_copies >= 0),
    available_copies INTEGER NOT NULL DEFAULT 0 CHECK (available_copies >= 0 AND available_copies <= total_copies),
    description TEXT,
    created_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP),
    updated_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP),
    FOREIGN KEY (category_id) REFERENCES categories (id) ON DELETE SET NULL ON UPDATE CASCADE
);
"""


def _books_table_info(conn: sqlite3.Connection) -> dict[str, sqlite3.Row]:
    """Return column metadata for the existing books table."""
    return {
        row["name"]: row
        for row in conn.execute("PRAGMA table_info(books);").fetchall()
    }


def _books_table_needs_rebuild(
    conn: sqlite3.Connection,
    columns: dict[str, sqlite3.Row],
) -> bool:
    """Return True when an existing books table lacks the required schema."""
    if not _BOOKS_REQUIRED_COLUMNS.issubset(columns):
        return True
    if columns["isbn"]["notnull"] != 1:
        return True
    for column_name in ("total_copies", "available_copies"):
        if str(columns[column_name]["dflt_value"]) != "0":
            return True

    foreign_keys = conn.execute("PRAGMA foreign_key_list(books);").fetchall()
    return not any(
        fk["from"] == "category_id" and fk["table"] == "categories"
        for fk in foreign_keys
    )


def _books_copy_expressions(columns: dict[str, sqlite3.Row]) -> dict[str, str]:
    """Map legacy books columns onto the current books schema."""
    def source(column_name: str, fallback: str = "NULL") -> str:
        return column_name if column_name in columns else fallback

    if "isbn" in columns:
        isbn_expr = (
            "CASE "
            "WHEN isbn IS NULL OR TRIM(isbn) = '' THEN 'MIGRATED-' || id "
            "WHEN (SELECT COUNT(*) FROM books b2 WHERE b2.isbn = books.isbn) > 1 "
            "THEN isbn || '-MIGRATED-' || id "
            "ELSE isbn END"
        )
    else:
        isbn_expr = "'MIGRATED-' || id"

    if "title" in columns:
        title_expr = (
            "CASE WHEN title IS NULL OR TRIM(title) = '' "
            "THEN 'Untitled #' || id ELSE title END"
        )
    else:
        title_expr = "'Untitled #' || id"

    if "author" in columns:
        author_expr = (
            "CASE WHEN author IS NULL OR TRIM(author) = '' "
            "THEN 'Unknown Author' ELSE author END"
        )
    else:
        author_expr = "'Unknown Author'"

    if "publication_year" in columns and "published_year" in columns:
        publication_expr = "COALESCE(publication_year, published_year)"
    elif "publication_year" in columns:
        publication_expr = "publication_year"
    elif "published_year" in columns:
        publication_expr = "published_year"
    else:
        publication_expr = "NULL"

    category_lookup = (
        "(SELECT c.id FROM categories c WHERE c.name = TRIM(books.category))"
    )
    if "category_id" in columns and "category" in columns:
        category_expr = f"COALESCE(category_id, {category_lookup})"
    elif "category_id" in columns:
        category_expr = "category_id"
    elif "category" in columns:
        category_expr = category_lookup
    else:
        category_expr = "NULL"

    if "total_copies" in columns:
        total_expr = "MAX(COALESCE(total_copies, 0), 0)"
    elif "available_copies" in columns:
        total_expr = "MAX(COALESCE(available_copies, 0), 0)"
    else:
        total_expr = "0"

    if "available_copies" in columns:
        available_expr = (
            f"MIN(MAX(COALESCE(available_copies, 0), 0), {total_expr})"
        )
    else:
        available_expr = total_expr

    if "created_at" in columns:
        created_expr = "COALESCE(created_at, CURRENT_TIMESTAMP)"
    else:
        created_expr = "CURRENT_TIMESTAMP"

    if "updated_at" in columns and "created_at" in columns:
        updated_expr = "COALESCE(updated_at, created_at, CURRENT_TIMESTAMP)"
    elif "updated_at" in columns:
        updated_expr = "COALESCE(updated_at, CURRENT_TIMESTAMP)"
    elif "created_at" in columns:
        updated_expr = "COALESCE(created_at, CURRENT_TIMESTAMP)"
    else:
        updated_expr = "CURRENT_TIMESTAMP"

    return {
        "isbn": isbn_expr,
        "title": title_expr,
        "author": author_expr,
        "publisher": source("publisher"),
        "publication_year": publication_expr,
        "category_id": category_expr,
        "total_copies": total_expr,
        "available_copies": available_expr,
        "description": source("description"),
        "created_at": created_expr,
        "updated_at": updated_expr,
    }


def _migrate_books_table(conn: sqlite3.Connection) -> None:
    """Upgrade a legacy books table in place while preserving every row."""
    table_exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'books';"
    ).fetchone()
    if not table_exists:
        return

    columns = _books_table_info(conn)
    if not _books_table_needs_rebuild(conn, columns):
        return

    expressions = _books_copy_expressions(columns)
    insert_sql = f"""
        INSERT INTO books_new (
            id, isbn, title, author, publisher, publication_year, category_id,
            total_copies, available_copies, description, created_at, updated_at
        )
        SELECT
            id,
            {expressions["isbn"]},
            {expressions["title"]},
            {expressions["author"]},
            {expressions["publisher"]},
            {expressions["publication_year"]},
            {expressions["category_id"]},
            {expressions["total_copies"]},
            {expressions["available_copies"]},
            {expressions["description"]},
            {expressions["created_at"]},
            {expressions["updated_at"]}
        FROM books;
    """

    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF;")
    try:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            conn.execute(_CATEGORIES_TABLE_SQL)
            if "category" in columns:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO categories (name)
                    SELECT DISTINCT TRIM(category)
                    FROM books
                    WHERE category IS NOT NULL AND TRIM(category) <> '';
                    """
                )

            conn.execute("DROP TABLE IF EXISTS books_new;")
            conn.execute(_BOOKS_TABLE_SQL.format(table_name="books_new"))
            conn.execute(insert_sql)
            conn.execute("DROP TABLE books;")
            conn.execute("ALTER TABLE books_new RENAME TO books;")
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON;")

    violations = conn.execute("PRAGMA foreign_key_check;").fetchall()
    if violations:
        logger.warning(
            "Foreign key violations remain after books table migration: %s",
            [tuple(row) for row in violations],
        )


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
            _migrate_books_table(conn)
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
