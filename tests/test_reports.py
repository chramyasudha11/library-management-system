from __future__ import annotations

import pytest

from app import create_app
from database.db import get_db
from models.user import create_user


@pytest.fixture()
def setup_app(tmp_path):
    db_file = tmp_path / "reports.db"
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
        cat_id = conn.execute("INSERT INTO categories (name) VALUES (?);", ("Tech",)).lastrowid
        b1 = conn.execute(
            "INSERT INTO books (isbn, title, author, category_id, total_copies, available_copies) VALUES (?, ?, ?, ?, ?, ?);",
            ("9780132350884", "Clean Code", "Robert C. Martin", cat_id, 3, 2),
        ).lastrowid
        b2 = conn.execute(
            "INSERT INTO books (isbn, title, author, category_id, total_copies, available_copies) VALUES (?, ?, ?, ?, ?, ?);",
            ("9780201633610", "Design Patterns", "Gamma", cat_id, 2, 2),
        ).lastrowid
        conn.execute(
            "INSERT INTO borrow_records (user_id, book_id, due_date, status) VALUES (?, ?, ?, 'overdue');",
            (member["id"], b1, "2020-01-01"),
        )
        conn.execute(
            "INSERT INTO borrow_records (user_id, book_id, due_date, returned_at, status) VALUES (?, ?, ?, '2026-01-05', 'returned');",
            (member["id"], b1, "2026-01-10"),
        )
        conn.commit()
    return app.test_client()


def _login(client, email: str):
    resp = client.post("/api/auth/login", json={"email": email, "password": "Password1"})
    assert resp.status_code == 200


def test_reports_analytics_and_csv_export(setup_app):
    client = setup_app

    _login(client, "mem@example.com")
    assert client.get("/api/reports/summary").status_code == 403

    _login(client, "lib@example.com")
    summary = client.get("/api/reports/summary")
    assert summary.status_code == 200
    s_data = summary.get_json()
    assert s_data["catalog"]["total_titles"] == 2
    assert s_data["circulation"]["overdue_borrows"] == 1
    assert s_data["circulation"]["returned_borrows"] == 1

    popular = client.get("/api/reports/popular-books?limit=5")
    assert popular.status_code == 200
    assert popular.get_json()["popular_books"][0]["title"] == "Clean Code"
    assert popular.get_json()["popular_books"][0]["borrow_count"] == 2

    overdue_json = client.get("/api/reports/overdue")
    assert overdue_json.status_code == 200
    assert overdue_json.get_json()["total"] == 1

    overdue_csv = client.get("/api/reports/overdue?format=csv")
    assert overdue_csv.status_code == 200
    assert overdue_csv.mimetype == "text/csv"
    assert b"Clean Code" in overdue_csv.data
