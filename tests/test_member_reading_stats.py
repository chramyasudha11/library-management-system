from __future__ import annotations

from app import create_app
from database.db import get_db
from models.user import create_user


def test_member_reading_stats_aggregate_only_the_signed_in_members_data(tmp_path):
    db_file = tmp_path / "reading_stats.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file), "SECRET_KEY": "test-secret"})
    with app.app_context():
        member = create_user("Member", "member@example.com", password="Password1", role="Member")
        other = create_user("Other", "other@example.com", password="Password1", role="Member")
        conn = get_db()
        category = conn.execute("INSERT INTO categories (name) VALUES ('Technology')").lastrowid
        book = conn.execute(
            "INSERT INTO books (isbn,title,author,category_id,total_copies,available_copies) VALUES (?,?,?,?,?,?)",
            ("9780000000020", "Database Systems", "A Author", category, 3, 2),
        ).lastrowid
        conn.execute("INSERT INTO borrow_records (user_id,book_id,due_date,status) VALUES (?,?,?,?)", (member["id"], book, "2099-01-01", "returned"))
        conn.execute("INSERT INTO borrow_records (user_id,book_id,due_date,status) VALUES (?,?,?,?)", (member["id"], book, "2099-01-01", "borrowed"))
        conn.execute("INSERT INTO borrow_records (user_id,book_id,due_date,status) VALUES (?,?,?,?)", (other["id"], book, "2099-01-01", "overdue"))
        conn.execute("INSERT INTO fines (borrow_record_id,user_id,days_overdue,amount,status) VALUES (?,?,?,?,'unpaid')", (2, member["id"], 2, 10.0))
        conn.commit()
    client = app.test_client()
    assert client.post("/api/auth/login", json={"email": "member@example.com", "password": "Password1"}).status_code == 200
    response = client.get("/api/member/reading-stats")
    assert response.status_code == 200
    stats = response.get_json()["reading_stats"]
    assert stats == {
        "total_borrows": 2,
        "active_borrows": 1,
        "overdue_borrows": 0,
        "returned_borrows": 1,
        "distinct_books": 1,
        "favorite_category": "Technology",
        "unpaid_fines": 10.0,
    }


def test_reading_stats_requires_member_authentication(tmp_path):
    db_file = tmp_path / "reading_stats_auth.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file), "SECRET_KEY": "test-secret"})
    with app.app_context():
        create_user("Member", "member@example.com", password="Password1", role="Member")
    assert app.test_client().get("/api/member/reading-stats").status_code == 401
