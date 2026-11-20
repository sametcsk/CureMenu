"""Hastalık bazlı günlük besin sınırları (Görev 23a): sabit tablo + diyetisyen geçersiz kılma.

Deterministik: LLM yok, sayı üretimi yok. Tablo `daily_limits.json`'dan gelir ve açılışta doğrulanır
(fail-closed): bilinmeyen alan, negatif değer veya kaynaksız değer varsa yükleme hata verir.
Öncelik: diyetisyen > hastalık tablosu > varsayılan. Birden fazla hastalıkta her alan için EN SIKI değer.
"""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from src.rules.registry import RuleRegistryError, load_food_constraint_registry

DAILY_LIMITS_PATH = Path(__file__).resolve().parent / "daily_limits.json"

_DEGERLI_ALANLAR = ("sodyum_mg_ust", "eklenmis_seker_kcal_yuzdesi", "potasyum_mg_ust")
_UST_ANAHTARLAR = {
    "schema_version", "durum", "aciklama", "kaynaklar", "birimler", "varsayilan", "hastaliklar", "ek_takma_adlar",
}
_GECERLI_DURUMLAR = ("taslak_diyetisyen_onayi_bekliyor", "diyetisyen_onayli")
# Makul klinik üst sınırlar: bunun ötesi veri hatasıdır (fail-closed).
_UST_SINIR = {
    "sodyum_mg_ust": 10000.0,
    "eklenmis_seker_kcal_yuzdesi": 100.0,
    "eklenmis_seker_g_ust": 1000.0,
    "potasyum_mg_ust": 10000.0,
}
_KCAL_ARALIK = (500.0, 6000.0)
_HASTALIK_ANAHTARLARI = set(_DEGERLI_ALANLAR) | {"not"}
_OVERRIDE_ALANLARI = ("sodyum_mg_ust", "eklenmis_seker_g_ust", "potasyum_mg_ust")
_SEKER_KCAL_PER_G = 4.0

KAYNAK_DIYETISYEN = "diyetisyen"


def _sayi_mi(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


_TR_KATLA = str.maketrans({"İ": "i", "I": "ı", "ı": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g", "ü": "u", "Ü": "u",
                           "ö": "o", "Ö": "o", "ç": "c", "Ç": "c"})


def katla(metin: Any) -> str:
    """Türkçe harf katlama: büyük/küçük harf ve diakritik farkı eşleşmeyi bozmaz ("HİPERTANSİYON" = "hipertansiyon")."""
    return str(metin or "").translate(_TR_KATLA).casefold().strip()


def _deger_dogrula(yol: str, value: Any, kaynaklar: dict[str, Any], alan: str) -> None:
    if value is None:
        return
    if not isinstance(value, dict) or not {"deger", "kaynak"} <= set(value) <= {"deger", "kaynak", "onaylayan", "onay_notu"}:
        raise RuleRegistryError(f"daily_limits: {yol} must be null or {{deger, kaynak[, onaylayan, onay_notu]}}")
    if "onaylayan" in value and (not isinstance(value["onaylayan"], str) or not value["onaylayan"].strip()):
        raise RuleRegistryError(f"daily_limits: {yol}.onaylayan must be non-empty text")
    if not _sayi_mi(value["deger"]) or not 0 < value["deger"] <= _UST_SINIR[alan]:
        raise RuleRegistryError(f"daily_limits: {yol}.deger must be a finite number in (0, {_UST_SINIR[alan]}]")
    if value["kaynak"] not in kaynaklar:
        raise RuleRegistryError(f"daily_limits: {yol} has unknown/missing kaynak")


def gunluk_sinir_tablosu_dogrula(raw: Any, bilinen_hastaliklar: set[str]) -> dict[str, Any]:
    """Tabloyu doğrular (fail-closed). Hata varsa RuleRegistryError: uygulama açılmaz."""
    if not isinstance(raw, dict) or raw.get("schema_version") != 1:
        raise RuleRegistryError("daily_limits: unsupported schema_version")
    if set(raw) - _UST_ANAHTARLAR:
        raise RuleRegistryError(f"daily_limits: unknown top-level keys {sorted(set(raw) - _UST_ANAHTARLAR)}")
    if raw.get("durum") not in _GECERLI_DURUMLAR:
        raise RuleRegistryError("daily_limits: durum must be one of " + ", ".join(_GECERLI_DURUMLAR))
    kaynaklar = raw.get("kaynaklar")
    if not isinstance(kaynaklar, dict) or not kaynaklar:
        raise RuleRegistryError("daily_limits: kaynaklar missing")
    if any(not isinstance(v, str) or not v.strip() for v in kaynaklar.values()):
        raise RuleRegistryError("daily_limits: kaynaklar values must be non-empty text")
    varsayilan = raw.get("varsayilan")
    if not isinstance(varsayilan, dict) or set(varsayilan) != set(_DEGERLI_ALANLAR):
        raise RuleRegistryError("daily_limits: varsayilan must define exactly the limit fields")
    for alan, deger in varsayilan.items():
        _deger_dogrula(f"varsayilan.{alan}", deger, kaynaklar, alan)
    if varsayilan["sodyum_mg_ust"] is None or varsayilan["eklenmis_seker_kcal_yuzdesi"] is None:
        raise RuleRegistryError("daily_limits: varsayilan sodyum and seker cannot be null")
    hastaliklar = raw.get("hastaliklar")
    if not isinstance(hastaliklar, dict):
        raise RuleRegistryError("daily_limits: hastaliklar missing")
    for kod, giris in hastaliklar.items():
        if kod not in bilinen_hastaliklar:
            raise RuleRegistryError(f"daily_limits: unknown condition code {kod!r}")
        if not isinstance(giris, dict) or set(giris) - _HASTALIK_ANAHTARLARI:
            raise RuleRegistryError(f"daily_limits: {kod} has unknown fields")
        for alan in _DEGERLI_ALANLAR:
            if alan in giris:
                _deger_dogrula(f"hastaliklar.{kod}.{alan}", giris[alan], kaynaklar, alan)
        if "not" in giris and not isinstance(giris["not"], str):
            raise RuleRegistryError(f"daily_limits: {kod}.not must be text")
    takma = raw.get("ek_takma_adlar", {})
    if not isinstance(takma, dict) or set(takma) - bilinen_hastaliklar:
        raise RuleRegistryError("daily_limits: ek_takma_adlar must map known condition codes")
    for kod, adlar in takma.items():
        if not isinstance(adlar, list) or any(not isinstance(a, str) or not a.strip() for a in adlar):
            raise RuleRegistryError(f"daily_limits: ek_takma_adlar.{kod} must be a list of text")
    return raw


def _sabit_reddet(adi: str) -> None:
    raise RuleRegistryError(f"daily_limits: {adi} literal is not allowed")


@lru_cache(maxsize=1)
def yukle_gunluk_sinirlar() -> dict[str, Any]:
    try:
        raw = json.loads(DAILY_LIMITS_PATH.read_text(encoding="utf-8"), parse_constant=_sabit_reddet)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuleRegistryError(f"daily_limits unreadable: {exc}") from exc
    bilinen = set(load_food_constraint_registry().get("condition_aliases", {}))
    return gunluk_sinir_tablosu_dogrula(raw, bilinen)


def _hastalik_eslesmesi(hastaliklar: list[str] | None) -> tuple[list[str], list[str]]:
    """(kodlar, çözülemeyen metinler). Registry takma adları + tablodaki `ek_takma_adlar` (KBH, DM, HT ...)."""
    aliaslar = {k: list(v) for k, v in load_food_constraint_registry().get("condition_aliases", {}).items()}
    for kod, ek in yukle_gunluk_sinirlar().get("ek_takma_adlar", {}).items():
        aliaslar.setdefault(kod, []).extend(ek)
    kodlar: list[str] = []
    cozulemeyen: list[str] = []
    for metin in hastaliklar or []:
        temiz = katla(metin)
        if not temiz:
            continue
        bulundu = False
        for kod, terimler in aliaslar.items():
            if any(re.search(rf"(?<!\w){re.escape(katla(t))}(?!\w)", temiz) for t in terimler):
                bulundu = True
                if kod not in kodlar:
                    kodlar.append(kod)
        if not bulundu:
            cozulemeyen.append(str(metin))
    return kodlar, cozulemeyen


def hastalik_kodlari(hastaliklar: list[str] | None) -> list[str]:
    """Profil metinlerini hastalık kodlarına çözer (sıra korunur, tekrar yok).

    Eşleşme Türkçe katlamalı ve kelime sınırlıdır; bilerek geniştir ("düşük tansiyon" hipertansiyona
    düşebilir): yanlış pozitif yalnız sınırı SIKILAŞTIRIR. Yanlış negatife karşı çözülemeyen metinler
    `gunluk_sinirlari_coz` sonucunda `cozulemeyen_hastaliklar` olarak AÇIKÇA döner (sessiz varsayılan yok).
    """
    return _hastalik_eslesmesi(hastaliklar)[0]


def _en_siki(adaylar: list[tuple[float, str, str, bool]]) -> tuple[float, str, str, bool] | None:
    # Eşit değerde onaysız aday kazanır: onaylı bir değer, aynı değerdeki taslak değerin taslak etiketini kaldırmaz.
    return min(adaylar, key=lambda a: (a[0], a[3])) if adaylar else None


def _override_dogrula(override: dict[str, Any] | None) -> dict[str, float]:
    sonuc: dict[str, float] = {}
    for alan, deger in (override or {}).items():
        if alan not in _OVERRIDE_ALANLARI:
            raise ValueError(f"bilinmeyen override alanı: {alan}")
        if not _sayi_mi(deger) or not 0 < deger <= _UST_SINIR[alan]:
            raise ValueError(f"override değeri sonlu bir sayı ve (0, {_UST_SINIR[alan]}] içinde olmalı: {alan}")
        sonuc[alan] = float(deger)
    return sonuc


def gunluk_sinirlari_coz(
    hastaliklar: list[str] | None,
    hedef_kcal: float | None,
    override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Günün sınırları. Her alan {deger, kaynak, kaynak_turu}; potasyumda sınır yoksa durum="sinir_belirlenmedi".

    `override`: diyetisyenin alan bazlı değerleri (sodyum_mg_ust, eklenmis_seker_g_ust, potasyum_mg_ust).
    Tablodan GEVŞEK olabilir (diyetisyen kararı); kayıtta kaynak "diyetisyen" görünür.
    """
    tablo = yukle_gunluk_sinirlar()
    eslesen, cozulemeyen = _hastalik_eslesmesi(hastaliklar)
    kodlar = [k for k in eslesen if k in tablo["hastaliklar"]]
    ek = _override_dogrula(override)
    # Geçersiz/aşırı kcal (bool, NaN, negatif, aralık dışı) gram ÜRETMEZ: None kabul edilir.
    if not _sayi_mi(hedef_kcal) or not _KCAL_ARALIK[0] <= hedef_kcal <= _KCAL_ARALIK[1]:
        hedef_kcal = None

    def adaylar(alan: str) -> list[tuple[float, str, str, bool]]:
        sonuc: list[tuple[float, str, str, bool]] = []
        if (v := tablo["varsayilan"].get(alan)) is not None:
            sonuc.append((v["deger"], v["kaynak"], "varsayilan", bool(v.get("onaylayan"))))
        for kod in kodlar:
            if (v := tablo["hastaliklar"][kod].get(alan)) is not None:
                sonuc.append((v["deger"], v["kaynak"], f"hastalik:{kod}", bool(v.get("onaylayan"))))
        return sonuc

    sodyum = _en_siki(adaylar("sodyum_mg_ust"))
    seker_yuzde = _en_siki(adaylar("eklenmis_seker_kcal_yuzdesi"))
    potasyum = _en_siki(adaylar("potasyum_mg_ust"))

    sinirlar: dict[str, Any] = {}
    if "sodyum_mg_ust" in ek:
        sinirlar["sodyum_mg_ust"] = {"deger": ek["sodyum_mg_ust"], "kaynak": KAYNAK_DIYETISYEN, "kaynak_turu": KAYNAK_DIYETISYEN}
    else:
        sinirlar["sodyum_mg_ust"] = {"deger": sodyum[0], "kaynak": sodyum[1], "kaynak_turu": sodyum[2]}

    if "eklenmis_seker_g_ust" in ek:
        sinirlar["eklenmis_seker_g_ust"] = {
            "deger": ek["eklenmis_seker_g_ust"], "kaynak": KAYNAK_DIYETISYEN, "kaynak_turu": KAYNAK_DIYETISYEN,
        }
    else:
        gram = round(hedef_kcal * seker_yuzde[0] / 100 / _SEKER_KCAL_PER_G, 1) if hedef_kcal else None
        sinirlar["eklenmis_seker_g_ust"] = {
            "deger": gram, "kaynak": seker_yuzde[1], "kaynak_turu": seker_yuzde[2], "kalori_yuzdesi": seker_yuzde[0],
        }

    if "potasyum_mg_ust" in ek:
        sinirlar["potasyum_mg_ust"] = {"deger": ek["potasyum_mg_ust"], "kaynak": KAYNAK_DIYETISYEN, "kaynak_turu": KAYNAK_DIYETISYEN}
    elif potasyum is not None:
        sinirlar["potasyum_mg_ust"] = {"deger": potasyum[0], "kaynak": potasyum[1], "kaynak_turu": potasyum[2]}
    else:
        # "Sınır belirlenmedi" SERBEST değildir (hiperkalemi riski): tüketici bunu "sınırsız" diye okumamalı.
        sinirlar["potasyum_mg_ust"] = {
            "deger": None, "durum": "sinir_belirlenmedi", "serbest_degil": True,
            "diyetisyen_hekime_yonlendir": "kidney" in kodlar, "kaynak": None, "kaynak_turu": None,
        }

    taslak = str(tablo["durum"]).startswith("taslak")
    onayli = {
        "sodyum_mg_ust": bool(sodyum and sodyum[3]),
        "eklenmis_seker_g_ust": bool(seker_yuzde and seker_yuzde[3]),
        "potasyum_mg_ust": bool(potasyum and potasyum[3]),
    }
    for alan in ("sodyum_mg_ust", "eklenmis_seker_g_ust", "potasyum_mg_ust"):
        # Alan tek başına taşınsa da taslak etiketi kaybolmasın (diyetisyen değeri taslak değildir).
        # Görev 41: değeri kazanan tablo girdisi `onaylayan` taşıyorsa (uzman onayı) alan taslak değildir.
        sinirlar[alan]["taslak"] = (
            taslak and sinirlar[alan].get("kaynak_turu") != KAYNAK_DIYETISYEN and not onayli[alan]
        )
    sinirlar["cozulemeyen_hastaliklar"] = cozulemeyen
    sinirlar["siniri_tanimsiz_hastaliklar"] = [k for k in eslesen if k not in tablo["hastaliklar"]]
    sinirlar["notlar"] = {kod: tablo["hastaliklar"][kod]["not"] for kod in kodlar if "not" in tablo["hastaliklar"][kod]}
    sinirlar["eslesen_hastaliklar"] = kodlar
    sinirlar["tablo_durumu"] = tablo["durum"]
    return sinirlar


def _hastalik_kaynakli(sinirlar: dict[str, Any], alan: str) -> bool:
    """Sınır bir HASTALIK satırından mı geliyor (varsayılan ya da diyetisyen değeri değil)."""
    return str((sinirlar.get(alan) or {}).get("kaynak_turu") or "").startswith("hastalik:")


def tek_basina_asan_alanlar(besinler: dict[str, Any], sinirlar: dict[str, Any]) -> list[str]:
    """Görev 83: porsiyon başına ÖLÇÜLMÜŞ değer tek başına günlük sınırı aşıyorsa o alanların adları (boş = aşmıyor).

    Öğün payı UYDURULMAZ: yalnız "bir porsiyon günün tamamını zaten aşıyor" mutlak kontrolü yapılır. Yalnız hastalık
    kaynaklı sınır uygulanır (hastalıksız profilde varsayılan sınır elemez). Taslak sınır da uygulanır: kural yalnız
    sıkılaştırır. Bilinmeyen (None) değer burada elenmez; o `olculmemis_kisitlar`'ın işidir. Sodyum bilinmiyorsa
    bilinen malzemelerin toplamı (`sodyum_alt_sinir_mg`) bir ALT sınırdır; o bile aşıyorsa tarif kesin aşıyordur."""
    asan: list[str] = []
    sodyum_siniri = (sinirlar.get("sodyum_mg_ust") or {}).get("deger")
    if _hastalik_kaynakli(sinirlar, "sodyum_mg_ust") and sodyum_siniri is not None:
        for anahtar in ("sodyum_mg", "sodyum_alt_sinir_mg"):
            deger = besinler.get(anahtar)
            if _sayi_mi(deger) and deger > sodyum_siniri:
                asan.append("sodyum_mg")
                break
    potasyum_siniri = (sinirlar.get("potasyum_mg_ust") or {}).get("deger")
    deger = besinler.get("potasyum_mg")
    if potasyum_siniri is not None and _sayi_mi(deger) and deger > potasyum_siniri:
        asan.append("potasyum_mg")
    return asan


def olculmemis_kisitlar(besinler: dict[str, Any], sinirlar: dict[str, Any]) -> list[str]:
    """Görev 83: kullanıcının KISITI olan ama tarifte ÖLÇÜLMEMİŞ (None) besinler ("sodyum", "potasyum").

    Sodyum kısıtı: hastalık kaynaklı sınır. Potasyum kısıtı: böbrek hastalığı ya da sayısal potasyum sınırı.
    Bu liste doluyken tarif "güvenlik kapısından geçti" diye gösterilmez (ölçülmeyen değer kapıdan geçmiş sayılmaz)."""
    eksik: list[str] = []
    if _hastalik_kaynakli(sinirlar, "sodyum_mg_ust") and besinler.get("sodyum_mg") is None:
        eksik.append("sodyum")
    potasyum_kisiti = "kidney" in (sinirlar.get("eslesen_hastaliklar") or ()) or (sinirlar.get("potasyum_mg_ust") or {}).get("deger") is not None
    if potasyum_kisiti and besinler.get("potasyum_mg") is None:
        eksik.append("potasyum")
    return eksik
