from __future__ import annotations

from flask import Blueprint, g, jsonify, render_template, request

from database.db import get_db
from routes.auth import _json_error, librarian_required

fine_settlements_bp = Blueprint("fine_settlements", __name__)


@fine_settlements_bp.get("/fine-settlements")
@librarian_required
def fine_settlements_page():
    return render_template("fine_settlements.html", user=g.current_user)


@fine_settlements_bp.get("/api/fine-settlements/outstanding")
@librarian_required
def outstanding_fines():
    conn = get_db()
    rows = conn.execute(
        """SELECT f.id, f.user_id, f.borrow_record_id, f.amount, f.days_overdue,
                  f.assessed_at, f.notes, u.full_name AS member_name, u.email AS member_email,
                  b.title AS book_title, b.isbn
           FROM fines f JOIN users u ON u.id = f.user_id
           JOIN borrow_records br ON br.id = f.borrow_record_id
           JOIN books b ON b.id = br.book_id
           WHERE f.status = 'unpaid' ORDER BY f.assessed_at ASC, f.id ASC;"""
    ).fetchall()
    total = sum(float(row["amount"]) for row in rows)
    return jsonify({"fines": [dict(row) for row in rows], "count": len(rows), "outstanding_total": round(total, 2)}), 200


@fine_settlements_bp.get("/api/fine-settlements/history")
@librarian_required
def fine_settlement_history():
    try:
        limit = int(request.args.get("limit", "100"))
    except ValueError:
        return _json_error(400, "Bad Request", "limit must be an integer.")
    if limit < 1 or limit > 200:
        return _json_error(400, "Bad Request", "limit must be between 1 and 200.")
    conn = get_db()
    rows = conn.execute(
        """SELECT ft.id, ft.fine_id, ft.transaction_type, ft.amount, ft.payment_method,
                  ft.reference, ft.notes, ft.created_at, f.user_id,
                  u.full_name AS member_name, b.title AS book_title,
                  actor.full_name AS staff_name
           FROM fine_transactions ft JOIN fines f ON f.id = ft.fine_id
           JOIN users u ON u.id = f.user_id
           JOIN borrow_records br ON br.id = f.borrow_record_id
           JOIN books b ON b.id = br.book_id
           LEFT JOIN users actor ON actor.id = ft.actor_user_id
           ORDER BY ft.id DESC LIMIT ?;""", (limit,)
    ).fetchall()
    return jsonify({"transactions": [dict(row) for row in rows]}), 200


@fine_settlements_bp.post("/api/fine-settlements/<int:fine_id>")
@librarian_required
def settle_fine(fine_id: int):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _json_error(400, "Bad Request", "Request body must be a JSON object.")
    action = payload.get("action")
    method = payload.get("payment_method")
    reference = payload.get("reference")
    notes = payload.get("notes")
    if action not in ("payment", "waiver"):
        return _json_error(400, "Bad Request", "action must be payment or waiver.")
    if action == "payment" and method not in ("cash", "upi", "card", "online"):
        return _json_error(400, "Bad Request", "Choose cash, UPI, card, or online as the payment method.")
    if action == "waiver":
        method = None
    for value, name, maximum in ((reference, "reference", 120), (notes, "notes", 500)):
        if value is not None and (not isinstance(value, str) or len(value.strip()) > maximum):
            return _json_error(400, "Bad Request", f"{name} must be a string of at most {maximum} characters.")
    if action == "waiver" and (not isinstance(notes, str) or not notes.strip()):
        return _json_error(400, "Bad Request", "A reason is required when waiving a fine.")

    conn = get_db()
    try:
        conn.execute("BEGIN IMMEDIATE;")
        fine = conn.execute("SELECT id, amount, status FROM fines WHERE id = ?;", (fine_id,)).fetchone()
        if fine is None:
            conn.rollback()
            return _json_error(404, "Not Found", "Fine not found.")
        if fine["status"] != "unpaid":
            conn.rollback()
            return _json_error(409, "Conflict", "Only unpaid fines can be settled.")
        new_status = "paid" if action == "payment" else "waived"
        conn.execute(
            "UPDATE fines SET status = ?, notes = COALESCE(?, notes), resolved_at = CURRENT_TIMESTAMP WHERE id = ? AND status = 'unpaid';",
            (new_status, (notes or "").strip() or None, fine_id),
        )
        cur = conn.execute(
            """INSERT INTO fine_transactions
               (fine_id, actor_user_id, transaction_type, amount, payment_method, reference, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?);""",
            (fine_id, g.current_user["id"], action, float(fine["amount"]), method,
             (reference or "").strip() or None, (notes or "").strip() or None),
        )
        transaction = conn.execute(
            "SELECT * FROM fine_transactions WHERE id = ?;", (cur.lastrowid,)
        ).fetchone()
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return jsonify({"message": f"Fine {new_status}.", "transaction": dict(transaction)}), 201
