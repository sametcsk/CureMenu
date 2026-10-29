"""
CureMenu central LLM configuration.

All modules import model instances and helpers from here so model changes,
fallbacks and response parsing stay consistent across text, vision and fast chat.
"""

import json
import time
from collections.abc import Iterable
from contextvars import ContextVar
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

from src.config import settings
from src.llm_telemetry import extract_usage, gunluk_tavan_kontrol, record_llm_usage
from src.logger import get_logger
from src.privacy.consent import llm_izni_kontrol
from src.privacy.llm_context import llm_payload_maskele

if TYPE_CHECKING:
    from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv()

logger = get_logger(__name__)


def build_llm(model_name: str, temperature: float = 0.7, timeout: float | None = None) -> "ChatGoogleGenerativeAI":
    """Create a Gemini chat model for one role.

    `timeout` ve `max_retries` açıkça verilir; ikisi de kütüphane varsayılanından
    (`None` ve `6`) daraltır, yani sessizce doğru olmazlar. Gerekçe alanların
    yanında, `src/config.py` içinde duruyor. `timeout` verilirse (istek son tarihinin
    kalanı) ayardan küçük olan kullanılır.
    """
    # Ağır içe aktarma (transformers+torch ~6 sn): ilk model kurulumunda yüklenir, uygulama açılışında değil (Görev 38-3).
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=model_name,
        temperature=temperature,
        google_api_key=settings.GOOGLE_API_KEY,
        timeout=min(settings.LLM_TIMEOUT_SECONDS, timeout) if timeout else settings.LLM_TIMEOUT_SECONDS,
        # Son tarih varken kütüphane içi yeniden deneme yok: süreyi aşabilir; geçici hatayı kapı yedek modelle yönetir.
        max_retries=0 if timeout else settings.LLM_MAX_RETRIES,
    )


# Görev 25c: istek başına toplam süre. Sohbet isteği başında kurulur; LLM kapısı kalan süreden uzun
# çağrı açmaz, süre bitince yeni deneme başlatmaz. Kurulmamışsa (diğer uç noktalar) sınır yok.
_ISTEK_SON_TARIHI: ContextVar[float | None] = ContextVar("istek_son_tarihi", default=None)
GECICI_HATA_DENEME = 2  # geçici hatada yedek modelle en fazla 2 ek deneme
_GERI_CEKILME_SN = 0.5  # üstel: 0.5, 1.0
ASGARI_ZAMAN_ASIMI_SN = 10.0  # Gemini API alt sınırı: daha kısa `timeout` 400 INVALID_ARGUMENT ("Minimum allowed deadline is 10s") döner
_GECICI_DESEN = ("503", "504", "429", "unavailable", "resource_exhausted", "deadline", "timed out", "timeout", "overloaded")


class LLMSureAsimi(TimeoutError):
    """İsteğin toplam süresi doldu; yeni model denemesi başlatılmadı."""


def istek_suresi_baslat(saniye: float):
    """İstek son tarihini kurar; dönen belirteç `istek_suresi_bitir` ile geri alınır."""
    return _ISTEK_SON_TARIHI.set(time.monotonic() + saniye)


def istek_suresi_bitir(belirtec) -> None:
    _ISTEK_SON_TARIHI.reset(belirtec)


def kalan_sure() -> float | None:
    son = _ISTEK_SON_TARIHI.get()
    return None if son is None else son - time.monotonic()


def gecici_hata_mi(error: BaseException) -> bool:
    """Sağlayıcının geçici hatası: 503/504/429, aşırı yük, zaman aşımı. Bunlarda yedek modele geçilir."""
    if isinstance(error, TimeoutError):
        return True
    metin = f"{type(error).__name__} {error}".lower()
    return any(parca in metin for parca in _GECICI_DESEN)


# Rol başına paylaşılan modeller ilk erişimde kurulur (PEP 562): açılışta langchain_google_genai/transformers/torch
# yüklenmesin (Görev 38-3). `from src.llm import llm` ve `src.llm.llm` aynen çalışır; kurulunca modül özniteliği olur.
_ROL_MODELLERI: dict[str, tuple[str, float]] = {
    "llm": ("text_model_name", 0.7),
    "vision_llm": ("GEMINI_VISION_MODEL", 0.2),
    "fast_llm": ("GEMINI_FAST_MODEL", 0.4),
    "eval_llm": ("GEMINI_EVAL_MODEL", 0.0),
}


def __getattr__(ad: str):
    if ad in _ROL_MODELLERI:
        ayar, sicaklik = _ROL_MODELLERI[ad]
        model = build_llm(getattr(settings, ayar), temperature=sicaklik)
        globals()[ad] = model
        return model
    raise AttributeError(f"module {__name__!r} has no attribute {ad!r}")


def _model_not_found(error: Exception) -> bool:
    text = str(error).lower()
    return (
        "not_found" in text
        or "404" in text
        or ("model" in text and "not found" in text)
        or ("not supported" in text and "generatecontent" in text)
    )


def _dedupe(values: Iterable[str]) -> list[str]:
    result: list[str] = []
    for value in values:
        if value and value not in result:
            result.append(value)
    return result


class StructuredOutputError(ValueError):
    """Model yanıt verdi ama `response_schema`'ya uymadı.

    Yedek modele geçiş sebebi değildir (o yalnız "model yok" içindir): çağıranın
    ≤2 turluk onarım döngüsüne gider, sonra fail-closed. Mesaj model çıktısı taşımaz.
    """


def invoke_with_model_fallback(
    payload,
    *,
    preferred_model: str | None = None,
    fallback_models: Iterable[str] | None = None,
    temperature: float = 0.7,
    tools: Iterable[Any] | None = None,
    response_schema: type[BaseModel] | None = None,
):
    """
    Invoke Gemini and transparently retry with configured fallbacks when a model
    has been deprecated or disabled by the provider, or (Görev 25c) when it fails
    transiently (503/504/429/timeout): exponential backoff, then the next model,
    at most `GECICI_HATA_DENEME` extra attempts and never past the request deadline.
    Consent is re-checked before EVERY attempt; every attempt gets the same masked payload.

    With `tools`, the model is bound to them and the returned AIMessage may carry
    `.tool_calls` instead of text -- callers running a tool loop must read that
    attribute rather than `parse_llm_response`, which only reads `.content`.

    With `response_schema` (G4), Gemini's JSON-schema mode is used and the return
    value is a validated instance of that Pydantic model, never an AIMessage. Usage
    is still recorded from the raw message; a schema mismatch raises
    `StructuredOutputError` without trying the next model.
    """
    if tools and response_schema is not None:
        raise ValueError("tools and response_schema cannot be combined")
    llm_izni_kontrol()  # KVKK (Görev 21c): yurt dışı rızası yoksa model ÇAĞRILMAZ, istemci bile kurulmaz
    gunluk_tavan_kontrol()  # Görev 28-2: günlük harcama tavanı aşıldıysa model ÇAĞRILMAZ (v1, v2, plan, görüntü: hepsi bu kapıdan geçer)
    payload = llm_payload_maskele(payload)  # KVKK: tek çıkış kapısı; yalnız LLM'e giden kopya maskelenir
    models = _dedupe(
        [
            preferred_model or settings.text_model_name,
            *(fallback_models or settings.model_fallback_list),
        ]
    )
    last_error: Exception | None = None
    image_count = _count_images(payload)
    retry = 0
    gecici = 0

    for model_name in models:
        kalan = kalan_sure()
        if kalan is not None and kalan <= 1.0:
            raise LLMSureAsimi("istek süresi doldu") from last_error
        llm_izni_kontrol()  # her denemede: rıza istek ortasında geri alınmışsa yedek model de çağrılmaz
        started = time.perf_counter()
        try:
            client = build_llm(model_name, temperature=temperature, **({"timeout": max(kalan, ASGARI_ZAMAN_ASIMI_SN)} if kalan is not None else {}))
            if tools:
                client = client.bind_tools(list(tools))
            if response_schema is not None:
                client = client.with_structured_output(gemini_semasi(response_schema), method="json_schema",
                                                       include_raw=True)
            response = client.invoke(payload)
            raw = response.get("raw") if response_schema is not None else response
            record_llm_usage(
                model=model_name,
                latency_ms=int((time.perf_counter() - started) * 1000),
                success=True,
                retry_count=retry,
                image_count=image_count,
                **extract_usage(raw),
            )
            return response if response_schema is None else _yapisal_sonuc(response, response_schema, model_name)
        except StructuredOutputError:
            raise  # kullanım yukarıda başarıyla kaydedildi; ikinci (başarısız) kayıt yazılmaz
        except Exception as error:
            last_error = error
            if _model_not_found(error):
                retry += 1
                logger.warning("Gemini model unavailable, trying fallback: %s", model_name)
                continue
            record_llm_usage(
                model=model_name,
                latency_ms=int((time.perf_counter() - started) * 1000),
                success=False,
                retry_count=retry,
                image_count=image_count,
            )
            if not (gecici_hata_mi(error) and gecici < GECICI_HATA_DENEME):
                raise
            bekle = _GERI_CEKILME_SN * (2 ** gecici)
            kalan = kalan_sure()
            if kalan is not None:
                bekle = min(bekle, max(0.0, kalan - 1.0))
            gecici += 1
            retry += 1
            logger.warning("event=llm_transient_fallback attempt=%s error_type=%s", gecici, type(error).__name__)
            time.sleep(bekle)

    record_llm_usage(model=models[-1] if models else "", success=False, retry_count=retry, image_count=image_count)
    assert last_error is not None
    raise last_error


# Gemini json_schema modunun kabul ettiği anahtarlar. Gerçek API (27.09.2026 elle doğrulama) pydantic'in
# ham şemasını ($defs/$ref, maxLength/minLength/maxItems, default, title) 400 INVALID_ARGUMENT ile reddetti.
_GEMINI_SEMA_ANAHTARLARI = frozenset({"type", "properties", "required", "items", "enum", "description"})


def _duz_sema(sema: dict, tanimlar: dict) -> dict:
    if "$ref" in sema:
        return _duz_sema(tanimlar[sema["$ref"].rsplit("/", 1)[-1]], tanimlar)
    if bilesik := {"anyOf", "oneOf", "allOf"} & set(sema):
        # Sessizce silinirse alan tipsiz kalır (Optional[...]): şema yazılırken açık hata.
        raise ValueError(f"Gemini şemasında desteklenmeyen bileşik tip: {sorted(bilesik)}")
    duz = {k: v for k, v in sema.items() if k in _GEMINI_SEMA_ANAHTARLARI}
    if "const" in sema:
        duz["enum"] = [sema["const"]]
    if "properties" in duz:
        duz["properties"] = {k: _duz_sema(v, tanimlar) for k, v in duz["properties"].items()}
    if "items" in duz:
        duz["items"] = _duz_sema(duz["items"], tanimlar)
    return duz


@lru_cache(maxsize=32)
def _gemini_semasi_onbellek(response_schema: type[BaseModel]) -> str:
    ham = response_schema.model_json_schema()
    return json.dumps(_duz_sema(ham, ham.get("$defs", {})), ensure_ascii=False)


def gemini_semasi(response_schema: type[BaseModel]) -> dict:
    """Pydantic modelinin Gemini'nin kabul ettiği düz JSON şeması (inline, yalnız izinli anahtarlar).

    Uzunluk/adet sınırları şemadan düşer ama kaybolmaz: yanıt `_yapisal_sonuc`'ta aynı pydantic
    modeliyle doğrulanır, uymayan yanıt StructuredOutputError'dır.
    """
    return json.loads(_gemini_semasi_onbellek(response_schema))


def _yapisal_sonuc(response: dict, response_schema: type[BaseModel], model_name: str) -> BaseModel:
    parsed = response.get("parsed")
    sonuc = None
    if response.get("parsing_error") is None and parsed is not None:
        try:
            sonuc = response_schema.model_validate(parsed)
        except ValidationError:
            sonuc = None
    if sonuc is None:
        # Zero-PHI: model çıktısı ve doğrulama metni loga yazılmaz, yalnız şema adı.
        logger.warning("event=llm_schema_error schema=%s model=%s", response_schema.__name__, model_name)
        raise StructuredOutputError(f"{response_schema.__name__} şemasına uymayan model yanıtı")
    return sonuc


def _count_images(payload: Any) -> int:
    """Count image_url parts in a chat payload (0 for plain-text prompts)."""
    def _scan(content: Any) -> int:
        if isinstance(content, list):
            return sum(
                1 for part in content
                if isinstance(part, dict) and part.get("type") == "image_url"
            )
        return 0

    try:
        messages = payload.to_messages() if hasattr(payload, "to_messages") else payload
        if isinstance(messages, (list, tuple)):
            total = 0
            for message in messages:
                content = message.get("content") if isinstance(message, dict) else getattr(message, "content", None)
                total += _scan(content)
            return total
    except Exception:
        return 0
    return 0


def parse_llm_response(response) -> str:
    """
    Gemini sometimes returns a list instead of a string.
    Always return a clean string.
    """
    content = response.content
    if isinstance(content, list):
        content = " ".join(
            str(item.get("text", item)) if isinstance(item, dict) else str(item)
            for item in content
        )
    return str(content).strip()
