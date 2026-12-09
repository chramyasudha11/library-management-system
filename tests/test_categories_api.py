from __future__ import annotations

import pytest

from app import create_app
from models.user import create_user


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "categories_api.db"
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
        create_user("Member", "mem@example.com", password="Password1", role="Member")
    return app.test_client()


def _login(client, email: str):
    resp = client.post("/api/auth/login", json={"email": email, "password": "Password1"})
    assert resp.status_code == 200


def test_categories_crud_and_rbac(client):
    _login(client, "mem@example.com")
    assert client.post("/api/categories", json={"name": "Science"}).status_code == 403

    _login(client, "lib@example.com")
    create_res = client.post(
        "/api/categories",
        json={"name": "Science", "description": "Physics and biology"},
    )
    assert create_res.status_code == 201
    cat_id = create_res.get_json()["category"]["id"]

    # Duplicate name returns 409
    assert client.post("/api/categories", json={"name": "Science"}).status_code == 409

    # List reports total titles and titles with at least one available copy.
    available_book = client.post("/api/books", json={
        "title": "Available Science Book", "author": "Author",
        "isbn": "9780000000888", "category_id": cat_id,
        "total_copies": 2, "available_copies": 1,
    })
    unavailable_book = client.post("/api/books", json={
        "title": "Checked Out Science Book", "author": "Author",
        "isbn": "9780000000889", "category_id": cat_id,
        "total_copies": 1, "available_copies": 0,
    })
    assert available_book.status_code == 201
    assert unavailable_book.status_code == 201
    list_res = client.get("/api/categories")
    assert list_res.status_code == 200
    assert list_res.get_json()["categories"][0]["book_count"] == 2
    assert list_res.get_json()["categories"][0]["available_book_count"] == 1

    # Update
    upd = client.put(f"/api/categories/{cat_id}", json={"name": "Natural Science"})
    assert upd.status_code == 200
    assert upd.get_json()["category"]["name"] == "Natural Science"

    # Category descriptions can be updated together with the name.
    upd_description = client.put(
        f"/api/categories/{cat_id}",
        json={"description": "Natural sciences and laboratory subjects"},
    )
    assert upd_description.status_code == 200
    assert upd_description.get_json()["category"]["description"] == "Natural sciences and laboratory subjects"

    # Deleting a category preserves its books and reports how many were uncategorized.
    book = client.post("/api/books", json={
        "title": "Category Test Book",
        "author": "Test Author",
        "isbn": "9780000000999",
        "category_id": cat_id,
    })
    assert book.status_code == 201
    deleted = client.delete(f"/api/categories/{cat_id}")
    assert deleted.status_code == 200
    assert deleted.get_json()["books_uncategorized"] == 1
    assert client.get(f"/api/books/{book.get_json()['book']['id']}").get_json()["book"]["category_id"] is None
    assert client.delete(f"/api/categories/{cat_id}").status_code == 404
