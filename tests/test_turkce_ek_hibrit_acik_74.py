"""Görev 74 Aşama 1: `test_turkce_ek_eslemesi_26_3b.py` KAPALI moda sabit; aynı vakaların hibrit AÇIK hâli burada kilitli.

Beklenen: kurallı ilaçta çekimli yazım açık modda da kapalıdaki seviyeyi verir (hibrit yalnız kuralsız/taslak ilaçta
genel bilgi ekler; seviyeyi gevşetmez).
"""
import pytest

from src.config import settings
from src.medical_knowledge.medication_rules import load_high_risk_medication_rules, match_rules
from src.medical_knowledge.normalizer import normalize_text
from src.medical_knowledge.safety_checker import check_medication_food_safety

VAKALAR = [
    ("atorvastatin", "greyfurtu", "caution"), ("atorvastatin", "greyfurt suyunu", "caution"),
    ("varfarin", "ıspanağı", "caution"), ("varfarin", "brokoliyi", "caution"),
    ("metformin", "şarabı", "caution"), ("metformin", "alkolü", "caution"),
    ("levotiroksin", "sütü", "caution"), ("levotiroksin", "peyniri", "caution"),
    ("siprofloksasin", "ayranı", "caution"), ("linezolid", "sucuğu", "avoid"), ("linezolid", "soya sosunu", "avoid"),
    ("losartan", "tuz ikamesini", "caution"), ("takrolimus", "greyfurtu", "avoid"), ("kolşisin", "greyfurt suyunu", "avoid"),
]
EKLER = ("i", "e", "dan", "li", "la", "in")


@pytest.fixture(autouse=True)
def _hibrit_acik(monkeypatch):
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", True)


@pytest.mark.parametrize("ilac,yazim,seviye", VAKALAR)
def test_acik_modda_cekimli_yazim_ayni_seviye(ilac, yazim, seviye):
    sonuc = check_medication_food_safety([ilac], yazim)
    assert sonuc["severity"] == seviye, (ilac, yazim, sonuc["severity"])
    assert "Kayıtlı kısıt" not in sonuc["explanation"]


def test_acik_modda_her_kural_terimi_x_ek_kuralin_seviyesini_dondurur():
    kontrol = 0
    for kural in load_high_risk_medication_rules()["rules"]:
        for terim in kural.risk_terms:
            kok = normalize_text(terim)
            for ek in EKLER:
                eslesen = [m for m in match_rules([kural.medication], kok + ek) if m["rule_id"] == kural.rule_id]
                assert eslesen and eslesen[0]["severity"] == kural.severity, (kural.rule_id, terim, ek)
                kontrol += 1
    assert kontrol > 300


def test_acik_modda_taslak_ilacta_cekimli_terim_kuralin_seviyesinde():
    assert check_medication_food_safety(["losartan"], "potasyumlu tuzu")["severity"] == "caution"
    assert check_medication_food_safety(["allopürinol"], "şarabı")["severity"] == "caution"


def test_acik_modda_olumsuzlama_ve_yanlis_pozitif_degismez():
    assert not match_rules(["metformin"], "alkolü içermez")
    assert match_rules(["metformin"], "alkolü yoğun içecek")
    assert not match_rules(["metformin"], "birazdan")
