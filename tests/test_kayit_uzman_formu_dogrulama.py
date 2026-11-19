"""`expert_form` kanıt sınıfındaki kurallar PDF `source_id` yerine uzman formu kaydıyla doğrulanır (fail-closed).

Geçmek için: uzman_onaylari kaydı var + form dosyası var + sha256 kayıtla aynı + kural `approved`.
Onay kaydı UYDURULMAZ: `pending` ya da formda adıyla kapsanmayan kural doğrulamadan geçmez.
"""
import copy
import json
from pathlib import Path

import pytest

from scripts.sync_clinical_evidence import DEFAULT_REGISTRY, PROJECT_ROOT, validate_registry_structure

ONAYLI = ("warfarin-vitamin-k-supplement:v1", "warfarin-fish-oil:v1")
BEKLEYEN = "lithium-caffeine-intake:v1"


@pytest.fixture()
def kayit():
    return json.loads(Path(DEFAULT_REGISTRY).read_text(encoding="utf-8"))


def _kural_sorunlari(kayit, kural_id, kok=PROJECT_ROOT):
    return [s for s in validate_registry_structure(kayit, kok=kok) if s.startswith(f"{kural_id}:")]


@pytest.mark.parametrize("kural_id", ONAYLI)
def test_onayli_uzman_formu_kurali_source_id_olmadan_gecer(kayit, kural_id):
    assert _kural_sorunlari(kayit, kural_id) == []


def test_onay_bekleyen_uzman_formu_kurali_gecmez(kayit):
    sorunlar = _kural_sorunlari(kayit, BEKLEYEN)
    assert any("not approved" in s for s in sorunlar), sorunlar


def test_form_hash_uyusmazsa_gecmez(kayit):
    k = copy.deepcopy(kayit)
    k["uzman_onaylari"]["husna_2026-10-30"]["sha256"] = "0" * 64
    assert any("sha256" in s for s in _kural_sorunlari(k, ONAYLI[0]))


def test_form_dosyasi_yoksa_gecmez(kayit, tmp_path):
    assert any("file missing" in s for s in _kural_sorunlari(kayit, ONAYLI[0], kok=tmp_path))


def test_bilinmeyen_onay_kaynagi_gecmez(kayit):
    k = copy.deepcopy(kayit)
    k["rules"][ONAYLI[0]]["uzman_formu"]["onay_kaynagi"] = "yok_boyle_bir_kayit"
    assert any("unknown uzman_onaylari" in s for s in _kural_sorunlari(k, ONAYLI[0]))


def test_expert_form_olmayan_kural_hala_source_id_ister(kayit):
    k = copy.deepcopy(kayit)
    kural_id = next(i for i, r in k["rules"].items() if r.get("evidence_class") == "regulatory_label")
    k["rules"][kural_id].pop("source_id")
    assert any("unknown source_id" in s for s in _kural_sorunlari(k, kural_id))
