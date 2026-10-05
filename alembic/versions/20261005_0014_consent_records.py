"""consent_records: sürümlü, yalnız eklemeli KVKK rıza kaydı (Görev 21c)

Revision ID: 20261005_0014
Revises: 20261005_0013
Create Date: 2026-10-05

`_ensure_db()` (src/db/core.py) ile aynı şema. Güncel durum, (user_id, consent_type, member_id)
için en yüksek id'li satırdır; geri alma `granted=0` yeni satırdır. UPDATE tetikleyicisi satırın
değiştirilmesini engeller; satırlar yalnız hesap silinirken gider.
"""

from __future__ import annotations

from alembic import op


revision = "20261005_0014"
down_revision = "20261005_0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS consent_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            consent_type TEXT NOT NULL CHECK (consent_type IN
                ('aydinlatma_okundu', 'kullanim_kosullari', 'saglik', 'yurtdisi', 'aile_beyan')),
            version TEXT NOT NULL,
            granted INTEGER NOT NULL CHECK (granted IN (0, 1)),
            created_at TEXT NOT NULL,
            member_id TEXT,
            source TEXT NOT NULL CHECK (source IN ('kayit', 'profil', 'ayarlar'))
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_consent_records_user "
        "ON consent_records (user_id, consent_type, member_id, id)"
    )
    op.execute(
        "CREATE TRIGGER IF NOT EXISTS consent_records_no_update "
        "BEFORE UPDATE ON consent_records "
        "BEGIN SELECT RAISE(ABORT, 'consent_records yalniz eklemelidir'); END"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS consent_records_no_update")
    op.execute("DROP INDEX IF EXISTS idx_consent_records_user")
    op.execute("DROP TABLE IF EXISTS consent_records")
