from __future__ import annotations

import pytest

from app import create_app
from database.db import get_db
from models.fine import assess_overdue_fines, calculate_fine_amount
from models.user import create_user


@pytest.fixture()
def setup_app(tmp_path):
    db_file = tmp_path / "fines.db"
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
        member = create_user("Member", "mem@example.com", password="Password1", role="Member")
        conn = get_db()
        book_id = conn.execute(
            "INSERT INTO books (isbn, title, author, total_copies, available_copies) VALUES (?, ?, ?, ?, ?);",
            ("9780132350884", "Clean Code", "Robert C. Martin", 2, 1),
        ).lastrowid
        conn.execute(
            "INSERT INTO borrow_records (user_id, book_id, due_date, status) VALUES (?, ?, ?, 'overdue');",
            (member["id"], book_id, "2026-01-01"),
        )
        conn.commit()
    return app.test_client(), app


def _login(client, email: str):
    resp = client.post("/api/auth/login", json={"email": email, "password": "Password1"})
    assert resp.status_code == 200


def test_calculate_fine_amount():
    assert calculate_fine_amount("2026-01-10", "2026-01-10") == (0, 0.0)
    assert calculate_fine_amount("2026-01-10", "2026-01-15", rate_per_day=1.5) == (5, 7.5)


def test_assess_pay_and_waive_fines_api(setup_app):
    client, _app = setup_app

    # Member cannot assess fines
    _login(client, "mem@example.com")
    assert client.post("/api/fines/assess", json={"as_of_date": "2026-01-06"}).status_code == 403

    # Librarian assesses fines
    _login(client, "lib@example.com")
    assess_res = client.post("/api/fines/assess", json={"as_of_date": "2026-01-06"})
    assert assess_res.status_code == 200
    fines = assess_res.get_json()["fines"]
    assert len(fines) == 1
    assert fines[0]["days_overdue"] == 5
    assert fines[0]["amount"] == 5.0
    fine_id = fines[0]["id"]

    # Member sees unpaid fine
    _login(client, "mem@example.com")
    my_res = client.get("/api/fines/my")
    assert my_res.status_code == 200
    assert my_res.get_json()["unpaid_total"] == 5.0

    # Librarian marks fine as paid
    _login(client, "lib@example.com")
    pay_res = client.post(f"/api/fines/{fine_id}/pay", json={"notes": "Paid at desk"})
    assert pay_res.status_code == 200
    assert pay_res.get_json()["fine"]["status"] == "paid"

    # Cannot waive an already paid fine
    waive_res = client.post(f"/api/fines/{fine_id}/waive")
    assert waive_res.status_code == 409
