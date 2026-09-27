"""T3-F2: LLM'e teşhis değil, kısıt gider (src/quality/llm_constraints.py)."""
from types import SimpleNamespace
from unittest.mock import patch

from src.quality import llm_constraints
from src.quality.food_constraints import resolve_food_constraints
from src.quality.llm_constraints import llm_kisit_metni, llm_kisit_ozeti

KANARYA = {
    "diseases": ["haşimato", "Çölyak", "Zorbex sendromu"],
    "allergies": ["inek sütü proteini"],
    "medications": ["Zyvoxid", "kanaryamab"],
    "ages": [97],
    "goals": ["Kilo Kontrolü", "diyabetim var, şekersiz olsun"],
    "medical_history": ["gebelik"],
}


def test_metin_ad_ve_sayi_tasimaz_kisit_tasir():
    metin = llm_kisit_metni(KANARYA).casefold()
    for sizinti in ("haşimato", "çölyak", "zorbex", "proteini", "zyvoxid", "linezolid", "kanaryamab", "97"):
        assert sizinti not in metin, sizinti
    ozet = llm_kisit_ozeti(KANARYA)
    assert "buğday" in ozet.hard_avoid and "süt" in ozet.hard_avoid
    assert "eski peynir" in ozet.ilac_kacin  # linezolid kuralının gıda terimi, ilaç adı değil
    assert ozet.kosul_var and ozet.ilac_dogrulanamadi and ozet.bilinmeyen_var
    assert ozet.yas_grubu == "older adult (65+)"
    assert "could not be verified" in metin
    assert ozet.hedefler == ("Kilo Kontrolü",)  # serbest metin hedef gitmez
    assert "diyabet" not in metin and "gebelik" not in metin and ozet.serbest_gecmis_var
    assert set(ozet.onarim_ogeleri()) >= {"buğday", "eski peynir"}


def test_yasak_gidalar_merkezi_cozucuyle_ayni():
    profil = {"hastaliklar": KANARYA["diseases"], "alerjiler": KANARYA["allergies"], "ilaclar": []}
    beklenen = resolve_food_constraints(profil).hard_avoid_ingredients
    assert llm_kisit_ozeti({**KANARYA, "medications": []}).hard_avoid == beklenen


def test_nesne_ve_sozluk_snapshot_ayni_ozeti_verir():
    assert llm_kisit_ozeti(SimpleNamespace(**KANARYA)) == llm_kisit_ozeti(KANARYA)


def test_bos_profil_kisit_yok_der():
    assert "No recorded food restrictions." in llm_kisit_metni({})


def test_yas_grubu_bantlari():
    assert llm_kisit_ozeti({"ages": [1]}).yas_grubu == "young child (under 2)"
    assert llm_kisit_ozeti({"ages": [40, 9]}).yas_grubu == "child (under 18)"  # aile: en küçük üye
    assert llm_kisit_ozeti({"ages": [40]}).yas_grubu == "adult"
    assert llm_kisit_ozeti({}).yas_grubu == ""


def test_etiket_yalniz_registry_kuralindaki_onayli_alandan_gelir():
    assert llm_kisit_ozeti(KANARYA).etiketler == ()  # bugün hiçbir kuralda llm_etiketi yok
    asil = llm_constraints.load_food_constraint_registry()
    kurallar = [{**k, "llm_etiketi": "glutensiz"} if k.get("rule_id") == "disease-celiac-gluten:v1" else k
                for k in asil["profile_rules"]]
    with patch.object(llm_constraints, "load_food_constraint_registry", return_value={**asil, "profile_rules": kurallar}):
        assert llm_kisit_ozeti({"diseases": ["Çölyak"]}).etiketler == ("glutensiz",)
        assert llm_kisit_ozeti({"allergies": ["susam"]}).etiketler == ()


@patch("src.menu_agent.invoke_with_model_fallback")
def test_menu_istemleri_profil_adi_tasimaz_ve_ihlal_llme_donmez(mock_invoke):
    # G4: hekim düzeltme turu yok; deterministik ihlal LLM'e hiç dönmez, yemek doğrudan "kacin"a iner.
    from src.menu_agent import menu_yapisal_analiz
    from src.models import MenuAnalizi, MenuYemegi, MufettisKarari

    snapshot = SimpleNamespace(diseases=(), allergies=("inek sütü proteini",), medications=("warfarin",),
                               ages=(), goals=())
    mock_invoke.side_effect = [
        MenuAnalizi(yemekler=[MenuYemegi(ad="Sütlaç", malzemeler=["süt", "ıspanak"], malzeme_kaynagi="tahmin",
                                         sinif="uygun", gerekce="hafif.")]),
        MufettisKarari(),
    ]
    sonuc = menu_yapisal_analiz("Sütlaç, Salata", snapshot)
    istemler = [str(c.args[0]).casefold() for c in mock_invoke.call_args_list]
    assert len(istemler) == 2
    for istem in istemler:
        assert "proteini" not in istem and "warfarin" not in istem
    assert sonuc.yemekler[0].sinif == "kacin"


def test_ilac_dikkat_yasak_gidayi_tekrarlamaz_ve_onarim_bos_kalmaz():
    ozet = llm_kisit_ozeti({"allergies": ["süt"], "medications": ["levotiroksin"]})
    assert "süt" in ozet.hard_avoid and "süt" not in ozet.ilac_dikkat
    assert llm_kisit_ozeti({}).onarim_ogeleri() == ("any food that conflicts with the profile constraints",)


def test_sef_onarim_istemi_ham_bulgu_metnini_tasimaz():
    from src import nodes

    snapshot = {"allergies": ["susam alerjisi"], "diseases": [], "medications": ["warfarin"], "goals": []}
    istemler = []
    taslaklar = iter(["Tahinli ıspanak: susam, tahin", "Zeytinyağlı kabak", "Zeytinyağlı kabak"])

    def sahte(prompt, *a, **k):
        istemler.append(str(prompt).casefold())
        return SimpleNamespace(content=next(taslaklar))

    state = {"uzman_onerisi": "Sebze", "istek": "hafif", "sohbet_gecmisi": [], "ilaclar": ["warfarin"],
             "resolved_profile_snapshot": snapshot, "governance_events": []}
    with patch.object(nodes, "invoke_with_model_fallback", sahte):
        nodes.mutfak_sefi_node(state)
    assert len(istemler) >= 2  # onarım turu gerçekten koştu
    for istem in istemler:
        assert "alerjisi" not in istem and "warfarin" not in istem and "kesin ihlal" not in istem
