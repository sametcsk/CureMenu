import pytest

from src.medical_knowledge.safety_checker import check_medication_food_safety
from src.grocery.health import assess_item_health
from src.quality.ingredient_catalog import IngredientCatalog
from src.quality.rule_engine import RuleEngine
from src.rules.registry import load_food_constraint_registry, load_ingredient_catalog


def _check(
    *,
    allergies=None,
    diseases=None,
    meal="",
    ingredients=None,
    structured_ingredients=False,
):
    return RuleEngine().check_rules(
        {
            "alerjiler": allergies or [],
            "hastaliklar": diseases or [],
        },
        meal,
        ingredients if ingredients is not None else [meal],
        structured_ingredients=structured_ingredients,
    )


def test_food_constraint_registry_is_versioned_and_data_driven():
    registry = load_food_constraint_registry()

    assert registry["version"] == "food_constraints:v26"
    assert {"cow_milk", "egg", "peanut", "gluten", "offal"}.issubset(
        registry["ingredient_groups"]
    )
    assert all(rule["outcome"] in {"block", "caution", "unknown"} for rule in registry["profile_rules"])


def test_ingredient_catalog_is_small_versioned_and_schema_complete():
    catalog = load_ingredient_catalog()
    required_fields = {
        "canonical_name",
        "aliases",
        "tags",
        "allergens",
        "gluten_status",
        "milk_product",
        "purine_level",
        "vitamin_k_level",
        "ckd_caution_tags",
    }

    assert catalog["version"] == "ingredient_catalog:v1"
    assert 50 <= len(catalog["ingredients"]) <= 100
    assert all(required_fields.issubset(ingredient) for ingredient in catalog["ingredients"])


def test_catalog_distinguishes_plant_milk_from_dairy():
    catalog = IngredientCatalog()

    almond_milk = catalog.resolve("badem sütü")
    yogurt = catalog.resolve("yoğurt")

    assert almond_milk is not None
    assert almond_milk.canonical_name == "badem sütü"
    assert almond_milk.ingredient["milk_product"] is False
    assert yogurt is not None
    assert yogurt.ingredient["milk_product"] is True


def test_catalog_distinguishes_gluten_free_and_regular_bread():
    catalog = IngredientCatalog()

    gluten_free = catalog.resolve("glutensiz ekmek")
    regular = catalog.resolve("normal ekmek")

    assert gluten_free is not None
    assert gluten_free.ingredient["gluten_status"] == "free"
    assert regular is not None
    assert regular.ingredient["gluten_status"] == "contains"


@pytest.mark.parametrize("ingredient", ["süt", "yoğurt", "peynir"])
def test_cow_milk_allergy_blocks_real_dairy(ingredient):
    result = _check(allergies=["İnek sütü proteini"], meal=ingredient)

    assert result["found_risks"]
    assert "allergy-cow-milk:v1" in result["matched_rules"]


@pytest.mark.parametrize("allergy", ["İnek sütü proteini", "süt"])
def test_cow_milk_allergy_allows_almond_milk(allergy):
    result = _check(allergies=[allergy], meal="Badem sütü ile chia pudingi")

    assert result["found_risks"] == []


@pytest.mark.parametrize("ingredient", ["süt", "lor peyniri", "çökelek"])
def test_lactose_sensitivity_blocks_regular_dairy(ingredient):
    result = _check(allergies=["laktoz hassasiyeti"], meal=ingredient)

    assert result["found_risks"]
    assert "sensitivity-lactose-dairy:v1" in result["matched_rules"]
    assert "alerjisi" not in " ".join(result["found_risks"]).casefold()


def test_lactose_sensitivity_allows_lactose_free_yogurt():
    result = _check(allergies=["laktoz"], meal="Laktozsuz yoğurt ve meyve")

    assert result["found_risks"] == []


def test_egg_allergy_blocks_egg():
    result = _check(allergies=["yumurta"], ingredients=["yumurta", "domates"])

    assert result["found_risks"]


def test_egg_allergy_allows_egg_free_recipe():
    result = _check(allergies=["yumurta"], meal="Yumurtasız sebzeli mücver")

    assert result["found_risks"] == []


def test_celiac_blocks_regular_bread():
    result = _check(diseases=["çölyak"], ingredients=["normal ekmek"])

    assert result["found_risks"]
    assert "disease-celiac-gluten:v1" in result["matched_rules"]


def test_celiac_allows_gluten_free_bread():
    result = _check(diseases=["çölyak"], ingredients=["glutensiz ekmek"])

    assert result["found_risks"] == []


def test_peanut_allergy_blocks_peanut():
    result = _check(allergies=["yer fıstığı"], ingredients=["yer fıstığı ezmesi"])

    assert result["found_risks"]


def test_profile_declaration_and_negative_wording_do_not_trigger_food_allergy():
    profile = {"alerjiler": ["fındık"], "hastaliklar": []}
    with_nut = RuleEngine().check_rules(profile, "Fındıklı baklava", ["Fındıklı baklava"])
    without_nut = RuleEngine().check_rules(profile, "Fındıksız granola", ["Fındıksız granola"])
    lactose_free = RuleEngine().check_rules({"alerjiler": ["süt"], "hastaliklar": []}, "Laktozsuz yoğurt", ["Laktozsuz yoğurt"])
    intolerans = RuleEngine().check_rules({"alerjiler": ["laktoz intoleransı"], "hastaliklar": []},
                                          "Laktozsuz yoğurt", ["Laktozsuz yoğurt"])

    assert with_nut["found_risks"]
    assert without_nut["found_risks"] == []
    # Laktozsuz ürün süt proteinini taşır (AB 1169/2011 Ek II): süt ALERJİSİNDE engellenir,
    # laktoz intoleransında "laktozsuz" grubun tanımlı etiketi olarak muaf kalır.
    assert lactose_free["found_risks"]
    assert intolerans["found_risks"] == []


def test_onceki_kelimenin_siz_eki_malzemeyi_muaf_tutmaz():
    """'yağsız süt', 'şekersiz fıstık ezmesi': -siz başka bir şeyin yokluğudur (güvenlik çekirdeği 2a)."""
    for alerji, malzeme in (("süt", "yağsız süt"), ("süt", "tuzsuz tereyağı"), ("balık", "kemiksiz balık"),
                            ("yer fıstığı", "şekersiz fıstık ezmesi"), ("yer fıstığı", "Fıstık ezmeli tost")):
        sonuc = RuleEngine().check_rules({"alerjiler": [alerji], "hastaliklar": []}, "", [malzeme],
                                         structured_ingredients=True)
        assert sonuc["found_risks"], (alerji, malzeme)
    for alerji, malzeme in (("gluten", "glutensiz ekmek"), ("süt", "sütsüz kek"), ("yumurta", "yumurtasız kek")):
        sonuc = RuleEngine().check_rules({"alerjiler": [alerji], "hastaliklar": []}, "", [malzeme],
                                         structured_ingredients=True)
        assert sonuc["found_risks"] == [], (alerji, malzeme)


def test_kidney_disease_does_not_create_offal_warning():
    result = _check(
        diseases=["evre 3 kronik böbrek hastalığı"],
        meal="Sebzeli karabuğday kasesi",
    )

    assert result["found_risks"] == []
    assert result["found_warnings"]
    assert all("sakatat" not in warning.casefold() for warning in result["found_warnings"])


def test_gout_offal_is_block_husna_madde_4():
    # Uzman cevabı, form madde 4, 2026-10-30 (Hüsna Gökçel): gut + sakatat = Kaçın (önceki taslak: Dikkat).
    result = _check(diseases=["gut"], ingredients=["kuzu böbrek"])

    assert result["found_risks"]


def test_unknown_structured_product_is_marked_uncertain_not_safe():
    result = _check(
        meal="Protein bar",
        ingredients=["protein bar"],
        structured_ingredients=True,
    )

    assert result["found_risks"] == []
    assert result["unknown_ingredients"] == ["protein bar"]
    assert any(
        "katalogda doğrulanamayan" in warning
        for warning in result["found_warnings"]
    )


def test_profile_restriction_without_matching_structured_food_is_clear_not_conflict():
    result = _check(
        allergies=["yer fıstığı"],
        ingredients=["tavuk", "brokoli"],
        structured_ingredients=True,
    )

    finding = next(item for item in result["evidence_findings"] if item["restriction_type"] == "allergy")
    assert result["found_risks"] == []
    assert result["confirmed_conflicts"] == []
    assert finding["evidence_level"] == "CLEAR"
    assert finding["matched_ingredient"] == ""


def test_explicit_structured_allergen_has_confirmed_evidence():
    result = _check(
        allergies=["yer fıstığı"],
        ingredients=["yer fıstığı"],
        structured_ingredients=True,
    )

    finding = next(item for item in result["confirmed_conflicts"] if item["restriction_type"] == "allergy")
    assert finding["evidence_level"] == "CONFIRMED"
    assert finding["evidence_source"] in {"ingredient_catalog", "explicit_input"}
    assert finding["matched_ingredient"]


def test_unknown_structured_food_requires_verification_without_claiming_conflict():
    result = _check(
        allergies=["yer fıstığı"],
        ingredients=["işletme özel karışımı"],
        structured_ingredients=True,
    )

    allergy_finding = next(item for item in result["evidence_findings"] if item["restriction_type"] == "allergy")
    assert result["found_risks"] == []
    assert result["confirmed_conflicts"] == []
    assert allergy_finding["evidence_level"] == "UNKNOWN"
    assert result["unknown_ingredients"] == ["işletme özel karışımı"]


def test_only_the_observed_allergen_is_confirmed_when_profile_has_multiple_allergies():
    result = _check(
        allergies=["yer fıstığı", "yumurta"],
        ingredients=["yumurta", "domates"],
        structured_ingredients=True,
    )

    confirmed = {
        item["restriction_identifier"].casefold()
        for item in result["confirmed_conflicts"]
    }
    assert confirmed == {"yumurta"}
    peanut = next(
        item for item in result["evidence_findings"]
        if item["restriction_identifier"].casefold() == "yer fıstığı"
    )
    assert peanut["evidence_level"] == "CLEAR"


def test_unstructured_missing_food_evidence_is_unknown_not_found():
    result = _check(
        allergies=["yer fıstığı"],
        meal="İçerik bilgisi paylaşılmadı",
        ingredients=[],
        structured_ingredients=False,
    )

    finding = next(item for item in result["evidence_findings"] if item["restriction_type"] == "allergy")
    assert result["found_risks"] == []
    assert result["confirmed_conflicts"] == []
    assert finding["evidence_level"] == "UNKNOWN"


def test_warfarin_vitamin_k_guidance_emphasizes_consistency_not_ban():
    result = check_medication_food_safety(["Warfarin"], "Ispanak yemeği")
    explanation = " ".join(rule["explanation"] for rule in result["matched_rules"])

    assert result["severity"] == "caution"
    assert "tamamen kesmek yerine" in explanation
    assert "düzenli ve tutarlı" in explanation


def test_levothyroxine_food_timing_is_caution_not_block():
    result = check_medication_food_safety(["Levotiroksin"], "Yoğurt ve yulaf")

    assert result["severity"] == "caution"
    assert result["matched_rules"]


def test_allergy_block_takes_priority_over_medication_caution():
    result = assess_item_health(
        "Yoğurt",
        allergies=["İnek sütü proteini"],
        diseases=[],
        medications=["Levotiroksin"],
    )

    assert result.status == "avoid"
    # Görev 64: neden kullanıcı metni (iç etiket yok); metin şablonu messages.py'de değil → "alerjen" + malzeme adı.
    neden = result.reason.casefold()
    assert "Kesin İhlal" not in result.reason
    assert "alerjen" in neden and "İnek sütü proteini".casefold() in neden
    # Testin vaadi: ilaç uyarısı aynı üründe VAR ama neden olarak seçilmez (alerji önce gelir).
    from src.medical_knowledge.safety_checker import check_medication_food_safety

    ilac = check_medication_food_safety(["Levotiroksin"], "Yoğurt")
    assert ilac["matched_rules"], "ilaç uyarısı tetiklenmeli; yoksa test önceliği sınamaz"
    assert all(k["explanation"].casefold() not in neden for k in ilac["matched_rules"])
    assert "levotiroksin" not in neden and "ilaç" not in neden


# ── HARD-AVOID METİN EŞLEŞTİRME (kelime sınırı + olumsuzluk eki) ──

def test_avoided_ingredients_still_catch_plain_and_suffixed_mentions():
    """Eşleştirici gevşemez: ek almış Türkçe biçimler yakalanmaya devam eder."""
    from src.quality.food_constraints import avoided_ingredients_in_text

    assert avoided_ingredients_in_text("Sütlü tatlı", ["süt"]) == ("süt",)
    assert avoided_ingredients_in_text("Yumurtalı kek", ["yumurta"]) == ("yumurta",)
    assert avoided_ingredients_in_text("Buğdaylı ekmek", ["buğday"]) == ("buğday",)
    assert avoided_ingredients_in_text("İNEK SÜTÜ içerir", ["inek sütü"]) == ("inek sütü",)


def test_avoided_ingredients_ignores_negated_and_embedded_forms():
    """'Glutensiz' gluten değildir; 'karabuğday' buğday değildir; 'koyun' un değildir."""
    from src.quality.food_constraints import avoided_ingredients_in_text

    assert avoided_ingredients_in_text("Glutensiz yulaf kasesi", ["gluten"]) == ()
    assert avoided_ingredients_in_text("Yumurtasız kek", ["yumurta"]) == ()
    assert avoided_ingredients_in_text("Karabuğday lapası", ["buğday"]) == ()
    assert avoided_ingredients_in_text("Zeytin koyun", ["un"]) == ()


def test_negated_form_does_not_hide_a_real_mention_elsewhere():
    """Aynı metinde gerçek bir kullanım varsa olumsuz biçim onu gizlemez."""
    from src.quality.food_constraints import avoided_ingredients_in_text

    assert avoided_ingredients_in_text("Glutensiz tost ama buğday unu ile", ["buğday"]) == ("buğday",)


def test_safe_breakfast_answer_keeps_options_for_gluten_and_dairy_allergy(monkeypatch):
    """Çölyak + süt + yumurta profilinde kahvaltı seçenekleri elenmemeli."""
    from src.chat_intents import _safe_breakfast_answer
    from src.profile_context import ResolvedProfileSnapshot

    snapshot = ResolvedProfileSnapshot(
        account_id="acc", target_id="t1", target_name="Test",
        target_scope="individual", target_key="kendim", source="test",
        profile_fingerprint="fp",
        diseases=("çölyak",),
        allergies=("yumurta", "inek sütü proteini"),
        medications=(),
        goals=(), ages=(), genders=(), medical_history=(), notes=(),
        family_member_id=None, profile_summary="",
    )
    answer = _safe_breakfast_answer(snapshot)

    assert "yulaf" in answer.casefold()
    assert "karabuğday" in answer.casefold()
    assert "bulunamadı" not in answer.casefold()


def test_hard_avoid_etiket_muafiyeti_profilin_eslestigi_gruptan_gelir():
    """İnceleme 2a YÜKSEK: öneksiz hard_avoid denetimi 'glutensiz ekmek'i yasak sayıyordu."""
    from types import SimpleNamespace
    from src.menu_agent import _yemek_denetimi

    def menu(alerjiler, hastaliklar, satir):
        snap = SimpleNamespace(allergies=tuple(alerjiler), diseases=tuple(hastaliklar), medications=())
        return not _yemek_denetimi([satir], snap)[0]

    assert menu([], ["Çölyak"], "Glutensiz ekmek ile sebze çorbası") is True
    assert menu([], ["Çölyak"], "Buğday ekmeği ile sebze çorbası") is False
    assert menu(["laktoz intoleransı"], [], "Laktozsuz süt ile yulaf") is True
    assert menu(["süt"], [], "Laktozsuz süt ile yulaf") is False  # süt proteini kalır
    assert menu(["süt", "laktoz intoleransı"], [], "Laktozsuz süt ile yulaf") is False  # kesişim korur

    from src.quality.food_constraints import resolve_food_constraints
    fc = resolve_food_constraints({"alerjiler": ["süt"], "hastaliklar": []})
    assert "laktozsuz" not in fc.etiket_onekleri("süt")
    assert "glutensiz" in resolve_food_constraints({"alerjiler": [], "hastaliklar": ["çölyak"]}).etiket_onekleri("ekmek")


def test_yagi_bilesigi_iyelik_eki_dusmus_bicimde_de_yakalanir():
    """İnceleme 2a tur 2 ORTA: laktoz intoleransında 'Tereyağlı pilav' geçiyordu."""
    from types import SimpleNamespace
    from src.menu_agent import _yemek_denetimi

    for alerji, satir in (("laktoz intoleransı", "Tereyağlı pilav"), ("süt", "Tereyağlı pilav"),
                          ("susam", "Susam yağlı salata")):
        snap = SimpleNamespace(allergies=(alerji,), diseases=(), medications=())
        assert _yemek_denetimi([satir], snap)[0]
    snap = SimpleNamespace(allergies=("süt",), diseases=(), medications=())
    assert _yemek_denetimi(["Zeytinyağlı fasulye"], snap)[0] == []
