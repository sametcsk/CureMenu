"""Görev 26-2 Faz A: ilaç tanıma tek kaynak + yalnız sıkılaştıran taslak kurallar."""

import pytest

from src.ilac_etkilesim import YAYGIN_ILACLAR
from tests.kaynak_pdf_yardimci import mevcut_kaynaklari_dogrula, tum_kaynaklar_yerelde
from src.medical_knowledge.normalizer import LOCAL_MEDICATION_ALIASES, canonical_medication_name
from src.medical_knowledge.provenance import get_rule_provenance, validate_rule_provenance
from src.medical_knowledge.safety_checker import check_medication_food_safety
from src.rules.registry import load_medications_unified

YENI_KURALLAR = {
    "ramipril-potassium-salt-substitute:v1",
    "spironolactone-potassium-rich-foods:v1",
    "lithium-sodium-intake-consistency:v1",
}


@pytest.mark.parametrize(
    "yazim,beklenen",
    [
        ("ramipril", "ramipril"), ("Altace 5 mg", "ramipril"),
        ("spironolakton", "spironolactone"), ("LİTYUM", "lithium"), ("Aldactone", "spironolactone"),
        ("lityum", "lithium"), ("varfarin", "warfarin"), ("fenelzin", "linezolid"),
    ],
)
def test_taninan_ilaclar(yazim, beklenen):
    assert canonical_medication_name(yazim) == beklenen


@pytest.mark.parametrize("yazim", ["Co-Diovan", "Delix Plus", "ramipril+hct", "ramiprill", "ramipril ve amlodipin", "ramipril aldactone", "statin", "insülin direnci"])
def test_kombinasyon_yazim_hatasi_ve_sinif_sozcugu_taninmaz(yazim):
    assert canonical_medication_name(yazim) is None


@pytest.mark.parametrize("ilac", ["lisinopril", "amlodipin", "omeprazol", "Co-Diovan"])
def test_kuralsiz_ilac_bilinmeyen_kalir_ve_kisit_yok_demez(ilac):
    sonuc = check_medication_food_safety([ilac], "pilav")
    assert sonuc["severity"] == "unknown"
    assert "kayıtlı kısıt bulunmadı" not in sonuc["explanation"].casefold()
    assert sonuc["needs_professional_review"] is True


@pytest.mark.parametrize(
    "ilac,tetikleyen,tetiklemeyen,kural",
    [
        ("ramipril", "tuz ikamesi", "pilav", "ramipril-potassium-salt-substitute:v1"),
        ("spironolakton", "muz", "pilav", "spironolactone-potassium-rich-foods:v1"),
        ("spironolakton", "potasyum takviyesi", "yoğurt", "spironolactone-potassium-rich-foods:v1"),
        ("lityum", "tuzsuz diyet", "pilav", "lithium-sodium-intake-consistency:v1"),
    ],
)
def test_taslak_kural_tetiklenir_ve_tetiklenmez(ilac, tetikleyen, tetiklemeyen, kural):
    tetik = check_medication_food_safety([ilac], tetikleyen)
    # Görev 44: spironolakton kuralı Kaçın (Hüsna, form madde 2); diğerleri Dikkat.
    assert tetik["severity"] == ("avoid" if ilac == "spironolakton" else "caution")
    assert kural in {r["rule_id"] for r in tetik["matched_rules"]}
    # Taslak ilaç: eşleşmeyen besin "safe" değil "unknown" (Görev 26-2b; kuralın yokluğu onay değildir).
    assert check_medication_food_safety([ilac], tetiklemeyen)["severity"] == "unknown"


def test_taslak_kurallar_yalniz_caution_ve_provenansta_onaysiz():
    kurallar = {
        i["message_key"]: i
        for m in load_medications_unified()["medications"] for i in m["interactions"]
    }
    for rid in YENI_KURALLAR:
        assert kurallar[rid]["severity"] == ("avoid" if rid.startswith("spironolactone") else "caution")
        kayit = get_rule_provenance(rid)
        # Görev 44: Hüsna onayladı (2026-11-08); klinik eczacı onayı bekleniyor (kapsam açılmaz).
        assert kayit["durum"] == "diyetisyen_onayli_eczaci_bekliyor"
        assert kayit["onaylayan"].startswith("Hüsna Gökçel (diyetisyen), 2026-11-08, form madde")
        assert kayit["eczaci_onayi_bekliyor"] is True
        assert kayit["authority"] == "FDA" and kayit["sha256"]


def test_resmi_kaynak_dosyalari_dogrulanir():
    # Gitignore'daki resmi PDF'ler CI'da yok: var olanlar tam doğrulanır, yalnız eksik dosya bulgusu ayıklanır.
    assert mevcut_kaynaklari_dogrula() == []


@pytest.mark.skipif(not tum_kaynaklar_yerelde(), reason="resmi kaynak PDF'leri yalnız yerelde (data/rag_candidates/ gitignore)")
def test_resmi_kaynak_dosyalari_hepsi_yerelde_dogrulanir():
    assert validate_rule_provenance(verify_files=True) == []


def test_tanima_tek_kaynak_json_names():
    beklenen = set()
    for med in load_medications_unified()["medications"]:
        beklenen.update({med["id"], *(n.casefold() for n in med["names"])})
    assert set(YAYGIN_ILACLAR) == {m["id"] for m in load_medications_unified()["medications"]}
    assert set(LOCAL_MEDICATION_ALIASES.values()) == set(YAYGIN_ILACLAR)
    assert "statin" not in LOCAL_MEDICATION_ALIASES
