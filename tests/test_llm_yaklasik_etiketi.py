"""llm_estimate kaynaklı tarif sayıları HER tüketicide "yaklaşık" bayrağıyla çıkar (kesin sayı gibi görünmez).

Kök: `verified_recipes._yaklasik_mi` yalnız usda_partial_v1'e bakıyordu; llm_estimate kalorisi
`yaklasik=False` ile dışarı (plan hücresi, CureBot tarif_ara, market) açılıyordu.
"""

import json
import sqlite3

import pytest

from src.models import AileUyesi, Cinsiyet, KullaniciProfili
from src.profile_context import resolve_profile_snapshot_from_profile
from src.verified_recipes import suz_tarifleri


def _ekle(db_path, rid, kaynak, kalori):
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, onaylayan_uzman, created_at, "
        "besin_kaynagi, kalori, protein_g, karbonhidrat_g, yag_g) VALUES (?, ?, 'kahvaltı', ?, 'dyt-test', "
        "'2026-09-16T00:00:00Z', ?, ?, 10, 20, 5)",
        (rid, f"Tarif {rid}", json.dumps(["yumurta", "domates"], ensure_ascii=False), kaynak, kalori),
    )
    conn.commit()
    conn.close()


def _snapshot():
    owner = AileUyesi(id="own", ad="Sahip", yas=40, cinsiyet=Cinsiyet.ERKEK, hastaliklar=[], alerjiler=[])
    return resolve_profile_snapshot_from_profile("acct", KullaniciProfili(ana_kullanici=owner), "kendim")


@pytest.fixture()
def hazir_db(test_db_path):
    import src.database as db

    db._ensure_db()
    return test_db_path


def test_llm_estimate_kalorisi_yaklasik_bayrakli_cikar(hazir_db):
    _ekle(hazir_db, "r-llm", "llm_estimate", 350.0)
    _ekle(hazir_db, "r-usda", "usda_sr_legacy_v1", 300.0)
    sonuc = {t["recipe_id"]: t for t in suz_tarifleri(_snapshot(), limit=None)}
    assert sonuc["r-llm"]["yaklasik"] is True
    assert sonuc["r-usda"]["yaklasik"] is False  # doğrulanmış USDA kesin kalır


def test_llm_estimate_kalorisiz_tarif_yaklasik_sayilmaz(hazir_db):
    _ekle(hazir_db, "r-bos", "llm_estimate", None)
    sonuc = {t["recipe_id"]: t for t in suz_tarifleri(_snapshot(), limit=None)}
    assert sonuc["r-bos"]["yaklasik"] is False  # gösterilecek sayı yok
