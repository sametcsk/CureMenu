"""Görev 67 (B1): çoklu kapsam ("multi") sözleşmenin parçası; v1 /api/chat'te her çoklu hedef 500 veriyordu.

Kök: `ResolvedTurn.target_scope` / `CureBotConversationContext.last_target_scope` Literal'i "multi"yi tanımıyordu
(`profile_context` çoklu snapshot'ı "multi" kapsamıyla kurar). 500'ü yakalamak değil, tipi düzeltmek.

self/member dışını reddeden ya da varsayan tüketiciler (tam liste, `grep target_scope|Literal["self"` ile):
1. `curebot_intent.ResolvedTurn.target_scope` (Literal) — multi kabul edilir.
2. `curebot_intent.CureBotConversationContext.last_target_scope` (Literal) — multi kabul edilir.
3. `curebot_intent.CureBotIntentPlan.target` + `_resolved_target_scope` — multi'yi "member" diye etiketliyordu; artık "multi".
4. `curebot_intent._subject_label` — multi'yi "seçili aile üyeniz" diyordu; artık çoklu etiket.
5. `budget/baglam.kur` — self/member dışını 422 ile reddeder (fail-closed; bütçe tek kişiliktir).
6. `analytics.SAFE_METADATA_VALUES["target_type"]` — izin listesinde olmayan değer DÜŞER (sızıntı yok).
"""
from types import SimpleNamespace

import pytest
from test_api import login_with_profile

from src.analytics import sanitize_metadata
from src.curebot_intent import (
    CureBotConversationContext, CureBotIntentPlan, ResolvedTurn, _resolved_target_scope, _subject_label,
    fallback_intent_plan,
)
from src.messages import HEDEF_COKLU_ETIKETI


def test_1_resolved_turn_multi_kabul():
    t = ResolvedTurn(target_profile_id="multi:a+b", target_scope="multi", target_resolution_source="message_multi",
                     intent="x", subject="y")
    assert t.target_scope == "multi"


def test_2_konusma_baglami_multi_kabul():
    assert CureBotConversationContext(last_target_scope="multi").last_target_scope == "multi"


@pytest.mark.parametrize("hedef", ["multi", "multi:kendim+anne0001"])
def test_3_niyet_plani_multi_member_sanilmaz(hedef):
    assert _resolved_target_scope(hedef) == "multi"
    assert fallback_intent_plan("ne yiyelim", hedef).target == "multi"
    assert CureBotIntentPlan(intent="meal_recommendation", target="multi").target == "multi"


def test_4_konu_etiketi_coklu():
    assert _subject_label(SimpleNamespace(target_scope="multi", relationship="")) == HEDEF_COKLU_ETIKETI


def test_6_analitik_multi_degerini_duşurur():
    assert sanitize_metadata({"target_type": "multi"}) == {}


@pytest.fixture(autouse=True)
def _llm_yok(monkeypatch):
    async def _akis_yok(*_a, **_k):
        raise RuntimeError("model yok")
        yield

    monkeypatch.setattr("src.routers.chat.langgraph_app.astream", _akis_yok)
    monkeypatch.setattr("src.routers.chat.generate_curebot_natural_answer",
                        lambda *_a, **_k: (_ for _ in ()).throw(TimeoutError("x")))


def _aile(client, telefon):
    login_with_profile(client, telefon, "Coklu Kapsam")
    anne = client.post("/api/family/add", json={"ad": "Fatma", "yas": 48, "cinsiyet": "kadın", "yakinlik": "anne",
                                                "alerjiler": ["yer fıstığı"]}).json()["uye_id"]
    baba = client.post("/api/family/add", json={"ad": "Ahmet", "yas": 52, "cinsiyet": "erkek",
                                                "yakinlik": "baba"}).json()["uye_id"]
    return anne, baba


def test_5_butce_multi_hedefi_422_ile_reddeder(client):
    anne, _ = _aile(client, "5556767001")
    r = client.get("/api/budget/today", params={"kimin_icin": f"multi:kendim+{anne}"})
    assert r.status_code == 422


@pytest.mark.parametrize("mesaj", [
    "Annem fıstık yiyebilir mi?",            # B1: regex yanlış pozitifi (yedek yolda konuşan eklenir)
    "Babam fındık yiyebilir mi?",
    "Babam ve annem fıstık yiyebilir mi?",   # gerçek bağlaçlı çoklu: aynı 500 idi
    "Babama ve anneme fındık verebilir miyim?",
])
def test_b1_http_coklu_hedef_500_vermez_karar_karti_doner(client, mesaj):
    anne, _ = _aile(client, "5556767002")
    r = client.post("/api/chat", json={"mesaj": mesaj, "kimin_icin": "kendim"})
    assert r.status_code == 200, r.text[:300]
    if "nne" in mesaj:  # anne hedefte
        assert anne in r.headers.get("X-CureMenu-Resolved-Target", "")
    if "fıstık" in mesaj and "nne" in mesaj:  # yer fıstığı alerjisi kartı
        assert "Kaçın" in r.text
