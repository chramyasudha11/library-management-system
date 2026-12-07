from __future__ import annotations

import pytest

from database.db import init_db
from models.user import create_user, get_user_by_email, update_user, verify_user_password
from security import hash_password, is_password_hashed, verify_password


def test_hash_password_is_salted_and_never_plain_text():
    raw = "LibrarySecret99!"
    hash_1 = hash_password(raw)
    hash_2 = hash_password(raw)

    assert hash_1 != raw
    assert hash_2 != raw
    assert hash_1 != hash_2
    assert is_password_hashed(hash_1) is True


def test_verify_password_correct_and_incorrect():
    stored_hash = hash_password("CorrectHorse1!")

    assert verify_password(stored_hash, "CorrectHorse1!") is True
    assert verify_password(stored_hash, "WrongPassword1!") is False
    assert verify_password(stored_hash, "") is False
    assert verify_password(stored_hash, None) is False  # type: ignore[arg-type]
    assert verify_password("not-a-valid-hash", "CorrectHorse1!") is False
    assert verify_password("", "CorrectHorse1!") is False


@pytest.mark.parametrize(
    "bad_password",
    [
        "",
        "        ",
        "short7",
        "a" * 257,
        None,
        12345678,
    ],
)
def test_hash_password_rejects_invalid_inputs(bad_password):
    with pytest.raises(ValueError):
        hash_password(bad_password)  # type: ignore[arg-type]


def test_user_model_hashes_password_on_create_and_never_stores_plaintext(tmp_path):
    db_file = tmp_path / "security_users.db"
    init_db(db_path=db_file)

    raw_pw = "ReaderPass2026!"
    created = create_user(
        full_name="Secure Reader",
        email="secure@library.local",
        password=raw_pw,
        db_path=db_file,
    )

    assert created["password_hash"] != raw_pw
    assert is_password_hashed(created["password_hash"]) is True
    assert verify_user_password(created, raw_pw) is True
    assert verify_user_password(created, "WrongPass2026!") is False


def test_user_model_rejects_plaintext_passed_as_password_hash(tmp_path):
    db_file = tmp_path / "reject_plain.db"
    init_db(db_path=db_file)

    with pytest.raises(ValueError, match="valid Werkzeug password hash"):
        create_user(
            full_name="Unsafe Attempt",
            email="unsafe@library.local",
            password_hash="plaintext123",
            db_path=db_file,
        )

    assert get_user_by_email("unsafe@library.local", db_path=db_file) is None


def test_user_model_update_password_rehashes_and_verifies(tmp_path):
    db_file = tmp_path / "update_pw.db"
    init_db(db_path=db_file)

    user = create_user(
        full_name="Update Password",
        email="pwupdate@library.local",
        password="OldPassword123!",
        db_path=db_file,
    )

    updated = update_user(
        user["id"],
        password="NewPassword456!",
        db_path=db_file,
    )
    assert updated is not None
    assert updated["password_hash"] != "NewPassword456!"
    assert updated["password_hash"] != user["password_hash"]
    assert verify_user_password(updated, "NewPassword456!") is True
    assert verify_user_password(updated, "OldPassword123!") is False
    assert verify_user_password(None, "NewPassword456!") is False
