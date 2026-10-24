"""expand the seven remaining phone-keyed tables with account_id and backfill them

Revision ID: 20260919_0006
Revises: 20260918_0005
Create Date: 2026-09-19

0005 was the EXPAND step for `profiles` alone. This is the EXPAND + BACKFILL step
for the seven Faz 1 tables that are still keyed on `telefon`: `interaction_logs`,
`clinical_decisions`, `daily_macros`, `saved_artifacts`, `media_assets`,
`dietitians` and `dietitian_clients`.

It only adds. The new column is nullable, the `telefon` column and every existing
telefon index stay in place, and no table is rewritten -- so reads keep working
untouched and this revision is safe to roll back. The physical key swap (dropping
`telefon`, making `account_id NOT NULL`, rewriting the UNIQUE constraints) requires
a full table rebuild on SQLite and is a separate revision, 0007.

Between this revision and 0007 the application dual-writes: every writer fills both
`telefon` and `account_id` (`account_id_for_telefon` in `src/db/core.py`). That is
what guarantees 0007's rebuild finds no row without an identity.

Rows whose `telefon` has no matching profile are NOT deleted here. A migration step
does not destroy data; it measures. They are counted and the count -- only the count,
never a row -- goes to the migration log (zero-PHI).

Must stay equivalent to `_faz0006_kimlik_genisletme()` in `src/db/sema_kimlik.py`;
`tests/test_migration_parity.py` enforces it.
"""

from __future__ import annotations

import logging

import sqlalchemy as sa
from alembic import op

revision = "20260919_0006"
down_revision = "20260918_0005"
branch_labels = None
depends_on = None

logger = logging.getLogger("alembic.identity_expand")

# (tablo, indeks adı, indeks SQL'i). UNIQUE olanlar bugünkü telefon bazlı UNIQUE
# kısıtların account_id karşılığıdır: telefon <-> account_id birebir olduğu için
# bugün ihlal üretemezler, ama çift-yazım yanlış bir account_id yazarsa bunu
# sessizce geçirmek yerine yüksek sesle kırarlar.
_TABLOLAR: tuple[tuple[str, str, str], ...] = (
    ("interaction_logs", "idx_interaction_logs_account_id",
     "CREATE INDEX IF NOT EXISTS idx_interaction_logs_account_id "
     "ON interaction_logs (account_id)"),
    ("clinical_decisions", "idx_clinical_decisions_account_id",
     "CREATE INDEX IF NOT EXISTS idx_clinical_decisions_account_id "
     "ON clinical_decisions (account_id)"),
    ("daily_macros", "idx_daily_macros_account_tarih",
     "CREATE INDEX IF NOT EXISTS idx_daily_macros_account_tarih "
     "ON daily_macros (account_id, tarih)"),
    ("saved_artifacts", "idx_saved_artifacts_account",
     "CREATE UNIQUE INDEX IF NOT EXISTS idx_saved_artifacts_account "
     "ON saved_artifacts (account_id, target_key, artifact_type)"),
    ("media_assets", "idx_media_assets_account",
     "CREATE UNIQUE INDEX IF NOT EXISTS idx_media_assets_account "
     "ON media_assets (account_id, target_key, media_type)"),
    ("dietitians", "idx_dietitians_account_id",
     "CREATE UNIQUE INDEX IF NOT EXISTS idx_dietitians_account_id "
     "ON dietitians (account_id)"),
    ("dietitian_clients", "idx_dietitian_clients_account",
     "CREATE UNIQUE INDEX IF NOT EXISTS idx_dietitian_clients_account "
     "ON dietitian_clients (dietitian_id, account_id, target_key)"),
)


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    for tablo, _indeks_adi, indeks_sql in _TABLOLAR:
        if not insp.has_table(tablo):
            continue

        # ADD COLUMN is O(1) in SQLite. Guarded by the inspector because
        # `_ensure_db()` may have already added it on a developer machine that
        # booted the app before running the migration.
        if "account_id" not in {col["name"] for col in insp.get_columns(tablo)}:
            op.execute(f"ALTER TABLE {tablo} ADD COLUMN account_id TEXT")

        # BACKFILL. One relational UPDATE, no Python row loop -- unlike 0005, which
        # had to generate UUIDs; here the identity already exists in `profiles`.
        # `WHERE account_id IS NULL` makes re-running this revision a no-op.
        op.execute(
            f"UPDATE {tablo} SET account_id = "
            f"(SELECT p.account_id FROM profiles p WHERE p.telefon = {tablo}.telefon) "
            f"WHERE account_id IS NULL"
        )
        op.execute(indeks_sql)

        yetim = bind.execute(
            sa.text(f"SELECT COUNT(*) FROM {tablo} WHERE account_id IS NULL")
        ).scalar()
        if yetim:
            logger.warning(
                "0006 backfill: %s has %d row(s) with no matching profile", tablo, yetim
            )


def downgrade() -> None:
    """Drop the new indexes and leave the columns in place.

    Same asymmetry, and the same reason, as 0005: identity is meant to be immutable.
    Dropping `account_id` in older SQLite means rebuilding all seven tables, and a
    downgrade/upgrade cycle would re-derive the values from `telefon` -- which is
    exactly the mutable key this migration exists to stop depending on. A nullable
    column left behind costs nothing and is what makes an EXPAND step rollback-safe.
    """
    bind = op.get_bind()
    insp = sa.inspect(bind)

    for tablo, indeks_adi, _indeks_sql in _TABLOLAR:
        if not insp.has_table(tablo):
            continue
        if indeks_adi in {idx["name"] for idx in insp.get_indexes(tablo)}:
            op.drop_index(indeks_adi, table_name=tablo)
