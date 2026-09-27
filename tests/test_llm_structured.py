"""G4: invoke_with_model_fallback(response_schema=...) — yapısal çıktı aynı fallback + kullanım zincirinde."""
import json
from typing import Literal

import pytest
from pydantic import BaseModel, Field

import src.llm as llm
from src.database import get_connection
from src.llm_telemetry import set_llm_context


class _Sema(BaseModel):
    ad: str


class _Ham:
    usage_metadata = {"input_tokens": 40, "output_tokens": 10, "total_tokens": 50}
    content = ""


class _Yapisal:
    def __init__(self, sonuc, hata=None):
        self.sonuc, self.hata = sonuc, hata

    def invoke(self, payload):
        if self.hata:
            raise self.hata
        return self.sonuc


class _Model:
    def __init__(self, yapisal):
        self.yapisal = yapisal
        self.cagri = None

    def with_structured_output(self, schema, method=None, include_raw=False):
        self.cagri = (schema, method, include_raw)
        return self.yapisal


def _satirlar():
    with get_connection(None) as conn:
        return conn.execute("SELECT success, retry_count, input_tokens FROM llm_usage").fetchall()


def test_gecerli_yanit_pydantic_nesnesi_doner_ve_kullanim_kaydedilir(test_db_path, monkeypatch):
    model = _Model(_Yapisal({"raw": _Ham(), "parsed": {"ad": "süt"}, "parsing_error": None}))
    monkeypatch.setattr(llm, "build_llm", lambda name, temperature=0.7: model)
    set_llm_context(feature="menu_analysis", account_id="u1")
    sonuc = llm.invoke_with_model_fallback("x", response_schema=_Sema)
    assert sonuc == _Sema(ad="süt")
    assert model.cagri == (llm.gemini_semasi(_Sema), "json_schema", True)
    assert [tuple(r) for r in _satirlar()] == [(1, 0, 40)]


class _Ic(BaseModel):
    sinif: Literal["a", "b"]
    etiket: Literal["sabit"] = "sabit"


class _Dis(BaseModel):
    ogeler: list[_Ic] = Field(default_factory=list, max_length=3)
    ad: str = Field(..., min_length=1, max_length=5, description="ad")


def test_gemini_semasi_duz_ve_desteklenen_anahtarlarla_sinirli():
    """Gerçek Gemini (27.09 elle doğrulama) $defs/$ref, maxLength/minLength/maxItems, default, title
    içeren şemayı 400 INVALID_ARGUMENT ile reddetti. Gemini'ye düz şema gider; sınırları pydantic uygular."""
    sema = llm.gemini_semasi(_Dis)
    metin = json.dumps(sema)
    for yasak in ("$ref", "$defs", "maxLength", "minLength", "maxItems", "default", "title", "const"):
        assert yasak not in metin, yasak
    assert sema["properties"]["ogeler"]["items"]["properties"]["sinif"]["enum"] == ["a", "b"]
    assert sema["properties"]["ogeler"]["items"]["properties"]["etiket"]["enum"] == ["sabit"]
    assert sema["required"] == ["ad"]


def test_gemini_semasi_bilesik_tipi_sessizce_silmez():
    class _Opsiyonel(BaseModel):
        not_: str | None = None

    with pytest.raises(ValueError):
        llm.gemini_semasi(_Opsiyonel)


def test_mevcut_yapisal_semalar_duzlesir():
    from src.models import MenuAnalizi, MufettisKarari

    for sema in (MenuAnalizi, MufettisKarari):
        assert "$ref" not in json.dumps(llm.gemini_semasi(sema))


@pytest.mark.parametrize("parsed", [{"ad": "cok-uzun-ad"}, {"ad": "x", "ogeler": [{"sinif": "c"}]}, "metin"])
def test_pydantic_sinirlari_yanit_uzerinde_uygulanir(test_db_path, monkeypatch, parsed):
    model = _Model(_Yapisal({"raw": _Ham(), "parsed": parsed, "parsing_error": None}))
    monkeypatch.setattr(llm, "build_llm", lambda name, temperature=0.7: model)
    with pytest.raises(llm.StructuredOutputError):
        llm.invoke_with_model_fallback("x", response_schema=_Dis)


def test_model_yoksa_yedek_modele_gecer(test_db_path, monkeypatch):
    modeller = iter([
        _Model(_Yapisal(None, hata=RuntimeError("404 model not_found"))),
        _Model(_Yapisal({"raw": _Ham(), "parsed": {"ad": "a"}, "parsing_error": None})),
    ])
    monkeypatch.setattr(llm, "build_llm", lambda name, temperature=0.7: next(modeller))
    assert llm.invoke_with_model_fallback("x", response_schema=_Sema, fallback_models=["yedek"]).ad == "a"
    assert [tuple(r) for r in _satirlar()] == [(1, 1, 40)]


@pytest.mark.parametrize("yanit", [
    {"raw": _Ham(), "parsed": None, "parsing_error": ValueError("gizli menü metni")},
    {"raw": _Ham(), "parsed": None, "parsing_error": None},
])
def test_sema_hatasi_yedege_gecmez_ve_icerik_sizdirmaz(test_db_path, monkeypatch, caplog, yanit):
    kurulan = []

    def build(name, temperature=0.7):
        kurulan.append(name)
        return _Model(_Yapisal(yanit))

    monkeypatch.setattr(llm, "build_llm", build)
    with pytest.raises(llm.StructuredOutputError) as hata:
        llm.invoke_with_model_fallback("x", response_schema=_Sema, fallback_models=["yedek"])
    assert isinstance(hata.value, ValueError)
    assert len(kurulan) == 1, "şema hatası yedek modele geçiş sebebi değildir"
    assert "gizli" not in str(hata.value) and "gizli" not in caplog.text
    assert [tuple(r) for r in _satirlar()] == [(1, 0, 40)], "tek kayıt: tokenler harcandı"


def test_tools_ile_birlikte_verilemez():
    with pytest.raises(ValueError):
        llm.invoke_with_model_fallback("x", tools=[object()], response_schema=_Sema)
