"""Haftalık özet ve sinyal. MESAJ ÜRETMEZ: yalnız sayılar ve bir bool sinyal (ileride CureBot nazik soru sorabilsin diye)."""
from __future__ import annotations

from typing import Any

TEKRARLAYAN_ASIM_ESIGI = 3  # taslak: bir haftada >= 3 gün aşım "tekrarlayan"; diyetisyen onayı bekliyor
MIN_VERI_GUNU = 3


def haftalik_ozet(gunler: list[dict[str, Any]]) -> dict[str, Any]:
    """`gunler`: son 7 gün; her biri gunluk_durum çıktısı. Veri olmayan günler ortalamaya girmez."""
    veri = [g for g in gunler if g["tuketilen"]["kalemler"]]
    kcal_asim = sum(1 for g in veri if (g["asim"]["kalori"] or 0) > 0)
    sodyum_asim = sum(1 for g in veri if (g["asim"]["sodyum_mg"] or 0) > 0)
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
        # Bilinmeyen kalemli günlerin toplamı ALT SINIRDIR; ortalama da bu yüzden alt sınır olabilir.
        "alt_sinir": any(g["tuketilen"]["alt_sinir"] for g in veri),
        "gunler": [{"tarih": g["tarih"], "veri_var": bool(g["tuketilen"]["kalemler"]), "kalori": g["tuketilen"]["kalori"],
                    "asim_kalori": g["asim"]["kalori"], "asim_sodyum_mg": g["asim"]["sodyum_mg"]} for g in gunler],
        "sinyal": {
            "tekrarlayan_asim": len(veri) >= MIN_VERI_GUNU and max(kcal_asim, sodyum_asim) >= TEKRARLAYAN_ASIM_ESIGI,
        },
    }
