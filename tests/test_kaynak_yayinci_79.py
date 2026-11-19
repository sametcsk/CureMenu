"""Görev 79 Adım B: KAYNAK_YAYINCI_IZINLI. Boşken bugünkü davranış; doluyken yalnız izinli yayıncı kurulur, izinli kaynaklarda katılık aynı."""
from __future__ import annotations

import json
from pathlib import Path

from scripts.sync_clinical_evidence import sync_evidence
from src.config import Settings, yayinci_izinli_mi
from src.ingest_rag import DEFAULT_EVIDENCE_REGISTRY_PATH, load_evidence_registry

KAYIT = json.loads(DEFAULT_EVIDENCE_REGISTRY_PATH.read_text(encoding="utf-8"))["sources"]


def test_yayinci_izinli_mi_eslesme():
    assert yayinci_izinli_mi("FDA", "") is True
    assert yayinci_izinli_mi("FDA", "FDA") is True
    assert yayinci_izinli_mi("fda", " FDA ") is True
    assert yayinci_izinli_mi("KDIGO", "FDA") is False
    assert yayinci_izinli_mi("TEMD (Türkiye Endokrinoloji ve Metabolizma Derneği)", "FDA") is False
    assert yayinci_izinli_mi("TEMD (Türkiye Endokrinoloji ve Metabolizma Derneği)", "FDA,TEMD") is True
    assert yayinci_izinli_mi("T.C. Sağlık Bakanlığı, Kronik Böbrek Hastalığı Klinik Protokolü", "FDA") is False
    assert yayinci_izinli_mi("", "FDA") is False


def test_ayar_varsayilani_bos():
    assert Settings.model_fields["KAYNAK_YAYINCI_IZINLI"].default == ""


def test_kayit_yukleyici_bos_ayarda_hepsini_verir_fda_ayarinda_yalniz_fda():
    _, _, hepsi = load_evidence_registry(DEFAULT_EVIDENCE_REGISTRY_PATH)
    _, _, fda = load_evidence_registry(DEFAULT_EVIDENCE_REGISTRY_PATH, yayinci_izinli="FDA")
    assert len(hepsi) == len(KAYIT)
    assert 0 < len(fda) < len(hepsi)
    assert {kaynak["authority"] for kaynak in fda.values()} == {"FDA"}


def test_sync_evidence_filtreli_yalniz_izinli_kaynaklari_denetler(tmp_path: Path):
    bos = tmp_path / "bos"
    bos.mkdir()
    tum = sync_evidence(source_dir=bos, report_path=tmp_path / "a.json")
    fda = sync_evidence(source_dir=bos, report_path=tmp_path / "b.json", yayinci_izinli="FDA")
    fda_kimlikleri = {k for k, v in KAYIT.items() if v["authority"] == "FDA"}
    assert set(tum["sources"]) == set(KAYIT)
    assert set(fda["sources"]) == fda_kimlikleri


def test_sync_evidence_izinli_kaynakta_katilik_ayni(tmp_path: Path):
    """PDF yoksa izinli (FDA) kaynak için hata yine üretilir; filtre izinli kümeyi gevşetmez."""
    bos = tmp_path / "bos"
    bos.mkdir()
    rapor = sync_evidence(source_dir=bos, report_path=tmp_path / "r.json", yayinci_izinli="FDA")
    assert rapor["status"] == "failed"
    assert rapor["issues"]
    sorunlu_kaynaklar = {i.split(":")[0] for i in rapor["issues"] if i.split(":")[0] in KAYIT}
    fda_kimlikleri = {k for k, v in KAYIT.items() if v["authority"] == "FDA"}
    assert sorunlu_kaynaklar and sorunlu_kaynaklar <= fda_kimlikleri


def test_ready_kaynak_dosyalarina_bagli_degil():
    """Ölçüm: /ready kayıt denetimi dosya doğrulamadan çalışır, kuruluma bağlı değil; yalnız Chroma sayısı bakar."""
    import inspect

    from src import readiness

    kaynak = inspect.getsource(readiness._check_registry)
    assert "verify_files=False" in kaynak
