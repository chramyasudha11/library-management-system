from __future__ import annotations

import pytest

from app import create_app
from models.user import create_user, get_user_by_email, verify_user_password
from security import is_password_hashed


@pytest.fixture()
def auth_env(tmp_path):
    """Provision an isolated temporary SQLite test database with no production data."""
    db_file = tmp_path / "auth_suite.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})

    with app.app_context():
        admin = create_user(
            full_name="Test Admin",
            email="admin@test.local",
            password="AdminPassword123!",
            role="Admin",
            is_active=True,
        )
        librarian = create_user(
            full_name="Test Librarian",
            email="librarian@test.local",
            password="StaffPassword123!",
            role="Librarian",
            is_active=True,
        )
        member = create_user(
            full_name="Test Member",
            email="member@test.local",
            password="MemberPassword123!",
            role="Member",
            is_active=True,
        )
        other_member = create_user(
            full_name="Other Member",
            email="other@test.local",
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


def _login(client, email: str, password: str):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_1_successful_registration(auth_env):
    app, client, _ = auth_env

    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "  Alice Reader  ",
            "email": "  ALICE@Test.Local ",
            "password": "StrongPassword123!",
        },
    )

    assert resp.status_code == 201
    payload = resp.get_json()
    assert payload["message"] == "Registration successful."
    assert payload["user"]["full_name"] == "Alice Reader"
    assert payload["user"]["email"] == "alice@test.local"
    assert payload["user"]["role"] == "Member"
    assert payload["user"]["is_active"] is True
    assert "password_hash" not in payload["user"]

    with app.app_context():
        stored = get_user_by_email("alice@test.local")
        assert stored is not None
        assert is_password_hashed(stored["password_hash"]) is True
        assert verify_user_password(stored, "StrongPassword123!") is True


def test_2_duplicate_email_rejection(auth_env):
    _, client, _ = auth_env

    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Duplicate User",
            "email": "MEMBER@TEST.LOCAL",
            "password": "StrongPassword123!",
        },
    )

    assert resp.status_code == 409
    assert resp.get_json()["error"] == "Conflict"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"email": "new@test.local", "password": "StrongPassword123!"},
        {"full_name": "New User", "password": "StrongPassword123!"},
        {"full_name": "New User", "email": "new@test.local"},
        {"full_name": "   ", "email": "new@test.local", "password": "StrongPassword123!"},
        {"full_name": "New User", "email": "", "password": "StrongPassword123!"},
        {"full_name": "New User", "email": "new@test.local", "password": ""},
    ],
)
def test_3_missing_registration_fields(auth_env, body):
    _, client, _ = auth_env

    resp = client.post("/api/auth/register", json=body)
    assert resp.status_code == 400
    assert resp.get_json()["error"] == "Bad Request"


@pytest.mark.parametrize("bad_email", ["invalid", "user@", "@test.local", "user@domain"])
def test_4_invalid_email_rejection(auth_env, bad_email):
    _, client, _ = auth_env

    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "New User",
            "email": bad_email,
            "password": "StrongPassword123!",
        },
    )
    assert resp.status_code == 400
    assert "email" in resp.get_json()["message"].lower()


@pytest.mark.parametrize(
    "weak_password",
    ["short1A", "alllowercase123", "ALLUPPERCASE123", "NoDigitsHere!"],
)
def test_5_weak_password_rejection(auth_env, weak_password):
    _, client, _ = auth_env

    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "New User",
            "email": "weakpw@test.local",
            "password": weak_password,
        },
    )
    assert resp.status_code == 400
    assert "password" in resp.get_json()["message"].lower()


def test_6_successful_login(auth_env):
    _, client, users = auth_env
    member, member_pw = users["Member"]

    resp = _login(client, member["email"], member_pw)
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["message"] == "Login successful."
    assert payload["user"]["email"] == member["email"]
    assert payload["user"]["role"] == "Member"
    assert "password_hash" not in payload["user"]

    with client.session_transaction() as sess:
        assert sess["user_id"] == member["id"]


def test_7_incorrect_password_rejection(auth_env):
    _, client, users = auth_env
    member, _ = users["Member"]

    resp = _login(client, member["email"], "WrongPassword123!")
    assert resp.status_code == 401
    assert resp.get_json()["error"] == "Unauthorized"

    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_8_unknown_email_rejection(auth_env):
    _, client, _ = auth_env

    resp = _login(client, "nonexistent@test.local", "AnyPassword123!")
    assert resp.status_code == 401
    assert resp.get_json()["error"] == "Unauthorized"

    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_9_successful_logout(auth_env):
    _, client, users = auth_env
    member, member_pw = users["Member"]

    assert _login(client, member["email"], member_pw).status_code == 200
    assert client.get("/api/auth/me").status_code == 200

    logout_resp = client.post("/api/auth/logout")
    assert logout_resp.status_code == 200
    assert logout_resp.get_json() == {"message": "Logout successful."}

    with client.session_transaction() as sess:
        assert "user_id" not in sess

    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/member/profile").status_code == 401


@pytest.mark.parametrize(
    "protected_route",
    [
        "/api/auth/me",
        "/api/admin/status",
        "/admin",
        "/api/librarian/status",
        "/librarian/operations",
        "/api/member/profile",
        "/member",
    ],
)
def test_10_access_without_authentication(auth_env, protected_route):
    _, client, _ = auth_env

    resp = client.get(protected_route)
    assert resp.status_code == 401


def test_11_admin_route_permissions(auth_env):
    _, client, users = auth_env

    assert client.get("/api/admin/status").status_code == 401

    for role_name in ("Member", "Librarian"):
        user, pw = users[role_name]
        assert _login(client, user["email"], pw).status_code == 200
        assert client.get("/api/admin/status").status_code == 403
        assert client.get("/admin").status_code == 403
        client.post("/api/auth/logout")

    admin, admin_pw = users["Admin"]
    assert _login(client, admin["email"], admin_pw).status_code == 200
    assert client.get("/api/admin/status").status_code == 200
    assert client.get("/admin").status_code == 200


def test_12_librarian_route_permissions(auth_env):
    _, client, users = auth_env

    assert client.get("/api/librarian/status").status_code == 401
    assert client.get("/librarian/operations").status_code == 401

    member, member_pw = users["Member"]
    assert _login(client, member["email"], member_pw).status_code == 200
    assert client.get("/api/librarian/status").status_code == 403
    assert client.get("/librarian/operations").status_code == 403
    client.post("/api/auth/logout")

    for role_name in ("Librarian", "Admin"):
        user, pw = users[role_name]
        assert _login(client, user["email"], pw).status_code == 200
        assert client.get("/api/librarian/status").status_code == 200
        assert client.get("/librarian/operations").status_code == 200
        client.post("/api/auth/logout")


def test_13_member_route_permissions(auth_env):
    _, client, users = auth_env
    member, member_pw = users["Member"]
    other_member, _ = users["OtherMember"]

    assert client.get("/api/member/profile").status_code == 401
    assert client.get(f"/api/member/profile/{member['id']}").status_code == 401

    for role_name in ("Librarian", "Admin"):
        user, pw = users[role_name]
        assert _login(client, user["email"], pw).status_code == 200
        assert client.get("/api/member/profile").status_code == 403
        assert client.get(f"/api/member/profile/{member['id']}").status_code == 403
        assert client.get("/member").status_code == 403
        client.post("/api/auth/logout")

    assert _login(client, member["email"], member_pw).status_code == 200
    assert client.get("/api/member/profile").status_code == 200
    assert client.get(f"/api/member/profile/{member['id']}").status_code == 200
    assert client.get("/member").status_code == 200
    assert client.get(f"/api/member/profile/{other_member['id']}").status_code == 403
