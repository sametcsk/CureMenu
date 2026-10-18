"""Görev 26-2b: tüm kuralları taslak (onaylayan=null) ilaçta, eşleşmeyen besin ASLA "Kayıtlı kısıt bulunmadı" olmaz."""
import json
import random
from pathlib import Path

import pytest

from src.medical_knowledge import medication_rules
from src.medical_knowledge.medication_rules import match_rules, taslak_ilac_mi
from src.medical_knowledge.provenance import get_rule_provenance
from src.medical_knowledge.safety_checker import check_medication_food_safety
from src.quality.besin_karari import DIKKAT, EMIN_DEGIL, KISIT_YOK, besin_karari
from src.quality.food_constraints import resolve_food_constraints
from src.rules.registry import load_medications_unified

_VERI = Path(__file__).resolve().parents[1] / "data"
TASLAK = ["ramipril", "spironolakton", "lityum"]
# (ilaç, eşleşen besin, eşleşmeyen yüksek-K/sodyum besin, nötr besin)
SENARYO = [
    ("ramipril", "tuz ikamesi", "portakal", "pirinç"),
    ("spironolakton", "muz", "portakal", "pirinç"),
    ("spironolakton", "muz", "patates", "pirinç"),
    ("lityum", "tuzsuz diyet", "turşu", "pirinç"),
]


def _karar(ilac: str, besin: str):
    fc = resolve_food_constraints({"ilaclar": [ilac]})
    return besin_karari(fc, [ilac], [], besin)


@pytest.mark.parametrize("ilac,eslesen,yuksek,notr", SENARYO)
def test_taslak_ilac_seviyeleri(ilac, eslesen, yuksek, notr):
    assert _karar(ilac, eslesen).karar == DIKKAT
    for besin in (yuksek, notr):
        kart = _karar(ilac, besin)
        assert kart.karar == EMIN_DEGIL, (ilac, besin)
        assert "medication:taslak_kapsam_disi" in kart.kural_kimlikleri
        sonuc = check_medication_food_safety([ilac], besin)
        assert sonuc["severity"] == "unknown" and sonuc["needs_professional_review"] is True
        assert sonuc["taslak_kapsam_disi"]


def test_uc_ilac_taslak_sayilir():
    assert all(taslak_ilac_mi(i) for i in TASLAK)


@pytest.mark.parametrize("ilac", ["varfarin", "atorvastatin", "metformin", "levotiroksin", "siprofloksasin", "linezolid"])
def test_onayli_gecmis_ilaclar_etkilenmez(ilac):
    assert not taslak_ilac_mi(ilac)
    assert check_medication_food_safety([ilac], "pirinç")["severity"] == "safe"
    assert _karar(ilac, "pirinç").karar == KISIT_YOK


def test_karisik_listede_eslesen_dikkat_digeri_emin_degilim():
    # ramipril eşleşir (caution) ama lityum bu besinde kapsam dışı: kart "Emin değilim" olmalı, "Dikkat" maskelememeli.
    fc = resolve_food_constraints({"ilaclar": ["ramipril", "lityum"]})
    kart = besin_karari(fc, ["ramipril", "lityum"], [], "tuz ikamesi")
    assert kart.karar == EMIN_DEGIL
    assert "ramipril-potassium-salt-substitute:v1" in kart.kural_kimlikleri


def test_sahte_onayli_fixture_kisit_yok_serbest(monkeypatch):
    """YALNIZ fixture: onay varmış gibi işaretlenen ilaç eski davranışa döner. Gerçek veride sahte onay yok."""
    gercek = get_rule_provenance

    def onayli(rule_id):
        kayit = gercek(rule_id)
        if kayit and rule_id.startswith("spironolactone"):
            kayit["onaylayan"] = "Dyt. Test Fixture"
        return kayit

    monkeypatch.setattr(medication_rules, "get_rule_provenance", onayli)
    assert not taslak_ilac_mi("spironolakton")
    assert check_medication_food_safety(["spironolakton"], "portakal")["severity"] == "safe"
    assert _karar("spironolakton", "portakal").karar == KISIT_YOK
    assert _karar("spironolakton", "muz").karar == DIKKAT
    assert taslak_ilac_mi("lityum")  # diğer taslak etkilenmez


def test_gercek_veride_taslak_kurallarin_onaylayani_bos():
    for kural in ("ramipril-potassium-salt-substitute:v1", "spironolactone-potassium-rich-foods:v1",
                  "lithium-sodium-intake-consistency:v1"):
        assert get_rule_provenance(kural)["onaylayan"] is None


def test_her_taslak_ilac_eslesmeyen_20_besinde_kisit_yok_cikmaz():
    besinler = [k for k in json.loads((_VERI / "ingredient_nutrition_map.json").read_text(encoding="utf-8"))
                if not k.startswith("_")]
    taslaklar = [m for m in load_medications_unified()["medications"] if taslak_ilac_mi(m["id"])]
    # Görev 26-3 parti 2: losartan, valsartan, kolşisin, simvastatin, takrolimus, siklosporin, allopürinol eklendi.
    assert {m["id"] for m in taslaklar} == {
        "ramipril", "spironolactone", "lithium", "losartan", "valsartan", "colchicine", "simvastatin",
        "tacrolimus", "cyclosporine", "allopurinol"}
    for med in taslaklar:
        adaylar = [b for b in besinler if not match_rules([med["id"]], b)]
        for besin in random.Random(26).sample(adaylar, 20):
            assert check_medication_food_safety([med["id"]], besin)["severity"] == "unknown", (med["id"], besin)
            assert _karar(med["id"], besin).karar != KISIT_YOK, (med["id"], besin)


def test_kanitsiz_kural_taslak_sayilir(monkeypatch):
    monkeypatch.setattr(medication_rules, "get_rule_provenance", lambda rid: None)
    assert taslak_ilac_mi("spironolakton")
    assert check_medication_food_safety(["spironolakton"], "portakal")["severity"] == "unknown"


def test_karisik_liste_onayli_ve_taslak():
    fc = resolve_food_constraints({"ilaclar": ["varfarin", "lityum"]})
    kart = besin_karari(fc, ["varfarin", "lityum"], [], "pirinç")
    assert kart.karar == EMIN_DEGIL
    assert check_medication_food_safety(["varfarin", "lityum"], "pirinç")["needs_professional_review"] is True
    assert check_medication_food_safety(["varfarin"], "pirinç")["severity"] == "safe"


def test_buyuk_harf_ve_alias_taslak_sayilir():
    assert check_medication_food_safety(["LİTYUM"], "pirinç")["severity"] == "unknown"
    assert check_medication_food_safety(["Aldactone"], "pirinç")["severity"] == "unknown"


def test_kismen_onayli_ilac_yok():
    """Taslak (onaylayan=null) ve onaylı kuralı karışık ilaç, `taslak_ilac_mi`nin hep-ya-hiç kararını yanıltır."""
    for med in load_medications_unified()["medications"]:
        taslak = []
        for inter in med["interactions"]:
            if inter["severity"] == "info":
                continue
            kayit = get_rule_provenance(inter["message_key"]) or {}
            taslak.append("onaylayan" in kayit and not kayit["onaylayan"])
        assert len(set(taslak)) <= 1, (
            f"{med['id']}: kısmen onaylı ilaç — karar kural bazında olmalı (Görev 26 orta bulgu 2)")
