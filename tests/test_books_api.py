from __future__ import annotations

import pytest

from app import create_app
from models.user import create_user


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "books_api.db"
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(db_file),
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
            "SECRET_KEY": "test-secret-key",
        }
    )
    with app.app_context():
        create_user("Librarian One", "lib@example.com", password="Password1", role="Librarian")
        create_user("Member One", "mem@example.com", password="Password1", role="Member")
    return app.test_client()


def _login(client, email: str, password: str = "Password1"):
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200


def test_books_crud_rbac_and_search(client):
    # Member cannot create a book
    _login(client, "mem@example.com")
    forbidden = client.post("/api/books", json={"title": "Test", "author": "Author"})
    assert forbidden.status_code == 403

    # Librarian can create books
    _login(client, "lib@example.com")
    res1 = client.post(
        "/api/books",
        json={
            "title": "Clean Architecture",
            "author": "Robert C. Martin",
            "isbn": "9780134494166",
            "category": "Software",
            "published_year": 2017,
            "total_copies": 4,
            "description": "Architecture principles for maintainable software",
        },
    )
    assert res1.status_code == 201
    book_id = res1.get_json()["book"]["id"]

    # Duplicate ISBN returns 409
    dup = client.post(
        "/api/books",
        json={"title": "Other", "author": "Someone", "isbn": "9780134494166"},
    )
    assert dup.status_code == 409

    # Create second book with 0 available copies
    res2 = client.post(
        "/api/books",
        json={
            "title": "Dune",
            "author": "Frank Herbert",
            "isbn": "9780441172719",
            "category": "Sci-Fi",
            "total_copies": 2,
            "available_copies": 0,
        },
    )
    assert res2.status_code == 201

    # Search by description text as well as title, author, and ISBN.
    description_search = client.get("/api/books?q=architecture%20principles")
    assert description_search.status_code == 200
    assert description_search.get_json()["total"] == 1
    assert description_search.get_json()["books"][0]["id"] == book_id

    # Search, filter, categories, get by id
    list_res = client.get("/api/books?q=Clean&available_only=true")
    assert list_res.status_code == 200
    payload = list_res.get_json()
    assert payload["total"] == 1
    assert payload["books"][0]["title"] == "Clean Architecture"

    first_page = client.get("/api/books?per_page=1&page=1").get_json()
    assert first_page["has_next"] is True
    assert first_page["has_previous"] is False
    assert first_page["next_page"] == 2
    assert first_page["previous_page"] is None
    second_page = client.get("/api/books?per_page=1&page=2").get_json()
    assert second_page["has_next"] is False
    assert second_page["has_previous"] is True
    assert second_page["next_page"] is None
    assert second_page["previous_page"] == 1

    cat_res = client.get("/api/books/categories")
    assert cat_res.status_code == 200
    assert cat_res.get_json()["categories"] == ["Sci-Fi", "Software"]

    detail = client.get(f"/api/books/{book_id}")
    assert detail.status_code == 200
    assert detail.get_json()["book"]["author"] == "Robert C. Martin"

    # Update book
    upd = client.put(f"/api/books/{book_id}", json={"total_copies": 6})
    assert upd.status_code == 200
    assert upd.get_json()["book"]["total_copies"] == 6
    assert upd.get_json()["book"]["available_copies"] == 6

    # Delete book
    deleted = client.delete(f"/api/books/{book_id}")
    assert deleted.status_code == 200
    assert client.get(f"/api/books/{book_id}").status_code == 404
