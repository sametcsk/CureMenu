"""Saved artifacts database operations."""
from datetime import datetime
import logging
import sqlite3

from src.db.core import _ensure_db, account_id_for_telefon, get_connection

logger = logging.getLogger("healmenu.db.artifacts")


def artifact_kaydet(
    telefon: str,
    target_key: str,
    artifact_type: str,
    data_json: str,
    ref_id: str = None,
    conn: sqlite3.Connection = None,
) -> None:
    """Upsert the current saved artifact for one (account, target, type)."""
    _ensure_db()
    with get_connection(conn) as _conn:
        # 0007 sonrası tek anahtar `account_id` ve bu tabloda NOT NULL. Profilsiz
        # bir çağıran için yazmak yerine kırılır; kimliksiz bir kayıt geri
        # okunamaz. `ON CONFLICT` hedefi 0006'nın adlandırılmış UNIQUE indeksidir.
        account_id = account_id_for_telefon(_conn, telefon)
        if not account_id:
            raise ValueError("artifact_kaydet: telefon icin profil bulunamadi")
        _conn.execute(
            """
            INSERT INTO saved_artifacts (account_id, target_key, artifact_type, ref_id, data_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(account_id, target_key, artifact_type)
            DO UPDATE SET ref_id = excluded.ref_id,
                          data_json = excluded.data_json, updated_at = excluded.updated_at
            """,
            (
                account_id,
                target_key,
                artifact_type,
                ref_id,
                data_json,
                datetime.now().isoformat(),
            ),
        )
        _conn.commit()


def artifact_getir(
    telefon: str,
    target_key: str,
    artifact_type: str,
    conn: sqlite3.Connection = None,
) -> dict | None:
    """Return the saved artifact for (account, target, type), or None."""
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            "SELECT ref_id, data_json, updated_at FROM saved_artifacts "
            "WHERE account_id = ? AND target_key = ? AND artifact_type = ?",
            (account_id_for_telefon(_conn, telefon), target_key, artifact_type),
        )
        row = cursor.fetchone()
    if not row:
        return None
    return {"ref_id": row[0], "data_json": row[1], "updated_at": row[2]}


def artifact_sil(
    telefon: str,
    target_key: str,
    artifact_type: str,
    conn: sqlite3.Connection = None,
) -> None:
    _ensure_db()
    with get_connection(conn) as _conn:
        _conn.execute(
            "DELETE FROM saved_artifacts WHERE account_id = ? AND target_key = ? AND artifact_type = ?",
            (account_id_for_telefon(_conn, telefon), target_key, artifact_type),
        )
        _conn.commit()
