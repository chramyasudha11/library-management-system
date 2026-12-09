from __future__ import annotations

import pytest

from app import create_app
from models.user import create_user


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "audit.db"
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(db_file),
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
            "SECRET_KEY": "test-secret-key",
        }
    )
    with app.app_context():
        create_user("Admin", "admin@example.com", password="Password1", role="Admin")
        create_user("Librarian", "lib@example.com", password="Password1", role="Librarian")
    return app.test_client()


def _login(client, email: str):
    resp = client.post("/api/auth/login", json={"email": email, "password": "Password1"})
    assert resp.status_code == 200


def test_audit_logs_recorded_and_admin_only(client):
    _login(client, "lib@example.com")
    assert client.get("/api/admin/audit-logs").status_code == 403

    _login(client, "admin@example.com")
    created = client.post(
        "/api/admin/users",
        json={
            "full_name": "Audited User",
            "email": "audited@example.com",
            "password": "Password1",
            "role": "Member",
        },
    )
    assert created.status_code == 201
    uid = created.get_json()["user"]["id"]

    client.patch(f"/api/admin/users/{uid}", json={"is_active": False})

    logs_res = client.get("/api/admin/audit-logs")
    assert logs_res.status_code == 200
    logs = logs_res.get_json()["audit_logs"]
    actions = [entry["action"] for entry in logs]
    assert "admin.user.update" in actions
    assert "admin.user.create" in actions

    user_logs = client.get("/api/admin/audit-logs?target_type=user")
    assert user_logs.status_code == 200
    assert user_logs.get_json()["audit_logs"]
    assert all(entry["target_type"] == "user" for entry in user_logs.get_json()["audit_logs"])
    assert client.get("/api/admin/audit-logs?target_type=book").get_json()["audit_logs"] == []
