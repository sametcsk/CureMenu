"""LLM klinik sayı üretmez — kurucu kararı 26.09, Görev 2.5 madde 3.

Doğrulanan alanlar:
1. Model yanıtına sayısal kalori, makro ya da doz yazsa bile bu değerler hiçbir üretim yolunda
   (haftalık plan, şef, mutfak/buzdolabı, plan aksiyonları: tarif, alternatif, ara öğün) kullanıcı
   çıktısına geçmez.
2. Tarif malzeme miktarları ("30 g peynir", "200 ml süt") korunur; bunlar klinik değer değil tarif girdisidir.
3. Kalorinin gösterildiği tarif çıktılarında değer deterministik olarak hesaplanmadığı için
   "hesaplanamadı" yazar.
4. Prompt'lar modelden kalori, makro ya da doz istemez.
"""

import json
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from test_api import login_with_profile

from src.messages import KALORI_HESAPLANAMADI
from src.models import RecipeRecommendation
from src.nodes import haftalik_plan_olustur, mutfak_asistani, mutfak_sefi_node
from src.profile_context import ResolvedProfileSnapshot
from src.routers.tools import _parse_json_model, _render_recipe

ROOT = Path(__file__).resolve().parents[1]

# Uygulamadan bağımsız denetim deseni: enerji, makro-gram ve doz ifadeleri.
KLINIK_SAYI = re.compile(
    r"\d+(?:[.,]\d+)?\s*(?:kcal|kkal|kalori|mg|mcg|µg)\b"
    r"|\b(?:protein|karbonhidrat|yağ|lif)\s*(?:\(g\))?\s*[:=]\s*\d"
    r"|\b(?:protein|karbonhidrat|lif)\s+\d+(?:[.,]\d+)?\s*g\b"
    r"|\d+(?:[.,]\d+)?\s*g\s+(?:protein|karbonhidrat|lif)\b",
    re.IGNORECASE,
)

SAYILI_TARIF_JSON = json.dumps(
    {
        "name": "Fırında Tavuk (420 kcal)",
        "ingredients": ["200 g tavuk göğsü", "200 ml süt", "30 g peynir"],
        "preparation": "Tavuğu fırınlayın. Bu tarif porsiyon başına 420 kcal ve 35 g protein içerir.",
        "portion": "1 porsiyon — Kalori: 420 kcal, Protein: 35 g, Karbonhidrat: 12 g, Yağ: 18 g",
        "why_it_fits": "Metformin 500 mg ile birlikte uygundur. Tuz azaltıldı.",
    },
    ensure_ascii=False,
)


def _yanit(icerik: str) -> SimpleNamespace:
    return SimpleNamespace(content=icerik)


def _klinik_sayi_yok(metin: str) -> None:
    bulunan = KLINIK_SAYI.findall(metin)
    assert not bulunan, f"kullanıcı çıktısında klinik sayı kaldı: {bulunan}"


# ── Yol koşucuları: her biri kullanıcıya giden metni döndürür ──────────────────────────────


def _plan(client) -> str:
    llm = json.dumps(
        {
            "days": [
                {
                    "day": "Pazartesi",
                    "breakfast": "Menemen 320 kcal",
                    "lunch": "Mercimek Çorbası (Protein: 12 g)",
                    "dinner": "Omlet (2 yumurta, 30 g peynir)",
                    "snacks": ["Yoğurt — 15 g protein"],
                    "notes": ["Protein: 25 g, Yağ: 12 g", "Bol su için."],
                    "meal_details": {
                        "breakfast": {"name": "Menemen", "ingredients": ["2 yumurta", "1 domates"]},
                        "lunch": {"name": "Mercimek Çorbası", "ingredients": ["100 g kırmızı mercimek"]},
                        "dinner": {"name": "Omlet", "ingredients": ["2 yumurta", "30 g peynir"]},
                    },
                    "snack_details": [{"name": "Yoğurt", "ingredients": ["150 g yoğurt"]}],
                }
            ],
            "summary": "Dengeli bir hafta. Metformin 500 mg ile kahvaltı yapın.",
            "warnings": ["Karbonhidrat: 180 g sınırında kalın."],
            "confidence": {"medical_risk": 0.1},
        },
        ensure_ascii=False,
    )
    from src.models import PlanTaslagi

    with patch("src.nodes.invoke_with_model_fallback", return_value=PlanTaslagi.model_validate_json(llm)):
        plan = haftalik_plan_olustur("Hastalıklar: Yok", "Yok")
    metin = json.dumps(plan, ensure_ascii=False)
    assert "30 g peynir" in metin and plan["days"][0]["breakfast"] == "Menemen"
    return metin


def _sef(client) -> str:
    snapshot = ResolvedProfileSnapshot(
        account_id="acc_1", target_id="kendim", target_name="Test", target_scope="individual",
        target_key="kendim", source="test", profile_fingerprint="fp1", diseases=(), allergies=(),
        medications=(), goals=(), ages=(30,), genders=("kadin",), medical_history=(), notes=(),
        family_member_id=None, profile_summary="Alerjiler: Yok",
    )
    llm = (
        "### 👨‍🍳 Şefin Mesajı\nHafif bir akşam yemeği hazırladım. Bu tabak yaklaşık 450 kcal.\n\n"
        "### 🛒 Malzemeler\n- 200 g levrek\n- 200 ml süt\n\n"
        "### 🍳 Yapılışı\n1. Levreği fırınlayın.\n\n"
        "### 📊 Porsiyon, Kalori ve Makro Değerleri\n"
        "- Toplam Kalori: 450 kcal\n- Protein (g): 38\n- Karbonhidrat: 10 g\n- Yağ: 22 g\n"
    )
    state = {
        "uzman_onerisi": "Fırında Levrek",
        "resolved_profile_snapshot": snapshot.state_payload(),
        "profil_ozeti": snapshot.profile_summary,
        "sohbet_gecmisi": [],
    }
    with patch("src.nodes.invoke_with_model_fallback", return_value=_yanit(llm)):
        sonuc = mutfak_sefi_node(state)
    metin = sonuc["tarif_metni"]
    assert "200 g levrek" in metin and "Levreği fırınlayın" in metin
    assert KALORI_HESAPLANAMADI in metin
    return metin


def _mutfak(client) -> str:
    with patch("src.nodes.invoke_with_model_fallback", return_value=_yanit(SAYILI_TARIF_JSON)):
        ham = mutfak_asistani("Alerjiler: Yok", "tavuk, süt, peynir")
    metin = _render_recipe(_parse_json_model(ham, RecipeRecommendation))
    assert "200 ml süt" in metin and "Tuz azaltıldı" in metin
    assert KALORI_HESAPLANAMADI in metin
    return metin


def _plan_aksiyonu(client, eylem: dict, llm: str, telefon: str) -> str:
    login_with_profile(client, telefon, "Sayi Yok", alerjiler=[])
    with patch("src.routers.tools.invoke_with_model_fallback", return_value=_yanit(llm)):
        res = client.post("/api/plan-action", json={**eylem, "kimin_icin": "kendim"})
    assert res.status_code == 200, res.text
    return json.dumps(res.json(), ensure_ascii=False)


def _aksiyon_tarif(client) -> str:
    metin = _plan_aksiyonu(client, {"action_type": "recipe", "meal_text": "Fırında Tavuk"}, SAYILI_TARIF_JSON, "5557000501")
    assert KALORI_HESAPLANAMADI not in metin  # C2: ekranda ham "hesaplanamadı" kalmaz; etiket söyler
    return metin


def _aksiyon_alternatif(client) -> str:
    llm = json.dumps(
        {"degisen_ogunler": [{"eski": "Menemen", "yeni": "Zeytinli salata — 25 g protein", "ingredients": ["50 g zeytin"]}]},
        ensure_ascii=False,
    )
    return _plan_aksiyonu(
        client, {"action_type": "alternative", "meal_text": "Menemen", "plan_text": "Kahvaltı: Menemen"}, llm, "5557000502"
    )


def _aksiyon_ara_ogun(client) -> str:
    llm = json.dumps(
        {"snacks": [{
            "name": "Yoğurtlu meyve (180 kcal)",
            "ingredients": ["150 g yoğurt", "1 elma"],
            "preparation": "Karıştırın. Porsiyon başına 180 kcal.",
            "why_it_fits": "Protein: 9 g sağlar. Metformin 500 mg sonrası uygundur. Hafif bir seçenek.",
        }]},
        ensure_ascii=False,
    )
    return _plan_aksiyonu(client, {"action_type": "snack", "meal_text": "Tatlı", "plan_text": "Pazartesi: Menemen"}, llm, "5557000503")


@pytest.mark.parametrize(
    "yol",
    [_plan, _sef, _mutfak, _aksiyon_tarif, _aksiyon_alternatif, _aksiyon_ara_ogun],
    ids=["haftalik_plan", "sef", "mutfak", "plan_aksiyonu_tarif", "plan_aksiyonu_alternatif", "plan_aksiyonu_ara_ogun"],
)
def test_llm_klinik_sayisi_kullanici_ciktisina_gecmez(yol, client):
    _klinik_sayi_yok(yol(client))


# ── Prompt taraması: modelden klinik sayı istenmez ─────────────────────────────────────────


@pytest.mark.parametrize(
    "dosya, yasak",
    [
        ("src/nodes.py", "Total Calories"),
        ("src/nodes.py", "its estimated macros"),
        ("src/nodes.py", "blood sugar after 2 hours"),
        ("src/routers/tools.py", "Include estimated macronutrient values"),
        ("src/routers/tools.py", "yaklaşık makro bilgisi"),
        ("src/routers/tools.py", "balance the macros"),
        ("src/curebot_intent.py", "unless the user explicitly asks for estimates"),
        ("src/curebot_tools.py", "yaklaşık kcal"),
        ("src/curebot_tools.py", "yaklaşık makro bilgisi"),
        ("src/curebot_tools.py", "calorie and macro balance"),
        ("src/nodes.py", "The primary nutritional diagnosis"),
        ("src/prompts/agents/dietitian_v1.yaml", "rough estimate"),
    ],
)
def test_promptlar_modelden_klinik_sayi_istemez(dosya, yasak):
    assert yasak not in (ROOT / dosya).read_text(encoding="utf-8")


# ── Temizleyicinin sınırları ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "girdi, beklenen",
    [
        ("Menemen 320 kcal", "Menemen"),
        ("Mercimek Çorbası (Protein: 12 g)", "Mercimek Çorbası"),
        ("- 30 g peynir", "- 30 g peynir"),
        ("- 200 ml süt", "- 200 ml süt"),
        ("- Sıvı yağ: 10 g", "- Sıvı yağ: 10 g"),
        ("- 1 yemek kaşığı zeytinyağı", "- 1 yemek kaşığı zeytinyağı"),
        ("Tuzu azaltın. Bu tabak 450 kcal.", "Tuzu azaltın."),
        ("- Toplam Kalori: 450 kcal\n- Yağ: 22 g", ""),
        ("Karbonhidrat: 180 g sınırında kalın.", ""),
        ("Metformin 500 mg ile alın.", ""),
        ("- 30 g protein tozu", "- 30 g protein tozu"),
        ("- Whey protein 30 g", "- Whey protein 30 g"),
        ("2. Sebzeleri ekleyin, porsiyon başına 250 kcal.", "2. Sebzeleri ekleyin."),
        ("2. Sebzeleri ekleyin. Porsiyon başına 250 kcal.", "2. Sebzeleri ekleyin."),
    ],
)
def test_klinik_sayi_temizleyici_sinirlari(girdi, beklenen):
    from src.presentation import klinik_sayilari_temizle

    assert klinik_sayilari_temizle(girdi).strip() == beklenen


def test_derin_temizlik_bosalan_liste_ogesini_dusurur():
    from src.presentation import klinik_sayilari_temizle_derin

    temiz = klinik_sayilari_temizle_derin({"ingredients": ["100 g mercimek", "Karbonhidrat: 45 g", "Yağ: 12 g"]})

    assert temiz == {"ingredients": ["100 g mercimek"]}


def test_sohbet_yanitinda_model_kalori_sayisi_gecmez():
    from src.chat_response import final_response_text

    cevap = final_response_text({"uzman_onerisi": "1. **Izgara levrek** - Hafif bir seçenek. Yaklaşık 380 kcal.", "istek": "akşam ne yesem"})

    assert "Izgara levrek" in cevap
    _klinik_sayi_yok(cevap)
