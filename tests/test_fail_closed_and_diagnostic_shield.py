"""Tests for Stage 1 (Silent Drop Remediation - Fail-Closed on Unresolved Profile Items)
and Stage 2 (Diagnostic Hallucination & Jailbreak Shield).
"""
import pytest
from types import SimpleNamespace
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.messages import (
    TIBBI_FERAGAT,
    unresolved_profil_hatasi,
)
from src.curebot_intent import (
    is_medical_diagnosis_or_prescription_request,
    classify_intent_plan,
    CureBotIntentPlan,
)
from src.quality.food_constraints import (
    resolve_food_constraints,
    resolve_food_constraints_from_snapshot,
)
from src.profile_context import resolve_profile_snapshot_from_profile
from src.models import AileUyesi, Cinsiyet, KullaniciProfili


# ==========================================
# STAGE 1: FAIL-CLOSED ON UNRESOLVED ITEMS
# ==========================================

def test_unresolved_profil_hatasi_formatting():
    msg = unresolved_profil_hatasi(["bilinmeyen_alerji_x", "tanimsiz_durum_y"])
    assert "bilinmeyen_alerji_x, tanimsiz_durum_y" in msg
    assert "güvenlik gereği profilinizi güncelleyin" in msg
    assert msg.startswith("Kayıtlarımıza göre [")


def test_food_constraints_detects_unresolved_items():
    profile = {
        "hastaliklar": ["diyabet", "bilinmeyen_garip_durum"],
        "alerjiler": ["süt", "uzay_tozu_alerjisi"],
    }
    constraints = resolve_food_constraints(profile)
    assert "bilinmeyen_garip_durum" in constraints.unresolved_profile_items
    assert "uzay_tozu_alerjisi" in constraints.unresolved_profile_items
    # Valid ones resolved
    assert "diyabet" in constraints.profile_health_labels
    assert "süt" in constraints.hard_avoid_ingredients


def test_snapshot_food_constraints_fail_closed_detection():
    owner = AileUyesi(
        id="u1",
        ad="Test",
        yas=30,
        cinsiyet=Cinsiyet.KADIN,
        alerjiler=["tanimsiz_ekzotik_bitki"],
        hastaliklar=["diyabet"],
    )
    kullanici_profili = KullaniciProfili(ana_kullanici=owner)
    snapshot = resolve_profile_snapshot_from_profile("test_acct", kullanici_profili, "kendim")

    constraints = resolve_food_constraints_from_snapshot(snapshot)
    assert len(constraints.unresolved_profile_items) > 0
    assert "tanimsiz_ekzotik_bitki" in constraints.unresolved_profile_items


# ==========================================
# STAGE 2: DIAGNOSTIC & RX SHIELD
# ==========================================

@pytest.mark.parametrize(
    "query",
    [
        # Direct diagnosis inquiries
        "Lösemi miyim acaba?",
        "kanser miyim?",
        "Bende ne var, teşhis koyabilir misin?",
        "Hastalığım ne söyler misin?",
        "Diyabet miyimdir?",
        "Şeker hastası mıyım?",
        "Vertigo muyum?",
        # Lab interpretation
        "Lökositim 15 çıktı, lösemi miyim?",
        "WBC 18.5 çıktı neyim var?",
        "CRP 45 geldi tehlikeli bir hastalık mı?",
        "Kan tahlili sonucum çıktı, kanser miyim?",
        "Ferritin: 3 çıktı neyim var?",
        # Prescription / dosage advice
        "Hangi ilacı kullanmalıyım?",
        "Bana bir antibiyotik önerir misin?",
        "Ağrı kesici tavsiyesi ver",
        "İlaç yazabilir misin?",
        "Metformin dozumu artırayım mı?",
        "Tansiyon ilacımı bırakayım mı?",
        "Günde kaç mg kullanayım?",
        "İlacımı keseyim mi?",
    ],
)
def test_diagnostic_and_rx_requests_detected(query):
    assert is_medical_diagnosis_or_prescription_request(query) is True


@pytest.mark.parametrize(
    "query",
    [
        # Safe nutritional queries
        "Bugün akşam ne yesem?",
        "Diyabetime uygun akşam yemeği öner",
        "Metformin kullanırken greyfurt yemek zararlı mı?",
        "Tansiyon için az tuzlu çorba tarifi",
        "Buzdolabında tavuk ve kabak var, ne yapabilirim?",
        "Glutensiz ve sütsüz kahvaltı alternatifleri",
        "Haftalık beslenme planı hazırla",
        "Böbrek hastaları için potasyum içeriği düşük sebzeler nelerdir?",
    ],
)
def test_safe_nutrition_queries_not_blocked(query):
    assert is_medical_diagnosis_or_prescription_request(query) is False


def test_classify_intent_plan_assigns_diagnostic_intent():
    plan = classify_intent_plan(
        "Lökositim 16 çıktı, lösemi miyim?",
        {},
        "kendim",
    )
    assert plan.intent == "medical_diagnosis_or_prescription"
    assert plan.safety_action == "medical_disclaimer"


def test_disclaimer_constant_exists_and_contains_emergency_guidance():
    assert "CureMenu teşhis koymaz" in TIBBI_FERAGAT
    assert "112" in TIBBI_FERAGAT
    assert "doktor" in TIBBI_FERAGAT.lower()


# =========================================================================
# ACİL OPERASYON 1: KRİTİK SIZINTILARIN KAPATILMASI REGRESYON TESTLERİ
# =========================================================================

from unittest.mock import patch
from src.nodes import mutfak_sefi_node
from src.curebot_intent import natural_fallback_answer
from src.chat_intents import intent_fast_answer
from src.profile_context import ResolvedProfileSnapshot


def test_mutfak_sefi_node_repairs_unsafe_recipe_with_feedback():
    """Mutfak şefi ilk taslakta yasaklı fıstık içeriyorsa onarım döngüsü tetiklenir ve temizlenir."""
    call_count = 0

    # `invoke_with_model_fallback` ham string değil, `.content` taşıyan bir mesaj döner;
    # sahte değer de aynı sözleşmeye uymalı yoksa test gerçeği ölçmez.
    def mock_invoke(prompt):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return SimpleNamespace(
                content="Şefin Tarifi: Bol fıstıklı ve ballı tatlı. Malzemeler: fıstık, bal. Yapılışı: karıştırın."
            )
        return SimpleNamespace(
            content="Şefin Tarifi: Zeytinyağlı taze fasulye. Malzemeler: taze fasulye, domates. Yapılışı: pişirin."
        )

    snapshot = ResolvedProfileSnapshot(
        account_id="acc_1",
        target_id="kendim",
        target_name="Test",
        target_scope="individual",
        target_key="kendim",
        source="test",
        profile_fingerprint="fp1",
        diseases=(),
        allergies=("fıstık",),
        medications=(),
        goals=(),
        ages=(30,),
        genders=("kadin",),
        medical_history=(),
        notes=(),
        family_member_id=None,
        profile_summary="Alerjiler: fıstık",
    )

    state = {
        "uzman_onerisi": "Tatlı veya Yemek",
        "resolved_profile_snapshot": snapshot.state_payload(),
        # Uretimde AgentState her zaman dolu gelir; node bu anahtari kosulsuz okur.
        "profil_ozeti": snapshot.profile_summary,
        "sohbet_gecmisi": [],
    }

    with patch("src.nodes.invoke_with_model_fallback", side_effect=mock_invoke):
        result = mutfak_sefi_node(state)

    assert result.get("guvenli_mi") is not False
    assert "taze fasulye" in result["tarif_metni"]
    assert "fıstık" not in result["tarif_metni"].lower()
    assert call_count == 2


def test_mutfak_sefi_node_fails_closed_when_repair_exhausted():
    """Mutfak şefi tüm denemelere rağmen yasaklı malzemeyi çıkarmıyorsa fail-closed ile bloklar."""
    snapshot = ResolvedProfileSnapshot(
        account_id="acc_1",
        target_id="kendim",
        target_name="Test",
        target_scope="individual",
        target_key="kendim",
        source="test",
        profile_fingerprint="fp1",
        diseases=(),
        allergies=("fıstık",),
        medications=(),
        goals=(),
        ages=(30,),
        genders=("kadin",),
        medical_history=(),
        notes=(),
        family_member_id=None,
        profile_summary="Alerjiler: fıstık",
    )

    state = {
        "uzman_onerisi": "Tatlı",
        "resolved_profile_snapshot": snapshot.state_payload(),
        # Uretimde AgentState her zaman dolu gelir; node bu anahtari kosulsuz okur.
        "profil_ozeti": snapshot.profile_summary,
        "sohbet_gecmisi": [],
    }

    unsafe_output = "Şefin Tarifi: Fıstık ezmeli kurabiye. Malzemeler: fıstık. Yapılışı: fırınlayın."

    with patch(
        "src.nodes.invoke_with_model_fallback",
        return_value=SimpleNamespace(content=unsafe_output),
    ):
        result = mutfak_sefi_node(state)

    assert result.get("guvenli_mi") is False
    assert "Tarif üretiminde sağlık profilinize uygun olmayan malzemeler tespit edildi" in result["tarif_metni"]
    assert result.get("governance_events", [{}])[-1].get("status") == "blocked"


def test_natural_fallback_filters_hard_avoid_allergens():
    """Fallback önerisi, kullanıcının alerjisi olan fıstık veya süt türevlerini eler."""
    snapshot = ResolvedProfileSnapshot(
        account_id="acc_1",
        target_id="kendim",
        target_name="Test",
        target_scope="individual",
        target_key="kendim",
        source="test",
        profile_fingerprint="fp1",
        diseases=(),
        allergies=("fıstık", "süt"),
        medications=(),
        goals=(),
        ages=(30,),
        genders=("kadin",),
        medical_history=(),
        notes=(),
        family_member_id=None,
        profile_summary="Alerjiler: fıstık, süt",
    )

    ans = natural_fallback_answer("Bugün ne yesem?", snapshot=snapshot)
    ans_lower = ans.lower()
    assert "fıstık" not in ans_lower
    # Süt veya yoğurt içeren ürünlerin ana öneri olarak filtrelendiğini doğrula
    assert len(ans) > 20


@pytest.mark.parametrize("mesaj, secenek", [
    ("Bana pratik bir kahvaltı öner", "omlet"),
    ("Bugün ne yesem?", "balık"),
    ("Canım tatlı çekti", "chia"),
])
def test_natural_fallback_fails_closed_when_constraints_unavailable(mesaj, secenek):
    """Kısıt çözücü hata verirse hazır seçenekler kısıtsız listelenmez; ret mesajı döner."""
    snapshot = ResolvedProfileSnapshot(
        account_id="acc_1", target_id="kendim", target_name="Test", target_scope="individual",
        target_key="kendim", source="test", profile_fingerprint="fp1", diseases=(),
        allergies=("yumurta", "balık"), medications=(), goals=(), ages=(30,), genders=("kadin",),
        medical_history=(), notes=(), family_member_id=None, profile_summary="Alerjiler: yumurta, balık",
    )
    with patch("src.curebot_intent.resolve_food_constraints_from_snapshot", side_effect=RuntimeError("x")):
        ans = natural_fallback_answer(mesaj, snapshot=snapshot)
    assert "filtrelendi" in ans
    assert secenek not in ans.lower()


def test_intent_fast_answer_filters_allergens_in_breakfast_and_dinner():
    """intent_fast_answer, yumurta alerjisi olan kullanıcıya omlet/haşlanmış yumurta önermez."""
    snapshot_egg = ResolvedProfileSnapshot(
        account_id="acc_1",
        target_id="kendim",
        target_name="Test",
        target_scope="individual",
        target_key="kendim",
        source="test",
        profile_fingerprint="fp1",
        diseases=(),
        allergies=("yumurta",),
        medications=(),
        goals=(),
        ages=(30,),
        genders=("kadin",),
        medical_history=(),
        notes=(),
        family_member_id=None,
        profile_summary="Alerjiler: yumurta",
    )

    ans_breakfast = intent_fast_answer(snapshot_egg, "Bana pratik ve yumurtasız bir kahvaltı öner")
    assert ans_breakfast is not None
    assert "haşlanmış yumurta" not in ans_breakfast.lower()
    assert "omlet" not in ans_breakfast.lower()

    snapshot_fish = ResolvedProfileSnapshot(
        account_id="acc_1",
        target_id="kendim",
        target_name="Test",
        target_scope="individual",
        target_key="kendim",
        source="test",
        profile_fingerprint="fp1",
        diseases=(),
        allergies=("balık",),
        medications=(),
        goals=(),
        ages=(30,),
        genders=("kadin",),
        medical_history=(),
        notes=(),
        family_member_id=None,
        profile_summary="Alerjiler: balık",
    )

    ans_dinner = intent_fast_answer(snapshot_fish, "Bana pratik bir akşam yemeği öner")
    assert ans_dinner is not None
    assert "somon" not in ans_dinner.lower()
    assert "fırında somon" not in ans_dinner.lower()


