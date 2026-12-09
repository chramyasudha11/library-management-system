from __future__ import annotations

import sqlite3
from typing import Any

from flask import Blueprint, jsonify, request

from database.db import get_db
from routes.auth import _json_error, role_required


categories_bp = Blueprint("categories", __name__, url_prefix="/api/categories")


def _clean_name(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Category name is required.")
    cleaned = value.strip()
    if len(cleaned) > 120:
        raise ValueError("Category name must not exceed 120 characters.")
    return cleaned


def _clean_description(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("description must be a string.")
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > 500:
        raise ValueError("description must not exceed 500 characters.")
    return cleaned


@categories_bp.get("")
def list_categories_endpoint():
    """List all categories with book counts."""
    conn = get_db()
    rows = conn.execute(
        """
        SELECT
            c.id,
            c.name,
            c.description,
            c.created_at,
            c.updated_at,
            COUNT(b.id) AS book_count,
            COALESCE(SUM(CASE WHEN b.available_copies > 0 THEN 1 ELSE 0 END), 0) AS available_book_count
        FROM categories c
        LEFT JOIN books b ON b.category_id = c.id
        GROUP BY c.id
        ORDER BY LOWER(c.name) ASC;
        """
    ).fetchall()
    return jsonify({"categories": [dict(row) for row in rows]}), 200


@categories_bp.post("")
@role_required("Admin", "Librarian")
def create_category_endpoint():
    """Create a new book category (Admin or Librarian only)."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _json_error(400, "Bad Request", "Request body must be a JSON object.")

    try:
        name = _clean_name(payload.get("name"))
        description = _clean_description(payload.get("description"))
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))

    conn = get_db()
    try:
        cur = conn.execute(
            "INSERT INTO categories (name, description) VALUES (?, ?);",
            (name, description),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        return _json_error(409, "Conflict", "A category with this name already exists.")

    created = conn.execute(
        "SELECT id, name, description, created_at, updated_at FROM categories WHERE id = ?;",
        (cur.lastrowid,),
    ).fetchone()
    return jsonify({"message": "Category created.", "category": dict(created)}), 201


@categories_bp.put("/<int:category_id>")
@role_required("Admin", "Librarian")
def update_category_endpoint(category_id: int):
    """Update a category's name or description (Admin or Librarian only)."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not payload:
        return _json_error(400, "Bad Request", "Request body must be a non-empty JSON object.")

    conn = get_db()
    existing = conn.execute(
        "SELECT id, name, description FROM categories WHERE id = ?;",
        (category_id,),
    ).fetchone()
    if existing is None:
        return _json_error(404, "Not Found", "Category not found.")

    assignments: list[str] = []
    params: list[Any] = []
    try:
        if "name" in payload:
            assignments.append("name = ?")
            params.append(_clean_name(payload["name"]))
        if "description" in payload:
            assignments.append("description = ?")
            params.append(_clean_description(payload["description"]))
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))

    if not assignments:
        return _json_error(400, "Bad Request", "No valid updatable fields provided.")

    params.append(category_id)
    try:
        conn.execute(f"UPDATE categories SET {', '.join(assignments)} WHERE id = ?;", params)
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        return _json_error(409, "Conflict", "A category with this name already exists.")

    updated = conn.execute(
        "SELECT id, name, description, created_at, updated_at FROM categories WHERE id = ?;",
        (category_id,),
    ).fetchone()
    return jsonify({"message": "Category updated.", "category": dict(updated)}), 200


@categories_bp.delete("/<int:category_id>")
@role_required("Admin", "Librarian")
def delete_category_endpoint(category_id: int):
    """Delete a category by ID (Admin or Librarian only)."""
    conn = get_db()
    existing = conn.execute("SELECT id FROM categories WHERE id = ?;", (category_id,)).fetchone()
    if existing is None:
        return _json_error(404, "Not Found", "Category not found.")
    affected = conn.execute(
        "SELECT COUNT(*) AS total FROM books WHERE category_id = ?;",
        (category_id,),
    ).fetchone()["total"]
    conn.execute("DELETE FROM categories WHERE id = ?;", (category_id,))
    conn.commit()
    return jsonify({
        "message": "Category deleted.",
        "books_uncategorized": int(affected),
    }), 200


@categories_bp.get("/analytics")
@role_required("Admin", "Librarian")
def category_circulation_analytics():
    """Summarize inventory and borrowing activity by category."""
    raw_limit = (request.args.get("limit") or "20").strip()
    try:
        limit = int(raw_limit)
    except ValueError:
        return _json_error(400, "Bad Request", "limit must be an integer.")
    if limit < 1 or limit > 100:
        return _json_error(400, "Bad Request", "limit must be between 1 and 100.")

    rows = get_db().execute(
        """
        WITH inventory AS (
            SELECT category_id, COUNT(*) AS title_count,
                   SUM(total_copies) AS total_copies,
                   SUM(available_copies) AS available_copies
            FROM books
            GROUP BY category_id
        ),
        activity AS (
            SELECT b.category_id, COUNT(br.id) AS borrow_count,
                   SUM(CASE WHEN br.status IN ('borrowed', 'overdue') THEN 1 ELSE 0 END)
                       AS active_loans,
                   SUM(CASE WHEN br.status = 'returned' THEN 1 ELSE 0 END)
                       AS returned_loans
            FROM books b
            LEFT JOIN borrow_records br ON br.book_id = b.id
            GROUP BY b.category_id
        )
        SELECT c.id AS category_id, COALESCE(c.name, 'Uncategorized') AS category,
               COALESCE(i.title_count, 0) AS title_count,
               COALESCE(i.total_copies, 0) AS total_copies,
               COALESCE(i.available_copies, 0) AS available_copies,
               COALESCE(a.borrow_count, 0) AS borrow_count,
               COALESCE(a.active_loans, 0) AS active_loans,
               COALESCE(a.returned_loans, 0) AS returned_loans
        FROM inventory i
        LEFT JOIN categories c ON c.id = i.category_id
        LEFT JOIN activity a ON a.category_id IS i.category_id
        ORDER BY borrow_count DESC, LOWER(category) ASC
        LIMIT ?;
        """,
        (limit,),
    ).fetchall()
    return jsonify({"categories": [dict(row) for row in rows]}), 200
