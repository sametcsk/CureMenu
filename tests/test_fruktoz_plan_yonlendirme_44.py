"""Görev 44 (kurucu kararı 3): kalıtsal / türü seçilmemiş genel fruktozda otomatik plan/tarif ÜRETİLMEZ; besin kararı çalışır."""
import pytest

from src.messages import FRUKTOZ_PLAN_DIYETISYEN
from tests.test_api import login_with_profile

KAYIT_ALANLARI = {"ad": "Ali", "yas": 31, "cinsiyet": "erkek", "hastaliklar": [], "alerjiler": [], "ilaclar": []}


def _fruktozlu_giris(client, telefon, intolerans):
    login_with_profile(client, telefon, "Fruktoz Test")
    yanit = client.post("/api/profile/save", json={"kullanici_adi": "Fruktoz Test", **KAYIT_ALANLARI, "intoleranslar": [intolerans]})
    assert yanit.status_code == 200, yanit.text


def test_metin_kurucu_kararindan():
    assert FRUKTOZ_PLAN_DIYETISYEN == "Kalıtsal fruktoz intoleransında beslenme planını diyetisyeninle birlikte hazırlaman gerekir."


@pytest.mark.parametrize("intolerans", ["fruktoz_kalitsal", "fruktoz"])
@pytest.mark.parametrize("yol,govde", [
    ("/api/weekly-plan", {"kimin_icin": "kendim"}),
    ("/api/plan-action", {"kimin_icin": "kendim", "action_type": "recipe", "meal_text": "mercimek çorbası"}),
])
def test_plan_ve_tarif_uretimi_422_ve_yonlendirme(client, intolerans, yol, govde):
    _fruktozlu_giris(client, "5554447001", intolerans)
    yanit = client.post(yol, json=govde)
    assert yanit.status_code == 422
    assert FRUKTOZ_PLAN_DIYETISYEN in yanit.text


def test_dolap_taramasi_422_ve_yonlendirme(client):
    _fruktozlu_giris(client, "5554447002", "fruktoz_kalitsal")
    yanit = client.post("/api/fridge-scan", json={"kimin_icin": "kendim", "image_base64": "AAAA"})
    assert yanit.status_code == 422 and FRUKTOZ_PLAN_DIYETISYEN in yanit.text


def test_emilim_tipi_fruktoz_plani_engellemez():
    from src.quality.food_constraints import resolve_food_constraints

    assert not resolve_food_constraints({"intoleranslar": ["fruktoz_emilim"]}).liste_disi_belirsiz


def test_curebot_arac_engeli_ayni_metni_dondurur():
    from src.curebot_tools import _unresolved_engeli
    from src.quality.food_constraints import resolve_food_constraints
    import src.curebot_tools as modul

    modul_fc = resolve_food_constraints({"intoleranslar": ["fruktoz_kalitsal"]})
    orijinal = modul.resolve_food_constraints_from_snapshot
    modul.resolve_food_constraints_from_snapshot = lambda _snapshot: modul_fc
    try:
        assert _unresolved_engeli(object())[1] == FRUKTOZ_PLAN_DIYETISYEN
    finally:
        modul.resolve_food_constraints_from_snapshot = orijinal


def test_besin_karari_emin_degilimle_calismaya_devam_eder():
    from src.quality.besin_karari import EMIN_DEGIL, besin_karari
    from src.quality.food_constraints import resolve_food_constraints

    fc = resolve_food_constraints({"intoleranslar": ["fruktoz_kalitsal"]})
    assert besin_karari(fc, [], [], "sofra şekeri").karar == EMIN_DEGIL
    assert not fc.unresolved_profile_items


# --- Yol başına testler: sohbet grafiği, menü metni/görseli, alışveriş ---------------------------------
@pytest.mark.parametrize("intolerans", ["fruktoz_kalitsal", "fruktoz"])
def test_sohbet_grafigi_tarif_uretmez_ve_llme_gitmez(monkeypatch, intolerans):
    from src import nodes

    def llm_cagrildi(*a, **k):
        raise AssertionError("kalıtsal/genel fruktozda LLM'e gidilmemeli")

    monkeypatch.setattr(nodes, "invoke_with_model_fallback", llm_cagrildi, raising=False)
    sonuc = nodes.mutfak_sefi_node({
        "uzman_onerisi": "mercimek çorbası", "istek": "tarif ver",
        "resolved_profile_snapshot": {"intolerances": [intolerans]},
    })
    assert sonuc["tarif_metni"] == FRUKTOZ_PLAN_DIYETISYEN and sonuc["guvenli_mi"] is False


def _menu_sonucu(snapshot):
    from unittest.mock import patch

    from src.menu_agent import menu_yapisal_analiz
    from src.models import MenuAnalizi, MenuYemegi, MufettisKarari

    with patch("src.menu_agent.invoke_with_model_fallback") as mock_invoke:
        mock_invoke.side_effect = [
            MenuAnalizi(yemekler=[MenuYemegi(ad="Izgara tavuk", malzemeler=["tavuk", "pirinç"],
                                             malzeme_kaynagi="menude_yazan", sinif="uygun", gerekce="hafif.")]),
            MufettisKarari(),
        ]
        return menu_yapisal_analiz("Izgara tavuk: tavuk, pirinç", snapshot)


def _snapshot(intolerans):
    from types import SimpleNamespace

    return SimpleNamespace(diseases=(), allergies=(), medications=(), intolerances=(intolerans,), ages=(), goals=())


@pytest.mark.parametrize("intolerans", ["fruktoz_kalitsal", "fruktoz"])
def test_menu_analizi_listede_olmayan_yemek_teyit_emin_degilim(intolerans):
    from src.messages import INTOLERANS_LISTE_DISI

    yemek = _menu_sonucu(_snapshot(intolerans)).yemekler[0]
    assert yemek.sinif == "teyit" and "{" not in yemek.gerekce  # ham yer tutucu sızmaz
    assert INTOLERANS_LISTE_DISI.split("{etiket}")[1].strip() in yemek.gerekce


def test_menu_analizi_emilim_tipinde_uygun_kalir():
    assert _menu_sonucu(_snapshot("fruktoz_emilim")).yemekler[0].sinif == "uygun"


def test_menu_gorseli_ayni_analiz_fonksiyonunu_kullanir():
    import inspect

    from src.routers import tools

    kaynak = inspect.getsource(tools.scan_menu_image)
    assert "menu_yapisal_analiz" in kaynak  # görsel yolu metin yoluyla aynı deterministik analizden geçer


@pytest.mark.parametrize("intolerans", ["fruktoz_kalitsal", "fruktoz"])
def test_alisveris_listede_olmayan_urun_unknown(intolerans):
    from src.grocery.health import assess_item_health

    assert assess_item_health("pirinç", allergies=[], diseases=[], intolerances=[intolerans]).status == "unknown"
    assert assess_item_health("pirinç", allergies=[], diseases=[], intolerances=["fruktoz_emilim"]).status == "safe"


def test_uretim_yollari_ortak_kapiyi_kullanir():
    """Yeni bir üretim yolu eklenince unutulmasın: üretim dosyaları ortak `otomatik_uretim_engeli` kapısını çağırmalı."""
    from pathlib import Path

    kok = Path(__file__).resolve().parents[1] / "src"
    for dosya, en_az in (("routers/tools.py", 3), ("curebot_tools.py", 1), ("nodes.py", 1), ("routers/chat.py", 1)):
        assert (kok / dosya).read_text(encoding="utf-8").count("otomatik_uretim_engeli(") >= en_az, dosya


@pytest.mark.parametrize("intolerans", ["fruktoz_kalitsal", "fruktoz"])
def test_sohbet_ogun_onerisi_fruktozda_llme_gitmez(client, monkeypatch, intolerans):
    """Sohbetin üretken öğün önerisi yolu da ortak kapıdan geçer (2. tur incelemesi, O2)."""
    def llm_cagrildi(*_a, **_k):
        raise AssertionError("fruktozda sohbet öğün önerisi için LLM'e gidilmemeli")

    monkeypatch.setattr("src.routers.chat.generate_curebot_natural_answer", llm_cagrildi)
    _fruktozlu_giris(client, "5554447744", intolerans)
    yanit = client.post("/api/chat", json={"mesaj": "Bu akşam hafif ve pratik ne yiyebilirim?", "kimin_icin": "kendim"})
    assert yanit.status_code == 200
    assert FRUKTOZ_PLAN_DIYETISYEN[:40] in yanit.text
