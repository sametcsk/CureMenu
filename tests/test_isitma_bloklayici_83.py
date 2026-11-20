"""Görev 83: soğuk yük (chromadb içe aktarma, besin sözlüğü) istek son tarihi sayacının içinde ödenmez.

Kök neden (ölçüm): `chat_guvenlik.tur_baslat` sayacı açar ve ilk istekte besin sözlüğünü (~1.5 sn) + `memory._get_vector_db`
chromadb içe aktarmasını (~1.5 sn) tembel yükler; `isit` gömme sahteyken hiçbir şey ısıtmıyordu ve lifespan beklemiyordu."""
from __future__ import annotations

import time

from fastapi.testclient import TestClient

from src import memory


def test_lifespan_isitma_bitmeden_istek_almaz(monkeypatch):
    durum = {"bitti": False}

    def yavas_isit():
        time.sleep(0.3)
        durum["bitti"] = True

    monkeypatch.setattr(memory, "isit", yavas_isit)
    from api import app

    with TestClient(app, base_url="https://testserver"):  # yalitim-istisnasi: isit, lifespan acilmadan ONCE yamalanir (client fixture'i gövdeden önce açılır)
        assert durum["bitti"] is True


def test_isit_gomme_sahteyken_de_besin_sozlugunu_isitir(monkeypatch):
    cagrilar = []
    import src.quality.besin_karari as bk

    monkeypatch.setattr(bk, "besin_adlarini_cikar", lambda metin, *a, **k: cagrilar.append(metin) or [])
    assert memory._embeddings is not None  # conftest sahte gömmeyi önceden koydu
    memory.isit()
    assert cagrilar == ["elma"]
