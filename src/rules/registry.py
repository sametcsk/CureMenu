"""Load and validate versioned clinical rule registries."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any


RULE_DIR = Path(__file__).resolve().parent
MEDICATIONS_UNIFIED_PATH = RULE_DIR / "medications_unified.json"
SEVERITY_LEVELS = ("info", "caution", "avoid")
FOOD_CONSTRAINT_RULE_PATH = RULE_DIR / "food_constraints.json"
INGREDIENT_CATALOG_PATH = RULE_DIR / "ingredient_catalog.json"


class RuleRegistryError(RuntimeError):
    """Raised when a rule registry cannot be loaded or validated."""


def _as_str_list(value: Any, *, field_name: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise RuleRegistryError(f"{field_name} must be a list")
    result = []
    for item in value:
        if item is None:
            continue
        result.append(str(item).strip())
    return [item for item in result if item]


def parse_medications_unified(raw: Any) -> dict[str, Any]:
    """Tek ilaç-besin kural kaynağını doğrular (fail-closed: hata varsa açılış durur)."""
    if not isinstance(raw, dict) or raw.get("schema_version") != 1:
        raise RuleRegistryError("medications_unified: unsupported schema_version")
    levels = raw.get("severity_levels")
    if not isinstance(levels, list) or any(level not in SEVERITY_LEVELS for level in levels) or not levels:
        raise RuleRegistryError("medications_unified: unknown severity_levels")
    medications = raw.get("medications")
    if not isinstance(medications, list) or not medications:
        raise RuleRegistryError("medications_unified must contain medications")

    seen_ids: set[str] = set()
    seen_keys: set[str] = set()
    validated: list[dict[str, Any]] = []
    for index, item in enumerate(medications, start=1):
        if not isinstance(item, dict):
            raise RuleRegistryError(f"medication #{index} must be a mapping")
        med_id = str(item.get("id", "")).strip()
        if not med_id:
            raise RuleRegistryError(f"medication #{index} missing id")
        if med_id in seen_ids:
            raise RuleRegistryError(f"duplicate medication id: {med_id}")
        seen_ids.add(med_id)
        names = _as_str_list(item.get("names"), field_name=f"{med_id}.names")
        if not names:
            raise RuleRegistryError(f"{med_id}: names must not be empty")
        raw_interactions = item.get("interactions")
        if not isinstance(raw_interactions, list) or not raw_interactions:
            raise RuleRegistryError(f"{med_id}: interactions must not be empty")
        interactions = []
        for number, inter in enumerate(raw_interactions, start=1):
            if not isinstance(inter, dict):
                raise RuleRegistryError(f"{med_id}: interaction #{number} must be a mapping")
            severity = str(inter.get("severity", "")).strip()
            if severity not in levels:
                raise RuleRegistryError(f"{med_id}: unknown severity {severity!r}")
            ingredients = _as_str_list(inter.get("ingredients"), field_name=f"{med_id}.ingredients")
            message_key = str(inter.get("message_key", "")).strip()
            if not ingredients or not message_key:
                raise RuleRegistryError(f"{med_id}: interaction #{number} needs ingredients and message_key")
            if message_key in seen_keys:
                raise RuleRegistryError(f"duplicate message_key: {message_key}")
            seen_keys.add(message_key)
            interactions.append(
                {
                    "ingredients": ingredients,
                    "severity": severity,
                    "message_key": message_key,
                    "note": str(inter.get("note", "")).strip(),
                }
            )
        validated.append(
            {
                "id": med_id,
                "names": names,
                "class": str(item.get("class", "")).strip(),
                "interactions": interactions,
            }
        )
    return {
        "version": str(raw.get("version", "medication_rules:unknown")),
        "severity_levels": list(levels),
        "medications": validated,
    }


@lru_cache(maxsize=1)
def load_medications_unified() -> dict[str, Any]:
    """Tek ilaç-besin kural kaynağı; ad eşlemesi ve karar buradan okunur."""
    try:
        raw = json.loads(MEDICATIONS_UNIFIED_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuleRegistryError(f"medications_unified unreadable: {exc}") from exc
    return parse_medications_unified(raw)


def load_medication_food_registry() -> dict[str, Any]:
    """Profil ilaç-adı eşlemesi için ilaç görünümü (kaynak: medications_unified.json)."""
    unified = load_medications_unified()
    rules = [
        {
            "medication": med["id"],
            "aliases": list(med["names"]),
            "risk_terms": [term for inter in med["interactions"] for term in inter["ingredients"]],
            "warning": " ".join(inter["note"] for inter in med["interactions"]),
            "severity": max(
                (inter["severity"] for inter in med["interactions"]),
                key=SEVERITY_LEVELS.index,
                default="info",
            ),
        }
        for med in unified["medications"]
    ]
    return {"version": unified["version"], "description": "", "rules": rules}


def medication_food_registry_version() -> str:
    """Expose the active registry version for audit metadata."""
    return str(load_medication_food_registry().get("version", "unknown"))


@lru_cache(maxsize=1)
def load_food_constraint_registry() -> dict[str, Any]:
    """Return validated ingredient groups and profile constraint rules."""
    try:
        data = json.loads(FOOD_CONSTRAINT_RULE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuleRegistryError("food constraint registry could not be loaded") from exc

    groups = data.get("ingredient_groups")
    rules = data.get("profile_rules")
    if not isinstance(groups, dict) or not groups:
        raise RuleRegistryError("food constraint registry must contain ingredient_groups")
    if not isinstance(rules, list) or not rules:
        raise RuleRegistryError("food constraint registry must contain profile_rules")

    validated_groups: dict[str, dict[str, list[str]]] = {}
    for group_name, raw_group in groups.items():
        if not isinstance(raw_group, dict):
            raise RuleRegistryError(f"Ingredient group {group_name} must be a mapping")
        aliases = _as_str_list(raw_group.get("aliases"), field_name=f"{group_name}.aliases")
        if not aliases:
            raise RuleRegistryError(f"Ingredient group {group_name} must contain aliases")
        # Görev 41: uzman onayı terim bazında tutulan grupta onay kaydı olmayan terim yüklemeyi durdurur
        # (kapsam dışı ek önce sorulur; sessizce onaylı sayılmaz).
        onaylar = raw_group.get("terim_onaylari")
        if onaylar is not None and (
            not isinstance(onaylar, dict) or any(not str(onaylar.get(a) or "").strip() for a in aliases)
        ):
            raise RuleRegistryError(f"Ingredient group {group_name} has terms without terim_onaylari")
        validated_groups[str(group_name)] = {
            "aliases": aliases,
            "allowed_prefixes": _as_str_list(
                raw_group.get("allowed_prefixes"),
                field_name=f"{group_name}.allowed_prefixes",
            ),
            # Belirsiz yemek adı (ör. "kebap" marinesi): yasak değil, menüde en iyi "teyit" (G4a-ek).
            "teyit_aliases": _as_str_list(
                raw_group.get("teyit_aliases"),
                field_name=f"{group_name}.teyit_aliases",
            ),
            # Tür belirtmeyen yalın terim ("fıstık"): block kuralında yasak sayılır (Görev 26-5).
            "tur_belirsiz_aliases": _as_str_list(
                raw_group.get("tur_belirsiz_aliases"),
                field_name=f"{group_name}.tur_belirsiz_aliases",
            ),
        }

    validated_rules: list[dict[str, Any]] = []
    allowed_catalog_fields = {
        "tags",
        "allergens",
        "gluten_status",
        "milk_product",
        "purine_level",
        "vitamin_k_level",
        "ckd_caution_tags",
    }
    for index, raw_rule in enumerate(rules, start=1):
        if not isinstance(raw_rule, dict):
            raise RuleRegistryError(f"Food constraint rule #{index} must be a mapping")
        rule_id = str(raw_rule.get("rule_id", "")).strip()
        profile_field = str(raw_rule.get("profile_field", "")).strip()
        outcome = str(raw_rule.get("outcome", "")).strip()
        message = str(raw_rule.get("message", "")).strip()
        ingredient_group = raw_rule.get("ingredient_group")
        profile_aliases = _as_str_list(
            raw_rule.get("profile_aliases"),
            field_name=f"{rule_id or index}.profile_aliases",
        )
        if not rule_id or not message or not profile_aliases:
            raise RuleRegistryError(f"Food constraint rule #{index} is incomplete")
        if profile_field not in {"alerjiler", "hastaliklar"}:
            raise RuleRegistryError(f"Food constraint rule {rule_id} has invalid profile_field")
        if outcome not in {"block", "caution", "unknown"}:  # unknown = "Emin değilim" (Görev 41, M6)
            raise RuleRegistryError(f"Food constraint rule {rule_id} has invalid outcome")
        if ingredient_group is not None and ingredient_group not in validated_groups:
            raise RuleRegistryError(f"Food constraint rule {rule_id} references an unknown group")
        always_review = bool(raw_rule.get("always_review", False))
        if ingredient_group is None and not always_review:
            raise RuleRegistryError(f"Food constraint rule {rule_id} has no trigger")
        raw_conditions = raw_rule.get("catalog_conditions", [])
        if not isinstance(raw_conditions, list):
            raise RuleRegistryError(f"Food constraint rule {rule_id} has invalid catalog_conditions")
        catalog_conditions: list[dict[str, Any]] = []
        for condition in raw_conditions:
            if not isinstance(condition, dict):
                raise RuleRegistryError(f"Food constraint rule {rule_id} has invalid catalog condition")
            field = str(condition.get("field", "")).strip()
            operator = str(condition.get("operator", "")).strip()
            value = condition.get("value")
            if field not in allowed_catalog_fields or operator not in {"contains", "equals"}:
                raise RuleRegistryError(f"Food constraint rule {rule_id} has unsupported catalog condition")
            catalog_conditions.append(
                {"field": field, "operator": operator, "value": value}
            )
        # Kural başka bir profil alanındaki yazımları da okuyabilir (ör. alerji alanına
        # yazılan "gluten" -> çölyak kuralı); o alandan gelen eşleşme kendi mesajını taşır.
        raw_cross = raw_rule.get("cross_field_aliases") or {}
        if not isinstance(raw_cross, dict):
            raise RuleRegistryError(f"Food constraint rule {rule_id} has invalid cross_field_aliases")
        cross_field_aliases: dict[str, list[str]] = {}
        for cross_field, raw_aliases in raw_cross.items():
            if cross_field not in {"alerjiler", "hastaliklar"} - {profile_field}:
                raise RuleRegistryError(f"Food constraint rule {rule_id} has invalid cross field")
            cross_aliases = _as_str_list(raw_aliases, field_name=f"{rule_id}.cross_field_aliases")
            if not cross_aliases:
                raise RuleRegistryError(f"Food constraint rule {rule_id} has empty cross_field_aliases")
            cross_field_aliases[cross_field] = cross_aliases
        cross_field_message = str(raw_rule.get("cross_field_message", "")).strip()
        if cross_field_aliases and not cross_field_message:
            raise RuleRegistryError(f"Food constraint rule {rule_id} needs cross_field_message")
        # Görev 72 K4: kısıtın türü açık veri alanı (kart metni buradan; seviye değişmez). Yoksa eski metin.
        kisit_turu = raw_rule.get("kisit_turu")
        if kisit_turu is not None and kisit_turu not in {"alerji", "intolerans", "hastalik"}:
            raise RuleRegistryError(f"Food constraint rule {rule_id} has invalid kisit_turu")

        validated_rules.append(
            {
                "rule_id": rule_id,
                "profile_field": profile_field,
                "profile_aliases": profile_aliases,
                "ingredient_group": ingredient_group,
                "outcome": outcome,
                "always_review": always_review,
                "catalog_conditions": catalog_conditions,
                "message": message,
                # Görev 44: alerji kuralının mesajı normalde kullanıcıya gitmez (iç etiket "Kesin İhlal");
                # uzman metni olan Dikkat kuralları bunu açıkça işaretler.
                "kullanici_mesaji": bool(raw_rule.get("kullanici_mesaji", False)),
                "cross_field_aliases": cross_field_aliases,
                "cross_field_message": cross_field_message,
                "kisit_turu": kisit_turu,
            }
        )

    return {
        "version": str(data.get("version", "food_constraints:unknown")),
        "ingredient_groups": validated_groups,
        "profile_rules": validated_rules,
        "condition_aliases": data.get("condition_aliases", {}),
        "bilesik_aliaslar": _bilesik_aliaslar(data.get("bilesik_aliaslar")),
        "unknown_ingredient_message": str(
            data.get(
                "unknown_ingredient_message",
                "İçeriği katalogda doğrulanamayan bir malzeme bulundu: {ingredient}.",
            )
        ),
    }


@lru_cache(maxsize=1)
def load_ingredient_catalog() -> dict[str, Any]:
    """Return the validated, intentionally small ingredient catalog."""
    try:
        data = json.loads(INGREDIENT_CATALOG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuleRegistryError("ingredient catalog could not be loaded") from exc

    ingredients = data.get("ingredients")
    if not isinstance(ingredients, list) or not ingredients:
        raise RuleRegistryError("ingredient catalog must contain ingredients")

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
    allowed_gluten = {"contains", "free", "unknown"}
    allowed_levels = {"low", "moderate", "high", "unknown"}
    validated: list[dict[str, Any]] = []
    canonical_names: set[str] = set()
    for index, ingredient in enumerate(ingredients, start=1):
        if not isinstance(ingredient, dict):
            raise RuleRegistryError(f"Ingredient #{index} must be a mapping")
        missing = required_fields.difference(ingredient)
        if missing:
            raise RuleRegistryError(f"Ingredient #{index} missing fields: {sorted(missing)}")
        canonical_name = str(ingredient["canonical_name"]).strip()
        if not canonical_name or canonical_name in canonical_names:
            raise RuleRegistryError(f"Ingredient #{index} has an invalid canonical_name")
        canonical_names.add(canonical_name)
        gluten_status = str(ingredient["gluten_status"]).strip()
        purine_level = str(ingredient["purine_level"]).strip()
        vitamin_k_level = str(ingredient["vitamin_k_level"]).strip()
        if gluten_status not in allowed_gluten:
            raise RuleRegistryError(f"Ingredient {canonical_name} has invalid gluten_status")
        if purine_level not in allowed_levels or vitamin_k_level not in allowed_levels:
            raise RuleRegistryError(f"Ingredient {canonical_name} has invalid level data")
        if not isinstance(ingredient["milk_product"], bool):
            raise RuleRegistryError(f"Ingredient {canonical_name} has invalid milk_product")

        validated.append(
            {
                "canonical_name": canonical_name,
                "aliases": _as_str_list(
                    ingredient["aliases"], field_name=f"{canonical_name}.aliases"
                ),
                "tags": _as_str_list(
                    ingredient["tags"], field_name=f"{canonical_name}.tags"
                ),
                "allergens": _as_str_list(
                    ingredient["allergens"], field_name=f"{canonical_name}.allergens"
                ),
                "gluten_status": gluten_status,
                "milk_product": ingredient["milk_product"],
                "purine_level": purine_level,
                "vitamin_k_level": vitamin_k_level,
                "ckd_caution_tags": _as_str_list(
                    ingredient["ckd_caution_tags"],
                    field_name=f"{canonical_name}.ckd_caution_tags",
                ),
            }
        )

    return {
        "version": str(data.get("version", "ingredient_catalog:unknown")),
        "ingredients": validated,
    }


def _bilesik_aliaslar(ham: Any) -> dict[str, list[str]]:
    """Kök terim -> bileşik alias'lar (Görev 26-5c): kök terim hangi seviyede eşleşirse eşleşsin bileşikleri de eşleşir."""
    if ham is None:
        return {}
    if not isinstance(ham, dict):
        raise RuleRegistryError("bilesik_aliaslar must be an object")
    return {str(kok).strip(): _as_str_list(liste, field_name=f"bilesik_aliaslar.{kok}") for kok, liste in ham.items()}


def get_condition_aliases(condition_name: str) -> list[str]:
    """Return all known aliases for a condition from food_constraints.json."""
    registry = load_food_constraint_registry()
    aliases: list[str] = []
    target = condition_name.casefold().strip()

    # 1. Check condition_aliases mapping
    condition_dict = registry.get("condition_aliases", {})
    if target in condition_dict:
        aliases.extend(condition_dict[target])
    else:
        for key, val in condition_dict.items():
            if target == key.casefold() or target in key.casefold() or any(target == str(v).casefold() for v in val):
                aliases.extend(val)

    # 2. Check profile_rules in food_constraints.json
    for rule in registry.get("profile_rules", []):
        rule_id = rule.get("rule_id", "").casefold()
        rule_aliases = rule.get("profile_aliases", [])
        if target in rule_id or any(target in alias.casefold() for alias in rule_aliases):
            aliases.extend(rule_aliases)

    if not aliases:
        aliases.append(condition_name)
    return list(dict.fromkeys(aliases))


def get_medication_aliases(medication_name: str) -> list[str]:
    """Return all known aliases for a medication from medications_unified.json."""
    registry = load_medication_food_registry()
    aliases: list[str] = []
    target = medication_name.casefold().strip()
    for rule in registry.get("rules", []):
        med = str(rule.get("medication", "")).casefold()
        med_aliases = rule.get("aliases", [])
        if target == med or target in med or any(target in alias.casefold() for alias in med_aliases):
            aliases.append(str(rule.get("medication", "")))
            aliases.extend(med_aliases)
    if not aliases:
        aliases.append(medication_name)
    return list(dict.fromkeys(aliases))


def profile_matches_condition(diseases: list[str] | tuple[str, ...], condition_name: str) -> bool:
    """Check if any disease in profile matches condition aliases."""
    if not diseases:
        return False
    aliases = get_condition_aliases(condition_name)
    from src.quality.rule_engine import _contains_profile_alias
    return any(_contains_profile_alias(disease, aliases) for disease in diseases)


def profile_matches_medication(medications: list[str] | tuple[str, ...], medication_name: str) -> bool:
    """Check if any medication in profile matches medication aliases."""
    if not medications:
        return False
    aliases = get_medication_aliases(medication_name)
    from src.quality.rule_engine import _contains_profile_alias
    return any(_contains_profile_alias(med, aliases) for med in medications)



INTOLERANCE_OPTIONS_PATH = RULE_DIR / "intolerance_options.json"
INTOLERANCE_LEVELS = ("dikkat", "kacin")
INTOLERANCE_OUTSIDE_LIST = ("kisit_yok", "emin_degilim")


def parse_intolerance_options(raw: Any, groups: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Intolerans seçim listesini doğrular (fail-closed): boş eşleme, tekrar eden id, bilinmeyen grup -> hata."""
    if not isinstance(raw, dict) or raw.get("schema_version") != 1:
        raise RuleRegistryError("intolerance_options: unsupported schema_version")
    options = raw.get("options")
    if not isinstance(options, list) or not options:
        raise RuleRegistryError("intolerance_options must contain options")
    result: dict[str, dict[str, Any]] = {}
    for index, option in enumerate(options):
        if not isinstance(option, dict):
            raise RuleRegistryError(f"intolerance option #{index} must be a mapping")
        option_id = str(option.get("id") or "").strip()
        label = str(option.get("etiket") or "").strip()
        if not option_id or not label:
            raise RuleRegistryError(f"intolerance option #{index} needs id and etiket")
        if option_id in result:
            raise RuleRegistryError(f"duplicate intolerance option id: {option_id}")
        mapped = _as_str_list(option.get("ingredient_groups"), field_name=f"{option_id}.ingredient_groups")
        if not mapped:
            raise RuleRegistryError(f"{option_id}: ingredient_groups must not be empty")
        unknown = [group for group in mapped if group not in groups]
        if unknown:
            raise RuleRegistryError(f"{option_id}: unknown ingredient group {unknown[0]}")
        # Görev 44: seviye seçenekte tutulur (kalıtsal ve emilim tipi fruktoz aynı listeyi paylaşır, sonuçları farklıdır).
        # Varsayılanlar eski davranışı korur: Dikkat, listede olmayan besin için kısıt yok, tür sorusu yok.
        level = str(option.get("seviye") or "dikkat").strip()
        outside = str(option.get("liste_disi") or "kisit_yok").strip()
        ask_type = option.get("tur_sorulmali", False)
        if level not in INTOLERANCE_LEVELS:
            raise RuleRegistryError(f"{option_id}: invalid seviye {level!r}")
        if outside not in INTOLERANCE_OUTSIDE_LIST:
            raise RuleRegistryError(f"{option_id}: invalid liste_disi {outside!r}")
        if not isinstance(ask_type, bool):
            raise RuleRegistryError(f"{option_id}: tur_sorulmali must be a boolean")
        approver = str(option.get("onaylayan") or "").strip()
        # Varsayılandan sıkı/farklı davranış kanıtsız yüklenmez (değişmez 4: deterministik kanıt).
        if (level != "dikkat" or outside != "kisit_yok" or ask_type) and not approver:
            raise RuleRegistryError(f"{option_id}: non-default behaviour needs onaylayan")
        result[option_id] = {
            "id": option_id,
            "etiket": label,
            "ingredient_groups": mapped,
            "aciklama": str(option.get("aciklama") or "").strip(),
            "seviye": level,
            "liste_disi": outside,
            "uyari": str(option.get("uyari") or "").strip(),
            "tur_sorulmali": ask_type,
            "onaylayan": approver,
        }
    return result


@lru_cache(maxsize=1)
def load_intolerance_options() -> dict[str, dict[str, Any]]:
    """id -> seçenek. Dosya okunamaz ya da şema bozuksa açılışta/ilk kullanımda hata verir."""
    try:
        raw = json.loads(INTOLERANCE_OPTIONS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuleRegistryError(f"intolerance options unreadable: {exc}") from exc
    return parse_intolerance_options(raw, load_food_constraint_registry()["ingredient_groups"])


def resolve_intolerances(values) -> tuple[list[dict[str, Any]], list[str]]:
    """Profil intolerans değerleri -> (seçenekler, çözülemeyenler). Tek çözüm noktası: tüm karar yolları buradan geçer."""
    options = load_intolerance_options()
    resolved: list[dict[str, Any]] = []
    unresolved: list[str] = []
    for value in values or []:
        text = str(value).strip()
        if not text:
            continue
        option = options.get(text)
        if option is None:
            unresolved.append(text)
        elif option not in resolved:
            resolved.append(option)
    return resolved, unresolved
