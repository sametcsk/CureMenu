"""mesaj geri bildirimi: cevap başına 👍/👎 + 👎 için sabit neden (Görev 28-2)

Revision ID: 20261017_0020
Revises: 20261014_0019
Create Date: 2026-10-17

`_ensure_db()` (src/db/core.py `_faz0020_mesaj_geri_bildirim`) ile AYNI şema.
Sıfır-PHI: serbest metin YOK (kurucu kararı); mesaj metni saklanmaz. Kimlik HMAC'li (`anon_hesap`).
`neden` yalnız 👎'da ve yalnız beyaz listeden; veritabanı CHECK ile de zorlanır.
"""

from __future__ import annotations

from alembic import op


revision = "20261017_0020"
down_revision = "20261014_0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS mesaj_geri_bildirim (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            anon_hesap TEXT NOT NULL,
            konusma_id TEXT,
            mesaj_id TEXT NOT NULL,
            yol TEXT NOT NULL CHECK (yol IN ('v1', 'v2')),
            mod TEXT,
            araclar TEXT,
            deger INTEGER NOT NULL CHECK (deger IN (1, -1)),
            neden TEXT CHECK (neden IS NULL OR neden IN ('yanlis_bilgi', 'anlasilmadi', 'gereksiz_uyari', 'eksik_cevap', 'diger')),
            olusturma TEXT NOT NULL,
            UNIQUE (anon_hesap, mesaj_id),
            CHECK (deger = -1 OR neden IS NULL)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_mesaj_geri_bildirim_olusturma ON mesaj_geri_bildirim (olusturma)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_mesaj_geri_bildirim_olusturma")
    op.execute("DROP TABLE IF EXISTS mesaj_geri_bildirim")
