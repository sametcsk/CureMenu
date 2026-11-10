"""İlaç adlarının Türkçe yazımları ve TR markaları, İngilizce karşılığıyla aynı kuralları tetikler (M1).

İki bağımsız ad eşleme yolu var: normalizer sözlüğü (check_medication_food_safety — menü,
plan, araçlar) ve src/rules/medication_food.yaml (profile_matches_medication — hazır
yanıtlar). Yalnız ad eşlemesi eklenir; kural içeriği (şiddet, besin listesi) değişmez.
"""
import json
from datetime import date
from pathlib import Path

import pytest

from src.medical_knowledge.normalizer import canonical_medication_name
from src.medical_knowledge.safety_checker import check_medication_food_safety
from src.rules.registry import load_medication_food_registry, profile_matches_medication

BESIN = "ıspanak, greyfurt, alkol, süt, yoğurt, kalsiyum, sucuk, tiramin"
PROVENANS = Path(__file__).resolve().parents[1] / "data" / "catalog_decisions.provenance.json"


@pytest.fixture(autouse=True)
def _bioportal_kapali(monkeypatch):
    monkeypatch.delenv("BIOPORTAL_API_KEY", raising=False)


def _kurallar(ilac: str) -> set[str]:
    return {r["rule_id"] for r in check_medication_food_safety([ilac], BESIN)["matched_rules"]}


@pytest.mark.parametrize(
    ("turkce", "ingilizce"),
    [
        ("varfarin", "warfarin"),
        ("Varfarin sodyum 5 mg", "warfarin"),
        ("Levotiron", "levothyroxine"),
        ("Ciproxin", "ciprofloxacin"),
        ("Zyvoxid", "linezolid"),
        ("MAO inhibitörleri", "MAO inhibitörü"),
        ("monoamin oksidaz inhibitörleri", "monoamin oksidaz inhibitörü"),
        ("fenelzin", "MAO inhibitörü"),  # sınıf eşlemesi, provenansta kayıtlı
    ],
)
def test_turkce_yazim_ilac_besin_kurallarini_tetikler(turkce, ingilizce):
    beklenen = _kurallar(ingilizce)
    assert beklenen, ingilizce
    assert _kurallar(turkce) == beklenen


@pytest.mark.parametrize(("turkce", "ingilizce"), [("varfarin", "warfarin"), ("Levotiron", "levotiroksin")])
def test_turkce_yazim_hazir_yanit_eslesmesini_tetikler(turkce, ingilizce):
    for kayit in load_medication_food_registry()["rules"]:
        ilac = kayit["medication"]
        assert profile_matches_medication([turkce], ilac) == profile_matches_medication([ingilizce], ilac), ilac


def _provenans() -> dict:
    return json.loads(PROVENANS.read_text(encoding="utf-8"))


@pytest.mark.parametrize("ilac", ["fenelzin", "klaritromisin", "digoksin", "lisinopril"])
def test_farkli_etken_madde_mevcut_kurala_eslenmez(ilac):
    # Ad eşlemesi yalnız aynı etken madde içindir. Farklı etken maddeyi bir kurala
    # bağlamak klinik karardır: yalnız provenansta kayıtlı bir sınıf eşlemesiyle izinli.
    sinif_eslemeleri = {
        karar["alias"]: karar["kanonik"]
        for karar in _provenans()["decisions"]
        if karar["tur"] == "ilac_sinif_eslemesi"
    }
    if ilac in sinif_eslemeleri:
        assert canonical_medication_name(ilac) == sinif_eslemeleri[ilac]
    else:
        assert canonical_medication_name(ilac) is None


def test_provenans_kayitlari_eslemeyle_tutarli():
    kayit = _provenans()
    assert kayit["schema_version"] == "catalog_decisions:v1"
    assert kayit["decisions"]
    degerler = kayit["alan_degerleri"]
    for karar in kayit["decisions"]:
        assert karar["onaylayan"] == "kurucu"
        if karar["yon"] == "gevsetme":  # Görev 44: gevşetme kararı kendi onay türünü taşır, geçici kısıtlama değildir
            assert karar["onay_turu"] == "kurucu_karari" and karar["uzman_onayi"] == "onaylandi"
            continue
        assert karar["onay_turu"] == "gecici_kisitlama"
        assert karar["uzman_onayi"] in degerler["uzman_onayi"]
        assert karar["gerekli_uzman"] in degerler["gerekli_uzman"]
        assert karar["tur"] in degerler["tur"]
        assert karar["yon"] == "kisitlama"
        date.fromisoformat(karar["tarih"])
        # Sınıf eşlemesi (farklı etken madde) ilaç-besin konusudur: eczacı onayı gerekir.
        if karar["tur"] == "ilac_sinif_eslemesi":
            assert karar["gerekli_uzman"] == "klinik_eczaci"
        # Alan eşlemeleri (tur=alan_eslemesi) tests/test_capraz_alan_gluten.py'de doğrulanır.
        if karar["tur"].startswith("ilac_"):
            assert canonical_medication_name(karar["alias"]) == karar["kanonik"], karar["alias"]


def test_simvastatin_kendi_kimligine_eslenir_atorvastatine_degil():
    # Görev 26-3: simvastatin artık kendi (taslak) kuralıyla tanınır; atorvastatin kuralına bağlanmaz.
    assert canonical_medication_name("simvastatin") == "simvastatin"
    assert canonical_medication_name("Zocor") == "simvastatin"
