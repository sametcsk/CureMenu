"""Görev 67: ayrıştırıcı günlüğüne yalnız sayılar (kisi_sayisi, sonuc); kişi ifadesi ve adı ASLA yazılmaz."""
import asyncio
import logging

from src import sohbet_ayristirici as sa
from tests.sahte_ayristirici import GERCEK_AYRISTIR

GIZLI_IFADE, GIZLI_AD = "Büyükanneme", "Hatice"


def test_gunluk_yalniz_sayi_tasir(monkeypatch, caplog):
    sonuc = sa.Ayristirma(niyet="uygunluk_sorusu", besinler=[sa.Oge(ad="greyfurt")], konusan="haric",
                          kisiler=[sa.KisiGondermesi(ifade=GIZLI_IFADE, yakinlik="buyukanne", ad=GIZLI_AD)])
    monkeypatch.setattr(sa, "_cagir", lambda metin, kaynak, sure: sonuc)
    with caplog.at_level(logging.DEBUG, logger="src.sohbet_ayristirici"):
        geri = asyncio.run(GERCEK_AYRISTIR(f"{GIZLI_IFADE} greyfurt verebilir miyim?", "mesaj"))
    assert geri is sonuc
    metin = "\n".join(r.getMessage() for r in caplog.records)
    assert "kisi_sayisi=1" in metin and "sonuc=ok" in metin
    assert GIZLI_IFADE not in metin and GIZLI_AD not in metin and "buyukanne" not in metin and "greyfurt" not in metin


def test_dusen_ayristirmada_kisi_sayisi_sifir(monkeypatch, caplog):
    def _hata(*_a):
        raise RuntimeError(f"{GIZLI_IFADE} {GIZLI_AD}")

    monkeypatch.setattr(sa, "_cagir", _hata)
    with caplog.at_level(logging.DEBUG, logger="src.sohbet_ayristirici"):
        assert asyncio.run(GERCEK_AYRISTIR("x", "mesaj")) is None
    metin = "\n".join(r.getMessage() for r in caplog.records)
    assert "kisi_sayisi=0" in metin and GIZLI_IFADE not in metin and GIZLI_AD not in metin
