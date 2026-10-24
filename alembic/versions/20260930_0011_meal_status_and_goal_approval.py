"""meal_status tablosu + user_goals diyetisyen onayı ve hesap zinciri kolonları

Revision ID: 20260930_0011
Revises: 20260926_0010
Create Date: 2026-09-30

Öğün durumu dört değerlidir: satır yok = girilmedi; 'yedim' / 'farkli' / 'yemedim'.
Girilmedi bilerek saklanmaz. `src/db/sema_ek.py:_faz0011_ogun_durumu_ve_hedef_onayi`
ile aynı şemayı üretir.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "20260930_0011"
down_revision = "20260926_0010"
branch_labels = None
depends_on = None

def _user_goals_kolonlari() -> list[sa.Column]:
    return [
        sa.Column("hiz_kodu", sa.Text(), nullable=True),
        sa.Column("hedef_farki_kcal", sa.Float(), nullable=True),
        sa.Column("onay_durumu", sa.Text(), nullable=False, server_default="aktif"),
        sa.Column("onaylanan_hedef_kcal", sa.Float(), nullable=True),
        sa.Column("onaylayan_dietitian_id", sa.Text(), nullable=True),
        sa.Column("onay_at", sa.Text(), nullable=True),
    ]


def upgrade() -> None:
    # _ensure_db() bu şemayı zaten üretmiş olabilir; var olanı yeniden yaratma.
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if not insp.has_table("meal_status"):
        op.create_table(
            "meal_status",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("account_id", sa.Text(), nullable=False),
            sa.Column("target_key", sa.Text(), nullable=False),
            sa.Column("plan_ref", sa.Text(), nullable=False),
            sa.Column("gun", sa.Integer(), nullable=False),
            sa.Column("ogun", sa.Text(), nullable=False),
            sa.Column("durum", sa.Text(), nullable=False),
            sa.Column("updated_at", sa.Text(), nullable=False),
            sa.CheckConstraint("durum IN ('yedim', 'farkli', 'yemedim')", name="ck_meal_status_durum"),
        )
    mevcut_indexler = {i["name"] for i in sa.inspect(bind).get_indexes("meal_status")}
    if "idx_meal_status_slot" not in mevcut_indexler:
        op.create_index(
            "idx_meal_status_slot",
            "meal_status",
            ["account_id", "target_key", "plan_ref", "gun", "ogun"],
            unique=True,
        )
    mevcut_kolonlar = {c["name"] for c in sa.inspect(bind).get_columns("user_goals")}
    for kolon in _user_goals_kolonlari():
        if kolon.name not in mevcut_kolonlar:
            op.add_column("user_goals", kolon)


def downgrade() -> None:
    with op.batch_alter_table("user_goals") as batch:
        for kolon in reversed(_user_goals_kolonlari()):
            batch.drop_column(kolon.name)
    op.drop_index("idx_meal_status_slot", table_name="meal_status")
    op.drop_table("meal_status")
