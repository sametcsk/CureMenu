"""Daily macros tracking database operations."""
from datetime import datetime
import logging
import sqlite3

from src.db.core import _ensure_db, account_id_for_telefon, get_connection
from src.privacy.redaction import redact_text

logger = logging.getLogger("healmenu.db.macros")


def makro_ekle_db(
    telefon: str,
    target_key: str,
    tarih: str,
    ogun: str,
    aciklama: str = "",
    kalori: float = None,
    protein_g: float = None,
    karbonhidrat_g: float = None,
    yag_g: float = None,
    recipe_id: str = None,
    kaynak: str = "curebot_tool",
    conn: sqlite3.Connection = None,
) -> None:
    """Append one macro entry after masking direct personal identifiers in the note."""
    _ensure_db()
    safe_aciklama = redact_text(aciklama or "")
    with get_connection(conn) as _conn:
        # 0007 sonrası tek anahtar `account_id` ve bu tabloda NOT NULL. Profili
        # olmayan bir çağıran için satır yazmak yerine yüksek sesle kırılır:
        # kimliksiz bir makro kaydı hiçbir zaman geri okunamaz, yani sessiz bir
        # veri kaybı olurdu.
        account_id = account_id_for_telefon(_conn, telefon)
        if not account_id:
            raise ValueError("makro_ekle_db: telefon icin profil bulunamadi")
        _conn.execute(
            """
            INSERT INTO daily_macros (account_id, target_key, tarih, ogun, kaynak, recipe_id, aciklama,
                                      kalori, protein_g, karbonhidrat_g, yag_g, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                account_id,
                target_key,
                tarih,
                ogun,
                kaynak,
                recipe_id,
                safe_aciklama,
                kalori,
                protein_g,
                karbonhidrat_g,
                yag_g,
                datetime.now().isoformat(),
            ),
        )
        _conn.commit()


def makro_ozeti_db(
    telefon: str,
    target_key: str,
    tarih: str,
    conn: sqlite3.Connection = None,
) -> dict:
    """Return one day's macro totals and per-meal entries for (account, target)."""
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            """
            SELECT COALESCE(SUM(kalori), 0), COALESCE(SUM(protein_g), 0),
                   COALESCE(SUM(karbonhidrat_g), 0), COALESCE(SUM(yag_g), 0), COUNT(*)
            FROM daily_macros WHERE account_id = ? AND target_key = ? AND tarih = ?
            """,
            (account_id_for_telefon(_conn, telefon), target_key, tarih),
        )
        totals = cursor.fetchone()
        cursor.execute(
            "SELECT ogun, aciklama, kalori, protein_g, karbonhidrat_g, yag_g FROM daily_macros "
            "WHERE account_id = ? AND target_key = ? AND tarih = ? ORDER BY id",
            (account_id_for_telefon(_conn, telefon), target_key, tarih),
        )
        rows = cursor.fetchall()
    return {
        "tarih": tarih,
        "toplam_kalori": totals[0],
        "toplam_protein_g": totals[1],
        "toplam_karbonhidrat_g": totals[2],
        "toplam_yag_g": totals[3],
        "kayit_sayisi": totals[4],
        "ogunler": [
            {
                "ogun": row[0],
                "aciklama": row[1],
                "kalori": row[2],
                "protein_g": row[3],
                "karbonhidrat_g": row[4],
                "yag_g": row[5],
            }
            for row in rows
        ],
    }
