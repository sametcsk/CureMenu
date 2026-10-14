"""Görev 23b düzeltmeleri: (1) plan "yedim"i yalnız istenen TARİH için sayılır; (2) alışkanlık reddinde okunur kural açıklaması."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from test_budget_api import BUGUN, GUN, _hazirla, _yedim

from src.db.core import get_connection
from src.saat import simdi

pytestmark = pytest.mark.usefixtures("sabit_saat")


def _isaret_tarihini_gerilet(ogun: str, gun_once: int) -> None:
    with get_connection() as c:
        c.execute("UPDATE meal_status SET updated_at = ?, tarih = date(tarih, ?) WHERE gun = ? AND ogun = ?",
                  ((simdi() - timedelta(days=gun_once)).isoformat(), f"-{gun_once} days", GUN, ogun))
        c.commit()


def test_gecen_haftanin_ayni_gun_indeksi_yedimi_bugunun_tuketimine_eklenmez(client):
    _hazirla(client, "5554449911", "Tarih Bir")
    _yedim(client, "lunch")
    assert client.get("/api/budget/today").json()["tuketilen"]["kalori"] == 700  # bugün işaretlendi: sayılır

    _isaret_tarihini_gerilet("lunch", 7)  # aynı plan günü indeksi, geçen hafta işaretlenmiş

    d = client.get("/api/budget/today").json()
    assert d["tuketilen"]["kalori"] == 0 and d["tuketilen"]["kalemler"] == []
    assert any(o["ogun"] == "lunch" and o["durum"] is None for o in d["planlanan_kalan"]["ogunler"])  # girilmedi: hâlâ planlı


def test_bugun_isaretlenen_gecmis_gun_o_gunun_tuketimine_girer(client):
    _hazirla(client, "5554449912", "Tarih Iki")
    gecmis = BUGUN - timedelta(days=3)
    r = client.put("/api/weekly-plan/meal-status", json={"gun": gecmis.weekday(), "ogun": "lunch", "durum": "yedim"})
    assert r.status_code == 200

    d = client.get("/api/budget/today", params={"tarih": gecmis.isoformat()}).json()
    assert d["tuketilen"]["kalori"] == 700  # bugün, 3 gün önceki öğün için işaretlendi: o günün tüketimi
    assert client.get("/api/budget/today", params={"tarih": (gecmis - timedelta(days=7)).isoformat()}).json()["tuketilen"]["kalemler"] == []


def test_alisklik_reddinde_okunur_kural_aciklamasi_gelir(client):
    _hazirla(client, "5554449913", "Tarih Uc", ilaclar=["atorvastatin"])
    r = client.post("/api/budget/habits", json={"ad": "greyfurt", "saat_dilimi": "sabah", "siklik": "her_gun", "onay": True})
    assert r.status_code == 422
    d = r.json()["detail"]
    assert any("greyfurt" in a and "Atorvastatin" in a for a in d["aciklamalar"])
    assert d["kural_idleri"] == ["medication_food:atorvastatin"]  # kimlik teknik ayrıntı olarak kalır
    assert client.get("/api/budget/habits").json()["aliskanliklar"] == []


def test_gun_indeksi_pazar_pazartesi_ile_karismaz():
    from src.budget.durum import gun_indeksi
    plan = {"days": [{"day": g} for g in ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]]}
    pazartesi = date(2026, 10, 5)
    assert [gun_indeksi(plan, pazartesi + timedelta(days=i)) for i in range(7)] == [0, 1, 2, 3, 4, 5, 6]


def test_gun_indeksi_pazar_ilk_planda_fallbackin_yanlis_olacagi_durumda_dogru():
    from src.budget.durum import gun_indeksi
    plan = {"days": [{"day": g} for g in ["Pazar", "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi"]]}
    pazartesi = date(2026, 10, 5)  # haftanın günü sırası (fallback) burada YANLIŞ olurdu
    assert [gun_indeksi(plan, pazartesi + timedelta(days=i)) for i in range(7)] == [1, 2, 3, 4, 5, 6, 0]
    assert gun_indeksi({"days": [{"day": "PAZARTESİ - Gün 1"}] + [{"day": "x"}] * 6}, date(2026, 10, 11)) == 6  # Pazar ≠ Pazartesi


def test_gece_yarisi_gecisi_gunluk_durum_tutarli(client, sabit_saat):
    # 23:59'da (İstanbul) işaretlenen öğün o günündür; 00:01'de yeni gün boş başlar, önceki gün aynı kalır.
    sabit_saat.ayarla(datetime(2026, 10, 14, 20, 59, tzinfo=timezone.utc))  # İstanbul 23:59
    _hazirla(client, "5554449914", "Tarih Dort")
    _yedim(client, "lunch")
    assert client.get("/api/budget/today").json()["tuketilen"]["kalori"] == 700

    sabit_saat.ayarla(datetime(2026, 10, 14, 21, 1, tzinfo=timezone.utc))  # İstanbul 15 Ekim 00:01
    yeni = client.get("/api/budget/today").json()
    assert yeni["tuketilen"]["kalori"] == 0 and yeni["tuketilen"]["kalemler"] == []
    onceki = client.get("/api/budget/today", params={"tarih": BUGUN.isoformat()}).json()
    assert onceki["tuketilen"]["kalori"] == 700
