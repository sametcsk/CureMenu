"""Mimari kapı (yama v3): klinik/kural VERİSİ dosyaları kapı kapalıyken Write/Edit ile değiştirilemez.

Hook'u alt süreç olarak çalıştırır (Claude Code'un gönderdiği JSON biçimiyle); Windows mutlak yolu dahil.
"""
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[1]
HOOK = KOK / ".claude" / "hooks" / "architecture_gate.py"
KAPI = KOK / ".claude" / "architecture_gate.json"

KORUNAN = [
    "data/clinical_evidence_registry.json",
    "data/catalog_decisions.provenance.json",
    "data/ilac_dipnotlari.json",
    "data/klinik_onay/husna_2026-10-30.xlsx",
    "data/klinik_onay/yeni_form.xlsx",
    "data/migration_backups/pre0012_verified_recipes.json",
    "data/rag_candidates/official/fda_warfarin_coumadin_2017.pdf",
    "data/rag_knowledge_catalog.json",
    "data/rag_source_policy.json",
    "data/standart_yemekler.json",
    "data/yemek_eslemeleri.json",
    "data/ingredient_nutrition_map.json",
    "data/ingredient_nutrition_map.provenance.json",
    "data/core_foods_usda_sr_legacy.csv",
    "data/core_foods_usda_sr_legacy.provenance.json",
    "data/malzeme_es_anlamlilari.json",
    "data/malzeme_esleme_kararlari.csv",
    "data/malzeme_sodyum_belirsiz.json",
]
SERBEST = [
    "data/estimated_price_bands.json",
    "data/foods.json",
    "data/golden_dataset.json",
    "data/eval/golden_dataset_v1.json",
    "data/klinik_onay/README.md",          # .md hiçbir zaman kapıya takılmaz
    "tests/test_x.py",
    "docs/x.md",
]


def _hook(yol: str, arac: str = "Edit") -> bool:
    """True = hook ENGELLEDİ (deny)."""
    sonuc = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps({"tool_name": arac, "tool_input": {"file_path": yol}}),
        capture_output=True, text=True, encoding="utf-8", cwd=KOK,
    )
    return '"deny"' in sonuc.stdout


@pytest.fixture(autouse=True)
def kapi_kapali():
    """Gerçek kapı dosyası varsa dokunma: test yalnız kapı KAPALIYKEN anlamlıdır."""
    if KAPI.exists():
        pytest.skip("kapı dosyası mevcut (açık olabilir); kapıyı --close ile kapatıp yeniden koş")


@pytest.mark.parametrize("rel", KORUNAN)
@pytest.mark.parametrize("arac", ["Edit", "Write"])
def test_klinik_veri_kapi_kapaliyken_engellenir(rel, arac):
    assert _hook(rel, arac)
    assert _hook(str(KOK / rel.replace("/", "\\")), arac)  # Windows mutlak yol
    assert _hook(str(KOK / rel), arac)


@pytest.mark.parametrize("rel", SERBEST)
def test_klinik_olmayan_veri_ve_belgeler_serbest(rel):
    assert not _hook(rel)


def test_mevcut_koruma_degismedi():
    assert _hook("src/rules/daily_limits.py") and _hook("src/quality/besin_karari.py")
    assert _hook("src/database.py") and _hook("requirements.txt")
    assert not _hook("src/routers/chat.py")  # mevcut modül içi düzenleme serbest (yeni dosya değil)


def test_onayli_yol_gecici_olarak_acilir(tmp_path):
    """--approve çıktısının biçimi: yalnız onaylanan yol/dizin açılır, komşu veri kapalı kalır."""
    KAPI.write_text(json.dumps({
        "paths": ["data/klinik_onay"],
        "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(),
    }), encoding="utf-8")
    try:
        assert not _hook("data/klinik_onay/yeni_form.xlsx")
        assert _hook("data/clinical_evidence_registry.json")
    finally:
        KAPI.unlink(missing_ok=True)
