"""Denetmen (auditor) fail-closed sözleşmesi — kurucu kararı 26.09, Görev 2.5.

Doğrulanan alanlar:
1. Denetmen yanıtı boş, ayrıştırılamaz ya da beklenmeyen biçimdeyse öneri güvenli sayılmaz
   (`guvenli_mi=False`); grafikteki mevcut red → yeniden deneme → limit yolu devreye girer.
2. Yalnız tek ve açık bir `SAFE: YES` satırı onaydır; `SAFE: NO` gerekçesiyle reddedilir.
3. Ayrıştırılamayan yanıtın metni kullanıcıya ya da yönetişim olayına taşınmaz.
4. Denetmen prompt'u onaya iten baskı ifadeleri taşımaz; belirsizlikte onaylamamayı söyler.
"""

from pathlib import Path
from types import SimpleNamespace

import pytest

from src.agent_state import create_initial_state
from src.chat_response import final_response_text, safety_outcome
from src.memory import ClinicalEvidence
from src.messages import DENETIM_DOGRULANAMADI
from src.nodes import denetleyici_node

ROOT = Path(__file__).resolve().parents[1]


def _denetle(monkeypatch, llm_icerigi: str) -> dict:
    monkeypatch.setattr("src.nodes.klinik_bilgi_getir", lambda *args, **kwargs: ClinicalEvidence(""))
    monkeypatch.setattr(
        "src.nodes.invoke_with_model_fallback",
        lambda *args, **kwargs: SimpleNamespace(content=llm_icerigi),
    )
    state = create_initial_state(
        profil_ozeti="Ali, Hastaliklar: Yok, Alerjiler: Yok",
        istek="Aksam ne yesem?",
        hafiza=[],
        ilaclar=[],
    )
    state.update({"uzman_onerisi": "Mercimek corbasi", "hedef_islem": "SECENEK_SUN_BITTI"})
    return denetleyici_node(state)


BICIMSIZ_YANITLAR = [
    "",
    "   \n  ",
    "Bu yemek profile uygun görünüyor.",
    "SAFE: MAYBE",
    "SAFE: YES\nSAFE: NO",
    '{"safe": true}',
    "Yemek SAFE: YES gibi duruyor",
    "SAFE YES",
]


@pytest.mark.parametrize("llm_icerigi", BICIMSIZ_YANITLAR)
def test_bicimsiz_denetim_yaniti_guvenli_sayilmaz(monkeypatch, llm_icerigi):
    sonuc = _denetle(monkeypatch, llm_icerigi)

    assert sonuc["guvenli_mi"] is False
    assert sonuc["uyari_mesaji"] == DENETIM_DOGRULANAMADI
    risk = [e for e in sonuc["governance_events"] if e["event_type"] == "RiskClassified"][-1]
    assert risk["status"] == "blocked"
    assert risk["metadata"]["reason"] == "auditor_response_unparseable"


def test_bicimsiz_yanit_kullanici_cevabinda_bloklu_sonuc_uretir(monkeypatch):
    sonuc = _denetle(monkeypatch, "Bu yemek profile uygun görünüyor.")

    engellendi, _ = safety_outcome(sonuc)
    cevap = final_response_text(sonuc)

    assert engellendi is True
    assert "profile uygun görünüyor" not in cevap


@pytest.mark.parametrize(
    "llm_icerigi",
    [
        "SAFE: YES\nREASON:",
        "safe: yes",
        "  SAFE:YES  \nREASON: -",
        "SAFE: YES\r\nREASON:\r\n",
        "**SAFE:** YES\nREASON:",
        "SAFE: **YES**",
        "SAFE: [YES]",
        "SAFE: YES.",
        "- SAFE: YES",
        "SAFE : YES",
    ],
)
def test_acik_onay_guvenli_kabul_edilir(monkeypatch, llm_icerigi):
    assert _denetle(monkeypatch, llm_icerigi)["guvenli_mi"] is True


def test_acik_red_gerekcesiyle_reddedilir(monkeypatch):
    sonuc = _denetle(monkeypatch, "SAFE: NO\nREASON: Yumurta, yumurta alerjisiyle çelişir.")

    assert sonuc["guvenli_mi"] is False
    assert "Yumurta" in sonuc["uyari_mesaji"]


def test_denetmen_promptu_onay_baskisi_tasimaz():
    prompt = (ROOT / "src" / "prompts" / "agents" / "auditor_v1.yaml").read_text(encoding="utf-8")

    for baski in ("MUST APPROVE", "MUST approve", "must approve", "paranoid", "Approve healthy"):
        assert baski not in prompt
    assert "do not approve" in prompt
