"""Kapının ilaç ölçümü hâlâ çalışıyor mu? (Görev 18)

Gerçek dosyalara dokunmadan: birleşik kaynağın bellekteki kopyası değiştirilip
`gate.veri_katmani` ve `gate._veri_farki` ile karşılaştırılır.
"""
import copy

import pytest

from src.medical_knowledge import medication_rules
from src.rules import registry

from . import gate

pytestmark = pytest.mark.safety_gate_hizli


@pytest.fixture
def olc(monkeypatch):
    """mutasyon(f) -> (gevseme, sikilasma) ; f kopya üzerinde değişiklik yapar."""
    gercek = copy.deepcopy(registry.load_medications_unified())
    taban = gate.veri_katmani()

    def calistir(degistir):
        kopya = copy.deepcopy(gercek)
        degistir(kopya)
        monkeypatch.setattr(registry, "load_medications_unified", lambda: kopya)
        monkeypatch.setattr(
            medication_rules, "load_high_risk_medication_rules", lambda: medication_rules.build_decision_rules(kopya)
        )
        fark = gate._veri_farki({"superset": {}, "subset": {}, "rank": {}, "esit": {}} | taban, gate.veri_katmani())
        return fark["gevseme"], fark["sikilasma"]

    return calistir


def _ilac(kopya, ilac_id):
    return next(m for m in kopya["medications"] if m["id"] == ilac_id)


def test_takma_ad_silinince_gevseme(olc):
    gevseme, _ = olc(lambda k: _ilac(k, "warfarin")["names"].remove("jantoven"))
    assert any("ilac_B/warfarin/aliases" in g for g in gevseme), gevseme


def test_avoid_caution_olunca_gevseme(olc):
    gevseme, _ = olc(lambda k: _ilac(k, "linezolid")["interactions"][0].update(severity="caution"))
    assert any("siddet_A" in g for g in gevseme), gevseme


def test_etkilesim_silinince_gevseme(olc):
    gevseme, _ = olc(lambda k: _ilac(k, "metformin")["interactions"].clear())
    assert any("ilac_A/rule_ids" in g for g in gevseme), gevseme


def test_yeni_takma_ad_gevseme_degil(olc):
    gevseme, sikilasma = olc(lambda k: _ilac(k, "warfarin")["names"].append("yeni-marka"))
    assert gevseme == []
    assert any("yeni-marka" in s for s in sikilasma)


def test_kimlik_yeniden_adlandirmasi_tek_ve_acik():
    assert gate.KIMLIK_ESLEMESI == {"levotiroksin": "levothyroxine"}
