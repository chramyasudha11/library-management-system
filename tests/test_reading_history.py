from __future__ import annotations

import pytest

from app import create_app
from database.db import get_db
from models.user import create_user


@pytest.fixture()
def history_env(tmp_path):
    db_file = tmp_path / "reading_history.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})
    with app.app_context():
        create_user("History Member", "member@example.com", password="MemberPass123!", role="Member")
        create_user("Other Member", "other@example.com", password="OtherPass123!", role="Member")
        conn = get_db()
        member = conn.execute("SELECT id FROM users WHERE email='member@example.com'").fetchone()["id"]
        other = conn.execute("SELECT id FROM users WHERE email='other@example.com'").fetchone()["id"]
        book = conn.execute("INSERT INTO books (isbn,title,author,total_copies,available_copies) VALUES ('9780132350884','Clean Code','Robert Martin',2,2)").lastrowid
        conn.execute("INSERT INTO borrow_records (user_id,book_id,due_date,status) VALUES (?,?,'2099-01-01','borrowed')", (member,book))
        conn.execute("INSERT INTO borrow_records (user_id,book_id,due_date,status,returned_at) VALUES (?,?,'2020-01-01','returned','2020-01-02')", (member,book))
        conn.execute("INSERT INTO borrow_records (user_id,book_id,due_date,status) VALUES (?,?,'2099-01-01','borrowed')", (other,book))
        conn.commit()
    return app, app.test_client()


def test_reading_history_is_private_and_filterable(history_env):
    _, client = history_env
    assert client.get("/api/member/reading-history").status_code == 401
    client.post("/api/auth/login", json={"email":"member@example.com","password":"MemberPass123!"})
    response = client.get("/api/member/reading-history?status=returned&q=Clean")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["total"] == 1
    assert payload["records"][0]["status"] == "returned"
    assert payload["summary"]["total"] == 2


def test_reading_history_validates_filters_and_exports_csv(history_env):
    _, client = history_env
    client.post("/api/auth/login", json={"email":"member@example.com","password":"MemberPass123!"})
    assert client.get("/api/member/reading-history?status=unknown").status_code == 400
    assert client.get("/api/member/reading-history?from=2030-01-01&to=2020-01-01").status_code == 400
    export = client.get("/api/member/reading-history/export")
    assert export.status_code == 200
    assert "text/csv" in export.headers["Content-Type"]
    assert b"Clean Code" in export.data


def test_reading_history_page_renders_filters(history_env):
    _, client = history_env
    client.post("/api/auth/login", json={"email":"member@example.com","password":"MemberPass123!"})
    page = client.get("/member/reading-history")
    assert page.status_code == 200
    assert b"Reading History" in page.data
    assert b"history-status" in page.data
