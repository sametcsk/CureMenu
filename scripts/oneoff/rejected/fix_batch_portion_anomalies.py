"""Verified recipes tablosundaki parti/adet porsiyon uyumsuzluklarını düzelten script.

UYGULANMAYACAK — döngüsel: porsiyon sayısını USDA toplamını üreticinin adet
kalorisine bölerek türetiyor; sonuç tanım gereği üreticinin sayısına eşit çıkar
ve bağımsız kontrol kaybolur. Ayrıca kısmi (tam_hesaplandi=False) toplamları
kullanıyor (örn. Fit Kayısı Topları 521.3). Yerine: yol haritası Faz 1.1 verim
kuralı.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
from datetime import datetime, timezone
from typing import Any

# Onaylanan 10 Parti / Adet Porsiyon Güncellemesi (ID -> Yeni Porsiyon Metni)
BATCH_PORTION_UPDATES: dict[str, str] = {
    "tiktok_7582318483505974535": "30 adet",  # Köz Biberden Cips (787.1 / 26 = 30.27)
    "tiktok_7580784403081612551": "26 adet",  # Elmadan Marshmallow (438.0 / 17 = 25.76)
    "tiktok_7582660038515248402": "22 adet",  # Leblebi Topları (1006.0 / 45 = 22.36)
    "tiktok_7598626164361432338": "9 adet",   # 3 Malzemeli Cevizli Kurabiye (738.6 / 82 = 9.01)
    "tiktok_7591177547493248264": "9 adet",   # Unsuz Fit Poğaça (895.5 / 105 = 8.53)
    "tiktok_7580412463712095495": "8 adet",   # Fıstık Ezmeli Yulaf Topları (721.1 / 93 = 7.75)
    "tiktok_7587854062469582098": "6 adet",   # Ballı Portakal Topları (334.2 / 54 = 6.19)
    "tiktok_7588239757583387922": "6 adet",   # Ballı Kar Topları (353.3 / 59 = 5.99)
    "tiktok_7576387687469288711": "6 adet",   # Fit Kayısı Topları (521.3 / 90 = 5.79)
    "tiktok_7578944984255188242": "4 adet",   # 2 Malzemeli Cennet Hurmalı Kurabiye (235.2 / 61 = 3.86)
}


def create_db_backup(db_path: str, backup_dir: str | None = None) -> str:
    """Veritabanı üzerinde işlem yapmadan önce .tmp/backups altına yedek alır."""
    if not backup_dir:
        backup_dir = os.path.join(".tmp", "backups")
    os.makedirs(backup_dir, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_filename = f"backup_verified_recipes_portion_fix_{timestamp}.db"
    backup_path = os.path.join(backup_dir, backup_filename)
    shutil.copy2(db_path, backup_path)
    file_size_kb = os.path.getsize(backup_path) / 1024.0
    print(f"\n[BACKUP] Güvenlik yedeği alındı: {backup_path} ({file_size_kb:.1f} KB)")
    return backup_path


def apply_batch_portion_fixes(
    db_path: str = "healmenu.db",
    dry_run: bool = True,
    backup_dir: str | None = None,
) -> dict[str, Any]:
    """Parti porsiyonu uyumsuzluklarını dry-run veya apply modunda günceller."""
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Veritabanı bulunamadı: {db_path}")

    backup_path = None
    if not dry_run:
        backup_path = create_db_backup(db_path, backup_dir=backup_dir)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    updated_recipes = []

    for recipe_id, new_portion in BATCH_PORTION_UPDATES.items():
        row = cursor.execute(
            "SELECT recipe_id, ad, porsiyon, kalori FROM verified_recipes WHERE recipe_id = ?",
            (recipe_id,),
        ).fetchone()

        if not row:
            continue

        old_portion = row["porsiyon"]
        recipe_name = row["ad"]

        updated_recipes.append({
            "id": recipe_id,
            "ad": recipe_name,
            "old_porsiyon": old_portion,
            "new_porsiyon": new_portion,
            "kalori": row["kalori"],
        })

        if not dry_run:
            cursor.execute(
                "UPDATE verified_recipes SET porsiyon = ? WHERE recipe_id = ?",
                (new_portion, recipe_id),
            )

    if not dry_run:
        conn.commit()
    conn.close()

    return {
        "dry_run": dry_run,
        "backup_path": backup_path,
        "updated": updated_recipes,
    }


def main():
    parser = argparse.ArgumentParser(description="Parti/adet porsiyon düzeltici CLI.")
    parser.add_argument(
        "--apply",
        action="store_true",
        default=False,
        help="Değişiklikleri veritabanına uygular. Belirtilmezse dry-run modunda çalışır.",
    )
    parser.add_argument(
        "--db-path",
        default="healmenu.db",
        help="Veritabanı dosya yolu (varsayılan: healmenu.db)",
    )

    args = parser.parse_args()
    dry_run = not args.apply

    mode_label = "DRY-RUN (Sadece Simülasyon)" if dry_run else "APPLY (Canlı Güncelleme)"
    print(f"=== BATCH PORTION ANOMALY FIXER [{mode_label}] ===")
    print(f"Hedef Veritabanı: {args.db_path}\n")

    result = apply_batch_portion_fixes(db_path=args.db_path, dry_run=dry_run)

    print(f"{'ID':<30} | {'Tarif Adı':<35} | {'Eski Porsiyon':<15} -> {'Yeni Porsiyon':<15}")
    print("-" * 105)
    for u in result["updated"]:
        print(f"{u['id']:<30} | {u['ad']:<35} | {str(u['old_porsiyon']):<15} -> {u['new_porsiyon']:<15}")

    print("-" * 105)
    print(f"Toplam Güncellenen / Eşleşen Tarif: {len(result['updated'])}")
    if dry_run:
        print("\n[UYARI] Bu bir DRY-RUN çalıştırmasıdır. Veritabanında hiçbir değişiklik yapılmadı.")
        print("Uygulamak için: python scripts/fix_batch_portion_anomalies.py --apply")
    else:
        print(f"\n[BAŞARILI] {len(result['updated'])} tarifin porsiyonu güncellendi.")


if __name__ == "__main__":
    main()
