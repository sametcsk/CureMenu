"""Tests for deterministic recipe nutrition calculation engine (Faz 4)."""
import json
import os
import sqlite3
import pytest

from src.quality.measurements import MeasurementConverter


@pytest.fixture()
def seeded_db(test_db_path):
    """Ensure core_foods table is created and seeded with USDA SR Legacy data in test db."""
    from src.database import _ensure_db
    from scripts.build_core_foods_dataset import VARSAYILAN_CIKTI
    from scripts.seed_core_foods import core_foods_yukle

    _ensure_db()
    core_foods_yukle(VARSAYILAN_CIKTI, test_db_path)
    return test_db_path


def test_calculate_recipe_nutrition_simple_full(seeded_db):
    """Test 1: Simple full calculation with clean mass, volume and piece measurements."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    malzemeler = [
        {"ad": "yulaf ezmesi", "miktar": "100 g"},
        {"ad": "süt", "miktar": "200 ml"},
        {"ad": "muz", "miktar": "1 adet"},
    ]
    result = calculate_recipe_nutrition(malzemeler, porsiyon_sayisi=1, conn=conn)

    assert result.tam_hesaplandi is True
    assert result.besin_kaynagi == "usda_sr_legacy_v1"
    assert result.eksik_malzemeler == []
    assert result.porsiyon_sayisi == 1
    assert result.kalori is not None and result.kalori > 0
    assert result.protein_g is not None and result.protein_g > 0
    assert result.karbonhidrat_g is not None and result.karbonhidrat_g > 0
    assert result.yag_g is not None and result.yag_g > 0
    assert result.lif_g is not None and result.lif_g > 0
    assert result.sodyum_mg is not None and result.sodyum_mg > 0
    assert len(result.malzeme_dokumu) == 3

    # Check Alembic 0009 JSON contract
    detay = result.besin_detay_json
    assert detay["tam_hesaplandi"] is True
    assert detay["eksik_malzemeler"] == []
    assert detay["porsiyon_sayisi"] == 1
    assert "porsiyon_basina" in detay
    assert detay["porsiyon_basina"]["kalori"] == result.kalori

    conn.close()


def test_calculate_recipe_nutrition_coconut_density_benchmark(seeded_db):
    """Test 2: Coconut density benchmark (1 su bardağı ~ 67.6g, NOT 200g water density)."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    malzemeler = [{"ad": "rendelenmiş hindistan cevizi", "miktar": "1 su bardağı"}]
    result = calculate_recipe_nutrition(malzemeler, porsiyon_sayisi=1, conn=conn)

    assert result.tam_hesaplandi is True
    assert result.besin_kaynagi == "usda_sr_legacy_v1"
    assert len(result.malzeme_dokumu) == 1

    dokum = result.malzeme_dokumu[0]
    assert dokum.gramaj is not None
    # 1 US cup = 80g -> 1 TR su bardağı (200ml) = 80 * (200 / 236.588) = 67.628g
    assert 65.0 < dokum.gramaj < 70.0
    # USDA 12104 raw coconut 100g is 354 kcal -> 67.63g should be ~239.4 kcal
    assert 230.0 < result.kalori < 250.0

    conn.close()


def test_calculate_recipe_nutrition_unresolvable_salt_fail_closed(seeded_db):
    """Test 3: 'Yeteri kadar tuz' must fail closed without setting macros to 0.0."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    malzemeler = [
        {"ad": "yulaf ezmesi", "miktar": "100 g"},
        {"ad": "tuz", "miktar": "yeteri kadar"},
    ]
    result = calculate_recipe_nutrition(malzemeler, porsiyon_sayisi=1, conn=conn)

    assert result.tam_hesaplandi is False
    assert result.besin_kaynagi == "usda_partial_v1"
    # STRICT FAIL-CLOSED NON-ZERO INVARIANT
    assert result.kalori is None
    assert result.protein_g is None
    assert result.karbonhidrat_g is None
    assert result.yag_g is None
    assert result.lif_g is None
    assert result.sodyum_mg is None

    assert any("tuz" in item for item in result.eksik_malzemeler)

    # Partial details must be present in JSON
    detay = result.besin_detay_json
    assert detay["tam_hesaplandi"] is False
    assert len(detay["eksik_malzemeler"]) >= 1
    assert "kismi_toplam" in detay
    assert detay["kismi_toplam"]["kalori"] is not None

    conn.close()


def test_calculate_recipe_nutrition_unmapped_food_fail_closed(seeded_db):
    """Test 4: Unmapped food name must fail closed and appear in eksik_malzemeler."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    malzemeler = [
        {"ad": "yulaf ezmesi", "miktar": "100 g"},
        {"ad": "mars_meyvesi_bilinmeyen_99", "miktar": "50 g"},
    ]
    result = calculate_recipe_nutrition(malzemeler, porsiyon_sayisi=1, conn=conn)

    assert result.tam_hesaplandi is False
    assert result.besin_kaynagi == "usda_partial_v1"
    assert result.kalori is None
    assert result.protein_g is None
    assert any("mars_meyvesi" in item for item in result.eksik_malzemeler)

    conn.close()


def test_calculate_recipe_nutrition_portion_division(seeded_db):
    """Test 5: 5-portion recipe divides total macros by 5."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    malzemeler = [{"ad": "yulaf ezmesi", "miktar": "500 g"}]

    # Single portion calculation
    res_1 = calculate_recipe_nutrition(malzemeler, porsiyon_sayisi=1, conn=conn)
    # 5 portion calculation with string "5 kişilik"
    res_5 = calculate_recipe_nutrition(malzemeler, porsiyon_sayisi="5 kişilik", conn=conn)

    assert res_5.tam_hesaplandi is True
    assert res_5.porsiyon_sayisi == 5
    assert res_5.besin_kaynagi == "usda_sr_legacy_v1"

    # Porsiyon başına kalori tam olarak 1/5 olmalı (yuvarlama toleransı 0.2)
    assert abs(res_5.kalori - (res_1.kalori / 5.0)) < 0.2
    assert abs(res_5.protein_g - (res_1.protein_g / 5.0)) < 0.1
    assert abs(res_5.karbonhidrat_g - (res_1.karbonhidrat_g / 5.0)) < 0.1

    conn.close()


def test_calculate_recipe_nutrition_ambiguous_portion_fail_closed(seeded_db):
    """Test 6: Ambiguous portion strings ('4-6 porsiyon', 'Belirtilmemiş', '2,5 kase') must fail closed."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    malzemeler = [{"ad": "yulaf ezmesi", "miktar": "100 g"}]

    for ambiguous_portion in ["4-6 porsiyon", "Belirtilmemiş", "2,5 kase", "450-550 ml", "Çoklu porsiyon", None]:
        res = calculate_recipe_nutrition(malzemeler, porsiyon_sayisi=ambiguous_portion, conn=conn)
        assert res.tam_hesaplandi is False
        assert res.besin_kaynagi == "usda_partial_v1"
        assert res.kalori is None
        assert res.protein_g is None
        assert any("porsiyon" in item for item in res.eksik_malzemeler)
        assert res.besin_detay_json["porsiyon_sayisi"] is None

    conn.close()


def test_parse_portion_count_sayilabilir_servis_birimleri():
    """Sayılabilir servis birimleri ('dilim', 'top', 'taco', 'dürüm') porsiyon adedi olarak ayrıştırılır.

    Gerçek verideki karşılıkları: '30 dilim' (baklava), '15 dilim', '8 dilim',
    '10 dilim', '1 top', '1 taco', '1 adet top', '1 adet dürüm'.
    """
    from src.quality.nutrition import parse_portion_count

    # 'dilim' — canlı veride 6 tarif
    assert parse_portion_count("30 dilim") == 30
    assert parse_portion_count("15 dilim") == 15
    assert parse_portion_count("10 dilim") == 10
    assert parse_portion_count("8 dilim") == 8

    # Tekil sayılabilir servis adları
    assert parse_portion_count("1 top") == 1
    assert parse_portion_count("1 taco") == 1

    # "N adet <servis adı>" biçimi
    assert parse_portion_count("1 adet top") == 1
    assert parse_portion_count("1 adet dürüm") == 1
    assert parse_portion_count("2 adet dilim") == 2

    # Mevcut birimler bozulmamalı
    assert parse_portion_count("1 adet") == 1
    assert parse_portion_count("5 kişilik") == 5
    assert parse_portion_count("2 porsiyon") == 2
    assert parse_portion_count(4) == 4


def test_parse_portion_count_aciklayici_parantez_temizlenir():
    """Sonda yer alan açıklayıcı parantez porsiyon adedini değiştirmez, ayıklanır.

    Gerçek verideki karşılıkları: '1 porsiyon (tarif tamamı)', '1 bardak (250 ml)'.
    """
    from src.quality.nutrition import parse_portion_count

    assert parse_portion_count("1 porsiyon (tarif tamamı)") == 1
    assert parse_portion_count("1 bardak (250 ml)") == 1
    assert parse_portion_count("12 dilim (küçük boy)") == 12


def test_parse_portion_count_belirsiz_ifadeler_fail_closed_kalir():
    """Gerçekten belirsiz porsiyon ifadeleri parser genişletmesinden sonra da None döner."""
    from src.quality.nutrition import parse_portion_count

    belirsizler = [
        "Belirtilmemiş",
        "Çoklu porsiyon",
        "4-6 porsiyon",
        "8-10 porsiyon",
        "2,5 kase",
        "450-550 ml",
        "500 g",
        "bilinmiyor",
        "",
        None,
        0,
        -3,
        2.5,
    ]
    for belirsiz in belirsizler:
        assert parse_portion_count(belirsiz) is None, f"beklenen None: {belirsiz!r}"


def test_calculate_recipe_nutrition_dilim_porsiyonu_boler(seeded_db):
    """'N dilim' porsiyonu toplam makroları N'e bölerek tam hesaplama üretir."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    malzemeler = [{"ad": "yulaf ezmesi", "miktar": "400 g"}]

    res_1 = calculate_recipe_nutrition(malzemeler, porsiyon_sayisi=1, conn=conn)
    res_4 = calculate_recipe_nutrition(malzemeler, porsiyon_sayisi="4 dilim", conn=conn)

    assert res_4.tam_hesaplandi is True
    assert res_4.besin_kaynagi == "usda_sr_legacy_v1"
    assert res_4.porsiyon_sayisi == 4
    assert res_4.eksik_malzemeler == []
    assert abs(res_4.kalori - (res_1.kalori / 4.0)) < 0.2

    conn.close()


def test_malzeme_adindaki_aciklayici_parantez_ayiklanir(seeded_db):
    """'bitter çikolata (%70)' katalog boşluğu değil, normalizasyon eksiğidir.

    Sondaki açıklayıcı parantez ayıklanınca mevcut 'bitter çikolata' (19904)
    kaydına düşmelidir; yeni USDA verisi gerekmez.
    """
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    referans = calculate_recipe_nutrition(
        [{"ad": "bitter çikolata", "miktar": "20 g"}], porsiyon_sayisi=1, conn=conn
    )
    assert referans.tam_hesaplandi is True

    for varyant in ["bitter çikolata (%70)", "bitter çikolata (%80)", "bitter çikolata (%90 kakao)"]:
        res = calculate_recipe_nutrition(
            [{"ad": varyant, "miktar": "20 g"}], porsiyon_sayisi=1, conn=conn
        )
        assert res.tam_hesaplandi is True, f"{varyant} çözülemedi: {res.eksik_malzemeler}"
        assert res.besin_kaynagi == "usda_sr_legacy_v1"
        assert res.malzeme_dokumu[0].food_id == "19904"
        assert abs(res.kalori - referans.kalori) < 0.01

    conn.close()


def test_kavrulmus_sifati_cig_gidaya_dusmez(seeded_db):
    """'kavrulmuş kıyma' çıplak 'kıyma'ya (23562) düşmez — pişmiş/çiğ bileşim farkı."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    res = calculate_recipe_nutrition(
        [{"ad": "kavrulmuş kıyma", "miktar": "150 g"}], porsiyon_sayisi=1, conn=conn
    )
    assert res.malzeme_dokumu[0].food_id != "23562"
    assert res.tam_hesaplandi is False

    conn.close()


def test_kozlenmis_sifati_cig_gidaya_dusmez(seeded_db):
    """'közlenmiş kırmızı biber' çıplak 'kırmızı biber'e (11821) düşmez.

    Közleme su kaybettirir; 100g közlenmiş biber 100g çiğ bibere eşit değildir.
    Harita adımında açık kayıt eklenecek; o zamana kadar fail-closed doğru davranış.
    """
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    res = calculate_recipe_nutrition(
        [{"ad": "közlenmiş kırmızı biber", "miktar": "190 g"}], porsiyon_sayisi=1, conn=conn
    )
    assert res.malzeme_dokumu[0].food_id != "11821"
    assert res.tam_hesaplandi is False

    conn.close()


def test_parantez_ayiklama_eslesmeyen_adi_bozmaz(seeded_db):
    """Parantez ayıklama yalnızca katalogda karşılığı olan ada düşerse uygulanır."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    # Parantezsiz hali de katalogda yok -> fail-closed korunmalı
    res = calculate_recipe_nutrition(
        [{"ad": "mars_meyvesi_bilinmeyen_99 (taze)", "miktar": "50 g"}],
        porsiyon_sayisi=1,
        conn=conn,
    )
    assert res.tam_hesaplandi is False
    assert res.besin_kaynagi == "usda_partial_v1"
    assert res.kalori is None

    conn.close()


def test_ham_ad_eslesmezse_llm_adina_dusulmez(seeded_db):
    """(a) 'elma suyu konsantresi' katalogda yok -> sessizce 'elma'ya düşmez, fail-closed kalır.

    Not: motorun eşleşmeyen malzeme için bastığı statü `unknown_ingredient`
    (bkz. src/quality/measurements.py:344); `unmatched_food` adı yalnızca
    plan dokümanında geçer, kodda karşılığı yoktur.
    """
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    res = calculate_recipe_nutrition(
        [{"ham_ad": "elma suyu konsantresi", "ad": "elma", "miktar": "2 yemek kaşığı"}],
        porsiyon_sayisi=1,
        conn=conn,
    )

    assert res.tam_hesaplandi is False
    assert res.besin_kaynagi == "usda_partial_v1"
    assert res.kalori is None
    assert len(res.malzeme_dokumu) == 1
    dokum = res.malzeme_dokumu[0]
    assert dokum.malzeme == "elma suyu konsantresi"
    assert dokum.status == "unknown_ingredient"
    assert dokum.food_id is None

    conn.close()


def test_yumurta_beyazi_yumurtaya_dusmez(seeded_db):
    """(b) 'yumurta beyazı' katalogda yok -> tam yumurta (01123) kaydına düşmez."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    res = calculate_recipe_nutrition(
        [{"ham_ad": "yumurta beyazı", "ad": "yumurta", "miktar": "2 adet"}],
        porsiyon_sayisi=1,
        conn=conn,
    )

    assert res.tam_hesaplandi is False
    assert res.malzeme_dokumu[0].malzeme == "yumurta beyazı"
    assert res.malzeme_dokumu[0].food_id != "01123"

    conn.close()


def test_kurutulmus_sifati_taze_gidaya_dusmez(seeded_db):
    """(c) 'kurutulmuş kayısı' taze kayısıya (09021) düşmez — kalori farkı ~5 kat."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    res = calculate_recipe_nutrition(
        [{"ham_ad": "kurutulmuş kayısı", "ad": "kurutulmuş kayısı", "miktar": "200g"}],
        porsiyon_sayisi=1,
        conn=conn,
    )

    assert res.malzeme_dokumu[0].food_id != "09021"
    assert res.tam_hesaplandi is False

    conn.close()


def test_ham_ad_bossa_ad_kullanilir(seeded_db):
    """(d) ham_ad boşsa `ad` kullanılır — geriye dönük uyumluluk korunur."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    res = calculate_recipe_nutrition(
        [{"ham_ad": "", "ad": "yulaf", "miktar": "100 g"}], porsiyon_sayisi=1, conn=conn
    )

    assert res.tam_hesaplandi is True, res.eksik_malzemeler
    assert res.malzeme_dokumu[0].food_id == "08120"

    conn.close()


def test_ham_ad_buyuk_harfli_olsa_da_cozulur(seeded_db):
    """(e) ham_ad yalnızca büyük/küçük harf farkıysa normalize edilip çözülür."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    res = calculate_recipe_nutrition(
        [{"ham_ad": "Yulaf", "ad": "yulaf", "miktar": "100 g"}], porsiyon_sayisi=1, conn=conn
    )

    assert res.tam_hesaplandi is True, res.eksik_malzemeler
    assert res.malzeme_dokumu[0].food_id == "08120"

    conn.close()


def test_calculate_recipe_nutrition_string_malzemeler_support(seeded_db):
    """Test 7: Support string format ingredients alongside dict format."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    # List of strings "100 g yulaf ezmesi"
    malzemeler = ["100 g yulaf ezmesi", "200 ml süt"]
    res = calculate_recipe_nutrition(malzemeler, porsiyon_sayisi="2 porsiyon", conn=conn)

    assert res.tam_hesaplandi is True
    assert res.porsiyon_sayisi == 2
    assert res.kalori is not None and res.kalori > 0
    assert len(res.malzeme_dokumu) == 2

    conn.close()


def test_backfill_script_dry_run_and_apply(seeded_db, tmp_path):
    """Test 8: Backfill script dry-run leaves DB unchanged, while apply creates backup and updates."""
    from scripts.backfill_recipe_macros import run_backfill

    # Insert a mock verified recipe with legacy LLM macros
    conn = sqlite3.connect(seeded_db)
    conn.execute(
        "INSERT INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, porsiyon, kalori, protein_g, karbonhidrat_g, yag_g, lif_g, sodyum_mg, besin_kaynagi, onaylayan_uzman, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            "r-backfill-test",
            "Test Yulaf Kasesi",
            "kahvaltı",
            json.dumps([{"ad": "yulaf ezmesi", "miktar": "100 g"}, {"ad": "süt", "miktar": "200 ml"}]),
            "1 porsiyon",
            999.0,  # Old bogus LLM estimate
            50.0,
            120.0,
            30.0,
            15.0,
            100.0,
            "",  # Empty legacy provenance
            "dyt-test",
            "2026-09-20T00:00:00Z",
        ),
    )
    conn.commit()
    conn.close()

    # 1. Test dry-run: DB must NOT change
    report_dry = run_backfill(db_path=seeded_db, dry_run=True)
    assert report_dry["total"] >= 1
    assert report_dry["updated"] == 0

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM verified_recipes WHERE recipe_id = 'r-backfill-test'").fetchone()
    assert row["kalori"] == 999.0  # Unchanged
    assert row["besin_kaynagi"] == ""
    conn.close()

    # 2. Test apply: Backup must be created and DB updated
    backup_dir = str(tmp_path / "backups")
    report_apply = run_backfill(db_path=seeded_db, dry_run=False, backup_dir=backup_dir)
    assert report_apply["updated"] >= 1
    assert report_apply["backup_path"] is not None
    assert os.path.exists(report_apply["backup_path"])

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM verified_recipes WHERE recipe_id = 'r-backfill-test'").fetchone()
    assert row["kalori"] != 999.0  # Updated to USDA value
    assert row["besin_kaynagi"] == "usda_sr_legacy_v1"
    assert row["besin_detay_json"] != "{}"
    detay = json.loads(row["besin_detay_json"])
    assert detay["tam_hesaplandi"] is True
    conn.close()


# ---------------------------------------------------------------------------
# "X veya Y" belirsizliği — Founder onaylı deterministik kural (Faz 4).
#
# Kural: iki seçeneğin kcal/100g farkı büyük olanın %15'i içindeyse ilk seçenek
# kullanılır ve döküme "ilk seçenek kullanıldı" notu düşülür. Fark bundan
# büyükse ya da seçeneklerden biri katalogda yoksa malzeme fail-closed kalır.
# ---------------------------------------------------------------------------


def test_veya_secenekleri_yakinsa_ilk_secenek_kullanilir(seeded_db):
    """04047 (892 kcal) ile 04053 (884 kcal) farkı %0.9 -> ilk seçenek + not."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    malzemeler = [
        {
            "ham_ad": "Hindistan cevizi yağı veya zeytinyağı",
            "ad": "hindistan cevizi yağı",
            "miktar": "1 yemek kaşığı",
        }
    ]
    result = calculate_recipe_nutrition(malzemeler, porsiyon_sayisi=1, conn=conn)

    assert result.tam_hesaplandi is True
    assert result.besin_kaynagi == "usda_sr_legacy_v1"
    dokum = result.malzeme_dokumu[0]
    assert dokum.food_id == "04047"
    assert dokum.reason is not None
    assert "ilk seçenek kullanıldı" in dokum.reason
    conn.close()


def test_veya_secenekleri_uzaksa_fail_closed(seeded_db):
    """01293 (97 kcal) ile 01015 (81 kcal) farkı %16.5 -> ölçülemez sayılır."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    malzemeler = [
        {"ham_ad": "süzme yoğurt veya quark", "ad": "süzme yoğurt", "miktar": "140 g"}
    ]
    result = calculate_recipe_nutrition(malzemeler, porsiyon_sayisi=1, conn=conn)

    assert result.tam_hesaplandi is False
    assert result.kalori is None
    assert result.besin_kaynagi == "usda_partial_v1"
    dokum = result.malzeme_dokumu[0]
    assert dokum.gramaj is None
    assert dokum.food_id is None
    assert dokum.reason is not None and "%15" in dokum.reason
    conn.close()


def test_veya_secenegi_katalogda_yoksa_fail_closed(seeded_db):
    """'gün kurusu' katalogda yokken kural uygulanmaz; sessizce ikinciye geçilmez."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    malzemeler = [
        {
            "ham_ad": "gün kurusu veya kuru incir",
            "ad": "kuru incir",
            "miktar": "200 g",
        }
    ]
    result = calculate_recipe_nutrition(malzemeler, porsiyon_sayisi=1, conn=conn)

    assert result.tam_hesaplandi is False
    assert result.kalori is None
    dokum = result.malzeme_dokumu[0]
    assert dokum.food_id is None
    assert dokum.gramaj is None
    conn.close()


# --- "veya" kuralı: üç besinli karşılaştırma (kcal + karbonhidrat + sodyum) ---


def test_veya_karbonhidrat_farki_buyukse_fail_closed(seeded_db):
    """ceviz (12155) / badem (12061): kcal %11.5 geçer ama kh %36.4 ve 7.8 g fark."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    malzemeler = [{"ham_ad": "ceviz veya badem", "ad": "ceviz", "miktar": "30 g"}]
    result = calculate_recipe_nutrition(malzemeler, porsiyon_sayisi=1, conn=conn)

    assert result.tam_hesaplandi is False
    assert result.kalori is None
    dokum = result.malzeme_dokumu[0]
    assert dokum.food_id is None
    assert dokum.gramaj is None
    assert dokum.reason is not None and "karbonhidrat" in dokum.reason.lower()
    conn.close()


def test_veya_sodyum_farki_buyukse_fail_closed(seeded_db):
    """tahin (12698) / fıstık ezmesi (16398): kcal %0.5, kh %5 geçer; Na 115-17 = 98 mg."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    malzemeler = [
        {"ham_ad": "tahin veya fıstık ezmesi", "ad": "tahin", "miktar": "20 g"}
    ]
    result = calculate_recipe_nutrition(malzemeler, porsiyon_sayisi=1, conn=conn)

    assert result.tam_hesaplandi is False
    assert result.kalori is None
    dokum = result.malzeme_dokumu[0]
    assert dokum.food_id is None
    assert dokum.reason is not None and "sodyum" in dokum.reason.lower()
    conn.close()


def test_veya_karbonhidrat_mutlak_farki_kucukse_gecer(seeded_db):
    """ceviz (12155) / fındık (12120): kh oranı %17.9 ama mutlak fark 3.0 g < 5 g."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    malzemeler = [{"ham_ad": "ceviz veya fındık", "ad": "ceviz", "miktar": "30 g"}]
    result = calculate_recipe_nutrition(malzemeler, porsiyon_sayisi=1, conn=conn)

    assert result.tam_hesaplandi is True
    dokum = result.malzeme_dokumu[0]
    assert dokum.food_id == "12155"
    assert dokum.reason is not None
    assert "ilk seçenek kullanıldı" in dokum.reason
    conn.close()


def test_veya_notu_uc_besin_degerini_de_icerir(seeded_db):
    """Döküm notu kcal, karbonhidrat ve sodyum değerlerinin üçünü de yazmalı."""
    from src.quality.nutrition import calculate_recipe_nutrition

    conn = sqlite3.connect(seeded_db)
    conn.row_factory = sqlite3.Row

    malzemeler = [
        {
            "ham_ad": "Hindistan cevizi yağı veya zeytinyağı",
            "ad": "hindistan cevizi yağı",
            "miktar": "1 yemek kaşığı",
        }
    ]
    result = calculate_recipe_nutrition(malzemeler, porsiyon_sayisi=1, conn=conn)

    dokum = result.malzeme_dokumu[0]
    assert dokum.food_id == "04047"
    assert dokum.reason is not None
    for anahtar in ("kcal", "kh", "Na"):
        assert anahtar in dokum.reason
    conn.close()


def test_veya_besin_degeri_null_ise_fail_closed():
    """Seçeneklerden birinde besin değeri NULL ise kural uygulanmaz (fail-closed).

    Gerçek katalogda bugün NULL makro yok; kural doğrudan yardımcı üzerinden
    ve önbellek enjeksiyonuyla sınanır.
    """
    from src.quality.nutrition import _resolve_veya_alternatifi

    class _SahteConverter:
        ingredient_map = {
            "a gıdası": {"food_id": "99991"},
            "b gıdası": {"food_id": "99992"},
        }

        @staticmethod
        def resolve_ingredient_name(ad: str) -> str:
            return ad.strip().lower()

    cache = {
        "99991": {"kalori_100g": 100.0, "karbonhidrat_100g": 10.0, "sodyum_100g": 5.0},
        "99992": {"kalori_100g": 100.0, "karbonhidrat_100g": 10.0, "sodyum_100g": None},
    }

    secilen, gerekce = _resolve_veya_alternatifi(
        "a gıdası veya b gıdası", _SahteConverter(), None, cache
    )
    assert secilen is None
    assert "sodyum" in gerekce.lower()
