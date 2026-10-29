"""Alerji alanına yazılan gluten/buğday çölyak kuralına bağlanır (T1-b, registry v4).

Kullanıcı glutenden kaçınmayı çoğu zaman alerji alanına yazar ("gluten alerjisi",
"buğday, süt", hatta "çölyak"). Registry v3'te çölyak kuralı yalnız hastalık alanını
okuyordu: bu yazımlar `unresolved_profile_items`'a düşüyor, ürün 422 dönüyordu ve menü
denetimi ancak profil özetiyle kurulan geçici birleşimle yakalıyordu. v4'te kural
`cross_field_aliases` ile alerji alanını da okur; mesaj alerji dilindedir.
"""
import json

import pytest

import src.rules.registry as registry_mod
from src.quality.food_constraints import resolve_food_constraints
from src.quality.rule_engine import RuleEngine
from src.rules.registry import (
    RuleRegistryError,
    load_food_constraint_registry,
    load_ingredient_catalog,
)

KURAL = "disease-celiac-gluten:v1"
COLYAK_HASTALIK = {"alerjiler": [], "hastaliklar": ["çölyak"]}
YAZIMLAR = [
    "gluten", "gluten alerjisi", "gluten hassasiyeti", "gluten intoleransı", "çölyak",
    "buğday", "buğday alerjisi",
    # P0-1 normalizasyonu: dolgu kelimesi ve büyük harf
    "Gluten alerjim var", "Buğday Alerjisi",
]


def _terimler() -> list[str]:
    """Katalogdaki her ad/alias + gluten grubu + muaf tutulması gereken yazımlar."""
    terimler = set(load_food_constraint_registry()["ingredient_groups"]["gluten"]["aliases"])
    for girdi in load_ingredient_catalog()["ingredients"]:
        terimler.add(girdi["canonical_name"])
        terimler.update(girdi.get("aliases") or [])
    terimler.update({"Bulgur pilavı", "glutensiz makarna", "karabuğday", "mısır ekmeği", "yulaf"})
    return sorted(terimler)


def _bloke_kume(profil: dict) -> set[str]:
    motor = RuleEngine()
    return {
        terim for terim in _terimler()
        if motor.check_rules(profil, "", [terim], structured_ingredients=True)["found_risks"]
    }


def test_registry_surumu_v4_ve_capraz_alan():
    registry = load_food_constraint_registry()
    assert registry["version"] == "food_constraints:v23"
    kural = next(r for r in registry["profile_rules"] if r["rule_id"] == KURAL)
    assert kural["profile_field"] == "hastaliklar"
    assert set(kural["cross_field_aliases"]) == {"alerjiler"}
    assert "Çölyak" not in kural["cross_field_message"]


@pytest.mark.parametrize("yazim", YAZIMLAR)
def test_alerji_alanindaki_yazim_colyakla_ayni_kumeyi_bloke_eder(yazim):
    assert _bloke_kume({"alerjiler": [yazim], "hastaliklar": []}) == _bloke_kume(COLYAK_HASTALIK)


@pytest.mark.parametrize("yazim", YAZIMLAR)
def test_resolve_gluten_grubunu_hard_avoida_koyar(yazim):
    fc = resolve_food_constraints({"alerjiler": [yazim], "hastaliklar": []})
    gluten = load_food_constraint_registry()["ingredient_groups"]["gluten"]["aliases"]
    assert fc.unresolved_profile_items == ()
    assert set(gluten) <= set(fc.hard_avoid_ingredients)
    kanit = [e for e in fc.evidence if e.get("rule_id") == KURAL]
    assert kanit and all(e["cross_field"] == "alerjiler" for e in kanit)
    # Alerji alanındaki değer sağlık etiketi/bağlamı olmaz (değişmez #1, #3).
    assert fc.profile_health_labels == () and fc.health_considerations == ()


@pytest.mark.parametrize(
    ("deger", "ek_terim"),
    [("gluten, süt", "süt"), ("buğday, süt", "süt"), ("çölyak, fındık", "fındık")],
)
def test_karisik_deger_artik_cozulur(deger, ek_terim):
    fc = resolve_food_constraints({"alerjiler": [deger], "hastaliklar": []})
    assert fc.unresolved_profile_items == ()
    assert {"gluten", "buğday", "bulgur", ek_terim} <= set(fc.hard_avoid_ingredients)


def test_hastalik_alani_kaniti_capraz_isaret_tasimaz():
    fc = resolve_food_constraints(COLYAK_HASTALIK)
    kanit = [e for e in fc.evidence if e.get("rule_id") == KURAL]
    assert kanit and all("cross_field" not in e for e in kanit)
    assert fc.health_considerations == ("çölyak",)


@pytest.mark.parametrize("yazim", ["buğday alerjisi", "gluten"])
def test_alerji_alanindan_gelen_eslesme_alerji_dilinde_konusur(yazim):
    sonuc = RuleEngine().check_rules({"alerjiler": [yazim], "hastaliklar": []}, "Bulgur pilavı", [])
    assert KURAL in sonuc["matched_rules"]
    assert f"Alerji riski (Kesin İhlal): {yazim}" in sonuc["found_risks"]
    assert not any("Çölyak" in risk for risk in sonuc["found_risks"])
    bulgular = [b for b in sonuc["evidence_findings"] if b["restriction_identifier"] == yazim]
    assert bulgular and all(b["restriction_type"] == "allergy" for b in bulgular)


def test_hastalik_alani_mesaji_degismez():
    sonuc = RuleEngine().check_rules(COLYAK_HASTALIK, "Bulgur pilavı", [])
    assert sonuc["found_risks"] == ["Çölyak veya gluten hassasiyeti kaydıyla çakışan bir içerik bulundu."]


@pytest.mark.parametrize("yazim", ["karabuğday alerjisi", "glutensiz beslenirim"])
def test_benzer_yazim_capraz_kurala_eslenmez(yazim):
    sonuc = RuleEngine().check_rules({"alerjiler": [yazim], "hastaliklar": []}, "Bulgur pilavı", [])
    assert KURAL not in sonuc["matched_rules"]


def test_her_capraz_alias_provenans_tasir():
    from pathlib import Path

    from src.governance.version_registry import get_component_versions

    yol = Path(__file__).resolve().parents[1] / "data" / "catalog_decisions.provenance.json"
    kararlar = [k for k in json.loads(yol.read_text(encoding="utf-8"))["decisions"] if k["tur"] == "alan_eslemesi"]
    kural = next(r for r in load_food_constraint_registry()["profile_rules"] if r["rule_id"] == KURAL)
    assert sorted(k["alias"] for k in kararlar) == sorted(kural["cross_field_aliases"]["alerjiler"])
    for karar in kararlar:
        assert (karar["yon"], karar["onaylayan"], karar["onay_turu"]) == ("kisitlama", "kurucu", "gecici_kisitlama")
        assert (karar["uzman_onayi"], karar["gerekli_uzman"]) == ("bekliyor", "diyetisyen")
        assert karar["etkilenen_kurallar"] == [KURAL]
    assert get_component_versions()["food_constraints"] == load_food_constraint_registry()["version"]


def _gecici_registry(tmp_path, monkeypatch, degistir):
    veri = json.loads(registry_mod.FOOD_CONSTRAINT_RULE_PATH.read_text(encoding="utf-8"))
    kural = next(r for r in veri["profile_rules"] if r["rule_id"] == KURAL)
    degistir(kural)
    yol = tmp_path / "food_constraints.json"
    yol.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(registry_mod, "FOOD_CONSTRAINT_RULE_PATH", yol)
    load_food_constraint_registry.cache_clear()


@pytest.mark.parametrize(
    "degistir",
    [
        lambda k: k.pop("cross_field_message"),
        lambda k: k.update(cross_field_aliases={"hastaliklar": ["gluten"]}),  # kendi alanı
        lambda k: k.update(cross_field_aliases={"ilaclar": ["gluten"]}),
        lambda k: k.update(cross_field_aliases={"alerjiler": []}),
    ],
)
def test_sema_hatali_capraz_alani_reddeder(tmp_path, monkeypatch, degistir):
    _gecici_registry(tmp_path, monkeypatch, degistir)
    try:
        with pytest.raises(RuleRegistryError):
            load_food_constraint_registry()
    finally:
        load_food_constraint_registry.cache_clear()
