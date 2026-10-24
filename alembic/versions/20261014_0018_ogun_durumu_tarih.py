"""meal_status: gerçek tarih + "yedim" anındaki besin anlık görüntüsü (Görev 23c)

Revision ID: 20261014_0018
Revises: 20261008_0017
Create Date: 2026-10-14

Öğün durumu gün indeksiyle saklanıyordu; aynı plan günü ertesi hafta işaretlenince geçen
haftanınki eziliyordu. Bu göç YALNIZ ŞEMADIR:
- `tarih` (ISO gün) + `tarih_kaynagi` ('isaret' | 'turetilen' | 'eski_kayit'). Mevcut satırlar
  `tarih=NULL, tarih_kaynagi='eski_kayit'` olur: sessizce yanlış tarih yazılmaz. Türetilebilenler
  `scripts/oneoff/meal_status_tarih_turet.py --apply` ile ayrıca doldurulur.
- Besin anlık görüntüsü (ogun_adi, kcal, sodyum/potasyum/fosfor mg, besin_bayraklari_json,
  tarif_ref, besin_kaynagi, porsiyon_orani): plan sonradan değişse de geçmiş gün değişmez.
  Boş = bilinmiyor, 0 değil.
- Benzersizlik (plan_ref, gun, ogun) -> (plan_ref, tarih, ogun).

`_ensure_db()` (src/db/sema_ek.py `_faz0018_ogun_durumu_tarih`) ile AYNI şema.
Downgrade kayıplıdır: eski benzersizlik için aynı (plan_ref, gun, ogun) satırlarından yalnız en
yenisi kalır.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261014_0018"
down_revision = "20261008_0017"
branch_labels = None
depends_on = None

_KOLONLAR: tuple[tuple[str, str], ...] = (
    ("tarih", "TEXT"),
    ("tarih_kaynagi", "TEXT NOT NULL DEFAULT 'eski_kayit'"),
    ("ogun_adi", "TEXT"),
    ("kcal", "REAL"),
    ("sodyum_mg", "REAL"),
    ("potasyum_mg", "REAL"),
    ("fosfor_mg", "REAL"),
    ("besin_bayraklari_json", "TEXT"),
    ("tarif_ref", "TEXT"),
    ("besin_kaynagi", "TEXT"),
    ("porsiyon_orani", "REAL"),
)


def upgrade() -> None:
    bind = op.get_bind()
    mevcut = {k["name"] for k in sa.inspect(bind).get_columns("meal_status")}
    for kolon, tanim in _KOLONLAR:
        if kolon not in mevcut:
            op.execute(f"ALTER TABLE meal_status ADD COLUMN {kolon} {tanim}")
    op.execute("DROP INDEX IF EXISTS idx_meal_status_slot")
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_meal_status_slot_tarih "
        "ON meal_status (account_id, target_key, plan_ref, tarih, ogun)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_meal_status_tarih ON meal_status (account_id, target_key, tarih)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_meal_status_tarih")
    op.execute("DROP INDEX IF EXISTS idx_meal_status_slot_tarih")
    op.execute(
        "DELETE FROM meal_status WHERE id NOT IN ("
        "SELECT MAX(id) FROM meal_status GROUP BY account_id, target_key, plan_ref, gun, ogun)"
    )
    for kolon, _ in reversed(_KOLONLAR):
        op.execute(f"ALTER TABLE meal_status DROP COLUMN {kolon}")
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_meal_status_slot "
        "ON meal_status (account_id, target_key, plan_ref, gun, ogun)"
    )
