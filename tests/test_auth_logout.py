from __future__ import annotations

from flask import jsonify
import pytest

from app import create_app
from models.user import create_user, update_user
from routes.auth import login_required


@pytest.fixture()
def app_and_client(tmp_path):
    db_file = tmp_path / "auth_logout.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})

    @app.get("/api/protected-test")
    @login_required
    def protected_test_route():
        return jsonify({"status": "allowed"}), 200

    with app.app_context():
        create_user(
            full_name="Bob Reader",
            email="bob@library.local",
            password="ValidPassword123!",
            role="Member",
            is_active=True,
        )

    with app.test_client() as test_client:
        yield app, test_client


def test_login_logout_and_protected_route_access(app_and_client):
    _, client = app_and_client

    # Unauthenticated access is blocked
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/protected-test").status_code == 401

    # Login establishes session and grants access
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "bob@library.local", "password": "ValidPassword123!"},
    )
    assert login_resp.status_code == 200

    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 200
    me_payload = me_resp.get_json()
    assert me_payload["user"]["email"] == "bob@library.local"
    assert "password_hash" not in me_payload["user"]

    protected_resp = client.get("/api/protected-test")
    assert protected_resp.status_code == 200
    assert protected_resp.get_json() == {"status": "allowed"}

    # Logout clears session
    logout_resp = client.post("/api/auth/logout")
    assert logout_resp.status_code == 200
    assert logout_resp.is_json
    assert logout_resp.get_json() == {"message": "Logout successful."}

    with client.session_transaction() as sess:
        assert "user_id" not in sess
        assert "user_email" not in sess
        assert "user_role" not in sess

    # Protected routes are blocked again after logout
    after_me = client.get("/api/auth/me")
    assert after_me.status_code == 401
    assert after_me.get_json()["error"] == "Unauthorized"

    after_protected = client.get("/api/protected-test")
    assert after_protected.status_code == 401
    assert after_protected.get_json()["error"] == "Unauthorized"


def test_logout_when_already_logged_out_is_safe_and_idempotent(app_and_client):
    _, client = app_and_client

    first_logout = client.post("/api/auth/logout")
    assert first_logout.status_code == 200
    assert first_logout.get_json() == {"message": "Logout successful."}

    # Login then log out twice
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "bob@library.local", "password": "ValidPassword123!"},
        ).status_code
        == 200
    )
    assert client.post("/api/auth/logout").status_code == 200
    second_logout = client.post("/api/auth/logout")
    assert second_logout.status_code == 200
    assert second_logout.get_json() == {"message": "Logout successful."}


def test_logout_get_method_returns_405_json(app_and_client):
    _, client = app_and_client

    response = client.get("/api/auth/logout")

    assert response.status_code == 405
    assert response.is_json
    assert response.get_json()["status_code"] == 405


def test_protected_route_clears_session_if_user_becomes_inactive(app_and_client):
    app, client = app_and_client

    login_resp = client.post(
        "/api/auth/login",
        json={"email": "bob@library.local", "password": "ValidPassword123!"},
    )
    assert login_resp.status_code == 200
    user_id = login_resp.get_json()["user"]["id"]

    with app.app_context():
        update_user(user_id, is_active=False)

    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 401
    with client.session_transaction() as sess:
        assert "user_id" not in sess
