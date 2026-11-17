"""Görev 74 Aşama 1 (T1): `HIBRIT_KATMAN` kapalıyken davranışın "bugün" ile birebir aynı kaldığını kilitleyen referans.

Bir kez, Aşama 0 merge'ünden (main `be9cdfe`) sonra üretilir: 5 taban profili × taban 40 besini için
`karar_kartlari(...).sozluk()` çıktısı `tests/fixtures/hibrit_kapali_referans.json`'a yazılır. Besin adları dosyaya
sabitlenir; test gerçek DB okumaz. Kişisel veri yok (sentetik profiller, `eval/gorev74/taban.py`).

Kullanım: python scripts/hibrit_kapali_referans.py tests/fixtures/hibrit_kapali_referans.json
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))
sys.path.insert(0, str(KOK / "eval" / "gorev74"))

import taban  # noqa: E402
from src.quality.besin_karari import karar_kartlari  # noqa: E402
from src.quality.food_constraints import resolve_food_constraints  # noqa: E402


def main(cikti: str) -> None:
    from src.config import settings

    settings.HIBRIT_KATMAN = False  # referans KAPALI davranıştır (varsayılan açık)
    besinler, _ = taban.kirk_besin(taban.tarifler())
    vakalar = []
    for ad, profil in taban.PROFILLER.items():
        fc = resolve_food_constraints(profil)
        kartlar = karar_kartlari(fc, profil.get("ilaclar", []), profil.get("hastaliklar", []), besinler)
        vakalar.append({"profil_adi": ad, "profil": profil, "kartlar": [k.sozluk() for k in kartlar]})
    surum = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=KOK).stdout.strip()
    veri = {"aciklama": "HIBRIT_KATMAN kapalı referansı (Görev 74 Aşama 1 T1); elle düzenlenmez, betikle üretilir.",
            "uretildigi_commit": surum, "besinler": besinler, "vakalar": vakalar}
    Path(cikti).write_text(json.dumps(veri, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(vakalar)} profil x {len(besinler)} besin -> {cikti}")


if __name__ == "__main__":
    main(sys.argv[1])
