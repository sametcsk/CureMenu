"""Birebir kopya tarifler `aktif=0` yapılır (silme yok); betik kuru çalışır, tekrar çalıştırılabilir."""
import json
import sqlite3

import pytest

from scripts.kopya_tarif_pasifle import KOPYALAR, calistir


def _ekle(db_path, rid, aktif=1):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, onaylayan_uzman, created_at, aktif) "
        "VALUES (?, 'Kopya', 'ana yemek', ?, 'dyt-test', '2026-09-16T00:00:00Z', ?)",
        (rid, json.dumps(["yumurta"]), aktif),
    )
    conn.commit()
    conn.close()


def _aktif(db_path, rid):
    conn = sqlite3.connect(db_path)
    try:
        satir = conn.execute("SELECT aktif FROM verified_recipes WHERE recipe_id = ?", (rid,)).fetchone()
    finally:
        conn.close()
    return None if satir is None else satir[0]


@pytest.fixture()
def hazir_db(test_db_path):
    import src.database as db

    db._ensure_db()
    return test_db_path


def test_kopya_listesi_bes_cift_ve_quark_salata_kalir():
    assert len(KOPYALAR) == 5
    pasifler = {p for _, p in KOPYALAR}
    korunanlar = {k for k, _ in KOPYALAR}
    assert not (pasifler & korunanlar)
    assert "tiktok_7685427646313827592" in korunanlar  # Quark: salata kategorisindeki kalır
    assert "tiktok_7630895198893083911" in pasifler


def test_kuru_calistirma_yazmaz(hazir_db):
    kalan, pasif = KOPYALAR[0]
    _ekle(hazir_db, kalan)
    _ekle(hazir_db, pasif)
    rapor = calistir(str(hazir_db), apply=False)
    assert _aktif(hazir_db, pasif) == 1
    assert rapor["pasiflenecek"] == [pasif] and rapor["yedek"] is None


def test_apply_pasiflestirir_silmez_ve_tekrar_calisabilir(hazir_db, tmp_path):
    kalan, pasif = KOPYALAR[0]
    _ekle(hazir_db, kalan)
    _ekle(hazir_db, pasif)
    ilk = calistir(str(hazir_db), apply=True, yedek_dizini=str(tmp_path))
    assert ilk["pasiflenen"] == [pasif] and ilk["yedek"]
    assert _aktif(hazir_db, pasif) == 0 and _aktif(hazir_db, kalan) == 1
    ikinci = calistir(str(hazir_db), apply=True, yedek_dizini=str(tmp_path))
    assert ikinci["pasiflenen"] == [] and ikinci["yedek"] is None  # değişecek bir şey yok: yedek de yok


def test_kalan_yoksa_pasiflestirmez(hazir_db):
    """Korunacak kopya DB'de yoksa tek nüsha pasifleştirilmez (tarif kaybolmaz)."""
    _, pasif = KOPYALAR[1]
    _ekle(hazir_db, pasif)
    rapor = calistir(str(hazir_db), apply=True)
    assert _aktif(hazir_db, pasif) == 1
    assert rapor["atlanan"] == [pasif]
