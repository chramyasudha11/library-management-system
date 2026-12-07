from __future__ import annotations

from pathlib import Path

import pytest

from app import create_app
from models.user import create_user


PROJECT_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "login_ui.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})

    with app.app_context():
        create_user(
            full_name="Admin User",
            email="admin@library.local",
            password="AdminPassword123!",
            role="Admin",
            is_active=True,
        )
        create_user(
            full_name="Librarian User",
            email="librarian@library.local",
            password="StaffPassword123!",
            role="Librarian",
            is_active=True,
        )
        create_user(
            full_name="Member User",
            email="member@library.local",
            password="MemberPassword123!",
            role="Member",
            is_active=True,
        )
        create_user(
            full_name="Inactive User",
            email="inactive@library.local",
            password="MemberPassword123!",
            role="Member",
            is_active=False,
        )

    with app.test_client() as test_client:
        yield test_client


def test_login_page_renders_required_form_elements_and_assets(client):
    resp = client.get("/login")

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'id="login-form"' in html
    assert 'id="email"' in html
    assert 'type="email"' in html
    assert 'id="password"' in html
    assert 'type="password"' in html
    assert 'id="toggle-password"' in html
    assert 'id="login-submit-btn"' in html
    assert 'id="login-spinner"' in html
    assert 'id="login-alert"' in html
    assert "js/login.js" in html
    assert "css/style.css" in html


def test_login_js_targets_real_login_api_and_role_redirects():
    login_js = (PROJECT_ROOT / "static" / "js" / "login.js").read_text(encoding="utf-8")
    assert "/api/auth/login" in login_js
    assert 'Admin: "/admin"' in login_js
    assert 'Librarian: "/librarian/operations"' in login_js
    assert 'Member: "/member"' in login_js


@pytest.mark.parametrize(
    ("email", "password", "expected_redirect"),
    [
        ("admin@library.local", "AdminPassword123!", "/admin"),
        ("librarian@library.local", "StaffPassword123!", "/librarian/operations"),
        ("member@library.local", "MemberPassword123!", "/member"),
    ],
)
def test_successful_login_and_role_redirect_destinations(
    client, email, password, expected_redirect
):
    login_resp = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login_resp.status_code == 200
    payload = login_resp.get_json()
    assert "password_hash" not in payload["user"]

    # Visiting /login while authenticated redirects based on role
    page_redirect = client.get("/login", follow_redirects=False)
    assert page_redirect.status_code == 302
    assert page_redirect.headers["Location"].endswith(expected_redirect)

    # Role destination page loads successfully
    dest_resp = client.get(expected_redirect)
    assert dest_resp.status_code == 200


@pytest.mark.parametrize(
    ("email", "password", "expected_status"),
    [
        ("member@library.local", "WrongPassword!", 401),
        ("nobody@library.local", "MemberPassword123!", 401),
        ("inactive@library.local", "MemberPassword123!", 403),
        ("not-an-email", "MemberPassword123!", 400),
    ],
)
def test_unsuccessful_login_returns_error_and_blocks_protected_pages(
    client, email, password, expected_status
):
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == expected_status
    assert resp.get_json()["message"]

    assert client.get("/admin").status_code == 401
    assert client.get("/librarian/operations").status_code == 401
    assert client.get("/member").status_code == 401
