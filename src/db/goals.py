"""Persistence for computed metabolic targets. Does no arithmetic of its own.

The split is deliberate. `src/quality/metabolic.py` decides what the numbers are
and whether they may exist at all; this module only writes down what it decided,
together with the formula version that produced it. Keeping the calculation out of
the database layer is what makes the clinical gate unit-testable without a
database, and what stops a caller from persisting a target that never went through
the gate.

Biometrics are not stored here. Height, weight, age and declared conditions stay in
`profiles.profil_data` as the single source of truth. Copying them would create a
second one, and the two would drift the first time a user updated their weight --
leaving a stale calorie target on screen, which is a clinical problem rather than a
tidiness problem. The cost of that choice is that a row here can go stale, so
`hedef_gecersizlestir_db` exists and must be called when biometrics change.
"""
from __future__ import annotations

from datetime import datetime
import json
import logging
import sqlite3
from typing import Any

from src.db.core import _ensure_db, get_connection
from src.quality.metabolic import MetabolikHedef

logger = logging.getLogger("healmenu.db.goals")


ONAY_AKTIF = "aktif"
ONAY_ONERI = "oneri"
ONAY_ONAYLANDI = "onaylandi"


def hedef_kaydet_db(
    account_id: str,
    target_key: str,
    hedef: MetabolikHedef,
    conn: sqlite3.Connection = None,
    diyetisyene_bagli: bool = False,
) -> str:
    """Upsert one computed target, blockers included, and return its approval state.

    A refusal is stored, not discarded: `hesaplanabilir=0` plus its reasons is the
    record of why a user was shown a referral instead of a number.

    For a dietitian-linked client the target is only a proposal ("oneri") until the
    dietitian approved exactly this number; a recomputed different number drops
    back to "oneri" on its own.
    """
    _ensure_db()
    simdi = datetime.now().isoformat()
    engel_json = json.dumps(list(hedef.engel_nedenleri), ensure_ascii=False)

    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        onay_durumu = ONAY_AKTIF
        if diyetisyene_bagli:
            row = cursor.execute(
                "SELECT onaylanan_hedef_kcal FROM user_goals WHERE account_id = ? AND target_key = ?",
                (account_id, target_key),
            ).fetchone()
            onaylanan = row[0] if row else None
            onay_durumu = (
                ONAY_ONAYLANDI
                if hedef.hesaplanabilir and onaylanan is not None and onaylanan == hedef.hedef_kcal
                else ONAY_ONERI
            )
        cursor.execute(
            """
            INSERT INTO user_goals (
                account_id, target_key, hedef_kodu, aktivite_duzeyi,
                bmr_kcal, tdee_kcal, hedef_kcal,
                protein_g, karbonhidrat_g, yag_g, makro_profili,
                hesaplanabilir, engel_nedeni_json, formul_versiyonu, updated_at,
                hiz_kodu, hedef_farki_kcal, onay_durumu
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(account_id, target_key) DO UPDATE SET
                hiz_kodu = excluded.hiz_kodu,
                hedef_farki_kcal = excluded.hedef_farki_kcal,
                onay_durumu = excluded.onay_durumu,
                hedef_kodu = excluded.hedef_kodu,
                aktivite_duzeyi = excluded.aktivite_duzeyi,
                bmr_kcal = excluded.bmr_kcal,
                tdee_kcal = excluded.tdee_kcal,
                hedef_kcal = excluded.hedef_kcal,
                protein_g = excluded.protein_g,
                karbonhidrat_g = excluded.karbonhidrat_g,
                yag_g = excluded.yag_g,
                makro_profili = excluded.makro_profili,
                hesaplanabilir = excluded.hesaplanabilir,
                engel_nedeni_json = excluded.engel_nedeni_json,
                formul_versiyonu = excluded.formul_versiyonu,
                updated_at = excluded.updated_at
            """,
            (
                account_id,
                target_key,
                hedef.hedef_kodu,
                hedef.aktivite_duzeyi,
                hedef.bmr_kcal,
                hedef.tdee_kcal,
                hedef.hedef_kcal,
                hedef.protein_g,
                hedef.karbonhidrat_g,
                hedef.yag_g,
                hedef.makro_profili,
                1 if hedef.hesaplanabilir else 0,
                engel_json,
                hedef.formul_versiyonu,
                simdi,
                hedef.hiz_kodu,
                hedef.hedef_farki_kcal,
                onay_durumu,
            ),
        )
        _conn.commit()
    return onay_durumu


def hedef_onayla_db(
    account_id: str,
    target_key: str,
    dietitian_id: str,
    beklenen_hedef_kcal: float,
    conn: sqlite3.Connection = None,
) -> float | None:
    """Diyetisyen yalnız gördüğü sayıyı onaylar: kayıtlı hedef `beklenen_hedef_kcal`
    değilse (arada yeniden hesaplandıysa) hiçbir şey onaylanmaz ve None döner."""
    _ensure_db()
    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            """
            UPDATE user_goals
               SET onaylanan_hedef_kcal = hedef_kcal,
                   onaylayan_dietitian_id = ?,
                   onay_at = ?,
                   onay_durumu = ?
             WHERE account_id = ? AND target_key = ?
               AND hesaplanabilir = 1 AND hedef_kcal = ?
            """,
            (dietitian_id, datetime.now().isoformat(), ONAY_ONAYLANDI, account_id, target_key,
             beklenen_hedef_kcal),
        )
        _conn.commit()
        if cursor.rowcount == 0:
            return None
        row = cursor.execute(
            "SELECT onaylanan_hedef_kcal FROM user_goals WHERE account_id = ? AND target_key = ?",
            (account_id, target_key),
        ).fetchone()
    return row[0] if row else None


def hedef_getir_db(
    account_id: str, target_key: str, conn: sqlite3.Connection = None
) -> dict[str, Any] | None:
    """Read one stored target back, or None when none was ever computed."""
    _ensure_db()

    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(
            """
            SELECT hedef_kodu, aktivite_duzeyi, bmr_kcal, tdee_kcal, hedef_kcal,
                   protein_g, karbonhidrat_g, yag_g, makro_profili,
                   hesaplanabilir, engel_nedeni_json, formul_versiyonu, updated_at,
                   onay_durumu, onaylanan_hedef_kcal
              FROM user_goals
             WHERE account_id = ? AND target_key = ?
            """,
            (account_id, target_key),
        )
        row = cursor.fetchone()

    if not row:
        return None

    try:
        engel_nedenleri = tuple(json.loads(row[10] or "[]"))
    except (TypeError, ValueError):
        # A corrupt reason list must not read as "no blockers" -- that would turn a
        # refusal into an apparent success.
        logger.warning("event=goal_blocker_parse status=failed component=database")
        engel_nedenleri = ("engel_kaydi_okunamadi",)

    hesaplanabilir = bool(row[9]) and not engel_nedenleri
    return {
        "hedef_kodu": row[0],
        "aktivite_duzeyi": row[1],
        "bmr_kcal": row[2],
        "tdee_kcal": row[3],
        "hedef_kcal": row[4],
        "protein_g": row[5],
        "karbonhidrat_g": row[6],
        "yag_g": row[7],
        "makro_profili": row[8],
        "hesaplanabilir": hesaplanabilir,
        "engel_nedenleri": engel_nedenleri,
        "formul_versiyonu": row[11],
        "updated_at": row[12],
        "onay_durumu": row[13],
        "onaylanan_hedef_kcal": row[14],
    }


def hedef_gecersizlestir_db(
    account_id: str, target_key: str | None = None, conn: sqlite3.Connection = None
) -> int:
    """Mark stored targets as no longer valid after the biometrics behind them changed.

    Clears the numbers rather than deleting the row, so a stale target can never be
    served while a fresh one has not been computed. Omit `target_key` to invalidate
    every profile on the account. Returns the number of rows affected.
    """
    _ensure_db()
    simdi = datetime.now().isoformat()
    engel_json = json.dumps(["biyometri_degisti"], ensure_ascii=False)

    sql = """
        UPDATE user_goals
           SET hesaplanabilir = 0,
               engel_nedeni_json = ?,
               bmr_kcal = NULL, tdee_kcal = NULL, hedef_kcal = NULL,
               protein_g = NULL, karbonhidrat_g = NULL, yag_g = NULL,
               updated_at = ?
         WHERE account_id = ?
    """
    params: list[Any] = [engel_json, simdi, account_id]
    if target_key is not None:
        sql += " AND target_key = ?"
        params.append(target_key)

    with get_connection(conn) as _conn:
        cursor = _conn.cursor()
        cursor.execute(sql, params)
        _conn.commit()
        return cursor.rowcount
