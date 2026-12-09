from __future__ import annotations

from app import create_app
from database.db import get_db
from models.user import create_user


def test_pending_reservations_include_fifo_queue_positions(tmp_path):
    db_file = tmp_path / "reservation_queue.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file), "SECRET_KEY": "test-secret"})
    with app.app_context():
        first = create_user("First Member", "first@example.com", password="Password1", role="Member")
        second = create_user("Second Member", "second@example.com", password="Password1", role="Member")
        with get_db() as conn:
            book_id = conn.execute(
                "INSERT INTO books (isbn,title,author,total_copies,available_copies) VALUES (?,?,?,?,?)",
                ("9780000000010", "Queue Book", "Author", 1, 0),
            ).lastrowid
            conn.execute(
                "INSERT INTO reservations (user_id,book_id,status) VALUES (?,?, 'pending')",
                (first["id"], book_id),
            )
            conn.execute(
                "INSERT INTO reservations (user_id,book_id,status) VALUES (?,?, 'pending')",
                (second["id"], book_id),
            )
            conn.commit()

        from models.reservation import list_reservations
        reservations = list_reservations(book_id=book_id)
        assert [item["queue_position"] for item in reservations] == [1, 2]


def test_ready_reservation_has_no_pending_queue_position(tmp_path):
    db_file = tmp_path / "reservation_ready_queue.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file), "SECRET_KEY": "test-secret"})
    with app.app_context():
        member = create_user("Member", "member@example.com", password="Password1", role="Member")
        with get_db() as conn:
            book_id = conn.execute(
                "INSERT INTO books (isbn,title,author,total_copies,available_copies) VALUES (?,?,?,?,?)",
                ("9780000000011", "Available Book", "Author", 1, 1),
            ).lastrowid
            conn.execute(
                "INSERT INTO reservations (user_id,book_id,status) VALUES (?,?, 'ready')",
                (member["id"], book_id),
            )
            conn.commit()
        from models.reservation import list_reservations
        assert list_reservations(book_id=book_id)[0]["queue_position"] is None
