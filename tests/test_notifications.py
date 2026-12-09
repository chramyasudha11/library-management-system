from __future__ import annotations

import pytest

from app import create_app
from database.db import get_db
from models.user import create_user


@pytest.fixture()
def setup_app(tmp_path):
    db_file = tmp_path / "notifications.db"
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(db_file),
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
            "SECRET_KEY": "test-secret-key",
        }
    )
    with app.app_context():
        create_user("Librarian", "lib@example.com", password="Password1", role="Librarian")
        m1 = create_user("Member One", "m1@example.com", password="Password1", role="Member")
        m2 = create_user("Member Two", "m2@example.com", password="Password1", role="Member")
        conn = get_db()
        b1 = conn.execute(
            "INSERT INTO books (isbn, title, author, total_copies, available_copies) VALUES (?, ?, ?, ?, ?);",
            ("9780132350884", "Clean Code", "Robert C. Martin", 2, 1),
        ).lastrowid
        conn.execute(
            "INSERT INTO borrow_records (user_id, book_id, due_date, status) VALUES (?, ?, ?, 'borrowed');",
            (m1["id"], b1, "2026-01-05"),
        )
        conn.execute(
            "INSERT INTO borrow_records (user_id, book_id, due_date, status) VALUES (?, ?, ?, 'borrowed');",
            (m2["id"], b1, "2026-01-09"),
        )
        conn.commit()
    return app.test_client()


def _login(client, email: str):
    resp = client.post("/api/auth/login", json={"email": email, "password": "Password1"})
    assert resp.status_code == 200


def test_notifications_generation_and_read_workflow(setup_app):
    client = setup_app

    _login(client, "m1@example.com")
    assert client.post("/api/notifications/generate-reminders").status_code == 403

    _login(client, "lib@example.com")
    gen = client.post("/api/notifications/generate-reminders", json={"as_of_date": "2026-01-08"})
    assert gen.status_code == 200
    assert gen.get_json()["created"] == 2

    # Idempotent: calling again doesn't duplicate unread notifications
    gen2 = client.post("/api/notifications/generate-reminders", json={"as_of_date": "2026-01-08"})
    assert gen2.get_json()["created"] == 0

    _login(client, "m1@example.com")
    m1_list = client.get("/api/notifications").get_json()
    assert m1_list["unread_count"] == 1
    assert m1_list["notifications"][0]["category"] == "overdue"
    notif_id = m1_list["notifications"][0]["id"]

    mark_one = client.post(f"/api/notifications/{notif_id}/read")
    assert mark_one.status_code == 200
    assert mark_one.get_json()["notification"]["is_read"] is True

    _login(client, "m2@example.com")
    m2_list = client.get("/api/notifications").get_json()
    assert m2_list["notifications"][0]["category"] == "due_soon"
    assert client.post("/api/notifications/read-all").get_json()["updated"] == 1
