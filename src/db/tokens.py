"""Revoked refresh token (JTI blacklist) database operations."""
from datetime import datetime
import hashlib
import logging
import sqlite3
import time

from src.db.core import _ensure_db, get_connection, immediate_transaction

logger = logging.getLogger("healmenu.db.tokens")


def _refresh_jti_hash(jti: str) -> str:
    return hashlib.sha256(jti.encode("utf-8")).hexdigest()


def refresh_token_jti_is_revoked_db(jti: str | None, conn: sqlite3.Connection = None) -> bool:
    if not jti:
        return False
    _ensure_db()
    with get_connection(conn) as _conn:
        row = _conn.execute(
            "SELECT 1 FROM revoked_refresh_tokens WHERE jti_hash = ?",
            (_refresh_jti_hash(jti),),
        ).fetchone()
        return row is not None


def refresh_token_jti_consume_db(
    jti: str | None,
    expires_at: int | float | None,
    conn: sqlite3.Connection = None,
) -> bool:
    """Atomically consume a refresh JTI; False means it was already consumed."""
    if not jti:
        return False
    _ensure_db()
    expiry = int(expires_at or time.time())
    with immediate_transaction(conn) as _conn:
        _conn.execute(
            "DELETE FROM revoked_refresh_tokens WHERE expires_at < ?",
            (int(time.time()),),
        )
        cursor = _conn.execute(
            """
            INSERT OR IGNORE INTO revoked_refresh_tokens (jti_hash, expires_at, revoked_at)
            VALUES (?, ?, ?)
            """,
            (_refresh_jti_hash(jti), expiry, datetime.now().isoformat()),
        )
        return cursor.rowcount == 1
