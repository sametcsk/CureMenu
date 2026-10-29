"""Görev 38-1: çözümlenemeyen ALERJİ öğesi hiçbir yolda "Kayıtlı kısıt bulunmadı" (gevşeme) vermez."""
import pytest
from test_api import login_with_profile

from src.quality.besin_karari import EMIN_DEGIL, KISIT_YOK, karar_kartlari
from src.quality.food_constraints import resolve_food_constraints


def _karar(profil: dict, ad: str = "elma") -> str:
    fc = resolve_food_constraints(profil)
    return karar_kartlari(fc, [], list(profil.get("hastaliklar") or []), [ad])[0].karar


@pytest.mark.parametrize("alerji", ["ağaç yemişi", "kabuklu yemiş", "fıstk"])
def test_cozumsuz_alerji_karari_emin_degilim(alerji):
    assert _karar({"alerjiler": [alerji]}) == EMIN_DEGIL


def test_ayni_metin_hastalik_alaninda_da_yazilsa_alerji_dusmez():
    """Eski hata: `unresolved - hastaliklar` alerji kökenli öğeyi de siliyor, kart "Kayıtlı kısıt bulunmadı" veriyordu."""
    assert _karar({"alerjiler": ["ağaç yemişi"], "hastaliklar": ["ağaç yemişi"]}) == EMIN_DEGIL


def test_yalniz_hastalik_cozumsuzse_kisit_degildir():
    """Değişmez 1: çözümsüz hastalık metni yasaklı besin ya da "Emin değilim" kaynağı olmaz (davranış değişmedi)."""
    assert _karar({"hastaliklar": ["xyz hastalığı"]}) == KISIT_YOK


def test_cozunen_alerji_etkilenmez():
    assert _karar({"alerjiler": ["kuruyemiş"]}, "elma") == KISIT_YOK
    assert _karar({"alerjiler": ["kuruyemiş"]}, "ceviz") != KISIT_YOK


def test_alerji_kokenli_alt_kume():
    fc = resolve_food_constraints({"alerjiler": ["ağaç yemişi"], "hastaliklar": ["xyz hastalığı"]})
    assert fc.unresolved_allergy_items == ("ağaç yemişi",)
    assert set(fc.unresolved_profile_items) == {"ağaç yemişi", "xyz hastalığı"}


@pytest.fixture(autouse=True)
def _llm_yok(monkeypatch):
    async def _akis_yok(*_a, **_k):
        raise RuntimeError("model yok")
        yield

    monkeypatch.setattr("src.routers.chat.langgraph_app.astream", _akis_yok)
    monkeypatch.setattr("src.routers.chat.generate_curebot_natural_answer",
                        lambda *_a, **_k: (_ for _ in ()).throw(TimeoutError("x")))


def _chat(client, mesaj):
    return client.post("/api/chat", json={"mesaj": mesaj, "kimin_icin": "kendim"}).text


def test_ilk_turda_tek_gorunur_uyari(client):
    login_with_profile(client, "5557770031", "Cozumsuz Alerji", alerjiler=["ağaç yemişi"])
    ilk = _chat(client, "Bu akşam ne yiyebilirim?")
    assert "'ağaç yemişi' tanınmadı" in ilk and "kontrol edilemiyor" in ilk
    ikinci = _chat(client, "Kahvaltıda ne yiyebilirim?")
    assert "tanınmadı" not in ikinci


def test_taninan_alerjide_uyari_yok(client):
    login_with_profile(client, "5557770032", "Taninan Alerji", alerjiler=["kuruyemiş"])
    assert "tanınmadı" not in _chat(client, "Bu akşam ne yiyebilirim?")


def test_hazir_cevap_cozumsuz_alerji_icin_eleme_iddiasi_kurmaz(client):
    login_with_profile(client, "5557770033", "Tatli Cozumsuz", alerjiler=["ağaç yemişi"])
    metin = _chat(client, "Canım tatlı çekti")
    assert "özellikle dışarıda bıraktık" not in metin
