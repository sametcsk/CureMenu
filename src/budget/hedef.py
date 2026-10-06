"""Günlük hedef: kalori (metabolik motor) + sodyum/şeker/potasyum sınırları (sabit tablo, diyetisyen önceliği)."""
from __future__ import annotations

from typing import Any

from src.messages import BUTCE_KALORI_HEDEFI_BELIRLENMEDI, BUTCE_POTASYUM_SINIR_BELIRLENMEDI
from src.quality.metabolic import KaloriSinirlari, hesapla_metabolik_hedef
from src.rules.daily_limits import gunluk_sinirlari_coz, hastalik_kodlari, katla

# Hipoglisemi riski taşıyan ilaç terimleri (insülin, sülfonilüre, glinid; marka adları dahil). Diyabet + bunlardan biri
# varsa yemek küçültme/hafifletme ÖNERİLMEZ (kural motorunda bu ilaçlar için porsiyon kuralı yok; klinik veto).
_HIPOGLISEMI_ILACLARI = (
    "insulin", "lantus", "novorapid", "humalog", "tresiba", "levemir", "glimepirid", "amaryl", "gliklazid", "diamicron",
    "glibenklamid", "glipizid", "repaglinid", "nateglinid",
)


def _hipoglisemi_riski(uye: dict[str, Any]) -> bool:
    if "diabetes" not in hastalik_kodlari(uye.get("hastaliklar") or []):
        return False
    return any(t in katla(ilac) for ilac in uye.get("ilaclar") or [] for t in _HIPOGLISEMI_ILACLARI)


def gunluk_hedef(
    uye: dict[str, Any],
    sinirlar: KaloriSinirlari,
    override: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Bir kişinin günlük hedefi.

    `uye`: profil üyesinin `model_dump(mode="json")` sözlüğü. Kalori hesaplanamıyorsa (ör. böbrek yetmezliği
    beyanı, gebelik, <18 yaş) `kcal=None` olur ve "belirlenmedi" mesajı döner; kalori ASLA uydurulmaz.
    Sodyum sınırı kalori hedefinden bağımsızdır ve yine verilir.
    """
    metabolik = hesapla_metabolik_hedef(uye, sinirlar)
    kcal = metabolik.hedef_kcal if metabolik.hesaplanabilir else None
    limitler = gunluk_sinirlari_coz(uye.get("hastaliklar") or [], kcal, override)
    return {
        "kcal": kcal,
        "kcal_belirlendi": kcal is not None,
        "kcal_mesaj": None if kcal is not None else BUTCE_KALORI_HEDEFI_BELIRLENMEDI,
        "engel_nedenleri": list(metabolik.engel_nedenleri),
        "sodyum_mg_ust": limitler["sodyum_mg_ust"],
        "eklenmis_seker_g_ust": limitler["eklenmis_seker_g_ust"],
        "potasyum_mg_ust": limitler["potasyum_mg_ust"],
        "potasyum_mesaj": BUTCE_POTASYUM_SINIR_BELIRLENMEDI if limitler["potasyum_mg_ust"]["deger"] is None else None,
        "notlar": limitler["notlar"],
        "cozulemeyen_hastaliklar": limitler["cozulemeyen_hastaliklar"],
        "siniri_tanimsiz_hastaliklar": limitler["siniri_tanimsiz_hastaliklar"],
        "tablo_durumu": limitler["tablo_durumu"],
        "kucultme_engeli": "hipoglisemi_riskli_ilac" if _hipoglisemi_riski(uye) else None,
    }
