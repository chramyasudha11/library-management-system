from __future__ import annotations

from importlib import metadata
from pathlib import Path

from dotenv import load_dotenv
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
from werkzeug.security import check_password_hash, generate_password_hash


REQUIREMENTS_PATH = Path(__file__).resolve().parent.parent / "requirements.txt"


def test_requirements_file_lists_expected_dependencies():
    content = REQUIREMENTS_PATH.read_text(encoding="utf-8")
    packages = {
        line.split("==", 1)[0].strip()
        for line in content.splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    assert packages == {
        "Flask",
        "Flask-SQLAlchemy",
        "SQLAlchemy",
        "Werkzeug",
        "python-dotenv",
        "pytest",
    }


def test_installed_dependency_versions_match_requirements():
    for line in REQUIREMENTS_PATH.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        name, expected_version = stripped.split("==", 1)
        assert metadata.version(name) == expected_version


def test_password_hashing_and_verification():
    password_hash = generate_password_hash("LibraryPass123!")
    assert password_hash != "LibraryPass123!"
    assert check_password_hash(password_hash, "LibraryPass123!") is True
    assert check_password_hash(password_hash, "WrongPass") is False


def test_dotenv_loads_env_file(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("LMS_TEST_ENV_VAR=configured\n", encoding="utf-8")
    monkeypatch.delenv("LMS_TEST_ENV_VAR", raising=False)

    loaded = load_dotenv(dotenv_path=env_file)
    assert loaded is True
    import os

    assert os.environ.get("LMS_TEST_ENV_VAR") == "configured"


def test_sqlalchemy_sqlite_integration_works():
    from app import create_app

    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        }
    )
    db = SQLAlchemy(app)
    with app.app_context():
        result = db.session.execute(text("SELECT 1")).scalar_one()
        assert result == 1
