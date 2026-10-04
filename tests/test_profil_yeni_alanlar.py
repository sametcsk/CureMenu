"""Görev 19: profilin yeni isteğe bağlı alanları (takviye, intolerans, su, öğün düzeni, yemek hazırlama).

Profil `profiles.profil_data` JSON'unda durur; ayrı kolon/Alembic göçü yoktur. Eski kayıtlar yeni
alanlar boş olarak yüklenir ve yeniden yazıldığında aynı kalır.
"""
import json

import pytest
from pydantic import ValidationError

from src.models import AileUyesi, AileUyesiEkleRequest, KullaniciProfili


ESKI_PROFIL_JSON = json.dumps({
    "ana_kullanici": {
        "id": "abc12345", "ad": "Test", "yas": 40, "cinsiyet": "erkek", "boy": 175, "kilo": 80,
        "alerjiler": ["fındık"], "ilaclar": ["warfarin"], "aktivite_duzeyi": "asiri_aktif",
        "aktivite_surumu": 2, "notlar": "eski not",
    },
    "aile_uyeleri": [],
})


def test_eski_profil_yeni_alanlar_bos_yuklenir_ve_degismez():
    profil = KullaniciProfili.model_validate_json(ESKI_PROFIL_JSON)
    uye = profil.ana_kullanici
    assert uye.takviyeler is None and uye.intoleranslar is None
    assert uye.su_tuketimi is None and uye.ogun_duzeni is None and uye.yemek_hazirlama is None
    assert uye.alerjiler == ["fındık"] and uye.ilaclar == ["warfarin"]
    assert uye.aktivite_duzeyi.value == "asiri_aktif" and uye.notlar == "eski not"
    yeniden = KullaniciProfili.model_validate_json(profil.model_dump_json())
    assert yeniden.ana_kullanici.alerjiler == ["fındık"]


def test_yeni_alanlar_gecerli_degerleri_kabul_eder():
    uye = AileUyesi(
        ad="Test", yas=30, cinsiyet="kadın", takviyeler=[" balık yağı ", "", "balık yağı"],
        intoleranslar=["laktoz"], su_tuketimi="1_2l", ogun_duzeni="degisken", yemek_hazirlama="kismen",
    )
    assert uye.takviyeler == ["balık yağı"]
    assert uye.intoleranslar == ["laktoz"]


@pytest.mark.parametrize(
    "alan,deger",
    [("su_tuketimi", "10l"), ("ogun_duzeni", "5_ogun"), ("yemek_hazirlama", "belki"), ("takviyeler", ["x" * 61])],
)
def test_enum_disi_deger_reddedilir(alan, deger):
    with pytest.raises(ValidationError):
        AileUyesiEkleRequest(ad="Ayse", yas=30, cinsiyet="kadın", **{alan: deger})
