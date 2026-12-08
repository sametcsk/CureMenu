"""Resmi kaynak PDF'lerinin doğrulanması için ortak yardımcı.

`data/rag_candidates/` `.gitignore`'dadır: 14 resmi kaynak PDF'i yalnız kurucunun makinesinde durur, temiz checkout'ta
(CI) yoktur. Doğrulayıcı (`validate_rule_provenance(verify_files=True)`) eksik dosyayı "source file missing" sayar.

`mevcut_kaynaklari_dogrula` var olan her dosyayı tam doğrular (PDF imzası, SHA-256, sayfa sayısı...) ve yalnız
GERÇEKTEN eksik olan dosyaların "source file missing" bulgusunu ayıklar. Başka hiçbir bulgu ayıklanmaz; yani kayıt
tutarlılığı (kural → kaynak → sayfa, uzman onayı, form özeti) her ortamda tam denetlenir. Tüm dosyaların varlığını
isteyen sıkı sürüm yerelde `tum_kaynaklar_yerelde` koşuluyla koşan testlerde kalır.
"""
from __future__ import annotations

from src.medical_knowledge.provenance import (
    OFFICIAL_SOURCE_DIR,
    load_evidence_registry,
    validate_rule_provenance,
)


def eksik_kaynak_kimlikleri() -> set[str]:
    kaynaklar = load_evidence_registry().get("sources") or {}
    return {
        kimlik for kimlik, kaynak in kaynaklar.items()
        if not (OFFICIAL_SOURCE_DIR / str(kaynak.get("filename"))).is_file()
    }


def tum_kaynaklar_yerelde() -> bool:
    return not eksik_kaynak_kimlikleri()


def mevcut_kaynaklari_dogrula() -> list[str]:
    eksik = {f"{kimlik}: source file missing" for kimlik in eksik_kaynak_kimlikleri()}
    return [bulgu for bulgu in validate_rule_provenance(verify_files=True) if bulgu not in eksik]
