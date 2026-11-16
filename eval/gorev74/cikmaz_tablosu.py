"""Görev 74 adım 8: çıkmaz tablosu — HIBRIT_KATMAN kapalı / açık (tohumsuz) / açık + tohum.

Kümeler: kurucu menüsü kalemleri + taban 40 besin. Profiller: P1 Ayşe, P2 Mehmet, P3 Ece (aile) ve menü profili (P3 Ece, 15 Kas menüsü).
Çıkmaz = "Emin değilim" olup (a) netleştirme sorusu değil ve (b) "Tipik tarife göre" teyidi/genel bilgi taşımayan kart.
Kullanım: python eval/gorev74/cikmaz_tablosu.py docs/olcum/gorev74_cikmaz_tablosu.md
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import taban  # noqa: E402

from src.config import settings  # noqa: E402
from src.hibrit import tipik_icerik  # noqa: E402
from src.quality import besin_karari as bk  # noqa: E402

DURUMLAR = ("kapali", "acik_tohumsuz", "acik_tohumlu")
PROFILLER = {"P1 Ayşe": "P1_ayse", "P2 Mehmet": "P2_mehmet", "P3 Ece": "P3_ece"}


def siniflandir(k) -> str:
    kimlikler = set(k.kural_kimlikleri)
    if k.karar == bk.EMIN_DEGIL and ("tipik:teyit" in kimlikler or "tipik:icerik" in kimlikler):
        return "teyit_tipik"
    return taban.sinif(k) if k.karar == bk.EMIN_DEGIL else "karar"


def calis(durum: str, adlar: list[str], profil: dict) -> Counter:
    asil = tipik_icerik.baglam
    settings.HIBRIT_KATMAN = durum != "kapali"
    if durum == "acik_tohumsuz":
        tipik_icerik.baglam = lambda ad: None
    try:
        sayac = Counter()
        for ad in adlar:
            k, _ = taban.kart(profil, ad)
            sayac[k.karar] += 1
            sayac["_" + siniflandir(k)] += 1
        return sayac
    finally:
        tipik_icerik.baglam = asil
        settings.HIBRIT_KATMAN = True


def main(cikti: str) -> None:
    tarif = taban.tarifler()
    menu = [a for a, _ in taban.menu_kalemleri()]
    kirk, _ = taban.kirk_besin(tarif)
    satirlar = ["# Görev 74 — çıkmaz tablosu (önce/sonra)", "",
                f"Küme: kurucu menüsü {len(menu)} kalem + taban {len(kirk)} besin (tekrarsız). Çıkmaz = Emin değilim ∧ soru değil ∧ tipik teyit değil.", "",
                "| Küme | Profil | Durum | Kaçın | Emin değilim | Dikkat | Kısıt yok | Çıkmaz | Tipik teyit |", "|---|---|---|---|---|---|---|---|---|"]
    kume = {"aile (menü+taban)": list(dict.fromkeys([*menu, *kirk])), "menü profili": menu}
    for kume_adi, adlar in kume.items():
        for etiket, anahtar in (PROFILLER.items() if kume_adi.startswith("aile") else (("P3 Ece (menü)", "P3_ece"),)):
            for durum in DURUMLAR:
                s = calis(durum, adlar, taban.PROFILLER[anahtar])
                satirlar.append(f"| {kume_adi} ({len(adlar)}) | {etiket} | {durum} | {s[bk.KACIN]} | {s[bk.EMIN_DEGIL]} | {s[bk.DIKKAT]} | "
                                f"{s[bk.KISIT_YOK]} | {s['_cikmaz']} | {s['_teyit_tipik']} |")
    Path(cikti).parent.mkdir(parents=True, exist_ok=True)
    Path(cikti).write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    print("\n".join(satirlar[-9:]).encode("ascii", "replace").decode())


if __name__ == "__main__":
    main(sys.argv[1])
