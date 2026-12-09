from __future__ import annotations

import pytest

from app import create_app
from models.user import create_user


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "rate_limit.db"
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(db_file),
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
            "SECRET_KEY": "test-secret-key",
            "LOGIN_MAX_ATTEMPTS": 3,
            "LOGIN_LOCKOUT_SECONDS": 60,
        }
    )
    with app.app_context():
        create_user("User One", "user1@example.com", password="Password1", role="Member")
        create_user("User Two", "user2@example.com", password="Password1", role="Member")
    return app.test_client()


def test_login_rate_limiting_and_reset(client):
    for _ in range(3):
        bad = client.post(
            "/api/auth/login",
            json={"email": "user1@example.com", "password": "WrongPassword1"},
        )
        assert bad.status_code == 401

    locked = client.post(
        "/api/auth/login",
        json={"email": "user1@example.com", "password": "Password1"},
    )
    assert locked.status_code == 429
    assert "Retry-After" in locked.headers

    # Other account is not locked out
    other = client.post(
        "/api/auth/login",
        json={"email": "user2@example.com", "password": "Password1"},
    )
    assert other.status_code == 200
