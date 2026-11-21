"""Görev 84 A1-1: örtük 1. tekil mesajdaki "seçili + kendim" birleşimi YALNIZ O TUR için geçerlidir; sonraki tura yapışmaz.

Kök neden: birleşim `multi:kendim+<seçili>` hedefi olarak günlüğe yazılıyordu (`snapshot.history_metadata()` →
`target_id`); sonraki turda `onceki_curebot_hedefi` bunu döndürüyor ve "kişi göndermesi yok" yolu (`continuity`)
birleşimi aynen sürdürüyordu. G1 (seçili kişiyi düşürme) korunur: birleşim o tur aynen kurulur.
Test verisi uydurmadır; gerçek sağlık verisi yok.
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock

import pytest

from src.models import AileUyesi, KullaniciProfili
from src.profile_context import _devamli, onceki_curebot_hedefi, resolve_profile_snapshot_from_profile
from src.sohbet_ayristirici import Ayristirma
from src.target_resolution import AYRISTIRILMADI, resolve_target_from_message

ZEYNEP = "zeynep01"


def _profil():
    return KullaniciProfili(
        ana_kullanici=AileUyesi(id="ana00001", ad="Ayse", yas=40, cinsiyet="kadın"),
        aile_uyeleri=[AileUyesi(id=ZEYNEP, ad="Zeynep", yas=9, yakinlik="çocuk", cinsiyet="kadın")],
    )


def _log(snapshot):
    """Günlük satırı: gerçek yazım yolunun (snapshot.history_metadata) ürettiği metadata."""
    return {"sayfa": "CureBot", "metadata": json.dumps(snapshot.history_metadata(), ensure_ascii=False)}


def _ayr(konusan):
    return Ayristirma(niyet="oneri", besinler=[], konusan=konusan, grup="yok", kisiler=[])


def _tur(profil, mesaj, onceki=None, ipucu=ZEYNEP, konusan=None):
    """`konusan="dahil"`: ayrıştırıcı "yiyebilir miyim" gibi 1. tekil soruda konuşanı işaretler (motor tek başına
    iki kelimelik çekimi tanımaz); None: ayrıştırıcı devrede değil (yalnız deterministik motor)."""
    cozum = resolve_target_from_message(profil, mesaj, ipucu, onceki, ayristirma=_ayr(konusan) if konusan else AYRISTIRILMADI)
    snap = _devamli(resolve_profile_snapshot_from_profile("hesap-a11", profil, cozum.target), cozum)  # üretimdeki sıra
    return cozum, snap


def test_g1_korunur_ilk_tur_birlesim_kurulur():
    cozum, _ = _tur(_profil(), "Menemen yiyebilir miyim?", onceki=None, konusan="dahil")
    assert set(cozum.member_ids) == {"kendim", ZEYNEP} and cozum.not_turu == "en_siki"


def test_ikinci_tur_yalniz_secili_kisi_birlesim_yapismaz():
    profil = _profil()
    _, snap1 = _tur(profil, "Menemen yiyebilir miyim?", konusan="dahil")
    onceki = onceki_curebot_hedefi([_log(snap1)])
    cozum2, snap2 = _tur(profil, "peki ya sucuk?", onceki=onceki)
    assert cozum2.scope == "single" and cozum2.target == ZEYNEP, (onceki, cozum2)
    assert snap2.target_scope == "member" and snap2.target_id == ZEYNEP and "target_devam" not in snap2.history_metadata()


def test_birlesim_her_ortuk_turda_yeniden_kurulur():
    profil = _profil()
    _, snap1 = _tur(profil, "Menemen yiyebilir miyim?", konusan="dahil")
    onceki = onceki_curebot_hedefi([_log(snap1)])
    cozum3, _ = _tur(profil, "Menemen yiyebilir miyim?", onceki=onceki, konusan="dahil")  # yine 1. tekil soru
    assert set(cozum3.member_ids) == {"kendim", ZEYNEP} and cozum3.not_turu == "en_siki"  # G1: her o tur yeniden


def test_acik_ben_mevcut_davranisi_degismez():
    """test_68 ile aynı: açık 'ben' seçili üye varken self + not (bu görevde değişmez)."""
    cozum, _ = _tur(_profil(), "ben menemen yiyebilir miyim?")
    assert cozum.scope == "self" and cozum.not_turu == "self_secili"


def test_acik_coklu_secim_yapisir_hedefi_kullanici_kurdu():
    profil = _profil()
    cozum, snap = _tur(profil, "Zeynep ve ben menemen yiyebilir miyiz?")
    assert cozum.scope == "multi" and not cozum.secili_kimlik
    onceki = onceki_curebot_hedefi([_log(snap)])
    cozum2, _ = _tur(profil, "peki ya sucuk?", onceki=onceki)
    assert cozum2.scope == "multi"  # kullanıcının AÇIKÇA kurduğu grup sürer


def test_devam_alani_yalniz_en_siki_turlarda_yazilir():
    profil = _profil()
    _, normal = _tur(profil, "Zeynep menemen yiyebilir mi?")
    assert "target_devam" not in normal.history_metadata()
    _, birlesim = _tur(profil, "Menemen yiyebilir miyim?", konusan="dahil")
    assert birlesim.history_metadata()["target_devam"] == ZEYNEP


# --- uçtan uca: gerçek uç nokta + gerçek günlük ------------------------------------------------

class _Dur(Exception):
    pass


def test_uctan_uca_ikinci_tur_secili_kisiyle_surer(client, monkeypatch):
    from tests.test_api import login_with_profile
    from src.db import etkilesim_logla

    telefon = "5558414001"
    login_with_profile(client, telefon, "Birlesim Test")
    r = client.post("/api/family/add", json={"ad": "Zeynep", "yas": 9, "cinsiyet": "kadın", "yakinlik": "çocuk",
                                             "aile_beyan_surumu": "aile-beyan-v1"})
    assert r.status_code == 200, r.text
    uye_id = r.json()["uye_id"]
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", AsyncMock(side_effect=[
        Ayristirma(niyet="oneri", konusan="dahil"), Ayristirma(niyet="oneri")]))
    gorulen: list = []

    def sahte(snapshot, mesaj, ilaclar, mesaj_ayristirma=None):
        gorulen.append(snapshot)
        raise _Dur

    monkeypatch.setattr("src.routers.chat.tur_baslat", sahte)

    def _k(mesaj):
        return client.post("/api/chat", json={"mesaj": mesaj, "kimin_icin": uye_id, "conversation_id": "birlesim-a11"})

    with pytest.raises(_Dur):
        _k("Menemen yiyebilir miyim?")
    assert gorulen[0].target_scope == "multi"  # G1: o tur birleşim
    # Tur 1 günlüğü: uç noktanın gerçekte yazacağı metadata (snapshot.history_metadata + konuşma kimliği)
    etkilesim_logla(telefon, "Zeynep", "CureBot", "Menemen yiyebilir miyim?", "cevap",
                    json.dumps({**gorulen[0].history_metadata(), "conversation_id": "birlesim-a11"}))
    with pytest.raises(_Dur):
        _k("peki ya sucuk?")
    assert gorulen[1].target_scope == "member" and gorulen[1].target_key == uye_id, gorulen[1].target_key
