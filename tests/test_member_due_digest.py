from __future__ import annotations

import pytest

from app import create_app
from models.user import create_user


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "member_due_digest.db"
    app = create_app({
        "TESTING": True,
        "DATABASE_PATH": str(db_file),
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
        "SECRET_KEY": "test-secret-key",
    })
    with app.app_context():
        create_user("Member User", "due@example.com", password="Password1", role="Member")
    return app.test_client()


def test_member_due_digest_requires_authentication(client):
    response = client.get("/api/member/due-digest")
    assert response.status_code == 401


def test_member_due_digest_returns_empty_summary_for_new_member(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "due@example.com", "password": "Password1"},
    )
    assert login.status_code == 200

    response = client.get("/api/member/due-digest?days=14")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["count"] == 0
    assert payload["overdue_count"] == 0
    assert payload["loans"] == []
