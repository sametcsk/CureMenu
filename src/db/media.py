"""Media assets database operations."""
from datetime import datetime
import logging
import sqlite3

from src.db.core import _ensure_db, account_id_for_telefon, get_connection

logger = logging.getLogger("healmenu.db.media")


def media_kaydet(
    telefon: str,
    target_key: str,
    media_type: str,
    data: bytes,
    content_type: str = "image/jpeg",
    conn: sqlite3.Connection = None,
) -> None:
    """Upsert the last/active media asset for one (account, target, media_type)."""
    _ensure_db()
    with get_connection(conn) as _conn:
        # 0007 sonrası tek anahtar `account_id` ve bu tabloda NOT NULL. Kimliksiz
        # bir BLOB, silme yolu tarafından bulunamayacağı için KVKK açısından
        # kalıcı yetim veri olurdu; bu yüzden yazmak yerine kırılır.
        account_id = account_id_for_telefon(_conn, telefon)
        if not account_id:
            raise ValueError("media_kaydet: telefon icin profil bulunamadi")
        _conn.execute(
            """
            INSERT INTO media_assets (account_id, target_key, media_type, content_type, data, byte_size, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(account_id, target_key, media_type)
            DO UPDATE SET content_type = excluded.content_type,
                          data = excluded.data, byte_size = excluded.byte_size,
                          created_at = excluded.created_at
            """,
            (
                account_id,
                target_key,
                media_type,
                content_type,
                sqlite3.Binary(data),
                len(data),
                datetime.now().isoformat(),
            ),
        )
        _conn.commit()


def media_getir(
    telefon: str,
    target_key: str,
    media_type: str,
    conn: sqlite3.Connection = None,
) -> dict | None:
    """Return the active media asset for (account, target, media_type), or None."""
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            "SELECT content_type, data, byte_size, created_at FROM media_assets "
            "WHERE account_id = ? AND target_key = ? AND media_type = ?",
            (account_id_for_telefon(_conn, telefon), target_key, media_type),
        )
        row = cursor.fetchone()
    if not row:
        return None
    return {
        "content_type": row[0],
        "data": bytes(row[1]),
        "byte_size": int(row[2] or 0),
        "created_at": row[3],
    }
