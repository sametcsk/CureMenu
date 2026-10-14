"""Görev 23c/5: hedefte sınırın kaynağı — hangi hastalık + durum (taslak / onaylı / diyetisyen)."""
from __future__ import annotations

import pytest
from test_budget_api import _hazirla

from src.budget.hedef import sinir_kaynak_etiketi
from src.rules.daily_limits import gunluk_sinirlari_coz


def _etiket(hastaliklar, alan="sodyum_mg_ust", override=None):
    s = gunluk_sinirlari_coz(hastaliklar, 2000.0, override)
    return sinir_kaynak_etiketi(alan, s[alan], s["eslesen_hastaliklar"])


def test_hastalik_sinirinda_ad_ve_taslak_durumu():
    assert _etiket(["hipertansiyon"]) == {"durum": "taslak", "hastaliklar": ["hypertension"],
                                          "metin": "Hipertansiyon için taslak sınır"}


def test_varsayilan_sinir_genel_olarak_adlandirilir():
    assert _etiket([]) == {"durum": "taslak", "hastaliklar": [], "metin": "Genel taslak sınır"}


def test_diyetisyen_sinirinda_hastalik_adi_yok():
    e = _etiket(["hipertansiyon"], override={"sodyum_mg_ust": 1800.0})
    assert e == {"durum": "diyetisyen", "hastaliklar": [], "metin": "Diyetisyeninizin belirlediği sınır"}


def test_seker_sinirinda_kaynak_hastalik_yuzdeyle_bulunur():
    assert _etiket(["diyabet", "gut"], alan="eklenmis_seker_g_ust")["metin"] == "Diyabet için taslak sınır"


def test_tanimsiz_potasyum_siniri_etiket_uydurmaz():
    assert _etiket([], alan="potasyum_mg_ust") is None


def test_onayli_tablo_onayli_der(monkeypatch):
    import src.rules.daily_limits as dl

    tablo = dict(dl.yukle_gunluk_sinirlar(), durum="diyetisyen_onayli")
    monkeypatch.setattr(dl, "yukle_gunluk_sinirlar", lambda: tablo)
    import src.budget.hedef as hedef
    monkeypatch.setattr(hedef, "yukle_gunluk_sinirlar", lambda: tablo)
    assert _etiket(["hipertansiyon"])["metin"] == "Hipertansiyon için onaylı sınır"


@pytest.mark.usefixtures("sabit_saat")
def test_uc_nokta_hedefte_kaynak_etiketi(client):
    _hazirla(client, "5554452341", "Sinir Kaynak", hastaliklar=["Hipertansiyon"])
    s = client.get("/api/budget/today").json()["hedef"]["sodyum_mg_ust"]
    assert s["kaynak_etiketi"]["metin"] == "Hipertansiyon için taslak sınır"
