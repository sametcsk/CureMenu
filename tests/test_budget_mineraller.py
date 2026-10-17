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


