"""Görev 74 Aşama 1 adım 4: kural tabanında olmayan yemek için tipik içerik (model yalnız EKLEYEBİLİR).

Kaynak sırası: standart yemek / hazır tarif kendi malzeme listesinden (motor, bu modül çağrılmaz) → H12 onaylı tek bileşen →
tohum / önbellek (`bilgi_onbellegi`, durum "tohum") → hiçbiri yoksa motor aynen "Emin değilim" verir. Çalışma anında model
ÇAĞRILMAZ; tohum toplu üretilir (`scripts/hibrit_tohum.py`, yalnız yemek adı modele gider).

Kurallar (kurucu kararı 16 Kas 2026): alerjen denetimi ve hastalık kuralları birbirinin alternatifi değil, ikisi de çalışır ve
en ağır seviye kazanır (Kaçın > Teyit > Dikkat > kısıt yok). Modelden gelen içerik alerjik profilde "kısıt yok" üretemez.
Sayı (gram/kalori) alınmaz; seviyeyi model söylemez. Şema doğrulaması burada; serbest metinden klinik sayı çıkarılmaz.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from src.messages import TIPIK_ALERJEN_KACIN, TIPIK_ALERJEN_TEYIT, TIPIK_ETIKETI
from src.quality.ingredient_catalog import normalize_catalog_text
from src.quality.turkce_eslestirici import terim_deseni
from src.rules.registry import load_food_constraint_registry

logger = logging.getLogger("healmenu.hibrit.tipik_icerik")

SURUM = "tipik:v1"
VERI = Path(__file__).resolve().parents[2] / "data"
GRUPLAR = {
    "gluten": ["gluten"], "süt": ["cow_milk", "lactose_dairy"], "yumurta": ["egg"],
    "fındık/kuruyemiş": ["hazelnut", "walnut", "almond", "cashew", "pistachio", "pine_nut", "tree_nut", "peanut"],
    "susam": ["sesame"], "balık": ["fish"], "kabuklu": ["shellfish", "mollusc"], "soya": ["soy"],
}
# Sorguda "evet/olabilir" denen grubun kullanıcının alerjisiyle eşleşmesi için muhafazakâr ad listesi (motorun kendi eşleştiricisi).
GRUP_METNI = {
    "gluten": "gluten", "süt": "süt", "yumurta": "yumurta", "susam": "susam", "balık": "balık", "soya": "soya",
    "kabuklu": "karides, midye", "fındık/kuruyemiş": "fındık, ceviz, badem, kaju, antep fıstığı, yer fıstığı, çam fıstığı",
}
ROLLER = ("temel", "sik", "bazen")
CEVAPLAR = ("evet", "hayır", "olabilir")
_SIRA = ("Kayıtlı kısıt bulunmadı", "Dikkat", "Emin değilim", "Kaçın")  # düşükten ağıra


@lru_cache(maxsize=1)
def _desenler() -> dict[str, list]:
    gruplar = load_food_constraint_registry()["ingredient_groups"]
    sonuc = {}
    for ad, anahtarlar in GRUPLAR.items():
        liste = []
        for anahtar in anahtarlar:
            izinli = [normalize_catalog_text(a) for a in gruplar[anahtar].get("allowed_prefixes", [])]
            liste += [(terim_deseni(normalize_catalog_text(alias), False), izinli) for alias in gruplar[anahtar]["aliases"]]
        sonuc[ad] = liste
    return sonuc


def grup_var(grup: str, ogeler) -> bool:
    """Öğelerden biri alerjen grubunun takma adını taşıyor mu (mevcut katalog takma adları; 'badem sütü' gibi muafiyetler korunur)."""
    for oge in ogeler or ():
        metin = normalize_catalog_text(str(oge))
        for desen, izinli in _desenler().get(grup, ()):
            if desen.search(metin) and not any(re.search(rf"\b{re.escape(p)}", metin) for p in izinli):
                return True
    return False


def alerjen_karari(grup: str, tipik: dict | None, sorgu: dict | None) -> str:
    """"kacin" | "teyit". Kaçın: grup temel/sık rolde ya da alerjen sorusunda "evet". Geri kalan HER durum (yalnız bazen/olabilir,
    model hiç yazmadı, cevapsız/şema bozuk) teyit: "kısıt yok" bu yoldan çıkmaz."""
    if tipik and grup_var(grup, [*tipik.get("temel", ()), *tipik.get("sik", ())]):
        return "kacin"
    if sorgu and sorgu.get(grup) == "evet":
        return "kacin"
    return "teyit"


def birlesik_kart(kart, alerjen_sonucu: str, grup: str):
    """Hastalık/ilaç kartı + alerjen sonucu: iki karar da kartta görünür, seviye en ağırı."""
    from src.quality import besin_karari as bk

    seviye = bk.KACIN if alerjen_sonucu == "kacin" else bk.EMIN_DEGIL
    not_ = (TIPIK_ALERJEN_KACIN if alerjen_sonucu == "kacin" else TIPIK_ALERJEN_TEYIT).format(grup=grup)
    en_agir = max(kart.karar, seviye, key=lambda s: _SIRA.index(s))
    return replace(kart, karar=en_agir, gerekce=(*kart.gerekce, not_, TIPIK_ETIKETI),
                   kural_kimlikleri=(*kart.kural_kimlikleri, f"tipik:{alerjen_sonucu}"))


# ── H12 ──────────────────────────────────────────────────────────────────────

@lru_cache(maxsize=1)
def _h12() -> frozenset[str]:
    try:
        veri = json.loads((VERI / "hibrit_varsayilanlari.json").read_text(encoding="utf-8"))["tek_bilesen_h12"]
    except (OSError, ValueError, KeyError):
        return frozenset()  # dosya yok/bozuk → H12 etkin değil (fail-closed)
    if veri.get("durum") != "onayli":
        return frozenset()
    return frozenset(normalize_catalog_text(a) for a in veri.get("onayli_adlar", ()))


def h12_onayli(ad: str) -> bool:
    """Ad bazında onaylı tek bileşenli temel gıda. Kategori etkinleştirmez; alerjen aliası olan adda Kaçın motorda aynen kalır."""
    return normalize_catalog_text(ad) in _h12()


# ── şema ve okuma ─────────────────────────────────────────────────────────────

def tipik_gecerli(tipik) -> dict | None:
    if not isinstance(tipik, dict) or not all(isinstance(tipik.get(r), list) and all(isinstance(x, str) for x in tipik[r]) for r in ROLLER):
        return None
    return {r: [x.strip() for x in tipik[r] if x.strip()][:40] for r in ROLLER}


def sorgu_gecerli(sorgu) -> dict | None:
    if not isinstance(sorgu, dict) or any(str(sorgu.get(g, "")).strip().lower() not in CEVAPLAR for g in GRUPLAR):
        return None
    return {g: str(sorgu[g]).strip().lower() for g in GRUPLAR}


@lru_cache(maxsize=1)
def _tohum_dosyasi() -> dict:
    try:
        return json.loads((VERI / "hibrit_tohum.json").read_text(encoding="utf-8")).get("kayitlar", {})
    except (OSError, ValueError):
        return {}


@dataclass(frozen=True)
class TipikBaglam:
    guvenli_ogeler: tuple[str, ...]   # temel + sık: motor metnine eklenir (alerjen → Kaçın; hastalık kuralları → Dikkat)
    teyit_metni: str                  # bazen + sorguda "olabilir": yalnız teyit ("İçinde X olabilir, sor")
    kacin_metni: str                  # sorguda "evet": muhafazakâr grup adları (motor eşleştiricisi)


def baglam(ad: str) -> TipikBaglam | None:
    """Önbellek/tohumdaki içerik; yoksa ya da bozuksa None (motor fail-closed kalır). Hata ürün isteğini bozmaz."""
    from src.hibrit import depo

    anahtar = depo.besin_anahtari(ad)
    if not anahtar:
        return None
    try:
        kayit = depo.onbellek_oku("tipik_icerik", anahtar, SURUM)
        icerik = (kayit or {}).get("icerik") or _tohum_dosyasi().get(anahtar)
    except Exception as e:  # noqa: BLE001 — okuma best-effort
        logger.warning("event=hibrit_tipik_okuma_hata hata=%s", type(e).__name__)
        return None
    tipik, sorgu = tipik_gecerli((icerik or {}).get("tipik")), sorgu_gecerli((icerik or {}).get("sorgu"))
    if not tipik and not sorgu:
        return None
    guvenli = tuple([*tipik["temel"], *tipik["sik"]]) if tipik else ()
    teyit = [*(tipik["bazen"] if tipik else ()), *(GRUP_METNI[g] for g, c in (sorgu or {}).items() if c == "olabilir")]
    kacin = [GRUP_METNI[g] for g, c in (sorgu or {}).items() if c == "evet"]
    return TipikBaglam(guvenli, ", ".join(teyit), ", ".join(kacin))
