from __future__ import annotations

from app import create_app
from models.user import create_user


def test_member_dashboard_exposes_notification_read_controls(tmp_path):
    db_file = tmp_path / "member_notifications_ui.db"
    app = create_app({"TESTING": True, "DATABASE_PATH": str(db_file), "SECRET_KEY": "test-secret"})
    with app.app_context():
        create_user("Member", "member@example.com", password="Password1", role="Member")
    client = app.test_client()
    assert client.post("/api/auth/login", json={"email": "member@example.com", "password": "Password1"}).status_code == 200
    response = client.get("/member")
    assert response.status_code == 200
    assert b"member-unread-count" in response.data
    assert b"mark-all-read-btn" in response.data


def test_member_notification_script_calls_single_read_endpoint():
    from pathlib import Path

    script = Path("static/js/member.js").read_text(encoding="utf-8")
    assert "/api/notifications/" in script
    assert "mark-read-btn" in script
    assert "member-unread-count" in script
