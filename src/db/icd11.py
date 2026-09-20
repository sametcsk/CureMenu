"""ICD-11 search cache database operations."""
import logging
import sqlite3

from src.db.core import _ensure_db, get_connection

logger = logging.getLogger("healmenu.db.icd11")


def icd11_cache_get(cache_key: str, conn: sqlite3.Connection = None) -> str | None:
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute("SELECT sonuc FROM icd11_cache WHERE cache_key = ?", (cache_key,))
        row = cursor.fetchone()
        return row[0] if row else None


def icd11_cache_set(cache_key: str, sonuc: str, conn: sqlite3.Connection = None) -> None:
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute("""
            INSERT INTO icd11_cache (cache_key, sonuc)
            VALUES (?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET sonuc = excluded.sonuc
        """, (cache_key, sonuc))
        _conn.commit()
