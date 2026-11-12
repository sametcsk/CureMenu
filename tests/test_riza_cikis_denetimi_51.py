"""Görev 51: `cikisi_denetle` onarımında `RizaGerekli` yutulmaz (403 consent_required akışı korunur)."""
from __future__ import annotations

import asyncio

import pytest

import src.llm as llm
from src import chat_guvenlik as cg
from src import sohbet_ayristirici as sa
from src.privacy.consent import RizaGerekli
from tests.test_sohbet_uygunluk_50b import _tg
from tests.sahte_ayristirici import oge, tablo_ayristirici


@pytest.fixture(autouse=True)
def _son_tarih_sizmasin():
    yield
    llm._ISTEK_SON_TARIHI.set(None)


def test_onarimda_riza_gerekli_yutulmaz(monkeypatch):
    taslak = "Nutella yiyebilirsin, harika!"
    ayr = sa.Ayristirma(niyet="oneri", besinler=[oge("nutella", (), "oneriliyor")])
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", tablo_ayristirici({taslak: ayr}))

    def riza_yok(cevap, ogeler):
        raise RizaGerekli(["yurtdisi"])

    monkeypatch.setattr(cg, "_yeniden_yaz", riza_yok)
    tg = _tg("akşam ne yesem", alerjiler=["fındık"])
    with pytest.raises(RizaGerekli):
        asyncio.run(cg.cikisi_denetle(tg, taslak))


def test_onarimda_baska_hata_hala_fail_closed(monkeypatch):
    taslak = "Nutella yiyebilirsin, harika!"
    ayr = sa.Ayristirma(niyet="oneri", besinler=[oge("nutella", (), "oneriliyor")])
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", tablo_ayristirici({taslak: ayr}))

    def coktu(cevap, ogeler):
        raise RuntimeError("llm")

    monkeypatch.setattr(cg, "_yeniden_yaz", coktu)
    tg = _tg("akşam ne yesem", alerjiler=["fındık"])
    son, _, _ = asyncio.run(cg.cikisi_denetle(tg, taslak))
    assert son == cg.CIKIS_GUVENLI_DEGIL
