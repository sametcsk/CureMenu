"""Normalize edilmiş USDA anlık görüntüsünü `core_foods` tablosuna yükler.

`scripts/build_core_foods_dataset.py` tarafından üretilen CSV'yi okur. Ağ
gerektirmez, tekrar tekrar çalıştırılabilir ve dağıtım/kurulum adımıdır.

İki davranış bilerek katıdır:

1. **Hepsi ya hiçbiri.** Dosyanın tamamı önce doğrulanır, sonra tek işlemde
   yazılır. Yarım dolu bir besin tablosu, eşleşmeyen malzemeyi "bilinmiyor"
   diye değil "yok" diye gösterir ve sessizce eksik hesaplanmış tarif üretir.
2. **Boş ile sıfır ayrıdır.** CSV'deki boş hücre `NULL` olarak yazılır, `0.0`
   olarak değil. Ölçülmemiş lif, lifsizlik değildir.

Kullanım:

    python scripts/seed_core_foods.py                       # varsayılan CSV ve DB
    python scripts/seed_core_foods.py --csv <yol> --db <yol>
"""

from __future__ import annotations

import argparse
import csv
import os
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.build_core_foods_dataset import CIKTI_ALANLARI, VARSAYILAN_CIKTI  # noqa: E402

SAYISAL_ALANLAR: tuple[str, ...] = (
    "kalori_100g",
    "protein_100g",
    "karbonhidrat_100g",
    "yag_100g",
    "lif_100g",
    "sodyum_100g",
    "potasyum_100g",
    "fosfor_100g",
)


class CoreFoodsVeriHatasi(ValueError):
    """Kaynak CSV güvenilir değil; hiçbir satır yazılmaz."""


@dataclass(frozen=True)
class SeedRaporu:
    yazilan: int
    okunan: int


def _sayiyi_coz(ham: str, alan: str, food_id: str) -> float | None:
    """Boşu `None`, sayıyı `float` yapar; sayı olmayanı reddeder.

    Sayı olmayan bir değeri sessizce `None`'a düşürmek, bozuk kaynağı eksik
    ölçüm gibi gösterirdi -- ikisi çok farklı şeylerdir ve karıştırılırsa
    hatanın kendisi görünmez olur.
    """
    metin = (ham or "").strip()
    if not metin:
        return None
    try:
        return float(metin)
    except ValueError as hata:
        raise CoreFoodsVeriHatasi(
            f"{food_id}: {alan} sayısal değil ({ham!r})"
        ) from hata


def _satiri_coz(satir: dict[str, str], satir_no: int) -> tuple:
    eksik = [alan for alan in CIKTI_ALANLARI if alan not in satir]
    if eksik:
        raise CoreFoodsVeriHatasi(f"{satir_no}. satırda eksik kolon: {eksik}")

    food_id = (satir["food_id"] or "").strip()
    if not food_id:
        raise CoreFoodsVeriHatasi(f"{satir_no}. satırda food_id boş")

    name_en = (satir["name_en"] or "").strip()
    if not name_en:
        raise CoreFoodsVeriHatasi(f"{satir_no}. satır ({food_id}): name_en boş")

    return (
        food_id,
        name_en,
        (satir["name_tr"] or "").strip() or None,
        (satir["kategori"] or "").strip() or None,
        *(_sayiyi_coz(satir[alan], alan, food_id) for alan in SAYISAL_ALANLAR),
    )


def core_foods_yukle(csv_yolu: str, db_yolu: str) -> SeedRaporu:
    """CSV'yi doğrular, sonra tek işlemde `core_foods` tablosuna yazar."""
    with open(csv_yolu, encoding="utf-8", newline="") as fh:
        okuyucu = csv.DictReader(fh)
        satirlar = [_satiri_coz(satir, no) for no, satir in enumerate(okuyucu, start=2)]

    kimlikler = [satir[0] for satir in satirlar]
    if len(set(kimlikler)) != len(kimlikler):
        raise CoreFoodsVeriHatasi("kaynak CSV'de yinelenen food_id var")

    simdi = datetime.now(timezone.utc).isoformat()
    conn = sqlite3.connect(db_yolu)
    try:
        # `created_at` çakışmada korunur: kayıt ilk ne zaman girdiyse odur,
        # her tohumlamada tazelenmesi o bilgiyi yok ederdi.
        with conn:
            conn.executemany(
                """
                INSERT INTO core_foods (
                    food_id, name_en, name_tr, kategori,
                    kalori_100g, protein_100g, karbonhidrat_100g,
                    yag_100g, lif_100g, sodyum_100g, potasyum_100g, fosfor_100g, aktif, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                ON CONFLICT(food_id) DO UPDATE SET
                    name_en = excluded.name_en,
                    name_tr = excluded.name_tr,
                    kategori = excluded.kategori,
                    kalori_100g = excluded.kalori_100g,
                    protein_100g = excluded.protein_100g,
                    karbonhidrat_100g = excluded.karbonhidrat_100g,
                    yag_100g = excluded.yag_100g,
                    lif_100g = excluded.lif_100g,
                    sodyum_100g = excluded.sodyum_100g,
                    potasyum_100g = excluded.potasyum_100g,
                    fosfor_100g = excluded.fosfor_100g,
                    aktif = 1
                """,
                [satir + (simdi,) for satir in satirlar],
            )
    finally:
        conn.close()

    return SeedRaporu(yazilan=len(satirlar), okunan=len(satirlar))


def main(argv: list[str] | None = None) -> int:
    from src.config import settings

    ayrıstirici = argparse.ArgumentParser(description=__doc__)
    ayrıstirici.add_argument("--csv", default=VARSAYILAN_CIKTI)
    ayrıstirici.add_argument("--db", default=None)
    args = ayrıstirici.parse_args(argv)

    db_yolu = args.db or settings.CUREMENU_DB_PATH
    if not os.path.exists(args.csv):
        print(
            f"Kaynak CSV yok: {args.csv}\n"
            "Önce: python scripts/build_core_foods_dataset.py --indir",
            file=sys.stderr,
        )
        return 1

    rapor = core_foods_yukle(args.csv, db_yolu)
    print(f"{rapor.yazilan} gıda yüklendi -> {db_yolu}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
