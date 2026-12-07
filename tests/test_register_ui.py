from __future__ import annotations

from pathlib import Path

import pytest

from app import create_app
from models.user import create_user, get_user_by_email


PROJECT_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def app_and_client(tmp_path):
    db_file = tmp_path / "register_ui.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})

    with app.app_context():
        create_user(
            full_name="Existing Member",
            email="existing@library.local",
            password="ValidPassword123!",
            role="Member",
            is_active=True,
        )

    with app.test_client() as test_client:
        yield app, test_client


def test_register_page_renders_required_fields_toggles_and_login_link(app_and_client):
    _, client = app_and_client

    resp = client.get("/register")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert 'id="register-form"' in html
    assert 'id="full_name"' in html
    assert 'id="email"' in html
    assert 'id="password"' in html
    assert 'id="confirm_password"' in html
    assert 'id="toggle-password"' in html
    assert 'id="toggle-confirm-password"' in html
    assert 'id="register-submit-btn"' in html
    assert 'id="register-spinner"' in html
    assert 'id="register-alert"' in html
    assert 'href="/login"' in html
    assert "js/register.js" in html
    assert "css/style.css" in html

    # Public Member registration only: no role selector
    assert "<select" not in html
    assert 'name="role"' not in html


def test_register_js_targets_real_registration_api_and_validates_confirm_password():
    register_js = (PROJECT_ROOT / "static" / "js" / "register.js").read_text(
        encoding="utf-8"
    )
    assert "/api/auth/register" in register_js
    assert "confirm_password" in register_js
    assert "Passwords do not match." in register_js


def test_register_page_redirects_authenticated_user(app_and_client):
    _, client = app_and_client

    assert (
        client.post(
            "/api/auth/login",
            json={"email": "existing@library.local", "password": "ValidPassword123!"},
        ).status_code
        == 200
    )

    resp = client.get("/register", follow_redirects=False)
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/member")


def test_valid_registration_creates_member_and_allows_login(app_and_client):
    app, client = app_and_client

    reg_resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "New Member",
            "email": "newmember@library.local",
            "password": "StrongPassword123!",
        },
    )
    assert reg_resp.status_code == 201
    user_data = reg_resp.get_json()["user"]
    assert user_data["role"] == "Member"
    assert "password_hash" not in user_data

    login_resp = client.post(
        "/api/auth/login",
        json={"email": "newmember@library.local", "password": "StrongPassword123!"},
    )
    assert login_resp.status_code == 200
    assert client.get("/member").status_code == 200
    assert client.get("/admin").status_code == 403

    with app.app_context():
        stored = get_user_by_email("newmember@library.local")
        assert stored is not None
        assert stored["role"] == "Member"


@pytest.mark.parametrize(
    ("payload", "expected_status"),
    [
        ({"full_name": "", "email": "a@library.local", "password": "StrongPassword123!"}, 400),
        ({"full_name": "Test", "email": "bad-email", "password": "StrongPassword123!"}, 400),
        ({"full_name": "Test", "email": "a@library.local", "password": "weak"}, 400),
        ({"full_name": "Test", "email": "existing@library.local", "password": "StrongPassword123!"}, 409),
        (
            {
                "full_name": "Test",
                "email": "adminattempt@library.local",
                "password": "StrongPassword123!",
                "role": "Admin",
            },
            403,
        ),
    ],
)
def test_invalid_registration_details_are_rejected(app_and_client, payload, expected_status):
    _, client = app_and_client

    resp = client.post("/api/auth/register", json=payload)
    assert resp.status_code == expected_status
    assert resp.get_json()["message"]
