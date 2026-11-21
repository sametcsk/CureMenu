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


def _isitma_kilidi_tut(sure: float):
    """Gerçek `isit_model`in yaptığı gibi kilidi tutan arka plan iş parçacığı."""
    tutuldu = threading.Event()

    def govde():
        with memory._yukleme_kilidi:
            tutuldu.set()
            time.sleep(sure)

    t = threading.Thread(target=govde)
    t.start()
    assert tutuldu.wait(2)
    return t


def test_model_isinirken_hafiza_beklemeden_bos_doner(monkeypatch):
    """Görev 84: model yüklenirken `hafizadakini_getir` kilidi BEKLEMEZ, çökmez, [] döner."""
    monkeypatch.setattr(memory, "_vector_db", None)
    monkeypatch.setattr(memory, "_is_memory_namespace", lambda _v: True)
    monkeypatch.setattr(memory, "_get_vector_db", lambda: (_ for _ in ()).throw(AssertionError("beklememeli / yüklememeli")))
    t = _isitma_kilidi_tut(1.5)
    bas = time.perf_counter()
    sonuc = memory.hafizadakini_getir("ns", "merhaba")
    gecen = time.perf_counter() - bas
    t.join()
    assert sonuc == [] and gecen < 0.5


def test_model_isinirken_klinik_kanit_hemen_fail_closed(monkeypatch):
    """Görev 84: model yüklenirken `klinik_bilgi_getir` beklemeden `kanit_alinamadi=True` verir ("eşleşme yok" değil)."""
    monkeypatch.setattr(memory, "_embeddings", None)
    t = _isitma_kilidi_tut(1.5)
    bas = time.perf_counter()
    sonuc = memory.klinik_bilgi_getir("diyabet ekmek")
    gecen = time.perf_counter() - bas
    t.join()
    assert sonuc.kanit_alinamadi is True and sonuc.hata_turu == "ModelYukleniyor" and str(sonuc) == "" and gecen < 0.5


def test_kilit_bos_iken_tembel_yukleme_eskisi_gibi(monkeypatch):
    """Görev 84: kilidi kimse tutmuyorsa (ısıtma başlamadı/bitti) davranış değişmez: tembel yükleme çağrılır."""
    cagrilar = []

    class SahteDb:
        def similarity_search(self, **_k):
            return []

    monkeypatch.setattr(memory, "_vector_db", None)
    monkeypatch.setattr(memory, "_is_memory_namespace", lambda _v: True)
    monkeypatch.setattr(memory, "_get_vector_db", lambda: cagrilar.append(1) or SahteDb())
    assert memory.hafizadakini_getir("ns", "merhaba") == [] and cagrilar == [1]


def test_isit_gomme_sahteyken_de_besin_sozlugunu_isitir(monkeypatch):
    cagrilar = []
    import src.quality.besin_karari as bk

    monkeypatch.setattr(bk, "besin_adlarini_cikar", lambda metin, *a, **k: cagrilar.append(metin) or [])
    assert memory._embeddings is not None  # conftest sahte gömmeyi önceden koydu
    memory.isit_ucuz()
    assert cagrilar == ["elma"]
