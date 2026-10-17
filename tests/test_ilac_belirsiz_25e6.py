"""25e-6: taslak/tanınmayan ilaçta eşleşme yok ≠ güvenli. Menü taraması ve ilac_etkilesim "Emin değilim" verir (yemeği silmez)."""
import pytest
from test_menu_guvenli_liste import _snapshot, _tara

from src.ilac_etkilesim import yemekte_riskli_ilac_etkilesimi
from src.messages import MENU_GEREKCE_ILAC_BELIRSIZ

TASLAK = "ramipril"          # kuralları taslak (onaylayan=null)
TANINMAYAN = "zzzilacxyz"    # kural tabanında yok
ONAYLI = "metformin"         # onaylı kural var; "Mercimek çorbası" için kural eşleşmesi yok


def _y(sonuc, ad):
    return next(y for y in sonuc.yemekler if ad in y.ad)


@pytest.mark.parametrize("ilac", [TASLAK, TANINMAYAN])
def test_menu_belirsiz_ilacta_yemek_uygun_kalmaz_emin_degilim_etiketi(ilac):
    y = _y(_tara(_snapshot(ilaclar=[ilac]), "Mercimek çorbası"), "Mercimek")
    assert y.sinif in {"teyit", "dikkatli"}  # silinmedi, "uygun" da değil
    assert MENU_GEREKCE_ILAC_BELIRSIZ in y.gerekce


def test_menu_onayli_ilacta_eslesme_yoksa_etiket_yok_ve_uygun():
    y = _y(_tara(_snapshot(ilaclar=[ONAYLI]), "Mercimek çorbası"), "Mercimek")
    assert y.sinif == "uygun" and MENU_GEREKCE_ILAC_BELIRSIZ not in y.gerekce


def test_menu_ilacsiz_profil_degismez():
    y = _y(_tara(_snapshot(), "Mercimek çorbası"), "Mercimek")
    assert y.sinif == "uygun" and MENU_GEREKCE_ILAC_BELIRSIZ not in y.gerekce


def test_menu_onayli_ilac_yaninda_taninmayan_ilac_belirsiz_kalir():
    y = _y(_tara(_snapshot(ilaclar=[ONAYLI, TANINMAYAN]), "Mercimek çorbası"), "Mercimek")
    assert y.sinif != "uygun" and MENU_GEREKCE_ILAC_BELIRSIZ in y.gerekce


def test_menu_eslesen_avoid_kural_kacin_kalir_etiket_eklenmez():
    y = _y(_tara(_snapshot(ilaclar=["linezolid"]), "Eski peynirli tost"), "Eski peynirli")
    assert y.sinif == "kacin" and MENU_GEREKCE_ILAC_BELIRSIZ not in y.gerekce


def test_menu_avoid_eslesmesi_yaninda_taninmayan_ilac_kacini_ezmez():
    y = _y(_tara(_snapshot(ilaclar=["linezolid", TANINMAYAN]), "Eski peynirli tost"), "Eski peynirli")
    assert y.sinif == "kacin"


@pytest.mark.parametrize("ilac", [TASLAK, TANINMAYAN])
def test_ilac_etkilesim_belirsiz_ilacta_emin_degilim_doner(ilac):
    riskler = yemekte_riskli_ilac_etkilesimi("Mercimek çorbası", [ilac])
    assert MENU_GEREKCE_ILAC_BELIRSIZ in riskler


def test_ilac_etkilesim_onayli_ilacta_bos_kalir():
    assert yemekte_riskli_ilac_etkilesimi("Mercimek çorbası", [ONAYLI]) == []
    assert yemekte_riskli_ilac_etkilesimi("Mercimek çorbası", []) == []


def test_ilac_etkilesim_eslesen_kural_korunur():
    riskler = yemekte_riskli_ilac_etkilesimi("Greyfurtlu salata", ["atorvastatin"])
    assert riskler and MENU_GEREKCE_ILAC_BELIRSIZ not in riskler
