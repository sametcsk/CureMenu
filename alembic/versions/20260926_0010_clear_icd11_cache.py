"""clear icd11_cache: LLM dönemi ICD-11 önbelleğini boşalt

Revision ID: 20260926_0010
Revises: 20260922_0009
Create Date: 2026-09-26

`icd_11_cevir` 207d311'den beri yalnız deterministik ve önbellek kullanmıyor.
Tablodaki satırlar LLM döneminden kalma sonuçlar ve hastalık listeleri içerir
(anahtar = küçük harfli hastalık listesi). Veri azaltma: satırlar silinir
(§11.4-24; ilke 10, 12). Tablo DROP edilmez; bu ayrı bir karardır ve
`_ensure_db()` ile şema paritesi korunur.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "20260926_0010"
down_revision = "20260922_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if sa.inspect(bind).has_table("icd11_cache"):
        op.execute("DELETE FROM icd11_cache")


def downgrade() -> None:
    # Bilinçli no-op: türetilebilir önbellek, geri yükleme yok. Silinen satırlar
    # LLM çıktısıydı ve yeniden üretilmemeli (canlı akışta LLM çağrısı yok).
    pass
