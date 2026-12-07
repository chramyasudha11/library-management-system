from __future__ import annotations

import pytest

from app import create_app
from database.db import DatabaseError
from models.user import create_user


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "auth_login.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})
    with app.app_context():
        create_user(
            full_name="Alice Reader",
            email="alice@library.local",
            password="ValidPassword123!",
            role="Member",
            is_active=True,
        )
        create_user(
            full_name="Inactive User",
            email="inactive@library.local",
            password="ValidPassword123!",
            role="Member",
            is_active=False,
        )
    with app.test_client() as test_client:
        yield test_client


def test_login_success_establishes_session_and_omits_password_hash(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "  ALICE@Library.Local ", "password": "ValidPassword123!"},
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["message"] == "Login successful."
    assert payload["user"]["email"] == "alice@library.local"
    assert payload["user"]["full_name"] == "Alice Reader"
    assert payload["user"]["role"] == "Member"
    assert payload["user"]["is_active"] is True
    assert "password_hash" not in payload["user"]

    with client.session_transaction() as sess:
        assert sess["user_id"] == payload["user"]["id"]
        assert sess["user_email"] == "alice@library.local"
        assert sess["user_role"] == "Member"


def test_login_rejects_wrong_password(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "alice@library.local", "password": "WrongPassword123!"},
    )

    assert response.status_code == 401
    payload = response.get_json()
    assert payload["error"] == "Unauthorized"
    assert payload["message"] == "Invalid email or password."

    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_login_rejects_unknown_email(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "nobody@library.local", "password": "ValidPassword123!"},
    )

    assert response.status_code == 401
    payload = response.get_json()
    assert payload["message"] == "Invalid email or password."

    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_login_rejects_inactive_account_with_valid_password(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "inactive@library.local", "password": "ValidPassword123!"},
    )

    assert response.status_code == 403
    payload = response.get_json()
    assert payload["error"] == "Forbidden"
    assert "inactive" in payload["message"].lower()

    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_login_inactive_account_with_wrong_password_returns_401(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "inactive@library.local", "password": "WrongPassword!"},
    )

    assert response.status_code == 401
    assert response.get_json()["message"] == "Invalid email or password."


@pytest.mark.parametrize(
    "body",
    [
        None,
        {},
        {"email": "", "password": "ValidPassword123!"},
        {"email": "not-an-email", "password": "ValidPassword123!"},
        {"email": "alice@library.local", "password": ""},
        {"email": "alice@library.local"},
    ],
)
def test_login_rejects_invalid_payloads_with_400(client, body):
    if body is None:
        response = client.post("/api/auth/login", data="not json", content_type="text/plain")
    else:
        response = client.post("/api/auth/login", json=body)

    assert response.status_code == 400
    payload = response.get_json()
    assert payload["status_code"] == 400
    assert payload["error"] == "Bad Request"


def test_login_get_method_returns_405_json(client):
    response = client.get("/api/auth/login")

    assert response.status_code == 405
    assert response.is_json
    assert response.get_json()["status_code"] == 405


def test_login_handles_database_error_gracefully(client, monkeypatch):
    def broken_lookup(_email: str):
        raise DatabaseError("database connection lost")

    monkeypatch.setattr("routes.auth.get_user_by_email", broken_lookup)

    response = client.post(
        "/api/auth/login",
        json={"email": "alice@library.local", "password": "ValidPassword123!"},
    )

    assert response.status_code == 500
    payload = response.get_json()
    assert payload["status_code"] == 500
    assert "database connection lost" not in payload["message"]
