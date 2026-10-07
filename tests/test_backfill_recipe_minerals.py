"""Tarif mineral backfill betiği (Görev 23a-2): kuru çalıştırma yazmaz; LLM sayıları okunmaz/değişmez; aykırı ve
katalog eşleme farkı yazılmaz; yalnız TAM çözülen tarif yazılır."""
import json
import sqlite3
from datetime import datetime

import pytest

from scripts.backfill_recipe_minerals import hesapla, ozet, uygula


@pytest.fixture()
def conn(test_db_path):
    from scripts.build_core_foods_dataset import VARSAYILAN_CIKTI
    from scripts.seed_core_foods import core_foods_yukle
    from src.database import _ensure_db

    _ensure_db()
    core_foods_yukle(VARSAYILAN_CIKTI, test_db_path)
    c = sqlite3.connect(test_db_path)
    c.row_factory = sqlite3.Row
    yield c
    c.close()


def _tarif(conn, rid, malzemeler, kaynak="llm_estimate", kalori=111.0, sodyum=None, porsiyon="1 porsiyon"):
    conn.execute(
        "INSERT INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, hazirlanis, porsiyon, kalori, sodyum_mg, "
        "besin_kaynagi, aktif, created_at) VALUES (?, ?, 'tatlı', ?, 'x', ?, ?, ?, ?, 1, ?)",
        (rid, rid, json.dumps(malzemeler, ensure_ascii=False), porsiyon, kalori, sodyum, kaynak, datetime.now().isoformat()),
    )
    conn.commit()


def test_kuru_calistirma_yazmaz_llm_tarifinde_yalniz_mineraller_yazilir_kaynak_ve_kalori_degismez(conn):
    _tarif(conn, "t_tam", [{"ad": "yulaf ezmesi", "ham_ad": "yulaf ezmesi", "miktar": "100 g"}])
    _tarif(conn, "t_cozulemedi", [{"ad": "stevia", "ham_ad": "stevia", "miktar": "10 g"}])
    _tarif(conn, "t_katalog_farki", [{"ad": "ceviz", "ham_ad": "Hindistan cevizi", "miktar": "100 g"}])

    sonuc = hesapla(conn)
    by = {s["recipe_id"]: s for s in sonuc}
    assert by["t_tam"]["durum"] == "tam" and by["t_tam"]["yazilir"] is True
    assert by["t_cozulemedi"]["durum"] == "cozulemedi" and by["t_cozulemedi"]["yazilir"] is False
    # ad != ham_ad TEK BAŞINA engel DEĞİL (Görev 24a): motor ham_ad'ı kendi USDA kaydına çözer -> hindistan cevizi, CEVİZ DEĞİL.
    assert by["t_katalog_farki"]["durum"] == "tam" and by["t_katalog_farki"]["yazilir"] is True and by["t_katalog_farki"]["katalog_farki"] == []
    assert by["t_katalog_farki"]["potasyum_mg"] == pytest.approx(543.0, abs=1.0)  # coconut meat, dried (543); ceviz 441 olurdu    assert conn.execute("SELECT potasyum_mg FROM verified_recipes WHERE recipe_id = 't_tam'").fetchone()[0] is None  # kuru: yazmadı

    assert uygula(conn, sonuc) == 2  # t_tam + t_katalog_farki
    t = conn.execute("SELECT potasyum_mg, fosfor_mg, sodyum_mg, kalori, besin_kaynagi, mineral_kaynagi FROM verified_recipes WHERE recipe_id = 't_tam'").fetchone()
    assert t["potasyum_mg"] > 0 and t["fosfor_mg"] > 0 and t["sodyum_mg"] is not None
    assert t["kalori"] == 111.0 and t["besin_kaynagi"] == "llm_estimate"  # LLM sayısına/kaynağına dokunulmadı
    assert t["mineral_kaynagi"] == "usda_sr_legacy_v1"  # K/P/Na kaynağı ayrı alanda
    assert conn.execute("SELECT potasyum_mg FROM verified_recipes WHERE recipe_id = 't_cozulemedi'").fetchone()[0] is None  # 0 değil
    assert ozet(sonuc)["llm_yazilacak"] == 2


def test_llm_tarifinin_dolu_sodyumu_ezilmez(conn):
    _tarif(conn, "t_dolu_na", [{"ad": "yulaf ezmesi", "ham_ad": "yulaf ezmesi", "miktar": "100 g"}], sodyum=777.0)
    uygula(conn, hesapla(conn))
    assert conn.execute("SELECT sodyum_mg FROM verified_recipes WHERE recipe_id = 't_dolu_na'").fetchone()[0] == 777.0


def test_aykiri_deger_yazilmaz(conn):
    _tarif(conn, "t_aykiri", [{"ad": "yulaf ezmesi", "ham_ad": "yulaf ezmesi", "miktar": "2000 g"}])  # K porsiyon başı > 2000 mg
    s = {x["recipe_id"]: x for x in hesapla(conn)}["t_aykiri"]
    assert s["aykirilar"] and s["yazilir"] is False


def test_sema_yoksa_net_hata(tmp_path):
    from scripts.backfill_recipe_minerals import MineralBackfillHatasi
    c = sqlite3.connect(tmp_path / "x.db")
    c.row_factory = sqlite3.Row
    c.execute("CREATE TABLE verified_recipes (recipe_id TEXT, ad TEXT, malzemeler_json TEXT, porsiyon TEXT, besin_kaynagi TEXT, aktif INT)")
    with pytest.raises(MineralBackfillHatasi):
        hesapla(c)


def test_ham_ad_olmayan_malzeme_yazilmaz(conn):
    _tarif(conn, "t_hamsiz", [{"ad": "yulaf ezmesi", "miktar": "100 g"}])  # ham_ad yok: eşleme doğrulanamaz
    s = {x["recipe_id"]: x for x in hesapla(conn)}["t_hamsiz"]
    assert s["durum"] == "tam" and s["yazilir"] is False and "ham_ad yok" in s["katalog_farki"][0]


def test_usda_tarifinde_motorun_bilinmiyor_saydigi_eski_sodyum_temizlenir(conn):
    """Görev 24a: motor sodyumu bilinmiyor sayıyorsa (tuzsuz/analog kayıt, USDA ölçmemiş) kayıttaki eski sodyum (eski gevşek hesap) NULL olur."""
    m = [{"ad": "yulaf ezmesi", "ham_ad": "yulaf ezmesi", "miktar": "100 g"}]
    ilk = {x["recipe_id"]: x for x in (_tarif(conn, "t_usda", m, kaynak="usda_sr_legacy_v1", sodyum=555.0) or hesapla(conn))}["t_usda"]
    conn.execute("UPDATE core_foods SET sodyum_100g = NULL WHERE food_id = ?", (ilk["detay"]["malzeme_dokumu"][0]["food_id"],))
    conn.commit()
    sonuc = hesapla(conn)
    s = {x["recipe_id"]: x for x in sonuc}["t_usda"]
    assert s["sodyum_mg"] is None and s["sodyum_temizle"] is True  # sıkılaşma
    uygula(conn, sonuc)
    assert conn.execute("SELECT sodyum_mg FROM verified_recipes WHERE recipe_id = 't_usda'").fetchone()[0] is None


def test_llm_tarifinin_sodyum_ve_kalorisi_okunmaz_motor_kaynakli_oncekiler_kismi_olunca_temizlenir(conn):
    m_tam = [{"ad": "yulaf ezmesi", "ham_ad": "yulaf ezmesi", "miktar": "100 g"}]
    _tarif(conn, "t_onceki", m_tam, kalori=222.0, sodyum=777.0)  # LLM kalori/sodyum
    uygula(conn, hesapla(conn))  # önceki backfill: K/P yazıldı, mineral_kaynagi set
    # Şimdi malzeme çözülemez hale gelir (motor kısmi): önceki K/P ve sodyum bayattır
    conn.execute("UPDATE verified_recipes SET malzemeler_json = ? WHERE recipe_id = 't_onceki'",
                 (json.dumps([{"ad": "stevia", "ham_ad": "stevia", "miktar": "10 g"}]),))
    conn.commit()
    s = {x["recipe_id"]: x for x in hesapla(conn)}["t_onceki"]
    assert s["durum"] != "tam" and s["sodyum_temizle"] is True and s["eski_sodyum_mg"] is None  # LLM sodyumu OKUNMADI
    assert s["eski_kalori"] is None  # LLM kalorisi okunmadı
    uygula(conn, [s])
    t = conn.execute("SELECT potasyum_mg, fosfor_mg, sodyum_mg, kalori FROM verified_recipes WHERE recipe_id = 't_onceki'").fetchone()
    assert t["potasyum_mg"] is None and t["fosfor_mg"] is None and t["sodyum_mg"] is None  # bayat motor değerleri bilinmiyor
    assert t["kalori"] == 222.0  # LLM kalorisine DOKUNULMADI
