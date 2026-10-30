"""Görev 36: taslak/onaylı karar KURAL bazında (test_kismen_onayli_ilac_yok yerine).

Semantik: eşleşen onaylı kural → seviyesi · eşleşen taslak kural → seviyesi, yalnız sıkılaştırır, kartta not ·
eşleşme yok + en az bir onaylı kural → onaylı davranış · eşleşme yok + tüm kurallar taslak → "Emin değilim" ·
aynı besine birden çok kural → en sıkı seviye. Levotiroksin: FDA etiketi §7.9 (soya, ceviz, greyfurt) taslak.
"""
import pytest

from src.medical_knowledge import medication_rules
from src.medical_knowledge.medication_rules import (
    MedicationFoodRule, highest_severity, kural_taslak_mi, match_rules, taslak_ilac_mi,
)
from src.medical_knowledge.provenance import get_rule_provenance
from src.medical_knowledge.safety_checker import check_medication_food_safety
from src.messages import TASLAK_KURAL_NOTU
from src.quality.besin_karari import DIKKAT, EMIN_DEGIL, KISIT_YOK, KACIN, besin_karari
from src.quality.food_constraints import resolve_food_constraints
from src.rules.registry import load_medications_unified

ONAYLI_KURAL = "levothyroxine-absorption-timing:v2"
SOYA_KURALI = "levothyroxine-soy-absorption:v1"  # Görev 41: Hüsna Gökçel form madde 7 ile ONAYLI
TASLAK_KURALLAR = {
    "levothyroxine-walnut-absorption:v1": "ceviz",
    "levothyroxine-grapefruit-absorption:v1": "greyfurt suyu",
}


def _karar(ilac: str, besin: str):
    return besin_karari(resolve_food_constraints({"ilaclar": [ilac]}), [ilac], [], besin)


def _yapay_kurallar(monkeypatch, kurallar: list[MedicationFoodRule], taslaklar: set[str]):
    monkeypatch.setattr(medication_rules, "load_high_risk_medication_rules",
                        lambda: {"version": "test", "rules": kurallar})
    gercek = get_rule_provenance
    monkeypatch.setattr(medication_rules, "get_rule_provenance",
                        lambda rid: {"onaylayan": None} if rid in taslaklar
                        else ({"onaylayan": "Dyt. Test Fixture"} if rid.startswith("yapay") else gercek(rid)))


def _kural(rid: str, seviye: str, terim: str = "elma") -> MedicationFoodRule:
    return MedicationFoodRule(rule_id=rid, medication="yapay", aliases=[], risk_terms=[terim],
                              severity=seviye, explanation=f"{rid} açıklaması")


# --- Satır 1: eşleşen ONAYLI kural → seviyesi (taslak notu yok) -------------------------------------
def test_eslesen_onayli_kural_seviyesini_verir():
    assert not kural_taslak_mi(ONAYLI_KURAL)
    kart = _karar("levotiroksin", "süt")
    assert kart.karar == DIKKAT and ONAYLI_KURAL in kart.kural_kimlikleri
    assert TASLAK_KURAL_NOTU not in kart.gerekce


# --- Satır 2: eşleşen TASLAK kural → seviyesi + "uzman onayı bekliyor" notu ---------------------------
@pytest.mark.parametrize("kural,besin", TASLAK_KURALLAR.items())
def test_eslesen_taslak_kural_seviyesini_verir_ve_not_dusar(kural, besin):
    assert kural_taslak_mi(kural) and get_rule_provenance(kural)["onaylayan"] is None
    kart = _karar("levotiroksin", besin)
    assert kart.karar == DIKKAT and kural in kart.kural_kimlikleri
    assert TASLAK_KURAL_NOTU in kart.gerekce
    assert check_medication_food_safety(["levotiroksin"], besin)["severity"] == "caution"


def test_taslak_kural_onaylaninca_not_kalkar(monkeypatch):
    gercek = get_rule_provenance
    monkeypatch.setattr(medication_rules, "get_rule_provenance",
                        lambda rid: {**gercek(rid), "onaylayan": "Dyt. Test Fixture"}
                        if rid == "levothyroxine-walnut-absorption:v1" else gercek(rid))
    kart = _karar("levotiroksin", "ceviz")
    assert kart.karar == DIKKAT and TASLAK_KURAL_NOTU not in kart.gerekce


# --- Satır 3: taslak ONAYLI kuralın kararını asla yumuşatmaz (her iki sırada) -------------------------
@pytest.mark.parametrize("sira", [("yapay-onayli", "yapay-taslak"), ("yapay-taslak", "yapay-onayli")])
def test_taslak_onayli_kurali_yumusatmaz(monkeypatch, sira):
    kurallar = {"yapay-onayli": _kural("yapay-onayli", "avoid"), "yapay-taslak": _kural("yapay-taslak", "caution")}
    _yapay_kurallar(monkeypatch, [kurallar[k] for k in sira], {"yapay-taslak"})
    eslesen = match_rules(["yapay"], "elma")
    assert {m["rule_id"] for m in eslesen} == {"yapay-onayli", "yapay-taslak"}
    assert highest_severity([m["severity"] for m in eslesen]) == "avoid"


def test_taslak_onayli_kurali_yumusatmaz_gercek_veri():
    """Gerçek veri: onaylı kuralın (süt, caution) ve taslağın (ceviz) aynı metinde birlikte eşleşmesi seviyeyi düşürmez."""
    sonuc = check_medication_food_safety(["levotiroksin"], "süt ve ceviz")
    assert {r["rule_id"] for r in sonuc["matched_rules"]} == {ONAYLI_KURAL, "levothyroxine-walnut-absorption:v1"}
    assert sonuc["severity"] == "caution"
    assert _karar("levotiroksin", "yoğurt").karar == DIKKAT  # onaylı kural taslakların varlığından etkilenmez


# --- Satır 4: eşleşme yok + en az bir onaylı kural → mevcut onaylı davranış ---------------------------
@pytest.mark.parametrize("besin", ["pirinç", "kahve", "elma", "tavuk"])
def test_karisik_ilacta_eslesmeyen_besin_onayli_davranis(besin):
    assert not taslak_ilac_mi("levotiroksin")
    sonuc = check_medication_food_safety(["levotiroksin"], besin)
    assert sonuc["severity"] == "safe" and not sonuc["taslak_kapsam_disi"]
    assert _karar("levotiroksin", besin).karar == KISIT_YOK


# --- Satır 5: eşleşme yok + tüm kurallar taslak → "Emin değilim" (26-2b aynen) -----------------------
def test_tum_kurallar_taslaksa_eslesmeyen_besin_emin_degilim():
    assert taslak_ilac_mi("lityum")
    kart = _karar("lityum", "pirinç")
    assert kart.karar == EMIN_DEGIL and "medication:taslak_kapsam_disi" in kart.kural_kimlikleri
    assert check_medication_food_safety(["lityum"], "pirinç")["severity"] == "unknown"


# --- Satır 6: aynı besine birden fazla kural → en sıkı seviye ----------------------------------------
@pytest.mark.parametrize("seviyeler,beklenen", [
    (("caution", "avoid", "caution"), "avoid"), (("caution", "caution"), "caution"), (("avoid", "caution"), "avoid")])
def test_ayni_besine_birden_cok_kural_en_siki(monkeypatch, seviyeler, beklenen):
    kurallar = [_kural(f"yapay-{i}", s) for i, s in enumerate(seviyeler)]
    _yapay_kurallar(monkeypatch, kurallar, {f"yapay-{i}" for i in range(0, len(seviyeler), 2)})
    eslesen = match_rules(["yapay"], "elma")
    assert len(eslesen) == len(seviyeler)
    assert highest_severity([m["severity"] for m in eslesen]) == beklenen


def test_ayni_besine_birden_cok_gercek_kural():
    sonuc = check_medication_food_safety(["levotiroksin"], "cevizli yoğurt")
    assert {r["rule_id"] for r in sonuc["matched_rules"]} == {ONAYLI_KURAL, "levothyroxine-walnut-absorption:v1"}
    assert sonuc["severity"] == "caution"


# --- Kısmen onaylı ilaç artık yasak değil, ama durum açık ve kural bazında tutarlı ---------------------
def test_kismen_onayli_ilac_kural_bazinda_tutarli():
    kismen = []
    for ilac in load_medications_unified()["medications"]:
        durumlar = [kural_taslak_mi(i["message_key"]) for i in ilac["interactions"] if i["severity"] != "info"]
        dar_haric = [kural_taslak_mi(i["message_key"]) or (get_rule_provenance(i["message_key"]) or {}).get("kapsam") == "dar"
                     for i in ilac["interactions"] if i["severity"] != "info"]
        assert taslak_ilac_mi(ilac["id"]) == (bool(dar_haric) and all(dar_haric)), ilac["id"]  # dar kapsam ilacı onaylı yapmaz
        if len(set(durumlar)) > 1:
            kismen.append(ilac["id"])
    # yeni kısmen onaylı ilaç bilinçli (Hüsna formuna) eklenmeli; ramipril/spironolakton: form madde 2 (dar kapsam, Görev 41)
    assert sorted(kismen) == ["levothyroxine", "ramipril", "spironolactone"]


# --- Levotiroksin kuralları: kaynak ve kapsam -----------------------------------------------------------
def test_levotiroksin_taslak_kurallari_kaynak_ve_isaretli():
    for kural in TASLAK_KURALLAR:
        kayit = get_rule_provenance(kural)
        assert kayit["onaylayan"] is None and kayit["durum"] == "taslak_diyetisyen_onayi_bekliyor"
        assert kayit["source_id"] == "levothyroxine_fda" and kayit["pages"] == [13]
        assert kayit["kaynak_sha256_dogrulandi"] == kayit["sha256"].upper()
        assert kayit["yorumlanan_terimler"], kural  # yorumlanan terimler işaretli


@pytest.mark.parametrize("besin", ["soya unu", "soya", "cevizli kek", "ceviz ezmesi", "greyfurt", "greyfurt suyu", "greyfurtu"])
def test_levotiroksin_taslak_terimleri_eslesir(besin):
    assert _karar("levotiroksin", besin).karar == DIKKAT


@pytest.mark.parametrize("besin", ["kahve", "türk kahvesi", "espresso", "badem", "fındık"])
def test_levotiroksin_kahve_ve_alakasiz_kuralsiz(besin):
    """Kahve etikette YOK: kural yazılmaz (kanıtsız kural eklenmez)."""
    sonuc = check_medication_food_safety(["levotiroksin"], besin)
    assert sonuc["matched_rules"] == [] and sonuc["severity"] == "safe"


def test_levotiroksin_avoid_degil():
    for besin in TASLAK_KURALLAR.values():
        assert _karar("levotiroksin", besin).karar != KACIN


def test_karisik_ilacta_eslesmeyen_besin_kartinda_onay_degildir_notu_kalir():
    """Onaylı kural eşleşmeyen besinde 'kısıt yok' çıkar, ama kart bunun onay olmadığını söylemeye devam eder."""
    from src.quality.besin_karari import KISIT_YOK_NOTU

    sonuc = check_medication_food_safety(["levotiroksin"], "kahve")
    assert sonuc["severity"] == "safe" and not sonuc["needs_professional_review"]
    kart = _karar("levotiroksin", "kahve")
    assert kart.karar == KISIT_YOK and KISIT_YOK_NOTU in kart.gerekce and "onay değildir" in KISIT_YOK_NOTU


def test_soya_kurali_husna_onayli_madde_7_gevsemedi_41():
    """M7: taslak soya kuralı onaylandı; seviye Dikkat AYNEN, yalnız taslak notu düşer. Ceviz/greyfurt taslak KALIR."""
    kayit = get_rule_provenance(SOYA_KURALI)
    assert kayit["onaylayan"] == "Hüsna Gökçel (diyetisyen), 2026-10-30, form madde 7"
    assert kayit["onay_kaynagi"] == "husna_2026-10-30" and not kural_taslak_mi(SOYA_KURALI)
    kart = _karar("levotiroksin", "soya unu")
    assert kart.karar == DIKKAT and SOYA_KURALI in kart.kural_kimlikleri and TASLAK_KURAL_NOTU not in kart.gerekce
    assert check_medication_food_safety(["levotiroksin"], "soya unu")["severity"] == "caution"
    assert all(kural_taslak_mi(k) for k in TASLAK_KURALLAR)


def test_dar_kapsamli_onay_ilaci_genel_onayli_yapmaz_gevseme_yok_41():
    """M2: ramipril/spironolakton'da yalnız kuru kayısı/muz onaylı (dar). Eşleşmeyen besin hâlâ 'Emin değilim' (gevşeme yok)."""
    for ilac in ("ramipril", "spironolakton"):
        assert taslak_ilac_mi(ilac)
        assert _karar(ilac, "pirinç").karar == EMIN_DEGIL
        kart = _karar(ilac, "kuru kayısı")
        assert kart.karar == DIKKAT and TASLAK_KURAL_NOTU not in kart.gerekce
    kayit = get_rule_provenance("ramipril-potassium-rich-foods:v1")
    assert kayit["onaylayan"] == "Hüsna Gökçel (diyetisyen), 2026-10-30, form madde 2" and kayit["kapsam"] == "dar"
