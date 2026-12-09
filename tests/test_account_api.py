from __future__ import annotations

import pytest

from app import create_app
from models.user import create_user, get_user_by_email, verify_user_password


@pytest.fixture()
def account_client(tmp_path):
    db_file = tmp_path / "account_settings.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})
    with app.app_context():
        create_user("Account Reader", "reader@example.com", password="ReaderPass123!", role="Member")
        create_user("Other Reader", "other@example.com", password="OtherPass123!", role="Member")
    return app, app.test_client()


def login(client):
    return client.post("/api/auth/login", json={"email": "reader@example.com", "password": "ReaderPass123!"})


def test_account_settings_requires_authentication(account_client):
    _, client = account_client
    assert client.get("/account").status_code == 401
    assert client.patch("/api/account/profile", json={"full_name": "New"}).status_code == 401
    assert client.post("/api/account/password", json={"new_password": "FreshPass456!"}).status_code == 401


def test_profile_update_requires_password_and_rejects_duplicate_email(account_client):
    _, client = account_client
    login(client)
    assert client.patch("/api/account/profile", json={"full_name": "Changed", "current_password": "wrong"}).status_code == 401
    assert client.patch("/api/account/profile", json={"email": "other@example.com", "current_password": "ReaderPass123!"}).status_code == 409
    response = client.patch("/api/account/profile", json={
        "full_name": "Updated Reader", "email": "updated@example.com", "current_password": "ReaderPass123!"
    })
    assert response.status_code == 200
    assert response.get_json()["user"]["full_name"] == "Updated Reader"


def test_password_change_validates_old_password_and_new_complexity(account_client):
    app, client = account_client
    login(client)
    assert client.post("/api/account/password", json={"current_password": "wrong", "new_password": "FreshPass456!"}).status_code == 401
    assert client.post("/api/account/password", json={"current_password": "ReaderPass123!", "new_password": "weak"}).status_code == 400
    response = client.post("/api/account/password", json={"current_password": "ReaderPass123!", "new_password": "FreshPass456!"})
    assert response.status_code == 200
    with app.app_context():
        saved = get_user_by_email("reader@example.com")
        assert verify_user_password(saved, "FreshPass456!")
        assert not verify_user_password(saved, "ReaderPass123!")
    assert client.get("/api/auth/me").status_code == 200


def test_account_settings_page_renders_both_forms(account_client):
    _, client = account_client
    login(client)
    response = client.get("/account")
    assert response.status_code == 200
    assert b"Personal Information" in response.data
    assert b"Change Password" in response.data
