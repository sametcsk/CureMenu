"""Görev 23c/2: sodyumu bilinmeyen kalemde BİLİNEN kısımdan alt sınır.

Ekran: "en az X mg — bazı malzemelerin tuzu bilinmiyor". Alt sınır günlük üst sınırı aşıyorsa aşım KESİN;
aşmıyorsa aşım BİLİNMİYOR (0/yok değil). Bilinmeyen kalem yoksa toplam kesin ve alt sınır None.
"""
from __future__ import annotations

import json

import pytest
from test_budget_api import _hazirla, _yedim

from src.budget.durum import gunluk_durum
from src.db.core import get_connection
from src.verified_recipes import _sodyum_alt_siniri

pytestmark = pytest.mark.usefixtures("sabit_saat")

_HEDEF = {"kcal": 2000.0, "sodyum_mg_ust": {"deger": 2000.0}}


def _ogun(ad: str, sodyum: float | None, alt: float | None = None) -> dict:
    return {"gun": 0, "ogun": ad, "ad": ad, "durum": "yedim", "kalori": 500.0, "sodyum_mg": sodyum,
            "sodyum_alt_sinir_mg": alt, "yaklasik": False, "potasyum_mg": None, "fosfor_mg": None}


def _durum(*ogunler) -> dict:
    return gunluk_durum("2026-10-14", _HEDEF, list(ogunler), None, [], [])


def test_bilinmeyen_yoksa_toplam_kesin_alt_sinir_yok():
    d = _durum(_ogun("a", 800.0), _ogun("b", 700.0))
    assert d["sodyum_asimi"] == {"durum": "yok", "alt_sinir_mg": None, "ust_sinir_mg": 2000.0, "bilinmeyen_kalem": 0}
    assert d["tuketilen"]["sodyum_alt_sinir_mg"] is None
    assert _durum(_ogun("a", 2100.0))["sodyum_asimi"]["durum"] == "kesin"


def test_alt_sinir_ust_siniri_asmiyorsa_bilinmiyor():
    d = _durum(_ogun("a", 800.0), _ogun("b", None, alt=900.0))
    assert d["sodyum_asimi"]["durum"] == "bilinmiyor"
    assert d["sodyum_asimi"]["alt_sinir_mg"] == 1700.0  # 800 bilinen + 900 bilinen kısım
    assert d["tuketilen"]["sodyum_mg"] == 800.0  # toplam yalnız bilinen kalemler; alt sınır ayrı alan


def test_alt_sinir_ust_siniri_asiyorsa_kesin():
    d = _durum(_ogun("a", 800.0), _ogun("b", None, alt=1300.0))
    assert d["sodyum_asimi"]["durum"] == "kesin" and d["sodyum_asimi"]["alt_sinir_mg"] == 2100.0


def test_bilinen_kismi_olmayan_kalem_alt_sinira_sifir_katar_ama_bilinmiyor_kalir():
    d = _durum(_ogun("a", 1900.0), _ogun("b", None))
    assert d["sodyum_asimi"] == {"durum": "bilinmiyor", "alt_sinir_mg": 1900.0, "ust_sinir_mg": 2000.0, "bilinmeyen_kalem": 1}


def test_ust_sinir_yoksa_karar_yok():
    d = gunluk_durum("2026-10-14", {"kcal": None, "sodyum_mg_ust": {"deger": None}}, [_ogun("b", None, alt=5000.0)], None, [], [])
    assert d["sodyum_asimi"]["durum"] is None and d["sodyum_asimi"]["alt_sinir_mg"] == 5000.0


def _detay(*sodyumlar, porsiyon=2) -> str:
    return json.dumps({"porsiyon_sayisi": porsiyon,
                       "malzeme_dokumu": [{"malzeme": f"m{i}", "sodyum_mg": s} for i, s in enumerate(sodyumlar)]})


def test_tarif_alt_siniri_bilinen_malzemelerden_porsiyon_basina():
    assert _sodyum_alt_siniri({"sodyum_mg": None, "besin_detay_json": _detay(600.0, None, 300.0)}) == 450.0
    assert _sodyum_alt_siniri({"sodyum_mg": 500.0, "besin_detay_json": _detay(600.0)}) is None  # sodyum biliniyor
    assert _sodyum_alt_siniri({"sodyum_mg": None, "besin_detay_json": _detay(None, None)}) is None  # "en az 0" bilgi değil
    assert _sodyum_alt_siniri({"sodyum_mg": None, "besin_detay_json": "bozuk"}) is None


def test_uc_nokta_alt_siniri_ve_kesin_asimi_dondurur(client):
    _hazirla(client, "5554452321", "Alt Sinir Bir")
    with get_connection() as c:
        # Menemen: sodyum NULL; bilinen malzemeler porsiyon başı 2600 mg -> alt sınır üst sınırı aşar.
        c.execute("UPDATE verified_recipes SET besin_detay_json = ? WHERE recipe_id = 'r_kahvalti'", (_detay(5200.0, None),))
        c.commit()
    _yedim(client, "breakfast")

    d = client.get("/api/budget/today").json()
    ust = d["hedef"]["sodyum_mg_ust"]["deger"]
    assert d["tuketilen"]["sodyum_mg"] == 0  # bilinen KALEM yok; değer uydurulmadı
    assert d["sodyum_asimi"]["alt_sinir_mg"] == 2600.0 and d["sodyum_asimi"]["bilinmeyen_kalem"] == 1
    assert ust is not None and ust < 2600.0  # varsayılan tablo sınırı (taslak)
    assert d["sodyum_asimi"]["durum"] == "kesin"
    with get_connection() as c:
        bayrak = json.loads(c.execute("SELECT besin_bayraklari_json FROM meal_status").fetchone()[0])
    assert bayrak["sodyum_alt_sinir_mg"] == 2600.0  # yedim kopyası alt sınırı da taşır
