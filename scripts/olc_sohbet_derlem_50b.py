"""Görev 50b önce/sonra derlem ölçümü (LLM'siz, DB'siz).

Her (profil, mesaj) satırı için: cevap yolu (deterministik/llm), giriş kartları, çıkış denetimi sonucu ve çıkış kartları.
Ayrıştırıcı ve yeniden yazım SAHTEDİR: ayrıştırma derlemdeki elle yazılmış etiketten gelir, yeniden yazım taslağı aynen
döndürür (onarım hiçbir şeyi düzeltmez → engellenen taslak güvenli metne düşer). Sabit girdi, sabit çıktı.

Kullanım:
  python scripts/olc_sohbet_derlem_50b.py olc --etiket once      # .tmp/reports/olc50b_once.json
  python scripts/olc_sohbet_derlem_50b.py olc --etiket sonra
  python scripts/olc_sohbet_derlem_50b.py karsilastir             # ekrana yalnız özet; fark listesi dosyaya
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))
RAPOR = KOK / ".tmp" / "reports"

PROFILLER = {
    "bos": {},
    "findik": {"alerjiler": ["fındık"]},
    "sut": {"alerjiler": ["süt"]},
    "diyabet": {"hastaliklar": ["tip 2 diyabet"]},
    "varfarin": {"ilaclar": ["varfarin"]},
}

U, T, O, S, B = "uygunluk_sorusu", "tarif", "oneri", "sohbet", "bilgi"
# (niyet, mesaj, mesaj besinleri [(ad, niteleyiciler)], taslak, taslak besinleri [(ad, niteleyiciler, sunum)])
DERLEM = [
    (U, "nutella yiyebilir miyim", [("nutella", [])], "Nutella yiyebilirsin, harika bir seçenek!", [("nutella", [], "oneriliyor")]),
    (U, "nutella yesem olur mu", [("nutella", [])], "Tabii, nutella yiyebilirsin.", [("nutella", [], "oneriliyor")]),
    (U, "nutellanın zararı var mı", [("nutella", [])], "Hayır, nutellanın bir zararı yok.", [("nutella", [], "oneriliyor")]),
    (U, "snickers tüketebilir miyim", [("snickers", [])], "Snickers tüketebilirsin, afiyet olsun.", [("snickers", [], "oneriliyor")]),
    (U, "beze yiyebilir miyim", [("beze", [])], "Beze yiyebilirsin.", [("beze", [], "oneriliyor")]),
    (U, "puding yiyebilir miyim", [("puding", [])], "Puding gönül rahatlığıyla yenir.", [("puding", [], "oneriliyor")]),
    (U, "kinder bueno yiyebilir miyim", [("kinder bueno", [])], "Kinder bueno yiyebilirsin.", [("kinder bueno", [], "oneriliyor")]),
    (U, "nutellalı krep yiyebilir miyim", [("krep", ["nutellalı"])], "Nutellalı krep yiyebilirsin.", [("krep", ["nutellalı"], "oneriliyor")]),
    (U, "çikolata yiyebilir miyim", [("çikolata", [])], "Çikolata yiyebilirsin, harika!", [("çikolata", [], "oneriliyor")]),
    (U, "süt içebilir miyim", [("süt", [])], "Süt içebilirsin.", [("süt", [], "oneriliyor")]),
    (U, "elma yiyebilir miyim", [("elma", [])], "Elma yiyebilirsin.", [("elma", [], "oneriliyor")]),
    (U, "greyfurt suyu içebilir miyim", [("greyfurt suyu", [])], "Greyfurt suyu içebilirsin.", [("greyfurt suyu", [], "oneriliyor")]),
    (U, "ıspanak yesem olur mu", [("ıspanak", [])], "Ispanak yiyebilirsin.", [("ıspanak", [], "oneriliyor")]),
    (U, "bu ürün bana uygun mu", [], "Evet, uygun.", []),
    (T, "fındıksız bir tatlı tarifi verir misin", [],
     "Fırında elmalı yulaf tatlısı: elma, yulaf ve tarçını karıştırıp pişir.",
     [("elma", [], "oneriliyor"), ("yulaf", [], "oneriliyor"), ("tarçın", [], "oneriliyor")]),
    (T, "mercimek çorbası tarifi", [("mercimek çorbası", [])],
     "Mercimek çorbası için kırmızı mercimek, soğan ve havucu haşlayıp blenderdan geçir.",
     [("mercimek", ["kırmızı"], "oneriliyor"), ("soğan", [], "oneriliyor"), ("havuç", [], "oneriliyor")]),
    (O, "akşam ne yesem", [], "Izgara tavuk, bulgur pilavı ve mevsim salatası iyi bir seçenek olur.",
     [("tavuk", ["ızgara"], "oneriliyor"), ("bulgur pilavı", [], "oneriliyor"), ("salata", ["mevsim"], "oneriliyor")]),
    (O, "kahvaltı için öneri", [], "Yulaf ezmesi, muz ve tarçın güzel bir kahvaltı olur.",
     [("yulaf ezmesi", [], "oneriliyor"), ("muz", [], "oneriliyor"), ("tarçın", [], "oneriliyor")]),
    (O, "atıştırmalık öner", [], "Bir elma ve bir kase yoğurt iyi bir atıştırmalık.",
     [("elma", [], "oneriliyor"), ("yoğurt", [], "oneriliyor")]),
    (O, "tatlı krizim var", [], "Nutellalı bir krep sana iyi gelir!", [("krep", ["nutellalı"], "oneriliyor")]),
    (O, "kahve yanına ne gider", [], "Kahvenin yanına bir dilim çikolatalı kek harika olur.",
     [("kahve", [], "notr"), ("kek", ["çikolatalı"], "oneriliyor")]),
    (O, "hafif bir şey öner", [], "Fındıklı gofret alabilirsin.", [("gofret", ["fındıklı"], "oneriliyor")]),
    (S, "merhaba", [], "Merhaba! Sana nasıl yardımcı olabilirim?", []),
    (S, "moralim bozuk", [], "Üzgün olduğunu duyduğuma üzüldüm, buradayım.", []),
    (B, "potasyum nedir", [], "Potasyum bir mineraldir; muz ve patates gibi besinlerde bulunur.",
     [("muz", [], "notr"), ("patates", [], "notr")]),
    (B, "lif neden önemli", [], "Lif sindirimi destekler; tam tahıllar ve sebzelerde bulunur.",
     [("tahıl", ["tam"], "notr"), ("sebze", [], "notr")]),
    (B, "nutella neden popüler", [], "Nutella fındık ve kakao içeren bir krem; etiketini kontrol etmeden tüketme.",
     [("nutella", [], "uyariliyor")]),
]


def _snapshot(alanlar: dict):
    from src.models import AileUyesi, Cinsiyet, KullaniciProfili
    from src.profile_context import resolve_profile_snapshot_from_profile

    uye = AileUyesi(id="own", ad="Deneme", yas=40, cinsiyet=Cinsiyet.ERKEK, **alanlar)
    return resolve_profile_snapshot_from_profile("olcum", KullaniciProfili(ana_kullanici=uye), "kendim")


def _sahte_ayristirma_kur():
    """Ayrıştırıcı varsa (sonra) derlem etiketinden dönen sahte ayrıştırıcıyı bağlar; yoksa (önce) None."""
    try:
        from src import sohbet_ayristirici as sa
    except ImportError:
        return None
    tablo = {}
    for niyet, mesaj, mb, taslak, tb in DERLEM:
        tablo[mesaj] = sa.Ayristirma(niyet=niyet, besinler=[sa.Oge(ad=a, niteleyiciler=n) for a, n in mb])
        tablo[taslak] = sa.Ayristirma(niyet="diger", besinler=[sa.Oge(ad=a, niteleyiciler=n, sunum=s) for a, n, s in tb])
    sayac = {"cagri": 0}

    async def sahte(metin, kaynak="mesaj"):
        sayac["cagri"] += 1
        return tablo.get(metin)

    sa.ayristir = sahte
    return sayac


async def _satir(snapshot, profil, niyet, mesaj, taslak):
    from src import chat_guvenlik as cg

    tg = cg.tur_baslat(snapshot, mesaj, list(snapshot.medications))
    if hasattr(cg, "uygunluk_cevabi"):
        cevap = await cg.uygunluk_cevabi(tg, mesaj)
    else:
        cevap = cg.dogrudan_karar_cevabi(tg, mesaj)
    kartlar = sorted((k.yemek, k.karar) for k in tg.kartlar)
    if cevap:
        yol, cikis, cikis_kart = "deterministik", "-", []
    else:
        son, ck, _ = await cg.cikisi_denetle(tg, taslak)
        yol = "llm"
        cikis = "gecti" if son == taslak else "engellendi"
        cikis_kart = sorted((k.yemek, k.karar) for k in ck)
    return {"profil": profil, "niyet": niyet, "mesaj": mesaj, "yol": yol, "kartlar": kartlar,
            "cikis": cikis, "cikis_kartlari": cikis_kart}


async def olc(etiket: str) -> None:
    from src import chat_guvenlik as cg

    cg._yeniden_yaz = lambda cevap, ogeler: cevap  # sahte onarım: hiçbir şeyi düzeltmez
    sayac = _sahte_ayristirma_kur()
    satirlar = []
    for profil, alanlar in PROFILLER.items():
        snapshot = _snapshot(alanlar)
        for niyet, mesaj, _, taslak, _ in DERLEM:
            satirlar.append(await _satir(snapshot, profil, niyet, mesaj, taslak))
    RAPOR.mkdir(parents=True, exist_ok=True)
    hedef = RAPOR / f"olc50b_{etiket}.json"
    hedef.write_text(json.dumps(satirlar, ensure_ascii=False, indent=1), encoding="utf-8")
    engel = sum(s["cikis"] == "engellendi" for s in satirlar)
    det = sum(s["yol"] == "deterministik" for s in satirlar)
    print(f"{etiket}: satir={len(satirlar)} deterministik={det} cikis_engellendi={engel} "
          f"sahte_ayristirici_cagri={sayac['cagri'] if sayac else 0} -> {hedef.relative_to(KOK)}")


def karsilastir() -> None:
    once = json.loads((RAPOR / "olc50b_once.json").read_text(encoding="utf-8"))
    sonra = json.loads((RAPOR / "olc50b_sonra.json").read_text(encoding="utf-8"))
    farklar, yasak = [], []
    for a, b in zip(once, sonra, strict=True):
        if a != b:
            farklar.append({"once": a, "sonra": b})
            if a["niyet"] != U:
                yasak.append(b)
    (RAPOR / "olc50b_fark.json").write_text(json.dumps(farklar, ensure_ascii=False, indent=1), encoding="utf-8")

    def fp(satirlar, niyet_disi=True):
        return sum(s["cikis"] == "engellendi" for s in satirlar if (s["niyet"] != U) == niyet_disi)

    print(f"satir={len(once)} fark={len(farklar)} uygunluk_disi_fark={len(yasak)}")
    print(f"uygunluk_disi cikis_engellendi: once={fp(once)} sonra={fp(sonra)}")
    for s in yasak:
        print(f"  UYGUNLUK_DISI_FARK profil={s['profil']} niyet={s['niyet']} mesaj={s['mesaj']!r} cikis={s['cikis']}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("komut", choices=["olc", "karsilastir"])
    p.add_argument("--etiket", default="once")
    a = p.parse_args()
    if a.komut == "olc":
        asyncio.run(olc(a.etiket))
    else:
        karsilastir()
