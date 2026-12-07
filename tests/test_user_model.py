from __future__ import annotations

import pytest

from app import create_app
from database.db import DatabaseError, init_db
from models.user import (
    DuplicateEmailError,
    create_user,
    email_exists,
    get_all_users,
    get_user_by_email,
    get_user_by_id,
    update_user,
)
from security import hash_password, verify_password


SAMPLE_HASH = hash_password("StrongPass123!")


@pytest.fixture()
def db_file(tmp_path):
    path = tmp_path / "users_model.db"
    init_db(db_path=path)
    return path


def test_create_user_and_normalize_fields(db_file):
    user = create_user(
        full_name="  Alice Admin  ",
        email="  ALICE@Library.Local ",
        password=None,
        password_hash=SAMPLE_HASH,
        role="Admin",
        db_path=db_file,
    )

    assert user["id"] == 1
    assert user["full_name"] == "Alice Admin"
    assert user["email"] == "alice@library.local"
    assert user["password_hash"] == SAMPLE_HASH
    assert verify_password(user["password_hash"], "StrongPass123!") is True
    assert user["role"] == "Admin"
    assert user["is_active"] is True
    assert user["created_at"]
    assert user["updated_at"]


def test_create_user_duplicate_email_raises_duplicate_email_error(db_file):
    create_user(
        full_name="First User",
        email="dup@library.local",
        password_hash=SAMPLE_HASH,
        db_path=db_file,
    )

    with pytest.raises(DuplicateEmailError, match="already exists"):
        create_user(
            full_name="Second User",
            email="DUP@library.local",
            password_hash=SAMPLE_HASH,
            db_path=db_file,
        )


def test_find_user_by_id_and_email(db_file):
    created = create_user(
        full_name="Bob Librarian",
        email="bob@library.local",
        password_hash=SAMPLE_HASH,
        role="Librarian",
        db_path=db_file,
    )

    by_id = get_user_by_id(created["id"], db_path=db_file)
    assert by_id == created

    by_email = get_user_by_email("  BOB@LIBRARY.LOCAL ", db_path=db_file)
    assert by_email == created

    assert get_user_by_id(999, db_path=db_file) is None
    assert get_user_by_email("missing@library.local", db_path=db_file) is None


def test_get_all_users_with_and_without_filters(db_file):
    assert get_all_users(db_path=db_file) == []

    u1 = create_user("Admin One", "admin1@library.local", SAMPLE_HASH, role="Admin", db_path=db_file)
    u2 = create_user("Member Active", "m1@library.local", SAMPLE_HASH, role="Member", db_path=db_file)
    u3 = create_user(
        "Member Inactive",
        "m2@library.local",
        SAMPLE_HASH,
        role="Member",
        is_active=False,
        db_path=db_file,
    )

    all_users = get_all_users(db_path=db_file)
    assert [u["id"] for u in all_users] == [u1["id"], u2["id"], u3["id"]]

    members = get_all_users(role="Member", db_path=db_file)
    assert [u["id"] for u in members] == [u2["id"], u3["id"]]

    active_members = get_all_users(role="Member", active_only=True, db_path=db_file)
    assert [u["id"] for u in active_members] == [u2["id"]]


def test_update_user_updates_fields_and_enforces_unique_email(db_file):
    u1 = create_user("User One", "one@library.local", SAMPLE_HASH, role="Member", db_path=db_file)
    create_user("User Two", "two@library.local", SAMPLE_HASH, role="Member", db_path=db_file)

    updated = update_user(
        u1["id"],
        full_name="User One Updated",
        email="ONE.NEW@library.local",
        role="Librarian",
        is_active=False,
        db_path=db_file,
    )
    assert updated is not None
    assert updated["full_name"] == "User One Updated"
    assert updated["email"] == "one.new@library.local"
    assert updated["role"] == "Librarian"
    assert updated["is_active"] is False

    assert update_user(999, full_name="Nobody", db_path=db_file) is None

    with pytest.raises(DuplicateEmailError):
        update_user(u1["id"], email="two@library.local", db_path=db_file)


def test_email_exists_checks_presence_and_exclusion(db_file):
    user = create_user("Check Email", "check@library.local", SAMPLE_HASH, db_path=db_file)

    assert email_exists("CHECK@library.local", db_path=db_file) is True
    assert email_exists("other@library.local", db_path=db_file) is False
    assert email_exists("check@library.local", exclude_user_id=user["id"], db_path=db_file) is False
    assert email_exists("check@library.local", exclude_user_id=999, db_path=db_file) is True


def test_validation_errors_on_invalid_inputs(db_file):
    with pytest.raises(ValueError):
        create_user("", "a@b.com", SAMPLE_HASH, db_path=db_file)
    with pytest.raises(ValueError):
        create_user("Name", "not-an-email", SAMPLE_HASH, db_path=db_file)
    with pytest.raises(ValueError):
        create_user("Name", "a@b.com", "", db_path=db_file)
    with pytest.raises(ValueError):
        create_user("Name", "a@b.com", SAMPLE_HASH, role="SuperUser", db_path=db_file)
    with pytest.raises(ValueError):
        create_user("Name", "a@b.com", SAMPLE_HASH, is_active=5, db_path=db_file)
    with pytest.raises(ValueError):
        get_user_by_id(0, db_path=db_file)
    with pytest.raises(ValueError):
        get_user_by_id(True, db_path=db_file)
    with pytest.raises(ValueError):
        update_user(1, db_path=db_file)


def test_user_model_works_inside_flask_app_context(tmp_path):
    db_path = tmp_path / "flask_ctx_users.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_path)})

    with app.app_context():
        created = create_user(
            full_name="Context User",
            email="ctx@library.local",
            password="ContextPassword123!",
        )
        assert email_exists("ctx@library.local") is True
        assert get_user_by_id(created["id"]) == created
        assert get_user_by_email("ctx@library.local") == created
        assert len(get_all_users()) == 1

        updated = update_user(created["id"], full_name="Context User Renamed")
        assert updated is not None
        assert updated["full_name"] == "Context User Renamed"


def test_user_model_handles_missing_schema_database_error(tmp_path):
    uninitialized_db = tmp_path / "uninitialized.db"
    uninitialized_db.touch()

    with pytest.raises(DatabaseError):
        get_all_users(db_path=uninitialized_db)
