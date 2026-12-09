from __future__ import annotations

import pytest

from app import create_app
from models.user import create_user


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "dashboards_ui.db"
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(db_file),
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
            "SECRET_KEY": "test-secret-key",
        }
    )
    with app.app_context():
        create_user("Library Staff", "lib@example.com", password="Password1", role="Librarian")
        create_user("Member User", "mem@example.com", password="Password1", role="Member")
    return app.test_client()


def _login(client, email: str):
    resp = client.post("/api/auth/login", json={"email": email, "password": "Password1"})
    assert resp.status_code == 200


def test_librarian_and_member_dashboards_render(client):
    _login(client, "lib@example.com")
    lib_page = client.get("/librarian/operations")
    assert lib_page.status_code == 200
    assert b"Library Operations" in lib_page.data
    assert b"Category Management" in lib_page.data
    assert b"category-create-form" in lib_page.data
    assert b"staff-categories-tbody" in lib_page.data
    assert b"Catalog Inventory" in lib_page.data
    assert b"Due Date Reminder Center" in lib_page.data
    assert b"generate-reminders-btn" in lib_page.data

    _login(client, "mem@example.com")
    mem_page = client.get("/member")
    assert mem_page.status_code == 200
    assert b"Member Portal" in mem_page.data
    assert b"Browse Library Catalog" in mem_page.data
    assert b"My Reservations" in mem_page.data
    assert b"member-reservations-tbody" in mem_page.data
    assert b"member-category-filter" in mem_page.data
    assert b"member-available-only" in mem_page.data
    assert b"member-catalog-prev" in mem_page.data


def test_member_dashboard_has_unread_notification_filter(tmp_path):
    db_file = tmp_path / "member_unread_filter.db"
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(db_file),
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
            "SECRET_KEY": "test-secret-key",
        }
    )
    with app.app_context():
        create_user("Member", "member-filter@example.com", password="Password1", role="Member")
    client = app.test_client()
    _login(client, "member-filter@example.com")
    page = client.get("/member")
    assert page.status_code == 200
    assert b"unread-notifications-only" in page.data
