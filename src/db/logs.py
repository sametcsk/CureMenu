"""Interaction logs database operations."""
from datetime import datetime
import logging
import sqlite3

from src.db.core import _ensure_db, kimlik_cozumle, get_connection
from src.messages import ilac_adlarini_gizle
from src.privacy.redaction import redact_json_string, redact_text

logger = logging.getLogger("healmenu.db.logs")


def etkilesim_logla(
    telefon: str,
    kullanici_adi: str,
    sayfa: str,
    istek: str,
    cevap: str,
    metadata: str = None,
    conn: sqlite3.Connection = None,
):
    """Persist an interaction log after masking direct personal identifiers."""
    _ensure_db()
    safe_kullanici_adi = redact_text(kullanici_adi or "")
    safe_istek = redact_text(istek or "")
    safe_cevap = redact_text(ilac_adlarini_gizle(cevap or ""))  # Görev 72: geçmiş LLM'e döner; maske kesmeden önce
    safe_metadata = redact_json_string(metadata)
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        resolved_account_id = kimlik_cozumle(_conn, telefon)
        if not safe_kullanici_adi and resolved_account_id:
            cursor.execute(
                "SELECT kullanici_adi FROM profiles WHERE account_id = ?",
                (resolved_account_id,),
            )
            row = cursor.fetchone()
            if row and row[0]:
                safe_kullanici_adi = redact_text(row[0])
        # 0007 sonrası tek anahtar `account_id`. Telefon -> kimlik çevirisi tam
        # burada yapılır: çağıranın elinde JWT'den gelen telefon var, tabloda ise
        # yalnızca değişmez kimlik. Profili olmayan bir çağıran için None yazılır
        # (uydurulmaz) -- denetim satırı yine de kaydedilir.
        cursor.execute(
            """
            INSERT INTO interaction_logs (account_id, kullanici_adi, sayfa, istek, cevap, metadata, tarih)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
            (
                resolved_account_id,
                safe_kullanici_adi,
                sayfa,
                safe_istek,
                safe_cevap,
                safe_metadata,
                datetime.now().isoformat(),
            ),
        )
        _conn.commit()


def loglari_getir_db(
    telefon: str,
    limit: int = 10,
    offset: int = 0,
    conn: sqlite3.Connection = None,
) -> list:
    """Kullanıcının geçmiş loglarını (Pagination) sayfalama destekli olarak getirir."""
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            """
            SELECT id, kullanici_adi, sayfa, istek, cevap, metadata, tarih
            FROM interaction_logs
            WHERE account_id = ?
            ORDER BY id DESC
            LIMIT ? OFFSET ?
        """,
            (kimlik_cozumle(_conn, telefon), limit, offset),
        )

        columns = [col[0] for col in cursor.description]
        rows = cursor.fetchall()
        return [dict(zip(columns, row)) for row in rows]


def son_sayfa_kayitlari(
    telefon: str,
    sayfa: str,
    limit: int = 10,
    conn: sqlite3.Connection = None,
) -> list:
    """Return an account's most recent interaction logs for one page (newest first).

    Source-of-truth for profile-scoped artifact recall (weekly plan, menu analysis).
    Scopes by account only; callers must still filter by the resolved profile
    snapshot (history_matches_snapshot) for profile isolation.
    """
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            """
            SELECT id, kullanici_adi, sayfa, istek, cevap, metadata, tarih
            FROM interaction_logs
            WHERE account_id = ? AND sayfa = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (kimlik_cozumle(_conn, telefon), sayfa, limit),
        )
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def log_sayisi_getir_db(telefon: str, conn: sqlite3.Connection = None) -> int:
    """Kullanıcının toplam log sayısı (pagination için)."""
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM interaction_logs WHERE account_id = ?",
            (kimlik_cozumle(_conn, telefon),),
        )
        row = cursor.fetchone()
        return int(row[0]) if row else 0
