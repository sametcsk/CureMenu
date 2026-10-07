"""Expert rules and verified recipes catalog database operations."""
import logging
import sqlite3

from src.db.core import _ensure_db, get_connection

logger = logging.getLogger("healmenu.db.catalog")


def uzman_kurallari_getir(tetikleyici_alan: str = None, conn: sqlite3.Connection = None) -> list[dict]:
    """Return active expert-approved clinical rules, optionally for one trigger field."""
    _ensure_db()
    sql = (
        "SELECT rule_id, kural_turu, tetikleyici_alan, tetikleyici_aliases_json, ingredient_group, "
        "risk_terms_json, severity, mesaj, kaynak_json, onaylayan_uzman FROM expert_rules WHERE aktif = 1"
    )
    params = []
    if tetikleyici_alan:
        sql += " AND tetikleyici_alan = ?"
        params.append(tetikleyici_alan)
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(sql, params)
        rows = cursor.fetchall()
    return [
        {
            "rule_id": row[0],
            "kural_turu": row[1],
            "tetikleyici_alan": row[2],
            "tetikleyici_aliases_json": row[3],
            "ingredient_group": row[4],
            "risk_terms_json": row[5],
            "severity": row[6],
            "mesaj": row[7],
            "kaynak_json": row[8],
            "onaylayan_uzman": row[9],
        }
        for row in rows
    ]


def dogrulanmis_tarifleri_getir(
    kategori: str = None,
    limit: int | None = 100,
    conn: sqlite3.Connection = None,
) -> list[dict]:
    """Return active verified recipes, optionally filtered by category.

    `limit=None` tüm aktif tarifleri döndürür (LIMIT cümlesi kurulmaz). Varsayılan
    100, sessiz kesinti yaratmaması gereken çağıranların bilinçli olarak `None`
    geçmesi için korunuyor.
    """
    _ensure_db()
    sql = (
        "SELECT recipe_id, ad, kategori, malzemeler_json, hazirlanis, porsiyon, kalori, protein_g, "
        "karbonhidrat_g, yag_g, besin_kaynagi, onaylayan_uzman, besin_detay_json, sodyum_mg, icerik_kaynagi, "
        "potasyum_mg, fosfor_mg, mineral_kaynagi "
        "FROM verified_recipes WHERE aktif = 1"
    )
    params = []
    if kategori:
        sql += " AND kategori = ?"
        params.append(kategori)
    sql += " ORDER BY ad"
    if limit is not None:
        sql += " LIMIT ?"
        params.append(limit)
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(sql, params)
        rows = cursor.fetchall()
    return [
        {
            "recipe_id": row[0],
            "ad": row[1],
            "kategori": row[2],
            "malzemeler_json": row[3],
            "hazirlanis": row[4],
            "porsiyon": row[5],
            "kalori": row[6],
            "protein_g": row[7],
            "karbonhidrat_g": row[8],
            "yag_g": row[9],
            "besin_kaynagi": row[10],
            "onaylayan_uzman": row[11],
            "besin_detay_json": row[12],
            "sodyum_mg": row[13],
            "icerik_kaynagi": row[14],
            "potasyum_mg": row[15],  # NULL = bilinmiyor (0 değil)
            "fosfor_mg": row[16],
            "mineral_kaynagi": row[17],
        }
        for row in rows
    ]
