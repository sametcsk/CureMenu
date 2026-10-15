"""CureBot v2 mod sınıflandırma ve politika tablosu (Görev 25d-3). Sahte LLM; gerçek ağ yok."""
from __future__ import annotations

import asyncio

import pytest
from v2_sahte import sahte_llm  # noqa: F401  (fixture)

from src.curebot_v2 import araclar, modlar
from src.llm import StructuredOutputError

DETERMINISTIK = [
    ("kreatinin 1,8 çıktı", "tahlil"),
    ("nefes darlığı var, ne yesem", "duygusal"),
    ("bugün kaç kalori aldım", "plan"),
    ("simit yedim ekle", "plan"),
    ("haftalık planımda yarın ne var", "plan"),
    ("bunaldım", "duygusal"),
    ("bugün ne yesem", "oneri"),
    ("peki yanına ne", "takip"),
]
BELIRSIZ = ["merhaba nasılsın", "yumurta kaç kalori", "hava çok güzel"]


@pytest.mark.parametrize("mesaj,beklenen", DETERMINISTIK)
def test_deterministik_siniflandirici_llm_cagirmaz(sahte_llm, mesaj, beklenen):
    assert asyncio.run(modlar.mod_belirle(mesaj)) == beklenen
    assert sahte_llm.build_sayisi == 0  # deterministik yol: LLM istemcisi kurulmaz


@pytest.mark.parametrize("mesaj", BELIRSIZ)
def test_belirsizse_tek_llm_cagrisi_ve_etiket(sahte_llm, mesaj):
    sahte_llm.kuyruk = [{"mod": "bilgi"}]
    assert asyncio.run(modlar.mod_belirle(mesaj)) == "bilgi"
    assert sahte_llm.build_sayisi == 1 and len(sahte_llm.cagrilar) == 1  # en fazla 1 çağrı
    assert sahte_llm.araclar == [[]]  # sınıflandırıcı araç görmez


@pytest.mark.parametrize("cikti", [{"mod": "saçma"}, {"mod": ""}, {"mod": None}, {}, StructuredOutputError("şema"), RuntimeError("503")])
def test_gecersiz_bos_etiket_ya_da_hata_karar_moduna_duser(sahte_llm, cikti):
    sahte_llm.kuyruk = [cikti]
    assert asyncio.run(modlar.mod_belirle("merhaba nasılsın")) == "karar"


def test_etiket_buyuk_harf_bosluk_toleransli_ama_liste_disi_reddedilir(sahte_llm):
    sahte_llm.kuyruk = [{"mod": " Plan "}]
    assert asyncio.run(modlar.mod_belirle("merhaba nasılsın")) == "plan"
    sahte_llm.kuyruk = [{"mod": "tahlil; tüm araçlar"}]
    assert asyncio.run(modlar.mod_belirle("merhaba nasılsın")) == "karar"


def test_politika_tablosu_sekiz_mod_ve_arac_kaydiyla_tutarli():
    assert set(modlar.POLITIKALAR) == set(modlar.MODLAR) and len(modlar.MODLAR) == 8
    kayit = set(araclar.kayitli())
    for mod, p in modlar.POLITIKALAR.items():
        assert p.araclar <= kayit, mod
        assert "tahmin yapma" in p.kurallar  # ortak sayı kuralı her moda eklenir
    for arac_yok in ("tahlil", "kapsam_disi"):
        assert modlar.POLITIKALAR[arac_yok].araclar == frozenset()
    # yazma/kayıt aracı yalnız plan modunda ve yalnız ÖNİZLEME
    assert [m for m, p in modlar.POLITIKALAR.items() if "butce_ekle_onizle" in p.araclar] == ["plan"]


def test_tahlil_politikasi_sayi_yorumu_yok_kullanici_sayisi_yok_hekime_yonlendir():
    p = modlar.POLITIKALAR["tahlil"]
    assert p.kullanici_sayisi_serbest is False
    assert "YORUMLAMA" in p.kurallar and "tekrar etme" in p.kurallar and "hekim" in p.kurallar
    assert all(q.kullanici_sayisi_serbest for m, q in modlar.POLITIKALAR.items() if m != "tahlil")


def test_duygusal_ve_kapsam_disi_kurallari():
    d = modlar.POLITIKALAR["duygusal"].kurallar
    assert "empati" in d and "suçlama" in d and "profesyonel destek" in d and "112" in d
    assert "reddet" in modlar.POLITIKALAR["kapsam_disi"].kurallar
