"""Deterministik Mutfak Ölçü Dönüştürücüsü (Faz 3).

Bu modül, Türk mutfağı ölçü birimlerini (su bardağı, yemek kaşığı, adet, vb.)
iki adımlı deterministik dönüşüm mimarisiyle gram ağırlığına çevirir:

    Adım 1 (Malzemeden Bağımsız Hacim Oranı):
        TR Mutfak Ölçüsü -> Mililitre -> US Hacim Birimi (Cup, Tbsp, Tsp)
    Adım 2 (Malzemeye Özel USDA Yoğunluk / Porsiyon Uygulaması):
        US Hacim Birimi * USDA Gram Ağırlığı -> Nihai Gramaj

Ölçülemeyen ("yeteri kadar", "göz kararı", "1 avuç") veya USDA porsiyonu
bulunmayan malzemelerde fail-closed davranarak `gramaj=None` döner ve
durumu `unresolvable` olarak raporlar.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

VARSAYILAN_HARITA_YOLU = (
    Path(__file__).resolve().parent.parent.parent
    / "data"
    / "ingredient_nutrition_map.json"
)

# ============================================================================
# ADIM 1: TÜRK MUTFAĞI HACİM SABİTLERİ VE US HACİM ORANLARI
# ============================================================================
# 1 US Cup = 236.5882365 ml
# 1 US Tablespoon = 14.78676478125 ml
# 1 US Teaspoon = 4.92892159375 ml
ML_PER_US_CUP = 236.5882365
ML_PER_US_TBSP = 14.78676478125
ML_PER_US_TSP = 4.92892159375

# Türk mutfağı standart kap hacimleri (ml)
TR_HACIM_ML: dict[str, float] = {
    "su bardağı": 200.0,
    "su bardagi": 200.0,
    "bardak": 200.0,
    "sb": 200.0,
    "çay bardağı": 100.0,
    "cay bardagi": 100.0,
    "çb": 100.0,
    "cb": 100.0,
    "kahve fincanı": 75.0,
    "kahve fincani": 75.0,
    "fincan": 75.0,
    "kase": 200.0,
    "kâse": 200.0,
    "yemek kaşığı": 15.0,
    "yemek kasigi": 15.0,
    "çorba kaşığı": 15.0,
    "corba kasigi": 15.0,
    "yk": 15.0,
    "tatlı kaşığı": 7.5,
    "tatli kasigi": 7.5,
    "tk": 7.5,
    "çay kaşığı": 5.0,
    "cay kasigi": 5.0,
    "çk": 5.0,
    "ck": 5.0,
}

# Malzemeden bağımsız US hacim çarpanları (1 TR Birim = X US Birim)
TR_TO_US_CUP: dict[str, float] = {
    birim: round(ml / ML_PER_US_CUP, 8) for birim, ml in TR_HACIM_ML.items()
}
TR_TO_US_TBSP: dict[str, float] = {
    birim: round(ml / ML_PER_US_TBSP, 8) for birim, ml in TR_HACIM_ML.items()
}
TR_TO_US_TSP: dict[str, float] = {
    birim: round(ml / ML_PER_US_TSP, 8) for birim, ml in TR_HACIM_ML.items()
}

# Doğrudan ağırlık / hacim birimleri
DOGRUDAN_GRAM_BIRIMLERI: dict[str, float] = {
    "g": 1.0,
    "gr": 1.0,
    "gram": 1.0,
    "kg": 1000.0,
    "kilogram": 1000.0,
    "kilo": 1000.0,
    "mg": 0.001,
    "miligram": 0.001,
}

DOGRUDAN_ML_BIRIMLERI: dict[str, float] = {
    "ml": 1.0,
    "mililitre": 1.0,
    "l": 1000.0,
    "lt": 1000.0,
    "litre": 1000.0,
    "cl": 10.0,
    "dl": 100.0,
}

# Adet / Sayı belirten birimler ve USDA parça niteleyicisi eşleşmesi
ADET_BIRIMLERI: dict[str, str] = {
    "adet": "default",
    "tane": "default",
    "orta boy": "medium",
    "orta": "medium",
    "büyük boy": "large",
    "buyuk boy": "large",
    "büyük": "large",
    "buyuk": "large",
    "küçük boy": "small",
    "kucuk boy": "small",
    "küçük": "small",
    "kucuk": "small",
    "dilim": "slice",
    "diş": "clove",
    "dis": "clove",
    "yaprak": "leaf",
    "dal": "sprig",
    "sap": "stalk",
    "baş": "head",
    "bas": "head",
}

# Kesinlikle hesaplanamayan / öznel mutfak terimleri (Fail-closed)
OLCULEMEYEN_TERIMLER: tuple[str, ...] = (
    "yeteri kadar",
    "yeterince",
    "yeteri miktarda",
    "isteğe bağlı",
    "istege bagli",
    "göz kararı",
    "goz karari",
    "arzuya göre",
    "arzuya gore",
    "damak tadına göre",
    "damak tadina gore",
    "bir miktar",
    "birkaç",
    "birkac",
    "tutam",
    "avuç",
    "avuc",
    "çimdik",
    "cimdik",
    "ölçek",
    "olcek",
    "servis için",
    "süslemek için",
    "üzeri için",
    "uzeri icin",
)

# Türkçe metin kesir karşılıkları
METIN_KESIRLERI: dict[str, float] = {
    "yarım": 0.5,
    "yarim": 0.5,
    "çeyrek": 0.25,
    "ceyrek": 0.25,
    "bir buçuk": 1.5,
    "bir bucuk": 1.5,
    "iki buçuk": 2.5,
    "iki bucuk": 2.5,
    "üç buçuk": 3.5,
    "uc bucuk": 3.5,
    "dört buçuk": 4.5,
    "dort bucuk": 4.5,
}

RE_KESIR_SAYI = re.compile(r"^(\d+)\s*/\s*(\d+)$")
RE_TAM_KESIR = re.compile(r"^(\d+)\s+(\d+)\s*/\s*(\d+)$")
RE_TAM_METIN_KESIR = re.compile(r"^(\d+)\s+(yarım|yarim|çeyrek|ceyrek)$", re.I)


# USDA porsiyon açıklamasında hacim/ağırlık/paket/kesit anlamı taşıyan sözcükler: bunlar bütün "adet" değildir.
_RE_PARCA_OLMAYAN_PORSIYON = re.compile(
    r"\b(cup|cups|tbsp|tablespoon|tablespoons|tsp|teaspoon|teaspoons|pint|pints|quart|quarts|gallon|gallons|fl oz|oz|lb|ml|l|g|package|packages|pkg|container|can|jar|packet|bottle|nlea|half|halves|wedge|wedges|slice|slices)\b"
)

_UNICODE_KESIRLER: dict[str, str] = {
    "½": "1/2",
    "¼": "1/4",
    "¾": "3/4",
    "⅓": "1/3",
    "⅔": "2/3",
}

_RE_PARANTEZ_OLCU = re.compile(
    r"^(?:paket|kutu|kavanoz|şişe|sise|poşet|poset|teneke|bardak|kase|kâse|dilim|adet)\s*\(\s*(\d+(?:\.\d+)?)\s*(g|gr|gram|kg|ml|l|lt)\s*\)$"
)


def niteleyici_adet_mi(birim: str) -> bool:
    """Boyut niteleyicisiz ("adet", "tane", "orta boy") parça birimi mi? Küçük/büyük için False."""
    return (birim or "").strip().lower() in ("", "adet", "tane", "orta boy", "orta", "adet orta boy", "tane orta boy")


def tek_usda_parca_agirligi(item: dict[str, Any]) -> float | None:
    """Gıdanın USDA porsiyonları arasında hacim/ağırlık/paket OLMAYAN, 1 adetlik TEK kayıt (ya da çoksa tek "medium" kayıt) varsa gramı."""
    adaylar = [
        p for p in (item.get("portions") or [])
        if float(p.get("amount") or 0) == 1.0
        and p.get("gram_weight")
        and not _RE_PARCA_OLMAYAN_PORSIYON.search(str(p.get("modifier") or "").lower())
    ]
    if len(adaylar) > 1:
        # Birden çok boy varsa yalnız "medium" olan seçilir; o da tek değilse tahmin edilmez.
        adaylar = [p for p in adaylar if "medium" in str(p.get("modifier") or "").lower()]
    if len(adaylar) != 1:
        return None
    return float(adaylar[0]["gram_weight"])


@dataclass(frozen=True)
class MeasurementResult:
    """Tek bir malzemenin ölçüm dönüşüm sonucu (DTO)."""

    gramaj: float | None
    status: str
    birim: str
    miktar: float | None
    food_id: str | None
    reason: str | None = None

    @property
    def is_resolved(self) -> bool:
        return self.gramaj is not None and self.gramaj > 0.0


class MeasurementConverter:
    """USDA SR Legacy ve food_portion tabanlı deterministik ölçü dönüştürücü."""

    def __init__(self, ingredient_map_path: Path | str | None = None) -> None:
        self.map_path = (
            Path(ingredient_map_path)
            if ingredient_map_path
            else VARSAYILAN_HARITA_YOLU
        )
        self._map_cache: dict[str, dict[str, Any]] | None = None

    @property
    def ingredient_map(self) -> dict[str, dict[str, Any]]:
        if self._map_cache is None:
            if not self.map_path.exists():
                logger.warning(
                    "Ingredient nutrition map dosyası bulunamadı: %s", self.map_path
                )
                self._map_cache = {}
            else:
                with open(self.map_path, encoding="utf-8") as f:
                    self._map_cache = json.load(f)
        return self._map_cache

    def parse_quantity(self, miktar_str: str | float | int | None) -> tuple[float | None, str]:
        """Serbest metin miktar ifadesini sayısal değer ve birime ayrıştırır.

        Örnekler:
            "1.5 su bardağı" -> (1.5, "su bardağı")
            "1/2 çay kaşığı" -> (0.5, "çay kaşığı")
            "1 tam 1/2 yk"  -> (1.5, "yk")
            "yarım muz"      -> (0.5, "muz")
            "100 g"          -> (100.0, "g")
            "yeteri kadar"   -> (None, "yeteri kadar")
        """
        if miktar_str is None:
            return None, ""

        if isinstance(miktar_str, (int, float)):
            return float(miktar_str), ""

        metin = str(miktar_str).strip().lower()
        if not metin:
            return None, ""

        # Virgülü noktaya çevir ve Unicode kesirleri (½, ¼, ¾) ayrıştırılabilir ASCII kesre aç
        metin_norm = metin.replace(",", ".")
        for uk, ascii_k in _UNICODE_KESIRLER.items():
            if uk in metin_norm:
                metin_norm = metin_norm.replace(uk, f" {ascii_k} ")
        metin_norm = re.sub(r"\s+", " ", metin_norm).strip()

        # 1. Tam metin kesir kontrolü ("bir buçuk", "iki buçuk" vb.)
        for txt_kesir, val in METIN_KESIRLERI.items():
            if metin_norm.startswith(txt_kesir):
                kalan = metin_norm[len(txt_kesir) :].strip()
                return val, kalan

        # 2. Tam sayılı kesir: "1 1/2 su bardağı" veya "1 tam 1/2"
        metin_norm = re.sub(r"\btam\b", "", metin_norm).strip()
        m_tam_kesir = re.match(r"^(\d+)\s+(\d+)\s*/\s*(\d+)(.*)$", metin_norm)
        if m_tam_kesir:
            tam = float(m_tam_kesir.group(1))
            pay = float(m_tam_kesir.group(2))
            payda = float(m_tam_kesir.group(3))
            kalan = m_tam_kesir.group(4).strip()
            if payda > 0:
                return round(tam + (pay / payda), 4), kalan

        # 3. Sayı + yarım/çeyrek: "1 yarım muz", "2 çeyrek elma"
        m_tam_metin = re.match(r"^(\d+)\s+(yarım|yarim|çeyrek|ceyrek)(.*)$", metin_norm)
        if m_tam_metin:
            tam = float(m_tam_metin.group(1))
            kesir_str = m_tam_metin.group(2)
            kalan = m_tam_metin.group(3).strip()
            kesir_val = 0.5 if "yar" in kesir_str else 0.25
            return round(tam + kesir_val, 4), kalan

        # 4. Düz kesir: "1/2 su bardağı", "3/4 tatlı kaşığı"
        m_kesir = re.match(r"^(\d+)\s*/\s*(\d+)(.*)$", metin_norm)
        if m_kesir:
            pay = float(m_kesir.group(1))
            payda = float(m_kesir.group(2))
            kalan = m_kesir.group(3).strip()
            if payda > 0:
                return round(pay / payda, 4), kalan

        # 5. Düz ondalık / tamsayı: "1.5 su bardağı", "100 g", "2 adet"
        m_sayi = re.match(r"^(\d+(?:\.\d+)?)(.*)$", metin_norm)
        if m_sayi:
            sayi = float(m_sayi.group(1))
            kalan = m_sayi.group(2).strip()
            return sayi, kalan

        # Sayı bulunamadı (serbest metin, örn. "yeteri kadar", "göz kararı")
        return None, metin_norm

    def resolve_ingredient_name(self, raw_name: str) -> str:
        """Malzeme adını temizler ve eşleme sözlüğündeki kanonik isme normalize eder."""
        ad = raw_name.strip().lower()
        ad = re.sub(r"\s+", " ", ad)
        return ad

    def convert_to_grams(
        self,
        ingredient_name: str,
        miktar_str: str | float | int | None,
        birim_str: str | None = None,
    ) -> MeasurementResult:
        """Malzeme ve miktar/birim girdisini deterministik gramaja dönüştürür.

        Parametreler:
            ingredient_name: Malzeme adı (örn. "yulaf ezmesi", "süt", "zeytinyağı")
            miktar_str: Miktar metni (örn. "1 su bardağı", "100 g", "1.5", 2)
            birim_str: Ayrı verilmiş birim varsa (örn. "su bardağı", "adet", "g")
        """
        kanonik_ad = self.resolve_ingredient_name(ingredient_name)

        # 1. Miktar ve Birim Ayrıştırma
        sayisal_miktar, kalan_birim = self.parse_quantity(miktar_str)
        birim = (birim_str or kalan_birim or "").strip().lower()
        if birim.startswith("silme "):
            birim = birim[6:].strip()

        # Malzeme haritasından kaydı çek
        item = self.ingredient_map.get(kanonik_ad)
        food_id = item.get("food_id") if item else None

        # 2. Fail-Closed Ölçülemeyen Terim Kontrolü
        tum_metin = f"{miktar_str or ''} {birim_str or ''}".strip().lower()
        for olculemez in OLCULEMEYEN_TERIMLER:
            if olculemez in tum_metin:
                return MeasurementResult(
                    gramaj=None,
                    status="unresolvable",
                    birim=birim or olculemez,
                    miktar=sayisal_miktar,
                    food_id=food_id,
                    reason=f"Ölçülemeyen / isteğe bağlı ifade içeriyor: '{olculemez}'",
                )

        if sayisal_miktar is None or sayisal_miktar <= 0.0:
            return MeasurementResult(
                gramaj=None,
                status="unresolvable",
                birim=birim,
                miktar=sayisal_miktar,
                food_id=food_id,
                reason="Sayısal miktar tespit edilemedi veya sıfır/negatif",
            )

        # 3. Malzeme Haritada Yoksa veya USDA Karşılığı Yoksa (Fail-Closed)
        if item is None:
            return MeasurementResult(
                gramaj=None,
                status="unknown_ingredient",
                birim=birim,
                miktar=sayisal_miktar,
                food_id=None,
                reason=f"Malzeme eşleme kataloğunda bulunamadı: '{kanonik_ad}'",
            )

        if item.get("status") == "no_usda_equivalent":
            return MeasurementResult(
                gramaj=None,
                status="no_usda_equivalent",
                birim=birim,
                miktar=sayisal_miktar,
                food_id=None,
                reason=item.get("unresolvable_reason")
                or "USDA SR Legacy veri tabanında eşdeğeri yok",
            )

        # 3b. Kap + parantez içi açık ağırlık/hacim: "1 paket (165 g)" -> 165 g
        m_po = _RE_PARANTEZ_OLCU.match(birim.replace(",", "."))
        if m_po:
            alt_miktar = round(sayisal_miktar * float(m_po.group(1)), 4)
            alt_birim = m_po.group(2)
            if alt_birim in DOGRUDAN_GRAM_BIRIMLERI:
                return MeasurementResult(
                    gramaj=round(alt_miktar * DOGRUDAN_GRAM_BIRIMLERI[alt_birim], 2),
                    status="exact_mass",
                    birim=birim,
                    miktar=alt_miktar,
                    food_id=food_id,
                )
            sayisal_miktar = alt_miktar
            birim = alt_birim

        # 4. Doğrudan Ağırlık Birimi Kontrolü (g, kg, mg - Malzemeden bağımsız)
        birim_norm = re.sub(r"[^\w]", "", birim)
        for g_birim, carpan in DOGRUDAN_GRAM_BIRIMLERI.items():
            if birim_norm == g_birim or birim == g_birim:
                return MeasurementResult(
                    gramaj=round(sayisal_miktar * carpan, 2),
                    status="exact_mass",
                    birim=birim,
                    miktar=sayisal_miktar,
                    food_id=food_id,
                )

        # Eğer birim metni malzeme adının kendisi veya parçası ise (örn: "yarım muz", "1 elma") adet kabul et
        if birim == kanonik_ad or (birim and birim in kanonik_ad) or kanonik_ad.endswith(birim):
            birim = "adet"

        # 5. Doğrudan Hacim Birimleri (ml, l, litre) -> Yoğunluk ile gramaj hesabı
        for ml_birim, ml_carpan in DOGRUDAN_ML_BIRIMLERI.items():
            if birim_norm == ml_birim or birim == ml_birim:
                toplam_ml = sayisal_miktar * ml_carpan
                us_cup_amount = toplam_ml / ML_PER_US_CUP
                density_cup = item.get("density_cup_g")
                if density_cup is not None:
                    gramaj = round(us_cup_amount * density_cup, 2)
                    return MeasurementResult(
                        gramaj=gramaj,
                        status="density_volume",
                        birim=birim,
                        miktar=sayisal_miktar,
                        food_id=food_id,
                    )
                # Yoğunluk mirası yasağı: hedef kaydın KENDİ USDA cup verisi
                # yoksa hacim çözülemez. Su varsayımı (1 ml = 1 g) sessiz bir
                # uydurmadır; un, kuru meyve, peynir gibi gıdalarda gramajı
                # 2-3 katına çıkarır. Fail-closed kalır.
                return MeasurementResult(
                    gramaj=None,
                    status="unresolvable",
                    birim=birim,
                    miktar=sayisal_miktar,
                    food_id=food_id,
                    reason=f"USDA SR Legacy ({food_id}) gıdasında '{birim}' için hacim/yoğunluk verisi yok",
                )

        # 6. Türk Mutfağı Hacim Ölçüleri (İki Adımlı Dönüşüm)
        # Adım 1: TR Hacim -> US Hacim Birimi
        # Adım 2: US Hacim * USDA Yoğunluk Gramajı
        for tr_birim in TR_HACIM_ML:
            if birim == tr_birim or birim.startswith(tr_birim):
                # Önce en spesifik US birimini dene (Cup -> Tbsp -> Tsp)
                if "kaşık" in tr_birim or "kasik" in tr_birim or tr_birim in ("yk", "tk", "çk", "ck"):
                    if "çay" in tr_birim or "cay" in tr_birim or tr_birim in ("çk", "ck"):
                        us_tsp = sayisal_miktar * TR_TO_US_TSP[tr_birim]
                        tsp_g = item.get("density_tsp_g")
                        if tsp_g is not None:
                            return MeasurementResult(
                                gramaj=round(us_tsp * tsp_g, 2),
                                status="density_volume",
                                birim=tr_birim,
                                miktar=sayisal_miktar,
                                food_id=food_id,
                            )
                    # Yemek / tatlı kaşığı -> Tbsp
                    us_tbsp = sayisal_miktar * TR_TO_US_TBSP[tr_birim]
                    tbsp_g = item.get("density_tbsp_g")
                    if tbsp_g is not None:
                        return MeasurementResult(
                            gramaj=round(us_tbsp * tbsp_g, 2),
                            status="density_volume",
                            birim=tr_birim,
                            miktar=sayisal_miktar,
                            food_id=food_id,
                        )

                # Bardak / kase / fincan veya kaşık fallback -> Cup
                us_cup = sayisal_miktar * TR_TO_US_CUP[tr_birim]
                cup_g = item.get("density_cup_g")
                if cup_g is not None:
                    return MeasurementResult(
                        gramaj=round(us_cup * cup_g, 2),
                        status="density_volume",
                        birim=tr_birim,
                        miktar=sayisal_miktar,
                        food_id=food_id,
                    )

                # Hacim yoğunluğu bulunamadı
                return MeasurementResult(
                    gramaj=None,
                    status="unresolvable",
                    birim=tr_birim,
                    miktar=sayisal_miktar,
                    food_id=food_id,
                    reason=f"USDA SR Legacy ({food_id}) gıdasında '{tr_birim}' için hacim/yoğunluk verisi yok",
                )

        # 7. Adet / Nitelik Bazlı Birimler (Parça Ağırlığı)
        piece_weights = item.get("piece_weights_g", {})
        for adet_terim, niteleyici in ADET_BIRIMLERI.items():
            if birim == adet_terim or birim.startswith(adet_terim) or birim == "":
                # İlgili parça niteleyicisi veya default ağırlık
                piece_g = piece_weights.get(niteleyici) or piece_weights.get("default")
                if piece_g is not None:
                    return MeasurementResult(
                        gramaj=round(sayisal_miktar * piece_g, 2),
                        status="piece_weight",
                        birim=birim or "adet",
                        miktar=sayisal_miktar,
                        food_id=food_id,
                    )

        # USDA'nın bu gıdaya ait TEK parça porsiyonu varsa (örn. "cucumber (8-1/4")", 301 g)
        # düz "adet" / "orta boy" için onun ağırlığı kullanılır. Birden çok aday, boyut
        # niteleyicisi (küçük/büyük) veya hacim/paket porsiyonu varsa tahmin edilmez.
        if niteleyici_adet_mi(birim):
            parca_g = tek_usda_parca_agirligi(item)
            if parca_g is not None:
                return MeasurementResult(
                    gramaj=round(sayisal_miktar * parca_g, 2),
                    status="usda_portion",
                    birim=birim or "adet",
                    miktar=sayisal_miktar,
                    food_id=food_id,
                )

        # Hiçbir birim kuralı eşleşmedi
        return MeasurementResult(
            gramaj=None,
            status="unresolvable",
            birim=birim,
            miktar=sayisal_miktar,
            food_id=food_id,
            reason=f"Tanımlanamayan ölçü birimi veya eksik USDA porsiyon verisi: '{birim}'",
        )


_DEFAULT_CONVERTER: MeasurementConverter | None = None


def get_measurement_converter() -> MeasurementConverter:
    """Varsayılan ölçü dönüştürücü tekil örneğini (singleton) döner."""
    global _DEFAULT_CONVERTER
    if _DEFAULT_CONVERTER is None:
        _DEFAULT_CONVERTER = MeasurementConverter()
    return _DEFAULT_CONVERTER


def convert_measurement_to_grams(
    ingredient_name: str,
    miktar_str: str | float | int | None,
    birim_str: str | None = None,
) -> MeasurementResult:
    """Modül seviyesi yardımcı fonksiyon: Malzeme ölçüsünü gramaja çevirir."""
    return get_measurement_converter().convert_to_grams(
        ingredient_name, miktar_str, birim_str
    )
