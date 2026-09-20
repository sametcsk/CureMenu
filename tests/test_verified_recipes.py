"""Verified recipes are filtered by the existing deterministic layer, not trusted blindly.

"Verified" means a human approved the recipe, not that it fits *this* profile.
Every recipe still passes through `RuleEngine`, so the celiac -> gluten ->
`allowed_prefixes: ["glutensiz"]` chain behaves exactly as it does elsewhere.
"""

import json
import sqlite3

import pytest

from src.models import AileUyesi, Cinsiyet, KullaniciProfili
from src.profile_context import resolve_profile_snapshot_from_profile
from src.verified_recipes import suz_tarifleri


def _tarif_ekle(db_path, recipe_id, ad, malzemeler, kategori="kahvaltı"):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, onaylayan_uzman, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (recipe_id, ad, kategori, json.dumps(malzemeler, ensure_ascii=False), "dyt-test", "2026-09-16T00:00:00Z"),
    )
    conn.commit()
    conn.close()


def _kural_ekle(db_path, rule_id, tetikleyici_alan, aliases, mesaj):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO expert_rules (rule_id, kural_turu, tetikleyici_alan, tetikleyici_aliases_json, "
        "mesaj, onaylayan_uzman, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (rule_id, "uyari", tetikleyici_alan, json.dumps(aliases, ensure_ascii=False),
         mesaj, "dyt-test", "2026-09-16T00:00:00Z"),
    )
    conn.commit()
    conn.close()


def _snapshot(*, hastaliklar=(), alerjiler=()):
    owner = AileUyesi(id="own", ad="Sahip", yas=40, cinsiyet=Cinsiyet.ERKEK,
                      hastaliklar=list(hastaliklar), alerjiler=list(alerjiler))
    return resolve_profile_snapshot_from_profile("acct", KullaniciProfili(ana_kullanici=owner), "kendim")


@pytest.fixture()
def hazir_db(test_db_path):
    import src.database as db

    db._ensure_db()
    return test_db_path


def test_colyak_profilinde_glutenli_tarif_elenir_glutensiz_kalir(hazir_db):
    _tarif_ekle(hazir_db, "r-glutenli", "Tam buğday tost", ["tam buğday ekmeği", "peynir", "domates"])
    _tarif_ekle(hazir_db, "r-glutensiz", "Glutensiz tost", ["glutensiz ekmek", "peynir", "domates"])

    sonuc = suz_tarifleri(_snapshot(hastaliklar=["çölyak"]))
    adlar = {tarif["ad"] for tarif in sonuc}

    assert "Glutensiz tost" in adlar
    assert "Tam buğday tost" not in adlar


def test_kisitsiz_profil_her_iki_tarifi_de_gorur(hazir_db):
    _tarif_ekle(hazir_db, "r-glutenli", "Tam buğday tost", ["tam buğday ekmeği", "peynir", "domates"])
    _tarif_ekle(hazir_db, "r-glutensiz", "Glutensiz tost", ["glutensiz ekmek", "peynir", "domates"])

    adlar = {tarif["ad"] for tarif in suz_tarifleri(_snapshot())}

    assert adlar == {"Tam buğday tost", "Glutensiz tost"}


def test_malzeme_sozlesmesi_olmayan_tarif_hic_onerilmez(hazir_db):
    """No ingredient list means nothing to verify against, so the recipe is not offered."""
    _tarif_ekle(hazir_db, "r-bos", "Malzemesiz tarif", [])

    assert suz_tarifleri(_snapshot()) == []


def test_pasif_tarif_listelenmez(hazir_db):
    _tarif_ekle(hazir_db, "r-pasif", "Kaldırılmış tarif", ["yulaf", "süt"])
    conn = sqlite3.connect(hazir_db)
    conn.execute("UPDATE verified_recipes SET aktif = 0 WHERE recipe_id = ?", ("r-pasif",))
    conn.commit()
    conn.close()

    assert suz_tarifleri(_snapshot()) == []


def test_uzman_kurali_yasak_degil_uyari_uretir(hazir_db):
    """Expert rules add clinical context; the single banning authority stays the catalog."""
    _tarif_ekle(hazir_db, "r-yulaf", "Yulaf ezmesi", ["yulaf", "su", "muz"])
    _kural_ekle(hazir_db, "er-1", "hastaliklar", ["diyabet"], "Porsiyon miktarını diyetisyeninizle netleştirin.")

    sonuc = suz_tarifleri(_snapshot(hastaliklar=["diyabet"]))

    assert len(sonuc) == 1, "uzman kuralı tarifi engellememeli"
    assert "Porsiyon miktarını diyetisyeninizle netleştirin." in sonuc[0]["uyarilar"]


def test_kategori_filtresi_uygulanir(hazir_db):
    _tarif_ekle(hazir_db, "r-kahvalti", "Menemen", ["yumurta", "domates"], kategori="kahvaltı")
    _tarif_ekle(hazir_db, "r-aksam", "Sebze güveç", ["patlıcan", "kabak"], kategori="akşam")

    sonuc = suz_tarifleri(_snapshot(), kategori="akşam")

    assert [tarif["ad"] for tarif in sonuc] == ["Sebze güveç"]
