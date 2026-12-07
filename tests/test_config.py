from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from app import create_app
from config import (
    DEFAULT_DB_PATH,
    DevelopmentConfig,
    ProductionConfig,
    TestingConfig,
    get_config,
    parse_bool_flag,
    parse_samesite,
    resolve_database_path,
)


def test_development_config_defaults(monkeypatch):
    monkeypatch.delenv("FLASK_ENV", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("FLASK_DEBUG", raising=False)
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.delenv("SQLALCHEMY_DATABASE_URI", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    cfg = get_config()
    assert isinstance(cfg, DevelopmentConfig)
    assert cfg.DEBUG is True
    assert cfg.TESTING is False
    assert isinstance(cfg.SECRET_KEY, str) and len(cfg.SECRET_KEY) >= 32
    assert cfg.DATABASE_PATH == str(DEFAULT_DB_PATH)
    assert cfg.SQLALCHEMY_DATABASE_URI == f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"
    assert cfg.SESSION_COOKIE_HTTPONLY is True
    assert cfg.SESSION_COOKIE_SAMESITE == "Lax"
    assert cfg.SESSION_COOKIE_SECURE is False
    assert cfg.PERMANENT_SESSION_LIFETIME == timedelta(minutes=60)


def test_environment_overrides_apply(monkeypatch, tmp_path):
    custom_db = tmp_path / "custom" / "app.db"
    monkeypatch.setenv("FLASK_ENV", "development")
    monkeypatch.setenv("SECRET_KEY", "env-test-secret-value")
    monkeypatch.setenv("FLASK_DEBUG", "false")
    monkeypatch.setenv("FLASK_HOST", "0.0.0.0")
    monkeypatch.setenv("FLASK_PORT", "8000")
    monkeypatch.setenv("DATABASE_PATH", str(custom_db))
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "true")
    monkeypatch.setenv("SESSION_COOKIE_SAMESITE", "strict")
    monkeypatch.setenv("SESSION_LIFETIME_MINUTES", "30")

    app = create_app()
    assert app.config["SECRET_KEY"] == "env-test-secret-value"
    assert app.config["DEBUG"] is False
    assert app.config["FLASK_HOST"] == "0.0.0.0"
    assert app.config["FLASK_PORT"] == 8000
    assert app.config["DATABASE_PATH"] == str(custom_db)
    assert app.config["SQLALCHEMY_DATABASE_URI"] == f"sqlite:///{custom_db.as_posix()}"
    assert app.config["SESSION_COOKIE_SECURE"] is True
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Strict"
    assert app.config["PERMANENT_SESSION_LIFETIME"] == timedelta(minutes=30)
    assert custom_db.parent.is_dir()


def test_production_requires_secret_key(monkeypatch):
    monkeypatch.setenv("FLASK_ENV", "production")
    monkeypatch.delenv("SECRET_KEY", raising=False)

    with pytest.raises(ValueError, match="SECRET_KEY"):
        create_app()


def test_production_with_secret_key_sets_secure_defaults(monkeypatch):
    monkeypatch.setenv("FLASK_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "prod-secret-from-env")
    monkeypatch.delenv("FLASK_DEBUG", raising=False)
    monkeypatch.delenv("SESSION_COOKIE_SECURE", raising=False)

    app = create_app()
    assert app.config["ENV_NAME"] == "production"
    assert app.config["DEBUG"] is False
    assert app.config["SESSION_COOKIE_SECURE"] is True
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True


def test_testing_config_selected_for_test_app(monkeypatch):
    monkeypatch.delenv("FLASK_ENV", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)

    app = create_app({"TESTING": True})
    assert app.config["ENV_NAME"] == "testing"
    assert app.config["TESTING"] is True
    assert app.config["DEBUG"] is False


def test_invalid_config_values_raise_clear_errors(monkeypatch):
    with pytest.raises(ValueError):
        parse_bool_flag("maybe")
    with pytest.raises(ValueError):
        parse_samesite("invalid")
    with pytest.raises(ValueError):
        get_config("staging")

    resolved = resolve_database_path("instance/custom.db")
    assert isinstance(resolved, Path)
    assert resolved.is_absolute()
