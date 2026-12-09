from __future__ import annotations

import pytest

from app import create_app
from models.user import create_user


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "member_profile_update.db"
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(db_file),
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
            "SECRET_KEY": "test-secret-key",
        }
    )
    with app.app_context():
        create_user("Member User", "mem@example.com", password="Password1", role="Member")
    return app.test_client()


def test_member_update_profile_and_change_password(client):
    assert client.post("/api/auth/login", json={"email": "mem@example.com", "password": "Password1"}).status_code == 200

    # Cannot escalate role
    assert client.patch("/api/member/profile", json={"full_name": "New Name", "role": "Admin"}).status_code == 403

    # Update full_name
    upd = client.patch("/api/member/profile", json={"full_name": "Updated Member"})
    assert upd.status_code == 200
    assert upd.get_json()["profile"]["full_name"] == "Updated Member"

    # Wrong current password rejected
    bad_pw = client.post(
        "/api/member/change-password",
        json={"current_password": "WrongPassword1", "new_password": "NewPassword1"},
    )
    assert bad_pw.status_code == 401

    # Weak new password rejected
    weak_pw = client.post(
        "/api/member/change-password",
        json={"current_password": "Password1", "new_password": "weak"},
    )
    assert weak_pw.status_code == 400

    # Valid password change works and allows re-login
    ok_pw = client.post(
        "/api/member/change-password",
        json={"current_password": "Password1", "new_password": "NewPassword2"},
    )
    assert ok_pw.status_code == 200

    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"email": "mem@example.com", "password": "NewPassword2"}).status_code == 200
