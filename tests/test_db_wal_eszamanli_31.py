"""Görev 31: taze veritabanına eşzamanlı ilk bağlantılar `PRAGMA journal_mode=WAL` yüzünden 'database is locked' vermemeli.

SQLite, WAL'a geçiş sırasında kilidi `busy_timeout`/`timeout`'a RAĞMEN hemen reddedebilir; bu, taze DB'de eşzamanlı
ilk isteklerde (ör. kayıt sayfasındaki anonim /api/analytics/event) 500'ün kök nedeniydi (Görev 28-2 borcu)."""
import threading
import uuid

import pytest

from src.config import settings
from src.db.core import _connect


@pytest.mark.parametrize("tur", range(15))
def test_taze_dosyaya_eszamanli_baglanti_kilitlenmez(tmp_path, monkeypatch, tur):
    monkeypatch.setattr(settings, "CUREMENU_DB_PATH", str(tmp_path / f"taze_{uuid.uuid4().hex}.db"))
    hatalar, modlar = [], []

    def baglan():
        try:
            c = _connect()
            modlar.append(c.execute("PRAGMA journal_mode").fetchone()[0].lower())
            c.close()
        except Exception as e:  # noqa: BLE001 — test: her hata kayda geçer
            hatalar.append(repr(e))

    isler = [threading.Thread(target=baglan) for _ in range(16)]
    [t.start() for t in isler]
    [t.join() for t in isler]
    assert not hatalar, hatalar[:2]
    assert modlar == ["wal"] * 16
