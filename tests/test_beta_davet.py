"""Kapalı beta davet denetimi (Görev 28-2): BETA_DAVETLI_EPOSTALAR."""
import pytest

from src.config import settings


def _kayit(client, email, telefon=None):
    govde = {"kullanici_adi": "Deneme Kullanici", "sifre": "deneme123"}
    if email:
        govde["email"] = email
    if telefon:
        govde["telefon"] = telefon
    return client.post("/api/register", json=govde)


def test_liste_bos_kayit_acik(client, monkeypatch):
    monkeypatch.setattr(settings, "BETA_DAVETLI_EPOSTALAR", "")
    assert _kayit(client, "acik@example.com").status_code == 200


def test_listedeki_eposta_kayit_olur(client, monkeypatch):
    monkeypatch.setattr(settings, "BETA_DAVETLI_EPOSTALAR", "davetli@example.com, baska@example.com")
    assert _kayit(client, "davetli@example.com").status_code == 200


def test_listede_olmayan_eposta_403(client, monkeypatch):
    monkeypatch.setattr(settings, "BETA_DAVETLI_EPOSTALAR", "davetli@example.com")
    r = _kayit(client, "yabanci@example.com")
    assert r.status_code == 403
    assert "davetli" in r.json()["detail"].lower()
    assert "davetli@example.com" not in r.text  # liste sızdırılmaz


def test_buyuk_harf_ve_bosluk_normalize(client, monkeypatch):
    monkeypatch.setattr(settings, "BETA_DAVETLI_EPOSTALAR", "  Davetli@Example.COM ,x@example.com")
    assert _kayit(client, "DAVETLI@example.com").status_code == 200


def test_listeli_modda_yalniz_telefon_403(client, monkeypatch):
    monkeypatch.setattr(settings, "BETA_DAVETLI_EPOSTALAR", "davetli@example.com")
    assert _kayit(client, None, telefon="05321234567").status_code == 403


def test_listede_olmayan_kayitli_hesabi_belli_etmez(client, monkeypatch):
    monkeypatch.setattr(settings, "BETA_DAVETLI_EPOSTALAR", "")
    assert _kayit(client, "var@example.com").status_code == 200
    monkeypatch.setattr(settings, "BETA_DAVETLI_EPOSTALAR", "baska@example.com")
    assert _kayit(client, "var@example.com").status_code == 403  # 409 değil
