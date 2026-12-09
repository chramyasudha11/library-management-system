from __future__ import annotations

import pytest

from app import create_app
from database.db import get_db
from models.user import create_user


@pytest.fixture()
def setup_app(tmp_path):
    db_file = tmp_path / "circulation_api.db"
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
        cur = conn.execute(
            "INSERT INTO books (isbn, title, author, total_copies, available_copies) VALUES (?, ?, ?, ?, ?);",
            ("9780132350884", "Clean Code", "Robert C. Martin", 1, 1),
        )
        conn.commit()
        book_id = cur.lastrowid
    return app.test_client(), member["id"], book_id


def _login(client, email: str):
    resp = client.post("/api/auth/login", json={"email": email, "password": "Password1"})
    assert resp.status_code == 200


def test_circulation_issue_return_overdue_and_rbac(setup_app):
    client, member_id, book_id = setup_app

    # Member cannot issue books
    _login(client, "mem@example.com")
    assert client.post("/api/circulation/issue", json={"user_id": member_id, "book_id": book_id}).status_code == 403

    # Librarian issues book with past due_date to verify overdue detection
    _login(client, "lib@example.com")
    issue_res = client.post(
        "/api/circulation/issue",
        json={"user_id": member_id, "book_id": book_id, "due_date": "2020-01-01"},
    )
    assert issue_res.status_code == 201
    record_id = issue_res.get_json()["record"]["id"]

    # Second issue fails (0 copies available / duplicate)
    conflict = client.post(
        "/api/circulation/issue",
        json={"user_id": member_id, "book_id": book_id},
    )
    assert conflict.status_code == 409

    # Staff can search circulation records by member or book metadata.
    search_res = client.get("/api/circulation/records?q=Clean")
    assert search_res.status_code == 200
    assert len(search_res.get_json()["records"]) == 1
    assert client.get("/api/circulation/records?q=missing").get_json()["records"] == []

    # Overdue endpoint syncs and returns overdue record
    overdue_res = client.get("/api/circulation/overdue")
    assert overdue_res.status_code == 200
    # The preceding records query already synchronized the overdue status.
    assert overdue_res.get_json()["updated"] == 0
    assert len(overdue_res.get_json()["records"]) == 1
    assert overdue_res.get_json()["records"][0]["status"] == "overdue"

    # Member sees their own borrow
    _login(client, "mem@example.com")
    my_res = client.get("/api/circulation/my-borrows")
    assert my_res.status_code == 200
    assert len(my_res.get_json()["records"]) == 1
    assert my_res.get_json()["records"][0]["status"] == "overdue"
    overdue_only = client.get("/api/circulation/my-borrows?status=overdue")
    assert overdue_only.status_code == 200
    assert len(overdue_only.get_json()["records"]) == 1
    assert client.get("/api/circulation/my-borrows?status=returned").get_json()["records"] == []
    assert client.get("/api/circulation/my-borrows?status=invalid").status_code == 400

    # Librarian returns book
    _login(client, "lib@example.com")
    ret_res = client.post(f"/api/circulation/return/{record_id}")
    assert ret_res.status_code == 200
    assert ret_res.get_json()["record"]["status"] == "returned"
