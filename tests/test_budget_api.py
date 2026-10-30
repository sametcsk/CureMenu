"""Günlük bütçe uç noktaları (Görev 23a ADIM 4). Sentetik profiller; LLM çağrılırsa test kırılır."""
from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest
from conftest import SABIT_GUN
from test_api import login_with_profile

from src.db.artifacts import artifact_getir, artifact_kaydet
from src.db.core import get_connection

pytestmark = pytest.mark.usefixtures("sabit_saat")

HAFTA = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
BUGUN = SABIT_GUN
GUN = BUGUN.weekday()


def _plan() -> dict:
    ogunler = {"breakfast": "Menemen", "lunch": "Tavuk Pilav", "dinner": "Fırın Tavuk"}
    return {
        "days": [
            {"day": g, **ogunler, "meal_details": {k: {"name": v, "ingredients": ["x"]} for k, v in ogunler.items()}}
            for g in HAFTA
        ],
        "summary": "test",
    }


def _tarif(recipe_id: str, ad: str, kategori: str, malzemeler: list[str], kalori: float, sodyum: float | None,
           icerik_kaynagi: str = "uzman") -> None:
    with get_connection() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, hazirlanis, porsiyon, kalori, protein_g, "
            "karbonhidrat_g, yag_g, sodyum_mg, icerik_kaynagi, created_at) VALUES (?, ?, ?, ?, 'Adım 1.', '1 porsiyon', ?, 10, 20, 5, ?, ?, ?)",
            (recipe_id, ad, kategori, json.dumps(malzemeler, ensure_ascii=False), kalori, sodyum, icerik_kaynagi, datetime.now().isoformat()),
        )
        conn.commit()


def _hazirla(client, telefon: str, ad: str, **profil) -> None:
    login_with_profile(client, telefon, ad, ad=ad, yas=30, cinsiyet="kadın", **profil)
    kayit = client.post("/api/profile/save", json={
        "kullanici_adi": ad, "ad": ad, "yas": 30, "cinsiyet": "kadın", "boy": 165, "kilo": 60, "aktivite_duzeyi": "orta",
        "hastaliklar": profil.get("hastaliklar") or [], "alerjiler": profil.get("alerjiler") or [], "ilaclar": profil.get("ilaclar") or [],
    })
    assert kayit.status_code == 200, kayit.text
    artifact_kaydet(telefon, "kendim", "weekly_plan", json.dumps({"plan": _plan()}, ensure_ascii=False))
    _tarif("r_kahvalti", "Menemen", "kahvaltı", ["yumurta", "domates"], 500.0, None)
    _tarif("r_ogle", "Tavuk Pilav", "ana yemek", ["tavuk", "pirinç"], 700.0, 600.0)
    _tarif("r_aksam", "Fırın Tavuk", "ana yemek", ["tavuk", "patates"], 600.0, 800.0)


def _yedim(client, ogun: str) -> None:
    r = client.put("/api/weekly-plan/meal-status", json={"gun": GUN, "ogun": ogun, "durum": "yedim"})
    assert r.status_code == 200, r.text


def _hedef_kcal(client) -> float:
    return client.get("/api/budget/today").json()["hedef"]["kcal"]


@pytest.fixture(autouse=True)
def _llm_yasak(monkeypatch):
    """Bütçe motoru LLM çağırmaz: model istemcisi kurulursa test kırılır."""
    def _yasak(*a, **k):
        raise AssertionError("bütçe motoru LLM'e gitti")

    monkeypatch.setattr("src.llm.build_llm", _yasak)
    monkeypatch.setattr("src.llm.invoke_with_model_fallback", _yasak)


# ── Bugün ──


def test_bugun_hedef_tuketim_ve_bilinmeyen_sodyum(client):
    _hazirla(client, "5554440001", "Butce Bir")
    _yedim(client, "breakfast")  # Menemen: sodyum bilinmiyor
    _yedim(client, "lunch")  # Tavuk Pilav: 700 kcal, 600 mg
    d = client.get("/api/budget/today").json()
    assert d["hedef"]["kcal"] > 1000 and d["hedef"]["sodyum_mg_ust"]["deger"] == 2000
    assert d["tuketilen"]["kalori"] == 1200 and d["tuketilen"]["sodyum_mg"] == 600
    assert d["tuketilen"]["sodyum_bilinmeyen_kalem"] == 1 and d["tuketilen"]["alt_sinir"] is True
    assert d["planlanan_kalan"]["kalori"] == 600
    assert d["potasyum"]["durum"] == "bilinmiyor" and d["eklenmis_seker"]["durum"] == "bilinmiyor"
    assert d["hedef"]["tablo_durumu"].startswith("taslak") and d["hedef"]["sodyum_mg_ust"]["taslak"] is False  # Görev 41: varsayılan sodyum form madde 15 ile onaylı


# ── Önizleme / uygulama ──


def test_uye_silinince_butce_verisi_de_gider(test_db_path):
    from src.db.budget import butce_uye_verisini_sil_db, kalem_ekle_db, kalemler_getir_db, aliskanlik_ekle_db, aliskanliklar_getir_db

    kalem_ekle_db("acc", "uye1", "2026-10-07", "kek", 100, None, False, "atistirmalik")
    kalem_ekle_db("acc", "kendim", "2026-10-07", "kek", 100, None, False, "atistirmalik")
    aliskanlik_ekle_db("acc", "uye1", "kahve", 10, None, "sabah", "her_gun")
    butce_uye_verisini_sil_db("acc", "uye1")
    assert kalemler_getir_db("acc", "uye1", "2026-10-07") == [] and aliskanliklar_getir_db("acc", "uye1") == []
    assert len(kalemler_getir_db("acc", "kendim", "2026-10-07")) == 1  # ana kullanıcı etkilenmez


# ── Alışkanlıklar ──


# ── Hafta ve rıza ──


def test_hafta_ozeti_sinyal_var_mesaj_yok(client):
    _hazirla(client, "5554440015", "Butce OnBes")
    o = client.get("/api/budget/week").json()
    assert o["gun_sayisi"] == 7 and o["sinyal"]["tekrarlayan_asim"] is False
    assert o["sinyal"]["dilim"]["kalori"] == {"asim_gunu": 0, "pay": dict.fromkeys(["sabah", "ogle", "aksam", "ara", "bilinmiyor"]), "yogun_dilim": None}
    assert "mesaj" not in o


@pytest.mark.rizasiz
def test_saglik_rizasi_yoksa_butce_403(client):
    client.post("/api/register", json={"telefon": "5554440016", "kullanici_adi": "Rizasiz", "sifre": "123456"})
    client.post("/api/login", json={"telefon": "5554440016", "sifre": "123456"})
    for yontem, yol in (("get", "/api/budget/today"), ("get", "/api/budget/week"), ("get", "/api/budget/habits")):
        r = getattr(client, yontem)(yol)
        assert r.status_code == 403 and r.json()["code"] == "consent_required", yol
    assert client.post("/api/budget/snack-preview", json={"ad": "Kek", "kalori": 1}).status_code == 403
