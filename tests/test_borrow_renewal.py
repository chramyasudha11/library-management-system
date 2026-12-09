from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from app import create_app
from database.db import get_db
from models.user import create_user


@pytest.fixture()
def setup_app(tmp_path):
    db_file = tmp_path / "renewal.db"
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
            ("9780132350884", "Clean Code", "Robert C. Martin", 1, 1),
        ).lastrowid
        b2 = conn.execute(
            "INSERT INTO books (isbn, title, author, total_copies, available_copies) VALUES (?, ?, ?, ?, ?);",
            ("9780201633610", "Design Patterns", "Gamma", 1, 1),
        ).lastrowid
        conn.commit()
    return app.test_client(), app, m1["id"], m2["id"], b1, b2


def _login(client, email: str):
    resp = client.post("/api/auth/login", json={"email": email, "password": "Password1"})
    assert resp.status_code == 200


def test_borrow_renewal_rules(setup_app):
    client, app, m1_id, m2_id, b1, b2 = setup_app

    _login(client, "lib@example.com")
    future_due = (datetime.now(timezone.utc).date() + timedelta(days=5)).isoformat()
    issue1 = client.post(
        "/api/circulation/issue",
        json={"user_id": m1_id, "book_id": b1, "due_date": future_due},
    )
    assert issue1.status_code == 201
    r1_id = issue1.get_json()["record"]["id"]

    # Member 2 cannot renew Member 1's borrow
    _login(client, "m2@example.com")
    assert client.post(f"/api/circulation/renew/{r1_id}").status_code == 403

    # Member 1 can renew their own borrow
    _login(client, "m1@example.com")
    renew = client.post(f"/api/circulation/renew/{r1_id}", json={"extra_days": 7})
    assert renew.status_code == 200
    expected_due = (date.fromisoformat(future_due) + timedelta(days=7)).isoformat()
    assert renew.get_json()["record"]["due_date"] == expected_due

    # Pending reservation by another user blocks renewal
    with app.app_context():
        conn = get_db()
        conn.execute(
            "INSERT INTO reservations (user_id, book_id, status) VALUES (?, ?, 'pending');",
            (m2_id, b1),
        )
        conn.commit()
    blocked = client.post(f"/api/circulation/renew/{r1_id}")
    assert blocked.status_code == 409

    # Overdue borrow cannot be renewed
    _login(client, "lib@example.com")
    issue2 = client.post(
        "/api/circulation/issue",
        json={"user_id": m2_id, "book_id": b2, "due_date": "2020-01-01"},
    )
    r2_id = issue2.get_json()["record"]["id"]
    assert client.post(f"/api/circulation/renew/{r2_id}").status_code == 409
