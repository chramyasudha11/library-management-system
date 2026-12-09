from __future__ import annotations

from datetime import datetime, timezone
import csv
import io
import logging
import math
import re
import sqlite3
from typing import Any

from flask import Blueprint, jsonify, request

from database.db import get_db
from routes.auth import _json_error, role_required


logger = logging.getLogger(__name__)

books_bp = Blueprint("books", __name__, url_prefix="/api/books")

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


def _parse_bool_param(raw: str | None) -> bool:
    if raw is None:
        return False
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int_param(raw: str | None, name: str, default: int, minimum: int, maximum: int) -> int:
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer.") from exc
    if value < minimum or value > maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}.")
    return value


def _clean_required_str(value: Any, field: str, max_len: int = 255) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} is required.")
    cleaned = value.strip()
    if len(cleaned) > max_len:
        raise ValueError(f"{field} must not exceed {max_len} characters.")
    return cleaned


def _clean_optional_str(value: Any, field: str, max_len: int = 255) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a string.")
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        raise ValueError(f"{field} must not exceed {max_len} characters.")
    return cleaned


def _clean_isbn(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("isbn is required.")
    cleaned = value.strip().upper()
    compact = cleaned.replace("-", "").replace(" ", "")
    if len(compact) not in (10, 13) or not _ISBN_RE.match(cleaned.replace(" ", "")):
        raise ValueError("isbn must be a valid 10- or 13-character ISBN.")
    return cleaned


def _clean_year(value: Any) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("publication_year must be an integer.")
    max_year = datetime.now(timezone.utc).year + 1
    if value < 1000 or value > max_year:
        raise ValueError(f"publication_year must be between 1000 and {max_year}.")
    return value


def _clean_non_negative_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field} must be a non-negative integer.")
    return value


def _resolve_category_id(conn: sqlite3.Connection, payload: dict[str, Any]) -> int | None:
    if "category_id" in payload:
        raw_id = payload["category_id"]
        if raw_id is None:
            return None
        if isinstance(raw_id, bool) or not isinstance(raw_id, int) or raw_id <= 0:
            raise ValueError("category_id must be a positive integer.")
        row = conn.execute("SELECT id FROM categories WHERE id = ?;", (raw_id,)).fetchone()
        if row is None:
            raise ValueError(f"Category {raw_id} not found.")
        return int(row["id"])

    raw_name = _clean_optional_str(payload.get("category"), "category", max_len=120)
    if raw_name is None:
        return None
    existing = conn.execute(
        "SELECT id FROM categories WHERE LOWER(name) = LOWER(?);",
        (raw_name,),
    ).fetchone()
    if existing is not None:
        return int(existing["id"])
    cur = conn.execute("INSERT INTO categories (name) VALUES (?);", (raw_name,))
    return int(cur.lastrowid)


@books_bp.get("")
def list_books_endpoint():
    """Search, filter, sort, and paginate catalog books."""
    query = (request.args.get("q") or "").strip()
    category = (request.args.get("category") or "").strip()
    available_only = _parse_bool_param(request.args.get("available_only"))
    sort_by = (request.args.get("sort_by") or "id").strip()
    sort_order = (request.args.get("sort_order") or "asc").strip().lower()

    if sort_by not in _SORT_COLUMNS:
        return _json_error(400, "Bad Request", f"Invalid sort_by value: {sort_by}.")
    if sort_order not in ("asc", "desc"):
        return _json_error(400, "Bad Request", "sort_order must be 'asc' or 'desc'.")

    try:
        page = _parse_int_param(request.args.get("page"), "page", 1, 1, 10000)
        per_page = _parse_int_param(request.args.get("per_page"), "per_page", 20, 1, 100)
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))

    clauses: list[str] = []
    params: list[Any] = []
    if query:
        like_term = f"%{query}%"
        clauses.append("(b.title LIKE ? OR b.author LIKE ? OR b.isbn LIKE ? OR COALESCE(b.description, '') LIKE ?)")
        params.extend([like_term, like_term, like_term, like_term])
    if category:
        clauses.append("LOWER(COALESCE(c.name, '')) = LOWER(?)")
        params.append(category)
    if available_only:
        clauses.append("b.available_copies > 0")

    where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    conn = get_db()
    total_row = conn.execute(
        f"SELECT COUNT(*) AS total FROM books b LEFT JOIN categories c ON c.id = b.category_id{where_sql};",
        params,
    ).fetchone()
    total = int(total_row["total"]) if total_row else 0

    offset = (page - 1) * per_page
    order_expr = _SORT_COLUMNS[sort_by]
    rows = conn.execute(
        f"{_BOOK_SELECT}{where_sql} "
        f"ORDER BY {order_expr} {sort_order.upper()}, b.id ASC LIMIT ? OFFSET ?;",
        [*params, per_page, offset],
    ).fetchall()

    pages = max(1, math.ceil(total / per_page)) if total else 1
    return (
        jsonify(
            {
                "books": [dict(row) for row in rows],
                "total": total,
                "page": page,
                "per_page": per_page,
                "pages": pages,
                "has_next": page < pages,
                "has_previous": page > 1,
                "next_page": page + 1 if page < pages else None,
                "previous_page": page - 1 if page > 1 else None,
            }
        ),
        200,
    )


@books_bp.post("/import")
@role_required("Admin", "Librarian")
def import_books_endpoint():
    """Import catalog books from a CSV file, reporting row-level errors."""
    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename:
        return _json_error(400, "Bad Request", "A CSV file is required.")
    raw = uploaded.read(1_000_001)
    if len(raw) > 1_000_000:
        return _json_error(413, "Payload Too Large", "CSV file must be 1 MB or smaller.")
    try:
        text = raw.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        required = {"title", "author", "isbn"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            return _json_error(400, "Bad Request", "CSV must include title, author, and isbn columns.")
        rows = list(reader)
    except (UnicodeDecodeError, csv.Error):
        return _json_error(400, "Bad Request", "The uploaded file is not a valid UTF-8 CSV.")
    if not rows:
        return _json_error(400, "Bad Request", "CSV contains no book rows.")
    if len(rows) > 500:
        return _json_error(400, "Bad Request", "A maximum of 500 books can be imported at once.")

    conn = get_db()
    imported = []
    errors = []
    for row_number, row in enumerate(rows, start=2):
        conn.execute("SAVEPOINT csv_import_row;")
        try:
            title = _clean_required_str(row.get("title"), "title")
            author = _clean_required_str(row.get("author"), "author")
            isbn = _clean_isbn(row.get("isbn"))
            publisher = _clean_optional_str(row.get("publisher"), "publisher")
            description = _clean_optional_str(row.get("description"), "description", max_len=2000)
            raw_year = (row.get("publication_year") or "").strip()
            year = _clean_year(int(raw_year) if raw_year else None)
            raw_copies = (row.get("total_copies") or "1").strip()
            copies = int(raw_copies)
            copies = _clean_non_negative_int(copies, "total_copies")
            category_id = _resolve_category_id(conn, {"category": row.get("category")})
            conn.execute(
                """INSERT INTO books
                   (isbn, title, author, publisher, publication_year, category_id,
                    total_copies, available_copies, description)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);""",
                (isbn, title, author, publisher, year, category_id, copies, copies, description),
            )
            imported.append({"row": row_number, "isbn": isbn, "title": title})
            conn.execute("RELEASE SAVEPOINT csv_import_row;")
        except (ValueError, TypeError, sqlite3.IntegrityError) as exc:
            conn.execute("ROLLBACK TO SAVEPOINT csv_import_row;")
            conn.execute("RELEASE SAVEPOINT csv_import_row;")
            errors.append({"row": row_number, "isbn": (row.get("isbn") or "").strip(), "error": str(exc)})
    conn.commit()
    return jsonify({"message": "CSV import completed.", "imported_count": len(imported),
                    "error_count": len(errors), "imported": imported, "errors": errors}), 200


@books_bp.get("/categories")
def list_categories_endpoint():
    """Return distinct book categories."""
    conn = get_db()
    rows = conn.execute(
        "SELECT name FROM categories ORDER BY LOWER(name) ASC;"
    ).fetchall()
    return jsonify({"categories": [row["name"] for row in rows]}), 200


@books_bp.get("/<int:book_id>")
def get_book_endpoint(book_id: int):
    """Return a single book by ID."""
    conn = get_db()
    row = conn.execute(
        f"{_BOOK_SELECT} WHERE b.id = ?;",
        (book_id,),
    ).fetchone()
    if row is None:
        return _json_error(404, "Not Found", "Book not found.")
    return jsonify({"book": dict(row)}), 200


@books_bp.post("")
@role_required("Admin", "Librarian")
def create_book_endpoint():
    """Create a new book record (Admin or Librarian only)."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _json_error(400, "Bad Request", "Request body must be a JSON object.")

    conn = get_db()
    try:
        title = _clean_required_str(payload.get("title"), "title")
        author = _clean_required_str(payload.get("author"), "author")
        isbn = _clean_isbn(payload.get("isbn"))
        publisher = _clean_optional_str(payload.get("publisher"), "publisher")
        description = _clean_optional_str(payload.get("description"), "description", max_len=2000)
        raw_year = payload.get("publication_year", payload.get("published_year"))
        publication_year = _clean_year(raw_year)
        total_copies = (
            1
            if payload.get("total_copies") is None
            else _clean_non_negative_int(payload.get("total_copies"), "total_copies")
        )
        available_copies = (
            total_copies
            if payload.get("available_copies") is None
            else _clean_non_negative_int(payload.get("available_copies"), "available_copies")
        )
        if available_copies > total_copies:
            raise ValueError("available_copies cannot exceed total_copies.")
        category_id = _resolve_category_id(conn, payload)
    except ValueError as exc:
        conn.rollback()
        return _json_error(400, "Bad Request", str(exc))

    try:
        cursor = conn.execute(
            """
            INSERT INTO books (
                isbn, title, author, publisher, publication_year, category_id,
                total_copies, available_copies, description
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                isbn,
                title,
                author,
                publisher,
                publication_year,
                category_id,
                total_copies,
                available_copies,
                description,
            ),
        )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        if "books.isbn" in str(exc):
            return _json_error(409, "Conflict", "A book with this ISBN already exists.")
        return _json_error(400, "Bad Request", "Invalid book data.")

    created = conn.execute(
        f"{_BOOK_SELECT} WHERE b.id = ?;",
        (cursor.lastrowid,),
    ).fetchone()
    return jsonify({"message": "Book created.", "book": dict(created)}), 201


@books_bp.put("/<int:book_id>")
@role_required("Admin", "Librarian")
def update_book_endpoint(book_id: int):
    """Update an existing book record (Admin or Librarian only)."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not payload:
        return _json_error(400, "Bad Request", "Request body must be a non-empty JSON object.")

    conn = get_db()
    existing = conn.execute(
        f"{_BOOK_SELECT} WHERE b.id = ?;",
        (book_id,),
    ).fetchone()
    if existing is None:
        return _json_error(404, "Not Found", "Book not found.")

    assignments: list[str] = []
    params: list[Any] = []
    try:
        if "title" in payload:
            assignments.append("title = ?")
            params.append(_clean_required_str(payload["title"], "title"))
        if "author" in payload:
            assignments.append("author = ?")
            params.append(_clean_required_str(payload["author"], "author"))
        if "isbn" in payload:
            assignments.append("isbn = ?")
            params.append(_clean_isbn(payload["isbn"]))
        if "publisher" in payload:
            assignments.append("publisher = ?")
            params.append(_clean_optional_str(payload["publisher"], "publisher"))
        if "description" in payload:
            assignments.append("description = ?")
            params.append(_clean_optional_str(payload["description"], "description", max_len=2000))
        if "category_id" in payload or "category" in payload:
            assignments.append("category_id = ?")
            params.append(_resolve_category_id(conn, payload))
        if "publication_year" in payload or "published_year" in payload:
            raw_year = payload.get("publication_year", payload.get("published_year"))
            assignments.append("publication_year = ?")
            params.append(_clean_year(raw_year))

        new_total = (
            _clean_non_negative_int(payload["total_copies"], "total_copies")
            if "total_copies" in payload
            else int(existing["total_copies"])
        )
        new_available = (
            _clean_non_negative_int(payload["available_copies"], "available_copies")
            if "available_copies" in payload
            else int(existing["available_copies"])
        )
        if "total_copies" in payload and "available_copies" not in payload:
            delta = new_total - int(existing["total_copies"])
            new_available = max(0, int(existing["available_copies"]) + delta)
        if new_available > new_total:
            raise ValueError("available_copies cannot exceed total_copies.")

        if "total_copies" in payload:
            assignments.append("total_copies = ?")
            params.append(new_total)
        if "available_copies" in payload or "total_copies" in payload:
            assignments.append("available_copies = ?")
            params.append(new_available)
    except ValueError as exc:
        conn.rollback()
        return _json_error(400, "Bad Request", str(exc))

    if not assignments:
        return _json_error(400, "Bad Request", "No valid updatable fields provided.")

    params.append(book_id)
    try:
        conn.execute(f"UPDATE books SET {', '.join(assignments)} WHERE id = ?;", params)
        conn.commit()
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        if "books.isbn" in str(exc):
            return _json_error(409, "Conflict", "A book with this ISBN already exists.")
        return _json_error(400, "Bad Request", "Invalid book update.")

    updated = conn.execute(
        f"{_BOOK_SELECT} WHERE b.id = ?;",
        (book_id,),
    ).fetchone()
    return jsonify({"message": "Book updated.", "book": dict(updated)}), 200


@books_bp.delete("/<int:book_id>")
@role_required("Admin", "Librarian")
def delete_book_endpoint(book_id: int):
    """Delete a book by ID (Admin or Librarian only)."""
    conn = get_db()
    try:
        cursor = conn.execute("DELETE FROM books WHERE id = ?;", (book_id,))
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        return _json_error(
            409,
            "Conflict",
            "Book cannot be deleted because it has existing borrow records.",
        )

    if cursor.rowcount == 0:
        return _json_error(404, "Not Found", "Book not found.")
    return jsonify({"message": "Book deleted."}), 200
