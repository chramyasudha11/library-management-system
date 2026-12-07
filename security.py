from __future__ import annotations

from werkzeug.security import check_password_hash, generate_password_hash


MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 256
_SUPPORTED_HASH_PREFIXES = ("scrypt:", "pbkdf2:")


def validate_raw_password(password: str) -> str:
    """Validate raw password input before hashing."""
    if not isinstance(password, str):
        raise ValueError("Password must be a string.")
    if not password or not password.strip():
        raise ValueError("Password is required and cannot be empty or whitespace.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters long."
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(
            f"Password must not exceed {MAX_PASSWORD_LENGTH} characters."
        )
    return password


def is_password_hashed(value: str) -> bool:
    """Return True if value looks like a supported Werkzeug password hash."""
    if not isinstance(value, str):
        return False
    return value.startswith(_SUPPORTED_HASH_PREFIXES) and "$" in value


def hash_password(password: str) -> str:
    """Validate and securely hash a plain-text password using Werkzeug."""
    valid_password = validate_raw_password(password)
    return generate_password_hash(valid_password)


def verify_password(password_hash: str, password: str) -> bool:
    """Securely verify a plain-text password against a stored Werkzeug hash."""
    if not is_password_hashed(password_hash):
        return False
    if not isinstance(password, str) or not password:
        return False
    try:
        return check_password_hash(password_hash, password)
    except ValueError:
        return False
