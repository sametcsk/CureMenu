"""Görev 83: soğuk yük (chromadb içe aktarma, besin sözlüğü) istek son tarihi sayacının içinde ödenmez.

Kök neden (ölçüm): `chat_guvenlik.tur_baslat` sayacı açar ve ilk istekte besin sözlüğünü (~1.5 sn) + `memory._get_vector_db`
chromadb içe aktarmasını (~1.5 sn) tembel yükler; `isit` gömme sahteyken hiçbir şey ısıtmıyordu ve lifespan beklemiyordu."""
from __future__ import annotations

import threading
import time

from fastapi.testclient import TestClient

from src import memory


def test_lifespan_isitma_bitmeden_istek_almaz(monkeypatch):
    durum = {"bitti": False}

    def yavas_isit():
        time.sleep(0.3)
        durum["bitti"] = True

    monkeypatch.setattr(memory, "isit_ucuz", yavas_isit)
    monkeypatch.setattr(memory, "isit_model", lambda: None)
    from api import app

    with TestClient(app, base_url="https://testserver"):  # yalitim-istisnasi: isit_ucuz, lifespan acilmadan ONCE yamalanir (client fixture'i gövdeden önce açılır)
        assert durum["bitti"] is True


def test_lifespan_gomme_modelini_beklemez(monkeypatch):
    """Görev 84: ağır kısım arka planda; lifespan onu beklemeden açılır."""
    olay = threading.Event()
    monkeypatch.setattr(memory, "isit_ucuz", lambda: None)
    monkeypatch.setattr(memory, "isit_model", lambda: olay.wait(5))
    from api import app

    bas = time.perf_counter()
    with TestClient(app, base_url="https://testserver"):  # yalitim-istisnasi: isit_model, lifespan acilmadan ONCE yamalanir
        assert time.perf_counter() - bas < 2.0 and not olay.is_set()
        olay.set()


def test_model_hazir_degilken_hafiza_cagrisi_yuklemeyi_bekler_hata_vermez(monkeypatch):
    """Görev 84: ısıtma iş parçacığı kilidi tutarken gelen istek (a) çökmez, (b) yüklemenin bitmesini bekler, (c) tek yükleme."""
    class SahteDb:
        def similarity_search(self, **_k):
            return []

    yuklemeler = []
    kilit_alindi = threading.Event()

    def isitma_iplik():  # gerçek isit_model'in yaptığı: kilidi tutarak yükle, sonra _vector_db'yi koy
        with memory._yukleme_kilidi:
            kilit_alindi.set()
            time.sleep(0.4)
            yuklemeler.append(1)
            memory._vector_db = SahteDb()

    monkeypatch.setattr(memory, "_vector_db", None)
    monkeypatch.setattr(memory, "_is_memory_namespace", lambda _v: True)
    t = threading.Thread(target=isitma_iplik)
    t.start()
    assert kilit_alindi.wait(2)
    bas = time.perf_counter()
    sonuc = memory.hafizadakini_getir("ns", "merhaba")  # istek: kilitte bekler, yükleme bitince SahteDb'yi kullanır
    gecen = time.perf_counter() - bas
    t.join()
    assert sonuc == [] and gecen >= 0.25 and yuklemeler == [1]


def test_isit_gomme_sahteyken_de_besin_sozlugunu_isitir(monkeypatch):
    cagrilar = []
    import src.quality.besin_karari as bk

    monkeypatch.setattr(bk, "besin_adlarini_cikar", lambda metin, *a, **k: cagrilar.append(metin) or [])
    assert memory._embeddings is not None  # conftest sahte gömmeyi önceden koydu
    memory.isit_ucuz()
    assert cagrilar == ["elma"]
