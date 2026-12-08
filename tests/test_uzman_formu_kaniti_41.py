"""Görev 41: `uzman_formu` kanıt türü (M11-M13, varfarin) — doğrulayıcı ve kural davranışı."""
import copy

import pytest

from src.medical_knowledge import provenance
from tests.kaynak_pdf_yardimci import mevcut_kaynaklari_dogrula, tum_kaynaklar_yerelde
from src.medical_knowledge.medication_rules import kural_taslak_mi, taslak_ilac_mi
from src.medical_knowledge.provenance import get_rule_provenance, validate_rule_provenance
from src.medical_knowledge.safety_checker import check_medication_food_safety

HUSNA = "Hüsna Gökçel (diyetisyen), 2026-10-30, form madde "
KURALLAR = {
    "warfarin-vitamin-k-supplement:v1": (11, "caution", "k vitamini takviyesi"),
    "warfarin-fish-oil:v1": (12, "caution", "balık yağı"),
    "warfarin-st-johns-wort:v1": (13, "avoid", "sarı kantaron"),
}


def test_gercek_kayit_form_hash_dahil_gecerli():
    # Gitignore'daki resmi PDF'ler CI'da yok: var olanlar tam doğrulanır, yalnız eksik dosya bulgusu ayıklanır.
    assert mevcut_kaynaklari_dogrula() == []


@pytest.mark.skipif(not tum_kaynaklar_yerelde(), reason="resmi kaynak PDF'leri yalnız yerelde (data/rag_candidates/ gitignore)")
def test_gercek_kayit_tum_kaynak_dosyalariyla_gecerli():
    assert validate_rule_provenance(verify_files=True) == []


@pytest.mark.parametrize("kural,bilgi", KURALLAR.items())
def test_kural_onayli_ve_madde_no_dogru(kural, bilgi):
    madde, seviye, besin = bilgi
    kayit = get_rule_provenance(kural)
    assert kayit["onaylayan"] == HUSNA + str(madde) and kayit["uzman_formu"]["madde"] == madde
    assert not kural_taslak_mi(kural)
    sonuc = check_medication_food_safety(["varfarin"], besin)
    assert kural in {r["rule_id"] for r in sonuc["matched_rules"]} and sonuc["severity"] == seviye
    assert not taslak_ilac_mi("varfarin")  # genel onaylı v2 duruyor: eşleşmeyen besin davranışı değişmez


def test_balik_yagi_yalniz_uzman_formu_sarı_kantaron_cift_kanit():
    assert not get_rule_provenance("warfarin-fish-oil:v1").get("source_id")
    kantaron = get_rule_provenance("warfarin-st-johns-wort:v1")
    assert kantaron["source_id"] == "warfarin_fda" and kantaron["pages"] == [16] and kantaron["uzman_formu"]["madde"] == 13


def test_v2_dokunulmadi_ve_onay_alani_almadi():
    v2 = get_rule_provenance("warfarin-vitamin-k-consistency:v2")
    assert "onaylayan" not in v2 and "uzman_formu" not in v2 and v2["pages"] == [16]


def test_k_vitamini_besin_terimi_yeni_kurala_girmez():
    sonuc = check_medication_food_safety(["varfarin"], "ıspanak")
    assert {r["rule_id"] for r in sonuc["matched_rules"]} == {"warfarin-vitamin-k-consistency:v2"}


def _bozuk(monkeypatch, degistir):
    kayit = copy.deepcopy(provenance.load_evidence_registry())
    degistir(kayit)
    monkeypatch.setattr(provenance, "load_evidence_registry", lambda: kayit)
    monkeypatch.setattr(provenance, "load_rule_provenance", lambda: {
        "rules": {k: {**v} for k, v in kayit["rules"].items()}, "last_source_check": kayit["last_source_check"],
        "clinical_review_required": True, "sources": kayit["sources"]})
    return validate_rule_provenance(verify_files=True)


@pytest.mark.parametrize("ad,degistir,beklenen", [
    ("form_blogu_yok_pdf_de_yok", lambda k: k["rules"]["warfarin-fish-oil:v1"].pop("uzman_formu"), "missing"),
    ("madde_aralik_disi", lambda k: k["rules"]["warfarin-fish-oil:v1"]["uzman_formu"].update(madde=28), "invalid madde"),
    ("madde_no_onaylayanda_yok", lambda k: k["rules"]["warfarin-fish-oil:v1"]["uzman_formu"].update(onaylayan="Hüsna"), "onaylayan"),
    ("tarih_farkli", lambda k: k["rules"]["warfarin-fish-oil:v1"]["uzman_formu"].update(tarih="2026-10-31"), "tarih"),
    ("bilinmeyen_form", lambda k: k["rules"]["warfarin-fish-oil:v1"]["uzman_formu"].update(onay_kaynagi="yok"), "unknown onay_kaynagi"),
    ("hash_uyusmaz", lambda k: k["uzman_onaylari"]["husna_2026-10-30"].update(sha256="0" * 64), "hash mismatch"),
    ("hash_yok", lambda k: k["uzman_onaylari"]["husna_2026-10-30"].pop("sha256"), "no sha256"),
])
def test_dogrulayici_bozuk_uzman_formunu_reddeder(monkeypatch, ad, degistir, beklenen):
    sorunlar = _bozuk(monkeypatch, degistir)
    assert any(beklenen in s for s in sorunlar), (ad, sorunlar)
