from __future__ import annotations

import pytest

from app import create_app
from models.user import create_user


@pytest.fixture()
def app_and_client(tmp_path):
    db_file = tmp_path / "member_role.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})

    with app.app_context():
        m1 = create_user(
            full_name="Member One",
            email="member1@library.local",
            password="MemberPassword123!",
            role="Member",
            is_active=True,
        )
        m2 = create_user(
            full_name="Member Two",
            email="member2@library.local",
            password="MemberPassword123!",
            role="Member",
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
            full_name="Library Admin",
            email="admin@library.local",
            password="AdminPassword123!",
            role="Admin",
            is_active=True,
        )

    with app.test_client() as test_client:
        yield app, test_client, m1["id"], m2["id"]


def _login(client, email: str, password: str):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_member_routes_reject_unauthenticated_requests(app_and_client):
    _, client, m1_id, _ = app_and_client

    resp1 = client.get("/api/member/profile")
    assert resp1.status_code == 401
    assert resp1.get_json()["error"] == "Unauthorized"

    resp2 = client.get(f"/api/member/profile/{m1_id}")
    assert resp2.status_code == 401
    assert resp2.get_json()["error"] == "Unauthorized"


def test_member_can_view_own_profile_only(app_and_client):
    _, client, m1_id, m2_id = app_and_client

    assert _login(client, "member1@library.local", "MemberPassword123!").status_code == 200

    own_resp = client.get("/api/member/profile")
    assert own_resp.status_code == 200
    own_profile = own_resp.get_json()["profile"]
    assert own_profile["id"] == m1_id
    assert own_profile["email"] == "member1@library.local"
    assert own_profile["role"] == "Member"
    assert "password_hash" not in own_profile

    own_by_id = client.get(f"/api/member/profile/{m1_id}")
    assert own_by_id.status_code == 200
    assert own_by_id.get_json()["profile"]["id"] == m1_id
    assert "password_hash" not in own_by_id.get_json()["profile"]

    other_resp = client.get(f"/api/member/profile/{m2_id}")
    assert other_resp.status_code == 403
    assert other_resp.get_json()["error"] == "Forbidden"

    missing_resp = client.get("/api/member/profile/99999")
    assert missing_resp.status_code == 403
    assert missing_resp.get_json()["error"] == "Forbidden"


def test_member_cannot_access_admin_or_librarian_operations(app_and_client):
    _, client, _, _ = app_and_client

    assert _login(client, "member1@library.local", "MemberPassword123!").status_code == 200

    assert client.get("/api/admin/status").status_code == 403
    assert client.get("/api/librarian/status").status_code == 403
    assert client.get("/librarian/operations").status_code == 403


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("librarian@library.local", "StaffPassword123!"),
        ("admin@library.local", "AdminPassword123!"),
    ],
)
def test_non_member_roles_blocked_from_member_only_routes(app_and_client, email, password):
    _, client, m1_id, _ = app_and_client

    assert _login(client, email, password).status_code == 200

    assert client.get("/api/member/profile").status_code == 403
    assert client.get(f"/api/member/profile/{m1_id}").status_code == 403
