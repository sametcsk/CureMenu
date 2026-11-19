"""Birebir kopya doğrulanmış tarifleri `aktif=0` yapar (silme YOK). Tekrar çalıştırılabilir.

Varsayılan KURU ÇALIŞTIRMADIR. `--apply` yazar: önce DB yedeği alır, yalnız hâlâ aktif olan kopyaları kapatır.
Korunacak nüsha DB'de yoksa kopya kapatılmaz (tarif kaybolmaz). Geri alma: `UPDATE verified_recipes SET aktif = 1
WHERE recipe_id = ?` ya da yedekten dönüş.

Kimlikler docs/operasyon/birlestirme_sonrasi_teshisler_a_e.md (c) ile aynıdır; malzeme listeleri birebir eşittir.
Kural: eski kimlik kalır; Quark'ta kurucu kararıyla `salata` kategorisindeki kalır.

Kullanım:
    python scripts/kopya_tarif_pasifle.py                       # kuru
    python scripts/kopya_tarif_pasifle.py --apply [--db-path X]
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.backfill_recipe_macros import create_db_backup, get_default_db_path  # noqa: E402

# (korunan, pasifleştirilen)
KOPYALAR: tuple[tuple[str, str], ...] = (
    ("tiktok_7593790492081458439", "tiktok_7686154993098968328"),  # Fit Limon Topları
    ("tiktok_7634623094761524487", "tiktok_7685799764574620946"),  # Banana Bread Balls
    ("tiktok_7685427646313827592", "tiktok_7630895198893083911"),  # Ton Balıklı Quark Salatası (salata kalır)
    ("tiktok_7617562213888314642", "tiktok_7685047703444770066"),  # 10 Dakikada Fırında Lahmacun
    ("tiktok_7600841304943168776", "tiktok_7684677186271317255"),  # Kuru Kayısılı Sütlü Karışım
)


def _aktif(conn: sqlite3.Connection, recipe_id: str) -> int | None:
    satir = conn.execute("SELECT aktif FROM verified_recipes WHERE recipe_id = ?", (recipe_id,)).fetchone()
    return None if satir is None else int(satir[0])


def calistir(db_path: str, apply: bool = False, yedek_dizini: str | None = None) -> dict:
    conn = sqlite3.connect(db_path)
    try:
        pasiflenecek, atlanan = [], []
        for kalan, pasif in KOPYALAR:
            if _aktif(conn, pasif) != 1:
                continue  # yok ya da zaten kapalı: yapılacak bir şey yok
            if _aktif(conn, kalan) != 1:
                atlanan.append(pasif)  # korunacak nüsha yok/kapalı: tek kopyayı kapatma
                continue
            pasiflenecek.append(pasif)
        yedek, pasiflenen = None, []
        if apply and pasiflenecek:
            conn.close()
            yedek = create_db_backup(db_path, backup_dir=yedek_dizini)
            conn = sqlite3.connect(db_path)
            with conn:
                for rid in pasiflenecek:
                    conn.execute("UPDATE verified_recipes SET aktif = 0 WHERE recipe_id = ? AND aktif = 1", (rid,))
            pasiflenen = list(pasiflenecek)
        return {"apply": apply, "pasiflenecek": pasiflenecek, "pasiflenen": pasiflenen, "atlanan": atlanan, "yedek": yedek}
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="aktif=0 yazar (önce yedek); varsayılan kuru çalıştırma")
    parser.add_argument("--db-path", default=None, help="SQLite veritabanı yolu")
    args = parser.parse_args()
    rapor = calistir(args.db_path or get_default_db_path(), apply=args.apply)
    print(f"=== KOPYA TARİF PASİFLEŞTİRME [{'APPLY' if args.apply else 'KURU (DB DEĞİŞMEDİ)'}] ===")
    print(f"Pasifleştirilecek: {len(rapor['pasiflenecek'])} | pasifleştirilen: {len(rapor['pasiflenen'])} | "
          f"atlanan (korunan nüsha yok): {len(rapor['atlanan'])}")
    for rid in rapor["pasiflenecek"]:
        print(f"- {rid}")
    if rapor["yedek"]:
        print(f"Yedek: {rapor['yedek']}")


if __name__ == "__main__":
    main()
