from __future__ import annotations

from pathlib import Path

import pytest

from app import create_app
from models.user import create_user


@pytest.fixture()
def setup_app(tmp_path):
    db_file = tmp_path / "backup_test.db"
    backup_dir = tmp_path / "backups"
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(db_file),
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
            "SECRET_KEY": "test-secret-key",
            "BACKUP_DIR": str(backup_dir),
        }
    )
    with app.app_context():
        create_user("Admin", "admin@example.com", password="Password1", role="Admin")
        create_user("Member", "mem@example.com", password="Password1", role="Member")
    return app.test_client(), backup_dir


def _login(client, email: str):
    resp = client.post("/api/auth/login", json={"email": email, "password": "Password1"})
    assert resp.status_code == 200


def test_admin_backup_and_integrity_endpoints(setup_app):
    client, _backup_dir = setup_app

    _login(client, "mem@example.com")
    assert client.post("/api/admin/backup").status_code == 403
    assert client.get("/api/admin/db-integrity").status_code == 403

    _login(client, "admin@example.com")
    integrity = client.get("/api/admin/db-integrity")
    assert integrity.status_code == 200
    assert integrity.get_json()["ok"] is True

    backup = client.post("/api/admin/backup")
    assert backup.status_code == 201
    meta = backup.get_json()["backup"]
    assert Path(meta["backup_path"]).exists()
    assert meta["size_bytes"] > 0
