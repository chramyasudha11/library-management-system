from __future__ import annotations

import pytest

from app import create_app
from database.db import get_db
from models.user import create_user


@pytest.fixture()
def setup_app(tmp_path):
    db_file = tmp_path / "promo.db"
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(db_file),
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
            "SECRET_KEY": "test-secret-key",
        }
    )
    with app.app_context():
        create_user("Librarian", "lib@example.com", password="Password1", role="Librarian")
        m1 = create_user("Member One", "m1@example.com", password="Password1", role="Member")
        m2 = create_user("Member Two", "m2@example.com", password="Password1", role="Member")
        conn = get_db()
        b1 = conn.execute(
            "INSERT INTO books (isbn, title, author, total_copies, available_copies) VALUES (?, ?, ?, ?, ?);",
            ("9780132350884", "Clean Code", "Robert C. Martin", 1, 0),
        ).lastrowid
        conn.commit()
    return app.test_client(), app, m1["id"], m2["id"], b1


def _login(client, email: str):
    resp = client.post("/api/auth/login", json={"email": email, "password": "Password1"})
    assert resp.status_code == 200


def test_reservation_fifo_promotion_and_notification(setup_app):
    client, app, _m1_id, _m2_id, b1 = setup_app

    _login(client, "m1@example.com")
    r1 = client.post("/api/reservations", json={"book_id": b1}).get_json()["reservation"]["id"]
    _login(client, "m2@example.com")
    r2 = client.post("/api/reservations", json={"book_id": b1}).get_json()["reservation"]["id"]

    # Member cannot trigger promotion
    assert client.post(f"/api/reservations/promote/{b1}").status_code == 403

    # No available copies -> nothing promoted
    _login(client, "lib@example.com")
    none_res = client.post(f"/api/reservations/promote/{b1}")
    assert none_res.status_code == 200
    assert none_res.get_json()["reservation"] is None

    # Make a copy available -> oldest pending (r1) is promoted & notified
    with app.app_context():
        conn = get_db()
        conn.execute("UPDATE books SET available_copies = 1 WHERE id = ?;", (b1,))
        conn.commit()

    promo = client.post(f"/api/reservations/promote/{b1}")
    assert promo.status_code == 200
    assert promo.get_json()["reservation"]["id"] == r1
    assert promo.get_json()["reservation"]["status"] == "ready"

    _login(client, "m1@example.com")
    notifs = client.get("/api/notifications").get_json()["notifications"]
    assert len(notifs) == 1
    assert notifs[0]["category"] == "reservation"

    # r2 remains pending
    _login(client, "m2@example.com")
    m2_res = client.get("/api/reservations/my").get_json()["reservations"]
    assert m2_res[0]["id"] == r2
    assert m2_res[0]["status"] == "pending"
