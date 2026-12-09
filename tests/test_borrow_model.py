from __future__ import annotations

import pytest

from database.db import db_connection, init_db
from models.borrow import (
    BookUnavailableError,
    BorrowError,
    BorrowLimitError,
    DuplicateBorrowError,
    calculate_due_date,
    get_borrow_record,
    issue_book,
    list_borrow_records,
    return_book,
    sync_overdue_records,
)
from models.user import create_user


@pytest.fixture()
def seeded_db(tmp_path):
    path = tmp_path / "borrow_model.db"
    init_db(db_path=path)
    user = create_user("Alice Reader", "alice@example.com", password="Password1", db_path=path)
    inactive = create_user(
        "Inactive Reader",
        "inactive@example.com",
        password="Password1",
        is_active=False,
        db_path=path,
    )
    with db_connection(path) as conn:
        c1 = conn.execute(
            "INSERT INTO books (isbn, title, author, total_copies, available_copies) VALUES (?, ?, ?, ?, ?);",
            ("9780132350884", "Clean Code", "Robert C. Martin", 2, 2),
        )
        c2 = conn.execute(
            "INSERT INTO books (isbn, title, author, total_copies, available_copies) VALUES (?, ?, ?, ?, ?);",
            ("9780201633610", "Design Patterns", "Gamma et al.", 1, 0),
        )
        c3 = conn.execute(
            "INSERT INTO books (isbn, title, author, total_copies, available_copies) VALUES (?, ?, ?, ?, ?);",
            ("9780596007126", "Head First", "Freeman", 1, 1),
        )
        book1_id, book2_id, book3_id = c1.lastrowid, c2.lastrowid, c3.lastrowid
    return path, user["id"], inactive["id"], book1_id, book2_id, book3_id


def test_issue_and_return_book_updates_copies(seeded_db):
    path, user_id, _inactive_id, book1_id, _book2_id, _book3_id = seeded_db

    record = issue_book(user_id, book1_id, loan_days=7, db_path=path)
    assert record["status"] == "borrowed"
    assert record["book_title"] == "Clean Code"
    assert record["user_email"] == "alice@example.com"
    assert record["due_date"] == calculate_due_date(loan_days=7)

    with db_connection(path) as conn:
        copies = conn.execute("SELECT available_copies FROM books WHERE id = ?;", (book1_id,)).fetchone()
        assert copies["available_copies"] == 1

    returned = return_book(record["id"], db_path=path)
    assert returned["status"] == "returned"
    assert returned["returned_at"] is not None

    with db_connection(path) as conn:
        copies = conn.execute("SELECT available_copies FROM books WHERE id = ?;", (book1_id,)).fetchone()
        assert copies["available_copies"] == 2

    with pytest.raises(BorrowError):
        return_book(record["id"], db_path=path)


def test_issue_validation_and_limits(seeded_db):
    path, user_id, inactive_id, book1_id, book2_id, book3_id = seeded_db

    with pytest.raises(BorrowError):
        issue_book(inactive_id, book1_id, db_path=path)

    with pytest.raises(BookUnavailableError):
        issue_book(user_id, book2_id, db_path=path)

    issue_book(user_id, book1_id, max_active_borrows=1, db_path=path)
    with pytest.raises(DuplicateBorrowError):
        issue_book(user_id, book1_id, db_path=path)

    with pytest.raises(BorrowLimitError):
        issue_book(user_id, book3_id, max_active_borrows=1, db_path=path)


def test_sync_overdue_records_and_filtering(seeded_db):
    path, user_id, _inactive_id, book1_id, _book2_id, _book3_id = seeded_db

    record = issue_book(user_id, book1_id, due_date="2026-01-01", db_path=path)
    updated_count = sync_overdue_records(as_of_date="2026-01-10", db_path=path)
    assert updated_count == 1

    fetched = get_borrow_record(record["id"], db_path=path)
    assert fetched is not None
    assert fetched["status"] == "overdue"

    overdue_list = list_borrow_records(overdue_only=True, db_path=path)
    assert len(overdue_list) == 1
    assert overdue_list[0]["id"] == record["id"]
