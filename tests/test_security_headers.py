from __future__ import annotations

import pytest

from app import create_app


@pytest.fixture()
def csrf_client(tmp_path):
    db_file = tmp_path / "sec_headers.db"
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(db_file),
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
            "SECRET_KEY": "test-secret-key",
            "CSRF_ENFORCE": True,
        }
    )
    return app.test_client()


def test_security_headers_present_on_responses(csrf_client):
    resp = csrf_client.get("/health")
    assert resp.status_code == 200
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "Content-Security-Policy" in resp.headers


def test_csrf_enforcement_and_token_endpoint(csrf_client):
    # Unsafe request without token is rejected when CSRF_ENFORCE is True
    blocked = csrf_client.post("/api/auth/logout")
    assert blocked.status_code == 403

    token_resp = csrf_client.get("/api/auth/csrf-token")
    assert token_resp.status_code == 200
    token = token_resp.get_json()["csrf_token"]
    assert token

    allowed = csrf_client.post(
        "/api/auth/logout",
        headers={"X-CSRF-Token": token},
    )
    assert allowed.status_code == 200


def test_csrf_rejects_invalid_token(csrf_client):
    response = csrf_client.post(
        "/api/auth/logout",
        headers={"X-CSRF-Token": "attacker-controlled-token"},
    )

    assert response.status_code == 403
    payload = response.get_json()
    assert payload["error"] == "Forbidden"
    assert payload["status_code"] == 403
    assert payload["message"] == "Invalid or missing CSRF token."


def test_csrf_accepts_valid_form_token(csrf_client):
    token_response = csrf_client.get("/api/auth/csrf-token")
    assert token_response.status_code == 200
    token = token_response.get_json()["csrf_token"]

    response = csrf_client.post("/api/auth/logout", data={"csrf_token": token})

    assert response.status_code == 200
    assert response.get_json()["message"] == "Logged out successfully."
