from __future__ import annotations

from flask import Blueprint, g, jsonify, render_template, request

from database.db import get_db
from routes.auth import _json_error, librarian_required

inventory_bp = Blueprint("inventory", __name__)


@inventory_bp.get("/inventory")
@librarian_required
def inventory_page():
    return render_template("inventory_management.html", user=g.current_user)


@inventory_bp.get("/api/inventory/summary")
@librarian_required
def inventory_summary():
    conn = get_db()
    rows = conn.execute(
        """SELECT b.id, b.title, b.isbn, b.total_copies, b.available_copies,
                  (SELECT COUNT(*) FROM borrow_records br
                   WHERE br.book_id = b.id AND br.status IN ('borrowed', 'overdue')) AS checked_out,
                  (SELECT COALESCE(SUM(ia.quantity), 0) FROM inventory_adjustments ia
                   WHERE ia.book_id = b.id AND ia.adjustment_type = 'restock') AS lifetime_restocked,
                  (SELECT COALESCE(SUM(ia.quantity), 0) FROM inventory_adjustments ia
                   WHERE ia.book_id = b.id AND ia.adjustment_type = 'write_off') AS lifetime_written_off
           FROM books b ORDER BY LOWER(b.title), b.id;"""
    ).fetchall()
    totals = conn.execute(
        """SELECT COUNT(*) AS titles, COALESCE(SUM(total_copies), 0) AS copies,
                  COALESCE(SUM(available_copies), 0) AS available
           FROM books;"""
    ).fetchone()
    return jsonify({"summary": dict(totals), "books": [dict(row) for row in rows]}), 200


@inventory_bp.get("/api/inventory/adjustments")
@librarian_required
def inventory_adjustment_history():
    try:
        limit = int(request.args.get("limit", "100"))
    except ValueError:
        return _json_error(400, "Bad Request", "limit must be an integer.")
    if limit < 1 or limit > 200:
        return _json_error(400, "Bad Request", "limit must be between 1 and 200.")
    conn = get_db()
    rows = conn.execute(
        """SELECT ia.id, ia.book_id, b.title AS book_title, b.isbn,
                  ia.adjustment_type, ia.quantity, ia.previous_total, ia.new_total,
                  ia.reason, ia.created_at, u.full_name AS actor_name
           FROM inventory_adjustments ia
           JOIN books b ON b.id = ia.book_id
           LEFT JOIN users u ON u.id = ia.actor_user_id
           ORDER BY ia.id DESC LIMIT ?;""", (limit,)
    ).fetchall()
    return jsonify({"adjustments": [dict(row) for row in rows]}), 200


@inventory_bp.post("/api/inventory/adjustments")
@librarian_required
def create_inventory_adjustment():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _json_error(400, "Bad Request", "Request body must be a JSON object.")
    book_id, quantity = payload.get("book_id"), payload.get("quantity")
    kind, reason = payload.get("adjustment_type"), payload.get("reason")
    if isinstance(book_id, bool) or not isinstance(book_id, int) or book_id <= 0:
        return _json_error(400, "Bad Request", "book_id must be a positive integer.")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0 or quantity > 10000:
        return _json_error(400, "Bad Request", "quantity must be between 1 and 10000.")
    if kind not in ("restock", "write_off", "correction"):
        return _json_error(400, "Bad Request", "adjustment_type must be restock, write_off, or correction.")
    if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 500:
        return _json_error(400, "Bad Request", "A reason of 1 to 500 characters is required.")

    conn = get_db()
    try:
        conn.execute("BEGIN IMMEDIATE;")
        book = conn.execute(
            "SELECT id, total_copies, available_copies FROM books WHERE id = ?;", (book_id,)
        ).fetchone()
        if book is None:
            conn.rollback()
            return _json_error(404, "Not Found", "Book not found.")
        previous = int(book["total_copies"])
        if kind == "restock":
            updated_total = previous + quantity
            updated_available = int(book["available_copies"]) + quantity
        elif kind == "write_off":
            outstanding = conn.execute(
                "SELECT COUNT(*) AS amount FROM borrow_records WHERE book_id = ? AND status IN ('borrowed', 'overdue');",
                (book_id,),
            ).fetchone()["amount"]
            if previous - quantity < int(outstanding):
                conn.rollback()
                return _json_error(409, "Conflict", "Write-off would reduce stock below the number of copies currently checked out.")
            if quantity > int(book["available_copies"]):
                conn.rollback()
                return _json_error(409, "Conflict", "Only available copies can be written off.")
            updated_total = previous - quantity
            updated_available = int(book["available_copies"]) - quantity
        else:
            updated_total = quantity
            outstanding = conn.execute(
                "SELECT COUNT(*) AS amount FROM borrow_records WHERE book_id = ? AND status IN ('borrowed', 'overdue');",
                (book_id,),
            ).fetchone()["amount"]
            if updated_total < int(outstanding):
                conn.rollback()
                return _json_error(409, "Conflict", "Corrected total cannot be lower than copies currently checked out.")
            updated_available = updated_total - int(outstanding)

        conn.execute(
            "UPDATE books SET total_copies = ?, available_copies = ? WHERE id = ?;",
            (updated_total, updated_available, book_id),
        )
        cur = conn.execute(
            """INSERT INTO inventory_adjustments
               (book_id, actor_user_id, adjustment_type, quantity, previous_total, new_total, reason)
               VALUES (?, ?, ?, ?, ?, ?, ?);""",
            (book_id, g.current_user["id"], kind, quantity, previous, updated_total, reason.strip()),
        )
        row = conn.execute(
            """SELECT ia.*, b.title AS book_title, u.full_name AS actor_name
               FROM inventory_adjustments ia JOIN books b ON b.id = ia.book_id
               LEFT JOIN users u ON u.id = ia.actor_user_id WHERE ia.id = ?;""",
            (cur.lastrowid,),
        ).fetchone()
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return jsonify({"message": "Inventory adjusted.", "adjustment": dict(row)}), 201
