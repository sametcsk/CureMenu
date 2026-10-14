"""Günlük beslenme bütçesi tabloları (Görev 23a): kalemler, öneriler, porsiyon oranları, alışkanlıklar, diyetisyen sınırları.

Burada iş kuralı YOK: yalnız parametreli okuma/yazma. Kurallar `src/budget/` altındadır.
"""
from __future__ import annotations

from datetime import date
import json
import secrets
import sqlite3
from typing import Any

from src.db.core import _ensure_db, get_connection
from src.privacy.redaction import redact_text
from src.saat import simdi

PORSIYON_ALT_SINIRI = 0.70  # ürün kararı: porsiyon en fazla %30 küçültülür (DB CHECK'i de aynısını zorlar)


def _simdi() -> str:
    return simdi().isoformat()


# ── Eklenen kalemler (atıştırmalık / plan dışı) ──
def kalem_ekle_db(account_id: str, target_key: str, tarih: str, ad: str, kalori: float | None,
                  sodyum_mg: float | None, yaklasik: bool, kaynak: str, conn: sqlite3.Connection = None,
                  potasyum_mg: float | None = None, fosfor_mg: float | None = None, besin_kaynagi: str | None = None) -> int:
    _ensure_db()
    with get_connection(conn) as _conn:
        cur = _conn.execute(
            "INSERT INTO budget_items (account_id, target_key, tarih, ad, kalori, sodyum_mg, yaklasik, kaynak, created_at, "
            "potasyum_mg, fosfor_mg, besin_kaynagi) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (account_id, target_key, tarih, redact_text(ad or ""), kalori, sodyum_mg, int(bool(yaklasik)), kaynak, _simdi(),
             potasyum_mg, fosfor_mg, besin_kaynagi),
        )
        _conn.commit()
        return int(cur.lastrowid)


def kalemler_getir_db(account_id: str, target_key: str, tarih: str, conn: sqlite3.Connection = None) -> list[dict[str, Any]]:
    _ensure_db()
    with get_connection(conn) as _conn:
        rows = _conn.execute(
            "SELECT id, ad, kalori, sodyum_mg, yaklasik, kaynak, potasyum_mg, fosfor_mg, besin_kaynagi FROM budget_items "
            "WHERE account_id = ? AND target_key = ? AND tarih = ? ORDER BY id",
            (account_id, target_key, tarih),
        ).fetchall()
    return [{"id": r[0], "ad": r[1], "kalori": r[2], "sodyum_mg": r[3], "yaklasik": bool(r[4]), "kaynak": r[5],
             "potasyum_mg": r[6], "fosfor_mg": r[7], "besin_kaynagi": r[8]} for r in rows]


# ── Öneriler ──
def oneri_kaydet_db(account_id: str, target_key: str, tarih: str, plan_ref: str | None, tur: str,
                    payload: dict[str, Any], son_gecerlilik_at: str, conn: sqlite3.Connection = None) -> str:
    _ensure_db()
    oneri_id = secrets.token_urlsafe(16)
    with get_connection(conn) as _conn:
        _conn.execute(
            "INSERT INTO budget_suggestions (oneri_id, account_id, target_key, tarih, plan_ref, tur, payload_json, "
            "olusturma_at, son_gecerlilik_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (oneri_id, account_id, target_key, tarih, plan_ref, tur, json.dumps(payload, ensure_ascii=False),
             _simdi(), son_gecerlilik_at),
        )
        _conn.commit()
    return oneri_id


def oneri_getir_db(account_id: str, oneri_id: str, conn: sqlite3.Connection = None) -> dict[str, Any] | None:
    """Yalnız sahibinin önerisi: başka hesabın id'si bulunamaz."""
    _ensure_db()
    with get_connection(conn) as _conn:
        r = _conn.execute(
            "SELECT oneri_id, target_key, tarih, plan_ref, tur, payload_json, durum, olusturma_at, son_gecerlilik_at "
            "FROM budget_suggestions WHERE account_id = ? AND oneri_id = ?",
            (account_id, oneri_id),
        ).fetchone()
    if r is None:
        return None
    return {"oneri_id": r[0], "target_key": r[1], "tarih": r[2], "plan_ref": r[3], "tur": r[4],
            "payload": json.loads(r[5]), "durum": r[6], "olusturma_at": r[7], "son_gecerlilik_at": r[8]}


def oneri_uygulandi_isaretle_db(account_id: str, oneri_id: str, conn: sqlite3.Connection = None) -> bool:
    """Atomik "bekliyor -> uygulandi". İkinci çağrı False döner (tekrar uygulanamaz)."""
    _ensure_db()
    with get_connection(conn) as _conn:
        cur = _conn.execute(
            "UPDATE budget_suggestions SET durum = 'uygulandi', uygulama_at = ? "
            "WHERE account_id = ? AND oneri_id = ? AND durum = 'bekliyor'",
            (_simdi(), account_id, oneri_id),
        )
        _conn.commit()
        return cur.rowcount == 1


# ── Porsiyon oranları (plan slotuna bağlı) ──
def porsiyon_yaz_db(account_id: str, target_key: str, plan_ref: str, gun: int, ogun: str, oran: float, tarih: str,
                    conn: sqlite3.Connection = None) -> None:
    """Onaylı porsiyon oranı YALNIZ o tarih için (ertesi haftanın aynı günü %100 başlar)."""
    if not PORSIYON_ALT_SINIRI <= oran <= 1.0:
        raise ValueError("porsiyon_orani_aralik_disi")
    date.fromisoformat(tarih)  # geçersiz tarih yazılmaz
    _ensure_db()
    with get_connection(conn) as _conn:
        if oran >= 1.0:  # 1.0 = varsayılan: satırı tutmak yerine sil
            _conn.execute(
                "DELETE FROM budget_portions WHERE account_id = ? AND target_key = ? AND plan_ref = ? AND tarih = ? AND ogun = ?",
                (account_id, target_key, plan_ref, tarih, ogun),
            )
        else:
            _conn.execute(
                "INSERT INTO budget_portions (account_id, target_key, plan_ref, gun, ogun, oran, updated_at, tarih, tarih_kaynagi) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'isaret') ON CONFLICT(account_id, target_key, plan_ref, tarih, ogun) "
                "DO UPDATE SET gun = excluded.gun, oran = excluded.oran, updated_at = excluded.updated_at",
                (account_id, target_key, plan_ref, gun, ogun, round(oran, 4), _simdi(), tarih),
            )
        _conn.commit()


def porsiyonlar_getir_db(account_id: str, target_key: str, plan_ref: str, tarih: str,
                         conn: sqlite3.Connection = None) -> dict[tuple[int, str], float]:
    """O TARİHİN onaylı oranları; tarihsiz eski kayıtlar hesaba girmez."""
    _ensure_db()
    with get_connection(conn) as _conn:
        rows = _conn.execute(
            "SELECT gun, ogun, oran FROM budget_portions WHERE account_id = ? AND target_key = ? AND plan_ref = ? AND tarih = ?",
            (account_id, target_key, plan_ref, tarih),
        ).fetchall()
    return {(r[0], r[1]): r[2] for r in rows}


# ── Alışkanlıklar ──
def aliskanlik_ekle_db(account_id: str, target_key: str, ad: str, kalori: float | None, sodyum_mg: float | None,
                       saat_dilimi: str, siklik: str, conn: sqlite3.Connection = None) -> str:
    _ensure_db()
    habit_id = secrets.token_urlsafe(12)
    simdi = _simdi()
    with get_connection(conn) as _conn:
        _conn.execute(
            "INSERT INTO budget_habits (habit_id, account_id, target_key, ad, kalori, sodyum_mg, saat_dilimi, siklik, onay_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (habit_id, account_id, target_key, redact_text(ad or ""), kalori, sodyum_mg, saat_dilimi, siklik, simdi, simdi),
        )
        _conn.commit()
    return habit_id


def aliskanliklar_getir_db(account_id: str, target_key: str, conn: sqlite3.Connection = None) -> list[dict[str, Any]]:
    _ensure_db()
    with get_connection(conn) as _conn:
        rows = _conn.execute(
            "SELECT habit_id, ad, kalori, sodyum_mg, saat_dilimi, siklik, onay_at FROM budget_habits "
            "WHERE account_id = ? AND target_key = ? ORDER BY created_at, habit_id",
            (account_id, target_key),
        ).fetchall()
    return [{"habit_id": r[0], "ad": r[1], "kalori": r[2], "sodyum_mg": r[3], "saat_dilimi": r[4],
             "siklik": r[5], "onay_at": r[6]} for r in rows]


def aliskanlik_sil_db(account_id: str, habit_id: str, conn: sqlite3.Connection = None) -> bool:
    _ensure_db()
    with get_connection(conn) as _conn:
        cur = _conn.execute("DELETE FROM budget_habits WHERE account_id = ? AND habit_id = ?", (account_id, habit_id))
        _conn.commit()
        return cur.rowcount == 1


def butce_uye_verisini_sil_db(account_id: str, target_key: str, conn: sqlite3.Connection = None) -> None:
    """Aile üyesi silinince o kişinin bütçe verisi de gider (KVKK: sahipsiz sağlık verisi kalmaz)."""
    _ensure_db()
    with get_connection(conn) as _conn:
        for tablo in ("budget_items", "budget_suggestions", "budget_portions", "budget_habits", "budget_overrides"):
            _conn.execute(f"DELETE FROM {tablo} WHERE account_id = ? AND target_key = ?", (account_id, target_key))
        _conn.commit()


# ── Diyetisyen sınır geçersiz kılmaları (bu görevde yalnız veri modeli; ekran yok) ──
def override_yaz_db(account_id: str, target_key: str, alan: str, deger: float, dietitian_id: str,
                    conn: sqlite3.Connection = None) -> None:
    _ensure_db()
    with get_connection(conn) as _conn:
        _conn.execute(
            "INSERT INTO budget_overrides (account_id, target_key, alan, deger, dietitian_id, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(account_id, target_key, alan) DO UPDATE SET "
            "deger = excluded.deger, dietitian_id = excluded.dietitian_id, created_at = excluded.created_at",
            (account_id, target_key, alan, deger, dietitian_id, _simdi()),
        )
        _conn.commit()


def override_getir_db(account_id: str, target_key: str, conn: sqlite3.Connection = None) -> dict[str, float]:
    _ensure_db()
    with get_connection(conn) as _conn:
        rows = _conn.execute(
            "SELECT alan, deger FROM budget_overrides WHERE account_id = ? AND target_key = ?",
            (account_id, target_key),
        ).fetchall()
    return {r[0]: float(r[1]) for r in rows}


def oneri_isaretini_geri_al_db(account_id: str, oneri_id: str, conn: sqlite3.Connection = None) -> None:
    """Uygulama yarıda hata verirse öneriyi tekrar "bekliyor" yapar (kullanıcı yeniden deneyebilsin)."""
    _ensure_db()
    with get_connection(conn) as _conn:
        _conn.execute(
            "UPDATE budget_suggestions SET durum = 'bekliyor', uygulama_at = NULL WHERE account_id = ? AND oneri_id = ?",
            (account_id, oneri_id),
        )
        _conn.commit()
