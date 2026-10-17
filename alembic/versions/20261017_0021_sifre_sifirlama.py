"""admin destekli şifre sıfırlama: tek kullanımlık, 24 saat geçerli, hash'li kod (Görev 28-3)

Revision ID: 20261017_0021
Revises: 20261017_0020
Create Date: 2026-10-17

`_ensure_db()` (src/db/profiles.py `sifirlama_ddl`) ile AYNI şema. Kodun kendisi saklanmaz, yalnız HMAC'i (`kod_hash`).
`deneme` = bu koda yapılan yanlış deneme sayısı (5'te kod yanar); `deneme_zamanlari` = deneme anları (JSON, hesap başına
saatlik sınır için); `kullanildi` = tüketildi ya da yenisi üretilince iptal edildi.
"""

from __future__ import annotations

from alembic import op


revision = "20261017_0021"
down_revision = "20261017_0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS sifre_sifirlama (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id TEXT NOT NULL,
            kod_hash TEXT NOT NULL,
            olusturma TEXT NOT NULL,
            son_kullanma TEXT NOT NULL,
            deneme INTEGER NOT NULL DEFAULT 0,
            deneme_zamanlari TEXT NOT NULL DEFAULT '[]',
            kullanildi TEXT
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_sifre_sifirlama_hesap ON sifre_sifirlama (account_id, olusturma)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_sifre_sifirlama_hesap")
    op.execute("DROP TABLE IF EXISTS sifre_sifirlama")
