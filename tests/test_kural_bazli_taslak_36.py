"""Görev 36: taslak/onaylı karar KURAL bazında (test_kismen_onayli_ilac_yok yerine).

Semantik: eşleşen onaylı kural → seviyesi · eşleşen taslak kural → seviyesi, yalnız sıkılaştırır, kartta not ·
eşleşme yok + en az bir onaylı kural → onaylı davranış · eşleşme yok + tüm kurallar taslak → "Emin değilim" ·
aynı besine birden çok kural → en sıkı seviye. Levotiroksin: FDA etiketi §7.9 (soya, ceviz, greyfurt) taslak.
"""
import pytest


@pytest.fixture(autouse=True)
def _hibrit_kapali(monkeypatch):
    """Görev 74: bu dosya KAPALI (bugünkü) davranışı kilitler; hibrit açık davranışı tests/test_hibrit_74.py'dedir."""
    from src.config import settings

    monkeypatch.setattr(settings, "HIBRIT_KATMAN", False)


from src.medical_knowledge import medication_rules
from src.medical_knowledge.medication_rules import (
    MedicationFoodRule, highest_severity, kapsam_onayli_mi, kural_taslak_mi, match_rules, taslak_ilac_mi,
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
    # Görev 74 (kurucu kararı): anahtarsız zamanlama kuralı artık TASLAK sayılır; onaylı eşleşme örneği Hüsna onaylı soya kuralı.
    assert kural_taslak_mi(ONAYLI_KURAL) and not kural_taslak_mi(SOYA_KURALI)
    kart = _karar("levotiroksin", "soya unu")
    assert kart.karar == DIKKAT and SOYA_KURALI in kart.kural_kimlikleri
    assert TASLAK_KURAL_NOTU not in kart.gerekce


# --- Satır 2: eşleşen TASLAK kural → seviyesi + "uzman onayı bekliyor" notu ---------------------------
@pytest.mark.parametrize("kural,besin", TASLAK_KURALLAR.items())
def test_eslesen_taslak_kural_seviyesini_verir_ve_not_dusar(monkeypatch, kural, besin):
    # Görev 44: gerçek veride ceviz/greyfurt artık Hüsna onaylı; mekanizma sahte taslak durumuyla sınanır.
    gercek = get_rule_provenance
    monkeypatch.setattr(medication_rules, "get_rule_provenance",
                        lambda rid: {**gercek(rid), "onaylayan": None} if rid == kural else gercek(rid))
    assert kural_taslak_mi(kural)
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
    # Görev 74: zamanlama kuralı anahtarsızdı (kapsam açıyordu); taslak sayılınca levotiroksin kapalı modda "Emin değilim".
    assert taslak_ilac_mi("levotiroksin")
    sonuc = check_medication_food_safety(["levotiroksin"], besin)
    assert sonuc["severity"] == "unknown" and sonuc["taslak_kapsam_disi"]
    assert _karar("levotiroksin", besin).karar == EMIN_DEGIL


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
        kapsamsiz = [not kapsam_onayli_mi(i["message_key"]) for i in ilac["interactions"] if i["severity"] != "info"]
        # Görev 44: ilaç kapsamı, taslak YA DA eczacı onayı bekleyen kurallarla kapalı kalır (G1).
        assert taslak_ilac_mi(ilac["id"]) == (bool(kapsamsiz) and all(kapsamsiz)), ilac["id"]
        if len(set(durumlar)) > 1:
            kismen.append(ilac["id"])
    # Görev 74: anahtarsız kurallar taslak sayıldı; kısmen onaylı ilaçlar bunlar (onay kaydı uydurulmadı).
    assert set(kismen) == {"warfarin", "levothyroxine"}  # yeni kısmen onaylı ilaç bilinçli (Hüsna formuna) eklenmeli


# --- Levotiroksin kuralları: kaynak ve kapsam -----------------------------------------------------------
def test_levotiroksin_taslak_kurallari_kaynak_ve_isaretli():
    for kural in TASLAK_KURALLAR:
        kayit = get_rule_provenance(kural)
        assert kayit["onaylayan"].startswith("Hüsna Gökçel (diyetisyen), 2026-11-08, form madde")
        assert kayit["durum"] == "diyetisyen_onayli_eczaci_bekliyor" and kayit["eczaci_onayi_bekliyor"] is True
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
    assert sonuc["matched_rules"] == [] and sonuc["severity"] == "unknown"  # Görev 74: ilaç taslak → eşleşmeyen besin bilinmiyor


def test_levotiroksin_avoid_degil():
    for besin in TASLAK_KURALLAR.values():
        assert _karar("levotiroksin", besin).karar != KACIN


def test_karisik_ilacta_eslesmeyen_besin_kartinda_onay_degildir_notu_kalir():
    """Görev 74: levotiroksin artık tam onaylı kapsam açmıyor; eşleşmeyen besinde kapalı modda "Emin değilim" + uzman onayı notu."""
    sonuc = check_medication_food_safety(["levotiroksin"], "kahve")
    assert sonuc["severity"] == "unknown" and sonuc["needs_professional_review"]
    kart = _karar("levotiroksin", "kahve")
    assert kart.karar == EMIN_DEGIL and "medication:taslak_kapsam_disi" in kart.kural_kimlikleri


def test_soya_kurali_husna_onayli_madde_7_gevsemedi_41():
    """M7: taslak soya kuralı onaylandı; seviye Dikkat AYNEN, yalnız taslak notu düşer. Ceviz/greyfurt taslak KALIR."""
    kayit = get_rule_provenance(SOYA_KURALI)
    assert kayit["onaylayan"] == "Hüsna Gökçel (diyetisyen), 2026-10-30, form madde 7"
    assert kayit["onay_kaynagi"] == "husna_2026-10-30" and not kural_taslak_mi(SOYA_KURALI)
    kart = _karar("levotiroksin", "soya unu")
    assert kart.karar == DIKKAT and SOYA_KURALI in kart.kural_kimlikleri and TASLAK_KURAL_NOTU not in kart.gerekce
    assert check_medication_food_safety(["levotiroksin"], "soya unu")["severity"] == "caution"
    assert not any(kural_taslak_mi(k) for k in TASLAK_KURALLAR)  # Görev 44: ceviz/greyfurt de onaylandı

