"""Database package for SQLite connection and schema management."""

from database.db import (
    DEFAULT_SCHEMA_PATH,
    DatabaseError,
    check_db_connection,
    close_db,
    create_connection,
    db_connection,
    get_db,
    get_database_path,
    init_db,
    init_db_app,
)

__all__ = [
    "DEFAULT_SCHEMA_PATH",
    "DatabaseError",
    "check_db_connection",
    "close_db",
    "create_connection",
    "db_connection",
    "get_db",
    "get_database_path",
    "init_db",
    "init_db_app",
]
