"""daily_macros.ek: plandaki öğüne EK olarak yenen kayıt bayrağı (Görev 23b)

Revision ID: 20261007_0016
Revises: 20261006_0015
Create Date: 2026-10-07

`_ensure_db()` (src/db/sema_ek.py `_faz0016_makro_ek`) ile AYNI şema. Mevcut satırlar 0 (ek değil) olur;
eski çakışmalar silinmez, `gunluk_durum` onları "çakışma" olarak raporlar.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261007_0016"
down_revision = "20261006_0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    kolonlar = {k["name"] for k in sa.inspect(op.get_bind()).get_columns("daily_macros")}
    if "ek" not in kolonlar:
        op.execute("ALTER TABLE daily_macros ADD COLUMN ek INTEGER NOT NULL DEFAULT 0")


def downgrade() -> None:
    op.execute("ALTER TABLE daily_macros DROP COLUMN ek")
