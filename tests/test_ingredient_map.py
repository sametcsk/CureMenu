"""Malzeme Eşleme Kataloğu ve Provenans Bütünlük Testleri (Faz 3).

Doğrulanan Alanlar:
1. `data/ingredient_nutrition_map.json` varlığı ve JSON şeması.
2. `data/ingredient_nutrition_map.provenance.json` SHA256 bütünlük kilidi.
3. Eşleşen tüm `food_id`'lerin `core_foods_usda_sr_legacy.csv` tablosunda referans bütünlüğü (FK).
4. Sık kullanılan temel gıdaların (yumurta, muz, yulaf, süt, zeytinyağı vb.) harita bütünlüğü.
5. Hacim ve parça yoğunluklarının fiziksel geçerlilik sınırları.
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest

HARITA_JSON = Path("data/ingredient_nutrition_map.json")
PROVENANS_JSON = Path("data/ingredient_nutrition_map.provenance.json")
CORE_FOODS_CSV = Path("data/core_foods_usda_sr_legacy.csv")


@pytest.fixture(scope="module")
def map_data() -> dict:
    assert HARITA_JSON.exists(), f"Eksik dosya: {HARITA_JSON}"
    with open(HARITA_JSON, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def provenance_data() -> dict:
    assert PROVENANS_JSON.exists(), f"Eksik dosya: {PROVENANS_JSON}"
    with open(PROVENANS_JSON, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def core_foods_ids() -> set[str]:
    assert CORE_FOODS_CSV.exists(), f"Eksik dosya: {CORE_FOODS_CSV}"
    with open(CORE_FOODS_CSV, encoding="utf-8", newline="") as f:
        return {row["food_id"] for row in csv.DictReader(f)}


class TestIngredientMapIntegrity:
    """Harita ve provenans dosya bütünlüğü testleri."""

    def test_dosyalar_mevcut(self) -> None:
        assert HARITA_JSON.is_file()
        assert PROVENANS_JSON.is_file()

    def test_sha256_provenans_eslesmesi(self, provenance_data: dict) -> None:
        with open(HARITA_JSON, "rb") as f:
            hesaplanan_sha = hashlib.sha256(f.read()).hexdigest()
        assert provenance_data["sha256"] == hesaplanan_sha
        assert provenance_data["dataset"] == "ingredient_nutrition_map"
        assert provenance_data["version"] == "usda_sr_legacy_v1"

    def test_toplam_malzeme_sayisi(self, map_data: dict, provenance_data: dict) -> None:
        assert len(map_data) >= 150
        assert len(map_data) == provenance_data["total_ingredients"]
        assert provenance_data["mapped_count"] >= 140

    def test_core_foods_referans_butunlugu(
        self, map_data: dict, core_foods_ids: set[str]
    ) -> None:
        for tr_ad, item in map_data.items():
            food_id = item.get("food_id")
            if item.get("status") == "mapped":
                assert food_id is not None, f"'{tr_ad}' mapped ama food_id None"
                assert (
                    food_id in core_foods_ids
                ), f"'{tr_ad}' food_id ({food_id}) core_foods_usda_sr_legacy.csv içinde YOK!"


class TestCoreIngredientsCoverage:
    """Temel Türk mutfağı malzemelerinin doğru haritalandığının testi."""

    @pytest.mark.parametrize(
        "malzeme,beklenen_food_id",
        [
            ("yumurta", "01123"),
            ("muz", "09040"),
            ("elma", "09003"),
            ("yulaf ezmesi", "08120"),
            ("süt", "01211"),
            ("zeytinyağı", "04053"),
            ("yoğurt", "01116"),
            ("bal", "19296"),
            ("ceviz", "12155"),
            ("domates", "11529"),
            ("salatalık", "11205"),
            ("sarımsak", "11215"),
            ("tavuk göğsü", "05064"),
        ],
    )
    def test_temel_malzemeler_dogru_eslesti(
        self, map_data: dict, malzeme: str, beklenen_food_id: str
    ) -> None:
        assert malzeme in map_data, f"'{malzeme}' haritada bulunamadı"
        item = map_data[malzeme]
        assert item["status"] == "mapped"
        assert item["food_id"] == beklenen_food_id

    @pytest.mark.parametrize(
        "malzeme,beklenen_food_id",
        [
            # Kıyma varyantları — canlı tariflerde 13 geçiş
            ("az yağlı dana kıyma", "23562"),
            ("az yağlı kıyma", "23562"),
            ("kıyma", "23562"),
            ("yağsız kıyma", "23557"),
            # Diğer Sınıf A katalog boşlukları
            ("antep fıstığı içi", "12151"),
            ("panko", "18069"),
            ("cheddar", "01009"),
        ],
    )
    def test_kapsam_boslugu_yeni_malzemeler_eslesti(
        self, map_data: dict, malzeme: str, beklenen_food_id: str
    ) -> None:
        """Sınıf A katalog boşlukları doğrulanmış USDA kayıtlarına bağlandı."""
        assert malzeme in map_data, f"'{malzeme}' haritada bulunamadı"
        item = map_data[malzeme]
        assert item["status"] == "mapped"
        assert item["food_id"] == beklenen_food_id

    def test_su_varyantlari_musluk_suyu_kaydina_baglandi(self, map_data: dict) -> None:
        """'su' ve sıcaklık varyantları USDA 14429 (tap water) kaydına gider.

        14429 kendi `food_portion` verisinde cup satırı taşımaz ama `fl oz`
        (29.6 g) ve `liter` (1000 g) satırı taşır. US tanımı gereği
        1 cup = 8 fl oz olduğundan yoğunluk kaydın KENDİ verisinden türetilir:
        236.8 g/cup. Bu bir varsayım değil birim çevrimidir.
        """
        for ad in ("su", "soğuk su", "ılık su", "sıcak su", "kaynar su", "buz"):
            assert ad in map_data, ad
            item = map_data[ad]
            assert item["status"] == "mapped", ad
            assert item["food_id"] == "14429", ad
            assert item["density_cup_g"] is not None, ad
            assert abs(item["density_cup_g"] - 236.8) < 0.1, ad

    def test_fl_oz_satiri_olmayan_kayit_hacim_kazanmaz(self, map_data: dict) -> None:
        """12108'in tek porsiyonu ağırlık birimi `oz`; türetme onu açmamalıdır."""
        for ad in ("rendelenmiş hindistancevizi", "hindistan cevizi unu"):
            assert ad in map_data, ad
            item = map_data[ad]
            assert item["status"] == "mapped", ad
            assert item["food_id"] == "12108", ad
            assert item["density_cup_g"] is None, ad
            assert item["density_tbsp_g"] is None, ad
            assert item["density_tsp_g"] is None, ad

    def test_kuru_dut_varyantlari_taze_dut_kaydina_baglanmaz(
        self, map_data: dict
    ) -> None:
        """Kurutulmuş dut USDA SR Legacy'de YOKTUR; tek kayıt 09190 'Mulberries, raw'.

        Kurutma su kaybettirir: 100 g kuru dut, 100 g taze duta eşit değildir.
        'kurutulmuş kayısı -> taze kayısı' hatasının aynısıdır.
        """
        for ad in ("kuru dut", "dut kurusu", "dut kurusu (öğütülmüş)"):
            assert ad in map_data, ad
            assert map_data[ad]["status"] == "no_usda_equivalent", ad
            assert map_data[ad]["food_id"] is None, ad
            assert map_data[ad]["food_id"] != "09190", ad

    def test_biber_salcasi_cig_biber_kaydina_baglanmaz(self, map_data: dict) -> None:
        """Salça yoğunlaştırılmış ve tuzludur; çiğ kırmızı biber (11821) değildir."""
        assert "biber salçası" in map_data
        item = map_data["biber salçası"]
        assert item["status"] == "no_usda_equivalent"
        assert item["food_id"] is None

    def test_islenmis_hurma_urunleri_butun_hurma_kaydina_baglanmaz(
        self, map_data: dict
    ) -> None:
        """İşlenmiş ürün ≠ bütün meyve: şurup ve suyu 09087'ye çözülmez.

        Hurma ezmesi ise BU KURALIN DIŞINDADIR: ezme bütün hurmanın kendisidir,
        bileşimi değişmez; yalnız fiziksel formu (dolayısıyla yoğunluğu) farklıdır
        -> eşleme korunur, hacim porsiyonu devralınmaz.
        """
        for ad in ("hurma şurubu", "hurma suyu"):
            assert ad in map_data, ad
            item = map_data[ad]
            assert item["status"] == "no_usda_equivalent", ad
            assert item["food_id"] is None, ad

    def test_yogunluk_mirasi_almayanlar_hacim_tasimaz(self, map_data: dict) -> None:
        """Öğütülmüş/patlatılmış/ezilmiş formlar hedef kaydın cup porsiyonunu devralmaz."""
        for ad, beklenen_food_id in (
            ("badem unu", "12062"),
            ("karabuğday patlağı", "20009"),
            ("fındık ezmesi", "12120"),
            ("hurma ezmesi", "09087"),
        ):
            assert ad in map_data, ad
            item = map_data[ad]
            assert item["status"] == "mapped", ad
            assert item["food_id"] == beklenen_food_id, ad
            assert item["density_cup_g"] is None, ad
            assert item["density_tbsp_g"] is None, ad
            assert item["density_tsp_g"] is None, ad

    def test_kefir_geri_alindi(self, map_data: dict) -> None:
        """TR sade kefir tam yağlıdır; USDA lowfat kaydı ±%15 bandının dışındadır."""
        for ad in ("kefir", "sade kefir"):
            assert ad in map_data, ad
            assert map_data[ad]["status"] == "no_usda_equivalent", ad
            assert map_data[ad]["food_id"] is None, ad

    def test_fiziksel_yogunluk_araliklari(self, map_data: dict) -> None:
        for tr_ad, item in map_data.items():
            if item.get("status") != "mapped":
                continue
            cup_g = item.get("density_cup_g")
            tbsp_g = item.get("density_tbsp_g")
            tsp_g = item.get("density_tsp_g")

            if cup_g is not None:
                assert (
                    5.0 <= cup_g <= 400.0
                ), f"'{tr_ad}' density_cup_g={cup_g} fiziksel limitlerin dışında"
            if tbsp_g is not None:
                assert (
                    0.5 <= tbsp_g <= 30.0
                ), f"'{tr_ad}' density_tbsp_g={tbsp_g} fiziksel limitlerin dışında"
            if tsp_g is not None:
                assert (
                    0.1 <= tsp_g <= 10.0
                ), f"'{tr_ad}' density_tsp_g={tsp_g} fiziksel limitlerin dışında"


@pytest.mark.parametrize("ad,food_id,usda_adi", [
    ("bulgur", "20012", "Bulgur, dry"),  # tarif gramajı çiğ (kuru) bulgur; pişmiş 20013 DEĞİL
    ("şeker", "19335", "Sugars, granulated"),
    ("toz şeker", "19335", "Sugars, granulated"),
])
def test_gorev24b_bulgur_ve_seker_kendi_usda_kaydina_eslenir(map_data, ad, food_id, usda_adi):
    giris = map_data[ad]
    assert (giris["status"], giris["food_id"], giris["food_name_en"]) == ("mapped", food_id, usda_adi)
