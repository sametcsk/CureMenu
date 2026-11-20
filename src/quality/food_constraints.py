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
from src.quality.turkce_eslestirici import YALIN_ETIKETI, normalize, terim_deseni

YALIN_ETIKETI_GORUNEN = " (yalın)"  # YALIN_ETIKETI'nin normalize öncesi yazımı; hard_avoid listesine sızmaz
from src.quality.rule_engine import _contains_profile_alias, cozumle_profil, gecerli_onekler
from src.rules.registry import load_food_constraint_registry, resolve_intolerances
from src import hibrit
from src.medical_knowledge.normalizer import canonical_medication_name


@dataclass(frozen=True)
class ResolvedFoodConstraints:
    profile_health_labels: tuple[str, ...] = ()      # raw condition names (NOT foods)
    hard_avoid_ingredients: tuple[str, ...] = ()      # registry/catalog-verified foods to avoid
    caution_ingredients: tuple[str, ...] = ()         # verified foods needing caution
    dietary_preferences: tuple[str, ...] = ()
    medication_food_constraints: tuple[str, ...] = ()
    health_considerations: tuple[str, ...] = ()       # condition labels that matched a rule (context)
    unresolved_profile_items: tuple[str, ...] = ()    # free-text that resolved to no food
    unresolved_allergy_items: tuple[str, ...] = ()    # unresolved_profile_items'in ALERJİ kökenli alt kümesi (Görev 38)
    # Görev 72 K3: unresolved_profile_items'in İLAÇ kökenli alt kümesi (katalogda tanınmayan ilaç kaydı).
    unresolved_medication_items: tuple[str, ...] = ()
    evidence: tuple[dict[str, Any], ...] = ()
    # Belirsiz yemek adları (block kuralının grubundan, G4a-ek): yasak değil; menüde en iyi "teyit".
    teyit_ingredients: tuple[str, ...] = ()
    # Görev 41 (M6): kural çıktısı "unknown" → kartta "Emin değilim" (porsiyon/kişiye bağlı). Terimler
    # caution_ingredients'a DA yazılır: plan/tarif üreticileri değişmeden temkinli kalır; yalnız tek besin kartı sıkılaşır.
    belirsiz_ingredients: tuple[str, ...] = ()
    # Görev 44 (G3): listesi tam olmayan intolerans (kalıtsal/genel fruktoz) → listede olmayan besin de "Emin değilim".
    liste_disi_belirsiz: tuple[str, ...] = ()
    # Görev 44: türü sorulması gereken intolerans seçenek id'leri (genel "fruktoz"); API alanı `tur_sorulmali`.
    tur_sorulacak: tuple[str, ...] = ()
    # Görev 50 (Y2/ORTA-1): profilin ALERJİ alanı dolu mu (kural, katalog ya da çapraz alan yolundan bağımsız).
    # Doluysa içeriği bilinmeyen besin tek besin kartında "kısıt yok" olamaz (besin_karari.alerji_profili).
    alerji_alani_dolu: bool = False
    # Görev 74: kimliği belli ama kural tabanında kuralı olmayan ilaç kayıtları (yalnız hibrit açıkken; çözümsüz DEĞİL).
    kuralsiz_ilaclar: tuple[str, ...] = ()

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
            if grup and anahtar in {str(t).replace(YALIN_ETIKETI_GORUNEN, "").casefold() for t in e.get("terms") or ()}:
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


def tr_lower(text: object) -> str:
    return str(text or "").translate(_TR_LOWER_MAP).lower()


def _yalin_fistik_muaf(avoid_terms) -> bool:
    """Yalın "fıstık" için Antep/çam muafiyeti yalnız liste yer fıstığından ibaretse: başka fıstık türü (Antep, çam, şam,
    fıstıklı ürünler) varsa muafiyet YOK (eski davranış: Antep yakalanır; gevşeme yok)."""
    yer = load_food_constraint_registry()["ingredient_groups"].get("peanut", {})
    yer_terimleri = {normalize(t) for t in [*(yer.get("aliases") or ()), *(yer.get("tur_belirsiz_aliases") or ())]}
    fistikli = {normalize(t) for t in (avoid_terms or ()) if "fist" in normalize(t)}
    return bool(fistikli) and "yer fistigi" in fistikli and fistikli <= yer_terimleri | {"fistik"}


def avoided_ingredients_in_text(text: object, avoid_terms, etiket_onekleri=None) -> tuple[str, ...]:
    """Which hard-avoid ingredients a piece of text actually names.

    Deliberately narrower than a raw `avoid in text` scan, which reads
    "Glutensiz yulaf" as containing gluten and "Karabuğday" as containing
    buğday — dropping safe food for *naming what it excludes*, the same
    inversion invariants #1/#2 forbid. It never matches less than the catalog
    term itself: only a leading letter or a privative suffix suppresses a hit.
    Matching is the shared Turkish matcher (`turkce_eslestirici`): root + up to 3 suffixes, so
    "sütünü" and "fıstıkla" hit while "sütsüz" and "sütun" do not. Tüm seviyelerde (Kaçın, Dikkat, teyit,
    intolerans, ilaç) ≥4 harfli kökten sonra her devam kabul edilir ("fıstıkezmesi", "sütlaç"); <4 harfli köklerde yalnız
    yemek-adı soneki ve bileşik alias tablosu (turkce_eslestirici).

    `etiket_onekleri(terim)` (ör. `ResolvedFoodConstraints.etiket_onekleri`) verilirse, terimden hemen
    önceki kelime profilin eşleştiği grubun ürün etiketiyse ("glutensiz yulaf") eşleşme sayılmaz.
    """
    haystack = normalize(text)
    if not haystack:
        return ()
    hits: list[str] = []
    yalin_muaf = _yalin_fistik_muaf(avoid_terms)
    for term in avoid_terms or ():
        needle = tr_lower(term).strip()
        if not needle:
            continue
        etiketli = normalize(needle) + YALIN_ETIKETI if yalin_muaf and normalize(needle) == "fistik" else normalize(needle)
        onekler = {normalize(o) for o in (etiket_onekleri(term) if etiket_onekleri else ())}
        for eslesme in terim_deseni(etiketli).finditer(haystack):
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


@lru_cache(maxsize=1)
def _besin_haritasi_adlari() -> frozenset[str]:
    """Besin haritasının (USDA eşli) anahtarları: kataloğu olmayan besin adının kimliği (Görev 74 A1 madde 3)."""
    import json
    from pathlib import Path

    yol = Path(__file__).resolve().parents[2] / "data" / "ingredient_nutrition_map.json"
    harita = json.loads(yol.read_text(encoding="utf-8"))
    return frozenset(normalize(k) for k in harita if not k.startswith("_"))


def _besin_adi_mi(metin: str) -> bool:
    """Tam eşleşme (alt dize değil): yalnız hibrit açıkken; kapalıyken davranış Aşama 0 ile birebir."""
    return hibrit.acik() and normalize(metin) in _besin_haritasi_adlari()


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
    belirsiz: list[str] = []
    considerations: list[str] = []
    evidence: list[dict[str, Any]] = []
    cozum = cozumle_profil({"alerjiler": allergies, "hastaliklar": diseases}, registry=registry, catalog=catalog)

    for eslesme in cozum.kurallar:
        rule = eslesme.kural
        group = groups.get(rule.get("ingredient_group")) if rule.get("ingredient_group") else None
        terms = _clean(group.get("aliases")) if group else []
        outcome = rule.get("outcome")
        if outcome == "block" and group:
            # Yalın "fıstık" (tür belirtilmemiş) yer fıstığı alerjisinde de Kaçın; "antep/çam fıstığı" kendi grubunda karar verir.
            terms += _clean(group.get("tur_belirsiz_aliases"))  # etiketli: yalnız kanıtta; hard_avoid'a etiketsiz girer
        target = hard_avoid if outcome == "block" else caution
        target.extend(t.replace(YALIN_ETIKETI_GORUNEN, "") for t in terms)
        if outcome == "unknown":
            belirsiz.extend(terms)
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
            **({"belirsiz": True} if outcome == "unknown" else {}),
            # Alan eşlemesi provenansı: data/catalog_decisions.provenance.json (tur=alan_eslemesi).
            **({"cross_field": eslesme.alan} if eslesme.capraz else {}),
        })

    unresolved: list[str] = []
    alerji_cozumsuz: list[str] = []
    taninmayan = dict(cozum.taninmayan)
    for value in allergies:
        # Rule-bound needles already carry their group terms; the rest resolve through
        # the catalog to its own terms, never the user's raw text ("fındık alerjisi").
        # Tek bölücü (alerji_bol): tüm değer üzerinde kısmi katalog taraması YOK.
        igneler = [igne for igne in cozum.igneler if igne.kaynak == value]
        matches = [m for igne in igneler for m in igne.katalog]
        # Görev 74 A1 madde 3: kuralsız, katalogsuz iğne besin haritasında bir besin adıysa (limon) o besinin kimliği kullanılır.
        besinler = [igne.metin for igne in igneler if not igne.kurala_bagli and not igne.katalog and _besin_adi_mi(igne.metin)]
        if value not in cozum.eslesen_degerler and not matches and not besinler:
            unresolved.append(value)  # free-text -> never invented into a forbidden food
            alerji_cozumsuz.append(value)
            continue
        for besin in besinler:
            hard_avoid.append(besin)
            # Görev 74 A1 inceleme O1: deterministik kanıt kimliği (değişmez 4). Kaynak: besin haritası tam ad eşleşmesi
            # (`data/ingredient_nutrition_map.json`); provenans dosyasına kayıt kurucu onayıyla (38b) ayrı yazılır.
            evidence.append({"rule_id": "allergy-besin-haritasi:v1", "ingredient_group": "besin_haritasi", "term": besin,
                             "terms": [besin], "level": "BLOCK", "source_type": "besin_haritasi"})
        # One resolved part never silently drops another: "susam, fındık" / "fındık susam" -> susam
        # unresolved (422); the recognised part is still restricted (safe superset).
        eksik = [e for e in taninmayan.get(value, ()) if e not in besinler]
        eksik += [igne.metin for igne in igneler
                  if not igne.kurala_bagli and not igne.katalog and igne.metin not in eksik and igne.metin not in besinler]
        unresolved.extend(eksik)
        alerji_cozumsuz.extend(eksik)
        for canonical, alias in dict.fromkeys((m.canonical_name, m.matched_alias) for m in matches):
            hard_avoid.extend((canonical, alias))
            evidence.append({"term": canonical, "level": "BLOCK", "source_type": "ingredient_catalog"})

    # Görev 19: intolerans -> yalnız Dikkat (caution). Alerji (hard_avoid) kazanır: aynı terim
    # hard_avoid'daysa Dikkat listesine eklenmez. Çözülemeyen metin sessizce düşmez (değişmez 5).
    intoleranslar = _clean(profile.get("intoleranslar"))
    liste_disi_belirsiz: list[str] = []
    tur_sorulacak: list[str] = []
    if intoleranslar:
        # Görev 20: değerler seçim listesindeki id'lerdir; her biri bir malzeme grubuna bağlıdır.
        # Görev 44: seviye seçenekte tutulur (varsayılan Dikkat); "kacin" seçenek terimleri hard_avoid'a girer.
        # En sıkı karar kazanır: Kaçın önce işlenir, hard_avoid'daki terim Dikkat'e düşmez (değişmez 3).
        secenekler, i_taninmayan = resolve_intolerances(intoleranslar)
        unresolved.extend(i_taninmayan)
        for secenek in sorted(secenekler, key=lambda s: s["seviye"] != "kacin"):
            kacin = secenek["seviye"] == "kacin"
            kesin_terimler = {t.casefold() for t in hard_avoid}
            for group_name in secenek["ingredient_groups"]:
                terms = _clean(groups[group_name].get("aliases"))
                if kacin:
                    hard_avoid.extend(terms)
                else:
                    caution.extend(t for t in terms if t.casefold() not in kesin_terimler)
                evidence.append({
                    "rule_id": f"intolerance-{secenek['id']}:v1",
                    "ingredient_group": group_name,
                    "level": "BLOCK" if kacin else "CAUTION",
                    "source_type": "deterministic_registry",
                    "terms": terms,
                    "intolerance": True,
                    **({"uyari": secenek["uyari"]} if secenek.get("uyari") else {}),
                })
            if secenek.get("liste_disi") == "emin_degilim":
                liste_disi_belirsiz.append(secenek["etiket"])
            if secenek.get("tur_sorulmali"):
                tur_sorulacak.append(secenek["id"])

    condition_aliases = registry.get("condition_aliases", {})
    all_known_conditions: list[str] = []
    for aliases in condition_aliases.values():
        all_known_conditions.extend(aliases)

    # Görev 72 K3: tanınmayan ilaç hastalık/alerjiyle aynı yoldan çözümsüz öğedir (plan 422, menü doğrulanamadı).
    # Tanınma yalnız mevcut ilaç kataloğundan (`canonical_medication_name`); ifade listesi yok.
    ilac_cozumsuz = [m for m in medications if canonical_medication_name(m) is None]
    # Görev 74: hibrit açıkken kimliği belli kuralsız ilaç çözümsüz öğe DEĞİL (kendi durumu); tanınmayan aynen kalır.
    kuralsiz_ilac: list[str] = []
    if hibrit.acik():
        from src.hibrit.kimlik import kimligi_belli

        kuralsiz_ilac = [m for m in ilac_cozumsuz if kimligi_belli(m)]
        ilac_cozumsuz = [m for m in ilac_cozumsuz if m not in kuralsiz_ilac]
    unresolved.extend(ilac_cozumsuz)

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
    # Görev 41 (çapraz bulaş): Kaçın'daki terim aynı anda Dikkat listesinde durmaz (kesin karar kazanır).
    caution = [t for t in caution if t.casefold() not in kesin]
    belirsiz = [t for t in belirsiz if t.casefold() not in kesin and t.casefold() not in label_keys]
    teyit =[t for t in teyit if t.casefold() not in label_keys and t.casefold() not in kesin]

    return ResolvedFoodConstraints(
        profile_health_labels=_dedupe(diseases),
        hard_avoid_ingredients=_dedupe(hard_avoid),
        caution_ingredients=_dedupe(caution),
        dietary_preferences=_dedupe(preferences),
        medication_food_constraints=_dedupe(medications),
        health_considerations=_dedupe(considerations),
        unresolved_profile_items=_dedupe(unresolved),
        unresolved_allergy_items=_dedupe(alerji_cozumsuz),
        unresolved_medication_items=_dedupe(ilac_cozumsuz),
        evidence=tuple(evidence),
        teyit_ingredients=_dedupe(teyit),
        belirsiz_ingredients=_dedupe(belirsiz),
        liste_disi_belirsiz=_dedupe(liste_disi_belirsiz),
        tur_sorulacak=_dedupe(tur_sorulacak),
        alerji_alani_dolu=bool(allergies),
        kuralsiz_ilaclar=_dedupe(kuralsiz_ilac),
    )


def resolve_food_constraints_from_snapshot(snapshot) -> ResolvedFoodConstraints:
    """Convenience for the ResolvedProfileSnapshot used across features."""
    return resolve_food_constraints({
        "alerjiler": list(getattr(snapshot, "allergies", []) or []),
        "hastaliklar": list(getattr(snapshot, "diseases", []) or []),
        "ilaclar": list(getattr(snapshot, "medications", []) or []),
        "intoleranslar": list(getattr(snapshot, "intolerances", []) or []),
        "dietary_preferences": list(getattr(snapshot, "goals", []) or []),
    })


def otomatik_uretim_engeli(constraints: ResolvedFoodConstraints) -> str:
    """Görev 44 (kurucu kararı): kalıtsal / türü seçilmemiş fruktozda OTOMATİK plan/tarif üretilmez.

    Tek ortak kapı: plan, tarif, dolap taraması, CureBot araçları ve sohbet grafiği bunu çağırır; yeni bir üretim
    yolu eklenince de buradan geçmelidir (`tests/test_fruktoz_plan_yonlendirme_44.py::test_uretim_yollari_ortak_kapiyi_kullanir`).
    Boş string = engel yok. Besin kararı ve menü ANALİZİ bu kapıdan geçmez ("Emin değilim" ile sürer)."""
    if constraints.liste_disi_belirsiz:
        from src.messages import FRUKTOZ_PLAN_DIYETISYEN

        return FRUKTOZ_PLAN_DIYETISYEN
    # Görev 83: böbrek profilinde evre alanı yok → evre-bağımlı sınırlar (K, P, protein) bilinemez; CureBot ve Hedefim
    # zaten durur, plan/atıştırmalık/tarif de durur. Evre alanı + Hüsna'nın böbrek kuralları gelince tek görevle açılır.
    from src.quality.besin_karari import KBH_KURAL_KIMLIGI

    if any(e.get("rule_id") == KBH_KURAL_KIMLIGI for e in (constraints.evidence or ())):
        from src.messages import KBH_PLAN_DURDU

        return KBH_PLAN_DURDU
    return ""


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

