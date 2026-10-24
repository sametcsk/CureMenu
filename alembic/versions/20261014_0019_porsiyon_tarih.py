"""budget_portions: onaylanan porsiyon oranı yalnız o TARİH için geçerli (Görev 23c)

Revision ID: 20261014_0019
Revises: 20261014_0018
Create Date: 2026-10-14

Porsiyon oranı (plan_ref, gun, ogun) ile saklanıyordu: bu salı onaylanan %80 gelecek salıya da
uygulanıyordu. 0018 ile aynı ilke, YALNIZ ŞEMA:
- `tarih` + `tarih_kaynagi` ('isaret' | 'turetilen' | 'eski_kayit'). Mevcut satırlar SİLİNMEZ,
  `tarih=NULL, 'eski_kayit'` olur ve hesaba girmez. Türetilebilenler
  `scripts/oneoff/meal_status_tarih_turet.py --apply` ile doldurulur.
- Benzersizlik (plan_ref, gun, ogun) -> (plan_ref, tarih, ogun).

`_ensure_db()` (src/db/sema_ek.py `_faz0019_porsiyon_tarih`) ile AYNI şema. Downgrade kayıplıdır:
aynı (plan_ref, gun, ogun) satırlarından yalnız en yenisi kalır.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261014_0019"
down_revision = "20261014_0018"
branch_labels = None
depends_on = None

_KOLONLAR: tuple[tuple[str, str], ...] = (
    ("tarih", "TEXT"),
    ("tarih_kaynagi", "TEXT NOT NULL DEFAULT 'eski_kayit'"),
)


def upgrade() -> None:
    mevcut = {k["name"] for k in sa.inspect(op.get_bind()).get_columns("budget_portions")}
    for kolon, tanim in _KOLONLAR:
        if kolon not in mevcut:
            op.execute(f"ALTER TABLE budget_portions ADD COLUMN {kolon} {tanim}")
    op.execute("DROP INDEX IF EXISTS idx_budget_portions_slot")
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_budget_portions_slot_tarih "
        "ON budget_portions (account_id, target_key, plan_ref, tarih, ogun)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_budget_portions_slot_tarih")
    op.execute(
        "DELETE FROM budget_portions WHERE rowid NOT IN ("
        "SELECT MAX(rowid) FROM budget_portions GROUP BY account_id, target_key, plan_ref, gun, ogun)"
    )
    for kolon, _ in reversed(_KOLONLAR):
        op.execute(f"ALTER TABLE budget_portions DROP COLUMN {kolon}")
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_budget_portions_slot "
        "ON budget_portions (account_id, target_key, plan_ref, gun, ogun)"
    )
