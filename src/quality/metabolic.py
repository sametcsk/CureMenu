"""Deterministic metabolic target engine with a fail-closed clinical gate.

Turns confirmed biometrics into a calorie and macro target using the Mifflin-St
Jeor equation. Two properties matter more than the arithmetic itself.

**No model runs here.** A calorie target is a number a user acts on, so it has to
be reproducible and auditable. `formul_versiyonu` records which revision produced
a stored row, so "why did it say 2200 kcal in March" stays answerable.

**It refuses before it guesses.** Mifflin-St Jeor was derived on healthy adults.
Outside that population the honest output is not a hedged number, it is no number
plus a machine-readable reason: paediatric age, declared pregnancy or lactation,
declared renal failure, unconfirmed biometrics, or a body-mass index outside the
validated range. The caller persists `hesaplanabilir=False` with `engel_nedenleri`
and shows the user a referral message instead of a target.

Declared conditions are inputs here, never outputs. PCOS and diabetes reshape the
macro split toward a lower glycemic load; neither is ever a selectable goal, because
a diagnosis in a dropdown is self-diagnosis. Nothing in this module forbids an
ingredient -- that is `resolve_food_constraints`' job and stays separate.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.quality.rule_engine import _contains_profile_alias, _normalize

FORMUL_VERSIYONU = "mifflin-st-jeor@1"

# Standard Mifflin-St Jeor activity multipliers. Named, not inlined, because a
# silent edit here shifts every stored target in the product.
AKTIVITE_CARPANLARI: dict[str, float] = {
    "hareketsiz": 1.2,
    "hafif": 1.375,
    "orta": 1.55,
    "aktif": 1.725,
    "cok_aktif": 1.9,
}

# Blocker codes. Persisted as JSON in `user_goals.engel_nedeni_json`, so these are
# a stable wire format -- renaming one invalidates historical rows.
ENGEL_BIYOMETRI_ONAYSIZ = "biyometri_onaylanmadi"
ENGEL_BMI_ARALIK_DISI = "bmi_valide_aralik_disi"
ENGEL_BOBREK_YETMEZLIGI = "bobrek_yetmezligi_beyani"
ENGEL_GEBELIK_EMZIRME = "gebelik_emzirme_beyani"
ENGEL_PEDIATRIK_YAS = "pediatrik_yas"

_ASGARI_YAS = 18
_BMI_ALT_SINIR = 16.0
_BMI_UST_SINIR = 45.0

# Word-boundary aliases, matched through the same normalizer the food-constraint
# layer uses. Deliberately specific: bare "böbrek" is absent so that "böbrek taşı"
# does not read as renal failure.
_GEBELIK_ALIASLARI = ["gebelik", "gebe", "hamile", "hamilelik", "emzirme", "laktasyon"]
_BOBREK_ALIASLARI = [
    "bobrek yetmezligi",
    "kronik bobrek yetmezligi",
    "kronik bobrek hastaligi",
    "son donem bobrek hastaligi",
    "kby",
    "kbh",
    "diyaliz",
    "hemodiyaliz",
]
_DUSUK_GLISEMIK_ALIASLARI = [
    "pcos",
    "pkos",
    "polikistik over",
    "polikistik over sendromu",
    "diyabet",
    "diabet",
    "tip 1 diyabet",
    "tip 2 diyabet",
    "seker hastaligi",
    "insulin direnci",
    "prediyabet",
]

# Calorie adjustment per nutrition goal, applied to TDEE.
_HEDEF_KALORI_CARPANI: dict[str, float] = {
    "yag yakimi": 0.80,
    "kilo kontrolu": 0.90,
    "kas kazanimi": 1.10,
}

# Macro split as a share of the calorie target: (protein, carbohydrate, fat).
_VARSAYILAN_MAKRO_PAYI = (0.20, 0.50, 0.30)
_HEDEF_MAKRO_PAYI: dict[str, tuple[float, float, float]] = {
    "yag yakimi": (0.30, 0.40, 0.30),
    "kilo kontrolu": (0.25, 0.45, 0.30),
    "kas kazanimi": (0.30, 0.45, 0.25),
}

# A declared glycemic condition moves 10 points off carbohydrate, split evenly
# between protein and fat. It never changes the calorie target.
_GLISEMIK_KARBONHIDRAT_INDIRIMI = 0.10

MAKRO_PROFILI_STANDART = "standart"
MAKRO_PROFILI_DUSUK_GLISEMIK = "dusuk_glisemik"


@dataclass(frozen=True)
class MetabolikHedef:
    """One computed target, or one refusal with its reasons.

    Carries derived scalars only. No name, no disease list, no free text -- the row
    is one step from being persisted and read back by support tooling.
    """

    hesaplanabilir: bool
    engel_nedenleri: tuple[str, ...] = ()
    bmr_kcal: float | None = None
    tdee_kcal: float | None = None
    hedef_kcal: float | None = None
    protein_g: float | None = None
    karbonhidrat_g: float | None = None
    yag_g: float | None = None
    aktivite_duzeyi: str | None = None
    hedef_kodu: str | None = None
    makro_profili: str | None = None
    formul_versiyonu: str = FORMUL_VERSIYONU


def _sayi(value: Any) -> float | None:
    """Coerce a profile value to a positive number, or None if it is not one."""
    try:
        sayi = float(value)
    except (TypeError, ValueError):
        return None
    return sayi if sayi > 0 else None


def _beyan_edildi(hastaliklar: Any, aliaslar: list[str]) -> bool:
    """True when any declared condition matches an alias on a word boundary."""
    if not isinstance(hastaliklar, (list, tuple, set)):
        return False
    return any(_contains_profile_alias(str(item), aliaslar) for item in hastaliklar)


def _makro_paylari(hedef_anahtari: str, dusuk_glisemik: bool) -> tuple[float, float, float]:
    protein, karbonhidrat, yag = _HEDEF_MAKRO_PAYI.get(hedef_anahtari, _VARSAYILAN_MAKRO_PAYI)
    if dusuk_glisemik:
        kaydirma = _GLISEMIK_KARBONHIDRAT_INDIRIMI / 2
        protein += kaydirma
        karbonhidrat -= _GLISEMIK_KARBONHIDRAT_INDIRIMI
        yag += kaydirma
    return protein, karbonhidrat, yag


def hesapla_metabolik_hedef(profil: dict[str, Any]) -> MetabolikHedef:
    """Compute BMR, TDEE and macro targets, or refuse with named reasons.

    Takes a plain profile dict -- the same contract as `resolve_food_constraints`,
    so `src/quality/` stays free of a dependency on the Pydantic models.
    """
    hastaliklar = profil.get("hastaliklar") or []
    engeller: set[str] = set()

    yas = _sayi(profil.get("yas"))
    boy_cm = _sayi(profil.get("boy"))
    kilo_kg = _sayi(profil.get("kilo"))
    aktivite = _normalize(profil.get("aktivite_duzeyi") or "")

    # `aktivite_duzeyi` is a Faz 2 field with no model default, so its presence is
    # the only deterministic proof that the user confirmed their own biometrics.
    # Without it, boy/kilo are still the model placeholders (170/70) and any target
    # computed from them would be fabricated.
    if aktivite not in AKTIVITE_CARPANLARI or boy_cm is None or kilo_kg is None or yas is None:
        engeller.add(ENGEL_BIYOMETRI_ONAYSIZ)

    if yas is not None and yas < _ASGARI_YAS:
        # Mifflin-St Jeor is not validated in paediatrics, and caloric restriction
        # during growth is harmful rather than merely imprecise.
        engeller.add(ENGEL_PEDIATRIK_YAS)

    if _beyan_edildi(hastaliklar, _GEBELIK_ALIASLARI):
        engeller.add(ENGEL_GEBELIK_EMZIRME)

    if _beyan_edildi(hastaliklar, _BOBREK_ALIASLARI):
        # A protein target can be actively harmful in renal failure. The engine does
        # not lower the number; it declines to produce one.
        engeller.add(ENGEL_BOBREK_YETMEZLIGI)

    if boy_cm is not None and kilo_kg is not None:
        bmi = kilo_kg / (boy_cm / 100) ** 2
        if bmi < _BMI_ALT_SINIR or bmi > _BMI_UST_SINIR:
            engeller.add(ENGEL_BMI_ARALIK_DISI)

    if engeller:
        return MetabolikHedef(hesaplanabilir=False, engel_nedenleri=tuple(sorted(engeller)))

    cinsiyet = _normalize(profil.get("cinsiyet") or "")
    cinsiyet_sabiti = 5.0 if cinsiyet == "erkek" else -161.0
    bmr = 10 * kilo_kg + 6.25 * boy_cm - 5 * yas + cinsiyet_sabiti
    tdee = bmr * AKTIVITE_CARPANLARI[aktivite]

    hedef_kodu = str(profil.get("hedef") or "")
    hedef_anahtari = _normalize(hedef_kodu)
    hedef_kcal = tdee * _HEDEF_KALORI_CARPANI.get(hedef_anahtari, 1.0)
    # A deficit below basal need is a starvation prescription, not a diet.
    hedef_kcal = max(hedef_kcal, bmr)

    dusuk_glisemik = _beyan_edildi(hastaliklar, _DUSUK_GLISEMIK_ALIASLARI)
    protein_payi, karbonhidrat_payi, yag_payi = _makro_paylari(hedef_anahtari, dusuk_glisemik)

    return MetabolikHedef(
        hesaplanabilir=True,
        bmr_kcal=round(bmr, 1),
        tdee_kcal=round(tdee, 1),
        hedef_kcal=round(hedef_kcal, 1),
        protein_g=round(hedef_kcal * protein_payi / 4, 1),
        karbonhidrat_g=round(hedef_kcal * karbonhidrat_payi / 4, 1),
        yag_g=round(hedef_kcal * yag_payi / 9, 1),
        aktivite_duzeyi=aktivite,
        hedef_kodu=hedef_kodu or None,
        makro_profili=MAKRO_PROFILI_DUSUK_GLISEMIK if dusuk_glisemik else MAKRO_PROFILI_STANDART,
    )
