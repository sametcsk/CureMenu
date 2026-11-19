"""`expert_form` kanıt sınıfındaki kurallar PDF `source_id` yerine uzman formu kaydıyla doğrulanır (fail-closed).

Geçmek için: uzman_onaylari kaydı var + form dosyası var + sha256 kayıtla aynı + kural `approved`.
Onay kaydı UYDURULMAZ: `pending` ya da formda adıyla kapsanmayan kural doğrulamadan geçmez.
"""
import copy
import json
from pathlib import Path

import pytest

from scripts.sync_clinical_evidence import (
    DEFAULT_REGISTRY,
    PROJECT_ROOT,
    validate_registry_structure,
    validate_registry_with_warnings,
)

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


def test_onay_bekleyen_kural_hata_degil_uyari_uretir_ve_silinmez(kayit):
    """pending/taslak kural kayıtta KALIR; sync'i düşürmez, uyarı verir (kurucu kararı 19 Kas 2026)."""
    assert BEKLEYEN in kayit["rules"]
    assert _kural_sorunlari(kayit, BEKLEYEN) == []
    sorunlar, uyarilar = validate_registry_with_warnings(kayit)
    assert not any(s.startswith(f"{BEKLEYEN}:") for s in sorunlar)
    assert any(u.startswith(f"{BEKLEYEN}:") and "not approved" in u for u in uyarilar), uyarilar


def test_bekleyen_kuralin_bozuk_formu_da_yalniz_uyaridir(kayit):
    k = copy.deepcopy(kayit)
    k["uzman_onaylari"]["husna_toplu_2026-11-08"]["sha256"] = "0" * 64
    sorunlar, uyarilar = validate_registry_with_warnings(k)
    assert not any(s.startswith(f"{BEKLEYEN}:") for s in sorunlar)
    assert any(u.startswith(f"{BEKLEYEN}:") and "sha256" in u for u in uyarilar)


def test_onayli_kuralin_gecersiz_kaynagi_yine_hatadir_fail_closed(kayit):
    k = copy.deepcopy(kayit)
    k["rules"][ONAYLI[0]]["uzman_formu"]["onay_kaynagi"] = "yok_boyle_bir_kayit"
    sorunlar, uyarilar = validate_registry_with_warnings(k)
    assert any(s.startswith(f"{ONAYLI[0]}:") for s in sorunlar)
    assert not any(u.startswith(f"{ONAYLI[0]}:") for u in uyarilar)


def _mini_kayit(durum):
    return {
        "schema_version": "clinical_evidence_registry:v1", "clinical_review_required": True, "collection": "deneme",
        "sources": {}, "uzman_onaylari": {},
        "rules": {"r-uzman:v1": {"evidence_class": "expert_form", "evidence_summary": "x", "verification_status": "v",
                                  "clinical_review_status": durum, "uzman_formu": {"onay_kaynagi": "yok"}}},
    }


@pytest.mark.parametrize("durum,beklenen_durum,uyari_var", [("pending", "passed", True), ("approved", "failed", False)])
def test_sync_evidence_bekleyende_devam_onaylida_durur(tmp_path, monkeypatch, durum, beklenen_durum, uyari_var):
    from scripts.sync_clinical_evidence import sync_evidence
    import src.ingest_rag as ingest

    cagrilar = []
    monkeypatch.setattr(ingest, "build_collection", lambda *a, **k: cagrilar.append(k) or {"persisted_count": 0})
    kayit_yolu = tmp_path / "kayit.json"
    kayit_yolu.write_text(json.dumps(_mini_kayit(durum)), encoding="utf-8")
    rapor = sync_evidence(registry_path=kayit_yolu, source_dir=tmp_path, report_path=tmp_path / "r.json",
                          rule_path=tmp_path / "yok.json", rebuild=True)
    assert rapor["status"] == beklenen_durum
    assert bool(rapor["warnings"]) is uyari_var
    assert bool(cagrilar) is (beklenen_durum == "passed")  # approved + geçersiz kaynak: yeniden kurulum HİÇ başlamaz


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
