"""profiles.profil_data: genetik_hastaliklar alanı silinir (KVKK veri minimizasyonu, Görev 21b)

Revision ID: 20261005_0013
Revises: 20261002_0012
Create Date: 2026-10-05

`genetik_hastaliklar` ayrı bir kolon DEĞİL, `profiles.profil_data` JSON'unun içinde
(`ana_kullanici` ve her `aile_uyeleri[]` öğesinde) duruyordu. Alan ürünün hiçbir karar
yolunda kullanılmıyordu; yalnız LLM bağlam metnine giriyordu ve KVKK md.6 kapsamında
özel nitelikli (genetik) veri ile üçüncü kişi (aile) verisi taşıyordu. Bu göç alanı
tüm satırlardan SİLER.

GERİ DÖNÜŞ YOK: downgrade bilerek boştur. Silinen değerler hiçbir yere yedeklenmez
(yedek, silmenin amacını bozar; 0012'deki `.tmp/backups` deseni burada UYGULANMAZ).
Alan kodda da kaldırıldığı için geri eklenecek bir kolon yoktur; eski sürümün
`profil_data`'sı alanı varsayılan boş listeyle okur.
"""

from __future__ import annotations

import json

import sqlalchemy as sa
from alembic import op


revision = "20261005_0013"
down_revision = "20261002_0012"
branch_labels = None
depends_on = None

_ALAN = "genetik_hastaliklar"


def alani_temizle(ham: str | None) -> tuple[str | None, int]:
    """(yeni_json, silinen_dolu_alan_sayısı). Bozuk ya da alansız JSON olduğu gibi döner."""
    try:
        veri = json.loads(ham or "")
    except (TypeError, ValueError):
        return ham, 0
    if not isinstance(veri, dict):
        return ham, 0
    kisiler = []
    if isinstance(veri.get("ana_kullanici"), dict):
        kisiler.append(veri["ana_kullanici"])
    kisiler.extend(u for u in (veri.get("aile_uyeleri") or []) if isinstance(u, dict))
    silinen = 0
    for kisi in kisiler:
        if _ALAN in kisi:
            silinen += 1 if kisi[_ALAN] else 0
            del kisi[_ALAN]
    return json.dumps(veri, ensure_ascii=False), silinen


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("profiles"):
        return
    # Değerler okunmaz/yazdırılmaz; yalnız dolu alan SAYISI raporlanır.
    satirlar = bind.execute(sa.text("SELECT account_id, profil_data FROM profiles")).fetchall()
    guncellenen = dolu_alan = 0
    for account_id, ham in satirlar:
        yeni, silinen = alani_temizle(ham)
        if yeni != ham:
            bind.execute(
                sa.text("UPDATE profiles SET profil_data = :p WHERE account_id = :a"),
                {"p": yeni, "a": account_id},
            )
            guncellenen += 1
        dolu_alan += silinen
    print(f"0013: {len(satirlar)} profil tarandı, {guncellenen} satır güncellendi, {dolu_alan} dolu genetik alan silindi")


def downgrade() -> None:
    """Bilerek boş: silinen veri geri gelmez (bkz. modül docstring'i)."""
