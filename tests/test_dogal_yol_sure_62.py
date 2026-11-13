"""Görev 62 K2: doğal yolun üretim süresi isteğin TEK son tarihine (`kalan_sure`) bağlıdır, sabit 6 sn değil.

Kök neden (duman testi + teşhis, 13 Kas 2026): `chat.py` üretimi `wait_for(timeout=6)` ile kesiyordu; ölçülen üretim
1.7–22.4 sn (geçici sağlayıcı hatası + yedek model), Gemini taban süresi 10 sn. Tek koşullu profillerde fail-closed'ın
tamamı `natural_fast_path:TimeoutError` idi. Son tarih aşılırsa fail-closed aynen kalır (gevşeme yok).
"""
from __future__ import annotations

import time

import src.llm as llm
from src.config import settings
from src.messages import NOTR_HATA_CEVABI
from tests.test_sohbet_uygunluk_50b import _olaylar, llm_yok  # noqa: F401 (fixture)

MESAJ = "Bu akşam hafif ve pratik ne yiyebilirim?"
CEVAP = "Izgara köfte yanında çoban salata hafif bir seçenek olabilir."


def _metin(r) -> str:
    return "".join(d.get("chunk", "") for e, d in _olaylar(r.text) if e == "message")


def _yavas_uretim(monkeypatch, saniye: float):
    def uret(*_a, **_k):
        time.sleep(saniye)
        return CEVAP

    monkeypatch.setattr("src.routers.chat.generate_curebot_natural_answer", uret)


def test_son_tarih_icinde_6_sn_ustu_uretim_cevap_verir(client, llm_yok, monkeypatch):  # noqa: F811
    from tests.test_api import login_with_profile

    _yavas_uretim(monkeypatch, 6.5)
    login_with_profile(client, "5555062001", "Sure Test", hastaliklar=["tip 2 diyabet"])
    r = client.post("/api/chat", json={"mesaj": MESAJ, "kimin_icin": "kendim"})
    assert r.status_code == 200
    metin = _metin(r)
    assert CEVAP in metin and not metin.startswith(NOTR_HATA_CEVABI), metin
    llm._ISTEK_SON_TARIHI.set(None)


def test_son_tarih_asilirsa_fail_closed_notr(client, llm_yok, monkeypatch):  # noqa: F811
    from tests.test_api import login_with_profile

    monkeypatch.setattr(settings, "CHAT_TOPLAM_SURE_SN", 1.5)
    _yavas_uretim(monkeypatch, 3.0)
    login_with_profile(client, "5555062002", "Sure Asim", hastaliklar=["tip 2 diyabet"])
    bas = time.monotonic()
    r = client.post("/api/chat", json={"mesaj": MESAJ, "kimin_icin": "kendim"})
    metin = _metin(r)
    assert r.status_code == 200 and CEVAP not in metin and metin.startswith(NOTR_HATA_CEVABI), metin
    assert time.monotonic() - bas < 3.0  # son tarihte beklemeyi bırakır, üretimin bitmesini beklemez
    llm._ISTEK_SON_TARIHI.set(None)


def test_dogal_yolda_riza_hatasi_yutulmaz(client, llm_yok, monkeypatch):  # noqa: F811
    """İnceleme O4: üretim sırasında rıza düşerse nötr cevap değil 403 consent_required (cikisi_denetle ile aynı)."""
    from src.privacy.consent import YURTDISI, RizaGerekli
    from tests.test_api import login_with_profile

    def uret(*_a, **_k):
        raise RizaGerekli([YURTDISI])

    monkeypatch.setattr("src.routers.chat.generate_curebot_natural_answer", uret)
    login_with_profile(client, "5555062003", "Riza Test", hastaliklar=["tip 2 diyabet"])
    r = client.post("/api/chat", json={"mesaj": MESAJ, "kimin_icin": "kendim"})
    assert r.status_code == 403 and r.json().get("code") == "consent_required", r.text
    llm._ISTEK_SON_TARIHI.set(None)
