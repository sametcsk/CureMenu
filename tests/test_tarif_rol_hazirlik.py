import shutil
import sqlite3
from pathlib import Path

from scripts.tarif_rol_ve_porsiyon_hazirla import PLANLANAN_DUZELTMELER, calistir


def test_b1_b2_b6_dry_run_ve_kopya_apply(tmp_path: Path) -> None:
    tmp_db = tmp_path / "test_healmenu.db"
    shutil.copy2("healmenu.db", tmp_db)

    dry = calistir(db_path=str(tmp_db), apply=False)
    assert dry["apply"] is False
    assert dry["duzeltme_sayisi"] == len(PLANLANAN_DUZELTMELER) == 9
    assert all(s["tam_hesaplandi"] and s["inceleme_nedeni"] is None for s in dry["satirlar"])

    applied = calistir(db_path=str(tmp_db), apply=True)
    assert applied["apply"] is True
    assert applied["backup_path"] is not None

    conn = sqlite3.connect(tmp_db)
    conn.row_factory = sqlite3.Row
    lavaş = conn.execute(
        "SELECT kategori, porsiyon, kalori, besin_kaynagi FROM verified_recipes WHERE recipe_id=?",
        ("tiktok_7673176405269679368",),
    ).fetchone()
    disk = conn.execute(
        "SELECT kategori, porsiyon, kalori, besin_kaynagi FROM verified_recipes WHERE recipe_id=?",
        ("tiktok_7596406054129241362",),
    ).fetchone()
    bar = conn.execute(
        "SELECT kategori, porsiyon, kalori, besin_kaynagi FROM verified_recipes WHERE recipe_id=?",
        ("tiktok_7576754038339947783",),
    ).fetchone()
    usda_sayisi = conn.execute(
        "SELECT COUNT(*) FROM verified_recipes WHERE besin_kaynagi='usda_sr_legacy_v1'"
    ).fetchone()[0]
    conn.close()

    assert lavaş["kategori"] == "yardımcı"
    assert lavaş["besin_kaynagi"] == "usda_sr_legacy_v1"
    assert abs(lavaş["kalori"] - 108.9) < 0.2

    assert disk["kategori"] == "tatlı"
    assert disk["porsiyon"] == "9 porsiyon"
    assert disk["besin_kaynagi"] == "usda_sr_legacy_v1"

    assert bar["kategori"] == "ara öğün"
    assert bar["porsiyon"] == "10 porsiyon"
    assert abs(bar["kalori"] - 214.0) < 0.2
    assert usda_sayisi >= 35
