"""Görev 74 kapanış ölçümü: 5 profil × 40 besin = 200 kart, üç durum (kod değişikliği yok, yalnız ölçüm).

a) HIBRIT_KATMAN kapalı  b) açık, ilaçlar teyitsiz  c) açık, ilaçlar teyitli ("Evet, Amlodipin = amlodipine" basılmış hâli) ve
ilaç-besin taslağı GERÇEK `llm.py` kapısından (`ilac_besin.uret_ve_yaz`, modele yalnız etken madde adı gider) üretilmiş.

Gerçek healmenu.db'ye YAZILMAZ: veritabanı `.tmp/olcum/olcum.db` kopyasına (sqlite backup, salt-okunur kaynak) yönlendirilir;
tarif/menü okuması da kopyadan yapılır. Sentetik profiller `taban.PROFILLER`. Ham kart çıktısı dosyaya, ekrana yalnız özet.
Kullanım: python eval/gorev74/son_taban.py <ham_cikti.txt> <ozet.json>
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]
KOPYA = KOK / ".tmp" / "olcum" / "olcum.db"
KOPYA.parent.mkdir(parents=True, exist_ok=True)
if KOPYA.exists():
    KOPYA.unlink()
_kaynak = sqlite3.connect(f"file:{KOK / 'healmenu.db'}?mode=ro", uri=True)
_hedef = sqlite3.connect(KOPYA)
_kaynak.backup(_hedef)
_hedef.close()
_kaynak.close()
os.environ["CUREMENU_DB_PATH"] = str(KOPYA)  # src.config okunmadan ÖNCE

sys.path.insert(0, str(Path(__file__).resolve().parent))
import taban  # noqa: E402

from src.config import settings  # noqa: E402
from src.db.core import get_connection  # noqa: E402
from src.hibrit import ilac_besin  # noqa: E402
from src.quality import besin_karari as bk  # noqa: E402

assert Path(settings.CUREMENU_DB_PATH).resolve() == KOPYA.resolve(), "DB kopyaya yönlenmedi"
taban.db = lambda: sqlite3.connect(f"file:{KOPYA}?mode=ro", uri=True)  # tarif/menü okuması da kopyadan

TEYIT = {"Amlodipin": "amlodipine"}  # kimlik.oneriler("Amlodipin") sonucu; diğer ilaçlar zaten tanınıyor
DURUMLAR = ("a_kapali", "b_acik_teyitsiz", "c_acik_teyitli")


def sinif(k) -> str:
    if k.karar == bk.KACIN:
        return "kacin"
    if k.karar == bk.DIKKAT:
        return "dikkat"
    if k.karar == bk.KISIT_YOK:
        return "kisit_yok"
    kimlikler = set(k.kural_kimlikleri)
    if "tipik:teyit" in kimlikler or "tipik:icerik" in kimlikler:
        return "teyit"
    return "soru" if taban.sinif(k) == "soru" else "cikmaz"


def profil_durumu(profil: dict, durum: str) -> dict:
    if durum != "c_acik_teyitli":
        return profil
    return {**profil, "ilaclar": [TEYIT.get(i, i) for i in profil.get("ilaclar", [])]}


def main(ham_yolu: str, ozet_yolu: str) -> None:
    secim, _ = taban.kirk_besin(taban.tarifler())
    assert len(secim) == 40
    ham = open(ham_yolu, "w", encoding="utf-8")
    ozet: dict = {"besin_sayisi": len(secim), "durum": {}}
    # c) için taslak: GERÇEK model kapısı. Kopyada önceden kayıt yok (doğrulanır); üretilen liste ham dosyaya yazılır.
    settings.HIBRIT_KATMAN = True
    with get_connection() as c:
        once = c.execute("SELECT count(*) FROM bilgi_onbellegi WHERE tur='ilac_besin_taslak'").fetchone()[0]
    ozet["ilac_besin_taslak_once"] = once
    uretildi = ilac_besin.uret_ve_yaz("amlodipine")
    liste = ilac_besin.liste("amlodipine")
    ozet["llm_uretildi"] = bool(uretildi)
    ozet["llm_liste"] = liste
    print(f"== LLM kapısı: uret_ve_yaz('amlodipine') -> {uretildi}; önce={once}; liste={liste}", file=ham)

    for durum in DURUMLAR:
        settings.HIBRIT_KATMAN = durum != "a_kapali"
        ozet["durum"][durum] = {}
        for pad, profil in taban.PROFILLER.items():
            prof = profil_durumu(profil, durum)
            sayac = Counter()
            nedenler: dict[str, list] = defaultdict(list)
            for ad in secim:
                k, _ = taban.kart(prof, ad)
                s = sinif(k)
                sayac[s] += 1
                print(f"{durum} | {pad} | {ad} | {k.karar} | {list(k.kural_kimlikleri)} | {s}", file=ham)
                if s == "cikmaz":
                    for kimlik in (k.kural_kimlikleri or ("(kimliksiz)",)):
                        nedenler[kimlik].append(f"{pad} | {ad}")
            ozet["durum"][durum][pad] = {"sayac": dict(sayac), "nedenler": {k: v for k, v in nedenler.items()}}
    ham.close()
    Path(ozet_yolu).write_text(json.dumps(ozet, ensure_ascii=False, indent=1), encoding="utf-8")
    for durum in DURUMLAR:
        toplam = Counter()
        for pad in taban.PROFILLER:
            toplam.update(ozet["durum"][durum][pad]["sayac"])
        print(durum, dict(toplam), "cikmaz_orani=", round(toplam["cikmaz"] / 200, 4))
    print("llm_uretildi=", ozet["llm_uretildi"], "liste_uzunluk=", None if liste is None else len(liste))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
