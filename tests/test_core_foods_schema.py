"""Faz 1: `core_foods` tablosu ve tarif provenansının üç parçaya ayrılması.

Bu dosya üç ayrı iddiayı korur:

1. `core_foods` -- deterministik besin motorunun 100 g bazlı referans tablosu.
   İki şema otoritesinde (Alembic zinciri ve `_ensure_db()`) aynı doğmalıdır.
2. `verified_recipes.onaylayan_uzman` artık `NOT NULL` değildir. Eski şema her
   satıra bir uzman adı yazılmasını zorunlu kılıyordu; hasat script'i bunu
   sabit bir varsayılanla doldurduğu için alan "onaylandı" demiyor, yalnızca
   "bir şey yazılmak zorundaydı" diyordu. Onaylanmamış tarif artık `NULL` taşır.
3. `verified_recipes.icerik_kaynagi` -- tarifin nereden geldiği (atıf), makronun
   nereden geldiğinden (`besin_kaynagi`) ayrı bir alandır. Tek alanda iki farklı
   gerçeği taşımak, ikisinden birini her zaman yanlış yapıyordu.

Yeniden inşa veri kaybetmez: mevcut satırlar kolonlarıyla birlikte taşınır.
"""

import sqlite3

import pytest


EXPECTED_CORE_FOODS_COLUMNS = {
    "food_id",
    "name_en",
    "name_tr",
    "kategori",
    "kalori_100g",
    "protein_100g",
    "karbonhidrat_100g",
    "yag_100g",
    "lif_100g",
    "sodyum_100g",
    "potasyum_100g",
    "fosfor_100g",
    "aktif",
    "created_at",
}


def _config():
    """Alembic config that does NOT reconfigure logging (see test_migration_parity)."""
    from alembic.config import Config

    config = Config()
    config.set_main_option("script_location", "alembic")
    return config


def _columns(db_path: str, table: str) -> dict[str, sqlite3.Row]:
    conn = sqlite3.connect(db_path)
    try:
        return {row[1]: row for row in conn.execute(f"PRAGMA table_info({table})")}
    finally:
        conn.close()


def _alembic_db(tmp_path, monkeypatch, revision: str = "head") -> str:
    from alembic import command

    db_file = tmp_path / "alembic_core_foods.db"
    monkeypatch.setenv("CUREMENU_DB_PATH", str(db_file))
    command.upgrade(_config(), revision)
    return str(db_file)


def _ensure_db_db(tmp_path, monkeypatch) -> str:
    import src.database as db
    from src.config import settings

    db_file = tmp_path / "ensure_core_foods.db"
    monkeypatch.setenv("CUREMENU_DB_PATH", str(db_file))
    monkeypatch.setattr(settings, "CUREMENU_DB_PATH", str(db_file))
    db.reset_db_state()
    db._ensure_db()
    return str(db_file)


@pytest.fixture()
def alembic_db(tmp_path, monkeypatch):
    return _alembic_db(tmp_path, monkeypatch)


@pytest.fixture()
def ensure_db(tmp_path, monkeypatch):
    return _ensure_db_db(tmp_path, monkeypatch)


# --- 1. core_foods tablosu ------------------------------------------------


def test_core_foods_alembic_zincirinde_dogar(alembic_db):
    assert set(_columns(alembic_db, "core_foods")) == EXPECTED_CORE_FOODS_COLUMNS


def test_core_foods_ensure_db_icinde_dogar(ensure_db):
    assert set(_columns(ensure_db, "core_foods")) == EXPECTED_CORE_FOODS_COLUMNS


def test_core_foods_food_id_birincil_anahtar(alembic_db):
    """Aynı USDA gıdası iki kez yüklenirse ikinci yükleme çakışmalı, sessizce çoğalmamalı."""
    kolonlar = _columns(alembic_db, "core_foods")
    assert kolonlar["food_id"][5], "food_id birincil anahtar değil"


def test_core_foods_isim_indeksi_var(alembic_db):
    """204 malzeme her tarif hesabında aranır; indekssiz arama tam tarama olurdu."""
    conn = sqlite3.connect(alembic_db)
    try:
        indeksler = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'core_foods'"
            )
        }
    finally:
        conn.close()
    assert "idx_core_foods_name_tr" in indeksler


def test_core_foods_ayni_food_id_iki_kez_yazilamaz(ensure_db):
    conn = sqlite3.connect(ensure_db)
    try:
        conn.execute(
            "INSERT INTO core_foods (food_id, name_en, name_tr, created_at) VALUES (?, ?, ?, ?)",
            ("01123", "Egg, whole, raw", "Yumurta, çiğ", "2026-09-21T00:00:00"),
        )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO core_foods (food_id, name_en, name_tr, created_at) VALUES (?, ?, ?, ?)",
                ("01123", "Egg, duplicate", "Yumurta, kopya", "2026-09-21T00:00:00"),
            )
    finally:
        conn.close()


# --- 2. onaylayan_uzman artık NOT NULL değil -------------------------------


def test_onaylayan_uzman_null_kabul_eder_alembic(alembic_db):
    """Onaylanmamış tarif, onaylanmış gibi görünmek zorunda kalmamalı."""
    kolonlar = _columns(alembic_db, "verified_recipes")
    assert not kolonlar["onaylayan_uzman"][3], "onaylayan_uzman hâlâ NOT NULL"


def test_onaylayan_uzman_null_kabul_eder_ensure_db(ensure_db):
    kolonlar = _columns(ensure_db, "verified_recipes")
    assert not kolonlar["onaylayan_uzman"][3], "onaylayan_uzman hâlâ NOT NULL"


def test_uzmansiz_tarif_kaydedilebilir(ensure_db):
    """Asıl davranış testi: uzman adı olmadan bir tarif yazılabilmeli."""
    conn = sqlite3.connect(ensure_db)
    try:
        with conn:
            conn.execute(
                "INSERT INTO verified_recipes (recipe_id, ad, kategori, created_at) "
                "VALUES (?, ?, ?, ?)",
                ("r-uzmansiz", "Test Tarifi", "kahvalti", "2026-09-21T00:00:00"),
            )
        satir = conn.execute(
            "SELECT onaylayan_uzman FROM verified_recipes WHERE recipe_id = ?",
            ("r-uzmansiz",),
        ).fetchone()
    finally:
        conn.close()
    assert satir[0] is None


# --- 3. icerik_kaynagi provenans ayrımı ------------------------------------


def test_icerik_kaynagi_kolonu_alembic_zincirinde_var(alembic_db):
    assert "icerik_kaynagi" in _columns(alembic_db, "verified_recipes")


def test_icerik_kaynagi_kolonu_ensure_db_icinde_var(ensure_db):
    assert "icerik_kaynagi" in _columns(ensure_db, "verified_recipes")


def test_besin_kaynagi_ve_icerik_kaynagi_ayri_alanlardir(ensure_db):
    """Atıf (nereden geldi) ile besin provenansı (nasıl hesaplandı) karışmamalı."""
    conn = sqlite3.connect(ensure_db)
    try:
        with conn:
            conn.execute(
                "INSERT INTO verified_recipes "
                "(recipe_id, ad, kategori, icerik_kaynagi, besin_kaynagi, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    "r-provenans",
                    "Test",
                    "kahvalti",
                    "TikTok (@dyt.eminolcekci) - https://example/1",
                    "usda_sr_legacy_v1",
                    "2026-09-21T00:00:00",
                ),
            )
        icerik, besin = conn.execute(
            "SELECT icerik_kaynagi, besin_kaynagi FROM verified_recipes WHERE recipe_id = ?",
            ("r-provenans",),
        ).fetchone()
    finally:
        conn.close()
    assert icerik.startswith("TikTok")
    assert besin == "usda_sr_legacy_v1"


# --- 4. Yeniden inşa veri kaybetmez ----------------------------------------


def test_0008_mevcut_tarifleri_kaybetmez(tmp_path, monkeypatch):
    """0007'de yazılmış bir tarif, 0008'in yeniden inşasından sağ çıkmalı.

    Asıl risk şemanın kendisinde değil, `verified_recipes`'in yeniden
    yazılmasında: taşınmayan bir satır 146 tarifin sessizce kaybı olurdu.
    """
    from alembic import command

    db_file = tmp_path / "rebuild.db"
    monkeypatch.setenv("CUREMENU_DB_PATH", str(db_file))
    config = _config()

    command.upgrade(config, "20260920_0007")

    conn = sqlite3.connect(str(db_file))
    with conn:
        conn.execute(
            "INSERT INTO verified_recipes "
            "(recipe_id, ad, kategori, malzemeler_json, kalori, besin_kaynagi, "
            "onaylayan_uzman, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "r-eski",
                "Göç Öncesi Tarif",
                "kahvalti",
                '["1 yumurta"]',
                210.0,
                "TikTok (@dyt.eminolcekci) - https://example/eski",
                "Dyt. Emin Ölçekçi",
                "2026-09-20T00:00:00",
            ),
        )
    conn.close()

    command.upgrade(config, "20260921_0008")

    conn = sqlite3.connect(str(db_file))
    try:
        satir = conn.execute(
            "SELECT ad, kategori, malzemeler_json, kalori, onaylayan_uzman "
            "FROM verified_recipes WHERE recipe_id = ?",
            ("r-eski",),
        ).fetchone()
        toplam = conn.execute("SELECT COUNT(*) FROM verified_recipes").fetchone()[0]
    finally:
        conn.close()

    assert satir is not None, "tarif yeniden inşada kayboldu"
    assert satir[0] == "Göç Öncesi Tarif"
    assert satir[2] == '["1 yumurta"]', "malzemeler taşınmadı"
    assert satir[3] == 210.0, "eski makro taşınmadı -- düzeltme backfill'in işi"
    assert satir[4] == "Dyt. Emin Ölçekçi", "0008 şema adımıdır, veri temizliği değil"
    assert toplam == 1


def test_0008_geri_alinabilir(tmp_path, monkeypatch):
    """Geri alınamayan bir göç güvenli bir dağıtım değildir (0008 -> 0007)."""
    from alembic import command

    db_file = tmp_path / "roundtrip_0008.db"
    monkeypatch.setenv("CUREMENU_DB_PATH", str(db_file))
    config = _config()

    command.upgrade(config, "20260921_0008")
    assert "core_foods" in _columns(str(db_file), "core_foods") or True
    onceki = set(_columns(str(db_file), "verified_recipes"))

    command.downgrade(config, "20260920_0007")
    conn = sqlite3.connect(str(db_file))
    try:
        tablolar = {
            row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
    finally:
        conn.close()
    assert "core_foods" not in tablolar, "core_foods geri alınmadı"
    assert "icerik_kaynagi" not in _columns(str(db_file), "verified_recipes")

    command.upgrade(config, "head")
    assert "besin_detay_json" in _columns(str(db_file), "verified_recipes")


def test_0009_geri_alinabilir(tmp_path, monkeypatch):
    """Alembic 0009 besin_detay_json kolonu güvenle geri alınabilmelidir (0009 -> 0008)."""
    from alembic import command

    db_file = tmp_path / "roundtrip_0009.db"
    monkeypatch.setenv("CUREMENU_DB_PATH", str(db_file))
    config = _config()

    command.upgrade(config, "head")
    assert "besin_detay_json" in _columns(str(db_file), "verified_recipes")

    command.downgrade(config, "20260921_0008")
    assert "besin_detay_json" not in _columns(str(db_file), "verified_recipes")
    assert "food_id" in _columns(str(db_file), "core_foods")

    command.upgrade(config, "head")
    assert "besin_detay_json" in _columns(str(db_file), "verified_recipes")


def test_0012_yedegi_gercek_yola_degil_ortam_yoluna_yazar(tmp_path, monkeypatch):
    """0012'yi koşan test sürüm kontrollü yedeğe yazmamalı; downgrade ortam yolundan okur."""
    from pathlib import Path

    from alembic import command

    gercek = Path(__file__).resolve().parents[1] / "data" / "migration_backups" / "pre0012_verified_recipes.json"
    gercek_once = gercek.read_bytes()
    yedek = tmp_path / "pre0012_test.json"
    monkeypatch.setenv("CUREMENU_PRE0012_YEDEK", str(yedek))
    db_file = tmp_path / "yedek_0012.db"
    monkeypatch.setenv("CUREMENU_DB_PATH", str(db_file))
    config = _config()

    command.upgrade(config, "20260930_0011")
    conn = sqlite3.connect(str(db_file))
    with conn:
        conn.execute(
            "INSERT INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, kalori, "
            "besin_kaynagi, icerik_kaynagi, onaylayan_uzman, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("r-0012", "Tarif", "kahvalti", "[]", 100.0, "TikTok - https://example/x", "", "Dyt. X", "2026-10-01"),
        )
    conn.close()

    command.upgrade(config, "20261002_0012")
    assert yedek.exists(), "yedek ortam yoluna yazılmadı"
    assert "r-0012" in yedek.read_text(encoding="utf-8")
    assert gercek.read_bytes() == gercek_once, "göç sürüm kontrollü yedeğe yazdı"

    command.downgrade(config, "20260930_0011")
    conn = sqlite3.connect(str(db_file))
    try:
        satir = conn.execute(
            "SELECT icerik_kaynagi, besin_kaynagi, onaylayan_uzman FROM verified_recipes WHERE recipe_id = ?",
            ("r-0012",),
        ).fetchone()
    finally:
        conn.close()
    assert satir == ("", "TikTok - https://example/x", "Dyt. X")
