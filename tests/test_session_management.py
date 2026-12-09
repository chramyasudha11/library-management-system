from __future__ import annotations

from datetime import datetime, timedelta, timezone

from flask import jsonify
import pytest

from app import create_app
from config import ProductionConfig
from database.db import DatabaseError
from models.user import create_user, update_user
from routes.auth import get_authenticated_user, login_required


@pytest.fixture()
def app_and_client(tmp_path):
    db_file = tmp_path / "session_mgmt.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})

    @app.get("/api/protected-resource")
    @login_required
    def protected_api():
        user = get_authenticated_user()
        assert user is not None
        return jsonify({"user_id": user["id"], "email": user["email"]}), 200

    @app.get("/protected-page")
    @login_required
    def protected_page():
        return "Protected Dashboard", 200

    @app.get("/session-check")
    def session_check():
        user = get_authenticated_user()
        return jsonify({"authenticated": user is not None}), 200

    with app.app_context():
        create_user(
            full_name="Session User",
            email="session@library.local",
            password="ValidPassword123!",
            role="Member",
            is_active=True,
        )

    with app.test_client() as test_client:
        yield app, test_client


def test_session_cookie_security_defaults_and_headers(app_and_client):
    app, client = app_and_client

    assert app.config["SESSION_COOKIE_NAME"] == "lms_session"
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert app.config["SESSION_REFRESH_EACH_REQUEST"] is True
    assert app.config["PERMANENT_SESSION_LIFETIME"] == timedelta(minutes=60)
    assert app.config["SESSION_COOKIE_SECURE"] is False

    prod_cfg = ProductionConfig()
    assert prod_cfg.SESSION_COOKIE_SECURE is True
    assert prod_cfg.SESSION_COOKIE_HTTPONLY is True
    assert prod_cfg.SESSION_COOKIE_SAMESITE == "Lax"

    resp = client.post(
        "/api/auth/login",
        json={"email": "session@library.local", "password": "ValidPassword123!"},
    )
    assert resp.status_code == 200
    cookie_header = resp.headers.get("Set-Cookie", "")
    assert "lms_session=" in cookie_header
    assert "HttpOnly" in cookie_header
    assert "SameSite=Lax" in cookie_header


def test_unauthenticated_access_blocked_for_api_and_html_routes(app_and_client):
    _, client = app_and_client

    api_resp = client.get("/api/protected-resource")
    assert api_resp.status_code == 401
    assert api_resp.is_json
    assert api_resp.get_json()["error"] == "Unauthorized"

    page_resp = client.get("/protected-page")
    assert page_resp.status_code == 401
    assert b"Unauthorized" in page_resp.data

    check_resp = client.get("/session-check")
    assert check_resp.status_code == 200
    assert check_resp.get_json() == {"authenticated": False}


def test_authenticated_helper_and_protected_routes_after_login_and_logout(app_and_client):
    _, client = app_and_client

    login_resp = client.post(
        "/api/auth/login",
        json={"email": "session@library.local", "password": "ValidPassword123!"},
    )
    assert login_resp.status_code == 200

    assert client.get("/session-check").get_json() == {"authenticated": True}

    api_resp = client.get("/api/protected-resource")
    assert api_resp.status_code == 200
    assert api_resp.get_json()["email"] == "session@library.local"

    page_resp = client.get("/protected-page")
    assert page_resp.status_code == 200
    assert b"Protected Dashboard" in page_resp.data

    logout_resp = client.post("/api/auth/logout")
    assert logout_resp.status_code == 200

    assert client.get("/session-check").get_json() == {"authenticated": False}
    assert client.get("/api/protected-resource").status_code == 401
    assert client.get("/protected-page").status_code == 401


def test_expired_session_is_cleared_and_blocks_protected_access(app_and_client):
    _, client = app_and_client

    assert (
        client.post(
            "/api/auth/login",
            json={"email": "session@library.local", "password": "ValidPassword123!"},
        ).status_code
        == 200
    )

    with client.session_transaction() as sess:
        assert "expires_at" in sess
        sess["expires_at"] = (datetime.now(timezone.utc) - timedelta(seconds=5)).timestamp()

    resp = client.get("/api/protected-resource")
    assert resp.status_code == 401
    assert resp.get_json()["error"] == "Unauthorized"

    with client.session_transaction() as sess:
        assert "user_id" not in sess
        assert "expires_at" not in sess


def test_malformed_session_expiry_is_treated_as_expired(app_and_client):
    _, client = app_and_client

    assert (
        client.post(
            "/api/auth/login",
            json={"email": "session@library.local", "password": "ValidPassword123!"},
        ).status_code
        == 200
    )

    with client.session_transaction() as sess:
        sess["expires_at"] = "invalid-timestamp"

    assert client.get("/api/protected-resource").status_code == 401
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_session_expiry_refreshes_on_authenticated_request(app_and_client):
    _, client = app_and_client

    assert (
        client.post(
            "/api/auth/login",
            json={"email": "session@library.local", "password": "ValidPassword123!"},
        ).status_code
        == 200
    )

    with client.session_transaction() as sess:
        near_expiry = (datetime.now(timezone.utc) + timedelta(minutes=1)).timestamp()
        sess["expires_at"] = near_expiry

    assert client.get("/api/protected-resource").status_code == 200

    with client.session_transaction() as sess:
        assert sess["expires_at"] > near_expiry + 60


def test_session_invalidated_when_user_deactivated_or_missing(app_and_client):
    app, client = app_and_client

    login_resp = client.post(
        "/api/auth/login",
        json={"email": "session@library.local", "password": "ValidPassword123!"},
    )
    user_id = login_resp.get_json()["user"]["id"]

    with app.app_context():
        update_user(user_id, is_active=False)

    assert client.get("/api/protected-resource").status_code == 401
    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_login_required_handles_database_error_gracefully(app_and_client, monkeypatch):
    _, client = app_and_client

    assert (
        client.post(
            "/api/auth/login",
            json={"email": "session@library.local", "password": "ValidPassword123!"},
        ).status_code
        == 200
    )

    def broken_lookup(_user_id: int):
        raise DatabaseError("database offline")

    monkeypatch.setattr("routes.auth.get_user_by_id", broken_lookup)

    resp = client.get("/api/protected-resource")
    assert resp.status_code == 500
    assert "database offline" not in resp.get_json()["message"]


def test_session_is_cleared_when_authenticated_user_no_longer_exists(app_and_client, monkeypatch):
    _, client = app_and_client

    login_response = client.post(
        "/api/auth/login",
        json={"email": "session@library.local", "password": "ValidPassword123!"},
    )
    assert login_response.status_code == 200

    def missing_user(_user_id: int):
        return None

    monkeypatch.setattr("routes.auth.get_user_by_id", missing_user)

    response = client.get("/api/protected-resource")

    assert response.status_code == 401
    assert response.get_json()["error"] == "Unauthorized"
    with client.session_transaction() as sess:
        assert "user_id" not in sess
        assert "user_email" not in sess
        assert "user_role" not in sess
