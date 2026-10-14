"""Haftalık plandaki öğünlerin durumu: girilmedi / yedim / farkli / yemedim.

"Girilmedi" bir satır değil, satırın yokluğudur. Uyum oranı yalnızca girilmiş
öğünlerden hesaplanır; girilmemiş öğün ne paydaya ne paya girer, ayrı sayılır.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
import hashlib
import json
import secrets
import sqlite3
from typing import Any, Iterable

from src.db.artifacts import artifact_getir, artifact_kaydet, artifact_sil
from src.db.core import _ensure_db, get_connection
from src.saat import simdi

OGUN_DURUMLARI: tuple[str, ...] = ("yedim", "farkli", "yemedim")
_ANA_OGUNLER: tuple[str, ...] = ("breakfast", "lunch", "dinner")


def plan_ref(plan: dict[str, Any]) -> str:
    """Planın günlerinden türetilen kararlı parmak izi; plan yenilenince durumlar taşınmaz."""
    kanonik = json.dumps(plan.get("days") or [], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(kanonik.encode("utf-8")).hexdigest()[:16]


_MAKRO_PLAN_OGUN = {"kahvalti": "breakfast", "ogle": "lunch", "aksam": "dinner"}


def makro_plan_ogunu_mu(makro_ogun: str, plan_ogun: str) -> bool:
    """Takip kartı öğün adı plandaki hangi yuvaya denk gelir: ara_ogun ↔ HERHANGİ bir snack_N."""
    if makro_ogun == "ara_ogun":
        return plan_ogun.startswith("snack_")
    return _MAKRO_PLAN_OGUN.get(makro_ogun) == plan_ogun


def yedim_bu_tarih_icin_mi(updated_at: str | None, tarih: date) -> bool:
    """Plan öğün durumu tarihsizdir (plan_ref + gün indeksi). "Yedim" yalnız, o tarihte ya da en geç 6 gün
    sonrasına kadar işaretlendiyse o TARİH için geçerlidir; geçen haftanın "yedim"i bugünü engellemez."""
    try:
        gun = datetime.fromisoformat(updated_at).date() if updated_at else None
    except ValueError:
        gun = None
    if gun is None:
        return True  # işaret zamanı okunamıyorsa çakışma KAÇIRILMAZ (çift sayım yönünde güvenli)
    return 0 <= (gun - tarih).days < 7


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
                (account_id, target_key, plan_ref, gun, ogun, durum, simdi().isoformat()),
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


_ALT_TURU = "weekly_plan_alt"
ALT_OMRU = timedelta(minutes=30)


def alternatif_sakla(telefon: str, target_key: str, degisimler: list[dict[str, Any]], conn=None) -> str:
    """Güvenlik denetiminden geçmiş alternatifi kısa ömürlü bir kimlikle saklar.
    İstemci yalnız kimliği geri gönderir; öğün içeriği tarayıcıdan asla gelmez."""
    kimlik = secrets.token_urlsafe(16)
    veri = {
        "id": kimlik,
        "bitis": (simdi() + ALT_OMRU).isoformat(),
        "degisen_ogunler": degisimler,
    }
    artifact_kaydet(telefon, target_key, _ALT_TURU, json.dumps(veri, ensure_ascii=False), conn=conn)
    return kimlik


def alternatif_getir(telefon: str, target_key: str, kimlik: str, conn=None) -> list[dict[str, Any]] | None:
    """Kimlik eşleşir ve süresi dolmamışsa değişiklik listesi, aksi halde None."""
    kayit = artifact_getir(telefon, target_key, _ALT_TURU, conn=conn)
    if not kayit:
        return None
    try:
        veri = json.loads(kayit["data_json"])
        gecerli = secrets.compare_digest(str(veri["id"]), kimlik) and veri["bitis"] > simdi().isoformat()
    except (TypeError, ValueError, KeyError):
        return None
    return veri["degisen_ogunler"] if gecerli else None


def alternatif_sil(telefon: str, target_key: str, conn=None) -> None:
    artifact_sil(telefon, target_key, _ALT_TURU, conn=conn)


def plan_ogun_degistir(plan: dict[str, Any], gun: int, degisimler: list[dict[str, Any]]) -> list[str]:
    """Planın `gun` gününde adı `eski` olan yuvaları yeni öğünle değiştirir (yerinde).

    Görünen ad ile `meal_details` birlikte gider: yalnız biri yazılırsa sonraki güvenlik
    denetimi eski malzeme listesine karşı koşar. Değişen yuva anahtarlarını döner.
    """
    days = plan.get("days") or []
    if not (0 <= gun < len(days)) or not isinstance(days[gun], dict):
        return []
    day = days[gun]
    degisen: list[str] = []
    for d in degisimler:
        eski, yeni, malz = d["eski"], d["yeni"], list(d.get("ingredients") or [])
        detay = {"name": yeni, "ingredients": malz}
        for yuva in plan_ogun_yuvalari({"days": [day]}):
            if yuva["ad"] != eski or yuva["ogun"] in degisen:
                continue
            ogun = yuva["ogun"]
            if ogun.startswith("snack_"):
                i = int(ogun[6:])
                day["snacks"][i] = yeni
                sd = day.setdefault("snack_details", [])
                sd.extend({} for _ in range(i + 1 - len(sd)))
                sd[i] = detay
            else:
                day[ogun] = yeni
                day.setdefault("meal_details", {})[ogun] = detay
            degisen.append(ogun)
    return degisen


def ogun_durumlarini_tasi_db(
    account_id: str,
    target_key: str,
    eski_ref: str,
    yeni_ref: str,
    degisen_yuvalar: Iterable[tuple[int, str]],
    conn: sqlite3.Connection = None,
) -> None:
    """Öğün değişince plan parmak izi değişir. Değişen yuvaların işareti silinir (eski işaret
    yeni yemeğe ait değil; satır yok = girilmedi), diğerleri yeni parmak izine taşınır."""
    _ensure_db()
    with get_connection(conn) as _conn:
        for gun, ogun in degisen_yuvalar:
            _conn.execute(
                "DELETE FROM meal_status WHERE account_id = ? AND target_key = ? "
                "AND plan_ref = ? AND gun = ? AND ogun = ?",
                (account_id, target_key, eski_ref, gun, ogun),
            )
        if eski_ref != yeni_ref:
            _conn.execute(
                "UPDATE OR REPLACE meal_status SET plan_ref = ? "
                "WHERE account_id = ? AND target_key = ? AND plan_ref = ?",
                (yeni_ref, account_id, target_key, eski_ref),
            )
        _conn.commit()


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
