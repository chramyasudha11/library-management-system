from __future__ import annotations

from app import create_app
from database.db import get_db
from models.user import create_user


def test_notification_feed_supports_cursor_pagination_and_global_unread_count(tmp_path):
    db_file = tmp_path / "notification_pages.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file), "SECRET_KEY": "test-secret"})
    with app.app_context():
        member = create_user("Member", "member@example.com", password="Password1", role="Member")
        with get_db() as conn:
            for index in range(5):
                conn.execute(
                    "INSERT INTO notifications (user_id,title,message) VALUES (?,?,?)",
                    (member["id"], f"Notice {index}", "Message"),
                )
            conn.commit()

    client = app.test_client()
    assert client.post("/api/auth/login", json={"email": "member@example.com", "password": "Password1"}).status_code == 200
    first = client.get("/api/notifications?limit=2").get_json()
    assert len(first["notifications"]) == 2
    assert first["has_more"] is True
    assert first["unread_count"] == 5
    second = client.get(f"/api/notifications?limit=2&before_id={first['next_cursor']}").get_json()
    assert len(second["notifications"]) == 2
    assert second["notifications"][0]["id"] < first["notifications"][-1]["id"]


def test_notification_feed_rejects_invalid_pagination_parameters(tmp_path):
    db_file = tmp_path / "notification_invalid_pages.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file), "SECRET_KEY": "test-secret"})
    with app.app_context():
        create_user("Member", "member@example.com", password="Password1", role="Member")
    client = app.test_client()
    client.post("/api/auth/login", json={"email": "member@example.com", "password": "Password1"})
    assert client.get("/api/notifications?limit=0").status_code == 400
    assert client.get("/api/notifications?before_id=-1").status_code == 400
