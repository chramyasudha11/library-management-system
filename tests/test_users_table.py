from __future__ import annotations

import pytest

from app import create_app
from database.db import DatabaseError, db_connection, init_db


def test_users_table_has_expected_columns(tmp_path):
    db_file = tmp_path / "users_schema.db"
    init_db(db_path=db_file)

    with db_connection(db_file) as conn:
        columns = conn.execute("PRAGMA table_info(users);").fetchall()

    col_info = {row["name"]: row for row in columns}
    assert list(col_info.keys()) == [
        "id",
        "full_name",
        "email",
        "password_hash",
        "role",
        "is_active",
        "created_at",
        "updated_at",
    ]
    assert col_info["id"]["pk"] == 1
    assert col_info["full_name"]["notnull"] == 1
    assert col_info["email"]["notnull"] == 1
    assert col_info["password_hash"]["notnull"] == 1
    assert col_info["role"]["notnull"] == 1
    assert col_info["is_active"]["notnull"] == 1
    assert col_info["created_at"]["notnull"] == 1
    assert col_info["updated_at"]["notnull"] == 1


def test_users_primary_key_and_unique_email_enforced(tmp_path):
    db_file = tmp_path / "users_unique.db"
    init_db(db_path=db_file)

    with db_connection(db_file) as conn:
        conn.execute(
            "INSERT INTO users (full_name, email, password_hash, role) "
            "VALUES ('Alice Admin', 'alice@library.local', 'hash_a', 'Admin');"
        )
        row = conn.execute(
            "SELECT id, full_name, email, role, is_active, created_at, updated_at "
            "FROM users WHERE email = 'alice@library.local';"
        ).fetchone()
        assert row["id"] == 1
        assert row["is_active"] == 1
        assert row["created_at"]
        assert row["updated_at"]

    with pytest.raises(DatabaseError):
        with db_connection(db_file) as conn:
            conn.execute(
                "INSERT INTO users (full_name, email, password_hash, role) "
                "VALUES ('Duplicate Email', 'alice@library.local', 'hash_b', 'Member');"
            )


@pytest.mark.parametrize(
    "sql,params",
    [
        (
            "INSERT INTO users (full_name, email, password_hash) VALUES (?, ?, ?);",
            (None, "nullname@library.local", "hash_1"),
        ),
        (
            "INSERT INTO users (full_name, email, password_hash) VALUES (?, ?, ?);",
            ("No Email", None, "hash_2"),
        ),
        (
            "INSERT INTO users (full_name, email, password_hash) VALUES (?, ?, ?);",
            ("No Password", "nopass@library.local", None),
        ),
    ],
)
def test_users_required_fields_cannot_be_null(tmp_path, sql, params):
    db_file = tmp_path / "users_notnull.db"
    init_db(db_path=db_file)

    with pytest.raises(DatabaseError):
        with db_connection(db_file) as conn:
            conn.execute(sql, params)


@pytest.mark.parametrize("valid_role", ["Admin", "Librarian", "Member"])
def test_users_accepts_valid_roles(tmp_path, valid_role):
    db_file = tmp_path / f"users_role_{valid_role}.db"
    init_db(db_path=db_file)

    with db_connection(db_file) as conn:
        conn.execute(
            "INSERT INTO users (full_name, email, password_hash, role) "
            "VALUES (?, ?, ?, ?);",
            ("Role User", f"{valid_role.lower()}@library.local", "hash_ok", valid_role),
        )
        saved = conn.execute("SELECT role FROM users;").fetchone()
        assert saved["role"] == valid_role


@pytest.mark.parametrize("invalid_role", ["Guest", "admin", "member", ""])
def test_users_rejects_invalid_roles(tmp_path, invalid_role):
    db_file = tmp_path / "users_bad_role.db"
    init_db(db_path=db_file)

    with pytest.raises(DatabaseError):
        with db_connection(db_file) as conn:
            conn.execute(
                "INSERT INTO users (full_name, email, password_hash, role) "
                "VALUES ('Bad Role', 'bad@library.local', 'hash_x', ?);",
                (invalid_role,),
            )


def test_users_defaults_and_updated_at_trigger(tmp_path):
    db_file = tmp_path / "users_timestamps.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})
    assert app is not None

    with db_connection(db_file) as conn:
        conn.execute(
            "INSERT INTO users (full_name, email, password_hash, created_at, updated_at) "
            "VALUES ('Default Member', 'member@library.local', 'hash_m', '2025-01-01 00:00:00', '2025-01-01 00:00:00');"
        )
        inserted = conn.execute(
            "SELECT role, is_active, created_at, updated_at FROM users WHERE email = 'member@library.local';"
        ).fetchone()
        assert inserted["role"] == "Member"
        assert inserted["is_active"] == 1

        conn.execute(
            "UPDATE users SET full_name = 'Updated Member' WHERE email = 'member@library.local';"
        )
        updated = conn.execute(
            "SELECT created_at, updated_at FROM users WHERE email = 'member@library.local';"
        ).fetchone()
        assert updated["created_at"] == "2025-01-01 00:00:00"
        assert updated["updated_at"] != "2025-01-01 00:00:00"
