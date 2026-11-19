"""Öğün rolüne göre porsiyon & kategori temizliği (B1 + B2 + B6, 9 tarif + kategori düzeltmesi).

Varsayılan mod DRY-RUN'dır: veritabanına yazmaz, yalnızca önceki/sonraki farkı ve
`calculate_recipe_nutrition` sonucunu doğrular. Gerçek yazım yalnız `--apply` ile
ve otomatik `.tmp/backups/` yedeği alınarak çalışır.

Öğün Rolü İlkesi:
- `ana yemek` / `kahvaltı`: Gerçek ana öğün olarak önerilebilecek doyurucu yemekler.
- `tatlı` / `ara öğün` / `içecek`: Ana öğün yerine konmaz; acıkınca veya zararlı
  paketli ürün yerine sağlıklı alternatif (`snack`) olarak sunulur.
- `yardımcı`: Tek başına öğün olmayan temel bileşen (ör. sade tam buğday lavaş).
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.backfill_recipe_macros import (  # noqa: E402
    _inceleme_nedeni,
    create_db_backup,
    get_default_db_path,
    run_backfill,
)
from src.quality.nutrition import calculate_recipe_nutrition  # noqa: E402


@dataclass(frozen=True)
class TarifDuzeltme:
    recipe_id: str
    ad: str
    ogun_rolu: str
    yeni_kategori: str
    yeni_porsiyon: str
    aciklama: str


# B1 + B2 + B6: malzemeleri %100 USDA SR Legacy'de çözülen, yalnız porsiyon/kategori netleştirmesi bekleyen 9 tarif
PLANLANAN_DUZELTMELER: tuple[TarifDuzeltme, ...] = (
    # --- Gerçek Ana Öğünler (Sabah / Öğle / Akşam) ---
    TarifDuzeltme(
        recipe_id="tiktok_7571915891684773138",
        ad="Ev Yapımı Döner",
        ogun_rolu="ana_ogun (öğle/akşam)",
        yeni_kategori="ana yemek",
        yeni_porsiyon="5 porsiyon",
        aciklama="4-6 porsiyon aralığı -> sabit 5 porsiyon (~307 kcal/porsiyon)",
    ),
    TarifDuzeltme(
        recipe_id="tiktok_7591177547493248264",
        ad="Unsuz Fit Poğaça",
        ogun_rolu="ana_ogun (kahvaltı/tuzlu ara öğün)",
        yeni_kategori="kahvaltı",
        yeni_porsiyon="4 porsiyon",
        aciklama="Tüm tepsi 895.5 kcal -> 4 porsiyon (~2'şer poğaça, ~224 kcal/porsiyon)",
    ),
    TarifDuzeltme(
        recipe_id="tiktok_7593060481737231623",
        ad="Elmalı Pancake",
        ogun_rolu="ana_ogun_veya_atistirmalik",
        yeni_kategori="kahvaltı",
        yeni_porsiyon="4 porsiyon",
        aciklama="20 mini dilim (821.8 kcal toplam) -> 4 porsiyon (5 adet/porsiyon, ~205.5 kcal)",
    ),
    # --- Zararlı Abur Cubur Alternatifi / Atıştırmalık (Ana öğün yerine önerilmez) ---
    TarifDuzeltme(
        recipe_id="tiktok_7596406054129241362",
        ad="Çıtır Çikolata Diskleri",
        ogun_rolu="atistirmalik_alternatif (tatlı krizi)",
        yeni_kategori="tatlı",
        yeni_porsiyon="9 porsiyon",
        aciklama="Paketli çikolata yerine 1 disk = 1 porsiyon (191.7 kcal)",
    ),
    TarifDuzeltme(
        recipe_id="tiktok_7580784403081612551",
        ad="Elmadan Marshmallow",
        ogun_rolu="atistirmalik_alternatif (hafif tatlı)",
        yeni_kategori="tatlı",
        yeni_porsiyon="4 porsiyon",
        aciklama="Tüm kap 438.0 kcal (eski 17 kcal hatalıydı) -> 4 porsiyon (109.5 kcal/porsiyon)",
    ),
    TarifDuzeltme(
        recipe_id="tiktok_7634985645399674120",
        ad="Tahin Pekmezli Kurabiye",
        ogun_rolu="atistirmalik_alternatif (çay yanı)",
        yeni_kategori="tatlı",
        yeni_porsiyon="6 porsiyon",
        aciklama="1 kurabiye = 1 porsiyon (88.4 kcal; 2 kurabiye seçilirse ~177 kcal)",
    ),
    TarifDuzeltme(
        recipe_id="tiktok_7576754038339947783",
        ad="Protein Bar",
        ogun_rolu="atistirmalik_alternatif (açlık/spor arası)",
        yeni_kategori="ara öğün",
        yeni_porsiyon="10 porsiyon",
        aciklama="2140.1 kcal tüm tepsi -> 10 bar dilimi (214.0 kcal/dilim)",
    ),
    TarifDuzeltme(
        recipe_id="tiktok_7678755466918268167",
        ad="Ev Yapımı Yulaf Sütü",
        ogun_rolu="icecek_alternatif",
        yeni_kategori="içecek",
        yeni_porsiyon="2 porsiyon",
        aciklama="450-550 ml aralığı -> 2 porsiyon (~250 ml/porsiyon, 186.2 kcal)",
    ),
    # --- Tek Başına Ana Öğün Olmayan Temel Bileşen ---
    TarifDuzeltme(
        recipe_id="tiktok_7673176405269679368",
        ad="Ev Yapımı Tam Buğday Lavaş",
        ogun_rolu="temel_bilesen (yardımcı, ana öğün değil)",
        yeni_kategori="yardımcı",
        yeni_porsiyon="3 porsiyon",
        aciklama="ana yemek -> yardımcı (tek başına akşam yemeği önerilmesin); 1 lavaş = 108.9 kcal",
    ),
)


def calistir(db_path: str, apply: bool = False, yedek_dizini: str | None = None) -> dict:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    hazir_satirlar = []
    for d in PLANLANAN_DUZELTMELER:
        row = conn.execute(
            "SELECT recipe_id, ad, kategori, porsiyon, kalori, besin_kaynagi, malzemeler_json "
            "FROM verified_recipes WHERE recipe_id = ?",
            (d.recipe_id,),
        ).fetchone()
        if row is None:
            raise RuntimeError(f"Tarif bulunamadı: {d.recipe_id}")
        malz = json.loads(row["malzemeler_json"] or "[]")
        sonuc = calculate_recipe_nutrition(malzemeler=malz, porsiyon_sayisi=d.yeni_porsiyon, conn=conn)
        inc = _inceleme_nedeni(sonuc.kalori, d.yeni_porsiyon)
        hazir_satirlar.append(
            {
                "recipe_id": d.recipe_id,
                "ad": row["ad"],
                "ogun_rolu": d.ogun_rolu,
                "eski_kategori": row["kategori"],
                "yeni_kategori": d.yeni_kategori,
                "eski_porsiyon": row["porsiyon"],
                "yeni_porsiyon": d.yeni_porsiyon,
                "eski_kalori": row["kalori"],
                "yeni_kalori": sonuc.kalori,
                "tam_hesaplandi": sonuc.tam_hesaplandi,
                "inceleme_nedeni": inc,
                "aciklama": d.aciklama,
            }
        )
        if not sonuc.tam_hesaplandi or inc is not None:
            raise RuntimeError(f"Güvenlik kontrolü geçmedi ({d.recipe_id}): tam={sonuc.tam_hesaplandi}, inc={inc}")

    backup_path = None
    if apply:
        conn.close()
        backup_path = create_db_backup(db_path, backup_dir=yedek_dizini)
        conn = sqlite3.connect(db_path)
        with conn:
            for s in hazir_satirlar:
                conn.execute(
                    "UPDATE verified_recipes SET kategori = ?, porsiyon = ? WHERE recipe_id = ?",
                    (s["yeni_kategori"], s["yeni_porsiyon"], s["recipe_id"]),
                )
        conn.close()
        backfill_res = run_backfill(
            db_path=db_path,
            dry_run=False,
            only_complete=True,
            include_approx=True,
            verbose=False,
            backup_dir=yedek_dizini,
        )
    else:
        conn.close()
        backfill_res = run_backfill(
            db_path=db_path,
            dry_run=True,
            only_complete=True,
            include_approx=True,
            verbose=False,
        )

    return {
        "apply": apply,
        "backup_path": backup_path,
        "duzeltme_sayisi": len(hazir_satirlar),
        "satirlar": hazir_satirlar,
        "mevcut_backfill_tam": backfill_res["full"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="B1+B2+B6 porsiyon ve öğün rolü hazırlık aracı")
    parser.add_argument("--apply", action="store_true", help="Değişiklikleri DB'ye uygular ve USDA backfill çalıştırır")
    parser.add_argument("--db-path", type=str, default=None, help="SQLite veritabanı yolu")
    args = parser.parse_args()

    db_path = args.db_path or get_default_db_path()
    rapor = calistir(db_path=db_path, apply=args.apply)
    mod = "APPLY" if args.apply else "DRY-RUN (DB DEĞİŞMEDİ)"
    print(f"=== ÖĞÜN ROLÜ & PORSİYON PLANI [{mod}] ===")
    if rapor["backup_path"]:
        print(f"Yedek: {rapor['backup_path']}")
    for s in rapor["satirlar"]:
        print(
            f"- {s['ad']} [{s['ogun_rolu']}]: "
            f"kat {s['eski_kategori']} -> {s['yeni_kategori']} | "
            f"por '{s['eski_porsiyon']}' -> '{s['yeni_porsiyon']}' | "
            f"kcal {s['eski_kalori']} -> {s['yeni_kalori']}"
        )
    print(f"Doğrulanan tam tarif sayısı (--only-complete): {rapor['duzeltme_sayisi']} / {len(PLANLANAN_DUZELTMELER)}")


if __name__ == "__main__":
    main()
