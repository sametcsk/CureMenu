"""Daily macros tracking database operations."""
from datetime import datetime
import logging
import sqlite3

from src.db.core import _ensure_db, kimlik_cozumle, get_connection
from src.messages import makro_eksik_notu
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
    ek: bool = False,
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
        account_id = kimlik_cozumle(_conn, telefon)
        if not account_id:
            raise ValueError("makro_ekle_db: telefon icin profil bulunamadi")
        _conn.execute(
            """
            INSERT INTO daily_macros (account_id, target_key, tarih, ogun, kaynak, recipe_id, aciklama,
                                      kalori, protein_g, karbonhidrat_g, yag_g, created_at, ek)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                1 if ek else 0,
            ),
        )
        _conn.commit()


def makro_ogun_kayitlari_db(
    telefon: str, target_key: str, tarihler: list[str], conn: sqlite3.Connection = None,
) -> list[dict]:
    """Verilen günlerdeki (tarih, ogun, ek) kayıtları; plan "yedim" çakışması kontrolü için."""
    if not tarihler:
        return []
    _ensure_db()
    with get_connection(conn) as _conn:
        yer = ",".join("?" for _ in tarihler)
        rows = _conn.execute(
            f"SELECT id, tarih, ogun, ek FROM daily_macros WHERE account_id = ? AND target_key = ? AND kaynak = 'takip_karti' "
            f"AND tarih IN ({yer})",
            (kimlik_cozumle(_conn, telefon), target_key, *tarihler),
        ).fetchall()
    return [{"id": r[0], "tarih": r[1], "ogun": r[2], "ek": bool(r[3])} for r in rows]


def makro_ek_yap_db(telefon: str, target_key: str, idler: list[int], conn: sqlite3.Connection = None) -> None:
    """Kullanıcı "ikisi de ayrı" dediğinde mevcut takip kayıtlarını EK olarak işaretler (ikisi de sayılır)."""
    if not idler:
        return
    _ensure_db()
    with get_connection(conn) as _conn:
        yer = ",".join("?" for _ in idler)
        _conn.execute(
            f"UPDATE daily_macros SET ek = 1 WHERE account_id = ? AND target_key = ? AND id IN ({yer})",
            (kimlik_cozumle(_conn, telefon), target_key, *idler),
        )
        _conn.commit()


def makro_sil_db(telefon: str, target_key: str, kayit_id: int, conn: sqlite3.Connection = None) -> bool:
    """YALNIZ çağıranın kendi (hesap + kişi) kaydını siler; başkasınınki/olmayan için False."""
    _ensure_db()
    with get_connection(conn) as _conn:
        imlec = _conn.execute(
            "DELETE FROM daily_macros WHERE id = ? AND account_id = ? AND target_key = ?",
            (kayit_id, kimlik_cozumle(_conn, telefon), target_key),
        )
        _conn.commit()
        return imlec.rowcount > 0


def makro_ozeti_db(
    telefon: str,
    target_key: str,
    tarih: str,
    conn: sqlite3.Connection = None,
) -> dict:
    """Return one day's macro totals and per-meal entries for (account, target).

    kurucu kararı 27.09 B6: `kalori IS NULL` bir satır "hesaplanamadı" demektir, 0
    değil. `COALESCE(SUM(...), 0)` bunu toplamda sessizce yutar, bu yüzden ayrıca
    HER makro alanı için kaç satırın hesaplanamadığı ayrı ayrı sayılır
    (`hesaplanamayan_alanlar`) ve toplamın eksik olduğu bir Türkçe notla
    (`hesaplanamadi_notu`) açıkça söylenir -- yalnız kalori değil, "kalori
    biliniyor ama protein hesaplanamadı" durumu da gizlenmez (bağımsız inceleme
    MEDIUM-5). `hesaplanamayan_sayisi` geriye dönük uyumluluk için kalori
    sayısını taşımaya devam eder. Mevcut alanlar (toplam_kalori vb.) hiçbiri
    kaldırılmadı/yeniden adlandırılmadı -- yalnızca yeni alanlar eklendi.
    """
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            """
            SELECT COALESCE(SUM(kalori), 0), COALESCE(SUM(protein_g), 0),
                   COALESCE(SUM(karbonhidrat_g), 0), COALESCE(SUM(yag_g), 0), COUNT(*),
                   COUNT(CASE WHEN kalori IS NULL THEN 1 END),
                   COUNT(CASE WHEN protein_g IS NULL THEN 1 END),
                   COUNT(CASE WHEN karbonhidrat_g IS NULL THEN 1 END),
                   COUNT(CASE WHEN yag_g IS NULL THEN 1 END)
            FROM daily_macros WHERE account_id = ? AND target_key = ? AND tarih = ?
            """,
            (kimlik_cozumle(_conn, telefon), target_key, tarih),
        )
        totals = cursor.fetchone()
        cursor.execute(
            "SELECT ogun, aciklama, kalori, protein_g, karbonhidrat_g, yag_g, ek, id FROM daily_macros "
            "WHERE account_id = ? AND target_key = ? AND tarih = ? ORDER BY id",
            (kimlik_cozumle(_conn, telefon), target_key, tarih),
        )
        rows = cursor.fetchall()
    hesaplanamayan_alanlar = {
        "kalori": totals[5],
        "protein_g": totals[6],
        "karbonhidrat_g": totals[7],
        "yag_g": totals[8],
    }
    return {
        "tarih": tarih,
        "toplam_kalori": totals[0],
        "toplam_protein_g": totals[1],
        "toplam_karbonhidrat_g": totals[2],
        "toplam_yag_g": totals[3],
        "kayit_sayisi": totals[4],
        "hesaplanamayan_sayisi": hesaplanamayan_alanlar["kalori"],
        "hesaplanamayan_alanlar": hesaplanamayan_alanlar,
        "hesaplanamadi_notu": makro_eksik_notu(hesaplanamayan_alanlar),
        "ogunler": [
            {
                "ogun": row[0],
                "aciklama": row[1],
                "kalori": row[2],
                "protein_g": row[3],
                "karbonhidrat_g": row[4],
                "yag_g": row[5],
                "ek": bool(row[6]),
                "id": row[7],
            }
            for row in rows
        ],
    }
