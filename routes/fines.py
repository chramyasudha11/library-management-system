from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from models.fine import (
    DEFAULT_FINE_RATE_PER_DAY,
    FineError,
    VALID_FINE_STATUSES,
    assess_overdue_fines,
    list_fines,
    pay_fine,
    waive_fine,
)
from routes.auth import _json_error, login_required, role_required


fines_bp = Blueprint("fines", __name__, url_prefix="/api/fines")


@fines_bp.get("")
@role_required("Admin", "Librarian")
def list_all_fines():
    """List all fines (Admin or Librarian only)."""
    status = (request.args.get("status") or "").strip() or None
    if status is not None and status not in VALID_FINE_STATUSES:
        return _json_error(400, "Bad Request", "Invalid fine status filter.")

    user_id_raw = (request.args.get("user_id") or "").strip()
    user_id: int | None = None
    if user_id_raw:
        try:
            user_id = int(user_id_raw)
        except ValueError:
            return _json_error(400, "Bad Request", "user_id must be an integer.")

    fines = list_fines(user_id=user_id, status=status)
    return jsonify({"fines": fines}), 200


@fines_bp.get("/my")
@login_required
def list_my_fines():
    """Return the authenticated user's fines and total unpaid balance."""
    fines = list_fines(user_id=g.current_user["id"])
    totals = {
        status: round(sum(float(item["amount"]) for item in fines if item["status"] == status), 2)
        for status in ("unpaid", "paid", "waived")
    }
    counts = {
        status: sum(1 for item in fines if item["status"] == status)
        for status in ("unpaid", "paid", "waived")
    }
    return jsonify({
        "fines": fines,
        "unpaid_total": totals["unpaid"],
        "summary": {"amounts": totals, "counts": counts},
    }), 200


@fines_bp.post("/assess")
@role_required("Admin", "Librarian")
def assess_fines_endpoint():
    """Assess or refresh overdue fines across borrow records."""
    payload = request.get_json(silent=True) or {}
    as_of_date = payload.get("as_of_date") if isinstance(payload, dict) else None
    rate = float(current_app.config.get("FINE_RATE_PER_DAY", DEFAULT_FINE_RATE_PER_DAY))
    try:
        updated = assess_overdue_fines(as_of_date=as_of_date, rate_per_day=rate)
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))
    return jsonify({"assessed_count": len(updated), "fines": updated}), 200


@fines_bp.post("/<int:fine_id>/pay")
@role_required("Admin", "Librarian")
def pay_fine_endpoint(fine_id: int):
    """Mark an unpaid fine as paid."""
    payload = request.get_json(silent=True) or {}
    notes = payload.get("notes") if isinstance(payload, dict) else None
    try:
        fine = pay_fine(fine_id, notes=notes)
    except FineError as exc:
        status_code = 404 if "not found" in str(exc).lower() else 409
        return _json_error(status_code, "Fine Error", str(exc))
    return jsonify({"message": "Fine marked as paid.", "fine": fine}), 200


@fines_bp.post("/<int:fine_id>/waive")
@role_required("Admin", "Librarian")
def waive_fine_endpoint(fine_id: int):
    """Waive an unpaid fine."""
    payload = request.get_json(silent=True) or {}
    notes = payload.get("notes") if isinstance(payload, dict) else None
    try:
        fine = waive_fine(fine_id, notes=notes)
    except FineError as exc:
        status_code = 404 if "not found" in str(exc).lower() else 409
        return _json_error(status_code, "Fine Error", str(exc))
    return jsonify({"message": "Fine waived.", "fine": fine}), 200


@fines_bp.get("/my/statement")
@login_required
def my_fine_statement():
    """Return a status-grouped fine statement for the authenticated user."""
    fines = list_fines(user_id=g.current_user["id"])
    totals = {
        status: {
            "count": sum(1 for fine in fines if fine["status"] == status),
            "amount": round(sum(float(fine["amount"]) for fine in fines if fine["status"] == status), 2),
        }
        for status in ("unpaid", "paid", "waived")
    }
    return jsonify({
        "currency": current_app.config.get("CURRENCY", "INR"),
        "fine_count": len(fines),
        "totals": totals,
        "outstanding_amount": totals["unpaid"]["amount"],
        "recent_fines": fines[:10],
    }), 200
