"""KVKK rıza kaydı (Görev 21c): yalnız ekleme; güncel durum = türe (ve üyeye) göre son satır.

Geri alma `granted=0` yeni bir satırdır; mevcut satıra dokunulmaz (tabloda UPDATE tetikleyicisi
bunu zorlar). Satırlar yalnız hesap silinirken gider (`delete_account_relational_db`).
"""
import sqlite3
from datetime import datetime, timezone

from src.db.core import _ensure_db, get_connection

RIZA_TURLERI = ("aydinlatma_okundu", "kullanim_kosullari", "saglik", "yurtdisi", "aile_beyan")
RIZA_KAYNAKLARI = ("kayit", "profil", "ayarlar")

_SUTUNLAR = "id, consent_type, version, granted, created_at, member_id, source"


def _satir(row: sqlite3.Row | tuple) -> dict:
    kayit = dict(zip(("id", "consent_type", "version", "granted", "created_at", "member_id", "source"), row))
    kayit["granted"] = bool(kayit["granted"])
    return kayit


def riza_ekle_db(
    user_id: str,
    consent_type: str,
    version: str,
    granted: bool,
    source: str,
    member_id: str | None = None,
    conn: sqlite3.Connection = None,
) -> dict:
    """Yeni rıza satırı ekler ve döndürür. Tür/kaynak geçersizse ValueError (CHECK ile de korunur)."""
    if consent_type not in RIZA_TURLERI:
        raise ValueError("Geçersiz rıza türü")
    if source not in RIZA_KAYNAKLARI:
        raise ValueError("Geçersiz rıza kaynağı")
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.execute(
            "INSERT INTO consent_records (user_id, consent_type, version, granted, created_at, member_id, source) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, consent_type, version, 1 if granted else 0,
             datetime.now(timezone.utc).isoformat(), member_id, source),
        )
        _conn.commit()
        row = _conn.execute(
            f"SELECT {_SUTUNLAR} FROM consent_records WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    return _satir(row)


def riza_guncel_durumlar_db(user_id: str, conn: sqlite3.Connection = None) -> list[dict]:
    """Her (tür, üye) için son satır; hiç satırı olmayan tür listede yoktur."""
    _ensure_db()
    with get_connection(conn) as _conn:
        rows = _conn.execute(
            f"""
            SELECT {_SUTUNLAR} FROM consent_records
            WHERE id IN (
                SELECT MAX(id) FROM consent_records WHERE user_id = ?
                GROUP BY consent_type, COALESCE(member_id, '')
            )
            ORDER BY id
            """,
            (user_id,),
        ).fetchall()
    return [_satir(row) for row in rows]


def riza_gecmisi_db(user_id: str, conn: sqlite3.Connection = None) -> list[dict]:
    """Dışa aktarma için tüm satırlar, eskiden yeniye."""
    _ensure_db()
    with get_connection(conn) as _conn:
        rows = _conn.execute(
            f"SELECT {_SUTUNLAR} FROM consent_records WHERE user_id = ? ORDER BY id", (user_id,)
        ).fetchall()
    return [_satir(row) for row in rows]
