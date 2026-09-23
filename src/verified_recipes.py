"""
Verified-recipe filtering.

Reads expert-approved recipes from the database and lets only those through that
survive the existing deterministic food-constraint layer. This module introduces
no new banning mechanism -- it is a *reader* of `RuleEngine` / the ingredient
catalog. A recipe is never trusted because it is marked "verified"; being
verified only means a human approved it, not that it fits *this* profile.
"""

import json

from src.database import dogrulanmis_tarifleri_getir, uzman_kurallari_getir
from src.grocery.profile import grocery_profile_facts
from src.logger import get_logger
from src.quality.rule_engine import RuleEngine, _contains_profile_alias

logger = get_logger(__name__)


def _malzeme_listesi(malzemeler_json: str) -> list[str]:
    """Normalise the stored ingredient JSON into a flat list of ingredient names."""
    try:
        items = json.loads(malzemeler_json or "[]")
    except (TypeError, ValueError):
        return []
    if not isinstance(items, list):
        return []
    names: list[str] = []
    for item in items:
        # Recipes may store plain names or {"ad"/"name": ..., "miktar": ...} entries.
        name = item.get("ad") or item.get("name") or "" if isinstance(item, dict) else item
        text = str(name or "").strip()
        if text:
            names.append(text)
    return names


def _uzman_uyarilari(diseases: list[str], allergies: list[str], conn=None) -> list[str]:
    """Expert rules matching this profile, returned as warnings -- never as bans.

    During the transition the single authority over what is *forbidden* stays
    `src/rules/food_constraints.json`. Expert rules add clinical context on top of
    it; promoting them to blocks would create a second, divergent safety gate.
    """
    warnings: list[str] = []
    for rule in uzman_kurallari_getir(conn=conn):
        try:
            aliases = json.loads(rule.get("tetikleyici_aliases_json") or "[]")
        except (TypeError, ValueError):
            aliases = []
        if not isinstance(aliases, list) or not aliases:
            continue
        values = allergies if rule.get("tetikleyici_alan") == "alerjiler" else diseases
        if any(_contains_profile_alias(str(value), [str(a) for a in aliases]) for value in values):
            message = str(rule.get("mesaj") or "").strip()
            if message:
                warnings.append(message)
    return list(dict.fromkeys(warnings))


def suz_tarifleri(snapshot, *, kategori: str = "", limit: int = 8, conn=None) -> list[dict]:
    """Return verified recipes that pass the deterministic food-constraint layer."""
    facts = grocery_profile_facts(snapshot)
    profile = {"alerjiler": facts.allergies, "hastaliklar": facts.diseases}
    engine = RuleEngine()
    uyarilar = _uzman_uyarilari(facts.diseases, facts.allergies, conn=conn)

    uygun: list[dict] = []
    for recipe in dogrulanmis_tarifleri_getir(kategori or None, conn=conn):
        malzemeler = _malzeme_listesi(recipe.get("malzemeler_json"))
        if not malzemeler:
            continue  # no ingredient contract -> nothing to verify against -> not offered
        result = engine.check_rules(profile, "", malzemeler, structured_ingredients=True)
        if result.get("found_risks"):
            continue  # conflicts with a registered allergy or restriction
        uygun.append({
            "recipe_id": recipe["recipe_id"],
            "ad": recipe["ad"],
            "kategori": recipe["kategori"],
            "malzemeler": malzemeler,
            "porsiyon": recipe["porsiyon"],
            "kalori": recipe["kalori"],
            "protein_g": recipe["protein_g"],
            "karbonhidrat_g": recipe["karbonhidrat_g"],
            "yag_g": recipe["yag_g"],
            "besin_kaynagi": recipe.get("besin_kaynagi"),
            "uyarilar": [*uyarilar, *(result.get("found_warnings") or [])],
        })
        if len(uygun) >= limit:
            break
    return uygun
