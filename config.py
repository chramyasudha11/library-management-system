from __future__ import annotations

from datetime import timedelta
import os
from pathlib import Path
import secrets
from typing import Any, Mapping


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_INSTANCE_DIR = BASE_DIR / "instance"
DEFAULT_DB_PATH = DEFAULT_INSTANCE_DIR / "library.db"
VALID_SAMESITE_VALUES = {"Lax", "Strict", "None"}


def parse_bool_flag(raw_value: str | None, default: bool = False) -> bool:
    """Parse a boolean flag safely from an environment variable string."""
    if raw_value is None or raw_value.strip() == "":
        return default
    normalized = raw_value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"Invalid boolean configuration value: {raw_value!r}")


def parse_debug_flag(raw_debug: str | None, default: bool = False) -> bool:
    """Parse FLASK_DEBUG safely from an environment string."""
    if not raw_debug:
        return default
    return raw_debug.strip().lower() in {"1", "true", "yes", "on"}


def parse_port(raw_port: str | None, default: int = 5000) -> int:
    """Validate and parse a TCP port from configuration."""
    if raw_port is None or raw_port.strip() == "":
        return default
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise ValueError(f"Invalid FLASK_PORT value: {raw_port!r}") from exc
    if not 1 <= port <= 65535:
        raise ValueError(f"FLASK_PORT must be between 1 and 65535, got {port}")
    return port


def parse_positive_int(raw_value: str | None, name: str, default: int) -> int:
    """Parse a positive integer configuration value."""
    if raw_value is None or raw_value.strip() == "":
        return default
    try:
        value = int(raw_value)
    except ValueError as exc:
        raise ValueError(f"Invalid {name} value: {raw_value!r}") from exc
    if value < 1:
        raise ValueError(f"{name} must be at least 1, got {value}")
    return value


def parse_samesite(raw_value: str | None, default: str = "Lax") -> str:
    """Validate SESSION_COOKIE_SAMESITE value."""
    if raw_value is None or raw_value.strip() == "":
        return default
    candidate = raw_value.strip().capitalize()
    if candidate not in VALID_SAMESITE_VALUES:
        raise ValueError(
            f"Invalid SESSION_COOKIE_SAMESITE value: {raw_value!r}. "
            f"Expected one of {sorted(VALID_SAMESITE_VALUES)}."
        )
    return candidate


def resolve_database_path(raw_path: str | None = None) -> Path:
    """Resolve and validate the SQLite database file path."""
    if raw_path is None or raw_path.strip() == "":
        return DEFAULT_DB_PATH
    candidate = Path(raw_path.strip())
    if not candidate.is_absolute():
        candidate = BASE_DIR / candidate
    return candidate


def build_sqlite_uri(db_path: Path) -> str:
    """Build a SQLAlchemy-compatible SQLite URI from a filesystem path."""
    return f"sqlite:///{db_path.as_posix()}"


class BaseConfig:
    """Shared base configuration loaded from environment variables."""

    ENV_NAME = "base"
    APP_TITLE = os.environ.get("APP_TITLE", "Library Management System").strip() or "Library Management System"
    SERVICE_NAME = os.environ.get("SERVICE_NAME", "library-management-system").strip() or "library-management-system"
    JSON_SORT_KEYS = False

    TESTING = False
    DEBUG = False

    FLASK_HOST = "127.0.0.1"
    FLASK_PORT = 5000

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Session security defaults
    SESSION_COOKIE_NAME = "lms_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = False
    SESSION_REFRESH_EACH_REQUEST = True
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=60)

    def __init__(self) -> None:
        self.APP_TITLE = os.environ.get("APP_TITLE", self.APP_TITLE).strip() or "Library Management System"
        self.SERVICE_NAME = os.environ.get("SERVICE_NAME", self.SERVICE_NAME).strip() or "library-management-system"
        self.FLASK_HOST = os.environ.get("FLASK_HOST", "127.0.0.1").strip() or "127.0.0.1"
        self.FLASK_PORT = parse_port(os.environ.get("FLASK_PORT"), default=5000)

        db_path = resolve_database_path(os.environ.get("DATABASE_PATH"))
        self.DATABASE_PATH = str(db_path)

        explicit_uri = (
            os.environ.get("SQLALCHEMY_DATABASE_URI")
            or os.environ.get("DATABASE_URL")
            or ""
        ).strip()
        self.SQLALCHEMY_DATABASE_URI = explicit_uri or build_sqlite_uri(db_path)

        self.SESSION_COOKIE_HTTPONLY = parse_bool_flag(
            os.environ.get("SESSION_COOKIE_HTTPONLY"),
            default=True,
        )
        self.SESSION_COOKIE_SAMESITE = parse_samesite(
            os.environ.get("SESSION_COOKIE_SAMESITE"),
            default="Lax",
        )
        lifetime_minutes = parse_positive_int(
            os.environ.get("SESSION_LIFETIME_MINUTES"),
            name="SESSION_LIFETIME_MINUTES",
            default=60,
        )
        self.PERMANENT_SESSION_LIFETIME = timedelta(minutes=lifetime_minutes)

    @classmethod
    def validate(cls, config_mapping: Mapping[str, Any]) -> None:
        """Validate configuration invariants and ensure database directory exists."""
        uri = str(config_mapping.get("SQLALCHEMY_DATABASE_URI", ""))
        if uri.startswith("sqlite:///") and not uri.endswith(":memory:"):
            raw_db_file = uri.removeprefix("sqlite:///")
            Path(raw_db_file).parent.mkdir(parents=True, exist_ok=True)


class DevelopmentConfig(BaseConfig):
    """Local development configuration."""

    ENV_NAME = "development"

    def __init__(self) -> None:
        super().__init__()
        self.DEBUG = parse_debug_flag(os.environ.get("FLASK_DEBUG"), default=True)
        self.SECRET_KEY = os.environ.get("SECRET_KEY", "").strip() or secrets.token_hex(32)
        self.SESSION_COOKIE_SECURE = parse_bool_flag(
            os.environ.get("SESSION_COOKIE_SECURE"),
            default=False,
        )


class TestingConfig(BaseConfig):
    """Automated testing configuration."""

    ENV_NAME = "testing"
    TESTING = True

    def __init__(self) -> None:
        super().__init__()
        self.DEBUG = False
        self.SECRET_KEY = os.environ.get("SECRET_KEY", "").strip() or secrets.token_hex(32)
        self.SESSION_COOKIE_SECURE = parse_bool_flag(
            os.environ.get("SESSION_COOKIE_SECURE"),
            default=False,
        )


class ProductionConfig(BaseConfig):
    """Production configuration requiring an explicit SECRET_KEY."""

    ENV_NAME = "production"

    def __init__(self) -> None:
        super().__init__()
        self.DEBUG = parse_debug_flag(os.environ.get("FLASK_DEBUG"), default=False)
        self.SECRET_KEY = os.environ.get("SECRET_KEY", "").strip()
        self.SESSION_COOKIE_SECURE = parse_bool_flag(
            os.environ.get("SESSION_COOKIE_SECURE"),
            default=True,
        )

    @classmethod
    def validate(cls, config_mapping: Mapping[str, Any]) -> None:
        super().validate(config_mapping)
        secret = str(config_mapping.get("SECRET_KEY", "")).strip()
        if not secret:
            raise ValueError(
                "SECRET_KEY environment variable must be set when running in production."
            )


CONFIG_MAP: dict[str, type[BaseConfig]] = {
    "development": DevelopmentConfig,
    "dev": DevelopmentConfig,
    "testing": TestingConfig,
    "test": TestingConfig,
    "production": ProductionConfig,
    "prod": ProductionConfig,
}


def get_config(config_name: str | None = None) -> BaseConfig:
    """Return an instantiated configuration object for the active environment."""
    raw_env = (
        config_name
        or os.environ.get("FLASK_ENV")
        or os.environ.get("APP_ENV")
        or "development"
    )
    normalized = raw_env.strip().lower()
    config_cls = CONFIG_MAP.get(normalized)
    if config_cls is None:
        raise ValueError(
            f"Unsupported environment {raw_env!r}. "
            f"Expected one of: {', '.join(sorted(CONFIG_MAP))}."
        )
    return config_cls()
