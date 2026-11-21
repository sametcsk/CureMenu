"""Görev 84 A1-2: haftalık plan üretimi — şema, çıktı sınırı, sağlam ayrıştırma, tam bir onarım (Zeynep 503 kök nedenleri).

Test verisi uydurmadır; gerçek sağlık verisi yok.
"""

import json
from unittest.mock import patch

import pytest

from src import llm as llm_modulu
from src import nodes
from src.llm import StructuredOutputError, gemini_semasi, json_ayikla
from src.models import PlanTaslagi


def _ogun(ad):
    return {"name": ad, "ingredients": ["yulaf"]}


def _gun(ad="Pazartesi"):
    return {
        "day": ad, "breakfast": "Yulaf", "lunch": "Mercimek", "dinner": "Sebze",
        "snacks": [], "notes": [],
        "meal_details": {"breakfast": _ogun("Yulaf"), "lunch": _ogun("Mercimek"), "dinner": _ogun("Sebze")},
        "snack_details": [],
    }


def _taslak():
    return PlanTaslagi.model_validate(
        {"days": [_gun()], "summary": "Dengeli bir hafta.", "warnings": [], "confidence": {"medical_risk": 0.1}}
    )


def _uret():
    return nodes.haftalik_plan_olustur("kisit yok", "geri bildirim yok", False, "balanced", [], [])


# --- (2) çıktı sınırı -------------------------------------------------------

def test_evren_istek_govdesi_max_tokens_tasir():
    model = llm_modulu._EvrenChatModel("m", 0.5, 30.0, max_tokens=4096)
    assert model._istek_govdesi("merhaba")["max_tokens"] == 4096


def test_evren_yapisal_sarmalayici_max_tokens_korur():
    model = llm_modulu._EvrenChatModel("m", 0.5, 30.0, max_tokens=4096)
    sarmal = model.with_structured_output(gemini_semasi(PlanTaslagi))
    assert sarmal._model._istek_govdesi("merhaba")["max_tokens"] == 4096


def test_evren_max_tokens_verilmezse_govdede_yok():
    assert "max_tokens" not in llm_modulu._EvrenChatModel("m", 0.5, 30.0)._istek_govdesi("merhaba")


# --- (3) sağlam ayrıştırma --------------------------------------------------

@pytest.mark.parametrize("metin", [
    '{"a": 1}',
    '```json\n{"a": 1}\n```',
    'İşte plan:\n```json\n{"a": 1}\n```\nAfiyet olsun.',
    'Plan hazır {"a": 1} bitti.',
])
def test_json_ayikla_cit_ve_onsoz_toleransi(metin):
    assert json_ayikla(metin) == {"a": 1}


@pytest.mark.parametrize("metin", ["", "json yok", '{"a": 1', "[1, 2]"])
def test_json_ayikla_bozuk_girdi_deger_hatasi(metin):
    with pytest.raises(ValueError):
        json_ayikla(metin)


# --- şema Gemini ve EVREN'de kabul edilir -----------------------------------

def test_plan_semasi_gemini_ve_evren_icin_uygun():
    sema = gemini_semasi(PlanTaslagi)
    gun = sema["properties"]["days"]["items"]["properties"]
    assert set(gun["meal_details"]["properties"]) == {"breakfast", "lunch", "dinner"}
    strict = llm_modulu._openai_strict_schema(sema)
    assert strict["additionalProperties"] is False


# --- (1) response_schema + max_tokens geçer ---------------------------------

def test_serbest_plan_yolu_sema_ve_max_tokens_ile_cagrilir():
    with patch.object(nodes, "invoke_with_model_fallback", return_value=_taslak()) as cagri:
        plan = _uret()
    assert cagri.call_count == 1
    assert cagri.call_args.kwargs["response_schema"] is PlanTaslagi
    assert cagri.call_args.kwargs["max_tokens"] >= 4096
    assert plan["days"][0]["day"] == "Pazartesi"
    assert plan["days"][0]["meal_details"]["lunch"]["name"] == "Mercimek"


# --- (4) tam bir onarım denemesi --------------------------------------------

def test_bozuk_format_tam_bir_kez_onarilir():
    with patch.object(nodes, "invoke_with_model_fallback", side_effect=[StructuredOutputError("x"), _taslak()]) as cagri:
        plan = _uret()
    assert cagri.call_count == 2
    assert plan["summary"] == "Dengeli bir hafta."
    # onarım istemi ilk istemden farklı ve biçim talimatı içerir; sağlık verisi/ham çıktı eklenmez
    ilk, ikinci = (c.args[0] for c in cagri.call_args_list)
    assert ikinci != ilk and "JSON" in ikinci


def test_onarim_da_bozuksa_runtime_error_ve_ikiden_fazla_cagri_yok():
    with patch.object(nodes, "invoke_with_model_fallback", side_effect=StructuredOutputError("x")) as cagri:
        with pytest.raises(RuntimeError, match="Plan format validation failed"):
            _uret()
    assert cagri.call_count == 2


def test_saglayici_hatasi_onarim_denemesi_tetiklemez():
    with patch.object(nodes, "invoke_with_model_fallback", side_effect=TimeoutError("sağlayıcı")) as cagri:
        with pytest.raises(TimeoutError):
            _uret()
    assert cagri.call_count == 1


def test_evren_sarmalayici_citli_yaniti_ayristirir():
    model = llm_modulu._EvrenChatModel("m", 0.5, 30.0)
    sarmal = model.with_structured_output(gemini_semasi(PlanTaslagi))
    from langchain_core.messages import AIMessage

    metin = "```json\n" + json.dumps({"days": [_gun()], "summary": "s", "warnings": [], "confidence": {"medical_risk": 0.1}}) + "\n```"
    with patch.object(llm_modulu._EvrenChatModel, "invoke", return_value=AIMessage(content=metin)):
        sonuc = sarmal.invoke("x")
    assert sonuc["parsing_error"] is None and sonuc["parsed"]["summary"] == "s"
