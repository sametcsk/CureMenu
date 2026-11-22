"""Görev 62 K4 — karar kartı tek kanal (kurucu kararı: METİN).

Kök neden: `karar_kisa_cevabi` kartları metne yazıyor, çağıran yer aynı kartları `karar_karti` olayı (v2'de `kartlar`)
olarak da gönderiyordu (`chat.py` `_sabit_yanit` / `cikisi_denetle` şablon dalı / doğal yol; v2 `ajan.py`). Ekranda her
karar iki kez. Mekanizma: kartı metne yazan fonksiyon hangi kartları yazdığını kaydeder (`TurGuvenligi.yazilan_kartlar`);
olay kartları `olay_kartlari` ile o metnin yazdıklarını düşer. Metinde olmayan kart (ör. sözlük kartı) olayda kalır.
"""
from __future__ import annotations

import pytest

import src.llm as llm
from src.messages import EMIN_DEGIL_YONLENDIRME_BASLIK
from src.quality.besin_karari import EMIN_DEGIL
from tests.sahte_ayristirici import oge, tablo_ayristirici
from tests.test_sohbet_uygunluk_50b import _ayristirici, _olaylar, _uygunluk, llm_yok  # noqa: F401


def _kartlar(text):
    return [k for e, d in _olaylar(text) if e == "karar_karti" for k in d["kartlar"]]


def _metin(text):
    return "".join(d.get("chunk", "") for e, d in _olaylar(text) if e == "message")


def test_v1_uygunluk_sablonu_karti_bir_kez_metinde(client, llm_yok, monkeypatch):  # noqa: F811
    """Görev 84 İş 3 (Seçenek A): v1 HTTP /api/chat tek kanalı yapısal `karar_karti`'dır; `message` yalnız kısa
    sohbet yönlendirmesi taşır ve karar maddesini tekrarlamaz (çift gösterim yok)."""
    from tests.test_api import login_with_profile

    mesaj = "nutella yiyebilir miyim"
    _ayristirici(monkeypatch, tablo_ayristirici({mesaj: _uygunluk(oge("nutella"))}))
    login_with_profile(client, "5555062401", "Tek Kanal", alerjiler=["fındık"])
    r = client.post("/api/chat", json={"mesaj": mesaj, "kimin_icin": "kendim"})
    assert r.status_code == 200
    kartlar = _kartlar(r.text)
    assert [k["yemek"] for k in kartlar].count("nutella") == 1
    assert "**nutella:" not in _metin(r.text).casefold()
    assert f"nutella: {EMIN_DEGIL_YONLENDIRME_BASLIK}" not in _metin(r.text)


def test_v1_bos_profil_dogrudan_soru_karti_bir_kez(client, llm_yok, monkeypatch):  # noqa: F811
    """Görev 84 İş 3 (Seçenek A): doğrudan karar sorusunda tek kanal `karar_karti`'dır; metin tekrar etmez."""
    from tests.test_api import login_with_profile

    login_with_profile(client, "5555062402", "Tek Kanal Ilac", ilaclar=["warfarin"])
    r = client.post("/api/chat", json={"mesaj": "ıspanak yiyebilir miyim", "kimin_icin": "kendim"})
    assert r.status_code == 200
    metin = _metin(r.text)
    assert "**ıspanak:" not in metin.casefold() and "**ispanak:" not in metin.casefold(), metin
    assert len([k for k in _kartlar(r.text) if "spanak" in k["yemek"].casefold()]) == 1


def test_olay_kartlari_yalniz_metnin_yazdiklarini_duser():
    from src import chat_guvenlik as cg
    from src.quality.besin_karari import KararKarti

    def kart(ad):
        return KararKarti(yemek=ad, karar=EMIN_DEGIL)

    tg = cg.TurGuvenligi(snapshot=None, ilaclar=[])
    metin = cg.kart_metni(tg, [kart("Nutella")])
    assert cg.olay_kartlari(tg, [kart("nutella"), kart("krep")], metin) == [kart("krep")]
    assert cg.olay_kartlari(tg, [kart("nutella")], "başka bir metin") == [kart("nutella")]  # metin yazmadıysa olay kalır


def test_v2_uygunluk_karti_bir_kez(client, monkeypatch):
    from tests.test_curebot_v2_araclar import _tb
    from tests.v2_sahte import calistir

    monkeypatch.setattr(llm, "build_llm", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("LLM yok")))
    mesaj = "nutella yiyebilir miyim"
    _ayristirici(monkeypatch, tablo_ayristirici({mesaj: _uygunluk(oge("nutella"))}))
    tb = _tb(client, "5555062403", "Vik Tek Kanal", alerjiler=["fındık"])
    s = calistir(tb, mesaj)
    assert s.reply.count(f"nutella: {EMIN_DEGIL_YONLENDIRME_BASLIK}") == 1
    assert "nutella" not in [k.get("yemek") for k in s.kartlar]


def test_kart_metni_tum_gerekceleri_yazar_taslak_notu_kaybolmaz():
    """İnceleme Y1: kart olaydan düşünce metin kartın gösterdiği her gerekçeyi taşımalı (önce yalnız gerekce[0])."""
    from src import chat_guvenlik as cg
    from src.messages import TASLAK_KURAL_NOTU
    from src.quality.besin_karari import KACIN, KararKarti

    tg = cg.TurGuvenligi(snapshot=None, ilaclar=[])
    metin = cg.kart_metni(tg, [KararKarti(yemek="ceviz", karar=KACIN, gerekce=("Birinci gerekçe.", TASLAK_KURAL_NOTU))])
    assert "Birinci gerekçe." in metin and TASLAK_KURAL_NOTU in metin


def test_kart_metni_ilac_dipnotu_ve_kombinasyon_notunu_bir_kez_yazar():
    """Odaklı inceleme ORTA-1: `ilac_dipnotlari` (M10, metin AYNEN) ve `kombinasyon_notlari` gerekçe dışında taşınır;
    kart olaydan düşünce metinde de yoksa hiçbir kanalda kalmaz. Profile bağlıdır (her kartta aynı) → metinde bir kez."""
    from src import chat_guvenlik as cg
    from src.quality.besin_karari import DIKKAT, KACIN, KararKarti

    tg = cg.TurGuvenligi(snapshot=None, ilaclar=[])
    ek = {"ilac_dipnotlari": ("Dipnot A.",), "kombinasyon_notlari": ("Kombinasyon B.",)}
    metin = cg.kart_metni(tg, [KararKarti(yemek="ceviz", karar=KACIN, gerekce=("G1.",), **ek),
                               KararKarti(yemek="elma", karar=DIKKAT, gerekce=("G2.",), **ek)])
    assert metin.count("Dipnot A.") == 1 and metin.count("Kombinasyon B.") == 1, metin


@pytest.mark.parametrize("dosya", ["src/routers/chat.py", "src/curebot_v2/ajan.py"])
def test_karar_kisa_cevabi_yalniz_kart_metni_uzerinden(dosya):
    """Yazıcı tek: kartları metne yazan her yol `kart_metni`'nden geçer (kayıt atlanamaz)."""
    from pathlib import Path

    assert "karar_kisa_cevabi(" not in Path(dosya).read_text(encoding="utf-8")
