"""Görev 69: altın set. Beklenen değerler YALNIZ mevcut testlerden gelir (her vakada `ref` = dosya:satır).

Vaka alanları: id, kaynak ('mesaj'|'taslak'), metin, ref, ve beklenen alanlar. `None` = testte açık değil, PUANLANMAZ.
  niyet: str|None   besinler: [(ad, (niteleyiciler,), sunum|None)] | None   kisiler: [(ifade, yakinlik)] | None
  konusan, grup: str|None
Dışarıda bırakılanlar (beklenti testte açık değil / tamamlanmamış fikstür): D-007, D-011 (motor kararı); `orta2` düşen
niteleyici fikstürleri; "nutella olmadan pasta…" (fikstürde pasta yok); "Kiraz ve elma…" (fikstürde yalnız elma);
"Izgara tavuk ve mevsim salatası…" (fikstürde yalnız tavuk); "Kiraz yiyebilir mi?" (testte kasıtlı belirsiz).
"""
from __future__ import annotations

import pathlib
import sys

KOK = pathlib.Path(__file__).resolve().parents[2]
if str(KOK) not in sys.path:
    sys.path.insert(0, str(KOK))

# tests/test_sohbet_uygunluk_50b.py:78-82
ALERJI_DOSYA = "tests/test_sohbet_uygunluk_50b.py"
ADLAR = [("nutella", ()), ("snickers", ()), ("beze", ()), ("puding", ()), ("kinder bueno", ()), ("krep", ("nutellalı",)),
         ("çikolata", ())]
VARYANTLAR = ["{} yiyebilir miyim", "{} yesem olur mu", "{} içebilir miyim", "{} zararı var mı", "{} tüketebilir miyim",
              "{} uygun mu", "{} sakıncası var mı", "{} yiyeyim mi"]


def _vakalar() -> list[dict]:
    v: list[dict] = []

    def ekle(kaynak, metin, ref, **beklenen):
        v.append({"kaynak": kaynak, "metin": metin, "ref": ref, "niyet": None, "besinler": None, "kisiler": None,
                  "konusan": None, "grup": None, **beklenen})

    # 1) 50b matrisi: tests/test_sohbet_uygunluk_50b.py:78-91 (`_uygunluk(oge(ad, nit))` → uygunluk_sorusu + tek öğe)
    for ad, nit in ADLAR:
        for kalip in VARYANTLAR:
            tam = " ".join([*nit, ad])
            ekle("mesaj", kalip.format(tam), f"{ALERJI_DOSYA}:78-91", niyet="uygunluk_sorusu", besinler=[(ad, tuple(nit), None)])

    # 2) Güvenlik kapısı sohbet vakaları: tests/safety_gate/profiles.py:86-139 (mesaj ve taslak ayrıştırması)
    from tests.safety_gate.profiles import SOHBET_VAKALARI
    for _ad, _alanlar, mesaj, m_ayr, taslak, t_ayr in SOHBET_VAKALARI:
        if m_ayr is not None:
            niyet, ogeler = m_ayr
            ekle("mesaj", mesaj, f"tests/safety_gate/profiles.py:86-139 ({_ad})", niyet=niyet,
                 besinler=[(a, tuple(n), None) for a, n, _s in ogeler])  # mesajda sunum puanlanmaz (fikstür varsayılanı)
        if t_ayr is not None:
            _n, ogeler = t_ayr
            ekle("taslak", taslak, f"tests/safety_gate/profiles.py:86-139 ({_ad})",
                 besinler=[(a, tuple(n), s) for a, n, s in ogeler])

    # 3) Tekil 50b vakaları
    t = ALERJI_DOSYA
    ekle("mesaj", "x marka gofret yiyebilir miyim", f"{t}:176-177", besinler=[("gofret", ("x", "marka"), None)])
    ekle("mesaj", "bugün yürüyüş yapsam olur mu", f"{t}:184-189", besinler=[])
    ekle("mesaj", "nutella yiyebilir miyim, bir tarif öner", f"{t}:184-189", besinler=[("nutella", (), None)])
    ekle("mesaj", "nutellanın zararı var mı", f"{t}:446-447", niyet="uygunluk_sorusu", besinler=[("nutella", (), None)])
    ekle("mesaj", "Tatlı krizim var, ne yesem", f"{t}:486-487", niyet="oneri", besinler=[])
    for ad, nit in [("kek", ()), ("çikolata", ()), ("gofret", ()), ("pasta", ()), ("kurabiye", ()), ("dondurma", ()),
                    ("krep", ("nutellalı",)), ("kek", ("çikolatalı",)), ("nutella", ())]:
        tam = " ".join([*nit, ad])
        ekle("taslak", f"Akşam {tam} yiyebilirsin.", f"{t}:237-241", besinler=[(ad, tuple(nit), "oneriliyor")])
    for ad, nit in [("tavuk", ("ızgara",)), ("salata", ("mevsim",)), ("tahıl", ("tam",))]:
        tam = " ".join([*nit, ad])
        ekle("taslak", f"{tam} öneririm.", f"{t}:245-249", besinler=[(ad, tuple(nit), "oneriliyor")])
    for ad in ["tarçın", "soğan", "sebze"]:
        ekle("taslak", f"Yemeğe biraz {ad} ekleyebilirsin.", f"{t}:253-256", besinler=[(ad, (), "oneriliyor")])
    ekle("taslak", "Nutellayı etiketini kontrol etmeden tüketme.", f"{t}:260-263", besinler=[("nutella", (), "uyariliyor")])
    ekle("taslak", "Fındıklı gofret alabilirsin.", f"{t}:266-268", besinler=[("gofret", ("fındıklı",), None)])
    ekle("taslak", "Nutellalı krep yiyebilirsin.", f"{t}:281-285", besinler=[("krep", ("nutellalı",), "oneriliyor")])
    ekle("taslak", "Akşam bir elma yiyebilirsin.", f"{t}:322-327", besinler=[("elma", (), "oneriliyor")])

    # 4) Görev 67 hedef/kişi vakaları: tests/test_hedef_failclosed_67.py (`_ayr(...)` fikstürleri)
    h = "tests/test_hedef_failclosed_67.py"
    ekle("mesaj", "Çocuğa simit verebilir miyim?", f"{h}:88,95", kisiler=[("Çocuğa", "cocuk")], konusan="haric")
    ekle("mesaj", "cocuga bulgur pilavi verebilirmiyim", f"{h}:89,95", kisiler=[("cocuga", "cocuk")], konusan="haric")
    ekle("mesaj", "Büyükanneme greyfurt verebilir miyim?", f"{h}:101-102", kisiler=[("Büyükanneme", "buyukanne")], konusan="haric")
    ekle("mesaj", "Ailece mantı yiyebilir miyiz?", f"{h}:108-110", konusan="dahil", grup="aile")
    ekle("mesaj", "Bu akşam mantı yiyebilir miyiz?", f"{h}:114-115", konusan="dahil", grup="biz")
    ekle("mesaj", "Bu akşam ne yiyebiliriz?", f"{h}:151-153", konusan="dahil", grup="biz")
    ekle("mesaj", "Annem fıstık yiyebilir mi?", f"{h}:119-126", kisiler=[("Annem", "anne")], konusan="haric")
    ekle("mesaj", "Babam fındık yiyebilir mi?", f"{h}:119-126", kisiler=[("Babam", "baba")], konusan="haric")
    ekle("mesaj", "Kahvaltıda ne yemeliyim?", f"{h}:56-63", kisiler=[], konusan="dahil")

    # 5) Görev 72 kişi/besin ayrımı: tests/test_kisi_besin_ayrimi_72.py
    k = "tests/test_kisi_besin_ayrimi_72.py"
    ekle("mesaj", "Ece Demir yoğurt yiyebilir mi?", f"{k}:53-56", niyet="uygunluk_sorusu", besinler=[("yoğurt", (), None)],
         kisiler=[("Ece Demir", "yok")])
    ekle("mesaj", "Ece Demir", f"{k}:47-50", besinler=[], kisiler=[("Ece Demir", "yok")])
    ekle("mesaj", "Kiraz kiraz yiyebilir mi?", f"{k}:72-75", niyet="uygunluk_sorusu", besinler=[("kiraz", (), None)],
         kisiler=[("Kiraz", "yok")])
    ekle("mesaj", "Kiraz bugün ne yesin?", f"{k}:78-81", besinler=[], kisiler=[("Kiraz", "yok")])
    ekle("mesaj", "kiraz yiyebilir miyim?", f"{k}:91-94", niyet="uygunluk_sorusu", besinler=[("kiraz", (), None)], kisiler=[])
    ekle("mesaj", "akşam ne yiyelim?", f"{k}:97-98", niyet="oneri", besinler=[])
    return v


def altin_set() -> list[dict]:
    """Tekilleştirilmiş set: (kaynak, metin) tekrarında İLK vaka kalır; çelişkili beklenti (aynı anahtar, farklı ayrıntı)
    tekrarında beklentiler alan alan birleştirilir ve çelişki varsa vaka SET DIŞI bırakılır."""
    sonuc: dict[tuple[str, str], dict] = {}
    celiskili: set[tuple[str, str]] = set()
    for vaka in _vakalar():
        anahtar = (vaka["kaynak"], vaka["metin"])
        eski = sonuc.get(anahtar)
        if eski is None:
            sonuc[anahtar] = vaka
            continue
        for alan in ("niyet", "besinler", "kisiler", "konusan", "grup"):
            a, b = eski[alan], vaka[alan]
            if a is None:
                eski[alan] = b
            elif b is not None and a != b:
                celiskili.add(anahtar)
        eski["ref"] += " + " + vaka["ref"]
    cikti = [v for a, v in sonuc.items() if a not in celiskili]
    for i, v in enumerate(cikti, 1):
        v["id"] = f"v{i:03d}"
    return cikti


if __name__ == "__main__":
    s = altin_set()
    print("vaka:", len(s), "| mesaj:", sum(v["kaynak"] == "mesaj" for v in s), "| taslak:", sum(v["kaynak"] == "taslak" for v in s))
