from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import logging
from pathlib import Path
import re
import sqlite3
from typing import Any, Iterator

from flask import has_app_context

from database.db import DatabaseError, db_connection, get_db


logger = logging.getLogger(__name__)

_BOOK_SELECT = """
SELECT
    b.id,
    b.isbn,
    b.title,
    b.author,
    b.publisher,
    b.publication_year,
    b.publication_year AS published_year,
    b.category_id,
    c.name AS category,
    b.total_copies,
    b.available_copies,
    b.description,
    b.created_at,
    b.updated_at
FROM books b
LEFT JOIN categories c ON c.id = b.category_id
"""
_SORT_COLUMNS = {
    "id": "b.id",
    "title": "LOWER(b.title)",
    "author": "LOWER(b.author)",
    "publication_year": "b.publication_year",
    "published_year": "b.publication_year",
    "available_copies": "b.available_copies",
    "created_at": "b.created_at",
}
_ISBN_RE = re.compile(r"^[0-9Xx-]{10,20}$")
_UNSET = object()


class DuplicateIsbnError(DatabaseError):
    """Raised when attempting to store an ISBN that already exists."""


class BookInUseError(DatabaseError):
    """Raised when deleting a book that has linked borrow records."""


def _validate_book_id(book_id: int) -> int:
    if isinstance(book_id, bool) or not isinstance(book_id, int) or book_id <= 0:
        raise ValueError("book_id must be a positive integer.")
    return book_id


def _normalize_required_text(value: str, field_name: str, max_length: int = 255) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} is required and cannot be empty.")
    cleaned = value.strip()
    if len(cleaned) > max_length:
        raise ValueError(f"{field_name} must not exceed {max_length} characters.")
    return cleaned


def _normalize_optional_text(value: str | None, field_name: str, max_length: int = 255) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string or None.")
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_length:
        raise ValueError(f"{field_name} must not exceed {max_length} characters.")
    return cleaned


def _normalize_isbn(isbn: str | None) -> str:
    if not isinstance(isbn, str) or not isbn.strip():
        raise ValueError("isbn is required and cannot be empty.")
    cleaned = isbn.strip().upper()
    compact = cleaned.replace("-", "").replace(" ", "")
    if len(compact) not in (10, 13) or not _ISBN_RE.match(cleaned.replace(" ", "")):
        raise ValueError("isbn must be a valid 10- or 13-character ISBN.")
    return cleaned


def _validate_publication_year(year: int | None) -> int | None:
    if year is None:
        return None
    if isinstance(year, bool) or not isinstance(year, int):
        raise ValueError("publication_year must be an integer.")
    max_year = datetime.now(timezone.utc).year + 1
    if year < 1000 or year > max_year:
        raise ValueError(f"publication_year must be between 1000 and {max_year}.")
    return year


def _validate_copy_count(value: int, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field_name} must be a non-negative integer.")
    return value


def _resolve_category_id(
    conn: sqlite3.Connection,
    *,
    category: Any = _UNSET,
    category_id: Any = _UNSET,
) -> int | None:
    if category_id is not _UNSET:
        if category_id is None:
            return None
        if isinstance(category_id, bool) or not isinstance(category_id, int) or category_id <= 0:
            raise ValueError("category_id must be a positive integer or None.")
        row = conn.execute("SELECT id FROM categories WHERE id = ?;", (category_id,)).fetchone()
        if row is None:
            raise ValueError(f"Category {category_id} does not exist.")
        return int(row["id"])

    if category is _UNSET or category is None:
        return None
    clean_name = _normalize_optional_text(category, "category", max_length=120)
    if clean_name is None:
        return None
    existing = conn.execute(
        "SELECT id FROM categories WHERE LOWER(name) = LOWER(?);",
        (clean_name,),
    ).fetchone()
    if existing is not None:
        return int(existing["id"])
    cur = conn.execute("INSERT INTO categories (name) VALUES (?);", (clean_name,))
    return int(cur.lastrowid)


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return dict(row)


@contextmanager
def _managed_connection(
    db_path: str | Path | None = None,
    *,
    write: bool = False,
) -> Iterator[sqlite3.Connection]:
    """Yield an active SQLite connection with consistent error and transaction handling."""
    if db_path is None and has_app_context():
        conn = get_db()
        try:
            yield conn
            if write:
                conn.commit()
        except sqlite3.IntegrityError as exc:
            if write:
                conn.rollback()
            msg = str(exc)
            if "books.isbn" in msg:
                raise DuplicateIsbnError("A book with this ISBN already exists.") from exc
            if "FOREIGN KEY constraint failed" in msg:
                raise BookInUseError("Book cannot be deleted while referenced by borrow records.") from exc
            logger.exception("SQLite integrity error during book operation.")
            raise DatabaseError("Book database constraint error.") from exc
        except sqlite3.Error as exc:
            if write:
                conn.rollback()
            logger.exception("SQLite error during book operation.")
            raise DatabaseError("Book database operation failed.") from exc
        return

    try:
        with db_connection(db_path=db_path) as conn:
            yield conn
    except DatabaseError as exc:
        cause = exc.__cause__
        if isinstance(cause, sqlite3.IntegrityError):
            msg = str(cause)
            if "books.isbn" in msg:
                raise DuplicateIsbnError("A book with this ISBN already exists.") from cause
            if "FOREIGN KEY constraint failed" in msg:
                raise BookInUseError("Book cannot be deleted while referenced by borrow records.") from cause
        raise


def create_book(
    title: str,
    author: str,
    *,
    isbn: str,
    publisher: str | None = None,
    category: str | None = None,
    category_id: int | None = None,
    publication_year: int | None = None,
    published_year: int | None = None,
    total_copies: int = 1,
    available_copies: int | None = None,
    description: str | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Create a new book record linked to categories and return the created row."""
    clean_title = _normalize_required_text(title, "title")
    clean_author = _normalize_required_text(author, "author")
    clean_isbn = _normalize_isbn(isbn)
    clean_publisher = _normalize_optional_text(publisher, "publisher")
    clean_description = _normalize_optional_text(description, "description", max_length=2000)
    raw_year = publication_year if publication_year is not None else published_year
    clean_year = _validate_publication_year(raw_year)
    clean_total = _validate_copy_count(total_copies, "total_copies")
    clean_available = (
        clean_total
        if available_copies is None
        else _validate_copy_count(available_copies, "available_copies")
    )
    if clean_available > clean_total:
        raise ValueError("available_copies cannot exceed total_copies.")

    with _managed_connection(db_path=db_path, write=True) as conn:
        resolved_cat_id = _resolve_category_id(
            conn,
            category=category if category is not None else _UNSET,
            category_id=category_id if category_id is not None else _UNSET,
        )
        cursor = conn.execute(
            """
            INSERT INTO books (
                isbn, title, author, publisher, publication_year, category_id,
                total_copies, available_copies, description
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                clean_isbn,
                clean_title,
                clean_author,
                clean_publisher,
                clean_year,
                resolved_cat_id,
                clean_total,
                clean_available,
                clean_description,
            ),
        )
        row = conn.execute(
            f"{_BOOK_SELECT} WHERE b.id = ?;",
            (cursor.lastrowid,),
        ).fetchone()
        created = _row_to_dict(row)
        if created is None:
            raise DatabaseError("Failed to retrieve newly created book.")
        return created


def get_book_by_id(
    book_id: int,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Return a book dictionary by ID, or None if not found."""
    valid_id = _validate_book_id(book_id)
    with _managed_connection(db_path=db_path, write=False) as conn:
        row = conn.execute(
            f"{_BOOK_SELECT} WHERE b.id = ?;",
            (valid_id,),
        ).fetchone()
        return _row_to_dict(row)


def get_book_by_isbn(
    isbn: str,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Return a book dictionary by ISBN, or None if not found."""
    clean_isbn = _normalize_isbn(isbn)
    with _managed_connection(db_path=db_path, write=False) as conn:
        row = conn.execute(
            f"{_BOOK_SELECT} WHERE b.isbn = ?;",
            (clean_isbn,),
        ).fetchone()
        return _row_to_dict(row)


def _build_filter_clause(
    *,
    query: str | None = None,
    category: str | None = None,
    available_only: bool = False,
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if query is not None and query.strip():
        like_term = f"%{query.strip()}%"
        clauses.append("(b.title LIKE ? OR b.author LIKE ? OR b.isbn LIKE ?)")
        params.extend([like_term, like_term, like_term])

    if category is not None and category.strip():
        clauses.append("LOWER(COALESCE(c.name, '')) = LOWER(?)")
        params.append(category.strip())

    if available_only:
        clauses.append("b.available_copies > 0")

    where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


def list_books(
    *,
    query: str | None = None,
    category: str | None = None,
    available_only: bool = False,
    sort_by: str = "id",
    sort_order: str = "asc",
    limit: int = 50,
    offset: int = 0,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """List books with optional search, category/availability filtering, sorting, and pagination."""
    if sort_by not in _SORT_COLUMNS:
        raise ValueError(f"sort_by must be one of: {', '.join(sorted(_SORT_COLUMNS))}.")
    normalized_order = sort_order.strip().lower()
    if normalized_order not in ("asc", "desc"):
        raise ValueError("sort_order must be 'asc' or 'desc'.")
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1 or limit > 200:
        raise ValueError("limit must be an integer between 1 and 200.")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must be a non-negative integer.")

    where_sql, params = _build_filter_clause(
        query=query,
        category=category,
        available_only=available_only,
    )
    order_expr = _SORT_COLUMNS[sort_by]
    sql = (
        f"{_BOOK_SELECT}{where_sql} "
        f"ORDER BY {order_expr} {normalized_order.upper()}, b.id ASC LIMIT ? OFFSET ?;"
    )
    params.extend([limit, offset])

    with _managed_connection(db_path=db_path, write=False) as conn:
        rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]


def count_books(
    *,
    query: str | None = None,
    category: str | None = None,
    available_only: bool = False,
    db_path: str | Path | None = None,
) -> int:
    """Count total books matching optional filters."""
    where_sql, params = _build_filter_clause(
        query=query,
        category=category,
        available_only=available_only,
    )
    with _managed_connection(db_path=db_path, write=False) as conn:
        row = conn.execute(
            f"SELECT COUNT(*) AS total FROM books b LEFT JOIN categories c ON c.id = b.category_id{where_sql};",
            params,
        ).fetchone()
        return int(row["total"]) if row is not None else 0


def list_categories(db_path: str | Path | None = None) -> list[str]:
    """Return sorted distinct category names."""
    with _managed_connection(db_path=db_path, write=False) as conn:
        rows = conn.execute(
            "SELECT name FROM categories ORDER BY LOWER(name) ASC;"
        ).fetchall()
        return [str(row["name"]) for row in rows]


def update_book(
    book_id: int,
    *,
    title: Any = _UNSET,
    author: Any = _UNSET,
    isbn: Any = _UNSET,
    publisher: Any = _UNSET,
    category: Any = _UNSET,
    category_id: Any = _UNSET,
    publication_year: Any = _UNSET,
    published_year: Any = _UNSET,
    total_copies: Any = _UNSET,
    available_copies: Any = _UNSET,
    description: Any = _UNSET,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Update book fields for the given ID and return the updated book or None."""
    valid_id = _validate_book_id(book_id)

    with _managed_connection(db_path=db_path, write=True) as conn:
        existing_row = conn.execute(
            f"{_BOOK_SELECT} WHERE b.id = ?;",
            (valid_id,),
        ).fetchone()
        existing = _row_to_dict(existing_row)
        if existing is None:
            return None

        assignments: list[str] = []
        params: list[Any] = []

        if title is not _UNSET:
            assignments.append("title = ?")
            params.append(_normalize_required_text(title, "title"))
        if author is not _UNSET:
            assignments.append("author = ?")
            params.append(_normalize_required_text(author, "author"))
        if isbn is not _UNSET:
            assignments.append("isbn = ?")
            params.append(_normalize_isbn(isbn))
        if publisher is not _UNSET:
            assignments.append("publisher = ?")
            params.append(_normalize_optional_text(publisher, "publisher"))
        if description is not _UNSET:
            assignments.append("description = ?")
            params.append(_normalize_optional_text(description, "description", max_length=2000))
        if category is not _UNSET or category_id is not _UNSET:
            assignments.append("category_id = ?")
            params.append(_resolve_category_id(conn, category=category, category_id=category_id))

        effective_year = publication_year if publication_year is not _UNSET else published_year
        if effective_year is not _UNSET:
            assignments.append("publication_year = ?")
            params.append(_validate_publication_year(effective_year))

        new_total = (
            existing["total_copies"]
            if total_copies is _UNSET
            else _validate_copy_count(total_copies, "total_copies")
        )
        new_available = (
            existing["available_copies"]
            if available_copies is _UNSET
            else _validate_copy_count(available_copies, "available_copies")
        )

        if total_copies is not _UNSET and available_copies is _UNSET:
            delta = new_total - existing["total_copies"]
            new_available = max(0, existing["available_copies"] + delta)

        if new_available > new_total:
            raise ValueError("available_copies cannot exceed total_copies.")

        if total_copies is not _UNSET:
            assignments.append("total_copies = ?")
            params.append(new_total)
        if available_copies is not _UNSET or total_copies is not _UNSET:
            assignments.append("available_copies = ?")
            params.append(new_available)

        if not assignments:
            raise ValueError("At least one field must be provided to update.")

        params.append(valid_id)
        conn.execute(
            f"UPDATE books SET {', '.join(assignments)} WHERE id = ?;",
            params,
        )
        updated_row = conn.execute(
            f"{_BOOK_SELECT} WHERE b.id = ?;",
            (valid_id,),
        ).fetchone()
        return _row_to_dict(updated_row)


def delete_book(book_id: int, db_path: str | Path | None = None) -> bool:
    """Delete a book by ID. Returns True if deleted, False if not found."""
    valid_id = _validate_book_id(book_id)
    with _managed_connection(db_path=db_path, write=True) as conn:
        cursor = conn.execute("DELETE FROM books WHERE id = ?;", (valid_id,))
        return cursor.rowcount > 0
