"""Tek saat kaynağı (src/saat.py): gün APP_TZ'ye göre hesaplanır, dönüş naive yerel saattir."""
from datetime import date, datetime, timezone

from src import saat
from src.config import settings

UTC_GECE = datetime(2026, 10, 14, 22, 30, tzinfo=timezone.utc)  # İstanbul'da 15 Ekim 01:30


def test_utc_gece_istanbulda_ertesi_gun(sabit_saat):
    sabit_saat.ayarla(UTC_GECE)
    assert saat.bugun() == date(2026, 10, 15)
    assert saat.simdi() == datetime(2026, 10, 15, 1, 30)


def test_app_tz_utc_ise_ayni_an_ayni_gun(sabit_saat, monkeypatch):
    monkeypatch.setattr(settings, "APP_TZ", "UTC")
    sabit_saat.ayarla(UTC_GECE)
    assert saat.bugun() == date(2026, 10, 14)


def test_simdi_naive_doner_db_metin_karsilastirmasi_bozulmaz(sabit_saat):
    an = saat.simdi()
    assert an.tzinfo is None
    assert "+" not in an.isoformat()


def test_varsayilan_kaynak_gercek_saat_aware_doner():
    assert saat._kaynak().tzinfo is not None
