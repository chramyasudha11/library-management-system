from __future__ import annotations

import pytest

from app import create_app
from database.db import get_db
from models.user import create_user


@pytest.fixture()
def inventory_env(tmp_path):
    db_file = tmp_path / "inventory.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file)})
    with app.app_context():
        create_user("Inventory Admin", "admin@example.com", password="AdminPass123!", role="Admin")
        create_user("Inventory Member", "member@example.com", password="MemberPass123!", role="Member")
        conn = get_db()
        cur = conn.execute("INSERT INTO books (isbn, title, author, total_copies, available_copies) VALUES (?, ?, ?, ?, ?)",
                           ("9780132350884", "Clean Code", "Robert Martin", 5, 5))
        conn.commit()
        book_id = cur.lastrowid
    return app, app.test_client(), book_id


def login(client, email="admin@example.com", password="AdminPass123!"):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_inventory_restock_writeoff_and_history(inventory_env):
    app, client, book_id = inventory_env
    login(client)
    added = client.post("/api/inventory/adjustments", json={"book_id": book_id, "adjustment_type": "restock", "quantity": 3, "reason": "Purchase order PO-42"})
    assert added.status_code == 201
    assert added.get_json()["adjustment"]["new_total"] == 8
    removed = client.post("/api/inventory/adjustments", json={"book_id": book_id, "adjustment_type": "write_off", "quantity": 2, "reason": "Damaged copies"})
    assert removed.status_code == 201
    with app.app_context():
        book = get_db().execute("SELECT total_copies, available_copies FROM books WHERE id = ?", (book_id,)).fetchone()
        assert (book["total_copies"], book["available_copies"]) == (6, 6)
    history = client.get("/api/inventory/adjustments")
    assert len(history.get_json()["adjustments"]) == 2


def test_inventory_prevents_writeoff_of_checked_out_stock(inventory_env):
    app, client, book_id = inventory_env
    with app.app_context():
        member = get_db().execute("SELECT id FROM users WHERE email = 'member@example.com'").fetchone()
        get_db().execute("INSERT INTO borrow_records (user_id, book_id, due_date, status) VALUES (?, ?, '2099-01-01', 'borrowed')", (member["id"], book_id))
        get_db().execute("UPDATE books SET total_copies = 5, available_copies = 4 WHERE id = ?", (book_id,))
        get_db().commit()
    login(client)
    denied = client.post("/api/inventory/adjustments", json={"book_id": book_id, "adjustment_type": "write_off", "quantity": 5, "reason": "Invalid removal"})
    assert denied.status_code == 409
    assert client.get("/api/inventory/summary").get_json()["books"][0]["total_copies"] == 5


def test_inventory_access_is_restricted_to_staff(inventory_env):
    _, client, _ = inventory_env
    login(client, "member@example.com", "MemberPass123!")
    assert client.get("/inventory").status_code == 403
    assert client.get("/api/inventory/summary").status_code == 403
