from __future__ import annotations

from app import create_app
from database.db import get_db
from models.user import create_user


def test_member_fines_include_status_totals_and_counts(tmp_path):
    db_file = tmp_path / "member_fine_summary.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file), "SECRET_KEY": "test-secret"})
    with app.app_context():
        member = create_user("Member", "member@example.com", password="Password1", role="Member")
        conn = get_db()
        book_id = conn.execute(
            "INSERT INTO books (isbn,title,author,total_copies,available_copies) VALUES (?,?,?,?,?)",
            ("9780000000100", "Fine Book", "Author", 1, 0),
        ).lastrowid
        borrow_id = conn.execute(
            "INSERT INTO borrow_records (user_id,book_id,due_date,status) VALUES (?,?,?,'returned')",
            (member["id"], book_id, "2026-01-01"),
        ).lastrowid
        conn.execute(
            "INSERT INTO fines (borrow_record_id,user_id,days_overdue,amount,status) VALUES (?,?,2,5,'unpaid')",
            (borrow_id, member["id"]),
        )
        conn.commit()
    client = app.test_client()
    assert client.post("/api/auth/login", json={"email": "member@example.com", "password": "Password1"}).status_code == 200
    response = client.get("/api/fines/my")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["unpaid_total"] == 5.0
    assert payload["summary"]["amounts"] == {"unpaid": 5.0, "paid": 0, "waived": 0}
    assert payload["summary"]["counts"] == {"unpaid": 1, "paid": 0, "waived": 0}
