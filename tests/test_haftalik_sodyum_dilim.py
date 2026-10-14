"""Görev 23c/3-4: haftalık günlük sodyum serisi + aşımın öğün dilimlerinde yoğunlaşma sinyali (yalnız sayı)."""
from __future__ import annotations

import pytest
from test_budget_api import _hazirla, _yedim

from src.budget.durum import gunluk_durum, plan_dilimi
from src.budget.haftalik import haftalik_ozet

_HEDEF = {"kcal": 2000.0, "sodyum_mg_ust": {"deger": 2000.0}}


def _ogun(ogun: str, kalori: float | None, sodyum: float | None, alt: float | None = None) -> dict:
    return {"gun": 0, "ogun": ogun, "ad": ogun, "durum": "yedim", "kalori": kalori, "sodyum_mg": sodyum,
            "sodyum_alt_sinir_mg": alt, "yaklasik": False, "potasyum_mg": None, "fosfor_mg": None}


def _gun(tarih: str, *ogunler, makro=None, kalemler=(), aliskanliklar=()) -> dict:
    return gunluk_durum(tarih, _HEDEF, list(ogunler), makro, list(kalemler), list(aliskanliklar))


def test_dilim_eslemesi_tahmin_etmez():
    assert [plan_dilimi(o) for o in ("breakfast", "lunch", "dinner", "snack_0", "brunch")] == \
        ["sabah", "ogle", "aksam", "ara", "bilinmiyor"]


def test_gunluk_dilimler_kaynaklara_gore_toplanir():
    d = _gun(
        "2026-10-14", _ogun("dinner", 900.0, 1200.0), _ogun("snack_0", 100.0, None),
        makro={"kayit_sayisi": 1, "ogunler": [{"ogun": "kahvalti", "kalori": 300.0}]},
        kalemler=[{"kaynak": "atistirmalik", "ad": "kek", "kalori": 200.0, "sodyum_mg": 150.0, "yaklasik": True}],
        aliskanliklar=[{"ad": "çay", "kalori": 50.0, "sodyum_mg": None, "saat_dilimi": "gece"}],
    )
    assert d["dilimler"]["aksam"] == {"kalori": 950.0, "sodyum_mg": 1200.0}  # akşam yemeği + gece alışkanlığı
    assert d["dilimler"]["ara"] == {"kalori": 300.0, "sodyum_mg": 150.0}
    assert d["dilimler"]["sabah"] == {"kalori": 300.0, "sodyum_mg": 0.0}  # takip kartında sodyum yok: toplanmaz
    assert d["dilimler"]["ogle"] == {"kalori": 0.0, "sodyum_mg": 0.0}


def test_haftalik_sodyum_serisi_bilinmeyen_gun_bos():
    gunler = [
        _gun("2026-10-08"),  # veri yok
        _gun("2026-10-09", _ogun("lunch", 600.0, 900.0)),
        _gun("2026-10-10", _ogun("lunch", 600.0, None, alt=2500.0)),  # alt sınır > üst: kesin
        _gun("2026-10-11", _ogun("lunch", 600.0, None)),  # bilinen sodyum yok: değer 0 DEĞİL
    ]
    o = haftalik_ozet(gunler)
    seri = {g["tarih"]: (g["sodyum_mg"], g["sodyum_alt_sinir_mg"], g["sodyum_bilinmiyor"], g["sodyum_asim"]) for g in o["gunler"]}
    assert seri == {
        "2026-10-08": (None, None, True, None),
        "2026-10-09": (900.0, None, False, "yok"),
        "2026-10-10": (None, 2500.0, True, "kesin"),
        "2026-10-11": (None, 0.0, True, "bilinmiyor"),
    }
    assert o["sodyum_asim_gunu"] == 1 and o["sodyum_ust_mg"] == 2000.0


def test_aksam_sinyali_sayisal_ve_esikli():
    asim_aksam = [_gun(f"2026-10-0{i}", _ogun("breakfast", 600.0, 100.0), _ogun("dinner", 1700.0, 300.0)) for i in (1, 2, 3)]
    o = haftalik_ozet(asim_aksam + [_gun("2026-10-04", _ogun("lunch", 1500.0, 200.0))])
    k = o["sinyal"]["dilim"]["kalori"]
    assert k["asim_gunu"] == 3 and k["yogun_dilim"] == "aksam"
    assert k["pay"]["aksam"] == round(1700 / 2300, 3) and k["pay"]["sabah"] == round(600 / 2300, 3)
    assert o["sinyal"]["dilim"]["sodyum"] == {"asim_gunu": 0, "pay": dict.fromkeys(["sabah", "ogle", "aksam", "ara", "bilinmiyor"]),
                                              "yogun_dilim": None}
    assert not any(isinstance(v, str) for v in k.values() if v != k["yogun_dilim"])  # metin yok


def test_tek_asim_gunu_ya_da_dagilmis_tuketim_yogun_dilim_vermez():
    tek = haftalik_ozet([_gun("2026-10-01", _ogun("dinner", 2500.0, 100.0))])
    assert tek["sinyal"]["dilim"]["kalori"]["yogun_dilim"] is None  # en az 2 aşım günü
    dagilmis = [_gun(f"2026-10-0{i}", _ogun("breakfast", 800.0, 1.0), _ogun("lunch", 800.0, 1.0), _ogun("dinner", 800.0, 1.0))
                for i in (1, 2)]
    assert haftalik_ozet(dagilmis)["sinyal"]["dilim"]["kalori"]["yogun_dilim"] is None  # hiçbiri >= %50 değil


@pytest.mark.usefixtures("sabit_saat")
def test_hafta_ucu_gunluk_sodyumu_dondurur(client):
    _hazirla(client, "5554452331", "Hafta Sodyum")
    _yedim(client, "dinner")  # Fırın Tavuk: 600 kcal, 800 mg
    o = client.get("/api/budget/week").json()
    bugun = o["gunler"][-1]
    assert (bugun["sodyum_mg"], bugun["sodyum_bilinmiyor"], bugun["sodyum_asim"]) == (800.0, False, "yok")
    assert all(g["sodyum_mg"] is None and g["sodyum_bilinmiyor"] for g in o["gunler"][:-1])  # veri yok: boş
