from __future__ import annotations

import csv
import io
import math
from datetime import date

from flask import Blueprint, g, jsonify, make_response, render_template, request

from database.db import get_db
from routes.auth import _json_error, member_required

reading_history_bp = Blueprint("reading_history", __name__)


def _filters():
    status = (request.args.get("status") or "").strip().lower()
    query = (request.args.get("q") or "").strip()
    start_date, end_date = (request.args.get("from") or "").strip(), (request.args.get("to") or "").strip()
    if status and status not in {"borrowed", "overdue", "returned"}:
        raise ValueError("status must be borrowed, overdue, or returned.")
    for value, name in ((start_date, "from"), (end_date, "to")):
        if value:
            try:
                date.fromisoformat(value)
            except ValueError as exc:
                raise ValueError(f"{name} must be a valid YYYY-MM-DD date.") from exc
    if start_date and end_date and start_date > end_date:
        raise ValueError("from date must not be later than to date.")
    if len(query) > 120:
        raise ValueError("Search text must not exceed 120 characters.")
    return status, query, start_date, end_date


def _history_rows(conn, user_id, status, query, start_date, end_date):
    clauses, params = ["br.user_id = ?"], [user_id]
    if status:
        clauses.append("br.status = ?")
        params.append(status)
    if query:
        clauses.append("(b.title LIKE ? OR b.author LIKE ? OR b.isbn LIKE ?)")
        params.extend([f"%{query}%"] * 3)
    if start_date:
        clauses.append("date(br.borrowed_at) >= date(?)")
        params.append(start_date)
    if end_date:
        clauses.append("date(br.borrowed_at) <= date(?)")
        params.append(end_date)
    where = " AND ".join(clauses)
    rows = conn.execute(
        f"""SELECT br.id, b.title AS book_title, b.author, b.isbn, br.borrowed_at,
                   br.due_date, br.returned_at, br.status,
                   CASE WHEN br.returned_at IS NULL AND date(br.due_date) < date('now')
                        THEN CAST(julianday(date('now')) - julianday(date(br.due_date)) AS INTEGER)
                        ELSE 0 END AS days_overdue
            FROM borrow_records br JOIN books b ON b.id = br.book_id
            WHERE {where} ORDER BY br.id DESC;""", params
    ).fetchall()
    return [dict(row) for row in rows]


@reading_history_bp.get("/member/reading-history")
@member_required
def reading_history_page():
    return render_template("reading_history.html", user=g.current_user)


@reading_history_bp.get("/api/member/reading-history")
@member_required
def reading_history_data():
    try:
        status, query, start_date, end_date = _filters()
        page = int(request.args.get("page", "1"))
        per_page = int(request.args.get("per_page", "10"))
        if page < 1 or per_page < 1 or per_page > 100:
            raise ValueError("page must be positive and per_page must be between 1 and 100.")
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))
    conn = get_db()
    rows = _history_rows(conn, g.current_user["id"], status, query, start_date, end_date)
    summary = conn.execute(
        """SELECT COUNT(*) AS total,
                  SUM(CASE WHEN status IN ('borrowed', 'overdue') THEN 1 ELSE 0 END) AS active,
                  SUM(CASE WHEN status = 'overdue' THEN 1 ELSE 0 END) AS overdue,
                  SUM(CASE WHEN status = 'returned' THEN 1 ELSE 0 END) AS returned
           FROM borrow_records WHERE user_id = ?;""", (g.current_user["id"],)
    ).fetchone()
    total = len(rows)
    pages = max(1, math.ceil(total / per_page))
    start = (page - 1) * per_page
    return jsonify({
        "summary": {key: int(summary[key] or 0) for key in ("total", "active", "overdue", "returned")},
        "records": rows[start:start + per_page], "total": total,
        "page": page, "per_page": per_page, "pages": pages,
    }), 200


@reading_history_bp.get("/api/member/reading-history/export")
@member_required
def export_reading_history():
    try:
        status, query, start_date, end_date = _filters()
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))
    conn = get_db()
    rows = _history_rows(conn, g.current_user["id"], status, query, start_date, end_date)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Book", "Author", "ISBN", "Borrowed At", "Due Date", "Returned At", "Status", "Days Overdue"])
    for row in rows:
        writer.writerow([row["book_title"], row["author"], row["isbn"], row["borrowed_at"], row["due_date"], row["returned_at"] or "", row["status"], row["days_overdue"]])
    response = make_response(output.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = "attachment; filename=reading-history.csv"
    return response
