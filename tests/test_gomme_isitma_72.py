"""Görev 72 K6: gömme modeli + vektör DB uygulama açılışında (lifespan) arka planda ısınır.

Ölçüm (gerçek uvicorn, LLM yok, `.tmp/g72/olcum_gomme.py`): ilk istek ısıtmasız ~7,8 sn; ısıtmalı ≈ sıcak istek.
Isıtma en iyi çabadır: hata uygulamayı düşürmez; model zaten yüklüyse (testlerin sahte gömmesi) hiçbir şey yapmaz.
"""
from __future__ import annotations

import logging

from src import memory


class _Kayitci:
    def __init__(self):
        self.sorgular = []

    def embed_query(self, metin):
        self.sorgular.append(metin)
        return [0.0]


def test_isit_vektor_db_ve_ilk_gommeyi_yukler(monkeypatch):
    kayitci, cagrilar = _Kayitci(), []
    monkeypatch.setattr(memory, "_embeddings", None)
    monkeypatch.setattr(memory, "_get_vector_db", lambda: cagrilar.append("db"))
    monkeypatch.setattr(memory, "_get_embeddings", lambda: kayitci)
    memory.isit()
    assert cagrilar == ["db"] and kayitci.sorgular == ["isitma"]


def test_isit_model_yukluyse_hicbir_sey_yapmaz(monkeypatch):
    monkeypatch.setattr(memory, "_get_vector_db", lambda: (_ for _ in ()).throw(AssertionError("yüklenmemeli")))
    memory.isit()  # conftest sahte gömmeyi önceden koydu


def test_isit_hatasi_uygulamayi_dusurmez_loglanir(monkeypatch, caplog):
    def _patla():
        raise RuntimeError("model indirilemedi")

    monkeypatch.setattr(memory, "_embeddings", None)
    monkeypatch.setattr(memory, "_get_vector_db", _patla)
    with caplog.at_level(logging.INFO):
        memory.isit()
    assert "memory_warmup" in caplog.text


def test_lifespan_isitmayi_baslatir(monkeypatch):
    from fastapi.testclient import TestClient

    from api import app

    import threading

    cagrildi, model = [], threading.Event()
    monkeypatch.setattr(memory, "isit_ucuz", lambda: cagrildi.append("ucuz"))
    monkeypatch.setattr(memory, "isit_model", lambda: (cagrildi.append("model"), model.set()))
    with TestClient(app, base_url="https://testserver"):  # yalitim-istisnasi: isit_*, lifespan açılmadan ÖNCE yamalanmalı (client fixture'ı gövdeden önce açılır); istek atılmaz
        assert model.wait(2)
    assert cagrildi == ["ucuz", "model"]
