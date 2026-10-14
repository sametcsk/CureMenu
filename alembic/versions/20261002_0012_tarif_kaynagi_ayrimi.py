"""verified_recipes: tarif kaynağı (atıf) icerik_kaynagi'na taşınır, sahte uzman onayı kaldırılır

Revision ID: 20261002_0012
Revises: 20260930_0011
Create Date: 2026-10-02

Mevcut 146 tarifte `besin_kaynagi` bir TikTok URL'si taşıyordu (atıf) ve
`onaylayan_uzman` hiçbir gerçek klinik onayı yansıtmıyordu. Bu göç:
- `icerik_kaynagi` boşsa ve `besin_kaynagi` URL (http) içeriyorsa metni olduğu gibi `icerik_kaynagi`'na taşır,
  `besin_kaynagi`'nı 'llm_estimate' yapar (makro henüz USDA'dan hesaplanmadı);
- `onaylayan_uzman`'ı NULL yapar.

Upgrade, eski değerleri `data/migration_backups/pre0012_verified_recipes.json`
dosyasına yazar (sürüm kontrollü; kişi verisi yok: tarif kimliği + halka açık
kaynak atfı); downgrade değerleri oradan geri koyar. `CUREMENU_PRE0012_YEDEK`
ortam değişkeni yolu değiştirir — testler bunu geçici dizine yönlendirir.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import sqlalchemy as sa
from alembic import op


revision = "20261002_0012"
down_revision = "20260930_0011"
branch_labels = None
depends_on = None

_VARSAYILAN_YEDEK = (
    Path(__file__).resolve().parents[2] / "data" / "migration_backups" / "pre0012_verified_recipes.json"
)


def _yedek_yolu() -> Path:
    return Path(os.environ.get("CUREMENU_PRE0012_YEDEK") or _VARSAYILAN_YEDEK)


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("verified_recipes"):
        return
    satirlar = bind.execute(
        sa.text("SELECT recipe_id, icerik_kaynagi, besin_kaynagi, onaylayan_uzman FROM verified_recipes")
    ).fetchall()
    yol = _yedek_yolu()
    yedek = {r[0]: {"icerik_kaynagi": r[1], "besin_kaynagi": r[2], "onaylayan_uzman": r[3]} for r in satirlar}
    mevcut = json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else None
    if mevcut is not None:
        # İkinci çalıştırma ilk (gerçek) yedeğin üstüne yazmasın.
        yedek = {**yedek, **mevcut}
    if yedek != mevcut:
        # Sürüm kontrollü dosya yalnız yeni kayıt geldiğinde yeniden yazılır.
        yol.parent.mkdir(parents=True, exist_ok=True)
        yol.write_text(json.dumps(yedek, ensure_ascii=False, indent=1), encoding="utf-8")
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
    yol = _yedek_yolu()
    if not yol.exists():
        raise RuntimeError(f"Downgrade için yedek yok: {yol}")
    yedek = json.loads(yol.read_text(encoding="utf-8"))
    for recipe_id, eski in yedek.items():
        bind.execute(
            sa.text(
                "UPDATE verified_recipes SET icerik_kaynagi = :ik, besin_kaynagi = :bk, "
                "onaylayan_uzman = :ou WHERE recipe_id = :rid"
            ),
            {"ik": eski["icerik_kaynagi"], "bk": eski["besin_kaynagi"], "ou": eski["onaylayan_uzman"], "rid": recipe_id},
        )
