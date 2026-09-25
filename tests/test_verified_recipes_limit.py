"""`dogrulanmis_tarifleri_getir` varsayılan LIMIT 100 tavanı ürün yolunu sessizce kesiyordu.

`suz_tarifleri` limiti hiç geçersiz kılmadığı için, aktif tariflerin `ad ASC`
sırasındaki ilk 100'ü dışında kalanlar kısıt katmanına hiç ulaşmıyordu: alerjisi
olan bir kullanıcı için ilk 100 tarifin tamamı elense bile 101. ve sonrası
değerlendirilmiyor, kullanıcı boş liste görüyordu.

Varsayılan 100 diğer çağıranlar için korunur; `limit=None` LIMIT cümlesini hiç
kurmaz ve ürün yolu bunu geçer.
"""

import json
import sqlite3

import pytest

from src.database import dogrulanmis_tarifleri_getir
from src.models import AileUyesi, Cinsiyet, KullaniciProfili
from src.profile_context import resolve_profile_snapshot_from_profile
from src.verified_recipes import suz_tarifleri

TOPLAM = 105
GLUTENLI_SINIR = 100  # 001..100 glutenli, 101..105 glutensiz


def _snapshot(*, hastaliklar=(), alerjiler=()):
    owner = AileUyesi(id="own", ad="Sahip", yas=40, cinsiyet=Cinsiyet.ERKEK,
                      hastaliklar=list(hastaliklar), alerjiler=list(alerjiler))
    return resolve_profile_snapshot_from_profile("acct", KullaniciProfili(ana_kullanici=owner), "kendim")


@pytest.fixture()
def yuz_bes_tarif(test_db_path):
    """Alfabetik sırası garanti 105 aktif tarif; ilk 100'ü çölyakta elenir."""
    import src.database as db

    db._ensure_db()
    conn = sqlite3.connect(test_db_path)
    for sira in range(1, TOPLAM + 1):
        malzeme = "buğday unu" if sira <= GLUTENLI_SINIR else "pirinç unu"
        conn.execute(
            "INSERT INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, onaylayan_uzman, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                f"r-{sira:03d}",
                f"Tarif {sira:03d}",
                "kahvaltı",
                json.dumps([{"ham_ad": malzeme, "ad": malzeme}], ensure_ascii=False),
                "dyt-test",
                "2026-09-25T00:00:00Z",
            ),
        )
    conn.commit()
    conn.close()
    return test_db_path


def test_varsayilan_limit_yuz_de_kalir(yuz_bes_tarif):
    """Diğer çağıranların davranışı değişmemeli: argümansız çağrı hâlâ 100 döndürür."""
    assert len(dogrulanmis_tarifleri_getir()) == 100


def test_limit_none_tum_aktif_tarifleri_dondurur(yuz_bes_tarif):
    """limit=None LIMIT cümlesini hiç kurmaz."""
    tarifler = dogrulanmis_tarifleri_getir(None, limit=None)

    assert len(tarifler) == TOPLAM
    assert tarifler[-1]["ad"] == f"Tarif {TOPLAM:03d}"


def test_yuz_birinci_ve_sonrasi_suz_tarifleri_nden_erisilebilir(yuz_bes_tarif):
    """Ürün yolu kilidi: ilk 100 elenince 101..105 kullanıcıya ulaşır."""
    adlar = [tarif["ad"] for tarif in suz_tarifleri(_snapshot(hastaliklar=["çölyak"]))]

    assert adlar == [f"Tarif {sira:03d}" for sira in range(101, TOPLAM + 1)]


def test_limit_tavani_kalkinca_da_kisit_katmani_eler(yuz_bes_tarif):
    """Tavanın kalkması elemeyi gevşetmez: glutenli tariflerin hiçbiri listeye girmez."""
    adlar = {tarif["ad"] for tarif in suz_tarifleri(_snapshot(hastaliklar=["çölyak"]), limit=200)}

    assert not any(adlar & {f"Tarif {sira:03d}" for sira in range(1, GLUTENLI_SINIR + 1)})
    assert len(adlar) == TOPLAM - GLUTENLI_SINIR
