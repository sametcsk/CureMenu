"""CureBot v2 testleri için sahte Gemini istemcisi (gerçek ağ YOK).

`src.llm.build_llm` yerine geçer; böylece `invoke_with_model_fallback` (rıza kapısı + maskeleme + yedek model)
GERÇEK çalışır, yalnız istemci sahtedir. Kuyruk öğeleri: str → düz metin; ("arac", ad, argüman) → araç çağrısı;
dict → yapılandırılmış çıktı (mod etiketi); Exception → fırlatılır; çağrılabilir → payload alıp yukarıdakilerden birini döndürür.
"""
from __future__ import annotations

import asyncio

import pytest
from langchain_core.messages import AIMessage

from src.chat_guvenlik import tur_baslat
from src.curebot_v2 import ajan


class Kayit:
    def __init__(self):
        self.kuyruk: list = []
        self.cagrilar: list = []  # istemciye giden (maskelenmiş) payload'lar
        self.araclar: list[list[str]] = []  # her çağrıda bağlanan araç adları ([] = araçsız)
        self.build_sayisi = 0

    def metin(self) -> str:
        return "\n".join(str(p) for p in self.cagrilar)


def _mesaj(oge) -> AIMessage:
    if isinstance(oge, AIMessage):
        return oge
    if isinstance(oge, tuple):
        _, ad, arguman = oge
        return AIMessage(content="", tool_calls=[{"name": ad, "args": arguman, "id": f"c{ad}"}])
    return AIMessage(content=oge)


class SahteIstemci:
    def __init__(self, kayit: Kayit):
        self.kayit, self.baglanan = kayit, []

    def bind_tools(self, tools):
        self.baglanan = [t["name"] for t in tools]
        return self

    def with_structured_output(self, sema, method=None, include_raw=False):
        return _Yapisal(self)

    def _sonraki(self, payload):
        self.kayit.cagrilar.append(payload)
        self.kayit.araclar.append(list(self.baglanan))
        if not self.kayit.kuyruk:
            raise AssertionError("beklenmeyen LLM çağrısı (kuyruk boş)")
        oge = self.kayit.kuyruk.pop(0)
        oge = oge(payload) if callable(oge) else oge
        if isinstance(oge, Exception):
            raise oge
        return oge

    def invoke(self, payload):
        return _mesaj(self._sonraki(payload))


class _Yapisal:
    def __init__(self, ana: SahteIstemci):
        self.ana = ana

    def invoke(self, payload):
        oge = self.ana._sonraki(payload)
        return {"raw": AIMessage(content=""), "parsed": oge, "parsing_error": None}


@pytest.fixture
def sahte_llm(monkeypatch):
    kayit = Kayit()

    def build(model_name, temperature=0.7, timeout=None):
        kayit.build_sayisi += 1
        return SahteIstemci(kayit)

    monkeypatch.setattr("src.llm.build_llm", build)
    monkeypatch.setattr("src.llm._GERI_CEKILME_SN", 0.0)  # geri çekilme beklemesi testte yok (time.sleep global yamalanmaz)
    yield kayit
    from src import llm

    llm._ISTEK_SON_TARIHI.set(None)  # tur_baslat'ın kurduğu 30 sn son tarih testler arasında sızmasın


def tur(tb, mesaj: str):
    """`tur_baslat` + araç bağlamına birleşmiş ilaçlar (router'ın yaptığıyla aynı)."""
    tg = tur_baslat(tb.snapshot, mesaj, list(tb.snapshot.medications))
    tb.ilaclar = tg.ilaclar
    return tg


def calistir(tb, mesaj: str):
    return asyncio.run(ajan.calistir(tb, tur(tb, mesaj), mesaj))
