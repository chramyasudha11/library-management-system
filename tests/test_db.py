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
