from __future__ import annotations

from contextlib import contextmanager
import logging
import os
from pathlib import Path
import re
import sqlite3
from typing import Any, Iterator

from flask import has_app_context

from database.db import DatabaseError, db_connection, get_db
from security import hash_password, is_password_hashed, verify_password


logger = logging.getLogger(__name__)

VALID_ROLES = ("Admin", "Librarian", "Member")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_USER_COLUMNS = (
    "id, full_name, email, password_hash, role, is_active, created_at, updated_at"
)


class DuplicateEmailError(DatabaseError):
    """Raised when attempting to store an email address that already exists."""


def _validate_user_id(user_id: int) -> int:
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        raise ValueError("user_id must be a positive integer.")
    return user_id


def _normalize_full_name(full_name: str) -> str:
    if not isinstance(full_name, str) or not full_name.strip():
        raise ValueError("full_name is required and cannot be empty.")
    return full_name.strip()


def _normalize_email(email: str) -> str:
    if not isinstance(email, str) or not email.strip():
        raise ValueError("email is required and cannot be empty.")
    normalized = email.strip().lower()
    if not _EMAIL_RE.match(normalized):
        raise ValueError("email must be a valid email address.")
    return normalized


def _resolve_password_hash(
    *,
    password: str | None = None,
    password_hash: str | None = None,
) -> str:
    """Return a valid Werkzeug password hash, never allowing plain-text storage."""
    if password is None and password_hash is None:
        raise ValueError("Either password or password_hash is required.")
    if password is not None and password_hash is not None:
        raise ValueError("Provide either password or password_hash, not both.")
    if password is not None:
        return hash_password(password)
    if not isinstance(password_hash, str) or not is_password_hashed(password_hash):
        raise ValueError(
            "password_hash must be a valid Werkzeug password hash; pass password= to hash automatically."
        )
    return password_hash


def _validate_role(role: str) -> str:
    if not isinstance(role, str) or role not in VALID_ROLES:
        raise ValueError(f"role must be one of: {', '.join(VALID_ROLES)}.")
    return role


def _validate_is_active(is_active: bool | int) -> int:
    if isinstance(is_active, bool):
        return 1 if is_active else 0
    if isinstance(is_active, int) and is_active in (0, 1):
        return is_active
    raise ValueError("is_active must be a boolean or 0/1.")


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    data = dict(row)
    data["is_active"] = bool(data["is_active"])
    return data


@contextmanager
def _managed_connection(
    db_path: str | Path | None = None,
    *,
    write: bool = False,
) -> Iterator[sqlite3.Connection]:
    """Yield an active SQLite connection with consistent error and transaction handling."""
    if db_path is None and has_app_context():
        conn = get_db()
        try:
            yield conn
            if write:
                conn.commit()
        except sqlite3.IntegrityError as exc:
            if write:
                conn.rollback()
            if "users.email" in str(exc):
                raise DuplicateEmailError("A user with this email already exists.") from exc
            logger.exception("SQLite integrity error during user operation.")
            raise DatabaseError("User database constraint error.") from exc
        except sqlite3.Error as exc:
            if write:
                conn.rollback()
            logger.exception("SQLite error during user operation.")
            raise DatabaseError("User database operation failed.") from exc
        return

    try:
        with db_connection(db_path=db_path) as conn:
            yield conn
    except DatabaseError as exc:
        cause = exc.__cause__
        if isinstance(cause, sqlite3.IntegrityError) and "users.email" in str(cause):
            raise DuplicateEmailError("A user with this email already exists.") from cause
        raise


def create_user(
    full_name: str,
    email: str,
    password_hash: str | None = None,
    role: str = "Member",
    is_active: bool | int = True,
    db_path: str | Path | None = None,
    *,
    password: str | None = None,
) -> dict[str, Any]:
    """Create a new user record with a hashed password and return the created user."""
    clean_name = _normalize_full_name(full_name)
    clean_email = _normalize_email(email)
    clean_hash = _resolve_password_hash(password=password, password_hash=password_hash)
    clean_role = _validate_role(role)
    clean_active = _validate_is_active(is_active)

    with _managed_connection(db_path=db_path, write=True) as conn:
        cursor = conn.execute(
            """
            INSERT INTO users (full_name, email, password_hash, role, is_active)
            VALUES (?, ?, ?, ?, ?);
            """,
            (clean_name, clean_email, clean_hash, clean_role, clean_active),
        )
        row = conn.execute(
            f"SELECT {_USER_COLUMNS} FROM users WHERE id = ?;",
            (cursor.lastrowid,),
        ).fetchone()
        created = _row_to_dict(row)
        if created is None:
            raise DatabaseError("Failed to retrieve newly created user.")
        return created


def get_user_by_id(
    user_id: int,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Find and return a user by ID, or None if not found."""
    valid_id = _validate_user_id(user_id)
    with _managed_connection(db_path=db_path, write=False) as conn:
        row = conn.execute(
            f"SELECT {_USER_COLUMNS} FROM users WHERE id = ?;",
            (valid_id,),
        ).fetchone()
        return _row_to_dict(row)


def get_user_by_email(
    email: str,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Find and return a user by email address, or None if not found."""
    clean_email = _normalize_email(email)
    with _managed_connection(db_path=db_path, write=False) as conn:
        row = conn.execute(
            f"SELECT {_USER_COLUMNS} FROM users WHERE email = ?;",
            (clean_email,),
        ).fetchone()
        return _row_to_dict(row)


def get_all_users(
    role: str | None = None,
    active_only: bool = False,
    is_active: bool | None = None,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Retrieve users, optionally filtered by role and/or active status."""
    clauses: list[str] = []
    params: list[Any] = []

    if role is not None:
        clauses.append("role = ?")
        params.append(_validate_role(role))

    if is_active is not None:
        clauses.append("is_active = ?")
        params.append(1 if is_active else 0)
    elif active_only:
        clauses.append("is_active = 1")

    where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    query = f"SELECT {_USER_COLUMNS} FROM users{where_sql} ORDER BY id ASC;"

    with _managed_connection(db_path=db_path, write=False) as conn:
        rows = conn.execute(query, params).fetchall()
        return [dict(row) | {"is_active": bool(row["is_active"])} for row in rows]


def update_user(
    user_id: int,
    *,
    full_name: str | None = None,
    email: str | None = None,
    password: str | None = None,
    password_hash: str | None = None,
    role: str | None = None,
    is_active: bool | int | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Update user fields for the given user ID and return the updated record or None."""
    valid_id = _validate_user_id(user_id)
    assignments: list[str] = []
    params: list[Any] = []

    if full_name is not None:
        assignments.append("full_name = ?")
        params.append(_normalize_full_name(full_name))
    if email is not None:
        assignments.append("email = ?")
        params.append(_normalize_email(email))
    if password is not None or password_hash is not None:
        assignments.append("password_hash = ?")
        params.append(_resolve_password_hash(password=password, password_hash=password_hash))
    if role is not None:
        assignments.append("role = ?")
        params.append(_validate_role(role))
    if is_active is not None:
        assignments.append("is_active = ?")
        params.append(_validate_is_active(is_active))

    if not assignments:
        raise ValueError("At least one field must be provided to update.")

    params.append(valid_id)
    update_sql = f"UPDATE users SET {', '.join(assignments)} WHERE id = ?;"

    with _managed_connection(db_path=db_path, write=True) as conn:
        cursor = conn.execute(update_sql, params)
        if cursor.rowcount == 0:
            return None
        row = conn.execute(
            f"SELECT {_USER_COLUMNS} FROM users WHERE id = ?;",
            (valid_id,),
        ).fetchone()
        return _row_to_dict(row)


def email_exists(
    email: str,
    exclude_user_id: int | None = None,
    db_path: str | Path | None = None,
) -> bool:
    """Return True if a user with the given email already exists."""
    clean_email = _normalize_email(email)
    if exclude_user_id is not None:
        valid_exclude_id = _validate_user_id(exclude_user_id)
        query = "SELECT 1 FROM users WHERE email = ? AND id != ? LIMIT 1;"
        params: tuple[Any, ...] = (clean_email, valid_exclude_id)
    else:
        query = "SELECT 1 FROM users WHERE email = ? LIMIT 1;"
        params = (clean_email,)

    with _managed_connection(db_path=db_path, write=False) as conn:
        row = conn.execute(query, params).fetchone()
        return row is not None


def verify_user_password(user: dict[str, Any] | None, password: str) -> bool:
    """Verify a plain-text password against a user record's stored password hash."""
    if not user or "password_hash" not in user:
        return False
    return verify_password(user["password_hash"], password)


def provision_initial_admin(
    email: str | None = None,
    password: str | None = None,
    full_name: str | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Safely provision an initial Admin account from environment/config if absent."""
    raw_email = (email if email is not None else os.environ.get("INITIAL_ADMIN_EMAIL", "")).strip()
    raw_password = (
        password if password is not None else os.environ.get("INITIAL_ADMIN_PASSWORD", "")
    )
    raw_name = (
        full_name if full_name is not None else os.environ.get("INITIAL_ADMIN_NAME", "")
    ).strip()

    if not raw_email and not raw_password:
        return None
    if not raw_email or not raw_password:
        logger.warning(
            "Skipping initial admin provisioning: both INITIAL_ADMIN_EMAIL and INITIAL_ADMIN_PASSWORD are required."
        )
        return None

    clean_email = _normalize_email(raw_email)
    existing = get_user_by_email(clean_email, db_path=db_path)
    if existing is not None:
        return None

    admin_name = raw_name or "System Administrator"
    return create_user(
        full_name=admin_name,
        email=clean_email,
        password=raw_password,
        role="Admin",
        is_active=True,
        db_path=db_path,
    )
