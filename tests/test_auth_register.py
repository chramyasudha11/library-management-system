from __future__ import annotations

import pytest

from app import create_app
from database.db import DatabaseError
from models.user import get_user_by_email, verify_user_password
from security import is_password_hashed


@pytest.fixture()
def app_and_client(tmp_path):
    db_file = tmp_path / "auth_register.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})
    with app.test_client() as test_client:
        yield app, test_client


def test_register_success_assigns_member_hashes_password_and_omits_hash(app_and_client):
    app, client = app_and_client

    response = client.post(
        "/api/auth/register",
        json={
            "full_name": "  Jane Reader  ",
            "email": "  JANE@Library.Local ",
            "password": "StrongPassword123!",
        },
    )

    assert response.status_code == 201
    payload = response.get_json()
    assert payload["message"] == "Registration successful."
    assert payload["user"]["full_name"] == "Jane Reader"
    assert payload["user"]["email"] == "jane@library.local"
    assert payload["user"]["role"] == "Member"
    assert payload["user"]["is_active"] is True
    assert "password_hash" not in payload["user"]

    with app.app_context():
        stored = get_user_by_email("jane@library.local")
        assert stored is not None
        assert stored["password_hash"] != "StrongPassword123!"
        assert is_password_hashed(stored["password_hash"]) is True
        assert verify_user_password(stored, "StrongPassword123!") is True


def test_register_allows_explicit_member_role(app_and_client):
    _, client = app_and_client

    response = client.post(
        "/api/auth/register",
        json={
            "full_name": "Explicit Member",
            "email": "member@library.local",
            "password": "ValidPassword123",
            "role": "Member",
        },
    )

    assert response.status_code == 201
    assert response.get_json()["user"]["role"] == "Member"


@pytest.mark.parametrize("attempted_role", ["Admin", "admin", "Librarian", "superuser", 123])
def test_register_rejects_privileged_or_non_member_role(app_and_client, attempted_role):
    app, client = app_and_client

    response = client.post(
        "/api/auth/register",
        json={
            "full_name": "Sneaky Admin",
            "email": "sneaky@library.local",
            "password": "StrongPassword123!",
            "role": attempted_role,
        },
    )

    assert response.status_code == 403
    payload = response.get_json()
    assert payload["error"] == "Forbidden"
    assert payload["status_code"] == 403

    with app.app_context():
        assert get_user_by_email("sneaky@library.local") is None


def test_register_rejects_duplicate_email_case_insensitively(app_and_client):
    _, client = app_and_client

    first = client.post(
        "/api/auth/register",
        json={
            "full_name": "First User",
            "email": "dup@library.local",
            "password": "StrongPassword123!",
        },
    )
    assert first.status_code == 201

    second = client.post(
        "/api/auth/register",
        json={
            "full_name": "Second User",
            "email": "  DUP@Library.Local ",
            "password": "AnotherPassword123!",
        },
    )
    assert second.status_code == 409
    payload = second.get_json()
    assert payload["error"] == "Conflict"
    assert payload["status_code"] == 409
    assert "already exists" in payload["message"].lower()


@pytest.mark.parametrize(
    "body",
    [
        None,
        {},
        {"email": "user@library.local", "password": "StrongPassword123!"},
        {"full_name": "   ", "email": "user@library.local", "password": "StrongPassword123!"},
        {"full_name": "Jane Reader", "password": "StrongPassword123!"},
        {"full_name": "Jane Reader", "email": "  ", "password": "StrongPassword123!"},
        {"full_name": "Jane Reader", "email": "user@library.local"},
        {"full_name": "Jane Reader", "email": "user@library.local", "password": ""},
        {"full_name": "Jane Reader", "email": "user@library.local", "password": "        "},
    ],
)
def test_register_rejects_missing_or_empty_fields_with_400(app_and_client, body):
    _, client = app_and_client

    if body is None:
        response = client.post("/api/auth/register", data="not json", content_type="text/plain")
    else:
        response = client.post("/api/auth/register", json=body)

    assert response.status_code == 400
    payload = response.get_json()
    assert payload["error"] == "Bad Request"
    assert payload["status_code"] == 400


@pytest.mark.parametrize("bad_email", ["not-an-email", "user@", "@library.local", "user@domain"])
def test_register_rejects_invalid_email_format(app_and_client, bad_email):
    _, client = app_and_client

    response = client.post(
        "/api/auth/register",
        json={
            "full_name": "Jane Reader",
            "email": bad_email,
            "password": "StrongPassword123!",
        },
    )

    assert response.status_code == 400
    payload = response.get_json()
    assert payload["error"] == "Bad Request"
    assert "email" in payload["message"].lower()


@pytest.mark.parametrize(
    "weak_password",
    [
        "Short1!",
        "alllowercase123",
        "ALLUPPERCASE123",
        "NoDigitsHere!",
        "A1a" + ("x" * 255),
    ],
)
def test_register_rejects_weak_passwords(app_and_client, weak_password):
    _, client = app_and_client

    response = client.post(
        "/api/auth/register",
        json={
            "full_name": "Jane Reader",
            "email": "jane@library.local",
            "password": weak_password,
        },
    )

    assert response.status_code == 400
    payload = response.get_json()
    assert payload["error"] == "Bad Request"
    assert "password" in payload["message"].lower()


def test_register_get_method_returns_405_json(app_and_client):
    _, client = app_and_client

    response = client.get("/api/auth/register")

    assert response.status_code == 405
    assert response.is_json
    assert response.get_json()["status_code"] == 405


def test_register_handles_database_error_gracefully(app_and_client, monkeypatch):
    _, client = app_and_client

    def broken_create_user(**_kwargs):
        raise DatabaseError("sqlite disk I/O error")

    monkeypatch.setattr("routes.auth.create_user", broken_create_user)

    response = client.post(
        "/api/auth/register",
        json={
            "full_name": "Jane Reader",
            "email": "jane@library.local",
            "password": "StrongPassword123!",
        },
    )

    assert response.status_code == 500
    payload = response.get_json()
    assert payload["status_code"] == 500
    assert "sqlite disk I/O error" not in payload["message"]
