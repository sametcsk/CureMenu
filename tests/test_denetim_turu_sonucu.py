"""Klasik akışta sonuç son denetim turundan belirlenir — kurucu kararı 27.09 B5.

Grafik: denetmen → kural_kontrolu → reddedildi → doktor → denetmen … (MAX_DENEME).
Yönetişim olayları eklemeli tutulur; önceki turun "blocked" olayları iz olarak kalır ama
kararı vermez. Koşul: son turda deterministik kontroller (RuleEngine, ilaç-besin, alerjen)
onarılmış öneri üzerinde yeniden çalışır; denetmen yanıtı ayrıştırılamazsa bloklu kalır.
Denetmen dışı bileşenlerin olayları (etiketsiz) her zaman sayılır.
"""

from types import SimpleNamespace

import pytest

from src.agent_state import create_initial_state
from src.chat_response import final_response_text, safety_outcome
from src.governance.events import make_event
from src.memory import ClinicalEvidence
from src.messages import DENETIM_DOGRULANAMADI
from src.nodes import denetleyici_node

FISTIK_PROFILI = {
    "target_id": "self-test",
    "target_scope": "self",
    "diseases": [],
    "allergies": ["yer fıstığı"],
    "medications": [],
    "ages": [30],
    "genders": [],
    "goals": [],
}


def _denetmen_yanitlari(monkeypatch, yanitlar):
    """Denetmen LLM'ini sırayla verilen yanıtlarla taklit eder; çağrı sayısını döndürür."""
    kalan = iter(yanitlar)
    cagri = {"sayi": 0}

    def _sahte(*args, **kwargs):
        cagri["sayi"] += 1
        return SimpleNamespace(content=next(kalan))

    monkeypatch.delenv("BIOPORTAL_API_KEY", raising=False)
    monkeypatch.setattr("src.nodes.klinik_bilgi_getir", lambda *a, **k: ClinicalEvidence(""))
    monkeypatch.setattr("src.nodes.invoke_with_model_fallback", _sahte)
    return cagri


def _durum(ilaclar=None, snapshot=None):
    state = create_initial_state(
        profil_ozeti="Ali, Hastaliklar: Yok, Alerjiler: Yok",
        istek="Aksam ne yesem?",
        hafiza=[],
        ilaclar=list(ilaclar or []),
        resolved_profile_snapshot=snapshot,
    )
    state.update({"uzman_onerisi": "Mercimek corbasi", "hedef_islem": "SECENEK_SUN_BITTI"})
    return state


def _iki_tur(state, onarilmis_oneri):
    """Tur 1 → (doktor onarımı) → tur 2; grafikteki gibi her düğüm çıktısı duruma birleşir."""
    state = {**state, **denetleyici_node(state)}
    state["uzman_onerisi"] = onarilmis_oneri
    return {**state, **denetleyici_node(state)}


def test_tur1_red_tur2_temiz_onay_kullanici_yemegi_gorur(monkeypatch):
    _denetmen_yanitlari(monkeypatch, ["SAFE: NO\nREASON: Emin değilim.", "SAFE: YES\nREASON:"])

    sonuc = _iki_tur(_durum(), "Ezogelin corbasi")
    engellendi, _ = safety_outcome(sonuc)

    assert sonuc["guvenli_mi"] is True
    assert engellendi is False
    assert "Ezogelin" in final_response_text(sonuc)
    # Önceki turun red izi kayıtta kalır.
    riskler = [e for e in sonuc["governance_events"] if e["event_type"] == "RiskClassified"]
    assert riskler[0]["status"] == "blocked" and riskler[0]["metadata"]["denetim_turu"] == 1
    assert riskler[-1]["status"] != "blocked" and riskler[-1]["metadata"]["denetim_turu"] == 2


def test_onarilmis_oneri_yasak_malzeme_icerirse_bloklu_kalir(monkeypatch):
    cagri = _denetmen_yanitlari(monkeypatch, ["SAFE: NO\nREASON: Emin değilim.", "SAFE: YES\nREASON:"])

    sonuc = _iki_tur(_durum(snapshot=FISTIK_PROFILI), "Yer fıstığı ezmeli tost")
    engellendi, _ = safety_outcome(sonuc)

    assert sonuc["guvenli_mi"] is False
    assert engellendi is True
    assert cagri["sayi"] == 1  # deterministik blok son turda denetmene gitmeden karar verdi
    son_kural = [e for e in sonuc["governance_events"] if e["event_type"] == "RuleTriggered"][-1]
    assert son_kural["status"] == "blocked"
    assert "Yer fıstığı ezmeli tost" not in final_response_text(sonuc)


def test_son_tur_denetmen_yaniti_ayristirilamazsa_bloklu(monkeypatch):
    _denetmen_yanitlari(monkeypatch, ["SAFE: NO\nREASON: Emin değilim.", "Bu yemek uygun görünüyor."])

    sonuc = _iki_tur(_durum(), "Ezogelin corbasi")
    engellendi, _ = safety_outcome(sonuc)

    assert sonuc["guvenli_mi"] is False
    assert sonuc["uyari_mesaji"] == DENETIM_DOGRULANAMADI
    assert engellendi is True
    assert "Ezogelin" not in final_response_text(sonuc)


def test_son_turda_ilac_besin_kontrolu_yeniden_calisir(monkeypatch):
    _denetmen_yanitlari(monkeypatch, ["SAFE: NO\nREASON: Emin değilim.", "SAFE: YES\nREASON:"])

    sonuc = _iki_tur(_durum(ilaclar=["Lipitor"]), "Greyfurtlu salata")
    engellendi, inceleme = safety_outcome(sonuc)

    assert engellendi is False
    assert inceleme is True
    son_tur = max(e["metadata"].get("denetim_turu", 0) for e in sonuc["governance_events"])
    assert son_tur == 2
    assert any(
        e["event_type"] == "MedicationSafetyChecked" and e["metadata"].get("denetim_turu") == 2
        for e in sonuc["governance_events"]
    )


def test_guvenli_degil_son_durum_olaydan_bagimsiz_bloklu_kalir(monkeypatch):
    _denetmen_yanitlari(monkeypatch, ["SAFE: NO\nREASON: Emin değilim.", "SAFE: YES\nREASON:"])

    sonuc = _iki_tur(_durum(), "Ezogelin corbasi")
    sonuc["guvenli_mi"] = False

    assert safety_outcome(sonuc)[0] is True


@pytest.mark.parametrize("konum", ["once", "sonra"])
def test_denetmen_disi_bloklu_olay_her_zaman_sayilir(monkeypatch, konum):
    _denetmen_yanitlari(monkeypatch, ["SAFE: NO\nREASON: Emin değilim.", "SAFE: YES\nREASON:"])
    disaridan = make_event("RuleTriggered", "chef", status="blocked", metadata={"risks": []})

    state = _durum()
    if konum == "once":
        state["governance_events"] = [disaridan]
    sonuc = _iki_tur(state, "Ezogelin corbasi")
    if konum == "sonra":
        sonuc["governance_events"] = [*sonuc["governance_events"], disaridan]

    assert safety_outcome(sonuc)[0] is True


def _numarali_secim_durumu(liste: str, secim: str) -> dict:
    state = _durum(snapshot=FISTIK_PROFILI)
    state["sohbet_gecmisi"] = [
        {"role": "user", "content": "Aksam ne yesem?"},
        {"role": "assistant", "content": liste},
    ]
    state.update({"istek": secim, "uzman_onerisi": secim})
    return state


def test_numarali_secim_cozulunce_alerjen_kontrolu_calisir_tek_tur(monkeypatch):
    _denetmen_yanitlari(monkeypatch, ["SAFE: YES\nREASON:"])
    state = _numarali_secim_durumu("1. Mercimek corbasi\n2. Yer fıstığı ezmeli tost", "2")

    sonuc = {**state, **denetleyici_node(state)}

    assert sonuc["guvenli_mi"] is False
    assert safety_outcome(sonuc)[0] is True
    assert "ezmeli tost" not in final_response_text(sonuc)


def test_numarali_secim_ikinci_turda_da_alerjen_kontrolunden_gecer(monkeypatch):
    _denetmen_yanitlari(monkeypatch, ["SAFE: NO\nREASON: Emin değilim.", "SAFE: YES\nREASON:"])
    state = _numarali_secim_durumu("1. Yer fıstığı ezmeli tost\n2. Mercimek corbasi", "Ezogelin corbasi")
    state["uzman_onerisi"] = "Ezogelin corbasi"

    sonuc = _iki_tur(state, "1")

    assert sonuc["guvenli_mi"] is False
    assert safety_outcome(sonuc)[0] is True
    assert "ezmeli tost" not in final_response_text(sonuc)


def test_cozulemeyen_numara_istekteki_alerjeni_yine_bloklar(monkeypatch):
    _denetmen_yanitlari(monkeypatch, ["SAFE: YES\nREASON:"])
    state = _numarali_secim_durumu("1. Mercimek corbasi", "7")
    state["istek"] = "7 numara, yer fıstığı ezmeli tost olsun"

    sonuc = {**state, **denetleyici_node(state)}

    assert sonuc["guvenli_mi"] is False
    assert safety_outcome(sonuc)[0] is True
    assert any(
        e["event_type"] == "RuleTriggered" and e["status"] == "blocked" for e in sonuc["governance_events"]
    )


def test_cozulemeyen_numara_temiz_istekte_inceleme_yanitini_korur(monkeypatch):
    _denetmen_yanitlari(monkeypatch, [])
    state = _numarali_secim_durumu("1. Mercimek corbasi", "7")

    sonuc = {**state, **denetleyici_node(state)}

    assert sonuc["guvenli_mi"] is True
    assert sonuc["uzman_onerisi"] is None
    assert safety_outcome(sonuc) == (False, True)


def test_kpi_onceki_tur_izini_bloklu_saymaz(monkeypatch):
    from src.governance.kpi import calculate_clinical_kpis

    _denetmen_yanitlari(monkeypatch, ["SAFE: NO\nREASON: Emin değilim.", "SAFE: YES\nREASON:"])
    sonuc = _iki_tur(_durum(), "Ezogelin corbasi")
    olaylar = [{**e, "decision_id": "dec_1"} for e in sonuc["governance_events"]]

    assert calculate_clinical_kpis([], olaylar)["blocked_decision_events"] == 0
    tek_red = [{**e, "decision_id": "dec_2"} for e in olaylar if e["metadata"].get("denetim_turu") == 1]
    assert calculate_clinical_kpis([], tek_red)["blocked_decision_events"] >= 1
    # Karışık: dec_1 (tur 1 red, tur 2 temiz) + dec_2 (yalnız tur 1 red) → yalnız dec_2 sayılır.
    karisik = calculate_clinical_kpis([], olaylar + tek_red)["blocked_decision_events"]
    assert karisik == calculate_clinical_kpis([], tek_red)["blocked_decision_events"] >= 1


def test_kpi_son_tur_bloklu_ise_sayar(monkeypatch):
    from src.governance.kpi import calculate_clinical_kpis

    _denetmen_yanitlari(monkeypatch, ["SAFE: YES\nREASON:", "SAFE: NO\nREASON: Emin değilim."])
    sonuc = _iki_tur(_durum(), "Ezogelin corbasi")
    olaylar = [{**e, "decision_id": "dec_3"} for e in sonuc["governance_events"]]
    son_tur_bloklu = [
        e for e in olaylar if e["metadata"].get("denetim_turu") == 2 and e["status"] == "blocked"
    ]

    assert son_tur_bloklu
    assert calculate_clinical_kpis([], olaylar)["blocked_decision_events"] == len(son_tur_bloklu)


def test_denetim_turu_etiketi_her_turda_artar(monkeypatch):
    _denetmen_yanitlari(monkeypatch, ["SAFE: NO\nREASON: Emin değilim.", "SAFE: YES\nREASON:"])

    state = _durum()
    baslangic = len(state.get("governance_events") or [])
    sonuc = _iki_tur(state, "Ezogelin corbasi")
    turlar = [e["metadata"].get("denetim_turu") for e in sonuc["governance_events"][baslangic:]]

    assert all(e["metadata"].get("denetim_turu") is None for e in sonuc["governance_events"][:baslangic])
    assert set(turlar) == {1, 2}
    assert turlar == sorted(turlar)
