"""verified_recipes: tarif kaynağı (atıf) icerik_kaynagi'na taşınır, sahte uzman onayı kaldırılır

Revision ID: 20261002_0012
Revises: 20260930_0011
Create Date: 2026-10-02

Mevcut 146 tarifte `besin_kaynagi` bir TikTok URL'si taşıyordu (atıf) ve
`onaylayan_uzman` hiçbir gerçek klinik onayı yansıtmıyordu. Bu göç:
- `icerik_kaynagi` boşsa ve `besin_kaynagi` URL (http) içeriyorsa metni olduğu gibi `icerik_kaynagi`'na taşır,
  `besin_kaynagi`'nı 'llm_estimate' yapar (makro henüz USDA'dan hesaplanmadı);
- `onaylayan_uzman`'ı NULL yapar.

Upgrade, eski değerleri `.tmp/backups/pre0012_verified_recipes.json` dosyasına yazar;
downgrade değerleri oradan geri koyar (göç dosyasına sabit veri yazılmaz).
"""

from __future__ import annotations

import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op


revision = "20261002_0012"
down_revision = "20260930_0011"
branch_labels = None
depends_on = None

_YEDEK = Path(__file__).resolve().parents[2] / ".tmp" / "backups" / "pre0012_verified_recipes.json"


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("verified_recipes"):
        return
    satirlar = bind.execute(
        sa.text("SELECT recipe_id, icerik_kaynagi, besin_kaynagi, onaylayan_uzman FROM verified_recipes")
    ).fetchall()
    _YEDEK.parent.mkdir(parents=True, exist_ok=True)
    yedek = {r[0]: {"icerik_kaynagi": r[1], "besin_kaynagi": r[2], "onaylayan_uzman": r[3]} for r in satirlar}
    if _YEDEK.exists():
        # İkinci çalıştırma ilk (gerçek) yedeğin üstüne yazmasın.
        yedek = {**yedek, **json.loads(_YEDEK.read_text(encoding="utf-8"))}
    _YEDEK.write_text(json.dumps(yedek, ensure_ascii=False, indent=1), encoding="utf-8")
    bind.execute(
        sa.text(
            "UPDATE verified_recipes SET icerik_kaynagi = besin_kaynagi, besin_kaynagi = 'llm_estimate' "
            "WHERE icerik_kaynagi = '' AND besin_kaynagi LIKE '%http%'"
        )
    )
    bind.execute(sa.text("UPDATE verified_recipes SET onaylayan_uzman = NULL"))


def downgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("verified_recipes"):
        return
    if not _YEDEK.exists():
        raise RuntimeError(f"Downgrade için yedek yok: {_YEDEK}")
    yedek = json.loads(_YEDEK.read_text(encoding="utf-8"))
    for recipe_id, eski in yedek.items():
        bind.execute(
            sa.text(
                "UPDATE verified_recipes SET icerik_kaynagi = :ik, besin_kaynagi = :bk, "
                "onaylayan_uzman = :ou WHERE recipe_id = :rid"
            ),
            {"ik": eski["icerik_kaynagi"], "bk": eski["besin_kaynagi"], "ou": eski["onaylayan_uzman"], "rid": recipe_id},
        )
