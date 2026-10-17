"""Görev 30'a kadar dondurulmuş — Ürün değişmezi (CLAUDE.md): kullanıcı besin değeri girmez, bu modülü
tetikleyen giriş uçları 410. Silinmez; v2 `butce_ekle_onizle` ve Görev 30 plan dışı yeme akışı kullanır.

Atıştırmalık / plan dışı yeme etkisi ve ÖNERİ üretimi (deterministik, LLM'siz).

Sıra: (1) porsiyon küçült (orantılı, alt sınır %70) -> (2) daha hafif yemek -> (3) yalnız bilgi.
Hiçbir adım telafi/kısıtlama önermez; hiçbir değişiklik kullanıcı onaylamadan uygulanmaz.
Kalori hedefi yoksa (ör. KBH) porsiyon/yemek önerisi ÜRETİLMEZ: yalnız sodyum durumu ve bilgi döner.
"""
from __future__ import annotations

import math
from typing import Any, Callable

from src.db.budget import PORSIYON_ALT_SINIRI

AdayGetirici = Callable[[dict[str, Any]], "list[dict[str, Any]]"]


def _asagi_yuvarla(oran: float) -> float:
    return math.floor(oran * 100 + 1e-9) / 100


def _bilgi(neden: str, durum_sonrasi: dict[str, Any]) -> dict[str, Any]:
    return {"tur": "bilgi", "neden": neden, "degisiklikler": [], "durum_sonrasi": durum_sonrasi, "telafi_onerilmez": True,
            # Bilinmeyen değer varken toplamlar ALT SINIRDIR: "bütçe içinde" gibi güvence yalnız bilinen kısım içindir.
            "alt_sinir": bool(durum_sonrasi["sodyum_alt_sinir"] or durum_sonrasi["kalori_alt_sinir"])}


def _projeksiyon(durum: dict[str, Any], kalem: dict[str, Any]) -> tuple[float, float]:
    t, p = durum["tuketilen"], durum["planlanan_kalan"]
    return (
        t["kalori"] + p["kalori"] + (kalem.get("kalori") or 0.0),
        t["sodyum_mg"] + p["sodyum_mg"] + (kalem.get("sodyum_mg") or 0.0),
    )


def atistirmalik_etkisi(
    durum: dict[str, Any],
    kalem: dict[str, Any],
    aday_getir: AdayGetirici,
) -> dict[str, Any]:
    """`kalem` kabul edilirse günün durumu ve (gerekiyorsa) öneri. `durum`: `durum.gunluk_durum` çıktısı."""
    hedef = durum["hedef"]
    kcal = hedef["kcal"]
    sodyum_ust = hedef["sodyum_mg_ust"]["deger"]
    proj_k, proj_s = _projeksiyon(durum, kalem)
    snack_k, snack_s = kalem.get("kalori"), kalem.get("sodyum_mg")
    sonrasi = {
        "kalori": round(proj_k, 1) if kcal is not None and snack_k is not None else None,
        "sodyum_mg": round(proj_s, 1),
        # Bilinmeyen kalem varken toplamlar ALT SINIRDIR; bilinmiyor 0 sayılmaz.
        "sodyum_alt_sinir": bool(durum["tuketilen"]["sodyum_bilinmeyen_kalem"] or durum["planlanan_kalan"]["sodyum_bilinmeyen_ogun"]
                                 or snack_s is None),
        "kalori_alt_sinir": bool(durum["tuketilen"]["kalori_bilinmeyen_kalem"] or durum["planlanan_kalan"]["kalori_bilinmeyen_ogun"]),
        "hedef_kalori": kcal,
        "sodyum_mg_ust": sodyum_ust,
        "asim_kalori": None if kcal is None or snack_k is None else max(0.0, round(proj_k - kcal, 1)),
        "asim_sodyum_mg": None if sodyum_ust is None else max(0.0, round(proj_s - sodyum_ust, 1)),
    }
    if kcal is None:
        return _bilgi("kalori_hedefi_yok", sonrasi)
    if snack_k is None:
        return _bilgi("kalem_kalorisi_bilinmiyor", sonrasi)

    over_k = proj_k - kcal
    over_s = (proj_s - sodyum_ust) if sodyum_ust is not None else 0.0
    if over_k <= 0 and over_s <= 0:
        return _bilgi("butce_icinde_alt_sinir" if sonrasi["sodyum_alt_sinir"] or sonrasi["kalori_alt_sinir"] else "butce_icinde", sonrasi)
    if hedef.get("kucultme_engeli"):
        return _bilgi(hedef["kucultme_engeli"], sonrasi)  # hipoglisemi riskli ilaç: porsiyon küçültme/hafifletme önerilmez

    kalan = durum["planlanan_kalan"]["ogunler"]
    havuz = [o for o in kalan if o["dogrulanmis_tarif"] and (o["kalori"] is not None or o["sodyum_mg"] is not None)]
    toplam_k = sum(o["kalori"] for o in havuz if o["kalori"] is not None)
    toplam_s = sum(o["sodyum_mg"] for o in havuz if o["sodyum_mg"] is not None)

    carpanlar = []
    for over, toplam in ((over_k, toplam_k), (over_s, toplam_s)):
        if over > 0:
            carpanlar.append(1 - over / toplam if toplam > 0 else None)
    if havuz and carpanlar and all(c is not None and c > 0 for c in carpanlar):
        f = min(carpanlar)
        degisiklikler = []
        for o in havuz:
            yeni = _asagi_yuvarla(o["porsiyon_orani"] * f)
            degisiklikler.append({"gun": o["gun"], "ogun": o["ogun"], "ad": o["ad"], "eski_oran": o["porsiyon_orani"], "yeni_oran": yeni,
                                  "yaklasik": o["yaklasik"]})
        if all(d["yeni_oran"] >= PORSIYON_ALT_SINIRI for d in degisiklikler):
            yeni_k = proj_k - sum((o["kalori"] or 0.0) * (1 - d["yeni_oran"] / o["porsiyon_orani"]) for o, d in zip(havuz, degisiklikler))
            yeni_s = proj_s - sum((o["sodyum_mg"] or 0.0) * (1 - d["yeni_oran"] / o["porsiyon_orani"]) for o, d in zip(havuz, degisiklikler))
            return {
                "tur": "porsiyon_kucult", "neden": "porsiyon_orantili_kucultme", "degisiklikler": degisiklikler,
                "durum_sonrasi": {**sonrasi, "kalori": round(yeni_k, 1), "sodyum_mg": round(yeni_s, 1),
                                  "asim_kalori": max(0.0, round(yeni_k - kcal, 1)),
                                  "asim_sodyum_mg": None if sodyum_ust is None else max(0.0, round(yeni_s - sodyum_ust, 1))},
                "telafi_onerilmez": True,
            }

    # Porsiyon yetmedi: daha hafif bir yemek (aday listesi çağıran tarafından güvenlik denetiminden geçirilmiş gelir).
    for yuva in sorted((o for o in kalan if o["kalori"] is not None), key=lambda o: (-o["kalori"], o["ogun"])):
        adaylar = sorted(
            (a for a in aday_getir(yuva) if a.get("kalori") is not None and a["recipe_id"] != yuva["recipe_id"]),
            key=lambda a: (-a["kalori"], a["recipe_id"]),  # en az değişiklik: sığan en büyük aday; eşitlikte deterministik id
        )
        for aday in adaylar:
            yeni_k = proj_k - yuva["kalori"] + aday["kalori"]
            if yeni_k > kcal:
                continue
            yeni_s = proj_s - (yuva["sodyum_mg"] or 0.0) + (aday.get("sodyum_mg") or 0.0)
            if over_s > 0 and aday.get("sodyum_mg") is None:
                continue  # sodyum aşılıyorsa bilinmeyen sodyumlu aday sığdığı kanıtlanamaz
            if sodyum_ust is not None and aday.get("sodyum_mg") is not None and yeni_s > sodyum_ust:
                continue
            return {
                "tur": "yemek_degistir", "neden": "daha_hafif_yemek",
                "degisiklikler": [{
                    "gun": yuva["gun"], "ogun": yuva["ogun"], "eski_ad": yuva["ad"], "eski_recipe_id": yuva["recipe_id"],
                    "yeni_recipe_id": aday["recipe_id"], "yeni_ad": aday["ad"], "yeni_malzemeler": list(aday.get("malzemeler") or []),
                    "yeni_kalori": aday["kalori"], "yeni_sodyum_mg": aday.get("sodyum_mg"), "yeni_yaklasik": bool(aday.get("yaklasik")),
                }],
                "durum_sonrasi": {**sonrasi, "kalori": round(yeni_k, 1), "sodyum_mg": round(yeni_s, 1),
                                  "sodyum_alt_sinir": sonrasi["sodyum_alt_sinir"] or aday.get("sodyum_mg") is None,
                                  "asim_kalori": 0.0,
                                  "asim_sodyum_mg": None if sodyum_ust is None else max(0.0, round(yeni_s - sodyum_ust, 1))},
                "telafi_onerilmez": True,
            }
    return _bilgi("asim_olacak", sonrasi)

