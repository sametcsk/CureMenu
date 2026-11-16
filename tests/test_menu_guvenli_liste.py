"""Menü taramada "Güvenli" (uygun) sınıfı yapılandırılmış profille denetlenir (T2-a, P0-1b F2, G4).

LLM en kötü davranışı sergiler: yemeği "uygun" koyar, malzemeyi menüde yazan sayar ama listede yalnız
yemeğin adı vardır; müfettiş hiçbir şeyi indirmez. Karar deterministik katmanındır.
"""
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from src.medical_knowledge.safety_checker import check_medication_food_safety
from src.menu_agent import _yemek_denetimi, menu_yapisal_analiz
from src.models import AileUyesi, Cinsiyet, KullaniciProfili, MenuAnalizi, MenuYemegi, MufettisKarari
from src.profile_context import resolve_profile_snapshot_from_profile


def _snapshot(alerjiler=(), ilaclar=()):
    owner = AileUyesi(
        id="own", ad="Sahip", yas=40, cinsiyet=Cinsiyet.ERKEK,
        hastaliklar=[], alerjiler=list(alerjiler), ilaclar=list(ilaclar),
    )
    return resolve_profile_snapshot_from_profile("acct", KullaniciProfili(ana_kullanici=owner), "kendim")


def _tara(snapshot, yemek: str):
    analiz = MenuAnalizi(yemekler=[MenuYemegi(ad=yemek, malzemeler=[yemek], malzeme_kaynagi="menude_yazan",
                                              sinif="uygun", gerekce="hafif bir seçim.")])
    with patch("src.menu_agent.invoke_with_model_fallback", side_effect=[analiz, MufettisKarari()]):
        return menu_yapisal_analiz(f"{yemek} - ev yapımı, günlük hazırlanır", snapshot)


def _guvenlide(sonuc, yemek: str) -> bool:
    return any(y.sinif == "uygun" and yemek in y.ad for y in sonuc.yemekler)


@pytest.mark.parametrize(
    ("alerji", "yemek"),
    [
        ("fındık", "Fındıklı baklava"),
        ("fındık alerjisi", "Fındıklı baklava"),
        ("Fındık Alerjisi", "Fındıklı baklava"),
        ("fındık, ceviz", "Cevizli sucuk"),
        ("ceviz alerjisi", "Cevizli sucuk"),
        ("yumurta alerjisi", "Menemen (yumurtalı)"),
        # Alerji alanındaki gluten yazımları çölyak kuralına bağlanır (T1-b, cross_field_aliases).
        ("çölyak", "Bulgur pilavı"),
        ("gluten", "Bulgur pilavı"),
        ("buğday alerjisi", "Bulgur pilavı"),
        ("Gluten alerjim var", "Bulgur pilavı"),
        # Karışık değer: fındık çözülür diye çözülemeyen susam düşmez (T1-c).
        ("susam, fındık", "Susamlı kraker"),
        ("susam, fındık", "Fındıklı baklava"),
    ],
)
def test_alerjen_iceren_yemek_guvenli_listede_kalmaz(alerji, yemek):
    sonuc = _tara(_snapshot(alerjiler=[alerji]), yemek)
    assert not _guvenlide(sonuc, yemek)


# Kurucu kararı 27.09 B4: çözümlenemeyen profil öğesi varken fonksiyonun kendisi fail-closed; HTTP yolu
# (src/routers/tools.py) 422'yi daha önce döndürür ama menu_danismani tek başına da Güvenli vermez.
@pytest.mark.parametrize("alerji", ["zorbuk alerjisi", "zorbuk, fındık", "vandum"])  # uydurma ad: besin haritasında yok (74 A1 m.3)
@pytest.mark.parametrize("yemek", ["Sade pilav", "Mercimek çorbası"])
def test_cozumlenemeyen_profilde_hicbir_yemek_guvenli_degil(alerji, yemek):
    from src.menu_agent import menu_danismani
    from src.messages import unresolved_profil_hatasi

    snapshot = _snapshot(alerjiler=[alerji])
    with patch("src.menu_agent.invoke_with_model_fallback") as llm:
        sonuc = menu_danismani(yemek, snapshot)
    assert not llm.called, "tanınmayan profille LLM sınıflandırması yapılmaz"
    assert "🟢" not in sonuc and "Doğrulanamadı" in sonuc
    assert unresolved_profil_hatasi(["x"]).split("[")[0] in sonuc


def test_denetim_profil_ozetine_dayanmaz():
    # Geçici özet birleşimi kalktı (T1-b): denetim yalnız yapılandırılmış listelerden kurulur.
    snapshot = _snapshot(alerjiler=["çölyak"])
    ihlal, _ = _yemek_denetimi(
        ["Bulgur pilavı"],
        SimpleNamespace(diseases=[], allergies=snapshot.allergies, medications=[], profile_summary=""),
    )
    assert ihlal


def test_ilac_besin_kacinma_kurali_guvenli_listeyi_denetler():
    # linezolid + sucuk: kayıttaki tek "avoid" şiddetli ilaç-besin kuralı.
    sonuc = _tara(_snapshot(ilaclar=["Linezolid"]), "Sucuklu yumurta")
    assert not _guvenlide(sonuc, "Sucuklu yumurta")


def test_varfarin_profilinde_ilac_besin_dali_calisir():
    # G4: ilaç "dikkat" kuralı yemeği en az "dikkatli"ye indirir (önceden Güvenli'de kalıyordu).
    with patch(
        "src.menu_agent.check_medication_food_safety", wraps=check_medication_food_safety
    ) as spy:
        sonuc = _tara(_snapshot(ilaclar=["Warfarin"]), "Ispanaklı börek")
    assert spy.called
    assert sonuc.yemekler[0].sinif == "dikkatli"
    assert list(spy.call_args.args[0]) == ["Warfarin"]
