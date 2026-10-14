"""Haftalık plandaki öğünlerin durumu: girilmedi / yedim / farkli / yemedim.

"Girilmedi" bir satır değil, satırın yokluğudur. Uyum oranı yalnızca girilmiş
öğünlerden hesaplanır; girilmemiş öğün ne paydaya ne paya girer, ayrı sayılır.

Görev 23c: her işaret gerçek bir TARİH taşır (aynı plan günü ertesi hafta yeni satırdır) ve
"yedim" anında öğünün besin değerleri satıra KOPYALANIR; plan sonradan değişse de geçmiş gün
değişmez. `tarih_kaynagi`: 'isaret' (işaret anında), 'turetilen' (göç betiği), 'eski_kayit'
(tarih bilinmiyor: tarihli hesaplara girmez).
"""
from __future__ import annotations

from datetime import date, timedelta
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


def besin_kopyasi(deger: dict[str, Any]) -> dict[str, Any]:
    """`ogun_degerleri` satırından "yedim" anı kopyası. Bilinmeyen değer None kalır (0 DEĞİL) ve bayrakta adıyla durur."""
    sayilar = {"kcal": deger.get("kalori"), "sodyum_mg": deger.get("sodyum_mg"),
               "potasyum_mg": deger.get("potasyum_mg"), "fosfor_mg": deger.get("fosfor_mg")}
    bayraklar = {
        "dogrulanmis_tarif": bool(deger.get("dogrulanmis_tarif")),
        "yaklasik": bool(deger.get("yaklasik")),
        "bilinmiyor": [k for k, v in sayilar.items() if v is None],
        "sodyum_alt_sinir_mg": deger.get("sodyum_alt_sinir_mg"),
    }
    return {
        **sayilar,
        "ogun_adi": deger.get("ad"),
        "besin_bayraklari_json": json.dumps(bayraklar, ensure_ascii=False, sort_keys=True),
        "tarif_ref": deger.get("recipe_id"),
        "besin_kaynagi": deger.get("besin_kaynagi"),
        "porsiyon_orani": deger.get("porsiyon_orani"),
    }


def kopya_degerleri(satir: dict[str, Any]) -> dict[str, Any] | None:
    """Satırdaki kopyayı `ogun_degerleri` biçimine çevirir; kopya yoksa None (çağıran karar verir)."""
    if not satir.get("besin_bayraklari_json"):
        return None
    try:
        bayraklar = json.loads(satir["besin_bayraklari_json"])
    except (TypeError, ValueError):
        bayraklar = {}
    return {
        "ad": satir.get("ogun_adi") or "",
        "porsiyon_orani": satir.get("porsiyon_orani"),
        "recipe_id": satir.get("tarif_ref"),
        "kalori": satir.get("kcal"),
        "sodyum_mg": satir.get("sodyum_mg"),
        "potasyum_mg": satir.get("potasyum_mg"),
        "fosfor_mg": satir.get("fosfor_mg"),
        "sodyum_alt_sinir_mg": bayraklar.get("sodyum_alt_sinir_mg"),
        "yaklasik": bool(bayraklar.get("yaklasik")),
        "dogrulanmis_tarif": bool(bayraklar.get("dogrulanmis_tarif")),
        "besin_kaynagi": satir.get("besin_kaynagi"),
    }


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
    tarih: str,
    kopya: dict[str, Any] | None = None,
    conn: sqlite3.Connection = None,
) -> None:
    """Bir öğünün o TARİHTEKİ durumunu yazar. `durum=None` öğünü "girilmedi"ye geri döndürür.

    `kopya` (`besin_kopyasi`) yalnız "yedim"de saklanır; farkli/yemedim besin taşımaz."""
    if durum is not None and durum not in OGUN_DURUMLARI:
        raise ValueError("gecersiz_ogun_durumu")
    date.fromisoformat(tarih)  # geçersiz tarih yazılmaz
    _ensure_db()
    with get_connection(conn) as _conn:
        if durum is None:
            _conn.execute(
                "DELETE FROM meal_status WHERE account_id = ? AND target_key = ? "
                "AND plan_ref = ? AND tarih = ? AND ogun = ?",
                (account_id, target_key, plan_ref, tarih, ogun),
            )
        else:
            k = (kopya or {}) if durum == "yedim" else {}
            _conn.execute(
                """
                INSERT INTO meal_status (account_id, target_key, plan_ref, gun, ogun, durum, updated_at,
                    tarih, tarih_kaynagi, ogun_adi, kcal, sodyum_mg, potasyum_mg, fosfor_mg,
                    besin_bayraklari_json, tarif_ref, besin_kaynagi, porsiyon_orani)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'isaret', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(account_id, target_key, plan_ref, tarih, ogun) DO UPDATE SET
                    gun = excluded.gun, durum = excluded.durum, updated_at = excluded.updated_at,
                    tarih_kaynagi = excluded.tarih_kaynagi, ogun_adi = excluded.ogun_adi,
                    kcal = excluded.kcal, sodyum_mg = excluded.sodyum_mg, potasyum_mg = excluded.potasyum_mg,
                    fosfor_mg = excluded.fosfor_mg, besin_bayraklari_json = excluded.besin_bayraklari_json,
                    tarif_ref = excluded.tarif_ref, besin_kaynagi = excluded.besin_kaynagi,
                    porsiyon_orani = excluded.porsiyon_orani
                """,
                (account_id, target_key, plan_ref, gun, ogun, durum, simdi().isoformat(), tarih,
                 k.get("ogun_adi"), k.get("kcal"), k.get("sodyum_mg"), k.get("potasyum_mg"), k.get("fosfor_mg"),
                 k.get("besin_bayraklari_json"), k.get("tarif_ref"), k.get("besin_kaynagi"), k.get("porsiyon_orani")),
            )
        _conn.commit()


def ogun_durumlari_getir_db(
    account_id: str,
    target_key: str,
    plan_ref: str,
    conn: sqlite3.Connection = None,
) -> list[dict[str, Any]]:
    """Bir plana ait girilmiş öğün durumlarını döner (girilmemişler listede yoktur; tüm tarihler)."""
    return _satirlar("plan_ref = ?", (account_id, target_key, plan_ref), conn)


def tarihli_durumlar_getir_db(
    account_id: str,
    target_key: str,
    tarih: str,
    conn: sqlite3.Connection = None,
) -> list[dict[str, Any]]:
    """O TARİHİN işaretleri, hangi plandan olursa olsun (plan yeniden üretilse de geçmiş görünür)."""
    return _satirlar("tarih = ?", (account_id, target_key, tarih), conn)


_SATIR_KOLONLARI = ("id", "plan_ref", "gun", "ogun", "durum", "updated_at", "tarih", "tarih_kaynagi", "ogun_adi",
                    "kcal", "sodyum_mg", "potasyum_mg", "fosfor_mg", "besin_bayraklari_json", "tarif_ref",
                    "besin_kaynagi", "porsiyon_orani")


def _satirlar(kosul: str, parametreler: tuple, conn: sqlite3.Connection | None) -> list[dict[str, Any]]:
    _ensure_db()
    with get_connection(conn) as _conn:
        rows = _conn.execute(
            f"SELECT {', '.join(_SATIR_KOLONLARI)} FROM meal_status "
            f"WHERE account_id = ? AND target_key = ? AND {kosul} ORDER BY tarih, gun, ogun, id",
            parametreler,
        ).fetchall()
    return [dict(zip(_SATIR_KOLONLARI, r)) for r in rows]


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
    degisen_yuvalar: Iterable[tuple[int, str, str]],
    conn: sqlite3.Connection = None,
) -> None:
    """Öğün değişince plan parmak izi değişir. `degisen_yuvalar`: (gun, ogun, aktif döngü tarihi).

    Değişen yuvanın yalnız AKTİF DÖNGÜ TARİHİNDEKİ işareti silinir (o gün artık yeni yemek var;
    satır yok = girilmedi). O yuvanın geçmiş tarihli işaretleri SİLİNMEZ ve eski parmak izinde
    kalır: kendi besin kopyalarıyla doğru kalırlar, yeni yemeğe bağlanmazlar. Diğer işaretler yeni
    parmak izine taşınır."""
    degisen = list(degisen_yuvalar)
    _ensure_db()
    with get_connection(conn) as _conn:
        for gun, ogun, tarih in degisen:
            _conn.execute(
                "DELETE FROM meal_status WHERE account_id = ? AND target_key = ? "
                "AND plan_ref = ? AND gun = ? AND ogun = ? AND tarih = ?",
                (account_id, target_key, eski_ref, gun, ogun, tarih),
            )
        if eski_ref != yeni_ref:
            haric = " ".join("AND NOT (gun = ? AND ogun = ?)" for _ in degisen)
            _conn.execute(
                "UPDATE OR REPLACE meal_status SET plan_ref = ? "
                f"WHERE account_id = ? AND target_key = ? AND plan_ref = ? {haric}",
                (yeni_ref, account_id, target_key, eski_ref, *[x for g, o, _ in degisen for x in (g, o)]),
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
