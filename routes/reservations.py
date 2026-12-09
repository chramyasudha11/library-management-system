from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from models.reservation import (
    DuplicateReservationError,
    ReservationError,
    VALID_RESERVATION_STATUSES,
    cancel_reservation,
    create_reservation,
    expire_reservations,
    fulfill_reservation,
    list_reservations,
    promote_next_reservation_for_book,
)
from routes.auth import _json_error, login_required, role_required


reservations_bp = Blueprint("reservations", __name__, url_prefix="/api/reservations")


@reservations_bp.post("")
@login_required
def create_reservation_endpoint():
    """Create a reservation for the authenticated user (or specified user for staff)."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _json_error(400, "Bad Request", "Request body must be a JSON object.")

    book_id = payload.get("book_id")
    if isinstance(book_id, bool) or not isinstance(book_id, int) or book_id <= 0:
        return _json_error(400, "Bad Request", "book_id must be a positive integer.")

    is_staff = g.current_user["role"] in ("Admin", "Librarian")
    target_user_id = g.current_user["id"]
    if "user_id" in payload and payload["user_id"] is not None:
        if not is_staff and payload["user_id"] != g.current_user["id"]:
            return _json_error(403, "Forbidden", "Cannot create reservations for another user.")
        if isinstance(payload["user_id"], bool) or not isinstance(payload["user_id"], int) or payload["user_id"] <= 0:
            return _json_error(400, "Bad Request", "user_id must be a positive integer.")
        target_user_id = payload["user_id"]

    try:
        reservation = create_reservation(target_user_id, book_id)
    except DuplicateReservationError as exc:
        return _json_error(409, "Conflict", str(exc))
    except ReservationError as exc:
        status_code = 404 if "not found" in str(exc).lower() else 400
        return _json_error(status_code, "Reservation Error", str(exc))
    except ValueError as exc:
        return _json_error(400, "Bad Request", str(exc))

    return jsonify({"message": "Reservation created.", "reservation": reservation}), 201


@reservations_bp.get("/my")
@login_required
def my_reservations_endpoint():
    """List the authenticated user's reservations."""
    expire_reservations()
    status = (request.args.get("status") or "").strip() or None
    if status is not None and status not in VALID_RESERVATION_STATUSES:
        return _json_error(400, "Bad Request", "Invalid reservation status filter.")
    items = list_reservations(user_id=g.current_user["id"], status=status)
    return jsonify({"reservations": items}), 200


@reservations_bp.get("")
@role_required("Admin", "Librarian")
def all_reservations_endpoint():
    """List all reservations (Admin or Librarian only)."""
    expire_reservations()
    status = (request.args.get("status") or "").strip() or None
    if status is not None and status not in VALID_RESERVATION_STATUSES:
        return _json_error(400, "Bad Request", "Invalid reservation status filter.")
    items = list_reservations(status=status)
    return jsonify({"reservations": items}), 200


@reservations_bp.post("/<int:reservation_id>/cancel")
@login_required
def cancel_reservation_endpoint(reservation_id: int):
    """Cancel a reservation (owner or Admin/Librarian)."""
    is_staff = g.current_user["role"] in ("Admin", "Librarian")
    try:
        updated = cancel_reservation(
            reservation_id,
            actor_user_id=g.current_user["id"],
            is_staff=is_staff,
        )
    except PermissionError as exc:
        return _json_error(403, "Forbidden", str(exc))
    except ReservationError as exc:
        status_code = 404 if "not found" in str(exc).lower() else 409
        return _json_error(status_code, "Reservation Error", str(exc))
    return jsonify({"message": "Reservation cancelled.", "reservation": updated}), 200


@reservations_bp.post("/<int:reservation_id>/fulfill")
@role_required("Admin", "Librarian")
def fulfill_reservation_endpoint(reservation_id: int):
    """Mark a reservation as fulfilled (Admin or Librarian only)."""
    try:
        updated = fulfill_reservation(reservation_id)
    except ReservationError as exc:
        status_code = 404 if "not found" in str(exc).lower() else 409
        return _json_error(status_code, "Reservation Error", str(exc))
    return jsonify({"message": "Reservation fulfilled.", "reservation": updated}), 200


@reservations_bp.post("/promote/<int:book_id>")
@role_required("Admin", "Librarian")
def promote_reservation_endpoint(book_id: int):
    """Promote the next pending reservation for a book with available copies."""
    try:
        promoted = promote_next_reservation_for_book(book_id)
    except ReservationError as exc:
        return _json_error(404, "Not Found", str(exc))
    if promoted is None:
        return jsonify({"message": "No pending reservation promoted.", "reservation": None}), 200
    return jsonify({"message": "Reservation promoted to ready.", "reservation": promoted}), 200
