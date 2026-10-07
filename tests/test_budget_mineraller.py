"""Bütçede potasyum/fosfor (Görev 23a-2 ADIM 5): bilinen+bilinmeyen karışımı alt sınır, hepsi bilinmiyorsa bilinmiyor (0 değil),
arama sonucundan seçilen kalem sunucuda yeniden çözülür (sahte değer/kaynak olmaz), KBH'de sınır yok ama takip var."""
from __future__ import annotations

import pytest
from test_budget_api import _hazirla

from src.budget.durum import gunluk_durum


def _hedef():
    return {"kcal": 2000, "sodyum_mg_ust": {"deger": 2300}}


def _kalem(ad, k=None, p=None, yaklasik=False):
    return {"kaynak": "atistirmalik", "ad": ad, "kalori": 100.0, "sodyum_mg": 10.0, "yaklasik": yaklasik, "potasyum_mg": k, "fosfor_mg": p}


def test_potasyum_bilinen_ve_bilinmeyen_karisimi_toplam_alt_sinir():
    d = gunluk_durum("2026-10-07", _hedef(), [], None, [_kalem("a", 100.0, 50.0), _kalem("b", None, 20.0, yaklasik=True)], [])
    assert d["potasyum"] == {"durum": "kismen", "tuketilen_mg": 100.0, "bilinmeyen_kalem": 1, "alt_sinir": True, "yaklasik": False}
    assert d["fosfor"]["durum"] == "bilinen" and d["fosfor"]["tuketilen_mg"] == 70.0 and d["fosfor"]["yaklasik"] is True


def test_hepsi_bilinmiyorsa_bilinmiyor_sifir_degil():
    d = gunluk_durum("2026-10-07", _hedef(), [], None, [_kalem("a"), _kalem("b")], [])
    assert d["potasyum"] == {"durum": "bilinmiyor", "tuketilen_mg": None} and d["fosfor"] == {"durum": "bilinmiyor", "tuketilen_mg": None}
    assert d["eklenmis_seker"] == {"durum": "bilinmiyor", "tuketilen_g": None}  # toplam şekerle DOLDURULMAZ


def test_plan_ogunu_tarif_potasyumu_ve_takip_karti_bilinmeyen_sayilir():
    ogun = {"gun": 0, "ogun": "lunch", "ad": "x", "durum": "yedim", "porsiyon_orani": 1.0, "kalori": 300.0, "sodyum_mg": 100.0,
            "potasyum_mg": 400.0, "fosfor_mg": None, "yaklasik": False}
    makro = {"kayit_sayisi": 1, "ogunler": [{"ogun": "kahvalti", "aciklama": "", "kalori": 100.0, "ek": False}]}
    d = gunluk_durum("2026-10-07", _hedef(), [ogun], makro, [], [])
    assert d["potasyum"]["tuketilen_mg"] == 400.0 and d["potasyum"]["bilinmeyen_kalem"] == 1 and d["potasyum"]["alt_sinir"] is True
    assert d["fosfor"] == {"durum": "bilinmiyor", "tuketilen_mg": None}


@pytest.fixture()
def hazir(client, test_db_path):
    from scripts.build_core_foods_dataset import VARSAYILAN_CIKTI
    from scripts.seed_core_foods import core_foods_yukle

    def kur(telefon, ad, **profil):
        _hazirla(client, telefon, ad, **profil)
        core_foods_yukle(VARSAYILAN_CIKTI, test_db_path)
        return client
    return kur


def _onizle_uygula(c, govde):
    s = c.post("/api/budget/snack-preview", json=govde)
    assert s.status_code == 200, s.text
    r = c.post("/api/budget/apply-suggestion", json={"oneri_id": s.json()["oneri_id"]})
    assert r.status_code == 200, r.text


def test_arama_sonucundan_secilen_kalem_usda_degerleriyle_ve_kaynakla_yazilir(hazir):
    c = hazir("05557770001", "Mineral Bir")
    # İstemci kalori/sodyum uydurur: arama_ref varken YOK SAYILIR, değerler sunucuda çözülür.
    _onizle_uygula(c, {"ad": "haşlanmış yumurta", "kalori": 4999, "sodyum_mg": 1, "arama_ref": "y:haslanmis_yumurta:100"})
    d = c.get("/api/budget/today").json()
    kalem = next(k for k in d["tuketilen"]["kalemler"] if k["kaynak"] == "atistirmalik")
    assert kalem["kalori"] == 155.0 and kalem["sodyum_mg"] == 124.0
    assert d["potasyum"]["tuketilen_mg"] == 126.0 and d["fosfor"]["tuketilen_mg"] == 172.0
    from src.db.core import get_connection
    with get_connection() as conn:
        kaynak = conn.execute("SELECT besin_kaynagi FROM budget_items ORDER BY id DESC LIMIT 1").fetchone()[0]
    assert kaynak == "usda_sr_legacy_v1:01129"


def test_serbest_giris_potasyum_bilinmiyor(hazir):
    c = hazir("05557770002", "Mineral Iki")
    _onizle_uygula(c, {"ad": "Kek", "kalori": 200, "sodyum_mg": 50})
    d = c.get("/api/budget/today").json()
    assert d["potasyum"] == {"durum": "bilinmiyor", "tuketilen_mg": None} and d["fosfor"]["durum"] == "bilinmiyor"


def test_sahte_ya_da_bozuk_ref_422(hazir):
    c = hazir("05557770003", "Mineral Uc")
    for ref in ("y:haslanmis_yumurta:999999", "y:yok:100", "x:1:2", "m:11529", "t:olmayan_tarif"):
        r = c.post("/api/budget/snack-preview", json={"ad": "x1", "arama_ref": ref})
        assert r.status_code == 422, ref


def test_kbh_potasyum_siniri_yok_ama_tuketim_takip_edilir(hazir):
    c = hazir("05557770004", "Mineral Dort", hastaliklar=["kronik böbrek hastalığı"])
    _onizle_uygula(c, {"ad": "haşlanmış yumurta", "arama_ref": "y:haslanmis_yumurta:100"})
    d = c.get("/api/budget/today").json()
    assert d["hedef"]["potasyum_mg_ust"]["deger"] is None and d["hedef"]["potasyum_mesaj"]  # sınır belirlenmedi
    assert d["potasyum"]["tuketilen_mg"] == 126.0  # takip var
