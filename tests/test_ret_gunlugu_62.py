"""Görev 62 — çıkış denetimi ret günlüğü (kurucu onaylı biçim, `bilinmeyen_besin` birleştirmeli).

Kök neden: duman testinde fail-closed "Günlükte hangi denetimin reddettiği yazmıyor" (smoke_61.md); teşhis için
cikis_celiskisi sarmalanmak zorunda kalındı. Mekanizma: ret sınıflandırması tek yerde (`_ayristirma_celiskisi` →
(ad, sınıf)), `cikis_celiskisi(yol=...)` yalnız sınıf SAYILARINI yazar (zero-PHI: besin adı/metin yok).
"""
from __future__ import annotations

import logging

from src import chat_guvenlik as cg
from src import sohbet_ayristirici as sa
from tests.sahte_ayristirici import oge
from tests.test_sohbet_uygunluk_50b import _snap


def _tg(**profil):
    return cg.tur_baslat(_snap(**profil), "kahvaltıda ne yesem", [])


def test_niteleyicili_besin_bilinmeyen_besin_olarak_sayilir_ad_yazilmaz(caplog):
    tg = _tg(alerjiler=["fındık"])
    taslak = "Kahvaltıda taze elma deneyebilirsin."
    tg.taslak_ayristirma[taslak] = sa.Ayristirma(niyet="diger", besinler=[oge("elma", ("taze",), "oneriliyor")])
    with caplog.at_level(logging.INFO, logger="src.chat_guvenlik"):
        assert cg.cikis_celiskisi(tg, taslak, yol="natural_fast_path")
        cg.cikis_celiskisi(tg, "", yol="natural_fast_path")
    satirlar = [r.getMessage() for r in caplog.records if "event=chat_cikis_red" in r.getMessage()]
    assert satirlar[0].startswith("event=chat_cikis_red yol=natural_fast_path deneme=0 sonuc=red bilinmeyen_besin=1 ")
    assert satirlar[1].startswith("event=chat_cikis_red yol=natural_fast_path deneme=1 sonuc=red ")
    assert "bos_taslak=1" in satirlar[1]
    assert not any(s in "".join(satirlar).casefold() for s in ("elma", "fındık", "findik", "kahvalt"))


def test_ayristirilamayan_taslak_ve_motor_riski_sayilir(caplog):
    tg = _tg(alerjiler=["fındık"])
    with caplog.at_level(logging.INFO, logger="src.chat_guvenlik"):
        cg.cikis_celiskisi(tg, "Bir şey ye.", yol="cikis_denetimi", motor_riski=True)
    satir = next(r.getMessage() for r in caplog.records if "event=chat_cikis_red" in r.getMessage())
    assert "ayristirilamadi=1" in satir and "motor_riski=1" in satir and "sonuc=red" in satir


def test_yol_verilmezse_gunluk_yok_davranis_ayni(caplog):
    tg = _tg(alerjiler=["fındık"])
    with caplog.at_level(logging.INFO, logger="src.chat_guvenlik"):
        assert cg.cikis_celiskisi(tg, "Bir şey ye.") == [cg._AYRISTIRILAMADI_GEREKCESI]
    assert "event=chat_cikis_red" not in caplog.text
