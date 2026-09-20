"""manual SQLite baseline for existing CureMenu schema

Revision ID: 20260706_0001
Revises:
Create Date: 2026-07-06
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "20260706_0001"
down_revision = None
branch_labels = None
depends_on = None


def _column_exists(table_name: str, column_name: str) -> bool:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if not insp.has_table(table_name):
        return False
    return any(col.get("name") == column_name for col in insp.get_columns(table_name))


def _add_column_if_missing(table_name: str, column: sa.Column) -> None:
    if not _column_exists(table_name, column.name):
        op.add_column(table_name, column)


def _autoinc_pk_def() -> str:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        return "id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY"
    return "id INTEGER PRIMARY KEY AUTOINCREMENT"


def upgrade() -> None:
    pk_def = _autoinc_pk_def()
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS profiles (
            telefon TEXT PRIMARY KEY,
            kullanici_adi TEXT,
            sifre_hash TEXT,
            profil_data TEXT,
            kayit_tarihi TEXT DEFAULT CURRENT_TIMESTAMP,
            son_guncelleme TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    _add_column_if_missing("profiles", sa.Column("sifre_hash", sa.Text()))

    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS interaction_logs (
            {pk_def},
            telefon TEXT,
            kullanici_adi TEXT,
            sayfa TEXT,
            istek TEXT,
            cevap TEXT,
            metadata TEXT,
            tarih TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (telefon) REFERENCES profiles(telefon)
        )
        """
    )
    _add_column_if_missing("interaction_logs", sa.Column("metadata", sa.Text()))

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS icd11_cache (
            cache_key TEXT PRIMARY KEY,
            sonuc TEXT
        )
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS clinical_decisions (
            decision_id TEXT PRIMARY KEY,
            telefon TEXT,
            kimin_icin TEXT,
            istek TEXT,
            final_answer TEXT,
            final_action TEXT,
            risk_score REAL,
            confidence_score REAL,
            confidence_data TEXT,
            component_versions TEXT,
            citations TEXT,
            created_at TEXT,
            completed_at TEXT,
            FOREIGN KEY (telefon) REFERENCES profiles(telefon)
        )
        """
    )

    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS decision_events (
            {pk_def},
            decision_id TEXT,
            sequence_no INTEGER,
            event_type TEXT,
            component TEXT,
            status TEXT,
            metadata TEXT,
            created_at TEXT,
            FOREIGN KEY (decision_id) REFERENCES clinical_decisions(decision_id)
        )
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = [
        "decision_events",
        "clinical_decisions",
        "interaction_logs",
        "icd11_cache",
        "profiles",
    ]
    for table_name in tables:
        if insp.has_table(table_name):
            op.drop_table(table_name)
