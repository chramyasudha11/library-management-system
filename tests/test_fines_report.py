from __future__ import annotations

import pytest

from app import create_app
from database.db import get_db
from models.user import create_user


@pytest.fixture()
def setup_app(tmp_path):
    db_file = tmp_path / "fines_report.db"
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
        member = create_user("Member", "mem@example.com", password="Password1", role="Member")
        conn = get_db()
        b1 = conn.execute(
            "INSERT INTO books (isbn, title, author, total_copies, available_copies) VALUES (?, ?, ?, ?, ?);",
            ("9780132350884", "Clean Code", "Robert C. Martin", 2, 1),
        ).lastrowid
        br1 = conn.execute(
            "INSERT INTO borrow_records (user_id, book_id, due_date, status) VALUES (?, ?, ?, 'overdue');",
            (member["id"], b1, "2026-01-01"),
        ).lastrowid
        br2 = conn.execute(
            "INSERT INTO borrow_records (user_id, book_id, due_date, status) VALUES (?, ?, ?, 'returned');",
            (member["id"], b1, "2026-01-02"),
        ).lastrowid
        conn.execute(
            "INSERT INTO fines (borrow_record_id, user_id, days_overdue, amount, status) VALUES (?, ?, ?, ?, 'unpaid');",
            (br1, member["id"], 4, 4.0),
        )
        conn.execute(
            "INSERT INTO fines (borrow_record_id, user_id, days_overdue, amount, status) VALUES (?, ?, ?, ?, 'paid');",
            (br2, member["id"], 6, 6.0),
        )
        conn.commit()
    return app.test_client()


def _login(client, email: str):
    resp = client.post("/api/auth/login", json={"email": email, "password": "Password1"})
    assert resp.status_code == 200


def test_fines_revenue_report_json_and_csv(setup_app):
    client = setup_app

    _login(client, "mem@example.com")
    assert client.get("/api/reports/fines").status_code == 403

    _login(client, "admin@example.com")
    res = client.get("/api/reports/fines")
    assert res.status_code == 200
    data = res.get_json()
    assert data["summary"]["total_fines"] == 2
    assert data["summary"]["collected_amount"] == 6.0
    assert data["summary"]["outstanding_amount"] == 4.0

    paid_only = client.get("/api/reports/fines?status=paid")
    assert paid_only.status_code == 200
    assert len(paid_only.get_json()["fines"]) == 1

    csv_res = client.get("/api/reports/fines?format=csv")
    assert csv_res.status_code == 200
    assert csv_res.mimetype == "text/csv"
    assert b"Clean Code" in csv_res.data
