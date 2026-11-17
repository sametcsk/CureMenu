"""Görev 74 A1 madde 4: kullanıcı bir besini açıkça sorduğunda kart HER ZAMAN gösterilir ("Kayıtlı kısıt bulunmadı" olsa bile).
Öneri yolunda gizleme ayrıdır: öneri/alternatif isteğinde "kısıt yok" kartı gösterilmez."""
import pytest

from src import chat_guvenlik as cg
from src.config import settings
from src.models import AileUyesi, Cinsiyet, KullaniciProfili
from src.profile_context import resolve_profile_snapshot_from_profile
from src.quality.besin_karari import KISIT_YOK
import src.llm as llm


@pytest.fixture(autouse=True)
def _ortam(monkeypatch):
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", True)
    yield
    llm._ISTEK_SON_TARIHI.set(None)


def _tg(mesaj):
    uye = AileUyesi(id="own", ad="Deneme", yas=40, cinsiyet=Cinsiyet.ERKEK, hastaliklar=["Hipertansiyon"])
    snap = resolve_profile_snapshot_from_profile("acct74", KullaniciProfili(ana_kullanici=uye), "kendim")
    return cg.tur_baslat(snap, mesaj, list(snap.medications))


@pytest.mark.parametrize("mesaj", ["Soğan yiyebilir miyim?", "soğan yesem olur mu", "Soğan olur mu?", "soğan yemek uygun mu"])
def test_acik_soruda_kisit_yok_karti_gosterilir(mesaj):
    kartlar = {k.yemek.casefold(): k.karar for k in _tg(mesaj).kartlar}
    assert kartlar.get("soğan") == KISIT_YOK, kartlar


@pytest.mark.parametrize("mesaj", ["Soğanlı bir akşam yemeği öner", "soğan yerine ne yiyebilirim", "akşam ne yesem soğan var"])
def test_oneri_yolunda_kisit_yok_karti_gizli_kalir(mesaj):
    assert KISIT_YOK not in [k.karar for k in _tg(mesaj).kartlar]
