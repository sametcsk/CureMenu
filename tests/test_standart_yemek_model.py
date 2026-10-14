"""Standart yemek veri modeli ve fail-closed doğrulayıcı (Görev 24b)."""
from __future__ import annotations

import copy
import json

import pytest

from src.standart_yemek import StandartYemekHatasi, dogrula, yemegi_dogrula, yukle


def _yemek(**ek):
    y = {
        "id": "ornek", "ad": "Örnek", "es_adlar": ["örnek yemek"], "porsiyon_tanimi": "1 adet", "porsiyon_gram": 100,
        "pismis_toplam_gram": 400, "malzemeler": [{"ham_ad": "pirinç", "gram": 100, "not": "çiğ"}, {"ham_ad": "tuz", "gram": 2}],
        "pisirme_notu": "pişmiş ağırlık; su eklendi", "kaynak": "taslak — standart ev tarifi; diyetisyen onayı bekliyor",
        "cozulemeyen_malzemeler": [], "durum": "taslak", "onaylayan": None, "onay_tarihi": None,
    }
    y.update(ek)
    return y


def test_gecerli_yemek_ve_dosya_yuklenir(tmp_path):
    yemegi_dogrula(_yemek())
    dosya = tmp_path / "s.json"
    dosya.write_text(json.dumps({"yemekler": [_yemek(), _yemek(id="diger")]}), encoding="utf-8")
    assert [y["id"] for y in yukle(dosya)] == ["ornek", "diger"]


def test_pismis_toplam_yoksa_gecerli_ama_null():
    assert yemegi_dogrula(_yemek(pismis_toplam_gram=None))["pismis_toplam_gram"] is None  # porsiyon hesabı YOK (bilinmiyor)


@pytest.mark.parametrize("degisim", [
    {"ad": ""}, {"porsiyon_tanimi": None}, {"pisirme_notu": " "}, {"kaynak": ""}, {"id": "Büyük Harf"}, {"es_adlar": "tek metin"},
    {"porsiyon_gram": 0}, {"porsiyon_gram": -5}, {"pismis_toplam_gram": -1}, {"pismis_toplam_gram": 50},  # porsiyon > toplam
    {"malzemeler": []}, {"malzemeler": [{"ham_ad": "", "gram": 10}]}, {"malzemeler": [{"ham_ad": "tuz", "gram": -2}]},
    {"malzemeler": [{"ham_ad": "tuz", "gram": 0}]}, {"malzemeler": [{"gram": 5}]}, {"malzemeler": [{"ham_ad": "tuz", "gram": "5"}]},
    {"cozulemeyen_malzemeler": None}, {"durum": "belki"}, {"durum": None},
    {"durum": "onayli"}, {"durum": "onayli", "onaylayan": "Dyt. A"}, {"durum": "onayli", "onaylayan": "Dyt. A", "onay_tarihi": "dün"},
    {"durum": "taslak", "onaylayan": "Dyt. A"}, {"durum": "reddedildi", "onay_tarihi": "2026-10-08"},
])
def test_gecersiz_yemek_fail_closed(degisim):
    with pytest.raises(StandartYemekHatasi):
        yemegi_dogrula(_yemek(**degisim))


def test_onayli_yemek_onaylayan_ve_tarihle_gecerli():
    y = yemegi_dogrula(_yemek(durum="onayli", onaylayan="Dyt. A", onay_tarihi="2026-10-08"))
    assert y["durum"] == "onayli"


def test_yinelenen_id_ve_eksik_liste_reddedilir():
    with pytest.raises(StandartYemekHatasi):
        dogrula({"yemekler": [_yemek(), _yemek()]})
    with pytest.raises(StandartYemekHatasi):
        dogrula({"baska": []})


def test_bozuk_dosya_sessizce_bos_donmez(tmp_path):
    kotu = tmp_path / "k.json"
    kotu.write_text("{bozuk", encoding="utf-8")
    with pytest.raises(StandartYemekHatasi):
        yukle(kotu)
    with pytest.raises(StandartYemekHatasi):
        yukle(tmp_path / "yok.json")
    gecersiz = copy.deepcopy(_yemek(durum="x"))
    (tmp_path / "g.json").write_text(json.dumps({"yemekler": [gecersiz]}), encoding="utf-8")
    with pytest.raises(StandartYemekHatasi):
        yukle(tmp_path / "g.json")


def test_gercek_veri_dosyasi_gecerli():
    from src.standart_yemek import VERI_YOLU

    assert isinstance(yukle(VERI_YOLU), list)
