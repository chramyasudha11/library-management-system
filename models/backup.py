from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Any

from database.db import create_connection, get_database_path


def create_sqlite_backup(
    backup_dir: str | Path | None = None,
    *,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Create a consistent SQLite online backup file and return metadata."""
    source_path = get_database_path(db_path)
    if backup_dir is None:
        base = Path(source_path).parent if source_path != ":memory:" else Path("instance")
        target_dir = base / "backups"
    else:
        target_dir = Path(backup_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_file = target_dir / f"library_backup_{stamp}.db"

    src_conn = create_connection(db_path=source_path)
    dst_conn = sqlite3.connect(str(backup_file))
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    return {
        "backup_path": str(backup_file),
        "filename": backup_file.name,
        "size_bytes": backup_file.stat().st_size,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def check_database_integrity(db_path: str | Path | None = None) -> dict[str, Any]:
    """Run SQLite PRAGMA integrity_check and foreign_key_check."""
    conn = create_connection(db_path=db_path)
    try:
        integrity_rows = conn.execute("PRAGMA integrity_check;").fetchall()
        integrity_messages = [str(row[0]) for row in integrity_rows]
        fk_rows = conn.execute("PRAGMA foreign_key_check;").fetchall()
        fk_violations = [tuple(row) for row in fk_rows]
        ok = integrity_messages == ["ok"] and len(fk_violations) == 0
        return {
            "ok": ok,
            "integrity": integrity_messages,
            "foreign_key_violations": fk_violations,
        }
    finally:
        conn.close()
