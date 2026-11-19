"""Hesap silme defteri (Görev 80): "hangi hesap, ne zaman, neden, hangi veri türleri silindi" ispatı.

SIFIR-PHI: hesap kimliği yalnız HMAC özeti (`anonymize_account`) olarak saklanır; ad, e-posta, telefon, profil ya da sağlık
verisi yoktur. `neden` serbest metin DEĞİL, sabit listedir (CHECK); `silinen_turler_json` yalnız tablo adı → pozitif satır
sayısıdır. Defter satırı hesap silinse de kalır (özet geri çözülemez). `alembic/versions/20261120_0024_*.py` ile AYNI şema.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone

from src.llm_telemetry import anonymize_account

NEDENLER: tuple[str, ...] = ("test_hesabi", "pilot_oncesi_temizlik", "kullanici_istegi", "diger")
YONTEMLER: tuple[str, ...] = ("betik", "api")
_TABLO_ADI = re.compile(r"^[a-z][a-z0-9_]*$")

SILME_DEFTERI_DDL = """
    CREATE TABLE IF NOT EXISTS silme_defteri (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ozet_hmac TEXT NOT NULL,
        silme_tarihi TEXT NOT NULL,
        neden TEXT NOT NULL CHECK (neden IN ('test_hesabi', 'pilot_oncesi_temizlik', 'kullanici_istegi', 'diger')),
        yontem TEXT NOT NULL CHECK (yontem IN ('betik', 'api')),
        silinen_turler_json TEXT NOT NULL DEFAULT '{}'
    )
"""


def silme_defteri_ddl(cursor: sqlite3.Cursor) -> None:
    """`_ensure_db()` kancası (0024)."""
    cursor.execute(SILME_DEFTERI_DDL)


def silme_defteri_yaz(
    conn: sqlite3.Connection, account_id: str, neden: str, yontem: str, silinen: dict[str, int], *, ozet: str | None = None
) -> None:
    """Bir silme olayını deftere yazar. `silinen`: tablo adı → silinen satır sayısı (yalnız pozitifler ve geçerli adlar girer).

    `ozet`: hesaba bağlı OLMAYAN silmeler için (ör. sahipsiz hafıza) sabit etiket; verilirse `account_id` özetlenmez."""
    if neden not in NEDENLER:
        raise ValueError(f"neden sabit listede değil: {neden!r}")
    if yontem not in YONTEMLER:
        raise ValueError(f"yontem sabit listede değil: {yontem!r}")
    turler = {
        ad: int(sayi)
        for ad, sayi in silinen.items()
        if _TABLO_ADI.match(str(ad)) and isinstance(sayi, int) and not isinstance(sayi, bool) and sayi > 0
    }
    conn.execute(
        "INSERT INTO silme_defteri (ozet_hmac, silme_tarihi, neden, yontem, silinen_turler_json) VALUES (?, ?, ?, ?, ?)",
        (
            ozet if ozet is not None else anonymize_account(account_id),
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
            neden,
            yontem,
            json.dumps(turler, sort_keys=True),
        ),
    )
    conn.commit()
