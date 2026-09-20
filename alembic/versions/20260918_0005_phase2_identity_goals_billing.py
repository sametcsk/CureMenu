"""expand profiles with account_id/email, add user_goals, users_premium, user_quotas

Revision ID: 20260918_0005
Revises: 20260916_0004
Create Date: 2026-09-18

This is the EXPAND step of an expand/migrate/contract identity migration. It only
adds: `profiles.telefon` stays the physical primary key and no child table is
touched, so there is no destructive statement and no downtime.

Rebuilding `profiles` and its eight dependent tables in one transaction was the
alternative. It was rejected because a mid-transaction failure would leave the
`dietitian_clients` consent records in an indeterminate state, which is not an
acceptable outcome under KVKK. The physical key swap is a later revision that can
be attempted, and abandoned, on its own.

Must stay byte-for-byte equivalent to `_faz2_kimlik_ve_ticarilesme()` in
`src/db/core.py`; `tests/test_migration_parity.py` enforces it.
"""

from __future__ import annotations

import uuid

import sqlalchemy as sa
from alembic import op


revision = "20260918_0005"
down_revision = "20260916_0004"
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
    bind = op.get_bind()
    insp = sa.inspect(bind)
    pk_def = _autoinc_pk_def()
    real_type = _real_type_def()

    # 1. EXPAND profiles. ADD COLUMN is O(1) in SQLite -- the table is not rewritten.
    #    Guarded by the inspector because `_ensure_db()` may have already added them
    #    on a developer machine that booted the app before running the migration.
    mevcut_kolonlar = {col["name"] for col in insp.get_columns("profiles")}
    if "account_id" not in mevcut_kolonlar:
        op.execute("ALTER TABLE profiles ADD COLUMN account_id TEXT")
    if "email" not in mevcut_kolonlar:
        op.execute("ALTER TABLE profiles ADD COLUMN email TEXT")

    # 2. Give every existing row an immutable identity. Generated in Python because
    #    SQLite's randomblob/hex output is not UUID-shaped, and filtered on IS NULL
    #    so re-running never rotates an identity that already exists.
    eksik = bind.execute(
        sa.text("SELECT telefon FROM profiles WHERE account_id IS NULL")
    ).fetchall()
    for (telefon,) in eksik:
        bind.execute(
            sa.text(
                "UPDATE profiles SET account_id = :account_id "
                "WHERE telefon = :telefon AND account_id IS NULL"
            ),
            {"account_id": str(uuid.uuid4()), "telefon": telefon},
        )

    # 3. A UNIQUE index permits multiple NULLs in both SQLite and PostgreSQL, which
    #    is what lets beta users who have no email address survive this revision.
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_profiles_account_id ON profiles (account_id)"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_profiles_email ON profiles (email)"
    )

    # 4. user_goals -- derived metabolic targets, keyed on account_id from birth so
    #    it never has to be migrated. Biometrics are NOT copied here; they stay in
    #    `profiles.profil_data` as the single source of truth.
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS user_goals (
            {pk_def},
            account_id TEXT NOT NULL,
            target_key TEXT NOT NULL,
            hedef_kodu TEXT,
            aktivite_duzeyi TEXT,
            bmr_kcal {real_type},
            tdee_kcal {real_type},
            hedef_kcal {real_type},
            protein_g {real_type},
            karbonhidrat_g {real_type},
            yag_g {real_type},
            makro_profili TEXT,
            hesaplanabilir INTEGER NOT NULL DEFAULT 0,
            engel_nedeni_json TEXT,
            formul_versiyonu TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_user_goals_account_target
        ON user_goals (account_id, target_key)
        """
    )

    # 5. users_premium -- opaque payment-provider references only. No card number,
    #    expiry, CVC, BIN or cardholder name ever enters this database.
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS users_premium (
            account_id TEXT PRIMARY KEY,
            tier TEXT NOT NULL DEFAULT 'free',
            abonelik_durumu TEXT NOT NULL DEFAULT 'active',
            iyzico_customer_ref TEXT,
            iyzico_subscription_ref TEXT,
            baslangic_at TEXT,
            bitis_at TEXT,
            iptal_at TEXT,
            updated_at TEXT NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_users_premium_durum_bitis
        ON users_premium (abonelik_durumu, bitis_at)
        """
    )

    # 6. user_quotas -- one row per account, updated in place. A per-event ledger was
    #    rejected: 25k accounts x ~62 events/month is 1.5M rows/month and would make
    #    reading a counter a COUNT(*). `interaction_logs` already holds the audit trail.
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS user_quotas (
            account_id TEXT PRIMARY KEY,
            donem_baslangic TEXT NOT NULL,
            sifirlanma_tarihi TEXT NOT NULL,
            chat_sayaci INTEGER NOT NULL DEFAULT 0,
            plan_sayaci INTEGER NOT NULL DEFAULT 0,
            lab_scan_sayaci INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        )
        """
    )


def downgrade() -> None:
    """Drop the three new tables and the two identity indexes.

    `profiles.account_id` and `profiles.email` are deliberately NOT dropped. Removing
    a column in older SQLite means rebuilding the table, and more importantly the
    identity is meant to be immutable: a downgrade/upgrade cycle that dropped the
    column would hand every user a brand-new `account_id` on the way back up,
    silently orphaning anything keyed to the old one. Leaving two nullable columns
    behind is the cheaper and safer asymmetry, and it is what makes an EXPAND step
    safe to roll back at all.
    """
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if insp.has_table("user_quotas"):
        op.drop_table("user_quotas")

    if insp.has_table("users_premium"):
        indexes = [idx["name"] for idx in insp.get_indexes("users_premium")]
        if "idx_users_premium_durum_bitis" in indexes:
            op.drop_index("idx_users_premium_durum_bitis", table_name="users_premium")
        op.drop_table("users_premium")

    if insp.has_table("user_goals"):
        indexes = [idx["name"] for idx in insp.get_indexes("user_goals")]
        if "idx_user_goals_account_target" in indexes:
            op.drop_index("idx_user_goals_account_target", table_name="user_goals")
        op.drop_table("user_goals")

    if insp.has_table("profiles"):
        indexes = [idx["name"] for idx in insp.get_indexes("profiles")]
        for index_name in ("idx_profiles_account_id", "idx_profiles_email"):
            if index_name in indexes:
                op.drop_index(index_name, table_name="profiles")
