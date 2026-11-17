"""Tests verifying the total elimination of static clinical hardcodes.

Verifies:
1. P1: `src/grocery/health.py` contains zero static FOOD_GROUPS dictionaries and routes
   all health assessments directly through RuleEngine and safety checkers.
2. P2: `src/curebot_intent.py` has no coarse nut/allergen regex stripping.
3. P3: `src/rules/registry.py` provides central, registry-driven synonym resolution
   for conditions and medications, used by presentation and chat intents.
"""

import inspect

import pytest

from src.chat_intents import _profile_bullets
from src.grocery.health import assess_item_health
import src.grocery.health as grocery_health
from src.presentation import _profile_context
from src.profile_context import ResolvedProfileSnapshot
from src.rules.registry import (
    get_condition_aliases,
    get_medication_aliases,
    profile_matches_condition,
    profile_matches_medication,
)


# --- 1. P1: src/grocery/health.py is 100% Data-Driven ----------------------

def test_grocery_health_has_no_static_food_groups():
    """Ensure static dictionary tables were eliminated from grocery health module."""
    assert not hasattr(grocery_health, "FOOD_GROUPS")
    source = inspect.getsource(grocery_health)
    assert "FOOD_GROUPS" not in source
    assert "_item_matches_group" not in source


def test_grocery_health_allergy_block():
    """Allergy violations block items with deterministic reason."""
    result = assess_item_health(
        "Tam Yağlı İnek Sütü",
        allergies=["inek sütü"],
        diseases=[],
    )
    assert result.status == "avoid"
    # Görev 64: neden kullanıcı metni (iç etiket yok); "alerjen" + malzeme adı.
    assert "Kesin İhlal" not in result.reason
    assert "alerjen" in result.reason.casefold() and "inek sütü" in result.reason.casefold()


def test_grocery_health_celiac_gluten_block():
    """Celiac disease blocks gluten-containing foods via RuleEngine."""
    result = assess_item_health(
        "Buğday Ekmeği",
        allergies=[],
        diseases=["çölyak"],
    )
    assert result.status == "avoid"
    assert "gluten" in result.reason.lower() or "çölyak" in result.reason.lower()


def test_grocery_health_lactose_block():
    """Lactose intolerance blocks dairy products via RuleEngine."""
    result = assess_item_health(
        "Yoğurt",
        allergies=["laktoz"],
        diseases=[],
    )
    assert result.status == "avoid"
    assert "Laktoz" in result.reason or "laktoz" in result.reason.lower()


def test_grocery_health_medication_interaction():
    """Medication interactions produce caution or avoid assessments."""
    result = assess_item_health(
        "Greyfurt Suyu",
        allergies=[],
        diseases=[],
        medications=["Atorvastatin"],
    )
    assert result.status in {"avoid", "caution"}
    assert "İlaç-besin riski" in result.reason


def test_grocery_health_safe_item():
    """Items compatible with user profile are marked safe (katalogda içeriği bilinen ürün)."""
    result = assess_item_health(
        "Elma",
        allergies=["fıstık"],
        diseases=["diyabet"],
    )
    assert result.status == "safe"


def test_grocery_health_icerigi_bilinmeyen_urun_alerjide_unknown():
    """Görev 50 (D-001): katalogda olmayan ürün fıstık alerjisinde "safe" değil "unknown" — bilinçli fazla temkin
    (kurucu kararı, 2026-11-11). Görev 74 A1 (kurucu kararı 17 Kas 2026): zeytinyağı H12 onaylı tek bileşen → safe;
    "unknown" örneği onaysız bir ürünle (sumak) korunur."""
    result = assess_item_health("Sumak", allergies=["fıstık"], diseases=["diyabet"])
    assert result.status == "unknown"
    assert assess_item_health("Zeytinyağı", allergies=["fıstık"], diseases=["diyabet"]).status == "safe"


def test_grocery_health_empty_profile():
    """Empty profile returns unknown status without unsafe assumptions."""
    result = assess_item_health(
        "Elma",
        allergies=[],
        diseases=[],
        medications=[],
    )
    assert result.status == "unknown"


# --- 2. P2: src/curebot_intent.py coarse regex removed ---------------------

def test_curebot_intent_no_coarse_nut_regex():
    """Ensure broad regex stripping nuts on any allergy was removed."""
    import src.curebot_intent as curebot_intent

    source = inspect.getsource(curebot_intent)
    assert "badem sütü|ceviz|fıstık|kuruyemiş" not in source


# --- 3. P3: Registry synonym resolution ------------------------------------

def test_condition_aliases_from_registry():
    """Condition aliases are loaded dynamically from food_constraints.json."""
    celiac_aliases = get_condition_aliases("celiac")
    assert "çölyak" in celiac_aliases
    assert "gluten" in celiac_aliases

    kidney_aliases = get_condition_aliases("kidney")
    assert any("böbrek" in alias for alias in kidney_aliases)
    assert "ckd" in kidney_aliases


def test_medication_aliases_from_registry():
    """Medication aliases are loaded dynamically from medications_unified.json."""
    levo_aliases = get_medication_aliases("levothyroxine")
    assert any("levotiroksin" in alias.lower() for alias in levo_aliases)
    assert any("euthyrox" in alias.lower() for alias in levo_aliases)

    warfarin_aliases = get_medication_aliases("warfarin")
    assert any("coumadin" in alias.lower() for alias in warfarin_aliases)


def test_profile_matches_condition_turkish_and_accents():
    """Condition matching handles Turkish characters and different variants."""
    assert profile_matches_condition(["Çölyak Hastalığı"], "celiac")
    assert profile_matches_condition(["Tip 2 Diyabet"], "diabetes")
    assert profile_matches_condition(["Kronik Böbrek Yetmezliği"], "kidney")
    assert not profile_matches_condition(["Hipertansiyon"], "celiac")


def test_profile_matches_medication_variants():
    """Medication matching handles brand names and generic names."""
    assert profile_matches_medication(["Euthyrox 50mcg"], "levothyroxine")
    assert profile_matches_medication(["Coumadin 5mg"], "warfarin")
    assert not profile_matches_medication(["Parol"], "warfarin")


def test_presentation_profile_context_uses_registry():
    """_profile_context correctly resolves condition and medication flags."""
    profile = {
        "hastaliklar": ["Çölyak", "Diyabet"],
        "ilaclar": ["Euthyrox"],
        "alerjiler": ["Fıstık"],
    }
    ctx = _profile_context(profile)
    assert ctx["celiac"] is True
    assert ctx["diabetes"] is True
    assert ctx["levothyroxine"] is True
    assert ctx["warfarin"] is False
    assert ctx["kidney"] is False
    assert ctx["allergies"] is True


def test_chat_intents_profile_bullets_uses_registry():
    """_profile_bullets renders correct bullet points via registry matching."""
    snapshot = ResolvedProfileSnapshot(
        account_id="acc_hardcode",
        target_id="kendim",
        target_name="Ahmet",
        target_scope="individual",
        target_key="kendim",
        source="test",
        profile_fingerprint="fp",
        diseases=("Çölyak", "İrritabl Bağırsak Sendromu"),
        allergies=("Süt",),
        medications=("Coumadin",),
        goals=(),
        ages=(),
        genders=(),
        medical_history=(),
        notes=(),
        family_member_id=None,
        profile_summary="",
    )
    bullets = _profile_bullets(snapshot)
    bullet_text = " ".join(bullets)
    assert "Çölyak" in bullet_text
    assert "IBS" in bullet_text
    assert "Warfarin" in bullet_text
    assert "Süt" in bullet_text
