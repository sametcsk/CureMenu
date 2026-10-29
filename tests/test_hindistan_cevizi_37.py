"""Görev 37-4: "hindistan cevizi" levotiroksin–ceviz kuralını tetiklemez; alerji tarafı gevşemez."""
import pytest

from src.medical_knowledge.safety_checker import check_medication_food_safety
from src.quality.food_constraints import avoided_ingredients_in_text, resolve_food_constraints

CEVIZ_KURALI = "levothyroxine-walnut-absorption:v1"


def _kurallar(yemek: str) -> list[str]:
    return [k["rule_id"] for k in check_medication_food_safety(["levotiroksin"], yemek)["matched_rules"]]


@pytest.mark.parametrize("yemek", ["hindistan cevizi", "Hindistan cevizli kurabiye", "hindistan cevizi rendesi"])
def test_hindistan_cevizi_ceviz_kuralini_tetiklemez(yemek):
    assert CEVIZ_KURALI not in _kurallar(yemek)


@pytest.mark.parametrize("yemek", ["ceviz", "cevizli kek", "hindistan cevizi ve ceviz", "brezilya cevizi"])
def test_gercek_ceviz_kurali_korunur(yemek):
    assert CEVIZ_KURALI in _kurallar(yemek)


@pytest.mark.parametrize("alerji", ["ceviz", "kuruyemiş"])
def test_alerji_hindistan_cevizini_eskisi_gibi_yakalar(alerji):
    fc = resolve_food_constraints({"alerjiler": [alerji]})
    bulunan = avoided_ingredients_in_text("hindistan cevizi", fc.hard_avoid_ingredients, fc.etiket_onekleri)
    assert bulunan, "ilaç istisnası paylaşılan eşleştiriciyi gevşetmemeli"


def test_cevizli_ve_sutlu_yazimlar():
    assert CEVIZ_KURALI in _kurallar("cevizli")
    assert CEVIZ_KURALI not in _kurallar("hindistan cevizi sütü")
