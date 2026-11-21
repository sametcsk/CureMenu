"""Görev 84 A1-2 (kontrol 3): çıktı sınırında KESİLEN yanıt bozuk JSON gibi onarıma gitmez; ayrı hata, onarım yok."""

from unittest.mock import patch

import pytest
from langchain_core.messages import AIMessage

from src import llm as llm_modulu
from src import nodes
from src.llm import CiktiKesildiError, StructuredOutputError
from src.models import PlanTaslagi


def _kesik_yanit(finish):
    """Şemalı çağrının ham sonucu: yanıt ortada kesildi, ayrıştırma başarısız."""
    return {"raw": AIMessage(content='{"days": [{"day": "Pazar', response_metadata={"finish_reason": finish}),
            "parsed": None, "parsing_error": ValueError("kesik")}


class _Model:
    def __init__(self, yanit):
        self.yanit, self.n = yanit, 0

    def with_structured_output(self, *a, **k):
        return self

    def invoke(self, payload):
        self.n += 1
        return self.yanit


@pytest.mark.parametrize("finish", ["length", "MAX_TOKENS", "max_tokens"])
def test_kesilme_ayri_hata_ve_tek_cagri(finish, monkeypatch):
    model = _Model(_kesik_yanit(finish))
    monkeypatch.setattr(llm_modulu, "build_llm", lambda *a, **k: model)
    with pytest.raises(CiktiKesildiError):
        llm_modulu.invoke_with_model_fallback("x", response_schema=PlanTaslagi, max_tokens=100)
    assert model.n == 1  # yedek modele de geçilmez


def test_kesilme_yapisal_hata_degildir():
    assert not issubclass(CiktiKesildiError, StructuredOutputError) and not issubclass(CiktiKesildiError, ValueError)


def test_evren_finish_reason_yanit_metasinda_tasinir():
    model = llm_modulu._EvrenChatModel("m", 0.5, 30.0)
    mesaj = model._yanittan_mesaj({"choices": [{"message": {"content": "{"}, "finish_reason": "length"}], "usage": {}})
    assert mesaj.response_metadata["finish_reason"] == "length"


def test_kesilmede_plan_onarim_denemez():
    with patch.object(nodes, "invoke_with_model_fallback", side_effect=CiktiKesildiError("kesildi")) as cagri:
        with pytest.raises(CiktiKesildiError):
            nodes.haftalik_plan_olustur("kisit yok", "yok", False, "balanced", [], [])
    assert cagri.call_count == 1


def test_normal_bitis_kesilme_sayilmaz(monkeypatch):
    ok = {"raw": AIMessage(content="{}", response_metadata={"finish_reason": "STOP"}), "parsed": None,
          "parsing_error": ValueError("sema")}
    model = _Model(ok)
    monkeypatch.setattr(llm_modulu, "build_llm", lambda *a, **k: model)
    with pytest.raises(StructuredOutputError):  # kesilme değil → yapısal hata (onarım yolu)
        llm_modulu.invoke_with_model_fallback("x", response_schema=PlanTaslagi)
