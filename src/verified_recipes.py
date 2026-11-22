"""
Verified-recipe filtering.

Reads expert-approved recipes from the database and lets only those through that
survive the existing deterministic food-constraint layer. This module introduces
no new banning mechanism -- it is a *reader* of `RuleEngine` / the ingredient
catalog. A recipe is never trusted because it is marked "verified"; being
verified only means a human approved it, not that it fits *this* profile.
"""

import hashlib
import json
import os
import threading

from src.database import dogrulanmis_tarifleri_getir, uzman_kurallari_getir
from src.grocery.profile import grocery_profile_facts
from src.logger import get_logger
from src.quality.besin_karari import uretim_karari
from src.quality.food_constraints import resolve_food_constraints_from_snapshot
from src.quality.rule_engine import RuleEngine, _contains_profile_alias, _normalize
from src.rules.daily_limits import gunluk_sinirlari_coz, olculmemis_kisitlar, tek_basina_asan_alanlar

logger = get_logger(__name__)


def _malzeme_listesi(malzemeler_json: str) -> tuple[list[str], list[str]]:
    """Return (terms to check, names to display) from the stored ingredient JSON.

    Checking uses `ham_ad` *and* `ad`: the simplified `ad` can hide a restriction
    ("bal veya elma konsantresi" -> "elma"), so dropping the raw text would make the
    filter blind to it. Display prefers `ham_ad` -- the wording the recipe actually
    uses -- mirroring the no-silent-substitution rule in `src/quality/nutrition.py`.
    """
    try:
        items = json.loads(malzemeler_json or "[]")
    except (TypeError, ValueError):
        return [], []
    if not isinstance(items, list):
        return [], []
    kontrol: list[str] = []
    gosterim: list[str] = []
    for item in items:
        # Recipes may store plain names or {"ham_ad"/"ad"/"name": ..., "miktar": ...} entries.
        if isinstance(item, dict):
            ham_ad = str(item.get("ham_ad") or "").strip()
            ad = str(item.get("ad") or item.get("name") or "").strip()
        else:
            ham_ad, ad = "", str(item or "").strip()
        kontrol.extend(text for text in (ham_ad, ad) if text)
        if ham_ad or ad:
            gosterim.append(ham_ad or ad)
    return list(dict.fromkeys(kontrol)), gosterim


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


def _yaklasik_mi(recipe: dict) -> bool:
    """Kaloriyi "~" ile göstermenin koşulu: kalori dolu ve (llm_estimate ya da usda_partial_v1 + besin_detay_json.yaklasik == true).

    llm_estimate doğrulanmamış tahmindir: her tüketicide "yaklaşık" etiketi taşır (kesin sayı gibi görünmez)."""
    if recipe.get("kalori") is None:
        return False
    if recipe.get("besin_kaynagi") == "llm_estimate":
        return True
    if recipe.get("besin_kaynagi") != "usda_partial_v1":
        return False
    try:
        return json.loads(recipe.get("besin_detay_json") or "{}").get("yaklasik") is True
    except (TypeError, ValueError, AttributeError):
        return False


def suz_tarifleri(
    snapshot, *, kategori: str = "", limit: int | None = 8, ad: str = "", adlar: set[str] | None = None, conn=None
) -> list[dict]:
    """Return verified recipes that pass the deterministic food-constraint layer.

    `ad` veya `adlar` verilirse yalnız adı tam eşleşen tarifler değerlendirilir: kısıt denetimi
    pahalıdır ve hedef tarif arayan çağıran tüm kataloğu denetletmemelidir. Denetimin kendisi değişmez."""
    facts = grocery_profile_facts(snapshot)
    profile = facts.quality_profile()
    engine = RuleEngine()
    uyarilar = _uzman_uyarilari(facts.diseases, facts.allergies, conn=conn)
    fc = resolve_food_constraints_from_snapshot(snapshot)
    ilaclar = [*facts.medications, *fc.medication_food_constraints]
    kart_elenen = 0
    nicel_elenen = 0
    sinirlar = gunluk_sinirlari_coz(facts.diseases, None)
    malz_onbellegi: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {}

    uygun: list[dict] = []
    # limit=None: eleme kısıt katmanında yapılır, SQL tavanında değil. Varsayılan 100
    # ile aktif tariflerin alfabetik ilk 100'ü dışındaki tarifler hiç değerlendirilmiyordu.
    ad_anahtari = _normalize(ad) if ad else ""
    ad_kumesi = {_normalize(x) for x in adlar if _normalize(x)} if adlar else None
    for recipe in dogrulanmis_tarifleri_getir(kategori or None, limit=None, conn=conn):
        norm_ad = _normalize(recipe["ad"])
        if ad_anahtari and norm_ad != ad_anahtari:
            continue
        if ad_kumesi is not None and norm_ad not in ad_kumesi:
            continue
        kontrol_terimleri, malzemeler = _malzeme_listesi(recipe.get("malzemeler_json"))
        if not kontrol_terimleri:
            continue  # no ingredient contract -> nothing to verify against -> not offered
        result = engine.check_rules(profile, "", kontrol_terimleri, structured_ingredients=True)
        if result.get("found_risks"):
            continue  # conflicts with a registered allergy or restriction
        # Görev 53: kart tek karar kaynağı. Kaçın ya da kapsam/tür belirsiz malzemeli tarif havuzdan düşer;
        # diğer "Emin değilim" gerekçeleri tarifin uyarısı olur (açık uyarı, engel değil).
        if not ad_anahtari:  # tam katalog taramasında aynı malzeme yinelenir: çağrıyı tekilleştir
            tekil = list(dict.fromkeys(str(m).strip() for m in malzemeler if m and str(m).strip()))
            for m in tekil:
                if m not in malz_onbellegi:
                    tek = uretim_karari(fc, ilaclar, facts.diseases, [m], malzeme_satiri=True)
                    malz_onbellegi[m] = (tek.engel, tek.uyari)
            uretim_engel = tuple(dict.fromkeys(g for m in tekil for g in malz_onbellegi[m][0]))
            uretim_uyari = tuple(dict.fromkeys(g for m in tekil for g in malz_onbellegi[m][1]))
        else:
            uretim = uretim_karari(fc, ilaclar, facts.diseases, malzemeler, malzeme_satiri=True)  # tohum yalnız yemek adı içindir
            uretim_engel, uretim_uyari = uretim.engel, uretim.uyari
        if uretim_engel:
            kart_elenen += 1
            continue
        yaklasik = _yaklasik_mi(recipe)
        # usda_partial_v1 ama yaklaşık bayrağı yoksa sayılar dışarı verilmez (fail-closed).
        sayilar_acik = recipe.get("besin_kaynagi") != "usda_partial_v1" or yaklasik
        kayit = {
            "recipe_id": recipe["recipe_id"],
            "ad": recipe["ad"],
            "kategori": recipe["kategori"],
            "malzemeler": malzemeler,
            "porsiyon": recipe["porsiyon"],
            "hazirlanis": recipe.get("hazirlanis") or "",
            "kalori": recipe["kalori"] if sayilar_acik else None,
            "protein_g": recipe["protein_g"] if sayilar_acik else None,
            "karbonhidrat_g": recipe["karbonhidrat_g"] if sayilar_acik else None,
            "yag_g": recipe["yag_g"] if sayilar_acik else None,
            # Sodyum NULL = "bilinmiyor" (0 değil); günlük bütçe motoru (Görev 23a) bunu 0 saymaz.
            "sodyum_mg": recipe.get("sodyum_mg") if sayilar_acik else None,
            # Potasyum/fosfor NULL = bilinmiyor (Görev 23a-2); kaynak ayrı alanda (besin_kaynagi kalori/makro içindir).
            # Sodyum bilinmiyorsa: bilinen malzemelerin sodyumu = ALT SINIR (tuz negatif olamaz); değer DEĞİL.
            "sodyum_alt_sinir_mg": _sodyum_alt_siniri(recipe) if sayilar_acik else None,
            "potasyum_mg": recipe.get("potasyum_mg") if sayilar_acik else None,
            "fosfor_mg": recipe.get("fosfor_mg") if sayilar_acik else None,
            "mineral_kaynagi": recipe.get("mineral_kaynagi"),
            "icerik_kaynagi": recipe.get("icerik_kaynagi") or "",
            "yaklasik": yaklasik,
            "besin_kaynagi": recipe.get("besin_kaynagi"),
            "uyarilar": [*uyarilar, *(result.get("found_warnings") or []), *uretim_uyari],
        }
        # Görev 83: porsiyon başına ölçülmüş değer tek başına günlük sınırı aşıyorsa elenir (öğün payı uydurulmaz).
        if tek_basina_asan_alanlar(kayit, sinirlar):
            nicel_elenen += 1
            continue
        kayit["olculmemis_kisit"] = olculmemis_kisitlar(kayit, sinirlar)  # doluysa "güvenlik kapısından geçti" rozeti verilmez
        uygun.append(kayit)
        if limit is not None and len(uygun) >= limit:
            break
    # Profil başına kalan havuz sayısı (yalnız sayılar; PHI yok).
    logger.info("event=tarif_havuzu component=verified_recipes kalan=%d kart_elenen=%d nicel_elenen=%d",
                len(uygun), kart_elenen, nicel_elenen)
    return uygun


def _sodyum_alt_siniri(recipe: dict) -> float | None:
    """Sodyum NULL olan tarifte porsiyon başı BİLİNEN sodyum (besin_detay_json.malzeme_dokumu; motorla aynı bölüm).

    Sodyum biliniyorsa ya da hiçbir malzemenin sodyumu bilinmiyorsa None: "en az 0 mg" bilgi değildir."""
    if recipe.get("sodyum_mg") is not None:
        return None
    try:
        detay = json.loads(recipe.get("besin_detay_json") or "{}")
    except (TypeError, ValueError):
        return None
    bilinen = [m["sodyum_mg"] for m in detay.get("malzeme_dokumu") or []
               if isinstance(m, dict) and isinstance(m.get("sodyum_mg"), (int, float))]
    porsiyon = detay.get("porsiyon_sayisi") or 1
    if not bilinen or not isinstance(porsiyon, (int, float)) or porsiyon <= 0:
        return None
    return round(sum(bilinen) / porsiyon, 1)


def malzeme_kisit_degerlendirmesi(snapshot, terimler: list[str]) -> tuple[list[str], list[str]]:
    """(riskler, uyarılar): riskler ENGELLER (gösterilmez), uyarılar (ör. ilaç-besin 'dikkat') kayıtta görünür. `suz_tarifleri` ile AYNI motor."""
    facts = grocery_profile_facts(snapshot)
    sonuc = RuleEngine().check_rules(facts.quality_profile(), "", list(terimler), structured_ingredients=True)
    uretim = _kart_uretim_karari(snapshot, facts, terimler)  # Görev 53: kart tek karar kaynağı
    return (
        list(dict.fromkeys([*(sonuc.get("found_risks") or []), *uretim.engel])),
        list(dict.fromkeys([*(sonuc.get("found_warnings") or []), *uretim.uyari])),
    )


def _kart_uretim_karari(snapshot, facts, terimler):
    fc = resolve_food_constraints_from_snapshot(snapshot)
    return uretim_karari(fc, [*facts.medications, *fc.medication_food_constraints], facts.diseases, terimler,
                         malzeme_satiri=True)  # hazır tarifin malzeme satırları: tohuma gitmez


def malzeme_kisit_riskleri(snapshot, terimler: list[str]) -> list[str]:
    """Profil kısıtlarına (alerji/hastalık/ilaç) göre bu malzeme adlarında RİSK bulgusu; boş liste = temiz.
    `suz_tarifleri` ile AYNI motor ve profil görünümü (`check_rules`) + kart engeli (Görev 53): ikinci bir kısıt kapısı DEĞİL."""
    return malzeme_kisit_degerlendirmesi(snapshot, terimler)[0]


def ham_ad_eksikleri(malzemeler: list) -> list[str]:
    """`ham_ad`'ı olmayan/boş malzemelerin açıklaması (Görev 24a). Besin motoru `ham_ad`'a göre hesaplar; `ham_ad` yoksa katalogun
    GENEL adına (`ad`) düşer (ör. "domates salçası" -> "domates") ve yanlış değer üretir. Ingest bu listeyi BOŞ görmek zorundadır."""
    eksik = []
    for sira, m in enumerate(malzemeler or []):
        if not isinstance(m, dict) or not str(m.get("ham_ad") or "").strip():
            eksik.append(f"#{sira}: {m.get('ad') if isinstance(m, dict) else m!r}")
    return eksik


def dogrulanmis_tarif_bul(snapshot, ad: str, *, conn=None) -> dict | None:
    """Tam ad eşleşmesiyle, yalnız bu profilin kısıtlarından geçen doğrulanmış tarif; yoksa None."""
    if not _normalize(ad or ""):
        return None
    return next(iter(suz_tarifleri(snapshot, limit=1, ad=ad, conn=conn)), None)


def guvenli_dogrulanmis_tarif(snapshot, meal_text: str, conn=None) -> tuple[dict | None, dict | None]:
    """Doğrulanmış tarif + LLM tarifiyle AYNI güvenlik denetimi (ilaç-besin dahil; süreç içi önbellekli)."""
    from src.models import RecipeRecommendation
    from src.routers.tools import _check_tool_output_safety

    ad_norm = _normalize(meal_text)
    if not ad_norm:
        return None, None
    anahtar = (*_havuz_anahtari(snapshot, conn, _check_tool_output_safety), id(dogrulanmis_tarif_bul), ad_norm)
    with _PLAN_HAVUZ_KILIT:
        kayit = _TEKIL_TARIF_ONBELLEK.get(anahtar)
    if kayit is not None:
        t, s = kayit
        return (({**t, "malzemeler": list(t["malzemeler"])} if t else None), (dict(s) if s else None))

    tarif = dogrulanmis_tarif_bul(snapshot, meal_text, conn=conn)
    if tarif is None:
        sonuc: tuple[dict | None, dict | None] = (None, None)
    else:
        model = RecipeRecommendation(
            name=tarif["ad"],
            ingredients=list(tarif["malzemeler"]),
            preparation=tarif["hazirlanis"] or "Hazırlanışı belirtilmemiş.",
            portion=tarif["porsiyon"] or "",
        )
        sonuc = (tarif, _check_tool_output_safety(snapshot, model))
    with _PLAN_HAVUZ_KILIT:
        if len(_TEKIL_TARIF_ONBELLEK) >= 512:
            _TEKIL_TARIF_ONBELLEK.pop(next(iter(_TEKIL_TARIF_ONBELLEK)))
        _TEKIL_TARIF_ONBELLEK[anahtar] = sonuc
    t, s = sonuc
    return (({**t, "malzemeler": list(t["malzemeler"])} if t else None), (dict(s) if s else None))


def guvenli_tarif_cozucu(snapshot, conn=None):
    """Öğün adı -> güvenli doğrulanmış tarif (engelliyse/yoksa None), istek içi önbellekli.

    Bütçe ekranı ve "yedim" besin kopyası AYNI çözücüden geçer; kopya ekrandakiyle aynı sayıyı yazar.
    `on_yukle(adlar)` birden çok öğünü tek `suz_tarifleri` çağrısında toplu çözer (N+1 önlemi)."""
    onbellek: dict[str, dict | None] = {}
    anahtar_kutu: list[tuple | None] = [None]

    def _havuz_k(safety_fn) -> tuple:
        if anahtar_kutu[0] is None:
            anahtar_kutu[0] = _havuz_anahtari(snapshot, conn, safety_fn)
        return anahtar_kutu[0]

    def on_yukle(adlar) -> None:
        from src.models import RecipeRecommendation
        from src.routers.tools import _check_tool_output_safety

        istenen = {ad: _normalize(ad) for ad in adlar if ad and ad not in onbellek and _normalize(ad)}
        if not istenen:
            return
        hk = _havuz_k(_check_tool_output_safety)
        with _PLAN_HAVUZ_KILIT:
            sicak_havuz = _PLAN_HAVUZ_ONBELLEK.get(hk)
        if sicak_havuz is not None:
            harita = {_normalize(r["ad"]): {**r, "malzemeler": list(r["malzemeler"])} for r in sicak_havuz}
            for ad, norm in istenen.items():
                onbellek[ad] = harita.get(norm)
            return

        eksik_norm: set[str] = set()
        tekil_bulunan: dict[str, dict | None] = {}
        with _PLAN_HAVUZ_KILIT:
            for norm in set(istenen.values()):
                kayit = _TEKIL_TARIF_ONBELLEK.get((*hk, id(dogrulanmis_tarif_bul), norm))
                if kayit is not None:
                    t, s = kayit
                    tekil_bulunan[norm] = None if t is None or (s is not None and s["blocked"]) else {**t, "malzemeler": list(t["malzemeler"])}
                else:
                    eksik_norm.add(norm)

        if eksik_norm:
            eslesen = {_normalize(r["ad"]): r for r in suz_tarifleri(snapshot, limit=None, adlar=eksik_norm, conn=conn)}
            for norm in eksik_norm:
                tarif = eslesen.get(norm)
                if tarif is None:
                    sonuc: tuple[dict | None, dict | None] = (None, None)
                    tekil_bulunan[norm] = None
                else:
                    model = RecipeRecommendation(
                        name=tarif["ad"],
                        ingredients=list(tarif["malzemeler"]),
                        preparation=tarif["hazirlanis"] or "Hazırlanışı belirtilmemiş.",
                        portion=tarif["porsiyon"] or "",
                    )
                    safety = _check_tool_output_safety(snapshot, model)
                    sonuc = (tarif, safety)
                    tekil_bulunan[norm] = None if safety["blocked"] else {**tarif, "malzemeler": list(tarif["malzemeler"])}
                with _PLAN_HAVUZ_KILIT:
                    if len(_TEKIL_TARIF_ONBELLEK) >= 512:
                        _TEKIL_TARIF_ONBELLEK.pop(next(iter(_TEKIL_TARIF_ONBELLEK)))
                    _TEKIL_TARIF_ONBELLEK[(*hk, id(dogrulanmis_tarif_bul), norm)] = sonuc

        for ad, norm in istenen.items():
            onbellek[ad] = tekil_bulunan.get(norm)

    def coz(ad: str) -> dict | None:
        if ad not in onbellek:
            tarif, safety = guvenli_dogrulanmis_tarif(snapshot, ad, conn=conn)
            onbellek[ad] = None if tarif is None or (safety is not None and safety["blocked"]) else tarif
        return onbellek[ad]

    coz.on_yukle = on_yukle  # type: ignore[attr-defined]
    return coz


_PLAN_GUNLERI = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
_ANA_KATEGORILER = frozenset({"ana yemek", "salata", "çorba"})
_ARA_KATEGORILER = frozenset({"ara öğün", "tatlı", "içecek", "salata"})
_PLAN_HAVUZ_ONBELLEK: dict[tuple, tuple[dict, ...]] = {}
_TEKIL_TARIF_ONBELLEK: dict[tuple, tuple[dict | None, dict | None]] = {}
_PLAN_HAVUZ_KILIT = threading.Lock()


def _plan_havuzu_onbellek_temizle() -> None:
    with _PLAN_HAVUZ_KILIT:
        _PLAN_HAVUZ_ONBELLEK.clear()
        _TEKIL_TARIF_ONBELLEK.clear()


def _havuz_anahtari(snapshot, conn, safety_fn) -> tuple:
    facts = grocery_profile_facts(snapshot)
    fc = resolve_food_constraints_from_snapshot(snapshot)
    satirlar = dogrulanmis_tarifleri_getir(None, limit=None, conn=conn)
    h = hashlib.blake2b(digest_size=16)
    for r in satirlar:
        h.update(f"{r.get('recipe_id')}|{r.get('ad')}|{r.get('kategori')}|{r.get('malzemeler_json')}\n".encode())
    kisit = json.dumps({
        "d": sorted(facts.diseases), "a": sorted(facts.allergies), "i": sorted(facts.intolerances),
        "m": sorted(facts.medications), "ha": sorted(getattr(fc, "hard_avoid_terms", ()) or ()),
        "mc": sorted(getattr(fc, "medication_food_constraints", ()) or ()),
        "age": getattr(snapshot, "age", None), "sex": str(getattr(snapshot, "sex", "") or ""),
        "preg": bool(getattr(snapshot, "is_pregnant", False)),
        "bf": bool(getattr(snapshot, "is_breastfeeding", False)),
    }, sort_keys=True, ensure_ascii=False)
    return (h.hexdigest(), kisit, id(suz_tarifleri), id(safety_fn), os.environ.get("PYTEST_CURRENT_TEST", ""))


def plan_tarif_havuzu(snapshot, conn=None) -> list[dict]:
    """Görev 75 (Antigravity): haftalık plan için profil kısıtlarından VE ilaç-besin kapısından geçen tarif havuzu."""
    from src.models import RecipeRecommendation
    from src.routers.tools import _check_tool_output_safety

    anahtar = _havuz_anahtari(snapshot, conn, _check_tool_output_safety)
    with _PLAN_HAVUZ_KILIT:
        kayit = _PLAN_HAVUZ_ONBELLEK.get(anahtar)
    if kayit is not None:
        return [{**r, "malzemeler": list(r["malzemeler"])} for r in kayit]

    guvenli: list[dict] = []
    for r in suz_tarifleri(snapshot, limit=None, conn=conn):
        model = RecipeRecommendation(
            name=r["ad"], ingredients=list(r["malzemeler"]),
            preparation=r.get("hazirlanis") or "Hazırlanışı belirtilmemiş.", portion=r.get("porsiyon") or "",
        )
        safety = _check_tool_output_safety(snapshot, model)
        if not safety["blocked"]:
            guvenli.append({**r, "kimlik": f"t{len(guvenli)}"})
    with _PLAN_HAVUZ_KILIT:
        if len(_PLAN_HAVUZ_ONBELLEK) >= 32:
            _PLAN_HAVUZ_ONBELLEK.pop(next(iter(_PLAN_HAVUZ_ONBELLEK)))
        _PLAN_HAVUZ_ONBELLEK[anahtar] = tuple(guvenli)
    return [{**r, "malzemeler": list(r["malzemeler"])} for r in guvenli]


def plan_havuzu_yeterli_mi(havuz: list[dict]) -> bool:
    """En az 6 güvenli tarif + ≥1 kahvaltı + ≥2 ana yemek/salata/çorba varsa haftalık plan şablonu kurulabilir."""
    if len(havuz) < 6:
        return False
    kahvalti = sum(1 for r in havuz if r.get("kategori") == "kahvaltı")
    ana = sum(1 for r in havuz if r.get("kategori") in _ANA_KATEGORILER)
    return kahvalti >= 1 and ana >= 2


def _plan_kategori_kimlikleri(havuz: list[dict]) -> tuple[list[str], list[str], list[str]]:
    tum = [r["kimlik"] for r in havuz]
    kahvalti = [r["kimlik"] for r in havuz if r.get("kategori") == "kahvaltı"] or tum
    ana = [r["kimlik"] for r in havuz if r.get("kategori") in _ANA_KATEGORILER] or tum
    if len(ana) < 2:
        ana = list(dict.fromkeys([*ana, *[r["kimlik"] for r in havuz if r.get("kategori") != "içecek"]])) or tum
    ara = [r["kimlik"] for r in havuz if r.get("kategori") in _ARA_KATEGORILER] or tum
    return kahvalti, ana, ara


def plan_secim_semasi(havuz: list[dict]):
    """Görev 75: Model yalnız ön-doğrulanmış havuz kimliklerini (`Literal`) ve kısa özeti seçer."""
    from typing import Literal
    from pydantic import BaseModel, Field, create_model

    k_ids, a_ids, s_ids = _plan_kategori_kimlikleri(havuz)
    gun_lit = Literal[_PLAN_GUNLERI]  # type: ignore[valid-type]
    gun_secim = create_model(
        "PlanGunuSecimi",
        gun=(gun_lit, ...),
        kahvalti=(Literal[tuple(k_ids)], ...),  # type: ignore[valid-type]
        ogle=(Literal[tuple(a_ids)], ...),      # type: ignore[valid-type]
        aksam=(Literal[tuple(a_ids)], ...),     # type: ignore[valid-type]
        ara_ogun=(Literal[tuple(s_ids)], ...),  # type: ignore[valid-type]
        notlar=(list[str], Field(default_factory=list, max_length=2)),
    )
    return create_model(
        "HaftalikPlanSecimi",
        days=(list[gun_secim], Field(min_length=7, max_length=7)),
        summary=(str, Field(min_length=5, max_length=300)),
        warnings=(list[str], Field(default_factory=list, max_length=4)),
    )


def plan_sablonla(secim, havuz: list[dict]) -> dict:
    """Seçilen kimlikleri kanonik `verified_recipes` adları ve gerçek malzemeleriyle tam `WeeklyPlan` yapısına açar."""
    kimlikte = {r["kimlik"]: r for r in havuz}
    gunler = []
    for i, d in enumerate(secim.days[:7]):
        k = kimlikte[d.kahvalti]
        o = kimlikte[d.ogle]
        a = kimlikte[d.aksam]
        s = kimlikte[d.ara_ogun]
        gunler.append({
            "day": _PLAN_GUNLERI[i],
            "breakfast": k["ad"],
            "lunch": o["ad"],
            "dinner": a["ad"],
            "snacks": [s["ad"]],
            "notes": list(d.notlar or ()),
            "meal_details": {
                "breakfast": {"name": k["ad"], "ingredients": list(k["malzemeler"])},
                "lunch": {"name": o["ad"], "ingredients": list(o["malzemeler"])},
                "dinner": {"name": a["ad"], "ingredients": list(a["malzemeler"])},
            },
            "snack_details": [{"name": s["ad"], "ingredients": list(s["malzemeler"])}],
        })
    return {
        "days": gunler,
        "summary": str(secim.summary or "").strip(),
        "warnings": list(getattr(secim, "warnings", ()) or ()),
        "confidence": {"medical_risk": 0.1},
    }


def guvenli_atistirmalik_sec_ve_yaz(snapshot, plan_metni: str = "", conn=None) -> tuple[str, str] | None:
    """Ön-doğrulanmış havuzdan ≥2 ara öğün/tatlı/içecek varsa LLM beklemeden 3 çeşitli seçenek döndürür (Antigravity)."""
    from src.presentation import klinik_sayilari_temizle

    havuz = plan_tarif_havuzu(snapshot, conn=conn)
    uygun = [r for r in havuz if r.get("kategori") in {"ara öğün", "tatlı", "içecek"}]
    if len(uygun) < 2:
        return None
    plan_norm = _normalize(plan_metni)
    taze = [r for r in uygun if _normalize(r["ad"]) not in plan_norm] or uygun
    secilen: list[dict] = []
    gorulen: set[str] = set()
    for kat in ("ara öğün", "tatlı", "içecek"):
        for r in taze:
            if r.get("kategori") == kat and r["recipe_id"] not in gorulen:
                secilen.append(r)
                gorulen.add(r["recipe_id"])
                break
    for r in taze:
        if len(secilen) >= 3:
            break
        if r["recipe_id"] not in gorulen:
            secilen.append(r)
            gorulen.add(r["recipe_id"])
    bolumler = []
    uyari_notlari: list[str] = []
    for r in secilen[:3]:
        malz = ", ".join(r["malzemeler"])
        haz = (r.get("hazirlanis") or "Malzemeleri hazırlayıp porsiyonlayın.").strip()
        if r.get("olculmemis_kisit"):  # Görev 83: ölçülmemiş Na/K → kapıdan geçti denmez
            neden = (f"Profil kısıtlarına göre elenmedi; ancak {' ve '.join(r['olculmemis_kisit'])} değeri ölçülmedi, "
                     "bu değer doğrulanmadı.")
        else:
            neden = "Profil ve ilaç-besin güvenlik kapısından geçti (Doğrulanmış tarif)."
        bolumler.append(f"### {r['ad']}\n**Malzemeler:** {malz}\n\n{haz}\n\n**Neden uygun:** {neden}")
        for u in r.get("uyarilar") or ():
            if u not in uyari_notlari:
                uyari_notlari.append(u)
    metin = klinik_sayilari_temizle("\n\n".join(bolumler))
    uyari = " · ".join(uyari_notlari[:3]) if uyari_notlari else ""
    return metin, uyari
