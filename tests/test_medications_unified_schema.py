"""medications_unified.json şema doğrulaması ve "info" seviyesinin karara etkisizliği (Görev 18)."""

import copy

import pytest

from src.medical_knowledge import medication_rules
from src.medical_knowledge.safety_checker import check_medication_food_safety
from src.rules.registry import RuleRegistryError, load_medications_unified, parse_medications_unified


def _ham() -> dict:
    return {
        "schema_version": 1,
        "version": "test:v1",
        "severity_levels": ["info", "caution", "avoid"],
        "medications": [
            {
                "id": "warfarin",
                "names": ["coumadin"],
                "class": "anticoagulant",
                "interactions": [
                    {"ingredients": ["ispanak"], "severity": "caution", "message_key": "t-1", "note": "n"},
                ],
            }
        ],
    }


def test_gercek_dosya_gecerli_ve_info_icermez():
    veri = load_medications_unified()
    seviyeler = {i["severity"] for m in veri["medications"] for i in m["interactions"]}
    assert seviyeler <= {"caution", "avoid"}


def test_gecerli_ornek_yuklenir():
    assert parse_medications_unified(_ham())["medications"][0]["id"] == "warfarin"


def test_bilinmeyen_siddet_hata_verir():
    ham = _ham()
    ham["medications"][0]["interactions"][0]["severity"] = "high"
    with pytest.raises(RuleRegistryError):
        parse_medications_unified(ham)


def test_bos_names_hata_verir():
    ham = _ham()
    ham["medications"][0]["names"] = []
    with pytest.raises(RuleRegistryError):
        parse_medications_unified(ham)


def test_bos_etkilesim_listesi_hata_verir():
    ham = _ham()
    ham["medications"][0]["interactions"] = []
    with pytest.raises(RuleRegistryError):
        parse_medications_unified(ham)


def test_tekrarlanan_id_hata_verir():
    ham = _ham()
    ham["medications"].append(copy.deepcopy(ham["medications"][0]))
    with pytest.raises(RuleRegistryError):
        parse_medications_unified(ham)


def test_tekrarlanan_mesaj_anahtari_hata_verir():
    ham = _ham()
    ikinci = copy.deepcopy(ham["medications"][0])
    ikinci["id"] = "metformin"
    ham["medications"].append(ikinci)
    with pytest.raises(RuleRegistryError):
        parse_medications_unified(ham)


def test_info_etkilesimi_kacin_veya_dikkat_uretmez(monkeypatch):
    ham = _ham()
    ham["medications"][0]["interactions"] = [
        {"ingredients": ["muz"], "severity": "info", "message_key": "t-info", "note": "aç karnına alın"},
    ]
    kurallar = medication_rules.build_decision_rules(parse_medications_unified(ham))
    monkeypatch.setattr(medication_rules, "load_high_risk_medication_rules", lambda: kurallar)

    sonuc = check_medication_food_safety(["warfarin"], "muz")

    assert sonuc["severity"] == "safe"
    assert sonuc["matched_rules"] == []
