"""Görev 62 K3 — menüde seviye ve gerekçe aynı kaynaktan (gevşemesiz adım).

Kök neden (teşhis `.tmp/teshis62/menu_kaynak.py`): `menu_agent.py` seviye = en kötü(model, müfettiş, deterministik), ama
gerekçe çoğu dalda sınıflandırıcının serbest metni kalıyordu. LLM seviyeyi deterministik katmanın üstüne çıkardığında
kural dayanağı olmayan klinik cümle ("Greyfurt bazı ilaçlarla etkileşime girebilir") kullanıcıya gidiyor; `kaynak`
uzlaşmada "model" yazıyordu. Mekanizma: gerekçe deterministik seviyeden sabit metinlerle kurulur; LLM daha temkinli
sınıfladıysa sabit `MENU_GEREKCE_MODEL` eklenir, SEVİYE DÜŞMEZ; `kaynak` seviyeyi belirleyen katmandır.
"""
from types import SimpleNamespace

import pytest

from src.messages import MENU_GEREKCE_DIKKAT, MENU_GEREKCE_MODEL
from src.models import MufettisIndirmesi, MufettisKarari
from tests.test_menu_agent_security import _analiz, _yemek

WARFARIN = SimpleNamespace(diseases=(), allergies=(), medications=("warfarin",))
LLM_KLINIK = "Greyfurt bazı ilaçlarla etkileşime girebileceği için dikkatli tüketilmelidir."


@pytest.mark.parametrize("model_sinif", ["kacin", "dikkatli"])
def test_model_yukseltirse_seviye_kalir_gerekce_sabit(model_sinif):
    sonuc, _ = _analiz(WARFARIN, _yemek("Greyfurt suyu", ["greyfurt"], sinif=model_sinif, gerekce=LLM_KLINIK))
    y = sonuc.yemekler[0]
    assert y.sinif == model_sinif  # seviye düşmez
    assert "etkileşim" not in y.gerekce and MENU_GEREKCE_MODEL in y.gerekce
    assert y.kaynak == "model"


def test_mufettis_yukseltirse_kaynak_mufettis_gerekce_sabit():
    karar = MufettisKarari(indirmeler=[MufettisIndirmesi(sira=0, sinif="dikkatli")])
    sonuc, _ = _analiz(WARFARIN, _yemek("Mercimek çorbası", ["mercimek", "soğan"], gerekce="Kısıtlı madde yok."), karar=karar)
    y = sonuc.yemekler[0]
    assert (y.sinif, y.kaynak) == ("dikkatli", "mufettis")
    assert "Kısıtlı madde yok" not in y.gerekce and MENU_GEREKCE_MODEL in y.gerekce


def test_deterministik_dikkat_model_ayni_seviyede_gerekce_kuraldan():
    # Ispanak + warfarin: deterministik Dikkat; model de "dikkatli" der → gerekçe kuraldan, kaynak deterministik.
    sonuc, _ = _analiz(WARFARIN, _yemek("Ispanaklı börek", ["ıspanak", "yufka"], sinif="dikkatli", gerekce=LLM_KLINIK))
    y = sonuc.yemekler[0]
    assert (y.sinif, y.kaynak) == ("dikkatli", "deterministik")
    assert MENU_GEREKCE_DIKKAT in y.gerekce and "etkileşim" not in y.gerekce
