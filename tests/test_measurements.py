"""Deterministik Mutfak Ölçü Dönüştürücüsü Birim ve Regresyon Testleri (Faz 3).

Doğrulanan Kritik Alanlar:
1. Miktar ve Türkçe kesir ayrıştırma (1/2, 1.5, yarım, çeyrek, bir buçuk).
2. İki adımlı hacim dönüşüm mimarisi (TR Birim -> Hacim Oranı -> USDA Yoğunluk).
3. Hindistan cevizi benchmark senaryosu (1 sb su vs 1 sb rendelenmiş hindistan cevizi).
4. Adet / boy / parça gramajları (yumurta, muz, elma, sarımsak vb.).
5. Fail-closed kuralı ("yeteri kadar", "göz kararı", "1 avuç" için gramaj=None).
"""

from __future__ import annotations

import pytest

from src.quality.measurements import (
    MeasurementConverter,
    MeasurementResult,
    convert_measurement_to_grams,
    get_measurement_converter,
)


@pytest.fixture(scope="module")
def converter() -> MeasurementConverter:
    return get_measurement_converter()


class TestQuantityParsing:
    """Miktar ve kesir ayrıştırma testleri."""

    def test_duz_sayilar(self, converter: MeasurementConverter) -> None:
        assert converter.parse_quantity("100 g") == (100.0, "g")
        assert converter.parse_quantity("2 adet") == (2.0, "adet")
        assert converter.parse_quantity("1.5 su bardağı") == (1.5, "su bardağı")
        assert converter.parse_quantity("2,5 yk") == (2.5, "yk")

    def test_sayisal_kesirler(self, converter: MeasurementConverter) -> None:
        assert converter.parse_quantity("1/2 çay kaşığı") == (0.5, "çay kaşığı")
        assert converter.parse_quantity("3/4 su bardağı") == (0.75, "su bardağı")
        assert converter.parse_quantity("1 1/2 yemek kaşığı") == (1.5, "yemek kaşığı")
        assert converter.parse_quantity("1 tam 1/2 yk") == (1.5, "yk")

    def test_turkce_metin_kesirleri(self, converter: MeasurementConverter) -> None:
        assert converter.parse_quantity("yarım muz") == (0.5, "muz")
        assert converter.parse_quantity("yarim elma") == (0.5, "elma")
        assert converter.parse_quantity("çeyrek limon") == (0.25, "limon")
        assert converter.parse_quantity("bir buçuk su bardağı") == (1.5, "su bardağı")
        assert converter.parse_quantity("iki buçuk yk") == (2.5, "yk")

    def test_sayisiz_metinler(self, converter: MeasurementConverter) -> None:
        assert converter.parse_quantity("yeteri kadar") == (None, "yeteri kadar")
        assert converter.parse_quantity("göz kararı") == (None, "göz kararı")
        assert converter.parse_quantity("") == (None, "")
        assert converter.parse_quantity(None) == (None, "")


class TestExactMassConversions:
    """Doğrudan gram/kilogram ağırlık birimi dönüşüm testleri."""

    def test_gram_dogrudan_cevrilir(self, converter: MeasurementConverter) -> None:
        res = converter.convert_to_grams("yulaf ezmesi", "100 g")
        assert res.is_resolved
        assert res.status == "exact_mass"
        assert res.gramaj == 100.0

    def test_kilogram_grama_cevrilir(self, converter: MeasurementConverter) -> None:
        res = converter.convert_to_grams("domates", "0.5 kg")
        assert res.is_resolved
        assert res.status == "exact_mass"
        assert res.gramaj == 500.0


class TestTwoStepVolumetricConversions:
    """İki adımlı hacim dönüşüm mimarisi testleri."""

    def test_su_bardagi_sut_hesabi(self, converter: MeasurementConverter) -> None:
        # 1 US Cup süt ≈ 244g. 1 su bardağı = 200ml -> (200 / 236.588) * 244 ≈ 206.26g
        res = converter.convert_to_grams("süt", "1 su bardağı")
        assert res.is_resolved
        assert res.status == "density_volume"
        assert res.food_id == "01211"
        assert 200.0 <= res.gramaj <= 215.0

    def test_yemek_kasigi_zeytinyagi(self, converter: MeasurementConverter) -> None:
        # 1 US Tbsp zeytinyağı ≈ 13.5g. 1 yk = 15ml -> (15 / 14.7868) * 13.5 ≈ 13.69g
        res = converter.convert_to_grams("zeytinyağı", "1 yemek kaşığı")
        assert res.is_resolved
        assert res.status == "density_volume"
        assert res.food_id == "04053"
        assert 13.0 <= res.gramaj <= 14.5

    def test_cay_kasigi_tarcin(self, converter: MeasurementConverter) -> None:
        # 1 US Tsp tarçın ≈ 2.6g. 1 çk = 5ml -> (5 / 4.9289) * 2.6 ≈ 2.64g
        res = converter.convert_to_grams("tarçın", "1 çay kaşığı")
        assert res.is_resolved
        assert res.status == "density_volume"
        assert res.food_id == "02010"
        assert 2.0 <= res.gramaj <= 3.5

    def test_su_bardagi_un_hesabi(self, converter: MeasurementConverter) -> None:
        # 1 US Cup un ≈ 120-125g. 1 su bardağı (200ml) ≈ 100-110g olmalıdır. Asla düz 200g olamaz!
        res = converter.convert_to_grams("tam buğday unu", "1 su bardağı")
        assert res.is_resolved
        assert res.status == "density_volume"
        assert 95.0 <= res.gramaj <= 115.0


class TestYogunlukBenchmarkScenario:
    """Yoğunluk Benchmark Senaryosu (Mimari Plan Kanıtı).

    1 su bardağı su (≈200g) ile 1 su bardağı yulaf ezmesi (≈68.5g) aynı hacimde
    olmasına rağmen yoğunluk farkından dolayı belirgin şekilde farklı kütle
    üretmelidir. Düz/sabit 200g varsayımı ÇÖKER.
    """

    def test_yulaf_ezmesi_vs_su_yogunluk_farki(
        self, converter: MeasurementConverter
    ) -> None:
        res = converter.convert_to_grams("yulaf ezmesi", "1 su bardağı")
        assert res.is_resolved
        assert res.status == "density_volume"
        assert res.food_id == "08120"

        # USDA 08120 cup = 81g.
        # 1 su bardağı = 200 ml -> 200 / 236.588 * 81g ≈ 68.47g (tolerans +-%3)
        assert 66.42 <= res.gramaj <= 70.53

        # Düz 200g kabul edilmediğinin kesin ispatı
        assert abs(res.gramaj - 200.0) > 100.0

    def test_hindistan_cevizi_kendi_cup_porsiyonu_olmadan_cozulmez(
        self, converter: MeasurementConverter
    ) -> None:
        """12108'in tek USDA porsiyonu `oz`; hacim ölçüsü fail-closed kalmalı."""
        res = converter.convert_to_grams(
            "rendelenmiş hindistancevizi", "1 su bardağı"
        )
        assert not res.is_resolved
        assert res.gramaj is None
        assert res.status == "unresolvable"

        # Aynı malzeme gram ile verildiğinde eşleşme doğru çalışır
        res_gram = converter.convert_to_grams("rendelenmiş hindistancevizi", "50 g")
        assert res_gram.is_resolved
        assert res_gram.food_id == "12108"
        assert res_gram.gramaj == 50.0


class TestPieceWeights:
    """Adet / niteleyici parça ağırlığı testleri."""

    def test_yumurta_adet_agirligi(self, converter: MeasurementConverter) -> None:
        # USDA 01123: 1 large egg = 50.0g
        res = converter.convert_to_grams("yumurta", "1 adet")
        assert res.is_resolved
        assert res.status == "piece_weight"
        assert res.food_id == "01123"
        assert res.gramaj == 50.0

    def test_muz_orta_boy_agirligi(self, converter: MeasurementConverter) -> None:
        # USDA 09040: 1 medium banana = 118.0g
        res = converter.convert_to_grams("muz", "1 orta boy")
        assert res.is_resolved
        assert res.status == "piece_weight"
        assert res.food_id == "09040"
        assert res.gramaj == 118.0

    def test_yarim_muz_agirligi(self, converter: MeasurementConverter) -> None:
        res = converter.convert_to_grams("muz", "yarım muz")
        assert res.is_resolved
        assert res.status == "piece_weight"
        assert res.gramaj == round(118.0 * 0.5, 2)

    def test_elma_adet_agirligi(self, converter: MeasurementConverter) -> None:
        # USDA 09003: 1 medium apple = 182.0g
        res = converter.convert_to_grams("elma", "1 adet")
        assert res.is_resolved
        assert res.status == "piece_weight"
        assert res.food_id == "09003"
        assert res.gramaj == 182.0

    def test_sarimsak_dis_agirligi(self, converter: MeasurementConverter) -> None:
        # USDA 11215: 1 clove garlic = 3.0g
        res = converter.convert_to_grams("sarımsak", "2 diş")
        assert res.is_resolved
        assert res.status == "piece_weight"
        assert res.food_id == "11215"
        assert res.gramaj == 6.0


class TestFailClosedUnresolvable:
    """Ölçülemeyen ve belirsiz mutfak ifadelerinde fail-closed davranışı."""

    @pytest.mark.parametrize(
        "miktar_str",
        [
            "yeteri kadar",
            "yeterince",
            "göz kararı",
            "isteğe bağlı",
            "1 tutam",
            "1 avuç",
            "1 çimdik",
            "1 ölçek",
            "servis için",
        ],
    )
    def test_olculemeyen_ifadeler_fail_closed(
        self, converter: MeasurementConverter, miktar_str: str
    ) -> None:
        res = converter.convert_to_grams("tuz", miktar_str)
        assert not res.is_resolved
        assert res.gramaj is None
        assert res.status == "unresolvable"
        assert res.reason is not None

    def test_bilinmeyen_malzeme_fail_closed(
        self, converter: MeasurementConverter
    ) -> None:
        res = converter.convert_to_grams("uydurma_malzeme_xyz", "100 g")
        assert not res.is_resolved
        assert res.gramaj is None
        assert res.status == "unknown_ingredient"

    def test_usda_karsiligi_olmayan_malzeme(
        self, converter: MeasurementConverter
    ) -> None:
        res = converter.convert_to_grams("sumak", "1 tatlı kaşığı")
        assert not res.is_resolved
        assert res.gramaj is None
        assert res.status == "no_usda_equivalent"


class TestYogunlukMirasYok:
    """Hacim ölçüsünde yoğunluk yalnızca hedef kaydın KENDİ USDA verisinden gelir.

    Founder onaylı GENEL EŞLEME KURALI: hedef kaydın kendi `food_portion` cup
    satırı yoksa hacimle ölçülen malzeme unresolvable kalır. Bu, ml yolunda da
    geçerlidir; su yoğunluğu (1 ml = 1 g) varsayımı sessiz bir uydurmadır.
    """

    def test_ml_hacminde_yogunluk_yoksa_su_varsayimi_yapilmaz(
        self, converter: MeasurementConverter
    ) -> None:
        res = converter.convert_to_grams("hindistan cevizi unu", "100 ml")
        assert not res.is_resolved
        assert res.gramaj is None
        assert res.status == "unresolvable"
        assert res.reason is not None

    def test_tr_hacminde_yogunluk_yoksa_fail_closed_korunur(
        self, converter: MeasurementConverter
    ) -> None:
        res = converter.convert_to_grams("hindistan cevizi unu", "1 su bardağı")
        assert not res.is_resolved
        assert res.gramaj is None
        assert res.status == "unresolvable"

    def test_kendi_yogunlugu_olan_kayit_hacimde_cozulur(
        self, converter: MeasurementConverter
    ) -> None:
        res = converter.convert_to_grams("yulaf ezmesi", "100 ml")
        assert res.is_resolved
        assert res.status == "density_volume"

    def test_findik_ezmesi_hacimde_cozulmez_gramda_cozulur(
        self, converter: MeasurementConverter
    ) -> None:
        """Ezme, bütün fındığın (12120) cup/tbsp yoğunluğunu devralmaz.

        Besin bileşimi aynıdır (aynı gıda, aynı yağ oranı), yalnız fiziksel form
        farklıdır; bu yüzden eşleme korunur ama hacim porsiyonu devralınmaz.
        """
        res = converter.convert_to_grams("fındık ezmesi", "1 yemek kaşığı")
        assert not res.is_resolved
        assert res.gramaj is None
        assert res.status == "unresolvable"

        res_gram = converter.convert_to_grams("fındık ezmesi", "20 g")
        assert res_gram.is_resolved
        assert res_gram.status == "exact_mass"
        assert res_gram.food_id == "12120"
        assert res_gram.gramaj == 20.0


class TestSiviFlOzTuretmesi:
    """Sıvı kayıtlarda hacim yoğunluğu `fl oz` / `liter` porsiyonundan türetilir.

    USDA bazı sıvı kayıtlarında (14429 musluk suyu, 14210 espresso) `cup`
    satırı yoktur ama `fl oz` ve `liter` satırı vardır. US tanımı gereği
    1 cup = 8 fl oz olduğu için bu türetme bir varsayım değil, birim
    çevrimidir ve kaydın KENDİ verisinden gelir. Başka kayıttan asla.
    """

    def test_su_bardagi_su_cozulur(self, converter: MeasurementConverter) -> None:
        """14429 'fl oz' = 29.6 g -> cup = 236.8 g; 1 su bardağı (200 ml) ≈ 200 g."""
        res = converter.convert_to_grams("su", "1 su bardağı")
        assert res.is_resolved
        assert res.status == "density_volume"
        assert res.food_id == "14429"
        assert 198.0 <= res.gramaj <= 202.0

    def test_ml_ile_su_cozulur(self, converter: MeasurementConverter) -> None:
        res = converter.convert_to_grams("su", "200 ml")
        assert res.is_resolved
        assert res.status == "density_volume"
        assert res.food_id == "14429"
        assert 198.0 <= res.gramaj <= 202.0

    def test_buz_da_ayni_kayittan_cozulur(
        self, converter: MeasurementConverter
    ) -> None:
        res = converter.convert_to_grams("buz", "1 su bardağı")
        assert res.is_resolved
        assert res.status == "density_volume"
        assert res.food_id == "14429"
        assert 198.0 <= res.gramaj <= 202.0

    def test_yemek_kasigi_su_cozulur(self, converter: MeasurementConverter) -> None:
        """1 yemek kaşığı = 15 ml -> ≈15 g. Türetme tbsp seviyesine de iner."""
        res = converter.convert_to_grams("su", "1 yemek kaşığı")
        assert res.is_resolved
        assert res.status == "density_volume"
        assert 14.0 <= res.gramaj <= 16.0

    def test_fl_oz_satiri_olmayan_kayit_hala_cozulmez(
        self, converter: MeasurementConverter
    ) -> None:
        """12108'in tek porsiyonu `oz` (ağırlık); türetme onu AÇMAMALIDIR."""
        for ad in ("rendelenmiş hindistancevizi", "hindistan cevizi unu"):
            res = converter.convert_to_grams(ad, "1 su bardağı")
            assert not res.is_resolved, ad
            assert res.gramaj is None, ad
            assert res.status == "unresolvable", ad

    def test_yogunluk_mirasi_almayanlar_turetmeden_etkilenmez(
        self, converter: MeasurementConverter
    ) -> None:
        """Form farkı kuralı türetmeden önce gelir; ezmeler hâlâ hacimde kapalı."""
        for ad in ("fındık ezmesi", "hurma ezmesi", "badem unu"):
            res = converter.convert_to_grams(ad, "1 su bardağı")
            assert not res.is_resolved, ad
            assert res.gramaj is None, ad
            assert res.status == "unresolvable", ad


class TestKuruTazeVeFormHatalari:
    """Mevcut haritadaki kuru/taze ve ürün-formu eşleme hatalarının regresyon kilidi."""

    def test_dut_kurusu_hacimde_taze_dut_kaydina_cozulmez(
        self, converter: MeasurementConverter
    ) -> None:
        """09190 'Mulberries, raw' TAZE duttur; kuru dut ona düşmemelidir."""
        for ad in ("dut kurusu", "kuru dut", "dut kurusu (öğütülmüş)"):
            res = converter.convert_to_grams(ad, "1 su bardağı")
            assert not res.is_resolved, ad
            assert res.gramaj is None, ad
            assert res.food_id != "09190", ad
            assert res.food_id is None, ad
            assert res.status == "no_usda_equivalent", ad

    def test_dut_kurusu_gramda_da_cozulmez(
        self, converter: MeasurementConverter
    ) -> None:
        """Katalog karşılığı olmadığı için gram ölçüsünde de fail-closed kalır."""
        res = converter.convert_to_grams("dut kurusu", "50 g")
        assert not res.is_resolved
        assert res.gramaj is None
        assert res.status == "no_usda_equivalent"

    def test_biber_salcasi_hicbir_biber_kaydina_cozulmez(
        self, converter: MeasurementConverter
    ) -> None:
        """Salça yoğunlaştırılmış ve tuzludur; hiçbir çiğ biber kaydına düşemez."""
        for miktar in ("2 yemek kaşığı", "30 g", "1 çay kaşığı"):
            res = converter.convert_to_grams("biber salçası", miktar)
            assert not res.is_resolved, miktar
            assert res.gramaj is None, miktar
            assert res.food_id is None, miktar
            assert res.status == "no_usda_equivalent", miktar

    def test_islenmis_hurma_urunleri_butun_hurma_kaydina_cozulmez(
        self, converter: MeasurementConverter
    ) -> None:
        """Şurup ve su işlenmiş üründür; 09087 (bütün hurma) karşılığı değildir."""
        for ad in ("hurma şurubu", "hurma suyu"):
            res = converter.convert_to_grams(ad, "2 yemek kaşığı")
            assert not res.is_resolved, ad
            assert res.gramaj is None, ad
            assert res.food_id is None, ad
            assert res.food_id != "09087", ad
            assert res.status == "no_usda_equivalent", ad

    def test_hurma_ezmesi_hacimde_cozulmez_gramda_cozulur(
        self, converter: MeasurementConverter
    ) -> None:
        """Ezme bütün hurmanın kendisidir: eşleme korunur, yoğunluk devralınmaz."""
        res = converter.convert_to_grams("hurma ezmesi", "1 su bardağı")
        assert not res.is_resolved
        assert res.gramaj is None
        assert res.status == "unresolvable"

        res_gram = converter.convert_to_grams("hurma ezmesi", "40 g")
        assert res_gram.is_resolved
        assert res_gram.status == "exact_mass"
        assert res_gram.food_id == "09087"
        assert res_gram.gramaj == 40.0

