"""hesap_silme defteri: silme_defteri (Görev 80)

Revision ID: 20261120_0024
Revises: 20261116_0023
Create Date: 2026-11-20

`_ensure_db()` (src/db/silme_defteri.py `SILME_DEFTERI_DDL`) ile AYNI şema. Sıfır-PHI: hesap kimliği yalnız HMAC özeti,
`neden` sabit liste (CHECK), `silinen_turler_json` yalnız tablo adı → satır sayısı.
"""

from __future__ import annotations

from alembic import op


revision = "20261120_0024"
down_revision = "20261116_0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS silme_defteri (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ozet_hmac TEXT NOT NULL,
            silme_tarihi TEXT NOT NULL,
            neden TEXT NOT NULL CHECK (neden IN ('test_hesabi', 'pilot_oncesi_temizlik', 'kullanici_istegi', 'diger')),
            yontem TEXT NOT NULL CHECK (yontem IN ('betik', 'api')),
            silinen_turler_json TEXT NOT NULL DEFAULT '{}'
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS silme_defteri")
