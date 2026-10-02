"""Tarifi Al: tarifin kaynağı (uzman onaylı / yapay zekâ) sunucudan `kaynak` alanıyla gelir."""
import json
from pathlib import Path
from unittest.mock import patch

from test_api import login_with_profile
from test_meal_status import _tarif_ekle

LLM_TARIF = json.dumps({
    "name": "Ispanaklı Börek", "ingredients": ["ıspanak", "yufka"], "preparation": "Katlayıp pişirin.",
    "portion": "2 dilim, 350 kcal", "why_it_fits": "Hafif.",
}, ensure_ascii=False)


def _tarif_iste(client, yemek):
    return client.post("/api/plan-action", json={"action_type": "recipe", "meal_text": yemek, "kimin_icin": "kendim"})


def test_dogrulanmis_tarif_llm_cagirmadan_gelir(client):
    login_with_profile(client, "5558880001", "Tarif Dogr")
    _tarif_ekle("rec_m", "Mercimek Çorbası", ["kırmızı mercimek", "havuç"])

    with patch("src.routers.tools.invoke_with_model_fallback") as llm:
        r = _tarif_iste(client, "Mercimek Çorbası")

    assert r.status_code == 200, r.text
    assert r.json()["kaynak"] == "dogrulanmis"
    assert "kırmızı mercimek" in r.json()["result"]
    llm.assert_not_called()


@patch("src.routers.tools.invoke_with_model_fallback")
def test_llm_tarifi_yapay_zeka_kaynakli_ve_sayisiz(mock_llm, client):
    login_with_profile(client, "5558880002", "Tarif Llm")
    mock_llm.return_value = type("R", (), {"content": LLM_TARIF})()

    r = _tarif_iste(client, "Ispanaklı Börek")

    assert r.status_code == 200, r.text
    veri = r.json()
    assert veri["kaynak"] == "yapay_zeka"
    assert "hesaplanamadı" not in veri["result"]
    assert "kcal" not in veri["result"] and "Porsiyon" not in veri["result"]


def test_arayuz_etiketleri_ve_ham_metin_yok():
    kok = Path(__file__).resolve().parents[1] / "frontend" / "modules"
    eylem = (kok / "weekly-actions.js").read_text(encoding="utf-8")
    assert "Uzman onaylı tarif" in eylem
    assert "Yapay zekâ önerisi · porsiyon ve kalori verilmez" in eylem
    assert "Yemeğin tarifi hazır" not in eylem
    assert "'hesaplanamadı'" not in (kok / "weekly-plan-manager.js").read_text(encoding="utf-8")
