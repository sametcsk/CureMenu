"""Dietitians and client consent database operations."""
from datetime import datetime
import logging
import sqlite3

from src.db.core import _ensure_db, account_id_for_telefon, get_connection

logger = logging.getLogger("healmenu.db.dietitians")


def diyetisyen_kaydet(
    dietitian_id: str,
    telefon: str,
    ad_soyad: str,
    diploma_hash: str = None,
    dogrulama_durumu: str = "pending",
    conn: sqlite3.Connection = None,
) -> None:
    """Upsert one B2B dietitian account."""
    _ensure_db()
    with get_connection(conn) as _conn:
        # Bir diyetisyenin tüketici profili olmayabilir; o zaman `account_id`
        # NULL kalır ve UNIQUE indeks buna izin verir. Yedi tablo içinde kimliği
        # zorunlu olmayan tek tablo budur -- satıra kendi birincil anahtarından
        # erişilir. Kimlik uydurmak, olmayan bir hesabı varmış gibi göstermek olurdu.
        _conn.execute(
            """
            INSERT INTO dietitians (dietitian_id, account_id, ad_soyad, diploma_hash, dogrulama_durumu, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(dietitian_id)
            DO UPDATE SET account_id = excluded.account_id, ad_soyad = excluded.ad_soyad,
                          diploma_hash = excluded.diploma_hash,
                          dogrulama_durumu = excluded.dogrulama_durumu
            """,
            (
                dietitian_id,
                account_id_for_telefon(_conn, telefon),
                ad_soyad,
                diploma_hash,
                dogrulama_durumu,
                datetime.now().isoformat(),
            ),
        )
        _conn.commit()


def diyetisyen_getir(dietitian_id: str, conn: sqlite3.Connection = None) -> dict | None:
    """Return one active dietitian account, or None."""
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            # `telefon` artık bu tabloda değil; sözleşmeyi bozmamak için tek
            # gerçek kaynağından, `profiles`'tan okunur. Tüketici profili
            # olmayan bir diyetisyen için None döner.
            "SELECT d.dietitian_id, p.telefon, d.ad_soyad, d.dogrulama_durumu, d.aktif "
            "FROM dietitians d LEFT JOIN profiles p ON p.account_id = d.account_id "
            "WHERE d.dietitian_id = ? AND d.aktif = 1",
            (dietitian_id,),
        )
        row = cursor.fetchone()
    if not row:
        return None
    return {
        "dietitian_id": row[0],
        "telefon": row[1],
        "ad_soyad": row[2],
        "dogrulama_durumu": row[3],
        "aktif": row[4],
    }


def danisan_onami_kaydet(
    consent_id: str,
    dietitian_id: str,
    telefon: str,
    target_key: str,
    riza_kapsami_json: str,
    riza_metni_versiyonu: str,
    riza_bitis_at: str = None,
    conn: sqlite3.Connection = None,
) -> None:
    """Record an explicit KVKK consent for one dietitian over one target."""
    if target_key.startswith("multi:"):
        # Consent is per person. A multi-target key bundles several people, so one
        # signature would silently cover someone who never gave it.
        raise ValueError("Onam tek hedef icin verilir; 'multi:' hedef anahtari kabul edilmez.")
    _ensure_db()
    now = datetime.now().isoformat()
    with get_connection(conn) as _conn:
        # Onam bir kişiye verilir, bir telefon numarasına değil. Kimliksiz bir
        # onam satırı, numarası değişen kullanıcının rızasını sessizce başka
        # birine devrederdi; bu yüzden kimlik yoksa yazılmaz.
        account_id = account_id_for_telefon(_conn, telefon)
        if not account_id:
            raise ValueError("danisan_onami_kaydet: telefon icin profil bulunamadi")
        _conn.execute(
            """
            INSERT INTO dietitian_clients (consent_id, dietitian_id, account_id, target_key, riza_durumu,
                                           riza_kapsami_json, riza_metni_versiyonu, riza_verildi_at,
                                           riza_bitis_at, created_at)
            VALUES (?, ?, ?, ?, 'granted', ?, ?, ?, ?, ?)
            ON CONFLICT(dietitian_id, account_id, target_key)
            DO UPDATE SET riza_durumu = 'granted',
                          riza_kapsami_json = excluded.riza_kapsami_json,
                          riza_metni_versiyonu = excluded.riza_metni_versiyonu,
                          riza_verildi_at = excluded.riza_verildi_at,
                          riza_bitis_at = excluded.riza_bitis_at,
                          riza_geri_alindi_at = NULL
            """,
            (
                consent_id,
                dietitian_id,
                account_id,
                target_key,
                riza_kapsami_json,
                riza_metni_versiyonu,
                now,
                riza_bitis_at,
                now,
            ),
        )
        _conn.commit()


def danisan_onami_geri_al(
    dietitian_id: str,
    telefon: str,
    target_key: str,
    conn: sqlite3.Connection = None,
) -> int:
    """Revoke a consent by stamping it; the row is kept as the audit trail."""
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.execute(
            """
            UPDATE dietitian_clients
            SET riza_durumu = 'revoked', riza_geri_alindi_at = ?
            WHERE dietitian_id = ? AND account_id = ? AND target_key = ?
            """,
            (
                datetime.now().isoformat(),
                dietitian_id,
                account_id_for_telefon(_conn, telefon),
                target_key,
            ),
        )
        _conn.commit()
        return cursor.rowcount


def diyetisyen_danisanlari(dietitian_id: str, conn: sqlite3.Connection = None) -> list[dict]:
    """Return the targets one dietitian currently holds a live consent for."""
    _ensure_db()
    now = datetime.now().isoformat()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            """
            SELECT p.telefon, c.target_key, c.riza_kapsami_json, c.riza_verildi_at, c.riza_bitis_at
            FROM dietitian_clients c
            LEFT JOIN profiles p ON p.account_id = c.account_id
            WHERE c.dietitian_id = ? AND c.riza_durumu = 'granted'
              AND (c.riza_bitis_at IS NULL OR c.riza_bitis_at > ?)
            ORDER BY c.riza_verildi_at DESC
            """,
            (dietitian_id, now),
        )
        rows = cursor.fetchall()
    return [
        {
            "telefon": row[0],
            "target_key": row[1],
            "riza_kapsami_json": row[2],
            "riza_verildi_at": row[3],
            "riza_bitis_at": row[4],
        }
        for row in rows
    ]
