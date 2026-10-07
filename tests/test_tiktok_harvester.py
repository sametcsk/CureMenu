"""Unit tests for the TikTok Recipe Harvester script."""

import json
from unittest.mock import MagicMock, patch

import pytest

from scripts.tiktok_recipe_harvester import (
    ParsedRecipeDraft,
    RecipeIngredient,
    get_existing_recipe_ids,
    is_likely_recipe,
    load_videos_from_file,
    validate_and_save_recipe,
)
from src.database import dogrulanmis_tarifleri_getir


def test_is_likely_recipe_filter():
    """Verify recipe keyword detection heuristics."""
    recipe_text = (
        "Harika bir fit kahvaltı tarifi! Malzemeler: 3 yemek kaşığı yulaf, 1 adet muz. "
        "Hazırlanışı: Karıştırıp tavada pişirin. Toplam 250 kalori."
    )
    assert is_likely_recipe(recipe_text) is True

    chat_text = "Bugün danışanlarımla harika bir gün geçirdik. Sağlıklı beslenme bir yaşam tarzıdır."
    assert is_likely_recipe(chat_text) is False

    short_text = "Günaydın herkese!"
    assert is_likely_recipe(short_text) is False


def test_load_videos_from_jsonl(tmp_path):
    """Verify loading video metadata from local jsonl file."""
    file_path = tmp_path / "test_videos.jsonl"
    entries = [
        {"id": "123", "title": "Fit Pankek", "description": "Malzemeler: yulaf, yumurta. 200 kcal."},
        {"id": "456", "title": "Sohbet", "description": "Günün motivasyonu."},
    ]
    file_path.write_text("\n".join(json.dumps(e) for e in entries), encoding="utf-8")

    loaded = load_videos_from_file(str(file_path))
    assert len(loaded) == 2
    assert loaded[0]["id"] == "123"


def test_validate_and_save_recipe_dry_run(test_db_path):
    """Dry-run validates ingredients and formats record without DB write."""
    draft = ParsedRecipeDraft(
        ad="Yulaflı Fit Pankek",
        kategori="kahvaltı",
        malzemeler=[
            RecipeIngredient(ad="yulaf ezmesi", miktar="3 yemek kaşığı"),
            RecipeIngredient(ad="yumurta", miktar="1 adet"),
        ],
        hazirlanis="Tüm malzemeleri çırpıp tavada pişirin.",
        porsiyon="1 porsiyon",
        kalori=220.0,
        protein_g=10.0,
        karbonhidrat_g=30.0,
        yag_g=4.0,
    )
    raw_meta = {"id": "test_video_1", "webpage_url": "https://tiktok.com/@test/1"}

    record = validate_and_save_recipe(draft, raw_meta, expert_name="Dyt. Emin Ölçekçi", apply=False)

    assert record["ad"] == "Yulaflı Fit Pankek"
    assert record["kategori"] == "kahvaltı"
    assert "yulaf" in record["malzemeler_json"]
    assert record["onaylayan_uzman"] == "Dyt. Emin Ölçekçi"

    # Verify nothing was written to test DB during dry-run
    recipes = dogrulanmis_tarifleri_getir()
    assert len(recipes) == 0


def test_validate_and_save_recipe_apply(test_db_path):
    """Apply mode persists the verified recipe into verified_recipes table."""
    draft = ParsedRecipeDraft(
        ad="Mercimek Köftesi",
        kategori="ara öğün",
        malzemeler=[
            RecipeIngredient(ad="kırmızı mercimek", miktar="1 su bardağı"),
            RecipeIngredient(ad="ince bulgur", miktar="1 çay bardağı"),
        ],
        hazirlanis="Mercimeği haşlayıp bulguru ekleyin ve dinlendirin.",
        porsiyon="4 kişilik",
        kalori=180.0,
        protein_g=8.0,
        karbonhidrat_g=25.0,
        yag_g=3.0,
    )
    raw_meta = {"id": "mercimek_01", "webpage_url": "https://tiktok.com/@test/mercimek"}

    record = validate_and_save_recipe(draft, raw_meta, expert_name="Dyt. Emin Ölçekçi", apply=True)

    recipes = dogrulanmis_tarifleri_getir()
    assert len(recipes) == 1
    saved = recipes[0]
    assert saved["ad"] == "Mercimek Köftesi"
    assert saved["kategori"] == "ara öğün"
    assert saved["onaylayan_uzman"] == "Dyt. Emin Ölçekçi"
    assert saved["kalori"] == 180.0

    existing_ids = get_existing_recipe_ids()
    assert "tiktok_mercimek_01" in existing_ids



def _taslak(*malzemeler):
    return ParsedRecipeDraft(ad="Ham Ad Testi", kategori="kahvaltı", malzemeler=list(malzemeler), hazirlanis="x", porsiyon="1 porsiyon",
                             kalori=100.0, protein_g=1.0, karbonhidrat_g=1.0, yag_g=1.0)


def test_ham_ad_zorunlu_bos_malzeme_adi_kayit_reddedilir_ve_yazilmaz(test_db_path):
    """Görev 24a: ham_ad boşsa kayıt REDDEDİLİR (fail-closed); sessizce katalog adına düşülmez; DB'ye yazılmaz."""
    from scripts.tiktok_recipe_harvester import HamAdEksikHatasi

    raw = {"id": "hamsiz_1", "webpage_url": "https://tiktok.com/@t/1"}
    kotu = _taslak(RecipeIngredient(ad="yulaf ezmesi", miktar="50 g"), RecipeIngredient(ad="   ", miktar="1 adet"))
    for apply in (False, True):
        with pytest.raises(HamAdEksikHatasi):
            validate_and_save_recipe(kotu, raw, apply=apply)
    assert [r for r in dogrulanmis_tarifleri_getir() if r["recipe_id"] == "tiktok_hamsiz_1"] == []
    with pytest.raises(HamAdEksikHatasi):  # malzemesiz tarif de reddedilir
        validate_and_save_recipe(_taslak(), raw, apply=True)


def test_ham_ad_dolu_malzeme_kabul_edilir_ve_ham_ad_saklanir(test_db_path):
    raw = {"id": "hamli_1", "webpage_url": "https://tiktok.com/@t/2"}
    kayit = validate_and_save_recipe(_taslak(RecipeIngredient(ad="domates salçası", miktar="1 yemek kaşığı")), raw, apply=True)
    malzeme = json.loads(kayit["malzemeler_json"])[0]
    assert malzeme["ham_ad"] == "domates salçası" and malzeme["ad"]  # katalog adı alerjen için saklanır, ham_ad besin içindir


def test_ham_ad_eksikleri_birim():
    from src.verified_recipes import ham_ad_eksikleri

    assert ham_ad_eksikleri([{"ad": "x", "ham_ad": "x"}]) == [] and ham_ad_eksikleri([]) == []
    assert len(ham_ad_eksikleri([{"ad": "x"}, {"ad": "y", "ham_ad": ""}, {"ad": "z", "ham_ad": "  "}, "düz metin"])) == 4


def test_mevcut_verified_recipes_malzemelerinin_hepsinde_ham_ad_var():
    """Yerel veritabanındaki (healmenu.db) TÜM malzemelerde ham_ad olmalı; yoksa besin motoru katalog adına düşer. DB yoksa atlanır."""
    import sqlite3
    from pathlib import Path

    from src.verified_recipes import ham_ad_eksikleri

    yol = Path(__file__).resolve().parents[1] / "healmenu.db"
    if not yol.exists():
        pytest.skip("yerel healmenu.db yok")
    # immutable=1: WAL/-shm dosyası oluşturmaz (test izolasyon bekçisi gerçek depoya dokunuşu yakalar); yalnız okur.
    c = sqlite3.connect(f"file:{yol.as_posix()}?mode=ro&immutable=1", uri=True)
    try:
        tablo = c.execute("SELECT name FROM sqlite_master WHERE name = 'verified_recipes'").fetchone()
        if tablo is None:
            pytest.skip("verified_recipes tablosu yok")
        kotu = {rid: ham_ad_eksikleri(json.loads(mj or "[]")) for rid, mj in c.execute("SELECT recipe_id, malzemeler_json FROM verified_recipes")}
    finally:
        c.close()
    assert {k: v for k, v in kotu.items() if v} == {}
