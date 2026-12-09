from __future__ import annotations

import pytest

from app import create_app
from database.db import get_db
from models.reservation import expire_reservations
from models.user import create_user


@pytest.fixture()
def setup_app(tmp_path):
    db_file = tmp_path / "reservations.db"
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
        create_user("Member One", "m1@example.com", password="Password1", role="Member")
        create_user("Member Two", "m2@example.com", password="Password1", role="Member")
        conn = get_db()
        b1 = conn.execute(
            "INSERT INTO books (isbn, title, author, total_copies, available_copies) VALUES (?, ?, ?, ?, ?);",
            ("9780132350884", "Clean Code", "Robert C. Martin", 1, 0),
        ).lastrowid
        b2 = conn.execute(
            "INSERT INTO books (isbn, title, author, total_copies, available_copies) VALUES (?, ?, ?, ?, ?);",
            ("9780201633610", "Design Patterns", "Gamma", 2, 2),
        ).lastrowid
        conn.commit()
    return app.test_client(), app, b1, b2


def _login(client, email: str):
    resp = client.post("/api/auth/login", json={"email": email, "password": "Password1"})
    assert resp.status_code == 200


def test_reservation_lifecycle_and_rbac(setup_app):
    client, app, b1, b2 = setup_app

    # Member 1 reserves unavailable book -> pending
    _login(client, "m1@example.com")
    res1 = client.post("/api/reservations", json={"book_id": b1})
    assert res1.status_code == 201
    r1_id = res1.get_json()["reservation"]["id"]
    assert res1.get_json()["reservation"]["status"] == "pending"

    # Member can filter their own reservations by status.
    mine_pending = client.get("/api/reservations/my?status=pending")
    assert mine_pending.status_code == 200
    assert len(mine_pending.get_json()["reservations"]) == 1
    assert mine_pending.get_json()["reservations"][0]["id"] == res1.get_json()["reservation"]["id"]
    assert client.get("/api/reservations/my?status=invalid").status_code == 400

    # Duplicate reservation rejected with 409
    assert client.post("/api/reservations", json={"book_id": b1}).status_code == 409

    # Member 2 cannot cancel Member 1's reservation
    _login(client, "m2@example.com")
    assert client.post(f"/api/reservations/{r1_id}/cancel").status_code == 403

    # Member 2 reserves available book -> ready with expires_at
    res2 = client.post("/api/reservations", json={"book_id": b2})
    assert res2.status_code == 201
    r2_id = res2.get_json()["reservation"]["id"]
    assert res2.get_json()["reservation"]["status"] == "ready"
    assert res2.get_json()["reservation"]["expires_at"] is not None

    # Members cannot read the staff-only reservation queue.
    assert client.get("/api/reservations").status_code == 403

    # Staff reservation queue endpoint exposes the active requests.
    _login(client, "lib@example.com")
    queue = client.get("/api/reservations")
    assert queue.status_code == 200
    assert any(item["id"] == r2_id for item in queue.get_json()["reservations"])

    # Librarian fulfills Member 2's reservation
    _login(client, "lib@example.com")
    fulfill = client.post(f"/api/reservations/{r2_id}/fulfill")
    assert fulfill.status_code == 200
    assert fulfill.get_json()["reservation"]["status"] == "fulfilled"

    # Member 1 cancels their own reservation
    _login(client, "m1@example.com")
    cancel = client.post(f"/api/reservations/{r1_id}/cancel")
    assert cancel.status_code == 200
    assert cancel.get_json()["reservation"]["status"] == "cancelled"

    # Test expiration helper
    res3 = client.post("/api/reservations", json={"book_id": b2})
    assert res3.status_code == 201
    with app.app_context():
        expired = expire_reservations(as_of_date="2099-01-01")
        assert expired == 1
