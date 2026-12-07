from __future__ import annotations

import pytest

from app import create_app
from models.user import create_user, update_user
from routes.auth import role_required


@pytest.fixture()
def rbac_env(tmp_path):
    db_file = tmp_path / "rbac_matrix.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})

    with app.app_context():
        admin = create_user(
            full_name="System Admin",
            email="admin@library.local",
            password="AdminPassword123!",
            role="Admin",
            is_active=True,
        )
        librarian = create_user(
            full_name="Head Librarian",
            email="librarian@library.local",
            password="StaffPassword123!",
            role="Librarian",
            is_active=True,
        )
        member = create_user(
            full_name="Regular Member",
            email="member@library.local",
            password="MemberPassword123!",
            role="Member",
            is_active=True,
        )
        other_member = create_user(
            full_name="Other Member",
            email="other@library.local",
            password="MemberPassword123!",
            role="Member",
            is_active=True,
        )

    users = {
        "Admin": (admin, "AdminPassword123!"),
        "Librarian": (librarian, "StaffPassword123!"),
        "Member": (member, "MemberPassword123!"),
        "OtherMember": (other_member, "MemberPassword123!"),
    }

    with app.test_client() as client:
        yield app, client, users


@pytest.mark.parametrize(
    ("actor", "route", "expected_status"),
    [
        # Unauthenticated requests -> 401 on all protected routes
        (None, "/api/auth/me", 401),
        (None, "/api/admin/status", 401),
        (None, "/api/librarian/status", 401),
        (None, "/librarian/operations", 401),
        (None, "/api/member/profile", 401),
        # Admin access matrix
        ("Admin", "/api/auth/me", 200),
        ("Admin", "/api/admin/status", 200),
        ("Admin", "/api/librarian/status", 200),
        ("Admin", "/librarian/operations", 200),
        ("Admin", "/api/member/profile", 403),
        # Librarian access matrix
        ("Librarian", "/api/auth/me", 200),
        ("Librarian", "/api/admin/status", 403),
        ("Librarian", "/api/librarian/status", 200),
        ("Librarian", "/librarian/operations", 200),
        ("Librarian", "/api/member/profile", 403),
        # Member access matrix
        ("Member", "/api/auth/me", 200),
        ("Member", "/api/admin/status", 403),
        ("Member", "/api/librarian/status", 403),
        ("Member", "/librarian/operations", 403),
        ("Member", "/api/member/profile", 200),
    ],
)
def test_rbac_matrix_every_role_against_every_protected_route(
    rbac_env, actor, route, expected_status
):
    _, client, users = rbac_env

    if actor is not None:
        user, password = users[actor]
        login_resp = client.post(
            "/api/auth/login",
            json={"email": user["email"], "password": password},
        )
        assert login_resp.status_code == 200

    response = client.get(route)
    assert response.status_code == expected_status


def test_rbac_matrix_member_profile_id_isolation_across_all_roles(rbac_env):
    _, client, users = rbac_env
    member, member_pw = users["Member"]
    other_member, _ = users["OtherMember"]

    # Unauthenticated
    assert client.get(f"/api/member/profile/{member['id']}").status_code == 401

    # Member accessing own vs other
    assert client.post(
        "/api/auth/login", json={"email": member["email"], "password": member_pw}
    ).status_code == 200
    assert client.get(f"/api/member/profile/{member['id']}").status_code == 200
    assert client.get(f"/api/member/profile/{other_member['id']}").status_code == 403
    client.post("/api/auth/logout")

    # Librarian and Admin cannot access member-only profile ID route
    for role_name in ("Librarian", "Admin"):
        user, pw = users[role_name]
        assert client.post(
            "/api/auth/login", json={"email": user["email"], "password": pw}
        ).status_code == 200
        assert client.get(f"/api/member/profile/{member['id']}").status_code == 403
        client.post("/api/auth/logout")


def test_role_required_rejects_invalid_decorator_configurations():
    with pytest.raises(ValueError, match="At least one allowed role"):
        role_required()

    with pytest.raises(ValueError, match="Invalid role"):
        role_required("SuperAdmin")


def test_role_escalation_via_session_tampering_is_blocked(rbac_env):
    _, client, users = rbac_env
    member, member_pw = users["Member"]

    assert client.post(
        "/api/auth/login", json={"email": member["email"], "password": member_pw}
    ).status_code == 200

    # Simulate tampered client session claiming Admin role
    with client.session_transaction() as sess:
        sess["user_role"] = "Admin"

    assert client.get("/api/admin/status").status_code == 403
    assert client.get("/api/librarian/status").status_code == 403


def test_role_downgrade_in_database_takes_effect_immediately(rbac_env):
    app, client, users = rbac_env
    admin, admin_pw = users["Admin"]

    assert client.post(
        "/api/auth/login", json={"email": admin["email"], "password": admin_pw}
    ).status_code == 200
    assert client.get("/api/admin/status").status_code == 200

    with app.app_context():
        update_user(admin["id"], role="Member")

    assert client.get("/api/admin/status").status_code == 403
    assert client.get("/api/librarian/status").status_code == 403
    assert client.get("/api/member/profile").status_code == 200


def test_role_escalation_via_public_registration_is_blocked(rbac_env):
    _, client, _ = rbac_env

    for attempted_role in ("Admin", "Librarian"):
        resp = client.post(
            "/api/auth/register",
            json={
                "full_name": "Escalation Attempt",
                "email": f"escalate_{attempted_role.lower()}@library.local",
                "password": "ValidPassword123!",
                "role": attempted_role,
            },
        )
        assert resp.status_code == 403
