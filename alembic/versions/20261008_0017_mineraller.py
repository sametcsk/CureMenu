"""potasyum/fosfor: core_foods, verified_recipes, budget_items (Görev 23a-2)

Revision ID: 20261008_0017
Revises: 20261007_0016
Create Date: 2026-10-08

`_ensure_db()` (src/db/sema_ek.py `_faz0017_mineraller`) ile AYNI şema. Boş = ölçülmedi/bilinmiyor, 0 değil.
`verified_recipes.mineral_kaynagi`: K/P/Na'nın hangi kaynaktan geldiği (ör. usda_sr_legacy_v1); `besin_kaynagi` kalori/makro içindir ve DEĞİŞMEZ.
Mevcut satırlar NULL kalır; değerler `scripts/seed_core_foods.py` ve `scripts/backfill_recipe_minerals.py` ile doldurulur.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261008_0017"
down_revision = "20261007_0016"
branch_labels = None
depends_on = None

_KOLONLAR = {
    "core_foods": (("potasyum_100g", "REAL"), ("fosfor_100g", "REAL")),
    "verified_recipes": (("potasyum_mg", "REAL"), ("fosfor_mg", "REAL"), ("mineral_kaynagi", "TEXT")),
    "budget_items": (("potasyum_mg", "REAL"), ("fosfor_mg", "REAL"), ("besin_kaynagi", "TEXT")),
}


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    for tablo, kolonlar in _KOLONLAR.items():
        mevcut = {k["name"] for k in insp.get_columns(tablo)}
        for kolon, tanim in kolonlar:
            if kolon not in mevcut:
                op.execute(f"ALTER TABLE {tablo} ADD COLUMN {kolon} {tanim}")


def downgrade() -> None:
    for tablo, kolonlar in _KOLONLAR.items():
        for kolon, _ in kolonlar:
            op.execute(f"ALTER TABLE {tablo} DROP COLUMN {kolon}")
