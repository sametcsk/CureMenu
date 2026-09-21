"""add core_foods reference table and split recipe provenance

Revision ID: 20260921_0008
Revises: 20260920_0007
Create Date: 2026-09-21

Bu revizyon iki işi birden yapar, çünkü ikisi de aynı gerçeğin parçası: tarif
makrolarının nereden geldiği.

1. `core_foods` -- USDA SR Legacy'nin 100 g bazlı referans tablosu. Tarif
   makroları artık LLM'e tahmin ettirilmek yerine bu tablodan deterministik
   olarak hesaplanır.

2. `verified_recipes` provenansının üçe ayrılması:
   - `icerik_kaynagi` (yeni) -- tarifin geldiği yer. Bu bir atıftır, onay değil.
   - `besin_kaynagi` -- makronun nasıl hesaplandığı (usda_sr_legacy_v1 /
     usda_partial_v1). Eskiden bu alan kaynak video URL'si tutuyordu; backfill
     adımı taşıdıktan sonra anlamı netleşir.
   - `onaylayan_uzman` -- artık NOT NULL değil. Eski şema her satıra bir uzman
     adı yazılmasını zorunlu kılıyordu ve hasat script'i bunu sabit bir
     varsayılanla dolduruyordu; sonuçta doğrulanmamış sayılar gerçek bir
     diyetisyenin adıyla imzalanmış görünüyordu. Onaylanmamış tarif artık
     dürüstçe NULL taşıyabilir.

Veri taşınır, silinmez: `INSERT ... SELECT` ortak kolonları kopyalar, eski makro
değerleri yerinde kalır. Onları düzeltmek şema adımının değil, backfill
script'inin işidir.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "20260921_0008"
down_revision = "20260920_0007"
branch_labels = None
depends_on = None


def _real_type_def() -> str:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        return "DOUBLE PRECISION"
    return "REAL"


def upgrade() -> None:
    real_type = _real_type_def()

    # --- 1. core_foods -----------------------------------------------------
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS core_foods (
            food_id TEXT PRIMARY KEY,
            name_en TEXT NOT NULL,
            name_tr TEXT,
            kategori TEXT,
            kalori_100g {real_type},
            protein_100g {real_type},
            karbonhidrat_100g {real_type},
            yag_100g {real_type},
            lif_100g {real_type},
            sodyum_100g {real_type},
            aktif INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_core_foods_name_tr
        ON core_foods (name_tr)
        """
    )

    # --- 2. verified_recipes provenansı ------------------------------------
    # `onaylayan_uzman`'ın NOT NULL kısıtını düşürmek SQLite'ta yeniden inşa
    # gerektirir; `icerik_kaynagi` de aynı adımda eklenir.
    op.execute(
        f"""
        CREATE TABLE verified_recipes__0008 (
            recipe_id TEXT PRIMARY KEY,
            ad TEXT NOT NULL,
            kategori TEXT NOT NULL,
            malzemeler_json TEXT NOT NULL DEFAULT '[]',
            hazirlanis TEXT NOT NULL DEFAULT '',
            porsiyon TEXT NOT NULL DEFAULT '',
            kalori {real_type},
            protein_g {real_type},
            karbonhidrat_g {real_type},
            yag_g {real_type},
            lif_g {real_type},
            sodyum_mg {real_type},
            icerik_kaynagi TEXT NOT NULL DEFAULT '',
            besin_kaynagi TEXT NOT NULL DEFAULT '',
            katalog_cozuldu INTEGER NOT NULL DEFAULT 0,
            cozulmeyen_json TEXT NOT NULL DEFAULT '[]',
            onaylayan_uzman TEXT,
            aktif INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )
        """
    )
    op.execute(
        """
        INSERT INTO verified_recipes__0008 (
            recipe_id, ad, kategori, malzemeler_json, hazirlanis, porsiyon,
            kalori, protein_g, karbonhidrat_g, yag_g, lif_g, sodyum_mg,
            besin_kaynagi, katalog_cozuldu, cozulmeyen_json, onaylayan_uzman,
            aktif, created_at
        )
        SELECT
            recipe_id, ad, kategori, malzemeler_json, hazirlanis, porsiyon,
            kalori, protein_g, karbonhidrat_g, yag_g, lif_g, sodyum_mg,
            besin_kaynagi, katalog_cozuldu, cozulmeyen_json, onaylayan_uzman,
            aktif, created_at
        FROM verified_recipes
        """
    )
    op.execute("DROP TABLE verified_recipes")
    op.execute("ALTER TABLE verified_recipes__0008 RENAME TO verified_recipes")
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_verified_recipes_kategori_aktif
        ON verified_recipes (kategori, aktif)
        """
    )


def downgrade() -> None:
    real_type = _real_type_def()
    bind = op.get_bind()
    insp = sa.inspect(bind)

    # --- 1. verified_recipes'i 0004 şekline döndür -------------------------
    # `onaylayan_uzman` geri NOT NULL olur, bu yüzden NULL taşıyan satırlara bir
    # değer gerekir. Boş string seçildi: uydurma bir uzman adı yazmak, bu
    # revizyonun düzeltmeye çalıştığı sorunun ta kendisi olurdu.
    if insp.has_table("verified_recipes"):
        op.execute(
            f"""
            CREATE TABLE verified_recipes__0007 (
                recipe_id TEXT PRIMARY KEY,
                ad TEXT NOT NULL,
                kategori TEXT NOT NULL,
                malzemeler_json TEXT NOT NULL DEFAULT '[]',
                hazirlanis TEXT NOT NULL DEFAULT '',
                porsiyon TEXT NOT NULL DEFAULT '',
                kalori {real_type},
                protein_g {real_type},
                karbonhidrat_g {real_type},
                yag_g {real_type},
                lif_g {real_type},
                sodyum_mg {real_type},
                besin_kaynagi TEXT NOT NULL DEFAULT '',
                katalog_cozuldu INTEGER NOT NULL DEFAULT 0,
                cozulmeyen_json TEXT NOT NULL DEFAULT '[]',
                onaylayan_uzman TEXT NOT NULL,
                aktif INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )
            """
        )
        op.execute(
            """
            INSERT INTO verified_recipes__0007 (
                recipe_id, ad, kategori, malzemeler_json, hazirlanis, porsiyon,
                kalori, protein_g, karbonhidrat_g, yag_g, lif_g, sodyum_mg,
                besin_kaynagi, katalog_cozuldu, cozulmeyen_json, onaylayan_uzman,
                aktif, created_at
            )
            SELECT
                recipe_id, ad, kategori, malzemeler_json, hazirlanis, porsiyon,
                kalori, protein_g, karbonhidrat_g, yag_g, lif_g, sodyum_mg,
                besin_kaynagi, katalog_cozuldu, cozulmeyen_json,
                COALESCE(onaylayan_uzman, ''),
                aktif, created_at
            FROM verified_recipes
            """
        )
        op.execute("DROP TABLE verified_recipes")
        op.execute("ALTER TABLE verified_recipes__0007 RENAME TO verified_recipes")
        op.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_verified_recipes_kategori_aktif
            ON verified_recipes (kategori, aktif)
            """
        )

    # --- 2. core_foods'u düşür ---------------------------------------------
    if insp.has_table("core_foods"):
        indexes = [idx["name"] for idx in insp.get_indexes("core_foods")]
        if "idx_core_foods_name_tr" in indexes:
            op.drop_index("idx_core_foods_name_tr", table_name="core_foods")
        op.drop_table("core_foods")
