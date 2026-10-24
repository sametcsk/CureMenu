"""günlük beslenme bütçesi: kalemler, öneriler, porsiyon oranları, alışkanlıklar, diyetisyen sınırları (Görev 23a)

Revision ID: 20261006_0015
Revises: 20261005_0014
Create Date: 2026-10-06

`_ensure_db()` (src/db/sema_ek.py `_BUTCE_DDL`) ile AYNI şema. `budget_portions.oran` CHECK'i porsiyonun
%70'in altına küçültülmesini veritabanı düzeyinde engeller.
"""

from __future__ import annotations

from alembic import op


revision = "20261006_0015"
down_revision = "20261005_0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS budget_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id TEXT NOT NULL,
            target_key TEXT NOT NULL,
            tarih TEXT NOT NULL,
            ad TEXT NOT NULL,
            kalori REAL,
            sodyum_mg REAL,
            yaklasik INTEGER NOT NULL DEFAULT 0,
            kaynak TEXT NOT NULL CHECK (kaynak IN ('atistirmalik', 'plan_disi')),
            created_at TEXT NOT NULL
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_budget_items_gun ON budget_items (account_id, target_key, tarih)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS budget_suggestions (
            oneri_id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL,
            target_key TEXT NOT NULL,
            tarih TEXT NOT NULL,
            plan_ref TEXT,
            tur TEXT NOT NULL CHECK (tur IN ('porsiyon_kucult', 'yemek_degistir', 'bilgi')),
            payload_json TEXT NOT NULL,
            durum TEXT NOT NULL DEFAULT 'bekliyor' CHECK (durum IN ('bekliyor', 'uygulandi')),
            olusturma_at TEXT NOT NULL,
            son_gecerlilik_at TEXT NOT NULL,
            uygulama_at TEXT
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_budget_suggestions_hesap ON budget_suggestions (account_id, target_key, tarih)"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS budget_portions (
            account_id TEXT NOT NULL,
            target_key TEXT NOT NULL,
            plan_ref TEXT NOT NULL,
            gun INTEGER NOT NULL,
            ogun TEXT NOT NULL,
            oran REAL NOT NULL CHECK (oran >= 0.7 AND oran <= 1.0),
            updated_at TEXT NOT NULL
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_budget_portions_slot "
        "ON budget_portions (account_id, target_key, plan_ref, gun, ogun)"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS budget_habits (
            habit_id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL,
            target_key TEXT NOT NULL,
            ad TEXT NOT NULL,
            kalori REAL,
            sodyum_mg REAL,
            saat_dilimi TEXT NOT NULL CHECK (saat_dilimi IN ('sabah', 'ogle', 'aksam', 'gece')),
            siklik TEXT NOT NULL CHECK (siklik IN ('her_gun', 'hafta_ici', 'hafta_sonu')),
            onay_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_budget_habits_hesap ON budget_habits (account_id, target_key)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS budget_overrides (
            account_id TEXT NOT NULL,
            target_key TEXT NOT NULL,
            alan TEXT NOT NULL CHECK (alan IN ('sodyum_mg_ust', 'eklenmis_seker_g_ust', 'potasyum_mg_ust')),
            deger REAL NOT NULL CHECK (deger > 0),
            dietitian_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (account_id, target_key, alan)
        )
        """
    )


def downgrade() -> None:
    for tablo in ("budget_overrides", "budget_habits", "budget_portions", "budget_suggestions", "budget_items"):
        op.execute(f"DROP TABLE IF EXISTS {tablo}")
