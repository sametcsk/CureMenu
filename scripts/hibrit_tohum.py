"""Görev 74 adım 4: tipik içerik TOHUMU. Modele YALNIZ yemek/besin adı gider (iki soru: tipik içerik + alerjene özel).

Ad kümesi: kurucu menüsü kalemleri + taban 40 besin + hazır tarif malzemelerinin en sık 150 adı + 176 yemek adı (ölçümle aynı);
H12 onaylı adlar ve boş adlar atlanır. Sonuç: `bilgi_onbellegi` (durum "tohum") + `data/hibrit_tohum.json` (dağıtımda
önbellek boşken okunur) + `docs/olcum/gorev74_tohum_raporu.md` (cevapsız sayısı). Ham cevaplar `.tmp/reports/g74_tohum_ham.json`
(yeniden çalıştırma yalnız eksikleri sorar). Model: gemma-4-31b-it (EVREN), Gemini DEĞİL.
Kullanım: python scripts/hibrit_tohum.py [--model gemma-4-31b-it] [--tur 2]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))
sys.path.insert(0, str(KOK / "eval" / "gorev74"))

import taban  # noqa: E402
import tipik_icerik_olcum as olcum  # noqa: E402

from src.hibrit import depo, tipik_icerik  # noqa: E402

HAM = KOK / ".tmp" / "reports" / "g74_tohum_ham.json"
TOHUM = KOK / "data" / "hibrit_tohum.json"
RAPOR = KOK / "docs" / "olcum" / "gorev74_tohum_raporu.md"


def adlar() -> list[str]:
    tarif = taban.tarifler()
    sayac = Counter(depo.besin_anahtari(m.get("ham_ad") or m.get("ad") or "") for _, ml, _ in tarif for m in ml)
    gorunen = {}
    for _, ml, _ in tarif:
        for m in ml:
            gorunen.setdefault(depo.besin_anahtari(m.get("ham_ad") or m.get("ad") or ""), (m.get("ham_ad") or m.get("ad") or "").strip().lower())
    sik = [gorunen[k] for k, _ in sayac.most_common(200) if k][:150]
    menu = [a for a, _ in taban.menu_kalemleri()]
    kirk, _ = taban.kirk_besin(tarif)
    yemekler = [v["ad"] for v in olcum.girdiler()]
    sonuc, gorulen = [], set()
    for ad in [*menu, *kirk, *sik, *yemekler]:
        k = depo.besin_anahtari(ad)
        if k and k not in gorulen and not tipik_icerik.h12_onayli(ad):
            gorulen.add(k)
            sonuc.append(ad)
    return sonuc


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gemma-4-31b-it")
    ap.add_argument("--tur", type=int, default=2, help="503/hata için yeniden deneme turu")
    ap.add_argument("--dakika", type=float, default=25, help="tur başına zaman bütçesi; dolunca kalan sorular 'cevapsız' sayılır")
    arg = ap.parse_args()
    liste = adlar()
    ham = json.loads(HAM.read_text(encoding="utf-8")) if HAM.exists() else {}
    # Ölçümdeki geçerli cevaplar yeniden kullanılır (aynı model, aynı soru).
    for dosya, anahtar in ((olcum.HAM, "s1"), (olcum.HAM2, "s2")):
        if dosya.exists():
            for ad, h in json.loads(dosya.read_text(encoding="utf-8")).items():
                if "metin" in h:
                    ham.setdefault(ad, {}).setdefault(anahtar, h)

    def eksik(ad):
        h = ham.get(ad, {})
        return [(a, f) for a, f, ayr in (("s1", olcum.sor, olcum.ayristir), ("s2", olcum.sor2, olcum.ayristir2))
                if not (a in h and ayr(h[a]))]

    for _ in range(arg.tur):
        bekleyen = [(ad, a, f) for ad in liste for a, f in eksik(ad)]
        if not bekleyen:
            break
        HAM.parent.mkdir(parents=True, exist_ok=True)
        bitis = time.time() + arg.dakika * 60
        with ThreadPoolExecutor(3) as ex:
            gelecek = [(ad, a, ex.submit(lambda f, n: f(arg.model, n) if time.time() < bitis else {"hata": "sure_doldu"}, f, ad))
                       for ad, a, f in bekleyen]
            for i, (ad, a, g) in enumerate(gelecek, 1):  # ilerleme kalıcı: kesilse de biten cevaplar kaybolmaz
                ham.setdefault(ad, {})[a] = g.result()
                if i % 10 == 0 or i == len(gelecek):
                    HAM.write_text(json.dumps(ham, ensure_ascii=False, indent=1), encoding="utf-8")

    kayitlar, tam, kismi, hic = {}, [], [], []
    for ad in liste:
        h = ham.get(ad, {})
        tipik = tipik_icerik.tipik_gecerli(olcum.ayristir(h["s1"])) if "s1" in h else None
        sorgu = tipik_icerik.sorgu_gecerli(olcum.ayristir2(h["s2"])) if "s2" in h else None
        if not tipik and not sorgu:
            hic.append(ad)
            continue
        (tam if tipik and sorgu else kismi).append(ad)
        kayit = {"ad": ad, "tipik": tipik, "sorgu": sorgu, "model": arg.model}
        kayitlar[depo.besin_anahtari(ad)] = kayit
        depo.onbellek_yaz("tipik_icerik", depo.besin_anahtari(ad), tipik_icerik.SURUM, {"tipik": tipik, "sorgu": sorgu}, "tohum", arg.model)
    TOHUM.write_text(json.dumps({"surum": tipik_icerik.SURUM, "model": arg.model, "kayitlar": kayitlar}, ensure_ascii=False, indent=1),
                     encoding="utf-8")
    RAPOR.parent.mkdir(parents=True, exist_ok=True)
    RAPOR.write_text("\n".join([
        "# Görev 74 — tipik içerik tohumu raporu", "",
        f"Model: `{arg.model}` (yalnız ad gider) · ad sayısı {len(liste)} · iki soru da geçerli {len(tam)} · tek soru geçerli {len(kismi)} · "
        f"**cevapsız/bozuk (kayıt yok) {len(hic)}**", "",
        "Kayıt yazılmayan adlar motorda fail-closed kalır (alerjik profilde 'Emin değilim', teyit).",
        f"- Tek soru geçerli: {', '.join(kismi) or '—'}", f"- Kayıt yok: {', '.join(hic) or '—'}", ""]), encoding="utf-8")
    print(f"ad {len(liste)} · tam {len(tam)} · kismi {len(kismi)} · kayit_yok {len(hic)}")


if __name__ == "__main__":
    main()
