"""Görev 38-1: çözümlenemeyen ALERJİ öğesi hiçbir yolda "Kayıtlı kısıt bulunmadı" (gevşeme) vermez."""
import pytest
from test_api import login_with_profile

from src.quality.besin_karari import EMIN_DEGIL, KISIT_YOK, karar_kartlari
from src.quality.food_constraints import resolve_food_constraints


def _karar(profil: dict, ad: str = "elma") -> str:
    fc = resolve_food_constraints(profil)
    return karar_kartlari(fc, [], list(profil.get("hastaliklar") or []), [ad])[0].karar


@pytest.mark.parametrize("alerji", ["fıstk", "zeytinmsi", "kabuksuz tohum"])
def test_cozumsuz_alerji_karari_emin_degilim(alerji):
    assert _karar({"alerjiler": [alerji]}) == EMIN_DEGIL


def test_ayni_metin_hastalik_alaninda_da_yazilsa_alerji_dusmez():
    """Eski hata: `unresolved - hastaliklar` alerji kökenli öğeyi de siliyor, kart "Kayıtlı kısıt bulunmadı" veriyordu."""
    assert _karar({"alerjiler": ["zeytinmsi"], "hastaliklar": ["zeytinmsi"]}) == EMIN_DEGIL


def test_yalniz_hastalik_cozumsuzse_emin_degilim_ve_alan_yonlendirmesi():
    """Görev 67 (G5, kurucu kararı — Görev 38 kilidi değişti): çözümsüz hastalık metni "Kayıtlı kısıt bulunmadı"
    vermez, "Emin değilim" verir; plan/dolap/menü yoluyla aynı tek kaynak (`unresolved_profile_items`). Değişmez 1
    korunur: metin yasaklı besine (Kaçın) dönüşmez. Gerekçe `unresolved_profil_hatasi` + alanı düzeltme yönlendirmesi."""
    from src.messages import HASTALIK_ALANI_DUZELT, unresolved_profil_hatasi

    fc = resolve_food_constraints({"hastaliklar": ["xyz hastalığı"]})
    kart = karar_kartlari(fc, [], ["xyz hastalığı"], ["elma"])[0]
    assert kart.karar == EMIN_DEGIL
    assert unresolved_profil_hatasi(["xyz hastalığı"]) in kart.gerekce
    assert HASTALIK_ALANI_DUZELT in kart.gerekce
    assert not fc.hard_avoid_ingredients  # değişmez 1: hastalık metni yasaklı malzeme olmaz


def test_d003_hastalik_alanina_yazilan_alerji_kisit_yok_vermez():
    """Keşif 66 #74 (D-003): hastalık = "fıstık alerjisi" → sohbet kartı "kısıt yok" değil; plan yolu zaten engelliyor."""
    assert _karar({"hastaliklar": ["fıstık alerjisi"]}, "fıstık ezmesi") == EMIN_DEGIL


def test_cozunen_alerji_etkilenmez():
    assert _karar({"alerjiler": ["kuruyemiş"]}, "elma") == KISIT_YOK
    assert _karar({"alerjiler": ["kuruyemiş"]}, "ceviz") != KISIT_YOK


def test_alerji_kokenli_alt_kume():
    fc = resolve_food_constraints({"alerjiler": ["zeytinmsi"], "hastaliklar": ["xyz hastalığı"]})
    assert fc.unresolved_allergy_items == ("zeytinmsi",)
    assert set(fc.unresolved_profile_items) == {"zeytinmsi", "xyz hastalığı"}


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
    login_with_profile(client, "5557770031", "Cozumsuz Alerji", alerjiler=["zeytinmsi"])
    ilk = _chat(client, "Bu akşam ne yiyebilirim?")
    assert "'zeytinmsi' tanınmadı" in ilk and "kontrol edilemiyor" in ilk
    ikinci = _chat(client, "Kahvaltıda ne yiyebilirim?")
    assert "tanınmadı" not in ikinci


def test_taninan_alerjide_uyari_yok(client):
    login_with_profile(client, "5557770032", "Taninan Alerji", alerjiler=["kuruyemiş"])
    assert "tanınmadı" not in _chat(client, "Bu akşam ne yiyebilirim?")


def test_hazir_cevap_cozumsuz_alerji_icin_eleme_iddiasi_kurmaz(client):
    login_with_profile(client, "5557770033", "Tatli Cozumsuz", alerjiler=["zeytinmsi"])
    metin = _chat(client, "Canım tatlı çekti")
    assert "özellikle dışarıda bıraktık" not in metin
