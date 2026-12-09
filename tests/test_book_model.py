from __future__ import annotations

import pytest

from database.db import db_connection, init_db
from models.book import (
    BookInUseError,
    DuplicateIsbnError,
    count_books,
    create_book,
    delete_book,
    get_book_by_id,
    get_book_by_isbn,
    list_books,
    list_categories,
    update_book,
)
from models.user import create_user


@pytest.fixture()
def db_file(tmp_path):
    path = tmp_path / "book_model.db"
    init_db(db_path=path)
    return path


def test_create_and_fetch_book(db_file):
    created = create_book(
        title="  Clean Code  ",
        author="  Robert C. Martin ",
        isbn="978-0132350884",
        category="Software Engineering",
        published_year=2008,
        total_copies=5,
        db_path=db_file,
    )

    assert created["id"] > 0
    assert created["title"] == "Clean Code"
    assert created["author"] == "Robert C. Martin"
    assert created["isbn"] == "978-0132350884"
    assert created["total_copies"] == 5
    assert created["available_copies"] == 5

    fetched_id = get_book_by_id(created["id"], db_path=db_file)
    fetched_isbn = get_book_by_isbn("978-0132350884", db_path=db_file)
    assert fetched_id == created
    assert fetched_isbn == created


def test_duplicate_isbn_raises_error(db_file):
    create_book("Book One", "Author One", isbn="9780132350884", db_path=db_file)
    with pytest.raises(DuplicateIsbnError):
        create_book("Book Two", "Author Two", isbn="9780132350884", db_path=db_file)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"title": "   ", "author": "Author", "isbn": "9780132350884"},
        {"title": "Title", "author": "", "isbn": "9780132350884"},
        {"title": "Title", "author": "Author", "isbn": "invalid"},
        {"title": "Title", "author": "Author", "isbn": "9780132350884", "published_year": 500},
        {"title": "Title", "author": "Author", "isbn": "9780132350884", "total_copies": -1},
        {"title": "Title", "author": "Author", "isbn": "9780132350884", "total_copies": 2, "available_copies": 3},
    ],
)
def test_create_book_validation_errors(db_file, kwargs):
    with pytest.raises(ValueError):
        create_book(db_path=db_file, **kwargs)


def test_list_search_filter_sort_and_pagination(db_file):
    create_book("Zebra Guide", "Alice", isbn="1111111111", category="Science", total_copies=2, available_copies=0, db_path=db_file)
    create_book("Alpha Code", "Bob", isbn="2222222222", category="Tech", total_copies=3, available_copies=2, db_path=db_file)
    create_book("Beta Patterns", "Charlie", isbn="3333333333", category="Tech", total_copies=1, available_copies=1, db_path=db_file)

    assert count_books(db_path=db_file) == 3
    assert count_books(category="tech", db_path=db_file) == 2
    assert count_books(available_only=True, db_path=db_file) == 2

    tech_books = list_books(category="Tech", sort_by="title", sort_order="asc", db_path=db_file)
    assert [b["title"] for b in tech_books] == ["Alpha Code", "Beta Patterns"]

    search_results = list_books(query="222222", db_path=db_file)
    assert len(search_results) == 1
    assert search_results[0]["title"] == "Alpha Code"

    paged = list_books(sort_by="title", limit=1, offset=1, db_path=db_file)
    assert [b["title"] for b in paged] == ["Beta Patterns"]

    assert list_categories(db_path=db_file) == ["Science", "Tech"]


def test_update_book_adjusts_copies_and_fields(db_file):
    book = create_book(
        "Old Title",
        "Old Author",
        isbn="9780201633610",
        category="CS",
        total_copies=3,
        available_copies=1,
        db_path=db_file,
    )

    updated = update_book(
        book["id"],
        title="New Title",
        total_copies=5,
        db_path=db_file,
    )
    assert updated is not None
    assert updated["title"] == "New Title"
    assert updated["total_copies"] == 5
    assert updated["available_copies"] == 3

    assert update_book(99999, title="Missing", db_path=db_file) is None


def test_delete_book_and_in_use_protection(db_file):
    book = create_book("Disposable Book", "Author", isbn="9780131103627", db_path=db_file)
    assert delete_book(book["id"], db_path=db_file) is True
    assert delete_book(book["id"], db_path=db_file) is False

    borrowed_book = create_book("Active Book", "Author", isbn="9780201616224", db_path=db_file)
    member = create_user("Member User", "member@example.com", password="Password1", db_path=db_file)
    with db_connection(db_file) as conn:
        conn.execute(
            "INSERT INTO borrow_records (user_id, book_id, due_date) VALUES (?, ?, ?);",
            (member["id"], borrowed_book["id"], "2026-12-31"),
        )

    with pytest.raises(BookInUseError):
        delete_book(borrowed_book["id"], db_path=db_file)
