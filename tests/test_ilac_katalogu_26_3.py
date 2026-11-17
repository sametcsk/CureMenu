"""Görev 26-3 parti 2: losartan, valsartan, kolşisin, simvastatin, takrolimus, siklosporin, allopürinol taslak kuralları.

Her kural: tetiklenen + tetiklenmeyen + eşleşmeyen besin ("Emin değilim"). Yalnız sıkılaştırır; kaynak yoksa kural yok.
"""
import re

import pytest


@pytest.fixture(autouse=True)
def _hibrit_kapali(monkeypatch):
    """Görev 74: bu dosya KAPALI (bugünkü) davranışı kilitler; hibrit açık davranışı tests/test_hibrit_74.py'dedir."""
    from src.config import settings

    monkeypatch.setattr(settings, "HIBRIT_KATMAN", False)


from src.medical_knowledge.medication_rules import match_rules, rules_for_medication, taslak_ilac_mi
from src.medical_knowledge.normalizer import canonical_medication_name, normalize_text
from src.medical_knowledge.provenance import get_rule_provenance, load_evidence_registry
from src.medical_knowledge.safety_checker import check_medication_food_safety
from src.quality.besin_karari import DIKKAT, EMIN_DEGIL, KACIN, besin_karari
from src.quality.food_constraints import resolve_food_constraints
from src.rules.registry import load_medications_unified

YENI_ILACLAR = ["losartan", "valsartan", "colchicine", "simvastatin", "tacrolimus", "cyclosporine", "allopurinol"]
YENI_KURALLAR = {
    "losartan": "losartan-potassium-salt-substitute:v1",
    "valsartan": "valsartan-potassium-salt-substitute:v1",
    "colchicine": "colchicine-grapefruit:v1",
    "simvastatin": "simvastatin-grapefruit-juice:v1",
    "tacrolimus": "tacrolimus-grapefruit:v1",
    "cyclosporine": "cyclosporine-grapefruit:v1",
    "allopurinol": "allopurinol-alcohol-cns:v1",
}


# Görev 26-3b: etiketi "kaçının / should be avoided / should not be consumed" diyen greyfurt kuralları avoid (taslak).
AVOID_ILACLAR = {"colchicine", "simvastatin", "tacrolimus", "cyclosporine"}


def _beklenen_seviye(ilac: str) -> str:
    return "avoid" if canonical_medication_name(ilac) in AVOID_ILACLAR else "caution"


def _karar(ilac: str, besin: str):
    fc = resolve_food_constraints({"ilaclar": [ilac]})
    return besin_karari(fc, [ilac], [], besin)


@pytest.mark.parametrize(
    "yazim,beklenen",
    [
        ("losartan", "losartan"), ("Cozaar 50 mg", "losartan"), ("valsartan", "valsartan"), ("Diovan", "valsartan"),
        ("kolşisin", "colchicine"), ("KOLSİSİN", "colchicine"), ("Colcrys", "colchicine"), ("simvastatin", "simvastatin"),
        ("Zocor", "simvastatin"), ("takrolimus", "tacrolimus"), ("Prograf", "tacrolimus"), ("siklosporin", "cyclosporine"),
        ("Neoral", "cyclosporine"), ("allopürinol", "allopurinol"), ("Zyloprim", "allopurinol"),
    ],
)
def test_taninan_ilaclar(yazim, beklenen):
    assert canonical_medication_name(yazim) == beklenen


@pytest.mark.parametrize(
    "yazim",
    ["Co-Diovan", "losartan+hct", "losartan ve amlodipin", "valsartan hct", "kolşisin ve allopürinol", "Cozaar Plus", "statin"],
)
def test_kombinasyon_ve_sinif_sozcugu_taninmaz(yazim):
    assert canonical_medication_name(yazim) is None


@pytest.mark.parametrize("yazim", ["Losacar", "Valsacor", "Colchicum Dispert", "Sandimmun", "Advagraf"])
def test_dogrulanmamis_marka_taninmaz_ve_emin_degilim(yazim):
    """Yalnız etikette doğrulanan marka/etken adı tanınır; Türkçe marka adayları onay formunda (eczacı doğrulaması)."""
    assert canonical_medication_name(yazim) is None
    assert check_medication_food_safety([yazim], "pirinç")["severity"] == "unknown"


@pytest.mark.parametrize(
    "ilac,tetikleyen",
    [
        ("losartan", "tuz ikamesi"), ("losartan", "potasyum takviyesi"), ("valsartan", "potasyumlu tuz ikamesi"),
        ("valsartan", "potasyum klorür"), ("kolşisin", "greyfurt suyu"), ("simvastatin", "greyfurtlu salata"),
        ("takrolimus", "grapefruit"), ("siklosporin", "greyfurt"), ("allopürinol", "şarap"), ("allopürinol", "bira"),
    ],
)
def test_taslak_kural_tetiklenir(ilac, tetikleyen):
    sonuc = check_medication_food_safety([ilac], tetikleyen)
    assert sonuc["severity"] == _beklenen_seviye(ilac)
    assert YENI_KURALLAR[canonical_medication_name(ilac)] in {r["rule_id"] for r in sonuc["matched_rules"]}
    assert _karar(ilac, tetikleyen).karar == (KACIN if _beklenen_seviye(ilac) == "avoid" else DIKKAT)


@pytest.mark.parametrize("ilac", ["losartan", "valsartan", "kolşisin", "simvastatin", "takrolimus", "siklosporin", "allopürinol"])
@pytest.mark.parametrize("besin", ["pirinç", "portakal", "muz", "yoğurt", "turşu"])
def test_eslesmeyen_besin_emin_degilim_guvenli_degil(ilac, besin):
    """Taslak ilaç: kuralın yokluğu onay değildir. Yüksek-K/sodyum besin dahil hiçbir eşleşmeyen besin 'safe' olmaz."""
    sonuc = check_medication_food_safety([ilac], besin)
    assert sonuc["severity"] == "unknown" and sonuc["needs_professional_review"] is True
    assert sonuc["taslak_kapsam_disi"]
    kart = _karar(ilac, besin)
    assert kart.karar == EMIN_DEGIL
    assert "medication:taslak_kapsam_disi" in kart.kural_kimlikleri


@pytest.mark.parametrize(
    "ilac,baska_ilacin_terimi",
    [("losartan", "greyfurt"), ("valsartan", "şarap"), ("kolşisin", "şarap"), ("kolşisin", "tuz ikamesi"),
     ("simvastatin", "potasyum takviyesi"), ("takrolimus", "bira"), ("siklosporin", "tuz ikamesi"), ("allopürinol", "greyfurt")],
)
def test_kural_yalniz_kaynaktaki_terimlerde_calisir(ilac, baska_ilacin_terimi):
    """Başka ilacın etiketindeki terim bu ilaca taşınmaz (kaynak yoksa kural yok)."""
    assert not match_rules([canonical_medication_name(ilac)], baska_ilacin_terimi)
    assert check_medication_food_safety([ilac], baska_ilacin_terimi)["severity"] == "unknown"


def test_karisik_liste_eslesen_dikkat_digeri_emin_degilim():
    fc = resolve_food_constraints({"ilaclar": ["allopürinol", "losartan"]})
    kart = besin_karari(fc, ["allopürinol", "losartan"], [], "şarap")
    assert kart.karar == EMIN_DEGIL  # losartan bu besinde kapsam dışı: "Dikkat" onu maskelememeli
    assert "allopurinol-alcohol-cns:v1" in kart.kural_kimlikleri


def test_karisik_liste_avoid_eslesmesi_kacin_der():
    fc = resolve_food_constraints({"ilaclar": ["takrolimus", "losartan"]})
    kart = besin_karari(fc, ["takrolimus", "losartan"], [], "greyfurt suyu")
    assert kart.karar == KACIN and "tacrolimus-grapefruit:v1" in kart.kural_kimlikleri


def test_yedi_ilac_taslak_sayilir():
    assert all(taslak_ilac_mi(i) for i in YENI_ILACLAR)


def test_kurallar_yalniz_caution_ve_provenansta_onaysiz_ve_kaynakli():
    kurallar = {i["message_key"]: (m["id"], i) for m in load_medications_unified()["medications"] for i in m["interactions"]}
    kayit_defteri = load_evidence_registry()
    for ilac, rid in YENI_KURALLAR.items():
        ilac_id, kural = kurallar[rid]
        assert ilac_id == ilac and kural["severity"] == _beklenen_seviye(ilac)
        if ilac in AVOID_ILACLAR:  # etiket: avoid → kural: avoid (taslak); etiket ifadesi alıntı-özet olarak provenansta
            assert get_rule_provenance(rid)["etiket_seviyesi"] == "avoid"
            assert get_rule_provenance(rid)["etiket_ifadesi_alinti_ozet"]
        kayit = get_rule_provenance(rid)
        if ilac == "simvastatin":  # Görev 44: simvastatin taslak KALIR (Hüsna kaynağa tekrar bakacak)
            assert kayit["durum"] == "taslak_diyetisyen_onayi_bekliyor"
            assert kayit["onaylayan"] is None and kayit["clinical_review_status"] == "pending"
        else:  # Hüsna onayladı (2026-11-08); klinik eczacı onayı bekleniyor
            assert kayit["durum"] == "diyetisyen_onayli_eczaci_bekliyor"
            assert kayit["onaylayan"].startswith("Hüsna Gökçel (diyetisyen), 2026-11-08, form madde")
            assert kayit["eczaci_onayi_bekliyor"] is True
        assert kayit["authority"] == "FDA" and re.fullmatch(r"[0-9A-F]{64}", kayit["sha256"])
        assert kayit["source_url"].startswith("https://dailymed.nlm.nih.gov/")
        kaynak = kayit_defteri["sources"][kayit["source_id"]]
        assert kaynak["yayin_tarihi"] and kaynak["indirme_tarihi"] and kaynak["dailymed_setid"]
        assert set(kayit["pages"]) <= set(kaynak["included_pages"])


def test_her_terim_etikette_gecen_ya_da_yorumlanan_diye_isaretli():
    """Uydurma/yorumlanan terim sessiz kalmaz: kuralın her terimi yorumlanan_terimler'de açıklanmış olmalı."""
    kurallar = {i["message_key"]: i for m in load_medications_unified()["medications"] for i in m["interactions"]}
    for rid in YENI_KURALLAR.values():
        terimler = {normalize_text(t) for t in kurallar[rid]["ingredients"]}
        isaretli = {normalize_text(t): a for t, a in get_rule_provenance(rid)["yorumlanan_terimler"].items()}
        assert terimler == set(isaretli), rid
        assert all(len(a) > 10 for a in isaretli.values())


def test_greyfurt_meyvesi_simvastatinde_yorum_olarak_isaretli():
    aciklama = get_rule_provenance("simvastatin-grapefruit-juice:v1")["yorumlanan_terimler"]["greyfurt"]
    assert "yorumlan" in aciklama and "juice" in aciklama


def test_levotiroksin_onayli_kural_degismedi_taslaklar_eklendi():
    """Görev 36: soya/ceviz/greyfurt taslak kural olarak eklendi; onaylı zamanlama kuralı aynen durur, ilaç hâlâ 'taslak ilaç' değil."""
    assert [r.rule_id for r in rules_for_medication("levothyroxine")] == [
        "levothyroxine-absorption-timing:v2", "levothyroxine-soy-absorption:v1",
        "levothyroxine-walnut-absorption:v1", "levothyroxine-fiber-absorption:v1",
        "levothyroxine-grapefruit-absorption:v1"]  # Görev 44: lif kuralı eklendi
    assert taslak_ilac_mi("levotiroksin")  # Görev 74: anahtarsız zamanlama kuralı taslak sayılır
    assert not match_rules(["levothyroxine"], "kahve")  # kahve etikette yok: kural yazılmaz
    kayit = load_evidence_registry()["kural_bulunamayan_ilaclar"]["levothyroxine_soya_ceviz_greyfurt"]
    assert kayit["durum"].startswith("uygulandi") and kayit["sayfalar"] == [13]


def test_kural_bulunamayan_ilaclar_aranan_kaynaklari_tasir():
    kayitlar = load_evidence_registry()["kural_bulunamayan_ilaclar"]
    assert kayitlar["metformin_alkol"]["kural"] == "metformin-excess-alcohol:v2"
    for kaynak in kayitlar["allopurinol_besin"]["aranan_kaynaklar"]:
        assert re.fullmatch(r"[0-9A-F]{64}", kaynak["sha256"]) and kaynak["dailymed_setid"] and kaynak["yayin_tarihi"]
        assert kaynak["bulgu"]


def test_ilac_kural_surumu_v5():
    from src.governance.version_registry import get_component_versions
    assert get_component_versions()["medication_rules"] == "medication_rules:v9"
    assert load_medications_unified()["version"] == "medication_rules:v9"


@pytest.mark.parametrize("rid", sorted(YENI_KURALLAR.values()))
def test_alinti_sayfalarinda_kaynagin_arama_terimi_gecer(rid):
    """Sayfa numarası kayması (örn. §7.1 başlığı bir sayfada, gövdesi sonrakinde) sessiz kalmaz."""
    import fitz

    from src.medical_knowledge.provenance import OFFICIAL_SOURCE_DIR

    kayit = get_rule_provenance(rid)
    kaynak = load_evidence_registry()["sources"][kayit["source_id"]]
    with fitz.open(OFFICIAL_SOURCE_DIR / kaynak["filename"]) as pdf:
        metin = " ".join(" ".join(pdf[s - 1].get_text("text").split()) for s in kayit["pages"]).casefold()
    assert any(t.casefold() in metin for t in kaynak["discovery_terms"]), rid
