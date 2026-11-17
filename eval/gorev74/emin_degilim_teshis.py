"""Görev 74 teşhis: 5 profil × taban 40 besin; "Emin değilim" kartlarının kaynağı (kural kimliği → kart sayısı → 3 örnek).

Yalnız teşhis; çözüm önermez. Eski taban (131/200 çıkmaz) ile karşılaştırılabilsin diye aynı 5 profil ve aynı 40 besin
(`taban.kirk_besin`). Üç durum: kapalı (referans 131/200), açık + üretim tohumu. Kullanım:
python eval/gorev74/emin_degilim_teshis.py docs/olcum/gorev74_emin_degilim_teshis.md
"""
from __future__ import annotations

import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cikmaz_tablosu as ct  # noqa: E402
import taban  # noqa: E402

from src.config import settings  # noqa: E402
from src.quality import besin_karari as bk  # noqa: E402


def olc(acik: bool, adlar: list[str]) -> tuple[Counter, dict, dict]:
    settings.HIBRIT_KATMAN = acik
    sayac, nedenler, ornek = Counter(), defaultdict(Counter), defaultdict(list)
    for pk, profil in taban.PROFILLER.items():
        for ad in adlar:
            k, _ = taban.kart(profil, ad)
            sinif = ct.siniflandir(k)
            sayac[(k.karar, sinif)] += 1
            if k.karar == bk.EMIN_DEGIL:
                kimlik = tuple(sorted(x for x in k.kural_kimlikleri if not x.startswith("tipik:")))
                nedenler[pk][(kimlik, sinif)] += 1
                if len(ornek[(pk, kimlik, sinif)]) < 3:
                    ornek[(pk, kimlik, sinif)].append(ad)
    settings.HIBRIT_KATMAN = True
    return sayac, nedenler, ornek


def main(cikti: str) -> None:
    kirk, _ = taban.kirk_besin(taban.tarifler())
    s = ["# Görev 74 — \"Emin değilim\" teşhisi (yalnız teşhis, çözüm önerisi yok)", "",
         f"5 profil × {len(kirk)} besin = {5 * len(kirk)} kart (taban ile aynı küme; eski ölçüm 131/200 çıkmaz).", ""]
    for etiket, acik in (("kapalı", False), ("açık + tohum", True)):
        sayac, nedenler, ornek = olc(acik, kirk)
        cikmaz = sum(v for (kar, sn), v in sayac.items() if sn == "cikmaz")
        s += [f"## {etiket}: çıkmaz {cikmaz}/{5 * len(kirk)} · " + " · ".join(
            f"{kar}/{sn} {v}" for (kar, sn), v in sorted(sayac.items())), "",
            "| Profil | Neden (kural kimlikleri) | Sınıf | Kart | 3 örnek |", "|---|---|---|---|---|"]
        for pk in taban.PROFILLER:
            for (kimlik, sn), v in nedenler[pk].most_common():
                s.append(f"| {pk} | {', '.join(kimlik) or '(kimliksiz)'} | {sn} | {v} | {', '.join(ornek[(pk, kimlik, sn)])} |")
        s.append("")
    Path(cikti).write_text("\n".join(s) + "\n", encoding="utf-8")
    print("\n".join(l for l in s if l.startswith("## ")).encode("ascii", "replace").decode())


if __name__ == "__main__":
    main(sys.argv[1])
