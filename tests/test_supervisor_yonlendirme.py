"""Supervisor yönlendirmesi (T3-F1): LLM yalnız boolean sağlık bayrakları görür.

Yönlendirme kararı LLM'in JSON'undan okunur; bu testler (1) JSON -> next_node/hedef_islem
eşlemesinin ve yedek davranışın bozulmadığını, (2) prompt'a profil özeti, hastalık/ilaç/
alerji adı ve tahlil hafızası girmediğini kilitler. Sahte LLM mesaja göre yönlendirir.
"""
import json

import pytest

import src.nodes as nodes
from src.agent_state import create_initial_state

PROFIL_OZETI = "Qorbelia, Yas: 97, Hastalıklar: çölyak, Alerjiler: fındık, İlaçlar: warfarin"
HAFIZA = "Tahlil: LDL 190 KANARYA-HAFIZA"
GIZLI = ("qorbelia", "çölyak", "fındık", "warfarin", "ldl 190", "kanarya-hafiza")

VAKALAR = [
    # (mesaj, LLM yanıtı, beklenen next_node, beklenen hedef_islem)
    ("Bana akşam için yemek öner", {"next_node": "DIETITIAN", "uzman_onerisi": "", "hedef_islem": "SECENEK_SUN"},
     "DIETITIAN", "SECENEK_SUN"),
    ("2", {"next_node": "CHEF", "uzman_onerisi": "Mercimek Çorbası", "hedef_islem": "TARIF_GETIR"},
     "CHEF", "TARIF_GETIR"),
    ("Merhaba, teşekkürler", {"next_node": "FINISH", "uzman_onerisi": "Rica ederim!", "hedef_islem": "SOHBET"},
     "FINISH", "SOHBET"),
    ("Restoran menüsünde ne yiyebilirim?", {"next_node": "DIETITIAN", "uzman_onerisi": "", "hedef_islem": "SECENEK_SUN"},
     "DIETITIAN", "SECENEK_SUN"),
    ("İlacımla ıspanak yiyebilir miyim?", {"next_node": "FINISH", "uzman_onerisi": "Doktorunuza danışın.",
                                           "hedef_islem": "SOHBET"}, "FINISH", "SOHBET"),
    ("Tahlil sonuçlarım ne anlama geliyor?", {"next_node": "FINISH", "uzman_onerisi": "Genel bilgi.",
                                              "hedef_islem": "SOHBET"}, "FINISH", "SOHBET"),
    ("Önceki önerileri beğenmedim, başka bir şey", {"next_node": "DIETITIAN", "uzman_onerisi": "",
                                                    "hedef_islem": "SECENEK_SUN"}, "DIETITIAN", "SECENEK_SUN"),
]


def _durum(istek: str) -> dict:
    from tests.safety_gate import profiles

    snap = profiles.snapshot(alerjiler=["fındık"], hastaliklar=["çölyak"], ilaclar=["warfarin"])
    return create_initial_state(
        profil_ozeti=PROFIL_OZETI,
        istek=istek,
        hafiza=[HAFIZA],
        sohbet_gecmisi=[{"role": "user", "content": "akşam ne yesem"},
                        {"role": "assistant", "content": "1. Izgara tavuk 2. Mercimek Çorbası"}],
        ilaclar=["warfarin"],
        resolved_profile_snapshot=snap.state_payload(),
    )


@pytest.fixture
def sahte_llm(monkeypatch):
    kayit = {"promptlar": [], "yanit": None}

    def _sahte(prompt, **_kwargs):
        from langchain_core.messages import AIMessage

        kayit["promptlar"].append(str(prompt))
        return AIMessage(content=kayit["yanit"])

    monkeypatch.setattr(nodes, "invoke_with_model_fallback", _sahte)
    return kayit


@pytest.mark.parametrize("mesaj,yanit,next_node,hedef", VAKALAR)
def test_supervisor_yonlendirmesi_korunur(sahte_llm, mesaj, yanit, next_node, hedef):
    sahte_llm["yanit"] = json.dumps(yanit, ensure_ascii=False)
    sonuc = nodes.supervisor_node(_durum(mesaj))
    assert (sonuc["next_node"], sonuc["hedef_islem"]) == (next_node, hedef)
    assert sonuc["uzman_onerisi"] == yanit["uzman_onerisi"]


def test_supervisor_bozuk_json_diyetisyene_duser(sahte_llm):
    sahte_llm["yanit"] = "bu JSON değil"
    sonuc = nodes.supervisor_node(_durum("Bana yemek öner"))
    assert (sonuc["next_node"], sonuc["hedef_islem"]) == ("DIETITIAN", "SECENEK_SUN")


def test_supervisor_markdown_citli_json_okunur(sahte_llm):
    sahte_llm["yanit"] = '```json\n{"next_node": "CHEF", "uzman_onerisi": "Menemen", "hedef_islem": "TARIF_GETIR"}\n```'
    sonuc = nodes.supervisor_node(_durum("Menemen tarifi"))
    assert (sonuc["next_node"], sonuc["uzman_onerisi"]) == ("CHEF", "Menemen")


def test_supervisor_promptunda_profil_ve_hafiza_yok_yalniz_bayrak(sahte_llm):
    sahte_llm["yanit"] = json.dumps(VAKALAR[0][1])
    nodes.supervisor_node(_durum("Bana akşam için yemek öner"))
    prompt = sahte_llm["promptlar"][-1]
    kucuk = prompt.casefold()
    sizan = [g for g in GIZLI if g in kucuk.replace("akşam ne yesem", "")]
    assert not sizan, f"supervisor prompt'una sağlık verisi girdi: {sizan}"
    assert "Bana akşam için yemek öner" in prompt and "Mercimek Çorbası" in prompt  # mesaj + sohbet geçmişi
    for bayrak in ('"allergy_present": true', '"disease_present": true', '"medication_present": true',
                   '"has_hard_avoid": true'):
        assert bayrak in prompt, bayrak
