"""Tek profil alerji çözücüsü: `check_rules` ve `resolve_food_constraints` aynı çözümü kullanır.

`resolve_food_constraints` katalog yolunda kullanıcının ham metnini yasak terim
yapıyordu: "fındık alerjisi" -> ['fındık alerjisi'], "fındık, ceviz" -> tek terim.
Ham terimle metin taraması "Fındıklı kek"i yakalamıyordu. İki çağıran da artık
`cozumle_profil` üzerinden aynı iğneleri, aynı registry eşleşmesini ve katalog
kanonik adını kullanır.
"""

import pytest

from src.quality.food_constraints import resolve_food_constraints, text_avoids_ingredients
from src.quality.ingredient_catalog import IngredientCatalog
from src.quality.rule_engine import RuleEngine
from src.rules.registry import load_food_constraint_registry


def _hard_avoid(alerji: str) -> list[str]:
    return list(resolve_food_constraints({"alerjiler": [alerji], "hastaliklar": []}).hard_avoid_ingredients)


def test_katalog_alerjisi_ham_metin_degil_kanonik_terim_uretir():
    terimler = _hard_avoid("fındık alerjisi")
    assert "fındık" in terimler
    assert "fındık alerjisi" not in terimler
    assert not text_avoids_ingredients("Fındıklı kek", terimler)


def test_virgullu_liste_iki_ayri_terim_uretir():
    terimler = _hard_avoid("fındık, ceviz")
    assert "fındık" in terimler and "ceviz" in terimler
    assert "fındık, ceviz" not in terimler


def test_registry_esli_deger_listedeki_katalog_alerjenini_kaybetmez():
    # "süt, fındık" süt kuralına doğrudan eşleşir; fındık yine yasak terim olmalı.
    assert "fındık" in _hard_avoid("süt, fındık")


# Kurucu kararı 27.09 B1: susam/soya/hardal/kereviz artık registry kuralıyla çözülür. Çözümsüz örnekler
# 14 alerjenin dışında kalan, grubu/kuralı olmayan VE besin haritasında olmayan uydurma değerlerdir (zorbuk, vandum, karambola).
# Görev 74 A1 madde 3: besin haritasındaki adlar (kivi, mango, limon) artık çözülür (Kaçın); bu testler çözümsüz için uydurma ad kullanır.
def test_cozumsuz_deger_yine_unresolved_kalir():
    fc = resolve_food_constraints({"alerjiler": ["zorbuk alerjisi"], "hastaliklar": []})
    assert fc.unresolved_profile_items == ("zorbuk alerjisi",)
    assert not fc.hard_avoid_ingredients


@pytest.mark.parametrize("deger", ["zorbuk alerjisi", "vandum alerjisi", "karambola"])
def test_kurali_olmayan_alerjen_unresolved_kalir(deger):
    fc = resolve_food_constraints({"alerjiler": [deger], "hastaliklar": []})
    assert fc.unresolved_profile_items == (deger,)


def test_susam_alerjisi_artik_susam_grubuna_cozulur():
    """Kurucu kararı 27.09 B1: susam kuralı ve bileşik gıda kapsamı (tahin, humus, helva, simit)."""
    fc = resolve_food_constraints({"alerjiler": ["susam alerjisi"], "hastaliklar": []})
    assert fc.unresolved_profile_items == ()
    assert {"susam", "tahin", "humus", "helva", "simit"} <= set(fc.hard_avoid_ingredients)
    assert "allergy-sesame:v1" in {e.get("rule_id") for e in fc.evidence}


def test_karisik_degerde_cozulemeyen_parca_unresolved_kalir():
    # Fındık katalogdan çözülür diye zorbuk sessizce düşmez: 422 kapısı çalışmalı (T1-c).
    fc = resolve_food_constraints({"alerjiler": ["zorbuk, fındık"], "hastaliklar": []})
    assert "fındık" in fc.hard_avoid_ingredients
    assert "zorbuk" in fc.unresolved_profile_items


def test_registry_esli_karisik_degerde_cozulemeyen_parca_unresolved_kalir():
    fc = resolve_food_constraints({"alerjiler": ["süt alerjisi, zorbuk"], "hastaliklar": []})
    assert "süt" in fc.hard_avoid_ingredients
    assert "zorbuk" in fc.unresolved_profile_items


def _check_rules_kural_idleri(profil: dict) -> set[str]:
    """Her grup alias'ını ve katalog girdisini içeren içerik: profille eşleşen her kural tetiklenir."""
    registry = load_food_constraint_registry()
    malzemeler = [a for g in registry["ingredient_groups"].values() for a in g.get("aliases") or []]
    malzemeler += [i["canonical_name"] for i in IngredientCatalog().ingredients]
    return set(RuleEngine().check_rules(profil, "", malzemeler)["matched_rules"])


def _resolve_kural_idleri(profil: dict) -> set[str]:
    return {e["rule_id"] for e in resolve_food_constraints(profil).evidence if e.get("rule_id")}


YAZIMLAR = [
    "süt", "süt alerjisi", "inek sütü alerjisi", "laktoz intoleransı", "laktoz hassasiyeti",
    "yumurta", "yumurta alerjisi", "fıstık alerjisi", "yer fıstığı alerjisi", "balık alerjisi",
    "kabuklu deniz ürünü alerjisi", "midye alerjisi", "fındık ve ceviz", "fındık, ceviz",
    "fındık-ceviz", "fındık ceviz alerjim var", "Fındık Alerjisi", "  fındık  ", "süt, fındık",
    "yumurta-balık", "inek sütü proteini", "kabuklu deniz ürünü", "susam alerjisi", "gluten",
]


@pytest.mark.parametrize("alerji", YAZIMLAR)
def test_iki_cagiran_ayni_kural_idlerini_uretir(alerji):
    profil = {"alerjiler": [alerji], "hastaliklar": []}
    assert _check_rules_kural_idleri(profil) == _resolve_kural_idleri(profil)


@pytest.mark.parametrize("hastalik", ["çölyak", "gut", "kronik böbrek hastalığı", "diyabet"])
def test_iki_cagiran_hastalikta_ayni_kural_idlerini_uretir(hastalik):
    profil = {"alerjiler": [], "hastaliklar": [hastalik]}
    assert _check_rules_kural_idleri(profil) == _resolve_kural_idleri(profil)


# P0-3a: tek alerji bölücü. Tanınmayan parça bütün değeri 422'ye götürür, kısmi çözüm yok;
# tanınan parça yine kısıtlanır (güvenli üst küme).
@pytest.mark.parametrize(("deger", "unresolved", "hard_icerir"), [
    ("fındık zorbuk", ("zorbuk",), {"fındık"}),
    ("süt zorbuk", ("zorbuk",), {"inek sütü"}),
    ("yer fıstığı zorbuk", ("zorbuk",), {"yer fıstığı"}),
    ("fındık ceviz", (), {"fındık", "ceviz"}),
    ("fındık ceviz badem", (), {"fındık", "ceviz", "badem"}),
    ("zorbuk vandum", ("zorbuk vandum",), set()),
    ("hardal kereviz", (), {"hardal", "kereviz"}),  # 27.09 B1: iki parça da artık kuralla çözülür
])
def test_tek_bolucu_bosluklu_deger(deger, unresolved, hard_icerir):
    fc = resolve_food_constraints({"alerjiler": [deger], "hastaliklar": []})
    assert fc.unresolved_profile_items == unresolved
    assert hard_icerir <= {t.casefold() for t in fc.hard_avoid_ingredients}


def test_tek_bolucu_tarif_yolu_taninan_parcayi_bloke_eder():
    from src.quality.rule_engine import RuleEngine

    sonuc = RuleEngine().check_rules({"alerjiler": ["fındık zorbuk"], "hastaliklar": []}, "",
                                     ["fındık"], structured_ingredients=True)
    assert sonuc["found_risks"], "fındık zorbuk profilinde fındık tarif yolunda bloke olmalı"


# B1 bağımsız incelemesi: yeni kuralların tarif yolu (yapılandırılmış malzeme listesi) doğrudan sınanır.
@pytest.mark.parametrize(("alerji", "malzeme"), [
    ("susam", "tahin"), ("soya", "soya sosu"), ("hardal", "baharatlar"), ("kereviz", "kereviz sapı"),
    ("hardal", "karışık baharat"), ("hardal", "köfte baharatı"), ("hardal", "tavuk baharatı"),
    ("hardal", "baharat karışımı"), ("kereviz", "karışık baharat"), ("kereviz", "köfte baharatı"),
    ("kereviz", "tavuk baharatı"), ("kereviz", "baharat karışımı"), ("susam", "hummus"),
])
def test_yeni_alerji_kurali_tarif_yolunda_bloke_eder(alerji, malzeme):
    for yapilandirilmis in (True, False):
        sonuc = RuleEngine().check_rules({"alerjiler": [alerji], "hastaliklar": []}, "", [malzeme],
                                         structured_ingredients=yapilandirilmis)
        assert sonuc["found_risks"], (alerji, malzeme, yapilandirilmis)


@pytest.mark.parametrize("alerji", ["hardal", "kereviz"])
def test_baharatsiz_bloke_edilmez(alerji):
    sonuc = RuleEngine().check_rules({"alerjiler": [alerji], "hastaliklar": []}, "", ["baharatsız"],
                                     structured_ingredients=True)
    assert not sonuc["found_risks"]


def test_findik_zorbuk_haftalik_planda_422(client):
    from test_api import login_with_profile

    login_with_profile(client, "5557003003", "Bolucu Test", alerjiler=["fındık zorbuk"])
    yanit = client.post("/api/weekly-plan", json={"kimin_icin": "kendim"})
    assert yanit.status_code == 422
    assert yanit.json()["error"]["code"] == "UNRESOLVED_PROFILE_HEALTH"
