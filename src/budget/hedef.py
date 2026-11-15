"""Günlük hedef: kalori (metabolik motor) + sodyum/şeker/potasyum sınırları (sabit tablo, diyetisyen önceliği)."""
from __future__ import annotations

from typing import Any

from src.messages import (
    BUTCE_POTASYUM_SINIR_BELIRLENMEDI, BUTCE_SINIR_DIYETISYEN, BUTCE_SINIR_DURUM_ADLARI,
    BUTCE_SINIR_GENEL, BUTCE_SINIR_HASTALIK, BUTCE_SINIR_HASTALIK_ADLARI, HEDEF_ENGEL_METINLERI, hedef_engel_metni,
)
from src.quality.metabolic import ENGEL_BIYOMETRI_ONAYSIZ, KaloriSinirlari, hesapla_metabolik_hedef
from src.rules.daily_limits import KAYNAK_DIYETISYEN, gunluk_sinirlari_coz, hastalik_kodlari, katla, yukle_gunluk_sinirlar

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


def sinir_kaynak_etiketi(alan: str, sinir: dict[str, Any], eslesen: list[str]) -> dict[str, Any] | None:
    """Sınırın kaynağı: hangi hastalık(lar) + durum (taslak / onaylı / diyetisyen). Sınır yoksa None.

    Aynı en sıkı değeri birden çok hastalık veriyorsa hepsi adlandırılır (yalnız birini söylemek eksik olurdu).
    Şekerde tablo yüzdesi saklanır; eşitlik o yüzdeyle aranır."""
    tur = sinir.get("kaynak_turu")
    if tur is None:
        return None
    if tur == KAYNAK_DIYETISYEN:
        return {"durum": "diyetisyen", "hastaliklar": [], "metin": BUTCE_SINIR_DIYETISYEN}
    durum = "taslak" if sinir.get("taslak") else "onayli"
    if not tur.startswith("hastalik:"):
        return {"durum": durum, "hastaliklar": [], "metin": BUTCE_SINIR_GENEL.format(durum=BUTCE_SINIR_DURUM_ADLARI[durum])}
    tablo_alani = "eklenmis_seker_kcal_yuzdesi" if alan == "eklenmis_seker_g_ust" else alan
    hedef_deger = sinir["kalori_yuzdesi"] if alan == "eklenmis_seker_g_ust" else sinir["deger"]
    tablo = yukle_gunluk_sinirlar()["hastaliklar"]
    kodlar = [k for k in eslesen if (tablo.get(k) or {}).get(tablo_alani) and tablo[k][tablo_alani]["deger"] == hedef_deger]
    kodlar = kodlar or [tur.split(":", 1)[1]]
    adlar = [BUTCE_SINIR_HASTALIK_ADLARI.get(k, k) for k in kodlar]
    return {"durum": durum, "hastaliklar": kodlar,
            "metin": BUTCE_SINIR_HASTALIK.format(hastaliklar=", ".join(adlar), durum=BUTCE_SINIR_DURUM_ADLARI[durum])}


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
    # Görev 74 (a): mesaj engel kodundan (profil hedef kartıyla aynı metin); eylem yalnız kullanıcının giderebileceği engelde.
    kcal_mesaj = None if kcal is not None else hedef_engel_metni(metabolik.engel_nedenleri)
    kcal_eylem = "profil_guncelle" if kcal is None and kcal_mesaj == HEDEF_ENGEL_METINLERI[ENGEL_BIYOMETRI_ONAYSIZ] else None
    limitler = gunluk_sinirlari_coz(uye.get("hastaliklar") or [], kcal, override)
    for alan in ("sodyum_mg_ust", "eklenmis_seker_g_ust", "potasyum_mg_ust"):
        limitler[alan]["kaynak_etiketi"] = sinir_kaynak_etiketi(alan, limitler[alan], limitler["eslesen_hastaliklar"])
    return {
        "kcal": kcal,
        "kcal_belirlendi": kcal is not None,
        "kcal_mesaj": kcal_mesaj,
        "kcal_eylem": kcal_eylem,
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
