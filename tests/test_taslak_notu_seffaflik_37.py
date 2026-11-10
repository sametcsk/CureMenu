"""Görev 37-2: TASLAK_KURAL_NOTU yalnız metin olarak tüm açıklama yüzeylerinde; seviye değişmez."""
import pytest

from src.medical_knowledge import medication_rules
from src.medical_knowledge.provenance import get_rule_provenance
from src.ilac_etkilesim import yemekte_riskli_ilac_etkilesimi
from src.medical_knowledge.medication_rules import kural_metni, kural_taslak_mi
from src.medical_knowledge.safety_checker import check_medication_food_safety
from src.messages import TASLAK_KURAL_NOTU

TASLAK = "levothyroxine-walnut-absorption:v1"


@pytest.fixture
def taslak_ceviz(monkeypatch):
    """Görev 44: gerçek veride ceviz kuralı Hüsna onaylı; not mekanizması sahte taslak durumuyla sınanır."""
    gercek = get_rule_provenance
    monkeypatch.setattr(medication_rules, "get_rule_provenance",
                        lambda rid: {**gercek(rid), "onaylayan": None} if rid == TASLAK else gercek(rid))


def test_taslak_kural_aciklamasi_not_tasir_ve_seviye_ayni(taslak_ceviz):
    assert kural_taslak_mi(TASLAK)
    sonuc = check_medication_food_safety(["levotiroksin"], "ceviz")
    assert sonuc["severity"] == "caution"
    assert TASLAK_KURAL_NOTU in sonuc["explanation"]


def test_ilac_etkilesim_yuzeyi_not_tasir(taslak_ceviz):
    assert any(TASLAK_KURAL_NOTU in r for r in yemekte_riskli_ilac_etkilesimi("ceviz", ["levotiroksin"]))


def test_onayli_kural_not_tasimaz():
    for ilac, yemek in (("varfarin", "ıspanak"), ("metformin", "alkol"), ("statin", "greyfurt")):
        for kural in check_medication_food_safety([ilac], yemek)["matched_rules"]:
            if not kural_taslak_mi(kural["rule_id"]):
                assert TASLAK_KURAL_NOTU not in kural_metni(kural)
                return
    raise AssertionError("onaylı eşleşen kural bulunamadı; örnek yemek/ilaç güncellenmeli")
