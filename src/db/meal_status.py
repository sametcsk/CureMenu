"""Haftalık plandaki öğünlerin durumu: girilmedi / yedim / farkli / yemedim.

"Girilmedi" bir satır değil, satırın yokluğudur. Uyum oranı yalnızca girilmiş
öğünlerden hesaplanır; girilmemiş öğün ne paydaya ne paya girer, ayrı sayılır.
"""
from __future__ import annotations

from datetime import datetime
import hashlib
import json
import sqlite3
from typing import Any, Iterable

from src.db.core import _ensure_db, get_connection

OGUN_DURUMLARI: tuple[str, ...] = ("yedim", "farkli", "yemedim")
_ANA_OGUNLER: tuple[str, ...] = ("breakfast", "lunch", "dinner")


def plan_ref(plan: dict[str, Any]) -> str:
    """Planın günlerinden türetilen kararlı parmak izi; plan yenilenince durumlar taşınmaz."""
    kanonik = json.dumps(plan.get("days") or [], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(kanonik.encode("utf-8")).hexdigest()[:16]


def plan_ogun_yuvalari(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Plandaki her işaretlenebilir öğün. Anahtarlar sabit değil, plandan okunur:
    `meal_details` (yoksa düz öğün alanları) + her ara öğün için `snack_<i>`."""
    yuvalar: list[dict[str, Any]] = []
    for gun, day in enumerate(plan.get("days") or []):
        if not isinstance(day, dict):
            continue
        detaylar = day.get("meal_details") if isinstance(day.get("meal_details"), dict) else {}
        anahtarlar = list(detaylar) or [k for k in _ANA_OGUNLER if isinstance(day.get(k), str)]
        for ogun in anahtarlar:
            detay = detaylar.get(ogun) if isinstance(detaylar.get(ogun), dict) else {}
            yuvalar.append({
                "gun": gun,
                "ogun": ogun,
                "ad": str(detay.get("name") or day.get(ogun) or ""),
                "malzemeler": [str(m) for m in detay.get("ingredients") or []],
            })
        snack_detaylari = day.get("snack_details") if isinstance(day.get("snack_details"), list) else []
        for i, ad in enumerate(day.get("snacks") or []):
            detay = snack_detaylari[i] if i < len(snack_detaylari) and isinstance(snack_detaylari[i], dict) else {}
            yuvalar.append({
                "gun": gun,
                "ogun": f"snack_{i}",
                "ad": str(detay.get("name") or ad or ""),
                "malzemeler": [str(m) for m in detay.get("ingredients") or []],
            })
    return yuvalar


def ogun_durumu_kaydet_db(
    account_id: str,
    target_key: str,
    plan_ref: str,
    gun: int,
    ogun: str,
    durum: str | None,
    conn: sqlite3.Connection = None,
) -> None:
    """Bir öğünün durumunu yazar. `durum=None` öğünü "girilmedi"ye geri döndürür."""
    if durum is not None and durum not in OGUN_DURUMLARI:
        raise ValueError("gecersiz_ogun_durumu")
    _ensure_db()
    with get_connection(conn) as _conn:
        if durum is None:
            _conn.execute(
                "DELETE FROM meal_status WHERE account_id = ? AND target_key = ? "
                "AND plan_ref = ? AND gun = ? AND ogun = ?",
                (account_id, target_key, plan_ref, gun, ogun),
            )
        else:
            _conn.execute(
                """
                INSERT INTO meal_status (account_id, target_key, plan_ref, gun, ogun, durum, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(account_id, target_key, plan_ref, gun, ogun) DO UPDATE SET
                    durum = excluded.durum,
                    updated_at = excluded.updated_at
                """,
                (account_id, target_key, plan_ref, gun, ogun, durum, datetime.now().isoformat()),
            )
        _conn.commit()


def ogun_durumlari_getir_db(
    account_id: str,
    target_key: str,
    plan_ref: str,
    conn: sqlite3.Connection = None,
) -> list[dict[str, Any]]:
    """Bir plana ait girilmiş öğün durumlarını döner (girilmemişler listede yoktur)."""
    _ensure_db()
    with get_connection(conn) as _conn:
        rows = _conn.execute(
            "SELECT gun, ogun, durum, updated_at FROM meal_status "
            "WHERE account_id = ? AND target_key = ? AND plan_ref = ? ORDER BY gun, ogun",
            (account_id, target_key, plan_ref),
        ).fetchall()
    return [{"gun": r[0], "ogun": r[1], "durum": r[2], "updated_at": r[3]} for r in rows]


def uyum_ozeti(durumlar: Iterable[dict[str, Any]], toplam_ogun: int) -> dict[str, Any]:
    """Dört ayrı sayaç ve uyum oranı. Uyum = yedim / (yedim + farkli + yemedim).

    Hiç girilmiş öğün yoksa uyum `None`dur, 0 değil: veri yokluğu başarısızlık değildir.
    """
    sayac = {d: 0 for d in OGUN_DURUMLARI}
    for kayit in durumlar:
        if kayit.get("durum") in sayac:
            sayac[kayit["durum"]] += 1
    girilen = sum(sayac.values())
    return {
        **sayac,
        "girilmedi": max(toplam_ogun - girilen, 0),
        "uyum": round(sayac["yedim"] / girilen, 3) if girilen else None,
    }
