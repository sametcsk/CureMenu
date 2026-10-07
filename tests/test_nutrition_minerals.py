"""Potasyum/fosfor deterministik motorda (Görev 23a-2): USDA kaydıyla birebir, ölçülmemiş = bilinmiyor (0 DEĞİL),
kısmi çözümde yaklaşık + alt sınır bayrağı. LLM yok."""
import sqlite3

import pytest


@pytest.fixture()
def conn(test_db_path):
    from scripts.build_core_foods_dataset import VARSAYILAN_CIKTI
    from scripts.seed_core_foods import core_foods_yukle
    from src.database import _ensure_db

    _ensure_db()
    core_foods_yukle(VARSAYILAN_CIKTI, test_db_path)
    baglanti = sqlite3.connect(test_db_path)
    baglanti.row_factory = sqlite3.Row
    yield baglanti
    baglanti.close()


def _hesapla(conn, malzemeler, porsiyon=1):
    from src.quality.nutrition import calculate_recipe_nutrition
    return calculate_recipe_nutrition(malzemeler, porsiyon_sayisi=porsiyon, conn=conn)


def test_potasyum_fosfor_usda_kaydindan_orantili(conn):
    r = _hesapla(conn, [{"ad": "yulaf ezmesi", "miktar": "100 g"}, {"ad": "süt", "miktar": "200 ml"}])
    assert r.tam_hesaplandi is True
    beklenen_k = beklenen_p = 0.0
    for kalem in r.malzeme_dokumu:
        satir = conn.execute("SELECT potasyum_100g, fosfor_100g FROM core_foods WHERE food_id = ?", (kalem.food_id,)).fetchone()
        beklenen_k += satir["potasyum_100g"] * kalem.gramaj / 100.0
        beklenen_p += satir["fosfor_100g"] * kalem.gramaj / 100.0
    assert r.potasyum_mg == pytest.approx(beklenen_k, abs=0.3) and r.fosfor_mg == pytest.approx(beklenen_p, abs=0.3)
    assert r.potasyum_mg > 0 and r.fosfor_mg > 0
    assert r.besin_detay_json["porsiyon_basina"]["potasyum_mg"] == r.potasyum_mg


def test_usda_olcmemis_potasyum_bilinmiyor_sifir_degil(conn):
    ilk = _hesapla(conn, [{"ad": "yulaf ezmesi", "miktar": "100 g"}, {"ad": "süt", "miktar": "200 ml"}])
    yulaf_id = ilk.malzeme_dokumu[0].food_id
    conn.execute("UPDATE core_foods SET potasyum_100g = NULL WHERE food_id = ?", (yulaf_id,))
    conn.commit()

    r = _hesapla(conn, [{"ad": "yulaf ezmesi", "miktar": "100 g"}, {"ad": "süt", "miktar": "200 ml"}])

    assert r.potasyum_mg is None and r.besin_detay_json["potasyum_bilinmiyor"] is True
    assert r.malzeme_dokumu[0].potasyum_mg is None  # 0 yazılmaz
    assert r.fosfor_mg is not None and r.besin_detay_json["fosfor_bilinmiyor"] is False  # diğer öğe etkilenmez


def test_usda_olcmemis_sodyum_artik_sifir_sayilmaz(conn):
    ilk = _hesapla(conn, [{"ad": "yulaf ezmesi", "miktar": "100 g"}])
    conn.execute("UPDATE core_foods SET sodyum_100g = NULL WHERE food_id = ?", (ilk.malzeme_dokumu[0].food_id,))
    conn.commit()

    r = _hesapla(conn, [{"ad": "yulaf ezmesi", "miktar": "100 g"}])

    assert r.sodyum_mg is None and r.besin_detay_json["sodyum_bilinmiyor"] is True


def test_kismi_cozumde_yaklasik_alt_sinir_sodyum_bilinmiyor_kalir(conn):
    # 10 g stevia USDA'da karşılıksız (kütlesi biliniyor, %1): kapsama >= %85 -> yaklaşık.
    r = _hesapla(conn, [{"ad": "yulaf ezmesi", "miktar": "900 g"}, {"ad": "stevia", "miktar": "10 g"}])

    assert r.tam_hesaplandi is False and r.yaklasik is True and r.kapsama_orani >= 0.85
    assert r.potasyum_mg is not None and r.fosfor_mg is not None
    assert r.besin_detay_json["mineral_alt_sinir"] is True  # eksik malzeme: yaklaşık K/P bir ALT SINIRDIR
    assert r.sodyum_mg is None  # mevcut davranış: kısmi çözümde sodyum bilinmiyor


def test_hic_cozulemezse_potasyum_bilinmiyor(conn):
    r = _hesapla(conn, [{"ad": "stevia", "miktar": "10 g"}])

    assert r.potasyum_mg is None and r.fosfor_mg is None and r.kalori is None


def test_onemsiz_kalemli_tam_tarifte_mineral_alt_sinir_bayragi(conn):
    r = _hesapla(conn, [{"ad": "yulaf ezmesi", "miktar": "100 g"}, {"ad": "maydanoz", "miktar": "yeteri kadar"}])
    assert r.tam_hesaplandi is True and r.mineral_alt_sinir is True and r.besin_detay_json["mineral_alt_sinir"] is True
    assert _hesapla(conn, [{"ad": "yulaf ezmesi", "miktar": "100 g"}]).mineral_alt_sinir is False


def test_yaklasik_sonucta_alt_sinir_alani_var(conn):
    r = _hesapla(conn, [{"ad": "yulaf ezmesi", "miktar": "900 g"}, {"ad": "stevia", "miktar": "10 g"}])
    assert r.yaklasik is True and r.mineral_alt_sinir is True
