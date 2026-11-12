"""Doğrulanmış tarif de ilaç-besin denetiminden geçer.

Sözleşme: doğrulanmış tarif yalnız alerji/hastalık kısıtından değil, LLM tarifiyle aynı
`_check_tool_output_safety` denetiminden (ilaç-besin dahil) geçmeden istemciye ulaşmaz.
Çift: warfarin + ıspanak (tests/test_api.py'de zaten kullanılan çift; kural şiddeti "caution").
Kuralların hiçbiri "avoid" olmadığından engel dalı, `match_rules` "avoid" döndürerek sınanır.
Tarif tablosuna dokunulmaz; doğrulanmış tarif monkeypatch ile sağlanır.
"""
import json
import re
from pathlib import Path

import pytest

from src.db.artifacts import artifact_kaydet
from test_api import login_with_profile
from test_meal_status import PLAN

TEL = "5558880001"
TARIF_ADI = "Menemen"


def _sahte_tarif():
    return {
        "recipe_id": "sahte-1",
        "ad": TARIF_ADI,
        "kategori": "kahvalti",
        "malzemeler_json": json.dumps(["ıspanak", "yumurta"], ensure_ascii=False),
        "hazirlanis": "Karıştırıp pişirin.",
        "porsiyon": "1 tabak",
        "kalori": None,
        "protein_g": None,
        "karbonhidrat_g": None,
        "yag_g": None,
        "besin_kaynagi": None,
    }


@pytest.fixture
def dogrulanmis_tarif(monkeypatch):
    monkeypatch.setattr(
        "src.verified_recipes.dogrulanmis_tarifleri_getir",
        lambda *a, **k: [_sahte_tarif()],
    )


@pytest.fixture
def avoid_kurali(monkeypatch):
    kural = {
        "medication": "warfarin",
        "rule_id": "test:sahte_avoid",
        "matched_terms": ["ıspanak"],
        "explanation": "Sahte kural: bu besinden kaçınılmalı.",
        "severity": "avoid",
    }
    monkeypatch.setattr("src.medical_knowledge.safety_checker.match_rules", lambda *a, **k: [dict(kural)])


def _giris(client):
    login_with_profile(client, TEL, "Tarif Ilac", ilaclar=["warfarin"])
    artifact_kaydet(TEL, "kendim", "weekly_plan", json.dumps({"plan": PLAN}, ensure_ascii=False), ref_id="fp")


def _tarifi_al(client):
    return client.post(
        "/api/plan-action",
        json={"action_type": "recipe", "meal_text": TARIF_ADI, "plan_text": "x", "kimin_icin": "kendim"},
    )


def _detay(client):
    return client.get("/api/weekly-plan/meal-detail", params={"gun": 0, "ogun": "breakfast", "kimin_icin": "kendim"})


def test_dogrulanmis_tarif_ilac_etkilesiminde_engellenir_ya_da_uyarir(client, dogrulanmis_tarif):
    _giris(client)

    r = _tarifi_al(client)

    # Sessizce temiz tarif dönmemeli: ya 422 ya da uyarı metni.
    assert r.status_code in (200, 422), r.text
    if r.status_code == 200:
        sonuc = r.json()["result"]
        assert r.json()["kaynak"] == "dogrulanmis"
        assert re.search(r"doktor|eczac|diyetisyen|ilaç", sonuc, re.IGNORECASE), sonuc
        assert not sonuc.startswith("### "), "uyarı metnin başında olmalı"


def test_dogrulanmis_tarif_avoid_kuraliyla_422(client, dogrulanmis_tarif, avoid_kurali, monkeypatch):
    def llm_yok(*_a, **_k):
        raise RuntimeError("test: LLM yok")

    monkeypatch.setattr("src.routers.tools.invoke_with_model_fallback", llm_yok)  # havuz boşalınca üretim yoluna düşer
    _giris(client)

    r = _tarifi_al(client)

    # Görev 53: kart kuralı (ilaç avoid) tarifi havuzdan düşürür; 422 ya da üretim yoluna düşüp başarısız (503) olur.
    assert r.status_code in (422, 503), r.text
    assert "Karıştırıp pişirin" not in r.text


def test_meal_detail_ilac_etkilesiminde_dogrulanmis_tarifi_gostermez(client, dogrulanmis_tarif, avoid_kurali):
    from src.messages import DOGRULANMIS_TARIF_YOK

    _giris(client)

    r = _detay(client)

    assert r.status_code == 200, r.text
    govde = r.json()
    assert govde["dogrulanmis_tarif"] is None
    assert DOGRULANMIS_TARIF_YOK in govde["mesaj"]
    # Görev 53: kart (ilaç avoid) tarifi havuzdan düşürür; gerekçe metni artık havuz aşamasında üretilmez.


def test_meal_detail_ilac_uyarisi_yanita_eklenir(client, dogrulanmis_tarif):
    _giris(client)

    r = _detay(client)

    assert r.status_code == 200, r.text
    govde = r.json()
    assert govde["dogrulanmis_tarif"] is not None
    assert govde["uyari"], govde


def test_dogrulanmis_tarif_tek_giris_noktasi():
    src = Path(__file__).resolve().parents[1] / "src"
    disarida = [
        str(p.relative_to(src))
        for p in src.rglob("*.py")
        if p.name != "verified_recipes.py" and "dogrulanmis_tarif_bul(" in p.read_text(encoding="utf-8")
    ]
    assert disarida == []
