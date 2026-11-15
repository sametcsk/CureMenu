"""İlaç kimlik kataloğunu RxNorm'dan derler (Görev 74 Aşama 1 adım 3).

Kaynak: NLM RxNorm "Current Prescribable Content" alt kümesi, RxNav REST üzerinden (anahtarsız, lisans gerektirmez):
yalnız etken madde (IN) ve çok etkenli (MIN) kavramlar. Katalog yalnız KİMLİK taşır (rxcui, ad, tür); etkileşim kuralı,
seviye ya da klinik değer YOK. Kurallar `medications_unified.json` / kanıt kaydında kalır.

Kullanım:
    python scripts/ilac_kimlik_kur.py --indir .tmp/g74/rxnorm --cikti .tmp/g74/ilac_kimlikleri.json
    python scripts/ilac_kimlik_kur.py --ham-dizin .tmp/g74/rxnorm --cikti ...   (indirmeden, var olan ham dosyalarla)

Korumalı yol (`src/rules/ilac_kimlikleri.json`) bu betikle YAZILMAZ (Görev 43); çıktı kapı açıkken yerine konur.
Kurallı 16 ilacın kanonik adı katalogda yoksa betik durur (sessiz düşme yok).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

KAVRAM_URL = "https://rxnav.nlm.nih.gov/REST/Prescribe/allconcepts.json?tty=IN+MIN"
SURUM_URL = "https://rxnav.nlm.nih.gov/REST/version.json"
HAM_KAVRAM = "prescribe_in_min.json"
HAM_SURUM = "version.json"
TURLER = ("IN", "MIN")


def _indir(url: str, hedef: Path) -> None:
    istek = urllib.request.Request(url, headers={"User-Agent": "curemenu-katalog-derleyici", "Accept": "application/json"})
    with urllib.request.urlopen(istek, timeout=60) as yanit:  # noqa: S310 — sabit https adresi
        hedef.write_bytes(yanit.read())


def derle(ham_dizin: Path) -> dict:
    from src.rules.registry import load_medications_unified

    ham = (ham_dizin / HAM_KAVRAM).read_bytes()
    surum = json.loads((ham_dizin / HAM_SURUM).read_text(encoding="utf-8"))
    kavramlar = json.loads(ham)["minConceptGroup"]["minConcept"]
    kimlikler = sorted(
        {(str(k["rxcui"]), str(k["name"]), str(k["tty"])) for k in kavramlar if k.get("tty") in TURLER},
        key=lambda s: (s[1].casefold(), s[0]),
    )
    adlar = {ad.casefold() for _, ad, _ in kimlikler}
    eksik = [m["id"] for m in load_medications_unified()["medications"] if m["id"].casefold() not in adlar]
    if eksik:
        raise SystemExit(f"kurallı ilaç katalogda yok, durdu: {eksik}")
    return {
        "kaynak": {
            "ad": "NLM RxNorm Current Prescribable Content (RxNav REST)",
            "url": KAVRAM_URL,
            "surum": surum["version"],
            "api_surumu": surum.get("apiVersion"),
            "indirme_tarihi": date.today().isoformat(),
            "ham_sha256": hashlib.sha256(ham).hexdigest(),
            "lisans": "Prescribable alt kümesi için NLM lisansı gerekmez",
            "kapsam": "yalnız kimlik (IN etken madde, MIN çok etkenli); etkileşim kuralı içermez",
        },
        "alanlar": ["rxcui", "ad", "tur"],
        "kimlikler": [list(s) for s in kimlikler],
    }


def main() -> None:
    p = argparse.ArgumentParser()
    grup = p.add_mutually_exclusive_group(required=True)
    grup.add_argument("--indir", type=Path, help="ham dosyaları bu dizine indir, sonra derle")
    grup.add_argument("--ham-dizin", type=Path, help="var olan ham dosyalarla derle")
    p.add_argument("--cikti", type=Path, required=True)
    a = p.parse_args()
    if a.cikti.resolve().is_relative_to((Path(__file__).resolve().parents[1] / "src").resolve()):
        raise SystemExit("korumalı yol betikle yazılmaz (Görev 43); çıktıyı .tmp altına ver")
    ham_dizin = a.indir or a.ham_dizin
    if a.indir:
        ham_dizin.mkdir(parents=True, exist_ok=True)
        _indir(KAVRAM_URL, ham_dizin / HAM_KAVRAM)
        _indir(SURUM_URL, ham_dizin / HAM_SURUM)
    katalog = derle(ham_dizin)
    a.cikti.parent.mkdir(parents=True, exist_ok=True)
    a.cikti.write_text(json.dumps(katalog, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    turler = {t: sum(1 for k in katalog["kimlikler"] if k[2] == t) for t in TURLER}
    print(f"kimlik={len(katalog['kimlikler'])} {turler} surum={katalog['kaynak']['surum']} "
          f"ham_sha256={katalog['kaynak']['ham_sha256'][:12]}… cikti={a.cikti}")


if __name__ == "__main__":
    main()
