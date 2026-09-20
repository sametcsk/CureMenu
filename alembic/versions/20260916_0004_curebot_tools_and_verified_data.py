"""add dietitians, consents, expert rules, verified recipes, and daily macros tables

Revision ID: 20260916_0004
Revises: 20260908_0003
Create Date: 2026-09-16
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "20260916_0004"
down_revision = "20260908_0003"
branch_labels = None
depends_on = None


def _autoinc_pk_def() -> str:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        return "id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY"
    return "id INTEGER PRIMARY KEY AUTOINCREMENT"


def _real_type_def() -> str:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        return "DOUBLE PRECISION"
    return "REAL"


def upgrade() -> None:
    pk_def = _autoinc_pk_def()
    real_type = _real_type_def()

    # 1. dietitians
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS dietitians (
            dietitian_id TEXT PRIMARY KEY,
            telefon TEXT NOT NULL UNIQUE,
            ad_soyad TEXT NOT NULL,
            diploma_hash TEXT,
            dogrulama_durumu TEXT NOT NULL DEFAULT 'pending',
            aktif INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )
        """
    )

    # 2. dietitian_clients
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS dietitian_clients (
            consent_id TEXT PRIMARY KEY,
            dietitian_id TEXT NOT NULL,
            telefon TEXT NOT NULL,
            target_key TEXT NOT NULL,
            riza_durumu TEXT NOT NULL DEFAULT 'pending',
            riza_kapsami_json TEXT NOT NULL DEFAULT '{}',
            riza_metni_versiyonu TEXT NOT NULL,
            riza_verildi_at TEXT,
            riza_bitis_at TEXT,
            riza_geri_alindi_at TEXT,
            created_at TEXT NOT NULL,
            UNIQUE (dietitian_id, telefon, target_key)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_dietitian_clients_dietitian_durum
        ON dietitian_clients (dietitian_id, riza_durumu)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_dietitian_clients_telefon
        ON dietitian_clients (telefon)
        """
    )

    # 3. expert_rules
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS expert_rules (
            rule_id TEXT PRIMARY KEY,
            kural_turu TEXT NOT NULL,
            tetikleyici_alan TEXT NOT NULL,
            tetikleyici_aliases_json TEXT NOT NULL DEFAULT '[]',
            ingredient_group TEXT,
            risk_terms_json TEXT NOT NULL DEFAULT '[]',
            severity TEXT NOT NULL DEFAULT 'medium',
            mesaj TEXT NOT NULL,
            kaynak_json TEXT NOT NULL DEFAULT '{}',
            onaylayan_uzman TEXT NOT NULL,
            yururluk_at TEXT,
            aktif INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_expert_rules_alan_aktif
        ON expert_rules (tetikleyici_alan, aktif)
        """
    )

    # 4. verified_recipes
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS verified_recipes (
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
        CREATE INDEX IF NOT EXISTS idx_verified_recipes_kategori_aktif
        ON verified_recipes (kategori, aktif)
        """
    )

    # 5. daily_macros
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS daily_macros (
            {pk_def},
            telefon TEXT NOT NULL,
            target_key TEXT NOT NULL,
            tarih TEXT NOT NULL,
            ogun TEXT NOT NULL,
            kaynak TEXT NOT NULL DEFAULT 'curebot_tool',
            recipe_id TEXT,
            aciklama TEXT NOT NULL DEFAULT '',
            kalori {real_type},
            protein_g {real_type},
            karbonhidrat_g {real_type},
            yag_g {real_type},
            created_at TEXT NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_daily_macros_telefon_tarih
        ON daily_macros (telefon, tarih)
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    # 1. Drop daily_macros and its index
    if insp.has_table("daily_macros"):
        indexes = [idx["name"] for idx in insp.get_indexes("daily_macros")]
        if "idx_daily_macros_telefon_tarih" in indexes:
            op.drop_index("idx_daily_macros_telefon_tarih", table_name="daily_macros")
        op.drop_table("daily_macros")

    # 2. Drop verified_recipes and its index
    if insp.has_table("verified_recipes"):
        indexes = [idx["name"] for idx in insp.get_indexes("verified_recipes")]
        if "idx_verified_recipes_kategori_aktif" in indexes:
            op.drop_index("idx_verified_recipes_kategori_aktif", table_name="verified_recipes")
        op.drop_table("verified_recipes")

    # 3. Drop expert_rules and its index
    if insp.has_table("expert_rules"):
        indexes = [idx["name"] for idx in insp.get_indexes("expert_rules")]
        if "idx_expert_rules_alan_aktif" in indexes:
            op.drop_index("idx_expert_rules_alan_aktif", table_name="expert_rules")
        op.drop_table("expert_rules")

    # 4. Drop dietitian_clients and its indexes
    if insp.has_table("dietitian_clients"):
        indexes = [idx["name"] for idx in insp.get_indexes("dietitian_clients")]
        if "idx_dietitian_clients_telefon" in indexes:
            op.drop_index("idx_dietitian_clients_telefon", table_name="dietitian_clients")
        if "idx_dietitian_clients_dietitian_durum" in indexes:
            op.drop_index("idx_dietitian_clients_dietitian_durum", table_name="dietitian_clients")
        op.drop_table("dietitian_clients")

    # 5. Drop dietitians
    if insp.has_table("dietitians"):
        op.drop_table("dietitians")
