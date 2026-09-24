"""Tests for batch portion anomaly fix script (UYGULANMADI — atlanıyor)."""
from __future__ import annotations

import os
import sqlite3
import pytest

pytest.skip(
    reason=(
        "UYGULANMAYACAK — döngüsel: porsiyon sayısını USDA toplamını üreticinin "
        "adet kalorisine bölerek türetiyor; sonuç tanım gereği üreticinin sayısına "
        "eşit çıkar ve bağımsız kontrol kaybolur. Ayrıca kısmi "
        "(tam_hesaplandi=False) toplamları kullanıyor (örn. Fit Kayısı Topları "
        "521.3). Yerine: yol haritası Faz 1.1 verim kuralı."
    ),
    allow_module_level=True,
)

from scripts.oneoff.rejected.fix_batch_portion_anomalies import (  # noqa: E402
    BATCH_PORTION_UPDATES,
    apply_batch_portion_fixes,
    create_db_backup,
)


@pytest.fixture
def temp_recipe_db(tmp_path):
    """Create a temporary sqlite db with test verified_recipes rows."""
    db_path = str(tmp_path / "test_healmenu.db")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute(
        """
        CREATE TABLE verified_recipes (
            recipe_id TEXT PRIMARY KEY,
            ad TEXT NOT NULL,
            porsiyon TEXT,
            kalori REAL,
            malzemeler_json TEXT
        )
        """
    )
    # Insert test recipes
    cursor.execute(
        "INSERT INTO verified_recipes (recipe_id, ad, porsiyon, kalori) VALUES (?, ?, ?, ?)",
        ("tiktok_7598626164361432338", "3 Malzemeli Cevizli Kurabiye", "1 adet", 82.0),
    )
    cursor.execute(
        "INSERT INTO verified_recipes (recipe_id, ad, porsiyon, kalori) VALUES (?, ?, ?, ?)",
        ("tiktok_7582318483505974535", "Köz Biberden Cips", "1 adet", 26.0),
    )
    cursor.execute(
        "INSERT INTO verified_recipes (recipe_id, ad, porsiyon, kalori) VALUES (?, ?, ?, ?)",
        ("normal_recipe_1", "Normal Tek Porsiyon Çorba", "1 porsiyon", 150.0),
    )
    conn.commit()
    conn.close()
    return db_path


def test_dry_run_does_not_modify_database(temp_recipe_db):
    """Dry run should report changes but not write to database."""
    report = apply_batch_portion_fixes(db_path=temp_recipe_db, dry_run=True)
    assert len(report["updated"]) == 2
    assert report["dry_run"] is True

    # Verify DB unchanged
    conn = sqlite3.connect(temp_recipe_db)
    cursor = conn.cursor()
    row = cursor.execute(
        "SELECT porsiyon FROM verified_recipes WHERE recipe_id = 'tiktok_7598626164361432338'"
    ).fetchone()
    assert row[0] == "1 adet"
    conn.close()


def test_apply_creates_backup_and_updates_portions(temp_recipe_db, tmp_path):
    """Apply should create a backup in .tmp/backups and update porsiyon values."""
    backup_dir = str(tmp_path / "backups")
    report = apply_batch_portion_fixes(
        db_path=temp_recipe_db, dry_run=False, backup_dir=backup_dir
    )

    assert report["dry_run"] is False
    assert len(report["updated"]) == 2
    assert report["backup_path"] is not None
    assert os.path.exists(report["backup_path"])

    # Verify DB was updated
    conn = sqlite3.connect(temp_recipe_db)
    cursor = conn.cursor()
    row_kurabiye = cursor.execute(
        "SELECT porsiyon FROM verified_recipes WHERE recipe_id = 'tiktok_7598626164361432338'"
    ).fetchone()
    assert row_kurabiye[0] == "9 adet"

    row_cips = cursor.execute(
        "SELECT porsiyon FROM verified_recipes WHERE recipe_id = 'tiktok_7582318483505974535'"
    ).fetchone()
    assert row_cips[0] == "30 adet"

    # Verify normal recipe untouched
    row_normal = cursor.execute(
        "SELECT porsiyon FROM verified_recipes WHERE recipe_id = 'normal_recipe_1'"
    ).fetchone()
    assert row_normal[0] == "1 porsiyon"
    conn.close()
