"""Central, deterministic food-constraint resolution.

The single place that turns raw profile health data into structured food
constraints for every generative/analysis feature. It enforces the core
invariants:

- A raw disease/condition name (e.g. "Diyabet", "Hipertansiyon", "Laktoz
  intoleransı") is NEVER, by itself, a forbidden ingredient. It is a health label
  / personalization context.
- An allergy/intolerance string yields hard-avoid terms ONLY when the deterministic
  registry (a matched block rule's ingredient group) or the ingredient catalog
  resolves it; the terms are theirs, never the user's raw text.
- A value that resolves to nothing is NOT invented into a forbidden food; it is
  carried as an unresolved profile item.
- Every resolved constraint keeps provenance (rule id / ingredient group /
  source), so "why was X avoided?" stays traceable — without logging raw health
  text to telemetry.

No new clinical mapping is invented here: block/caution terms come only from the
existing food-constraint registry and ingredient catalog.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from src.quality.ingredient_catalog import IngredientCatalog
from src.quality.rule_engine import _contains_profile_alias, cozumle_profil, gecerli_onekler
from src.rules.registry import load_food_constraint_registry


@dataclass(frozen=True)
class ResolvedFoodConstraints:
    profile_health_labels: tuple[str, ...] = ()      # raw condition names (NOT foods)
    hard_avoid_ingredients: tuple[str, ...] = ()      # registry/catalog-verified foods to avoid
    caution_ingredients: tuple[str, ...] = ()         # verified foods needing caution
    dietary_preferences: tuple[str, ...] = ()
    medication_food_constraints: tuple[str, ...] = ()
    health_considerations: tuple[str, ...] = ()       # condition labels that matched a rule (context)
    unresolved_profile_items: tuple[str, ...] = ()    # free-text that resolved to no food
    evidence: tuple[dict[str, Any], ...] = ()
    # Belirsiz yemek adları (block kuralının grubundan, G4a-ek): yasak değil; menüde en iyi "teyit".
    teyit_ingredients: tuple[str, ...] = ()

    def etiket_onekleri(self, terim: str) -> tuple[str, ...]:
        """Yasak terimi muaf tutan ürün etiketleri ("glutensiz ekmek"): profilin EŞLEŞTİĞİ grupların
        allowed_prefixes kesişimi. "süt" süt alerjisi + laktoz grubunda ortaksa "laktozsuz" düşer;
        katalogdan gelen terim hiç muaf olmaz."""
        gruplar = load_food_constraint_registry()["ingredient_groups"]
        anahtar = str(terim or "").casefold()
        kume: set[str] | None = None
        for e in self.evidence:
            if e.get("source_type") == "ingredient_catalog" and str(e.get("term", "")).casefold() == anahtar:
                return ()
            grup = gruplar.get(e.get("ingredient_group") or "")
            if grup and anahtar in {str(t).casefold() for t in e.get("terms") or ()}:
                onekler = set(grup.get("allowed_prefixes") or ())
                kume = onekler if kume is None else kume & onekler
        return gecerli_onekler(terim, sorted(kume or ()))

    def as_repair_feedback(self, safety: dict | None = None) -> dict[str, Any]:
        """Structured repair instruction for a generator — food terms only, no
        clinical inference asked of the model."""
        safety = safety or {}
        return {
            "hard_avoid_ingredients": list(self.hard_avoid_ingredients),
            "caution_ingredients": list(self.caution_ingredients),
            "blocked_ingredients": list(safety.get("reasons") or []),
            "safety_findings": list(safety.get("findings") or []),
        }


def _clean(values: list) -> list[str]:
    return [str(v).strip() for v in (values or []) if str(v or "").strip()]


# "İ".lower() is "i" followed by a combining dot, which then fails to equal a
# catalog term spelled "inek sütü". Fold the two Turkish I letters by hand first.
_TR_LOWER_MAP = str.maketrans({"İ": "i", "I": "ı"})

# Turkish "-siz/-sız/-suz/-süz" means "without": "glutensiz" is a gluten-free
# food, the exact opposite of a gluten hit.
_PRIVATIVE_SUFFIX = r"s[ıiuü]z"


def tr_lower(text: object) -> str:
    return str(text or "").translate(_TR_LOWER_MAP).lower()


_YUMUSAMA_TR = {"k": "ğ", "p": "b", "t": "d", "ç": "c"}
_UNLU_TR = re.compile(r"[aeıioöuü]")


@lru_cache(maxsize=1024)
def _avoid_pattern(term: str) -> re.Pattern[str]:
    # The term has to start a word, so "buğday" does not fire on "karabuğday"
    # (buckwheat — a different food) and "un" does not fire on "koyun". The
    # lookbehind rejects only a preceding *letter*: a digit or punctuation still
    # opens a word ("3yumurta" stays a hit). Suffixes remain open because
    # Turkish is agglutinative — "sütlü", "yumurtalı" and "buğdaylı" all carry
    # the ingredient. Consonant softening ("ekmek" -> "ekmeği") follows the catalog
    # rule: only when the last word has two+ vowels, so "süt" never becomes "suda".
    kok = re.escape(term)
    son_kelime = term.rsplit(" ", 1)[-1]
    if son_kelime[-1:] in _YUMUSAMA_TR and len(_UNLU_TR.findall(son_kelime)) >= 2:
        kok = rf"(?:{kok}|{re.escape(term[:-1] + _YUMUSAMA_TR[son_kelime[-1]])}(?=[aeıioöuü]))"
    return re.compile(rf"(?<![^\W\d_]){kok}(?!{_PRIVATIVE_SUFFIX})")


def avoided_ingredients_in_text(text: object, avoid_terms, etiket_onekleri=None) -> tuple[str, ...]:
    """Which hard-avoid ingredients a piece of text actually names.

    Deliberately narrower than a raw `avoid in text` scan, which reads
    "Glutensiz yulaf" as containing gluten and "Karabuğday" as containing
    buğday — dropping safe food for *naming what it excludes*, the same
    inversion invariants #1/#2 forbid. It never matches less than the catalog
    term itself: only a leading letter or a privative suffix suppresses a hit.

    `etiket_onekleri(terim)` (ör. `ResolvedFoodConstraints.etiket_onekleri`) verilirse, terimden hemen
    önceki kelime profilin eşleştiği grubun ürün etiketiyse ("glutensiz yulaf") eşleşme sayılmaz.
    """
    haystack = tr_lower(text)
    if not haystack:
        return ()
    hits: list[str] = []
    for term in avoid_terms or ():
        needle = tr_lower(term).strip()
        if not needle:
            continue
        onekler = {tr_lower(o) for o in (etiket_onekleri(term) if etiket_onekleri else ())}
        for eslesme in _avoid_pattern(needle).finditer(haystack):
            onceki = haystack[:eslesme.start()].split()
            if not (onceki and onceki[-1] in onekler):
                hits.append(needle)
                break
    return tuple(dict.fromkeys(hits))


def text_avoids_ingredients(text: object, avoid_terms, etiket_onekleri=None) -> bool:
    """True when the text names none of the hard-avoid ingredients."""
    return not avoided_ingredients_in_text(text, avoid_terms, etiket_onekleri)


_MALZEME_YER_TUTUCU = {"bilinmiyor", "bilinmeyen", "belirsiz", "belirtilmemiş", "yok", "n a", "na", "unknown", "icerik bilinmiyor", "içerik bilinmiyor", "içerik belirtilmemiş"}


def alerji_icerik_belirsiz(alerjiler, malzemeler) -> bool:
    """Alerji VARSA ve malzeme bilinmiyorsa/boşsa True (fail-closed; çağıran "Kaçın" der)."""
    bilinen = []
    for m in _clean(malzemeler):
        kelime = re.sub(r"[^\w]+", " ", tr_lower(m)).strip()
        if kelime and not kelime.isdigit() and kelime not in _MALZEME_YER_TUTUCU:
            bilinen.append(m)
    return bool(_clean(alerjiler)) and not bilinen


def resolve_food_constraints(profile: dict[str, Any]) -> ResolvedFoodConstraints:
    """PROFILE DATA -> STRUCTURED FOOD CONSTRAINTS (deterministic)."""
    diseases = _clean(profile.get("hastaliklar"))
    allergies = _clean(profile.get("alerjiler"))
    medications = _clean(profile.get("ilaclar"))
    preferences = _clean(profile.get("dietary_preferences") or profile.get("tercihler"))

    registry = load_food_constraint_registry()
    groups = registry["ingredient_groups"]
    catalog = IngredientCatalog()

    hard_avoid: list[str] = []
    caution: list[str] = []
    teyit: list[str] = []
    considerations: list[str] = []
    evidence: list[dict[str, Any]] = []
    cozum = cozumle_profil({"alerjiler": allergies, "hastaliklar": diseases}, registry=registry, catalog=catalog)

    for eslesme in cozum.kurallar:
        rule = eslesme.kural
        group = groups.get(rule.get("ingredient_group")) if rule.get("ingredient_group") else None
        terms = _clean(group.get("aliases")) if group else []
        outcome = rule.get("outcome")
        target = hard_avoid if outcome == "block" else caution
        target.extend(terms)
        if outcome == "block" and group:
            teyit.extend(_clean(group.get("teyit_aliases")))
        if eslesme.alan == "hastaliklar":
            considerations.extend(eslesme.profil_degerleri)  # condition -> context, never a food itself
        evidence.append({
            "rule_id": rule.get("rule_id"),
            "ingredient_group": rule.get("ingredient_group"),
            "level": "BLOCK" if outcome == "block" else "CAUTION",
            "source_type": "deterministic_registry",
            "terms": terms,
            # Alan eşlemesi provenansı: data/catalog_decisions.provenance.json (tur=alan_eslemesi).
            **({"cross_field": eslesme.alan} if eslesme.capraz else {}),
        })

    unresolved: list[str] = []
    taninmayan = dict(cozum.taninmayan)
    for value in allergies:
        # Rule-bound needles already carry their group terms; the rest resolve through
        # the catalog to its own terms, never the user's raw text ("fındık alerjisi").
        # Tek bölücü (alerji_bol): tüm değer üzerinde kısmi katalog taraması YOK.
        igneler = [igne for igne in cozum.igneler if igne.kaynak == value]
        matches = [m for igne in igneler for m in igne.katalog]
        if value not in cozum.eslesen_degerler and not matches:
            unresolved.append(value)  # free-text -> never invented into a forbidden food
            continue
        # One resolved part never silently drops another: "susam, fındık" / "fındık susam" -> susam
        # unresolved (422); the recognised part is still restricted (safe superset).
        eksik = list(taninmayan.get(value, ()))
        eksik += [igne.metin for igne in igneler
                  if not igne.kurala_bagli and not igne.katalog and igne.metin not in eksik]
        unresolved.extend(eksik)
        for canonical, alias in dict.fromkeys((m.canonical_name, m.matched_alias) for m in matches):
            hard_avoid.extend((canonical, alias))
            evidence.append({"term": canonical, "level": "BLOCK", "source_type": "ingredient_catalog"})

    # Görev 19: intolerans -> yalnız Dikkat (caution). Alerji (hard_avoid) kazanır: aynı terim
    # hard_avoid'daysa Dikkat listesine eklenmez. Çözülemeyen metin sessizce düşmez (değişmez 5).
    intoleranslar = _clean(profile.get("intoleranslar"))
    if intoleranslar:
        i_cozum = cozumle_profil({"alerjiler": intoleranslar, "hastaliklar": []}, registry=registry, catalog=catalog)
        kesin_terimler = {t.casefold() for t in hard_avoid}
        i_dikkat: list[str] = []
        for eslesme in i_cozum.kurallar:
            rule = eslesme.kural
            group = groups.get(rule.get("ingredient_group")) if rule.get("ingredient_group") else None
            terms = _clean(group.get("aliases")) if group else []
            i_dikkat.extend(terms)
            evidence.append({
                "rule_id": rule.get("rule_id"),
                "ingredient_group": rule.get("ingredient_group"),
                "level": "CAUTION",
                "source_type": "deterministic_registry",
                "terms": terms,
                "intolerance": True,
            })
        for value in intoleranslar:
            katalog = [m for igne in i_cozum.igneler if igne.kaynak == value for m in igne.katalog]
            if value not in i_cozum.eslesen_degerler and not katalog:
                unresolved.append(value)
                continue
            for canonical, alias in dict.fromkeys((m.canonical_name, m.matched_alias) for m in katalog):
                i_dikkat.extend((canonical, alias))
        caution.extend(t for t in i_dikkat if t.casefold() not in kesin_terimler)

    condition_aliases = registry.get("condition_aliases", {})
    all_known_conditions: list[str] = []
    for aliases in condition_aliases.values():
        all_known_conditions.extend(aliases)

    for value in diseases:
        if value in cozum.eslesen_degerler:
            continue
        if _contains_profile_alias(value, all_known_conditions):
            considerations.append(value)
        else:
            unresolved.append(value)

    def _dedupe(values: list[str]) -> tuple[str, ...]:
        seen: set[str] = set()
        result: list[str] = []
        for value in values:
            key = value.casefold()
            if key not in seen:
                seen.add(key)
                result.append(value)
        return tuple(result)

    # Defensive: a health label must never leak into the ingredient list.
    label_keys = {d.casefold() for d in diseases}
    hard_avoid = [t for t in hard_avoid if t.casefold() not in label_keys]
    caution = [t for t in caution if t.casefold() not in label_keys]
    kesin = {t.casefold() for t in hard_avoid}
    teyit = [t for t in teyit if t.casefold() not in label_keys and t.casefold() not in kesin]

    return ResolvedFoodConstraints(
        profile_health_labels=_dedupe(diseases),
        hard_avoid_ingredients=_dedupe(hard_avoid),
        caution_ingredients=_dedupe(caution),
        dietary_preferences=_dedupe(preferences),
        medication_food_constraints=_dedupe(medications),
        health_considerations=_dedupe(considerations),
        unresolved_profile_items=_dedupe(unresolved),
        evidence=tuple(evidence),
        teyit_ingredients=_dedupe(teyit),
    )


def resolve_food_constraints_from_snapshot(snapshot) -> ResolvedFoodConstraints:
    """Convenience for the ResolvedProfileSnapshot used across features."""
    return resolve_food_constraints({
        "alerjiler": list(getattr(snapshot, "allergies", []) or []),
        "hastaliklar": list(getattr(snapshot, "diseases", []) or []),
        "ilaclar": list(getattr(snapshot, "medications", []) or []),
        "dietary_preferences": list(getattr(snapshot, "goals", []) or []),
    })


async def generate_with_safety_repair(*, generate, check, constraints: ResolvedFoodConstraints, max_repairs: int = 2):
    """Shared GENERATE -> SAFETY -> bounded REPAIR loop (async).

    `generate(feedback)` is awaited and produces an output (feedback is None on the
    first attempt, else a structured food-only repair dict). `check(output)` returns
    the deterministic safety dict ({"blocked": bool, "reasons": [...], ...}). Returns
    (output, safety, repair_attempts). The safety gate itself is untouched; a draft
    that never passes stays blocked for the caller to fail closed.
    """
    output = await generate(None)
    safety = check(output)
    attempts = 0
    while safety.get("blocked") and attempts < max_repairs:
        attempts += 1
        output = await generate(constraints.as_repair_feedback(safety))
        safety = check(output)
    return output, safety, attempts


def generate_with_safety_repair_sync(*, generate, check, constraints: ResolvedFoodConstraints, max_repairs: int = 2):
    """Shared GENERATE -> SAFETY -> bounded REPAIR loop (sync).

    Synchronous equivalent for LangGraph nodes and synchronous pipelines.
    """
    output = generate(None)
    safety = check(output)
    attempts = 0
    while safety.get("blocked") and attempts < max_repairs:
        attempts += 1
        output = generate(constraints.as_repair_feedback(safety))
        safety = check(output)
    return output, safety, attempts

