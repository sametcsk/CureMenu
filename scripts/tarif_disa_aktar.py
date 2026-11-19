"""Görev 79: yerel veritabanından YALNIZ `verified_recipes` tablosunu JSON'a aktarır (kullanıcı verisi yok).

Çıktı repoya girmez (`.gitignore`: `tarif_aktarim*.json`). `icerik_kaynagi` dahil tüm sütunlar olduğu gibi taşınır.
Kullanım: python scripts/tarif_disa_aktar.py --db-path healmenu.db --cikti .tmp/tarif_aktarim.json
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

TABLO = "verified_recipes"


def disa_aktar(db_yolu: Path, cikti: Path) -> int:
    baglanti = sqlite3.connect(f"file:{db_yolu.as_posix()}?mode=ro", uri=True)
    try:
        kolonlar = [satir[1] for satir in baglanti.execute(f"PRAGMA table_info({TABLO})")]
        if not kolonlar:
            raise SystemExit(f"{TABLO} tablosu bulunamadı: {db_yolu}")
        ham = baglanti.execute(f"SELECT {', '.join(kolonlar)} FROM {TABLO} ORDER BY recipe_id").fetchall()
    finally:
        baglanti.close()
    satirlar = [dict(zip(kolonlar, satir)) for satir in ham]
    cikti.parent.mkdir(parents=True, exist_ok=True)
    cikti.write_text(
        json.dumps({"tablo": TABLO, "kolonlar": kolonlar, "satirlar": satirlar}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    return len(satirlar)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ayri = argparse.ArgumentParser(description=__doc__)
    ayri.add_argument("--db-path", type=Path, required=True)
    ayri.add_argument("--cikti", type=Path, default=Path(".tmp/tarif_aktarim.json"))
    args = ayri.parse_args()
    sayi = disa_aktar(args.db_path, args.cikti)
    print(f"{sayi} tarif dışa aktarıldı -> {args.cikti}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
