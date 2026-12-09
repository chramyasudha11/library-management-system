
from __future__ import annotations

import csv
from datetime import datetime, timezone
import io

from flask import Blueprint, Response, jsonify, request

from database.db import get_db
from routes.auth import _json_error, role_required


reports_bp = Blueprint("reports", __name__, url_prefix="/api/reports")


@reports_bp.get("/summary")
@role_required("Admin", "Librarian")
def summary_report():
    """Return catalog, category, and circulation summary analytics."""
    conn = get_db()

    catalog = conn.execute(
        """
        SELECT
            COUNT(*) AS total_titles,
            COALESCE(SUM(total_copies), 0) AS total_copies,
            COALESCE(SUM(available_copies), 0) AS available_copies
        FROM books;
        """
    ).fetchone()

    circulation = conn.execute(
        """
        SELECT
            COUNT(*) AS total_borrows,
            SUM(CASE WHEN status = 'borrowed' THEN 1 ELSE 0 END) AS active_borrows,
            SUM(CASE WHEN status = 'overdue' THEN 1 ELSE 0 END) AS overdue_borrows,
            SUM(CASE WHEN status = 'returned' THEN 1 ELSE 0 END) AS returned_borrows
        FROM borrow_records;
        """
    ).fetchone()

    categories = conn.execute(
        """
        SELECT
            COALESCE(NULLIF(TRIM(c.name), ''), 'Uncategorized') AS category,
            COUNT(*) AS book_count
        FROM books b
        LEFT JOIN categories c ON c.id = b.category_id
        GROUP BY COALESCE(NULLIF(TRIM(c.name), ''), 'Uncategorized')
        ORDER BY book_count DESC, category ASC;
        """
    ).fetchall()

    return jsonify(
        {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "catalog": {
                "total_titles": int(catalog["total_titles"]),
                "total_copies": int(catalog["total_copies"]),
                "available_copies": int(catalog["available_copies"]),
            },
            "circulation": {
                "total_borrows": int(circulation["total_borrows"]),
                "active_borrows": int(circulation["active_borrows"] or 0),
                "overdue_borrows": int(circulation["overdue_borrows"] or 0),
                "returned_borrows": int(circulation["returned_borrows"] or 0),
            },
            "categories": [dict(row) for row in categories],
        }
    ), 200


@reports_bp.get("/popular-books")
@role_required("Admin", "Librarian")
def popular_books_report():
    """Return most frequently borrowed books."""
    raw_limit = (request.args.get("limit") or "10").strip()

    try:
        limit = int(raw_limit)
    except ValueError:
        return _json_error(400, "Bad Request", "limit must be an integer.")

    if limit < 1 or limit > 100:
        return _json_error(
            400, "Bad Request", "limit must be between 1 and 100."
        )

    conn = get_db()

    rows = conn.execute(
        """
        SELECT
            b.id,
            b.title,
            b.author,
            c.name AS category,
            COUNT(br.id) AS borrow_count
        FROM books b
        LEFT JOIN categories c ON c.id = b.category_id
        LEFT JOIN borrow_records br ON br.book_id = b.id
        GROUP BY b.id
        ORDER BY borrow_count DESC, LOWER(b.title) ASC
        LIMIT ?;
        """,
        (limit,),
    ).fetchall()

    return jsonify({"popular_books": [dict(row) for row in rows]}), 200


@reports_bp.get("/overdue")
@role_required("Admin", "Librarian")
def overdue_report():
    """Return overdue borrow records as JSON or CSV."""
    export_format = (
        request.args.get("format") or "json"
    ).strip().lower()

    if export_format not in ("json", "csv"):
        return _json_error(
            400, "Bad Request", "format must be 'json' or 'csv'."
        )

    today_iso = datetime.now(timezone.utc).date().isoformat()
    conn = get_db()

    rows = conn.execute(
        """
        SELECT
            br.id AS record_id,
            u.full_name AS member_name,
            u.email AS member_email,
            b.title AS book_title,
            b.author AS book_author,
            br.borrowed_at,
            br.due_date,
            br.status
        FROM borrow_records br
        JOIN users u ON u.id = br.user_id
        JOIN books b ON b.id = br.book_id
        WHERE br.status = 'overdue'
           OR (br.status = 'borrowed' AND br.due_date < ?)
        ORDER BY br.due_date ASC;
        """,
        (today_iso,),
    ).fetchall()

    records = [dict(row) for row in rows]

    if export_format == "csv":
        output = io.StringIO()
        fieldnames = [
            "record_id",
            "member_name",
            "member_email",
            "book_title",
            "book_author",
            "borrowed_at",
            "due_date",
            "status",
        ]

        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)

        return Response(
            output.getvalue(),
            status=200,
            mimetype="text/csv",
            headers={
                "Content-Disposition": "attachment; filename=overdue_report.csv"
            },
        )

    return jsonify(
        {"overdue_records": records, "total": len(records)}
    ), 200


@reports_bp.get("/member-activity")
@role_required("Admin", "Librarian")
def member_activity_report():
    """Return per-member borrowing and unpaid-fine activity as JSON or CSV."""
    export_format = (
        request.args.get("format") or "json"
    ).strip().lower()

    if export_format not in ("json", "csv"):
        return _json_error(
            400, "Bad Request", "format must be 'json' or 'csv'."
        )

    conn = get_db()

    rows = conn.execute(
        """
        SELECT
            u.id AS user_id,
            u.full_name,
            u.email,
            COUNT(br.id) AS total_borrows,
            COALESCE(
                SUM(CASE WHEN br.status = 'borrowed' THEN 1 ELSE 0 END),
                0
            ) AS active_borrows,
            COALESCE(
                SUM(CASE WHEN br.status = 'overdue' THEN 1 ELSE 0 END),
                0
            ) AS overdue_borrows,
            COALESCE(
                (
                    SELECT SUM(f.amount)
                    FROM fines f
                    WHERE f.user_id = u.id
                      AND f.status = 'unpaid'
                ),
                0.0
            ) AS unpaid_fines
        FROM users u
        LEFT JOIN borrow_records br ON br.user_id = u.id
        WHERE u.role = 'Member'
        GROUP BY u.id
        ORDER BY total_borrows DESC, LOWER(u.full_name) ASC;
        """
    ).fetchall()

    members = [dict(row) for row in rows]

    if export_format == "csv":
        output = io.StringIO()

        fieldnames = [
            "user_id",
            "full_name",
            "email",
            "total_borrows",
            "active_borrows",
            "overdue_borrows",
            "unpaid_fines",
        ]

        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(members)

        return Response(
            output.getvalue(),
            status=200,
            mimetype="text/csv",
            headers={
                "Content-Disposition": "attachment; filename=member_activity.csv"
            },
        )

    return jsonify(
        {"members": members, "total": len(members)}
    ), 200


@reports_bp.get("/fines")
@role_required("Admin", "Librarian")
def fines_revenue_report():
    """Return fine collection summary and itemized records as JSON or CSV."""
    export_format = (
        request.args.get("format") or "json"
    ).strip().lower()

    if export_format not in ("json", "csv"):
        return _json_error(
            400, "Bad Request", "format must be 'json' or 'csv'."
        )

    status_filter = (
        request.args.get("status") or ""
    ).strip().lower() or None

    if status_filter is not None and status_filter not in (
        "unpaid", "paid", "waived"
    ):
        return _json_error(
            400,
            "Bad Request",
            "status must be 'unpaid', 'paid', or 'waived'.",
        )

    conn = get_db()

    summary_row = conn.execute(
        """
        SELECT
            COUNT(*) AS total_fines,
            COALESCE(
                SUM(CASE WHEN status = 'paid' THEN amount ELSE 0 END),
                0.0
            ) AS collected_amount,
            COALESCE(
                SUM(CASE WHEN status = 'unpaid' THEN amount ELSE 0 END),
                0.0
            ) AS outstanding_amount,
            COALESCE(
                SUM(CASE WHEN status = 'waived' THEN amount ELSE 0 END),
                0.0
            ) AS waived_amount
        FROM fines;
        """
    ).fetchone()

    where_sql = " WHERE f.status = ?" if status_filter else ""
    params = [status_filter] if status_filter else []

    rows = conn.execute(
        f"""
        SELECT
            f.id AS fine_id,
            u.full_name AS member_name,
            u.email AS member_email,
            b.title AS book_title,
            f.days_overdue,
            f.amount,
            f.status,
            f.assessed_at,
            f.resolved_at
        FROM fines f
        JOIN users u ON u.id = f.user_id
        JOIN borrow_records br ON br.id = f.borrow_record_id
        JOIN books b ON b.id = br.book_id
        {where_sql}
        ORDER BY f.id DESC;
        """,
        params,
    ).fetchall()

    records = [dict(row) for row in rows]

    if export_format == "csv":
        output = io.StringIO()

        fieldnames = [
            "fine_id",
            "member_name",
            "member_email",
            "book_title",
            "days_overdue",
            "amount",
            "status",
            "assessed_at",
            "resolved_at",
        ]

        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)

        return Response(
            output.getvalue(),
            status=200,
            mimetype="text/csv",
            headers={
                "Content-Disposition": "attachment; filename=fines_report.csv"
            },
        )

    return jsonify(
        {
            "summary": {
                "total_fines": int(summary_row["total_fines"]),
                "collected_amount": round(
                    float(summary_row["collected_amount"]), 2
                ),
                "outstanding_amount": round(
                    float(summary_row["outstanding_amount"]), 2
                ),
                "waived_amount": round(
                    float(summary_row["waived_amount"]), 2
                ),
            },
            "fines": records,
        }
    ), 200
