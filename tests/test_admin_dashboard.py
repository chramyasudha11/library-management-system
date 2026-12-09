from __future__ import annotations

import pytest

from app import create_app
from models.user import create_user


@pytest.fixture()
def setup_app(tmp_path):
    db_file = tmp_path / "admin_dashboard.db"
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(db_file),
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
            "SECRET_KEY": "test-secret-key",
        }
    )
    with app.app_context():
        admin = create_user("Admin One", "admin@example.com", password="Password1", role="Admin")
        member = create_user("Member One", "member@example.com", password="Password1", role="Member")
    return app.test_client(), admin["id"], member["id"]


def _login(client, email: str):
    resp = client.post("/api/auth/login", json={"email": email, "password": "Password1"})
    assert resp.status_code == 200


def test_admin_dashboard_and_user_management_api(setup_app):
    client, admin_id, member_id = setup_app

    # Member blocked
    _login(client, "member@example.com")
    assert client.get("/api/admin/users").status_code == 403
    assert client.get("/api/admin/stats").status_code == 403

    # Admin can view dashboard, stats, and manage users
    _login(client, "admin@example.com")
    page = client.get("/admin")
    assert page.status_code == 200
    assert b"Admin Dashboard" in page.data
    assert b"Library Analytics" in page.data
    assert b"popular-books-tbody" in page.data
    assert b"reports-refresh-btn" in page.data
    assert b"member-activity-panel" in page.data
    admin_script = client.get("/static/js/admin.js")
    assert admin_script.status_code == 200
    assert b"view-activity-btn" in admin_script.data
    assert b"/api/admin/members/" in admin_script.data

    inactive = client.get("/api/admin/users?active_only=false")
    assert inactive.status_code == 200
    assert all(user["is_active"] is False for user in inactive.get_json()["users"])

    stats = client.get("/api/admin/stats")
    assert stats.status_code == 200
    assert stats.get_json()["users"]["total"] >= 2

    activity = client.get(f"/api/admin/members/{member_id}/activity")
    assert activity.status_code == 200
    activity_data = activity.get_json()
    assert activity_data["member"]["email"] == "member@example.com"
    assert activity_data["borrowing"]["total"] == 0
    assert activity_data["reservations"]["active"] == 0
    assert activity_data["fines"]["unpaid_amount"] == 0
    assert activity_data["unread_notifications"] == 0
    assert client.get("/api/admin/members/99999/activity").status_code == 404

    created = client.post(
        "/api/admin/users",
        json={
            "full_name": "New Librarian",
            "email": "newlib@example.com",
            "password": "Password1",
            "role": "Librarian",
        },
    )
    assert created.status_code == 201
    assert created.get_json()["user"]["role"] == "Librarian"

    # Self-deactivation blocked
    self_patch = client.patch(f"/api/admin/users/{admin_id}", json={"is_active": False})
    assert self_patch.status_code == 400

    # Member deactivated
    patch_res = client.patch(f"/api/admin/users/{member_id}", json={"is_active": False})
    assert patch_res.status_code == 200
    assert patch_res.get_json()["user"]["is_active"] is False
    inactive = client.get("/api/admin/users?active_only=false")
    assert any(user["id"] == member_id for user in inactive.get_json()["users"])
