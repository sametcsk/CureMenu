"""Klinik kanıt sorgusu patlarsa sessiz boş sonuç dönmez: açık "kanıt alınamadı" durumu + loglama.

Kök: `memory.klinik_bilgi_getir` her istisnayı yutup `ClinicalEvidence("")` döndürüyordu; çağıran bunu
"eşleşme yok" ile aynı sanıyordu (Chroma InternalError sessizce kanıtsızlığa dönüşüyordu).
"""
import logging

import pytest

from src import memory
from src.messages import KLINIK_KANIT_ALINAMADI


class _PatlayanDb:
    class _Koleksiyon:
        @staticmethod
        def count():
            return 1

    _collection = _Koleksiyon()

    def similarity_search_with_score(self, query, k):
        raise RuntimeError("Error creating hnsw segment reader: Nothing found on disk")


class _BosDb:
    class _Koleksiyon:
        @staticmethod
        def count():
            return 0

    _collection = _Koleksiyon()

    def similarity_search_with_score(self, query, k):
        return []


def test_sorgu_hatasi_acik_durumla_doner_ve_loglanir(monkeypatch, caplog):
    monkeypatch.setattr(memory, "_klinik_db", _PatlayanDb())
    monkeypatch.setattr(memory, "_official_klinik_db", _PatlayanDb())
    with caplog.at_level(logging.ERROR):
        sonuc = memory.klinik_bilgi_getir("warfarin ispanak", k_adet=2)
    assert sonuc.kanit_alinamadi is True
    assert sonuc.hata_turu == "RuntimeError"
    assert str(sonuc) == ""  # metin yok; durum açık bayrakta
    assert any("clinical_evidence_search" in r.getMessage() for r in caplog.records)


def test_gercek_eslesme_yoklugu_alinamadi_sayilmaz(monkeypatch):
    monkeypatch.setattr(memory, "_klinik_db", _BosDb())
    monkeypatch.setattr(memory, "_official_klinik_db", _BosDb())
    sonuc = memory.klinik_bilgi_getir("warfarin ispanak", k_adet=2)
    assert sonuc.kanit_alinamadi is False and str(sonuc) == ""


def test_ilac_etkilesim_ozeti_alinamadi_durumunu_eslesme_yok_ile_karistirmaz(monkeypatch):
    from src import ilac_etkilesim

    monkeypatch.setattr(memory, "_klinik_db", _PatlayanDb())
    monkeypatch.setattr(memory, "_official_klinik_db", _PatlayanDb())
    monkeypatch.setattr(ilac_etkilesim, "klinik_bilgi_getir", memory.klinik_bilgi_getir)
    ozet = ilac_etkilesim.ilac_etkilesim_ozeti(["bilinmeyenilacxyz"])
    assert KLINIK_KANIT_ALINAMADI in ozet
    assert "yeterli bir etkilesim eslesmesi bulunamadi" not in ozet


@pytest.mark.parametrize("deger", [KLINIK_KANIT_ALINAMADI])
def test_mesaj_kullaniciya_doner_ve_bos_degil(deger):
    assert deger.strip()
