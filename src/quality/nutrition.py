"""Deterministik Tarif Besin Değeri Hesaplama Motoru (Faz 4).

Bu modül, doğrulanmış tariflerdeki malzemeleri iki adımlı ölçü dönüştürücü
(`src.quality.measurements.MeasurementConverter`) ve USDA SR Legacy referans
veritabanı (`core_foods`) üzerinden deterministik olarak hesaplar.

Fail-Closed & Sıfır Tahmin Güvenlik Sözleşmesi:
1. Ölçülemeyen ("yeteri kadar tuz", "bir tutam karabiber") veya haritada
   eşleşmeyen malzeme içeren tariflerde ASLA sessizce 0.0 değeri atanmaz.
   `tam_hesaplandi=False` olur, ana kolonlar `None` kalır ve
   `besin_kaynagi='usda_partial_v1'` atanır.
2. Belirsiz veya aralık belirten porsiyonlarda ("4-6 porsiyon", "Belirtilmemiş",
   "2,5 kase", "Çoklu porsiyon") `tam_hesaplandi=False` olur, porsiyon_sayisi `None`
   işaretlenir ve ana kolonlar `None` kalır.
3. Tüm malzemeleri ve porsiyonu eksiksiz hesaplanan tariflerde
   `tam_hesaplandi=True`, `besin_kaynagi='usda_sr_legacy_v1'` atanır ve
   porsiyon başına değerler (`toplam / porsiyon_sayisi`) hesaplanır.
"""

from __future__ import annotations

import logging
import re
import sqlite3
from dataclasses import asdict, dataclass
from typing import Any

from src.quality.measurements import (
    ADET_BIRIMLERI,
    DOGRUDAN_GRAM_BIRIMLERI,
    DOGRUDAN_ML_BIRIMLERI,
    OLCULEMEYEN_TERIMLER,
    TR_HACIM_ML,
    MeasurementConverter,
)

logger = logging.getLogger(__name__)

PROVENANCE_FULL = "usda_sr_legacy_v1"
PROVENANCE_PARTIAL = "usda_partial_v1"

# Bilinen birim adları (uzunluklarına göre sıralı - string ayrıştırma için)
_BILINEN_BIRIMLER: list[str] = sorted(
    set(
        list(DOGRUDAN_GRAM_BIRIMLERI.keys())
        + list(DOGRUDAN_ML_BIRIMLERI.keys())
        + list(TR_HACIM_ML.keys())
        + list(ADET_BIRIMLERI.keys())
        + ["kutu", "paket", "avuç", "avuc", "tutam", "çimdik", "cimdik", "kase", "kâse", "fincan", "bardak"]
    ),
    key=len,
    reverse=True,
)


@dataclass(frozen=True)
class IngredientNutritionBreakdown:
    malzeme: str
    miktar_metni: str
    gramaj: float | None
    status: str
    food_id: str | None
    kalori: float | None
    protein_g: float | None
    karbonhidrat_g: float | None
    yag_g: float | None
    lif_g: float | None
    sodyum_mg: float | None
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RecipeNutritionResult:
    tam_hesaplandi: bool
    kalori: float | None
    protein_g: float | None
    karbonhidrat_g: float | None
    yag_g: float | None
    lif_g: float | None
    sodyum_mg: float | None
    besin_kaynagi: str
    eksik_malzemeler: list[str]
    malzeme_dokumu: list[IngredientNutritionBreakdown]
    besin_detay_json: dict[str, Any]
    toplam_gramaj: float | None
    porsiyon_sayisi: int | None


# Porsiyon metninde adet bildiren servis birimleri. Her biri verified_recipes
# tablosundaki gerçek porsiyon değerlerinden doğrulanmıştır; tahmin eklenmez.
_SERVIS_BIRIMLERI = (
    "porsiyon|kişilik|kisilik|adet|tane|kase|kâse|bardak|tabak"
    "|dilim|top|taco|dürüm|durum"
)


def parse_portion_count(porsiyon: int | float | str | None) -> int | None:
    """Porsiyon metnini pozitif tamsayıya dönüştürür.

    Sayılabilir servis birimlerini ("12 dilim", "1 top", "1 adet dürüm") ve
    sondaki açıklayıcı parantezi ("1 porsiyon (tarif tamamı)") çözer.

    Belirsiz ("4-6 porsiyon", "Belirtilmemiş", "2,5 kase", "450-550 ml") veya
    geçersiz ifadelerde fail-closed davranarak `None` döner.
    """
    if porsiyon is None:
        return None

    if isinstance(porsiyon, int):
        return porsiyon if porsiyon >= 1 else None

    if isinstance(porsiyon, float):
        if porsiyon.is_integer() and porsiyon >= 1.0:
            return int(porsiyon)
        return None  # "2.5" veya negatif porsiyon fail-closed

    metin = str(porsiyon).strip().lower()
    if not metin:
        return None

    # Sondaki açıklayıcı parantez adedi değiştirmez: "1 porsiyon (tarif tamamı)",
    # "1 bardak (250 ml)". Hacim/ağırlık kontrolünden ÖNCE ayıklanmalıdır.
    metin = re.sub(r"\s*\([^()]*\)\s*$", "", metin).strip()
    if not metin:
        return None

    # Bilinen belirsiz ifadeler
    if metin in {
        "belirtilmemiş",
        "belirtilmemis",
        "çoklu porsiyon",
        "coklu porsiyon",
        "bilinmiyor",
        "yok",
        "none",
        "null",
    }:
        return None

    # Aralık belirten ifadeler ("4-6 porsiyon", "8-10", "1/2")
    if any(sep in metin for sep in ["-", "–", "—", "/"]):
        return None

    # Ondalık virgül veya nokta ("2,5 kase", "1.5")
    if "," in metin or "." in metin:
        return None

    # Hacim veya ağırlık birimi ("450-550 ml", "500 g")
    if any(birim in metin for birim in ["ml", " g", "gram", "litre", "lt", "kg"]):
        return None

    # Düz sayı veya "N porsiyon", "N adet", "N dilim", "N adet dürüm" vb.
    m = re.match(
        rf"^\s*(\d+)\s*(?:adet\s+)?(?:{_SERVIS_BIRIMLERI})?\s*$",
        metin,
    )
    if m:
        val = int(m.group(1))
        return val if val >= 1 else None

    return None


def _clean_and_resolve_ingredient_name(
    raw_name: str, converter: MeasurementConverter
) -> str:
    """Malzeme adını normalize eder ve hazırlık sıfatlarını gerekirse ayıklar."""
    ad = converter.resolve_ingredient_name(raw_name)
    if ad in converter.ingredient_map:
        return ad

    # Sondaki açıklayıcı parantez eki gıdanın kimliğini değiştirmez:
    # "bitter çikolata (%70)" -> mevcut "bitter çikolata" kaydı.
    # Yalnızca ayıklanmış ad katalogda varsa uygulanır; yoksa fail-closed korunur.
    parantezsiz = re.sub(r"\s*\([^()]*\)\s*$", "", ad).strip()
    if parantezsiz and parantezsiz != ad and parantezsiz in converter.ingredient_map:
        return parantezsiz

    # Hazırlık sıfatlarını ayıklamayı dene
    sifatlar = (
        "rendelenmiş ",
        "rendelenmis ",
        "kıyılmış ",
        "kiyilmis ",
        "doğranmış ",
        "dogranmis ",
        "haşlanmış ",
        "haslanmis ",
        "kavrulmuş ",
        "kavrulmus ",
        "közlenmiş ",
        "kozlenmis ",
        "kurutulmuş ",
        "kurutulmus ",
        "taze ",
        "ezilmiş ",
        "ezilmis ",
        "sıkılmış ",
        "sikilmis ",
        "çekilmiş ",
        "cekilmis ",
    )
    for sifat in sifatlar:
        if ad.startswith(sifat):
            aday = ad[len(sifat) :].strip()
            if aday in converter.ingredient_map:
                return aday

    return ad


def _extract_ingredient_and_amount(
    item: dict[str, Any] | str, converter: MeasurementConverter
) -> tuple[str, str]:
    """Dict veya str formatındaki malzemeyi (malzeme_adi, miktar_metni) ikilisine dönüştürür."""
    if isinstance(item, dict):
        ham_ad = str(item.get("ham_ad") or "").strip()
        ad = str(item.get("ad") or item.get("name") or "").strip()
        miktar = str(item.get("miktar") or item.get("amount") or "").strip()

        # Harita önceliği: ham_ad eşleşiyorsa onu, yoksa ad'ı kullan
        ad_ham_res = _clean_and_resolve_ingredient_name(ham_ad, converter) if ham_ad else ""
        ad_res = _clean_and_resolve_ingredient_name(ad, converter) if ad else ""

        if ad_ham_res in converter.ingredient_map:
            malzeme_adi = ad_ham_res
        elif ad_res in converter.ingredient_map:
            malzeme_adi = ad_res
        else:
            malzeme_adi = ham_ad or ad
        return malzeme_adi, miktar

    if isinstance(item, str):
        metin = item.strip()
        if not metin:
            return "", ""

        # ':' veya '-' ile ayrılmışsa: "yulaf ezmesi: 100 g"
        for sep in [":", " - "]:
            if sep in metin:
                parcalar = metin.split(sep, 1)
                isim = _clean_and_resolve_ingredient_name(parcalar[0].strip(), converter)
                return isim, parcalar[1].strip()

        # Sayı ile başlıyorsa: "100 g yulaf ezmesi", "1 su bardağı süt"
        sayisal_miktar, kalan = converter.parse_quantity(metin)
        if sayisal_miktar is not None:
            kalan_l = kalan.lower().strip()
            # Bilinen birim önekini ara
            for birim in _BILINEN_BIRIMLER:
                if kalan_l.startswith(birim):
                    malzeme_adi = _clean_and_resolve_ingredient_name(
                        kalan[len(birim) :].strip(), converter
                    )
                    miktar_metni = f"{sayisal_miktar:g} {birim}".strip()
                    return malzeme_adi, miktar_metni

            # Birim bulunamadıysa: "2 muz" -> miktar "2", malzeme "muz"
            return _clean_and_resolve_ingredient_name(kalan.strip(), converter), f"{sayisal_miktar:g}"

        # Sayı bulunamadıysa: "yeteri kadar tuz", "tuz"
        for olc in OLCULEMEYEN_TERIMLER:
            if olc in metin.lower():
                temiz_ad = re.sub(re.escape(olc), "", metin, flags=re.IGNORECASE).strip()
                isim = _clean_and_resolve_ingredient_name(temiz_ad or metin, converter)
                return isim, olc

        return _clean_and_resolve_ingredient_name(metin, converter), ""

    return str(item), ""


def _fetch_core_food(
    food_id: str,
    conn: sqlite3.Connection | None = None,
    cache: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Belirtilen food_id için 100g makro değerlerini önbellekten veya veritabanından çeker."""
    if cache is not None and food_id in cache:
        return cache[food_id]

    if conn is None:
        return None

    try:
        cursor = conn.execute(
            """
            SELECT food_id, name_en, name_tr, kalori_100g, protein_100g,
                   karbonhidrat_100g, yag_100g, lif_100g, sodyum_100g
            FROM core_foods
            WHERE food_id = ? AND aktif = 1
            """,
            (food_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None

        if isinstance(row, sqlite3.Row):
            data = dict(row)
        else:
            data = {
                "food_id": row[0],
                "name_en": row[1],
                "name_tr": row[2],
                "kalori_100g": row[3],
                "protein_100g": row[4],
                "karbonhidrat_100g": row[5],
                "yag_100g": row[6],
                "lif_100g": row[7],
                "sodyum_100g": row[8],
            }

        if cache is not None:
            cache[food_id] = data
        return data
    except Exception as e:
        logger.warning("core_foods sorgulanamadı (food_id=%s): %s", food_id, e)
        return None


def calculate_recipe_nutrition(
    malzemeler: list[dict[str, Any] | str],
    porsiyon_sayisi: int | float | str | None = 1,
    conn: sqlite3.Connection | None = None,
    converter: MeasurementConverter | None = None,
    core_foods_cache: dict[str, dict[str, Any]] | None = None,
) -> RecipeNutritionResult:
    """Verilen malzeme listesi ve porsiyon adedine göre deterministik USDA besin değerlerini hesaplar."""
    if converter is None:
        converter = MeasurementConverter()

    parsed_portion = parse_portion_count(porsiyon_sayisi)
    all_ingredients_resolved = True
    eksik_malzemeler: list[str] = []
    malzeme_dokumu: list[IngredientNutritionBreakdown] = []

    if parsed_portion is None:
        all_ingredients_resolved = False
        eksik_malzemeler.append(f"porsiyon: belirsiz porsiyon ({porsiyon_sayisi!r})")

    toplam_gramaj: float = 0.0
    kismi_kalori: float = 0.0
    kismi_protein: float = 0.0
    kismi_karbonhidrat: float = 0.0
    kismi_yag: float = 0.0
    kismi_lif: float = 0.0
    kismi_sodyum: float = 0.0

    if not malzemeler:
        all_ingredients_resolved = False
        eksik_malzemeler.append("malzemeler: boş malzeme listesi")

    for raw_item in malzemeler:
        ad, miktar = _extract_ingredient_and_amount(raw_item, converter)
        if not ad:
            all_ingredients_resolved = False
            eksik_malzemeler.append("boş malzeme tanımı")
            malzeme_dokumu.append(
                IngredientNutritionBreakdown(
                    malzeme="",
                    miktar_metni=miktar,
                    gramaj=None,
                    status="unresolvable",
                    food_id=None,
                    kalori=None,
                    protein_g=None,
                    karbonhidrat_g=None,
                    yag_g=None,
                    lif_g=None,
                    sodyum_mg=None,
                    reason="Malzeme adı boş",
                )
            )
            continue

        # Ölçü ve Gramaj Dönüşümü
        conv_res = converter.convert_to_grams(ad, miktar)
        if not conv_res.is_resolved or conv_res.food_id is None:
            all_ingredients_resolved = False
            eksik_malzemeler.append(f"{ad} ({miktar or 'belirtilmemiş'}): {conv_res.reason or conv_res.status}")
            malzeme_dokumu.append(
                IngredientNutritionBreakdown(
                    malzeme=ad,
                    miktar_metni=miktar,
                    gramaj=conv_res.gramaj,
                    status=conv_res.status,
                    food_id=conv_res.food_id,
                    kalori=None,
                    protein_g=None,
                    karbonhidrat_g=None,
                    yag_g=None,
                    lif_g=None,
                    sodyum_mg=None,
                    reason=conv_res.reason,
                )
            )
            continue

        # USDA 100g Besin Değeri Sorgusu
        core_food = _fetch_core_food(conv_res.food_id, conn=conn, cache=core_foods_cache)
        if core_food is None:
            all_ingredients_resolved = False
            eksik_malzemeler.append(f"{ad}: food_id ({conv_res.food_id}) core_foods tablosunda bulunamadı")
            malzeme_dokumu.append(
                IngredientNutritionBreakdown(
                    malzeme=ad,
                    miktar_metni=miktar,
                    gramaj=conv_res.gramaj,
                    status="missing_core_food",
                    food_id=conv_res.food_id,
                    kalori=None,
                    protein_g=None,
                    karbonhidrat_g=None,
                    yag_g=None,
                    lif_g=None,
                    sodyum_mg=None,
                    reason=f"food_id ({conv_res.food_id}) core_foods tablosunda aktif değil veya yok",
                )
            )
            continue

        # Orantısal Makro Hesabı: (gramaj / 100.0) * deger_100g
        gram = conv_res.gramaj or 0.0
        ratio = gram / 100.0
        toplam_gramaj += gram

        ing_cal = (core_food.get("kalori_100g") or 0.0) * ratio
        ing_prot = (core_food.get("protein_100g") or 0.0) * ratio
        ing_carb = (core_food.get("karbonhidrat_100g") or 0.0) * ratio
        ing_fat = (core_food.get("yag_100g") or 0.0) * ratio
        ing_fiber = (core_food.get("lif_100g") or 0.0) * ratio
        ing_sod = (core_food.get("sodyum_100g") or 0.0) * ratio

        kismi_kalori += ing_cal
        kismi_protein += ing_prot
        kismi_karbonhidrat += ing_carb
        kismi_yag += ing_fat
        kismi_lif += ing_fiber
        kismi_sodyum += ing_sod

        malzeme_dokumu.append(
            IngredientNutritionBreakdown(
                malzeme=ad,
                miktar_metni=miktar,
                gramaj=round(gram, 2),
                status=conv_res.status,
                food_id=conv_res.food_id,
                kalori=round(ing_cal, 1),
                protein_g=round(ing_prot, 2),
                karbonhidrat_g=round(ing_carb, 2),
                yag_g=round(ing_fat, 2),
                lif_g=round(ing_fiber, 2),
                sodyum_mg=round(ing_sod, 1),
                reason=None,
            )
        )

    # Sonuç ve Alembic 0009 JSON Sözleşmesi
    if all_ingredients_resolved and parsed_portion is not None and parsed_portion >= 1:
        portion_cal = round(kismi_kalori / parsed_portion, 1)
        portion_prot = round(kismi_protein / parsed_portion, 2)
        portion_carb = round(kismi_karbonhidrat / parsed_portion, 2)
        portion_fat = round(kismi_yag / parsed_portion, 2)
        portion_fiber = round(kismi_lif / parsed_portion, 2)
        portion_sod = round(kismi_sodyum / parsed_portion, 1)

        besin_detay_json = {
            "tam_hesaplandi": True,
            "eksik_malzemeler": [],
            "porsiyon_sayisi": parsed_portion,
            "toplam_gramaj": round(toplam_gramaj, 2),
            "malzeme_dokumu": [d.to_dict() for d in malzeme_dokumu],
            "porsiyon_basina": {
                "kalori": portion_cal,
                "protein_g": portion_prot,
                "karbonhidrat_g": portion_carb,
                "yag_g": portion_fat,
                "lif_g": portion_fiber,
                "sodyum_mg": portion_sod,
            },
        }

        return RecipeNutritionResult(
            tam_hesaplandi=True,
            kalori=portion_cal,
            protein_g=portion_prot,
            karbonhidrat_g=portion_carb,
            yag_g=portion_fat,
            lif_g=portion_fiber,
            sodyum_mg=portion_sod,
            besin_kaynagi=PROVENANCE_FULL,
            eksik_malzemeler=[],
            malzeme_dokumu=malzeme_dokumu,
            besin_detay_json=besin_detay_json,
            toplam_gramaj=round(toplam_gramaj, 2),
            porsiyon_sayisi=parsed_portion,
        )

    # Fail-Closed Kısmi Sonuç: Ana makrolar None
    besin_detay_json = {
        "tam_hesaplandi": False,
        "eksik_malzemeler": eksik_malzemeler,
        "porsiyon_sayisi": parsed_portion,
        "toplam_gramaj": round(toplam_gramaj, 2) if toplam_gramaj > 0 else None,
        "malzeme_dokumu": [d.to_dict() for d in malzeme_dokumu],
        "kismi_toplam": {
            "kalori": round(kismi_kalori, 1) if kismi_kalori > 0 else None,
            "protein_g": round(kismi_protein, 2) if kismi_protein > 0 else None,
            "karbonhidrat_g": round(kismi_karbonhidrat, 2) if kismi_karbonhidrat > 0 else None,
            "yag_g": round(kismi_yag, 2) if kismi_yag > 0 else None,
            "lif_g": round(kismi_lif, 2) if kismi_lif > 0 else None,
            "sodyum_mg": round(kismi_sodyum, 1) if kismi_sodyum > 0 else None,
        },
    }

    return RecipeNutritionResult(
        tam_hesaplandi=False,
        kalori=None,
        protein_g=None,
        karbonhidrat_g=None,
        yag_g=None,
        lif_g=None,
        sodyum_mg=None,
        besin_kaynagi=PROVENANCE_PARTIAL,
        eksik_malzemeler=eksik_malzemeler,
        malzeme_dokumu=malzeme_dokumu,
        besin_detay_json=besin_detay_json,
        toplam_gramaj=round(toplam_gramaj, 2) if toplam_gramaj > 0 else None,
        porsiyon_sayisi=parsed_portion,
    )
