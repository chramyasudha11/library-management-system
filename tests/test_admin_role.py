from __future__ import annotations

import pytest

from app import create_app
from models.user import create_user, get_user_by_email, provision_initial_admin
from routes.auth import admin_required


@pytest.fixture()
def app_and_client(tmp_path):
    db_file = tmp_path / "admin_role.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})

    @app.get("/admin-page-test")
    @admin_required
    def admin_page_test():
        return "Admin Page", 200

    with app.app_context():
        create_user(
            full_name="Library Admin",
            email="admin@library.local",
            password="AdminPassword123!",
            role="Admin",
            is_active=True,
        )
        create_user(
            full_name="Library Staff",
            email="librarian@library.local",
            password="StaffPassword123!",
            role="Librarian",
            is_active=True,
        )
        create_user(
            full_name="Library Member",
            email="member@library.local",
            password="MemberPassword123!",
            role="Member",
            is_active=True,
        )

    with app.test_client() as test_client:
        yield app, test_client


def _login(client, email: str, password: str):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_admin_route_rejects_unauthenticated_requests(app_and_client):
    _, client = app_and_client

    api_resp = client.get("/api/admin/status")
    assert api_resp.status_code == 401
    assert api_resp.is_json
    assert api_resp.get_json()["error"] == "Unauthorized"

    page_resp = client.get("/admin-page-test")
    assert page_resp.status_code == 401
    assert b"Unauthorized" in page_resp.data


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("member@library.local", "MemberPassword123!"),
        ("librarian@library.local", "StaffPassword123!"),
    ],
)
def test_admin_route_blocks_member_and_librarian(app_and_client, email, password):
    _, client = app_and_client

    assert _login(client, email, password).status_code == 200

    api_resp = client.get("/api/admin/status")
    assert api_resp.status_code == 403
    assert api_resp.is_json
    assert api_resp.get_json()["error"] == "Forbidden"

    page_resp = client.get("/admin-page-test")
    assert page_resp.status_code == 403
    assert b"Forbidden" in page_resp.data


def test_admin_route_allows_authenticated_admin(app_and_client):
    _, client = app_and_client

    assert _login(client, "admin@library.local", "AdminPassword123!").status_code == 200

    api_resp = client.get("/api/admin/status")
    assert api_resp.status_code == 200
    payload = api_resp.get_json()
    assert payload["status"] == "ok"
    assert payload["admin"]["email"] == "admin@library.local"
    assert payload["admin"]["role"] == "Admin"
    assert "password_hash" not in payload["admin"]

    page_resp = client.get("/admin-page-test")
    assert page_resp.status_code == 200
    assert b"Admin Page" in page_resp.data


def test_initial_admin_provisioning_from_environment_is_safe_and_idempotent(
    tmp_path, monkeypatch
):
    db_file = tmp_path / "provisioned_admin.db"

    # Without env vars, no admin is created automatically
    app_no_env = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})
    with app_no_env.app_context():
        assert get_user_by_email("root@library.local") is None

    # Partial env vars are safely ignored
    monkeypatch.setenv("INITIAL_ADMIN_EMAIL", "root@library.local")
    monkeypatch.delenv("INITIAL_ADMIN_PASSWORD", raising=False)
    with app_no_env.app_context():
        assert provision_initial_admin() is None
        assert get_user_by_email("root@library.local") is None

    # Complete env vars provision Admin on startup and allow login to /api/admin/status
    monkeypatch.setenv("INITIAL_ADMIN_EMAIL", "root@library.local")
    monkeypatch.setenv("INITIAL_ADMIN_PASSWORD", "RootAdminPass123!")
    monkeypatch.setenv("INITIAL_ADMIN_NAME", "Root Administrator")

    app_with_env = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})
    with app_with_env.app_context():
        admin = get_user_by_email("root@library.local")
        assert admin is not None
        assert admin["role"] == "Admin"
        assert admin["full_name"] == "Root Administrator"
        assert admin["is_active"] is True
        # Idempotent on repeat calls
        assert provision_initial_admin() is None

    with app_with_env.test_client() as client:
        assert _login(client, "root@library.local", "RootAdminPass123!").status_code == 200
        assert client.get("/api/admin/status").status_code == 200


def test_public_registration_never_grants_admin_privileges(app_and_client):
    app, client = app_and_client

    reg_resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Self Register Admin",
            "email": "fakeadmin@library.local",
            "password": "ValidPassword123!",
            "role": "Admin",
        },
    )
    assert reg_resp.status_code == 403

    with app.app_context():
        assert get_user_by_email("fakeadmin@library.local") is None
