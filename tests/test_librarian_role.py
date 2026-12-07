from __future__ import annotations

import pytest

from app import create_app
from models.user import create_user


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "librarian_role.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})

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
        yield test_client


def _login(client, email: str, password: str):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_librarian_routes_reject_unauthenticated_requests(client):
    api_resp = client.get("/api/librarian/status")
    assert api_resp.status_code == 401
    assert api_resp.is_json
    assert api_resp.get_json()["error"] == "Unauthorized"

    page_resp = client.get("/librarian/operations")
    assert page_resp.status_code == 401
    assert b"Unauthorized" in page_resp.data


def test_member_is_blocked_from_librarian_and_admin_routes(client):
    assert _login(client, "member@library.local", "MemberPassword123!").status_code == 200

    lib_api = client.get("/api/librarian/status")
    assert lib_api.status_code == 403
    assert lib_api.get_json()["error"] == "Forbidden"

    lib_page = client.get("/librarian/operations")
    assert lib_page.status_code == 403
    assert b"Forbidden" in lib_page.data

    assert client.get("/api/admin/status").status_code == 403


def test_librarian_can_access_librarian_routes_but_not_admin_routes(client):
    assert _login(client, "librarian@library.local", "StaffPassword123!").status_code == 200

    lib_api = client.get("/api/librarian/status")
    assert lib_api.status_code == 200
    payload = lib_api.get_json()
    assert payload["status"] == "ok"
    assert payload["user"]["email"] == "librarian@library.local"
    assert payload["user"]["role"] == "Librarian"
    assert "password_hash" not in payload["user"]

    lib_page = client.get("/librarian/operations")
    assert lib_page.status_code == 200
    assert b"Library Operations" in lib_page.data
    assert b"Library Staff" in lib_page.data

    # Admin-only route remains blocked for Librarian
    admin_api = client.get("/api/admin/status")
    assert admin_api.status_code == 403
    assert admin_api.get_json()["error"] == "Forbidden"


def test_admin_permissions_preserved_across_admin_and_librarian_routes(client):
    assert _login(client, "admin@library.local", "AdminPassword123!").status_code == 200

    admin_api = client.get("/api/admin/status")
    assert admin_api.status_code == 200
    assert admin_api.get_json()["admin"]["role"] == "Admin"

    lib_api = client.get("/api/librarian/status")
    assert lib_api.status_code == 200
    assert lib_api.get_json()["user"]["role"] == "Admin"

    lib_page = client.get("/librarian/operations")
    assert lib_page.status_code == 200
    assert b"Library Operations" in lib_page.data
