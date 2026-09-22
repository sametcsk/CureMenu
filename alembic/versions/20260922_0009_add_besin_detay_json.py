"""add besin_detay_json to verified_recipes for deterministic nutrition breakdowns

Revision ID: 20260922_0009
Revises: 20260921_0008
Create Date: 2026-09-22

Faz 3: Deterministik besin motoru, her tarif için malzeme bazlı gramaj ve
makro dökümünü `besin_detay_json` kolonunda saklar.
Format:
{
    "tam_hesaplandi": bool,
    "eksik_malzemeler": list[str],
    "malzeme_dokumu": list[{
        "malzeme": str,
        "miktar_metni": str,
        "gramaj": float | None,
        "status": str,
        "food_id": str | None,
        "kalori": float | None,
        ...
    }]
}
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "20260922_0009"
down_revision = "20260921_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # SQLite 3.35.0+ ve PostgreSQL ALTER TABLE ADD COLUMN destekler.
    op.add_column(
        "verified_recipes",
        sa.Column("besin_detay_json", sa.Text(), nullable=False, server_default="{}"),
    )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if insp.has_table("verified_recipes"):
        columns = [c["name"] for c in insp.get_columns("verified_recipes")]
        if "besin_detay_json" in columns:
            op.drop_column("verified_recipes", "besin_detay_json")
