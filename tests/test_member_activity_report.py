from __future__ import annotations

import pytest

from app import create_app
from database.db import get_db
from models.user import create_user


@pytest.fixture()
def setup_app(tmp_path):
    db_file = tmp_path / "member_activity.db"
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
        m1 = create_user("Active Reader", "active@example.com", password="Password1", role="Member")
        create_user("Quiet Reader", "quiet@example.com", password="Password1", role="Member")
        conn = get_db()
        b1 = conn.execute(
            "INSERT INTO books (isbn, title, author, total_copies, available_copies) VALUES (?, ?, ?, ?, ?);",
            ("9780132350884", "Clean Code", "Robert C. Martin", 2, 1),
        ).lastrowid
        br1 = conn.execute(
            "INSERT INTO borrow_records (user_id, book_id, due_date, status) VALUES (?, ?, ?, 'overdue');",
            (m1["id"], b1, "2026-01-01"),
        ).lastrowid
        conn.execute(
            "INSERT INTO fines (borrow_record_id, user_id, days_overdue, amount, status) VALUES (?, ?, ?, ?, 'unpaid');",
            (br1, m1["id"], 3, 3.0),
        )
        conn.commit()
    return app.test_client()


def _login(client, email: str):
    resp = client.post("/api/auth/login", json={"email": email, "password": "Password1"})
    assert resp.status_code == 200


def test_member_activity_report(setup_app):
    client = setup_app

    _login(client, "active@example.com")
    assert client.get("/api/reports/member-activity").status_code == 403

    _login(client, "lib@example.com")
    res = client.get("/api/reports/member-activity")
    assert res.status_code == 200
    members = res.get_json()["members"]
    assert len(members) == 2
    assert members[0]["email"] == "active@example.com"
    assert members[0]["total_borrows"] == 1
    assert members[0]["overdue_borrows"] == 1
    assert members[0]["unpaid_fines"] == 3.0

    csv_res = client.get("/api/reports/member-activity?format=csv")
    assert csv_res.status_code == 200
    assert csv_res.mimetype == "text/csv"
    assert b"active@example.com" in csv_res.data
