from __future__ import annotations

import pytest

from app import create_app
from database.db import get_db
from models.user import create_user


@pytest.fixture()
def recommendation_client(tmp_path):
    db_file = tmp_path / "recommendations.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file), "SECRET_KEY": "test-secret"})
    with app.app_context():
        member = create_user("Member", "member@example.com", password="Password1", role="Member")
        create_user("Librarian", "lib@example.com", password="Password1", role="Librarian")
        conn = get_db()
        fiction = conn.execute("INSERT INTO categories (name) VALUES ('Fiction')").lastrowid
        science = conn.execute("INSERT INTO categories (name) VALUES ('Science')").lastrowid
        borrowed = conn.execute(
            "INSERT INTO books (isbn,title,author,category_id,total_copies,available_copies) VALUES (?,?,?,?,?,?)",
            ("9780000000001", "Borrowed Novel", "A Writer", fiction, 1, 0),
        ).lastrowid
        preferred = conn.execute(
            "INSERT INTO books (isbn,title,author,category_id,total_copies,available_copies) VALUES (?,?,?,?,?,?)",
            ("9780000000002", "Another Novel", "B Writer", fiction, 2, 2),
        ).lastrowid
        other = conn.execute(
            "INSERT INTO books (isbn,title,author,category_id,total_copies,available_copies) VALUES (?,?,?,?,?,?)",
            ("9780000000003", "Astronomy", "C Writer", science, 2, 2),
        ).lastrowid
        conn.execute(
            "INSERT INTO borrow_records (user_id,book_id,due_date,status) VALUES (?,?,?,?)",
            (member["id"], borrowed, "2099-01-01", "returned"),
        )
        conn.commit()
    return app.test_client(), preferred, other


def _login(client, email):
    return client.post("/api/auth/login", json={"email": email, "password": "Password1"})


def test_recommendations_prioritize_previously_borrowed_categories(recommendation_client):
    client, preferred, other = recommendation_client
    assert _login(client, "member@example.com").status_code == 200
    response = client.get("/api/member/recommendations")
    assert response.status_code == 200
    ids = [book["id"] for book in response.get_json()["recommendations"]]
    assert ids[0] == preferred
    assert other in ids
    assert len(ids) == 2


def test_recommendations_require_member_role(recommendation_client):
    client, _, _ = recommendation_client
    assert client.get("/api/member/recommendations").status_code == 401
    assert _login(client, "lib@example.com").status_code == 200
    assert client.get("/api/member/recommendations").status_code == 403


def test_recommendations_validate_limit(recommendation_client):
    client, _, _ = recommendation_client
    _login(client, "member@example.com")
    assert client.get("/api/member/recommendations?limit=0").status_code == 400
    assert client.get("/api/member/recommendations?limit=abc").status_code == 400
