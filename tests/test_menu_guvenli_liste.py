"""Menü taramada "Güvenli" listesi yapılandırılmış profille denetlenir (T2-a, P0-1b F2).

Deterministik kalkan eskiden profili özet metinden kuruyordu; sağlık etiketi süzgeci
özeti sildiği için katalog-yalnız alerjenler ve ilaçlar hiç denetlenmiyordu. LLM en kötü
davranışı sergiler: diyetisyen yemeği Güvenli'ye koyar, müfettiş onaylar, doktor tekrarlar.
"""
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from src.medical_knowledge.safety_checker import check_medication_food_safety
from src.menu_agent import _extract_safe_section_lines, _validate_menu_analysis_safety, menu_danismani
from src.models import AileUyesi, Cinsiyet, KullaniciProfili
from src.profile_context import resolve_profile_snapshot_from_profile


def _snapshot(alerjiler=(), ilaclar=()):
    owner = AileUyesi(
        id="own", ad="Sahip", yas=40, cinsiyet=Cinsiyet.ERKEK,
        hastaliklar=[], alerjiler=list(alerjiler), ilaclar=list(ilaclar),
    )
    return resolve_profile_snapshot_from_profile("acct", KullaniciProfili(ana_kullanici=owner), "kendim")


def _tara(snapshot, yemek: str) -> str:
    analiz = (
        f"### 🟢 Sizin İçin Güvenli\n- {yemek}: hafif bir seçim.\n"
        "### 🔴 Profilinizle Uyuşmayan Seçenekler\n- Yok"
    )
    llm = [
        SimpleNamespace(content=analiz),
        SimpleNamespace(content=json.dumps({"is_safe": True, "issues": [], "corrected_analysis": ""})),
        SimpleNamespace(content=analiz),
    ]
    with patch("src.menu_agent.invoke_with_model_fallback", side_effect=llm):
        return menu_danismani(yemek, snapshot.profile_summary, snapshot)


def _guvenlide(sonuc: str, yemek: str) -> bool:
    _, satirlar = _extract_safe_section_lines(sonuc)
    return any(yemek in satir for satir in satirlar)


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
@pytest.mark.parametrize("alerji", ["acı bakla alerjisi", "lupin, fındık", "sülfit"])
@pytest.mark.parametrize("yemek", ["Sade pilav", "Mercimek çorbası"])
def test_cozumlenemeyen_profilde_hicbir_yemek_guvenli_degil(alerji, yemek):
    from src.messages import unresolved_profil_hatasi

    snapshot = _snapshot(alerjiler=[alerji])
    with patch("src.menu_agent.invoke_with_model_fallback") as llm:
        llm.return_value = SimpleNamespace(content=f"### 🟢 Sizin İçin Güvenli\n- {yemek}: hafif.\n")
        sonuc = menu_danismani(yemek, snapshot.profile_summary, snapshot)
    assert not llm.called, "tanınmayan profille LLM sınıflandırması yapılmaz"
    assert not _guvenlide(sonuc, yemek)
    assert "🟢" not in sonuc and "Doğrulanamadı" in sonuc
    assert unresolved_profil_hatasi(["x"]).split("[")[0] in sonuc


def test_denetim_profil_ozetine_dayanmaz():
    # Geçici özet birleşimi kalktı (T1-b): denetim yalnız yapılandırılmış listelerden kurulur.
    snapshot = _snapshot(alerjiler=["çölyak"])
    ok, ihlal = _validate_menu_analysis_safety(
        "### 🟢 Sizin İçin Güvenli\n- Bulgur pilavı\n",
        SimpleNamespace(diseases=[], allergies=snapshot.allergies, medications=[], profile_summary=""),
    )
    assert not ok and ihlal


def test_ilac_besin_kacinma_kurali_guvenli_listeyi_denetler():
    # linezolid + sucuk: kayıttaki tek "avoid" şiddetli ilaç-besin kuralı.
    sonuc = _tara(_snapshot(ilaclar=["Linezolid"]), "Sucuklu yumurta")
    assert not _guvenlide(sonuc, "Sucuklu yumurta")


def test_varfarin_profilinde_ilac_besin_dali_calisir():
    with patch(
        "src.menu_agent.check_medication_food_safety", wraps=check_medication_food_safety
    ) as spy:
        _tara(_snapshot(ilaclar=["Warfarin"]), "Ispanaklı börek")
    assert spy.called
    assert list(spy.call_args.args[0]) == ["Warfarin"]
