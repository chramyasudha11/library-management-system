from __future__ import annotations

import pytest

from database.db import DatabaseError, db_connection, init_db


@pytest.fixture()
def db_file(tmp_path):
    path = tmp_path / "books_table.db"
    init_db(db_path=path)
    return path


def test_books_table_has_expected_columns_and_defaults(db_file):
    with db_connection(db_file) as conn:
        columns = {
            row["name"]: row
            for row in conn.execute("PRAGMA table_info(books);").fetchall()
        }

        expected_columns = {
            "id",
            "isbn",
            "title",
            "author",
            "publisher",
            "publication_year",
            "category_id",
            "total_copies",
            "available_copies",
            "description",
            "created_at",
            "updated_at",
        }
        assert expected_columns.issubset(columns.keys())
        assert columns["id"]["pk"] == 1
        assert columns["isbn"]["notnull"] == 1
        assert columns["title"]["notnull"] == 1
        assert columns["author"]["notnull"] == 1
        assert columns["total_copies"]["dflt_value"] == "0"
        assert columns["available_copies"]["dflt_value"] == "0"

        fks = conn.execute("PRAGMA foreign_key_list(books);").fetchall()
        assert any(fk["from"] == "category_id" and fk["table"] == "categories" for fk in fks)


def test_books_defaults_and_optional_fields(db_file):
    with db_connection(db_file) as conn:
        conn.execute(
            "INSERT INTO books (isbn, title, author) VALUES (?, ?, ?);",
            ("9780132350884", "Clean Code", "Robert C. Martin"),
        )
        book = conn.execute(
            "SELECT * FROM books WHERE isbn = ?;", ("9780132350884",)
        ).fetchone()

    assert book is not None
    assert book["total_copies"] == 0
    assert book["available_copies"] == 0
    assert book["publisher"] is None
    assert book["publication_year"] is None
    assert book["category_id"] is None
    assert book["description"] is None
    assert book["created_at"]
    assert book["updated_at"]


@pytest.mark.parametrize(
    ("sql", "params"),
    [
        ("INSERT INTO books (title, author) VALUES (?, ?);", ("No ISBN", "Author")),
        ("INSERT INTO books (isbn, author) VALUES (?, ?);", ("1111111111111", "Author")),
        ("INSERT INTO books (isbn, title) VALUES (?, ?);", ("2222222222222", "No Author")),
    ],
)
def test_books_required_fields_cannot_be_null(db_file, sql, params):
    with pytest.raises(DatabaseError):
        with db_connection(db_file) as conn:
            conn.execute(sql, params)


def test_books_isbn_must_be_unique(db_file):
    with db_connection(db_file) as conn:
        conn.execute(
            "INSERT INTO books (isbn, title, author) VALUES (?, ?, ?);",
            ("9780201633610", "Design Patterns", "Gamma et al."),
        )

    with pytest.raises(DatabaseError):
        with db_connection(db_file) as conn:
            conn.execute(
                "INSERT INTO books (isbn, title, author) VALUES (?, ?, ?);",
                ("9780201633610", "Duplicate ISBN Book", "Someone Else"),
            )


@pytest.mark.parametrize(
    ("total_copies", "available_copies"),
    [
        (-1, 0),
        (5, -1),
        (2, 3),
    ],
)
def test_books_copy_count_constraints_reject_invalid_values(
    db_file, total_copies, available_copies
):
    with pytest.raises(DatabaseError):
        with db_connection(db_file) as conn:
            conn.execute(
                """
                INSERT INTO books (isbn, title, author, total_copies, available_copies)
                VALUES (?, ?, ?, ?, ?);
                """,
                ("9780131103627", "C Programming", "Kernighan & Ritchie", total_copies, available_copies),
            )


def test_books_category_foreign_key_is_enforced(db_file):
    with pytest.raises(DatabaseError):
        with db_connection(db_file) as conn:
            conn.execute(
                """
                INSERT INTO books (isbn, title, author, category_id)
                VALUES (?, ?, ?, ?);
                """,
                ("9780596007126", "Head First Design Patterns", "Eric Freeman", 9999),
            )

    with db_connection(db_file) as conn:
        cur = conn.execute(
            "INSERT INTO categories (name, description) VALUES (?, ?);",
            ("Software Engineering", "Software design and architecture"),
        )
        cat_id = cur.lastrowid
        conn.execute(
            """
            INSERT INTO books (isbn, title, author, publisher, publication_year, category_id, total_copies, available_copies, description)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                "9780596007126",
                "Head First Design Patterns",
                "Eric Freeman",
                "O'Reilly Media",
                2004,
                cat_id,
                4,
                4,
                "Classic patterns guide.",
            ),
        )
        row = conn.execute(
            "SELECT * FROM books WHERE isbn = ?;", ("9780596007126",)
        ).fetchone()
        assert row["category_id"] == cat_id
        assert row["publisher"] == "O'Reilly Media"
        assert row["publication_year"] == 2004

        # Deleting category sets book.category_id to NULL without deleting the book
        conn.execute("DELETE FROM categories WHERE id = ?;", (cat_id,))
        after_delete = conn.execute(
            "SELECT category_id FROM books WHERE isbn = ?;", ("9780596007126",)
        ).fetchone()
        assert after_delete["category_id"] is None


def test_books_updated_at_trigger_fires_on_update(db_file):
    with db_connection(db_file) as conn:
        conn.execute(
            """
            INSERT INTO books (isbn, title, author, created_at, updated_at)
            VALUES (?, ?, ?, '2020-01-01 00:00:00', '2020-01-01 00:00:00');
            """,
            ("9780134685991", "Effective Java", "Joshua Bloch"),
        )
        conn.execute(
            "UPDATE books SET title = ? WHERE isbn = ?;",
            ("Effective Java (3rd Edition)", "9780134685991"),
        )
        row = conn.execute(
            "SELECT updated_at FROM books WHERE isbn = ?;", ("9780134685991",)
        ).fetchone()
        assert row["updated_at"] != "2020-01-01 00:00:00"


LEGACY_BOOKS_SQL = """
CREATE TABLE books (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    isbn TEXT UNIQUE,
    title TEXT NOT NULL,
    author TEXT NOT NULL,
    category TEXT,
    published_year INTEGER,
    total_copies INTEGER NOT NULL DEFAULT 1 CHECK (total_copies >= 0),
    available_copies INTEGER NOT NULL DEFAULT 1 CHECK (available_copies >= 0 AND available_copies <= total_copies),
    created_at TEXT NOT NULL DEFAULT (CURRENT_TIMESTAMP)
);
"""


def test_init_db_migrates_legacy_books_table_without_data_loss(tmp_path):
    db_file = tmp_path / "legacy_books.db"
    with db_connection(db_file) as conn:
        conn.execute(LEGACY_BOOKS_SQL)
        conn.execute(
            """
            INSERT INTO books (
                isbn, title, author, category, published_year,
                total_copies, available_copies, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                "9780262033848",
                "Introduction to Algorithms",
                "Cormen et al.",
                "Computer Science",
                2009,
                5,
                3,
                "2021-01-02 03:04:05",
            ),
        )
        conn.execute(
            """
            INSERT INTO books (
                isbn, title, author, category, published_year,
                total_copies, available_copies
            )
            VALUES (NULL, 'Untitled Legacy Book', 'Legacy Author', 'General', 1999, 1, 1);
            """
        )

    init_db(db_path=db_file)

    with db_connection(db_file) as conn:
        columns = {
            row["name"]: row
            for row in conn.execute("PRAGMA table_info(books);").fetchall()
        }
        assert {
            "publisher",
            "publication_year",
            "category_id",
            "description",
            "updated_at",
        }.issubset(columns)
        assert columns["isbn"]["notnull"] == 1
        assert columns["total_copies"]["dflt_value"] == "0"
        assert columns["available_copies"]["dflt_value"] == "0"

        fks = conn.execute("PRAGMA foreign_key_list(books);").fetchall()
        assert any(
            fk["from"] == "category_id" and fk["table"] == "categories"
            for fk in fks
        )

        migrated = conn.execute(
            "SELECT * FROM books WHERE isbn = ?;", ("9780262033848",)
        ).fetchone()
        assert migrated is not None
        assert migrated["title"] == "Introduction to Algorithms"
        assert migrated["author"] == "Cormen et al."
        assert migrated["publication_year"] == 2009
        assert migrated["total_copies"] == 5
        assert migrated["available_copies"] == 3
        assert migrated["created_at"] == "2021-01-02 03:04:05"
        assert migrated["updated_at"]

        category = conn.execute(
            "SELECT name FROM categories WHERE id = ?;",
            (migrated["category_id"],),
        ).fetchone()
        assert category is not None and category["name"] == "Computer Science"

        generated = conn.execute(
            "SELECT isbn FROM books WHERE title = 'Untitled Legacy Book';"
        ).fetchone()
        assert generated is not None and generated["isbn"].startswith("MIGRATED-")

        # The migrated table must use the new defaults, not the legacy ones.
        conn.execute(
            "INSERT INTO books (isbn, title, author) VALUES (?, ?, ?);",
            (
                "9781491950296",
                "Designing Data-Intensive Applications",
                "Martin Kleppmann",
            ),
        )
        new_row = conn.execute(
            "SELECT total_copies, available_copies FROM books WHERE isbn = ?;",
            ("9781491950296",),
        ).fetchone()
        assert new_row["total_copies"] == 0
        assert new_row["available_copies"] == 0

    # Re-running initialization must not rebuild or lose migrated rows.
    init_db(db_path=db_file)
    with db_connection(db_file) as conn:
        count = conn.execute("SELECT COUNT(*) AS cnt FROM books;").fetchone()["cnt"]
        assert count == 3

    with pytest.raises(DatabaseError):
        with db_connection(db_file) as conn:
            conn.execute(
                """
                INSERT INTO books (isbn, title, author, total_copies)
                VALUES (?, ?, ?, ?);
                """,
                ("9780000000002", "Bad Total", "Author", -1),
            )


def test_init_db_preserves_existing_books_and_auth_tables(db_file):
    with db_connection(db_file) as conn:
        conn.execute(
            """
            INSERT INTO users (full_name, email, password_hash, role)
            VALUES ('Test Member', 'member@library.local', 'pbkdf2:sha256:1$a$b', 'Member');
            """
        )
        conn.execute(
            """
            INSERT INTO books (isbn, title, author, total_copies, available_copies)
            VALUES ('9780135957059', 'The Pragmatic Programmer', 'Hunt & Thomas', 2, 2);
            """
        )

    init_db(db_path=db_file)

    with db_connection(db_file) as conn:
        user = conn.execute(
            "SELECT email, role FROM users WHERE email = ?;", ("member@library.local",)
        ).fetchone()
        book = conn.execute(
            "SELECT title FROM books WHERE isbn = ?;", ("9780135957059",)
        ).fetchone()
        assert user is not None and user["role"] == "Member"
        assert book is not None and book["title"] == "The Pragmatic Programmer"
