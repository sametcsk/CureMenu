"""hibrit karar katmanı: bilgi_onbellegi + bosluk_sayaci (Görev 74 Aşama 1)

Revision ID: 20261116_0022
Revises: 20261017_0021
Create Date: 2026-11-16

`_ensure_db()` (src/db/sema_ek.py `_FAZ0022_HIBRIT_DDL`) ile AYNI şema. İki tablo da kişisiz (hesap kimliği, profil, mesaj
yok). `bilgi_onbellegi`: yemek adı ya da etken madde+besin anahtarlı şemalı LLM içeriği; ilk yazan kazanır (aynı ad herkese
aynı içerik). `bosluk_sayaci`: ay bazında besin adı sayacı; ilaç boşluğu yalnız skaler (CHECK: ilaç satırında anahtar '-').
"""

from __future__ import annotations

from alembic import op


revision = "20261116_0022"
down_revision = "20261017_0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS bilgi_onbellegi (
            tur TEXT NOT NULL CHECK (tur IN ('tipik_icerik', 'genel_bilgi')),
            anahtar TEXT NOT NULL,
            surum TEXT NOT NULL,
            icerik_json TEXT NOT NULL,
            durum TEXT NOT NULL CHECK (durum IN ('tohum', 'canli_aday', 'reddedildi')),
            model TEXT,
            olusturma TEXT NOT NULL,
            PRIMARY KEY (tur, anahtar, surum)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS bosluk_sayaci (
            ay TEXT NOT NULL,
            tur TEXT NOT NULL CHECK (tur IN ('icerik', 'ad', 'kuralsiz_ilac')),
            anahtar TEXT NOT NULL,
            sayi INTEGER NOT NULL DEFAULT 0 CHECK (sayi >= 0),
            PRIMARY KEY (ay, tur, anahtar),
            CHECK (tur <> 'kuralsiz_ilac' OR anahtar = '-')
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS bosluk_sayaci")
    op.execute("DROP TABLE IF EXISTS bilgi_onbellegi")
