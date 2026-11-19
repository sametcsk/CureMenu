"""Haftalık özet ve sinyal. MESAJ ÜRETMEZ: yalnız sayılar ve sinyaller (ileride CureBot nazik soru sorabilsin diye)."""
from __future__ import annotations

from typing import Any

from src.budget.durum import DILIMLER

TEKRARLAYAN_ASIM_ESIGI = 3  # taslak: bir haftada >= 3 gün aşım "tekrarlayan"; diyetisyen onayı bekliyor
MIN_VERI_GUNU = 3
# Taslak (diyetisyen onayı bekliyor): aşım günlerinin >= 2'sinde, bilinen tüketimin >= %50'si tek dilimdeyse "yoğun dilim".
DILIM_MIN_ASIM_GUNU = 2
DILIM_YOGUNLUK_ESIGI = 0.5


def _sodyum_gunu(g: dict[str, Any], veri_var: bool) -> dict[str, Any]:
    """Günün sodyumu: bilinen toplam (bilinen kalem yoksa None, 0 DEĞİL) + alt sınır + bilinmiyor bayrağı."""
    t = g["tuketilen"]
    bilinen_var = any(k.get("sodyum_mg") is not None for k in t["kalemler"])
    return {
        "sodyum_mg": t["sodyum_mg"] if veri_var and bilinen_var else None,
        "sodyum_alt_sinir_mg": g["sodyum_asimi"]["alt_sinir_mg"] if veri_var else None,
        "sodyum_bilinmiyor": (not veri_var) or bool(t["sodyum_bilinmeyen_kalem"]),
        "sodyum_asim": g["sodyum_asimi"]["durum"] if veri_var else None,
    }


def _dilim_sinyali(gunler: list[dict[str, Any]], alan: str) -> dict[str, Any]:
    """Aşım günlerinde bilinen tüketimin öğün dilimlerine payı. Yalnız sayısal; metin üretmez."""
    toplam = {d: 0.0 for d in (*DILIMLER, "bilinmiyor")}
    for g in gunler:
        for d in toplam:
            toplam[d] += g["dilimler"][d][alan]
    genel = sum(toplam.values())
    pay = {d: (round(v / genel, 3) if genel else None) for d, v in toplam.items()}
    aday = max(DILIMLER, key=lambda d: toplam[d])
    yogun = (aday if len(gunler) >= DILIM_MIN_ASIM_GUNU and genel and toplam[aday] / genel >= DILIM_YOGUNLUK_ESIGI
             else None)
    return {"asim_gunu": len(gunler), "pay": pay, "yogun_dilim": yogun}


def haftalik_ozet(gunler: list[dict[str, Any]]) -> dict[str, Any]:
    """`gunler`: son 7 gün; her biri gunluk_durum çıktısı. Veri olmayan günler ortalamaya girmez."""
    veri = [g for g in gunler if g["tuketilen"]["kalemler"]]
    kcal_asim_gunleri = [g for g in veri if (g["asim"]["kalori"] or 0) > 0]
    # Sodyum aşımı yalnız KESİN olduğunda sayılır (alt sınır bile üst sınırı aşıyor); "bilinmiyor" aşım değildir.
    sodyum_asim_gunleri = [g for g in veri if g["sodyum_asimi"]["durum"] == "kesin"]
    kcal_asim, sodyum_asim = len(kcal_asim_gunleri), len(sodyum_asim_gunleri)
    ort_kalori = round(sum(g["tuketilen"]["kalori"] for g in veri) / len(veri), 1) if veri else None
    hedef = next((g["hedef"]["kcal"] for g in gunler if g["hedef"]["kcal"] is not None), None)
    sapma = round((ort_kalori - hedef) / hedef * 100, 1) if ort_kalori is not None and hedef else None
    return {
        "gun_sayisi": len(gunler),
        "veri_gunu": len(veri),
        "ortalama_kalori": ort_kalori,
        "hedef_kalori": hedef,
        "sapma_yuzdesi": sapma,
        "kalori_asim_gunu": kcal_asim,
        "sodyum_asim_gunu": sodyum_asim,
        "sodyum_ust_mg": next((g["hedef"]["sodyum_mg_ust"]["deger"] for g in gunler
                               if g["hedef"]["sodyum_mg_ust"]["deger"] is not None), None),
        # Bilinmeyen kalemli günlerin toplamı ALT SINIRDIR; ortalama da bu yüzden alt sınır olabilir.
        "alt_sinir": any(g["tuketilen"]["alt_sinir"] for g in veri),
        "yaklasik": any(g["tuketilen"]["yaklasik"] for g in veri),
        "gunler": [{"tarih": g["tarih"], "veri_var": bool(g["tuketilen"]["kalemler"]), "kalori": g["tuketilen"]["kalori"],
                    "yaklasik": g["tuketilen"]["yaklasik"],
                    "asim_kalori": g["asim"]["kalori"], "asim_sodyum_mg": g["asim"]["sodyum_mg"],
                    **_sodyum_gunu(g, bool(g["tuketilen"]["kalemler"]))} for g in gunler],
        "sinyal": {
            "tekrarlayan_asim": len(veri) >= MIN_VERI_GUNU and max(kcal_asim, sodyum_asim) >= TEKRARLAYAN_ASIM_ESIGI,
            "dilim": {"kalori": _dilim_sinyali(kcal_asim_gunleri, "kalori"),
                      "sodyum": _dilim_sinyali(sodyum_asim_gunleri, "sodyum_mg")},
        },
    }
