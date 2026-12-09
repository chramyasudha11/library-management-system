from __future__ import annotations

import sqlite3

from flask import g
import pytest

from app import create_app
from database.db import (
    DatabaseError,
    check_db_connection,
    close_db,
    create_connection,
    db_connection,
    get_database_path,
    get_db,
    init_db,
)


def test_create_connection_enables_row_factory_and_foreign_keys(tmp_path):
    db_file = tmp_path / "test_library.db"
    conn = create_connection(db_file)
    try:
        assert conn.row_factory is sqlite3.Row
        fk_status = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        assert fk_status == 1

        row = conn.execute("SELECT 42 AS answer, 'lms' AS name;").fetchone()
        assert row["answer"] == 42
        assert row["name"] == "lms"
    finally:
        conn.close()


def test_foreign_key_constraint_is_enforced(tmp_path):
    db_file = tmp_path / "fk_test.db"
    with db_connection(db_file) as conn:
        conn.execute("CREATE TABLE parent (id INTEGER PRIMARY KEY);")
        conn.execute(
            "CREATE TABLE child ("
            "id INTEGER PRIMARY KEY, "
            "parent_id INTEGER NOT NULL, "
            "FOREIGN KEY (parent_id) REFERENCES parent(id)"
            ");"
        )

    with pytest.raises(DatabaseError):
        with db_connection(db_file) as conn:
            conn.execute("INSERT INTO child (parent_id) VALUES (999);")


def test_db_connection_context_manager_commits_and_closes(tmp_path):
    db_file = tmp_path / "ctx_test.db"
    with db_connection(db_file) as conn:
        conn.execute("CREATE TABLE sample (val TEXT);")
        conn.execute("INSERT INTO sample (val) VALUES ('persisted');")

    # Connection must be closed after exiting context manager
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1;")

    with db_connection(db_file) as verify_conn:
        row = verify_conn.execute("SELECT val FROM sample;").fetchone()
        assert row["val"] == "persisted"


def test_flask_app_context_reuses_and_closes_connection(tmp_path):
    db_file = tmp_path / "app_ctx.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})

    with app.app_context():
        assert get_database_path() == str(db_file)
        conn1 = get_db()
        conn2 = get_db()
        assert conn1 is conn2
        assert g.get("_sqlite_db") is conn1
        status = check_db_connection()
        assert status == {"connected": True, "foreign_keys": True}

    # Teardown handler should have closed conn1 on app_context exit
    with pytest.raises(sqlite3.ProgrammingError):
        conn1.execute("SELECT 1;")


def test_get_db_outside_app_context_raises_database_error():
    with pytest.raises(DatabaseError, match="application context"):
        get_db()


def test_close_db_is_safe_when_no_connection_opened(tmp_path):
    app = create_app({"TESTING": True, "DATABASE_PATH": str(tmp_path / "unused.db")})
    with app.app_context():
        close_db()


def test_invalid_database_path_raises_database_error(tmp_path):
    with pytest.raises(DatabaseError):
        create_connection("")

    # Pointing SQLite at a directory path should raise DatabaseError
    with pytest.raises(DatabaseError):
        create_connection(tmp_path)


def test_health_endpoint_reports_database_status(tmp_path):
    db_file = tmp_path / "health.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})
    with app.test_client() as client:
        response = client.get("/health")
        assert response.status_code == 200
        payload = response.get_json()
        assert payload["status"] == "ok"
        assert payload["database"] == "connected"
        assert payload["foreign_keys"] is True


def test_init_db_creates_database_file_and_tables(tmp_path):
    db_file = tmp_path / "nested" / "library.db"
    assert not db_file.exists()

    initialized_path = init_db(db_path=db_file)

    assert initialized_path == str(db_file)
    assert db_file.is_file()

    with db_connection(db_file) as conn:
        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table';"
            ).fetchall()
        }
        assert {"users", "books", "borrow_records"}.issubset(tables)


def test_init_db_is_repeatable_and_preserves_existing_records(tmp_path):
    db_file = tmp_path / "repeatable.db"
    init_db(db_path=db_file)

    with db_connection(db_file) as conn:
        conn.execute(
            "INSERT INTO users (full_name, email, password_hash, role) "
            "VALUES ('Alice Reader', 'alice@example.com', 'hash_123', 'Member');"
        )
        conn.execute(
            "INSERT INTO books (isbn, title, author, total_copies, available_copies) "
            "VALUES ('9780132350884', 'Clean Code', 'Robert C. Martin', 3, 3);"
        )

    # Re-run initialization multiple times
    init_db(db_path=db_file)
    init_db(db_path=db_file)

    with db_connection(db_file) as conn:
        user_count = conn.execute("SELECT COUNT(*) AS cnt FROM users;").fetchone()["cnt"]
        book_count = conn.execute("SELECT COUNT(*) AS cnt FROM books;").fetchone()["cnt"]
        assert user_count == 1
        assert book_count == 1


def test_init_db_handles_missing_and_invalid_schema(tmp_path):
    db_file = tmp_path / "err.db"

    with pytest.raises(DatabaseError, match="schema file not found"):
        init_db(db_path=db_file, schema_path=tmp_path / "missing.sql")

    empty_schema = tmp_path / "empty.sql"
    empty_schema.write_text("   ", encoding="utf-8")
    with pytest.raises(DatabaseError, match="empty"):
        init_db(db_path=db_file, schema_path=empty_schema)

    broken_schema = tmp_path / "broken.sql"
    broken_schema.write_text("CREATE TABLE INVALID SYNTAX (;", encoding="utf-8")
    with pytest.raises(DatabaseError, match="Failed to initialize database"):
        init_db(db_path=db_file, schema_path=broken_schema)


def test_create_app_initializes_database_on_startup(tmp_path):
    db_file = tmp_path / "startup.db"
    assert not db_file.exists()

    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})
    assert db_file.is_file()

    with app.app_context():
        tables = {
            row["name"]
            for row in get_db().execute(
                "SELECT name FROM sqlite_master WHERE type = 'table';"
            ).fetchall()
        }
        assert {"users", "books", "borrow_records"}.issubset(tables)


def test_init_db_cli_command(tmp_path):
    db_file = tmp_path / "cli.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})
    runner = app.test_cli_runner()

    result = runner.invoke(args=["init-db"])
    assert result.exit_code == 0
    assert "Initialized database at" in result.output
    assert db_file.is_file()


def test_db_connection_context_manager_rolls_back_on_application_error(tmp_path):
    db_file = tmp_path / "rollback_application_error.db"

    with db_connection(db_file) as conn:
        conn.execute("CREATE TABLE rollback_sample (value TEXT NOT NULL);")

    with pytest.raises(RuntimeError, match="abort transaction"):
        with db_connection(db_file) as conn:
            conn.execute(
                "INSERT INTO rollback_sample (value) VALUES ('must not persist');"
            )
            raise RuntimeError("abort transaction")

    with db_connection(db_file) as conn:
        count = conn.execute(
            "SELECT COUNT(*) AS count FROM rollback_sample;"
        ).fetchone()["count"]

    assert count == 0
