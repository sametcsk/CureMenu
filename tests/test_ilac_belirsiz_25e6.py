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


def test_menu_taslak_ilacta_yemek_uygun_kalmaz_emin_degilim_etiketi():
    y = _y(_tara(_snapshot(ilaclar=[TASLAK]), "Mercimek çorbası"), "Mercimek")
    assert y.sinif in {"teyit", "dikkatli"}  # silinmedi, "uygun" da değil
    assert MENU_GEREKCE_ILAC_BELIRSIZ in y.gerekce


def _profil_dogrulanamadi(sonuc):
    """Görev 72 K3 (kurucu kararı): tanınmayan ilaç `unresolved_profile_items`'a girer (hastalık/alerji ile aynı yol);
    menü bütünüyle doğrulanamaz — hiçbir yemek "uygun" gösterilmez, ilacın adı profile yönlendiren metinde."""
    assert sonuc.durum == "profil_dogrulanamadi" and sonuc.tanimlanamayan_ilac == [TANINMAYAN]
    assert not any(y.sinif == "uygun" for y in sonuc.yemekler)


def test_menu_taninmayan_ilacta_profil_dogrulanamadi():
    _profil_dogrulanamadi(_tara(_snapshot(ilaclar=[TANINMAYAN]), "Mercimek çorbası"))


def test_menu_onayli_ilacta_eslesme_yoksa_etiket_yok_ve_uygun():
    y = _y(_tara(_snapshot(ilaclar=[ONAYLI]), "Mercimek çorbası"), "Mercimek")
    assert y.sinif == "uygun" and MENU_GEREKCE_ILAC_BELIRSIZ not in y.gerekce


def test_menu_ilacsiz_profil_degismez():
    y = _y(_tara(_snapshot(), "Mercimek çorbası"), "Mercimek")
    assert y.sinif == "uygun" and MENU_GEREKCE_ILAC_BELIRSIZ not in y.gerekce


def test_menu_onayli_ilac_yaninda_taninmayan_ilac_belirsiz_kalir():
    _profil_dogrulanamadi(_tara(_snapshot(ilaclar=[ONAYLI, TANINMAYAN]), "Mercimek çorbası"))


def test_menu_eslesen_avoid_kural_kacin_kalir_etiket_eklenmez():
    y = _y(_tara(_snapshot(ilaclar=["linezolid"]), "Eski peynirli tost"), "Eski peynirli")
    assert y.sinif == "kacin" and MENU_GEREKCE_ILAC_BELIRSIZ not in y.gerekce


def test_menu_avoid_eslesmesi_yaninda_taninmayan_ilac_kacini_ezmez():
    _profil_dogrulanamadi(_tara(_snapshot(ilaclar=["linezolid", TANINMAYAN]), "Eski peynirli tost"))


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


# --- Görev 28-2/4: beta kullanıcısının erişebildiği diğer yollar da taslak/tanınmayan ilaçta "Emin değilim" verir ---

@pytest.mark.parametrize("ilac", [TASLAK, TANINMAYAN])
def test_sohbet_grafi_denetmeni_belirsiz_ilacta_uyari_ekler_ve_engellemez(ilac, monkeypatch):
    """/api/chat (v1) -> langgraph -> denetleyici_node: tarif/öneri öncesi etiket (mutfak_sefi_node `_check` bunun ardından çalışır)."""
    from src.agent_state import create_initial_state
    from src.nodes import denetleyici_node
    from src.routers.chat import _final_cevap_metni

    monkeypatch.delenv("BIOPORTAL_API_KEY", raising=False)
    state = create_initial_state(profil_ozeti=f"Ali, Kullandığı İlaçlar: {ilac}", istek="Akşam ne yesem?", hafiza=[], ilaclar=[ilac])
    state.update({"uzman_onerisi": "Mercimek çorbası", "hedef_islem": "SECENEK_SUN_BITTI"})
    sonuc = denetleyici_node(state)
    assert sonuc["guvenli_mi"] is True and "doğrulanamadı" in sonuc["uyari_mesaji"]
    assert "doktorunuza" in _final_cevap_metni(sonuc)


@pytest.mark.parametrize("ilac", [TASLAK, TANINMAYAN])
def test_arac_cikti_guvenligi_plan_tarif_belirsiz_ilacta_inceleme_uyarisi_verir(ilac):
    """tools.py `_check_tool_output_safety`: haftalık plan, tarif, atıştırmalık, bütçe, CureBot araçları, öğün değişimi hepsi bunu kullanır."""
    from src.routers.tools import _check_tool_output_safety

    snap = _snapshot(ilaclar=[ilac])
    sonuc = _check_tool_output_safety(snap, {"days": [{"breakfast": "Yulaf", "lunch": "Mercimek", "dinner": "Sebze"}]})
    assert sonuc["blocked"] is False and sonuc["review_required"] is True
    # Metin `user_facing_safety_guidance` ile yumuşatılır (ham "doğrulanamadı" yerine genel ilaç uyarısı); işaret: uyarı var + hekime yönlendirme.
    assert "doktorunuza" in sonuc["warning"]


def test_arac_cikti_guvenligi_ilacsiz_profilde_uyari_yok():
    from src.routers.tools import _check_tool_output_safety

    sonuc = _check_tool_output_safety(_snapshot(), {"days": [{"breakfast": "Yulaf", "lunch": "Mercimek", "dinner": "Sebze"}]})
    assert sonuc["review_required"] is False and sonuc["warning"] == ""
