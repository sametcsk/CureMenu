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

import json
import logging
import re
import sqlite3
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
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

# "X veya Y" yazımında iki seçenek karşılaştırılırken kullanılan oransal üst
# sınır: fark, iki değerden BÜYÜK olanın bu oranı içindeyse seçenekler denk
# sayılır. Kalori, karbonhidrat ve sodyum ÜÇÜ birden geçmek zorundadır.
VEYA_ORAN_TOLERANSI = 0.15

# Oransal fark büyük olsa da mutlak fark bu eşiğin altındaysa geçer sayılır.
# Küçük taban değerlerde (ör. 2 mg ve 0 mg sodyum) oran %100'e fırlar ama
# porsiyon ölçeğinde anlamsızdır. Kalorinin mutlak kaçışı yoktur (None).
VEYA_KARBONHIDRAT_MUTLAK_ESIK_G = 5.0
VEYA_SODYUM_MUTLAK_ESIK_MG = 50.0

# Karşılaştırılacak besinler: kolon -> Türkçe etiket (gerekçe metni için).
_VEYA_BESIN_ETIKETLERI: dict[str, str] = {
    "kalori_100g": "kalori",
    "karbonhidrat_100g": "karbonhidrat",
    "sodyum_100g": "sodyum",
}

# Kolon -> mutlak kaçış eşiği (None ise mutlak kaçış yok).
_VEYA_MUTLAK_ESIKLER: dict[str, float | None] = {
    "kalori_100g": None,
    "karbonhidrat_100g": VEYA_KARBONHIDRAT_MUTLAK_ESIK_G,
    "sodyum_100g": VEYA_SODYUM_MUTLAK_ESIK_MG,
}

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
    potasyum_mg: float | None = None  # Görev 23a-2; None = bilinmiyor (0 DEĞİL)
    fosfor_mg: float | None = None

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
    yaklasik: bool = False
    kapsama_orani: float | None = None
    potasyum_mg: float | None = None  # porsiyon başı; None = bilinmiyor
    fosfor_mg: float | None = None
    mineral_alt_sinir: bool = False  # True: K/P eksik malzeme/önemsiz kalem yüzünden bir ALT SINIRDIR (az göstermek riskli yön)


# Önemsiz malzeme kuralı: miktarı "yeteri kadar / tutam / az / isteğe göre" olan bu kuru baharat ve
# taze yeşillikler kaloriye 0 katkı sayılır. Liste bilerek AÇIK ve kısadır; yağ, şeker, bal gibi
# kalori taşıyan malzemeler bu kurala GİRMEZ.
ONEMSIZ_MALZEMELER: frozenset[str] = frozenset({
    "tuz", "deniz tuzu", "kaya tuzu", "himalaya tuzu",
    "karabiber", "pul biber", "isot", "kimyon", "tarçın", "kekik", "kuru kekik",
    "nane", "kuru nane", "taze nane", "maydanoz", "dereotu", "reyhan", "biberiye",
})
# Tuzun sodyumu "bilinmiyor" işaretlenir (0 yazılmaz).
TUZ_MALZEMELERI: frozenset[str] = frozenset({"tuz", "deniz tuzu", "kaya tuzu", "himalaya tuzu"})
ONEMSIZ_MIKTAR_IFADELERI: tuple[str, ...] = (
    "yeteri kadar", "yeterince", "yeteri miktarda", "tutam", "çimdik", "cimdik",
    "isteğe bağlı", "istege bagli", "isteğe göre", "istege gore",
    "arzuya göre", "arzuya gore", "damak tadına göre", "damak tadina gore",
    "göz kararı", "goz karari",
)
_RE_AZ = re.compile(r"(?<![\wçğıöşü])az(?![\wçğıöşü])")
# --only-complete --include-approx: hesaplanan malzemeler toplam kütlenin en az bu oranıysa "yaklaşık".
YAKLASIK_KAPSAMA_ESIGI = 0.85


# Yüksek enerjili sınıf: hesaplanamayan malzemelerden biri bu sınıftaysa tarif "yaklaşık" SAYILMAZ
# (kütlenin %15'i bile kalorinin çoğunu taşıyabilir). Sözcük (token) eşleşmesi; "şekersiz" gibi
# türevler eşleşmez. Liste bilerek AÇIK yazılmıştır.
YUKSEK_ENERJILI_SOZCUKLER: frozenset[str] = frozenset({
    "yağ", "tereyağı", "margarin", "şeker", "bal", "pekmez", "şurup", "tahin", "çikolata", "kakao",
    "un", "unu", "yulaf", "kuruyemiş", "fıstık", "fındık", "badem", "ceviz", "kaju", "antep",
    "hurma",
})
# Kuru meyve (şeker yoğun): "kuru üzüm/kayısı/incir/meyve...", "dut kurusu", "X kurusu".
_RE_KURU_MEYVE = re.compile(
    r"kuru\s+(üzüm|kayısı|incir|dut|erik|meyve|elma|muz|vişne|kiraz|böğürtlen|yaban mersini)|\w+\s+kurusu"
)


def yuksek_enerjili_mi(malzeme_adi: str) -> bool:
    ad = (malzeme_adi or "").lower().replace("İ", "i")
    if "hindistan cevizi" in ad or "hindistancevizi" in ad or _RE_KURU_MEYVE.search(ad):
        return True
    sozcukler = re.findall(r"[a-zçğıöşü]+", ad)
    return any(w in YUKSEK_ENERJILI_SOZCUKLER or w.endswith("yağı") for w in sozcukler)


def onemsiz_malzeme_mi(malzeme_adi: str, miktar: str) -> bool:
    ad = (malzeme_adi or "").strip().lower()
    metin = (miktar or "").strip().lower()
    if ad not in ONEMSIZ_MALZEMELER:
        return False
    return any(i in metin for i in ONEMSIZ_MIKTAR_IFADELERI) or bool(_RE_AZ.search(metin))


def _bilinen_gram(converter: MeasurementConverter, miktar: str) -> float | None:
    """Yalnız doğrudan ağırlık birimi (g/kg/mg) ile verilmiş miktarın gramı; başka her durumda None."""
    sayi, birim = converter.parse_quantity(miktar)
    if sayi is None or sayi <= 0:
        return None
    carpan = DOGRUDAN_GRAM_BIRIMLERI.get(re.sub(r"[^\w]", "", (birim or "").strip().lower()))
    return None if carpan is None else sayi * carpan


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


_SODYUM_POLITIKASI_YOLU = Path(__file__).resolve().parents[2] / "data" / "malzeme_sodyum_belirsiz.json"


@lru_cache(maxsize=1)
def sodyum_belirsiz_adlar() -> dict[str, str]:
    """Sodyumu "bilinmiyor" sayılan malzeme adları -> gerekçe (`data/malzeme_sodyum_belirsiz.json`, Görev 24a).

    USDA kaydı tuzsuz ya da analog ürün olduğunda sodyum DÜŞÜK/yanlış çıkar; yanlış bir sayı "bilinmiyor"dan kötüdür.
    Yalnız sodyum etkilenir (kalori/makro/K/P kayıttan gelir). Dosya okunamazsa HATA verir (sessizce gevşemez)."""
    veri = json.loads(_SODYUM_POLITIKASI_YOLU.read_text(encoding="utf-8"))
    return {g["ad"].strip().lower(): g["gerekce"] for g in veri["girisler"]}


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


def _resolve_veya_alternatifi(
    ad: str,
    converter: MeasurementConverter,
    conn: sqlite3.Connection | None,
    cache: dict[str, dict[str, Any]] | None,
) -> tuple[str | None, str]:
    """'X veya Y' yazımını deterministik tek bir malzemeye indirger.

    Kural: kalori, karbonhidrat ve sodyum ÜÇÜ birden tolerans içindeyse ilk
    seçenek kullanılır ve döküme üç değeri de içeren bir not düşülür. Herhangi
    biri dışarıdaysa, seçenek sayısı ikiden farklıysa, seçeneklerden biri
    katalogda yoksa ya da bir besin değeri NULL ise malzeme fail-closed kalır —
    sessizce ikinci seçeneğe geçilmez.

    Döner: (secilen_ad | None, not_veya_gerekce).
    """
    secenekler = [p.strip() for p in re.split(r"\s+veya\s+", ad) if p.strip()]
    if len(secenekler) != 2:
        return None, f"'{ad}': belirsiz 'veya' yazımı (iki seçenek bekleniyor)"

    degerler: list[dict[str, float]] = []
    kanonik_adlar: list[str] = []
    for secenek in secenekler:
        kanonik = _clean_and_resolve_ingredient_name(secenek, converter)
        kayit = converter.ingredient_map.get(kanonik)
        food_id = (kayit or {}).get("food_id")
        if not food_id:
            return None, f"'{ad}': '{secenek}' katalogda eşleşmiyor, seçenekler karşılaştırılamadı"
        core_food = _fetch_core_food(str(food_id), conn=conn, cache=cache)
        if core_food is None:
            return None, f"'{ad}': '{secenek}' USDA tablosunda yok, seçenekler karşılaştırılamadı"
        okunan: dict[str, float] = {}
        for kolon, etiket in _VEYA_BESIN_ETIKETLERI.items():
            ham = core_food.get(kolon)
            if ham is None:
                return None, f"'{ad}': '{secenek}' için USDA {etiket} verisi yok, karşılaştırma yapılamadı"
            okunan[kolon] = float(ham)
        degerler.append(okunan)
        kanonik_adlar.append(kanonik)

    ilk, ikinci = degerler
    for kolon, mutlak_esik in _VEYA_MUTLAK_ESIKLER.items():
        a, b = ilk[kolon], ikinci[kolon]
        mutlak_fark = abs(a - b)
        buyuk = max(a, b)
        oran = mutlak_fark / buyuk if buyuk > 0 else 0.0
        if oran <= VEYA_ORAN_TOLERANSI:
            continue
        if mutlak_esik is not None and mutlak_fark < mutlak_esik:
            continue
        etiket = _VEYA_BESIN_ETIKETLERI[kolon]
        return None, (
            f"'{ad}': seçenekler arası {etiket} farkı %{oran * 100:.1f} > "
            f"%{VEYA_ORAN_TOLERANSI * 100:.0f} ({a:g} / {b:g}), "
            f"hangisi kullanıldığı belirsiz"
        )

    return kanonik_adlar[0], (
        f"'{ad}': ilk seçenek kullanıldı — "
        f"{kanonik_adlar[0]} {ilk['kalori_100g']:g} kcal / "
        f"{ilk['karbonhidrat_100g']:g} g kh / {ilk['sodyum_100g']:g} mg Na, "
        f"{kanonik_adlar[1]} {ikinci['kalori_100g']:g} kcal / "
        f"{ikinci['karbonhidrat_100g']:g} g kh / {ikinci['sodyum_100g']:g} mg Na "
        f"(her üçü de tolerans içinde)"
    )


def _extract_ingredient_and_amount(
    item: dict[str, Any] | str, converter: MeasurementConverter
) -> tuple[str, str]:
    """Dict veya str formatındaki malzemeyi (malzeme_adi, miktar_metni) ikilisine dönüştürür."""
    if isinstance(item, dict):
        ham_ad = str(item.get("ham_ad") or "").strip()
        ad = str(item.get("ad") or item.get("name") or "").strip()
        miktar = str(item.get("miktar") or item.get("amount") or "").strip()

        # Sessiz malzeme değiştirme yasağı: ham_ad doluysa YALNIZCA o denenir.
        # LLM'in sadeleştirdiği `ad` ancak ham_ad boşken kullanılır; aksi halde
        # "elma suyu konsantresi" sessizce "elma"ya düşer ve hesap yanlış olur.
        kaynak_ad = ham_ad or ad
        if not kaynak_ad:
            return "", miktar

        cozulen = _clean_and_resolve_ingredient_name(kaynak_ad, converter)
        malzeme_adi = cozulen if cozulen in converter.ingredient_map else kaynak_ad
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
                   karbonhidrat_100g, yag_100g, lif_100g, sodyum_100g,
                   potasyum_100g, fosfor_100g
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
                "potasyum_100g": row[9],
                "fosfor_100g": row[10],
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
    sodyum_bilinmiyor = False  # tuz önemsiz sayıldıysa sodyum 0 DEĞİL, bilinmiyor
    kismi_potasyum: float = 0.0
    kismi_fosfor: float = 0.0
    onemsiz_kalem_var = False  # önemsiz sayılan kalemler K/P'ye 0 katar: toplam alt sınır olabilir
    potasyum_bilinmiyor = False  # çözülen bir malzemenin USDA kaydında K/P ölçülmemişse 0 DEĞİL, bilinmiyor
    fosfor_bilinmiyor = False
    kapsanmayan_gram: float = 0.0  # hesaplanamayan ama kütlesi bilinen malzemelerin gramı
    kutle_bilinmiyor = False  # hesaplanamayan bir malzemenin kütlesi bilinmiyorsa kapsama hesaplanamaz
    yuksek_enerjili_eksik = False  # hesaplanamayan malzeme yağ/şeker/un... sınıfındaysa yaklaşık verilmez

    if not malzemeler:
        all_ingredients_resolved = False
        eksik_malzemeler.append("malzemeler: boş malzeme listesi")

    for raw_item in malzemeler:
        ad, miktar = _extract_ingredient_and_amount(raw_item, converter)
        if not ad:
            all_ingredients_resolved = False
            kutle_bilinmiyor = True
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

        # "X veya Y" belirsizliği: katalogda karşılığı olmayan ve 'veya' içeren
        # adlar deterministik kuraldan geçirilir (bkz. _resolve_veya_alternatifi).
        veya_notu: str | None = None
        if ad not in converter.ingredient_map and re.search(r"\s+veya\s+", ad):
            secilen, gerekce = _resolve_veya_alternatifi(
                ad, converter, conn, core_foods_cache
            )
            if secilen is None:
                all_ingredients_resolved = False
                yuksek_enerjili_eksik = yuksek_enerjili_eksik or yuksek_enerjili_mi(ad)
                bilinen = _bilinen_gram(converter, miktar)
                if bilinen is None:
                    kutle_bilinmiyor = True
                else:
                    kapsanmayan_gram += bilinen
                eksik_malzemeler.append(f"{ad} ({miktar or 'belirtilmemiş'}): {gerekce}")
                malzeme_dokumu.append(
                    IngredientNutritionBreakdown(
                        malzeme=ad,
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
                        reason=gerekce,
                    )
                )
                continue
            ad = secilen
            veya_notu = gerekce

        # Önemsiz malzeme kuralı: kuru baharat / taze yeşillik + belirsiz miktar -> 0 kcal katkı.
        if onemsiz_malzeme_mi(converter.resolve_ingredient_name(ad), miktar):
            onemsiz_kalem_var = True
            if converter.resolve_ingredient_name(ad) in TUZ_MALZEMELERI:
                sodyum_bilinmiyor = True
            malzeme_dokumu.append(
                IngredientNutritionBreakdown(
                    malzeme=ad,
                    miktar_metni=miktar,
                    gramaj=None,
                    status="trivial_zero",
                    food_id=None,
                    kalori=0.0,
                    protein_g=0.0,
                    karbonhidrat_g=0.0,
                    yag_g=0.0,
                    lif_g=0.0,
                    sodyum_mg=None,
                    reason="Önemsiz miktar kuralı: 0 kcal katkı sayıldı" + (
                        "; sodyum bilinmiyor" if converter.resolve_ingredient_name(ad) in TUZ_MALZEMELERI else ""
                    ),
                )
            )
            continue

        # Ölçü ve Gramaj Dönüşümü
        conv_res = converter.convert_to_grams(ad, miktar)
        if not conv_res.is_resolved or conv_res.food_id is None:
            all_ingredients_resolved = False
            yuksek_enerjili_eksik = yuksek_enerjili_eksik or yuksek_enerjili_mi(ad)
            bilinen = conv_res.gramaj if conv_res.gramaj is not None else _bilinen_gram(converter, miktar)
            if bilinen is None:
                kutle_bilinmiyor = True
            else:
                kapsanmayan_gram += bilinen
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
            yuksek_enerjili_eksik = yuksek_enerjili_eksik or yuksek_enerjili_mi(ad)
            if conv_res.gramaj is None:
                kutle_bilinmiyor = True
            else:
                kapsanmayan_gram += conv_res.gramaj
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
        sodyum_belirsiz = ad in sodyum_belirsiz_adlar()  # tuzsuz/analog kayıt: sodyum bilinmiyor (K/P/kcal geçerli)
        if sodyum_belirsiz:
            sodyum_bilinmiyor = True
        # USDA ölçmediyse (NULL) değer 0 sayılmaz: o besin öğesi tarif için "bilinmiyor" olur.
        if core_food.get("sodyum_100g") is None:
            sodyum_bilinmiyor = True
        ing_pot = None if core_food.get("potasyum_100g") is None else core_food["potasyum_100g"] * ratio
        ing_fos = None if core_food.get("fosfor_100g") is None else core_food["fosfor_100g"] * ratio
        if ing_pot is None:
            potasyum_bilinmiyor = True
        else:
            kismi_potasyum += ing_pot
        if ing_fos is None:
            fosfor_bilinmiyor = True
        else:
            kismi_fosfor += ing_fos

        kismi_kalori += ing_cal
        kismi_protein += ing_prot
        kismi_karbonhidrat += ing_carb
        kismi_yag += ing_fat
        kismi_lif += ing_fiber
        if not sodyum_belirsiz:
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
                sodyum_mg=None if sodyum_belirsiz else round(ing_sod, 1),
                reason=veya_notu,
                potasyum_mg=None if ing_pot is None else round(ing_pot, 1),
                fosfor_mg=None if ing_fos is None else round(ing_fos, 1),
            )
        )

    # Sonuç ve Alembic 0009 JSON Sözleşmesi
    if all_ingredients_resolved and parsed_portion is not None and parsed_portion >= 1:
        portion_cal = round(kismi_kalori / parsed_portion, 1)
        portion_prot = round(kismi_protein / parsed_portion, 2)
        portion_carb = round(kismi_karbonhidrat / parsed_portion, 2)
        portion_fat = round(kismi_yag / parsed_portion, 2)
        portion_fiber = round(kismi_lif / parsed_portion, 2)
        portion_sod = None if sodyum_bilinmiyor else round(kismi_sodyum / parsed_portion, 1)
        portion_pot = None if potasyum_bilinmiyor else round(kismi_potasyum / parsed_portion, 1)
        portion_fos = None if fosfor_bilinmiyor else round(kismi_fosfor / parsed_portion, 1)

        besin_detay_json = {
            "tam_hesaplandi": True,
            "yaklasik": False,
            "kapsama_orani": 1.0,
            "sodyum_bilinmiyor": sodyum_bilinmiyor,
            "potasyum_bilinmiyor": potasyum_bilinmiyor,
            "fosfor_bilinmiyor": fosfor_bilinmiyor,
            "mineral_alt_sinir": onemsiz_kalem_var,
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
                "potasyum_mg": portion_pot,
                "fosfor_mg": portion_fos,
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
            potasyum_mg=portion_pot,
            fosfor_mg=portion_fos,
            mineral_alt_sinir=onemsiz_kalem_var,
            besin_kaynagi=PROVENANCE_FULL,
            eksik_malzemeler=[],
            malzeme_dokumu=malzeme_dokumu,
            besin_detay_json=besin_detay_json,
            toplam_gramaj=round(toplam_gramaj, 2),
            porsiyon_sayisi=parsed_portion,
        )

    # Yaklaşık sonuç: hesaplanamayan her malzemenin kütlesi BİLİNİYORSA ve hesaplananlar toplam
    # kütlenin en az %85'iyse porsiyon başı değerler "~" ile gösterilebilir. Aksi halde kısmi kalır.
    kapsama_orani: float | None = None
    if (
        not kutle_bilinmiyor
        and parsed_portion is not None
        and parsed_portion >= 1
        and malzemeler
        and toplam_gramaj > 0
    ):
        kapsama_orani = round(toplam_gramaj / (toplam_gramaj + kapsanmayan_gram), 4)
    yaklasik = (
        kapsama_orani is not None
        and kapsama_orani >= YAKLASIK_KAPSAMA_ESIGI
        and not yuksek_enerjili_eksik
    )

    if yaklasik:
        besin_detay_json = {
            "tam_hesaplandi": False,
            "yaklasik": True,
            "kapsama_orani": kapsama_orani,
            "sodyum_bilinmiyor": True,
            "potasyum_bilinmiyor": potasyum_bilinmiyor,
            "fosfor_bilinmiyor": fosfor_bilinmiyor,
            # Kapsanmayan malzemenin K/P'si eksiktir: yaklaşık K/P bir ALT SINIRDIR (az göstermek riskli yöndür).
            "mineral_alt_sinir": True,
            "eksik_malzemeler": eksik_malzemeler,
            "porsiyon_sayisi": parsed_portion,
            "toplam_gramaj": round(toplam_gramaj, 2),
            "malzeme_dokumu": [d.to_dict() for d in malzeme_dokumu],
            "porsiyon_basina": {
                "kalori": round(kismi_kalori / parsed_portion, 1),
                "protein_g": round(kismi_protein / parsed_portion, 2),
                "karbonhidrat_g": round(kismi_karbonhidrat / parsed_portion, 2),
                "yag_g": round(kismi_yag / parsed_portion, 2),
                "lif_g": round(kismi_lif / parsed_portion, 2),
                "sodyum_mg": None,
                "potasyum_mg": None if potasyum_bilinmiyor else round(kismi_potasyum / parsed_portion, 1),
                "fosfor_mg": None if fosfor_bilinmiyor else round(kismi_fosfor / parsed_portion, 1),
            },
        }
        return RecipeNutritionResult(
            tam_hesaplandi=False,
            kalori=round(kismi_kalori / parsed_portion, 1),
            protein_g=round(kismi_protein / parsed_portion, 2),
            karbonhidrat_g=round(kismi_karbonhidrat / parsed_portion, 2),
            yag_g=round(kismi_yag / parsed_portion, 2),
            lif_g=round(kismi_lif / parsed_portion, 2),
            sodyum_mg=None,  # kapsanmayan malzemenin sodyumu bilinmiyor
            potasyum_mg=None if potasyum_bilinmiyor else round(kismi_potasyum / parsed_portion, 1),
            fosfor_mg=None if fosfor_bilinmiyor else round(kismi_fosfor / parsed_portion, 1),
            mineral_alt_sinir=True,
            besin_kaynagi=PROVENANCE_PARTIAL,
            eksik_malzemeler=eksik_malzemeler,
            malzeme_dokumu=malzeme_dokumu,
            besin_detay_json=besin_detay_json,
            toplam_gramaj=round(toplam_gramaj, 2),
            porsiyon_sayisi=parsed_portion,
            yaklasik=True,
            kapsama_orani=kapsama_orani,
        )

    # Fail-Closed Kısmi Sonuç: Ana makrolar None
    besin_detay_json = {
        "tam_hesaplandi": False,
        "yaklasik": False,
        "kapsama_orani": kapsama_orani,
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
            "potasyum_mg": round(kismi_potasyum, 1) if kismi_potasyum > 0 and not potasyum_bilinmiyor else None,
            "fosfor_mg": round(kismi_fosfor, 1) if kismi_fosfor > 0 and not fosfor_bilinmiyor else None,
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
