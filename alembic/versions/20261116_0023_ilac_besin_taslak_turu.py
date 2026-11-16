"""bilgi_onbellegi.tur CHECK'ine 'ilac_besin_taslak' (Görev 74 A1 madde 2)

Revision ID: 20261116_0023
Revises: 20261116_0022
Create Date: 2026-11-16

`_ensure_db()` (src/db/sema_ek.py `_faz0022_hibrit`) ile AYNI sonucu üretir. CHECK değiştirilemediği için tablo yeniden
kurulur (SQLite ve PostgreSQL'de taşınabilir): yeni tablo → kopya → eskiyi sil → yeniden adlandır.
"""

from __future__ import annotations

from alembic import op


revision = "20261116_0023"
down_revision = "20261116_0022"
branch_labels = None
depends_on = None

_KOLONLAR = "tur, anahtar, surum, icerik_json, durum, model, olusturma"


def _yeniden_kur(turler: str) -> None:
    op.execute(
        f"""
        CREATE TABLE bilgi_onbellegi_yeni (
            tur TEXT NOT NULL CHECK (tur IN ({turler})),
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
    op.execute(f"INSERT INTO bilgi_onbellegi_yeni ({_KOLONLAR}) SELECT {_KOLONLAR} FROM bilgi_onbellegi WHERE tur IN ({turler})")
    op.execute("DROP TABLE bilgi_onbellegi")
    op.execute("ALTER TABLE bilgi_onbellegi_yeni RENAME TO bilgi_onbellegi")


def upgrade() -> None:
    _yeniden_kur("'tipik_icerik', 'genel_bilgi', 'ilac_besin_taslak'")


def downgrade() -> None:
    _yeniden_kur("'tipik_icerik', 'genel_bilgi'")
