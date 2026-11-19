"""Görev 62 K1: Kaçın düzeyi profilde (alerji / avoid ilaç / block hastalık) sohbet önerisi motorun aday havuzundan üretilir.

Kök neden (teşhis 13 Kas 2026): serbest üretimin niteleyicili adları ("taze elma", "az zeytinyağı") motor sözlüğünde
yok; `besin_karari` → "Emin değilim", `chat_guvenlik` çıkışta engelliyor; fıstık 4/4, warfarin 4/4, diyabet 0/4 ret.
Kapsam (kurucu kararı c): yol yalnız `kacin_duzeyi_profil` doğruyken açılır; diğer kısıtlı profiller serbest yol.
CHECK (`_check_natural` + `cikis_celiskisi`) DEĞİŞMEZ; havuz metni de aynen denetlenir. LLM ve ayrıştırıcı SAHTEDİR.
"""
from __future__ import annotations

import re

import pytest
from pydantic import ValidationError

import src.llm as llm
from src import sohbet_ayristirici as sa
from src.messages import HAVUZ_DIKKAT_NOTU, NOTR_HATA_CEVABI
from src.quality.besin_karari import besin_adlarini_cikar
from tests.sahte_ayristirici import SahteAyristirici, oge
from tests.test_sohbet_uygunluk_50b import _olaylar, llm_yok  # noqa: F401 (fixture)

MESAJ = "Kahvaltıda ne yemeliyim?"


@pytest.fixture(autouse=True)
def _son_tarih_sizmasin():
    yield
    llm._ISTEK_SON_TARIHI.set(None)


def _metin(r) -> str:
    return "".join(d.get("chunk", "") for e, d in _olaylar(r.text) if e == "message")


def _kimlik(istem: str, ad: str) -> str:
    m = re.search(rf"^(a\d+): {re.escape(ad)}( \[Dikkat\])?$", istem, re.M)
    assert m, f"{ad} havuzda değil"
    return m.group(1)


class SahteModel:
    """`sohbet_oneri.secim_uret` sahtesi: istemdeki havuzdan ada göre kimlik seçer, şemayla doğrular."""

    def __init__(self, ana="Menemen", ekler=("Zeytinyağlı taze fasulye",), aciklama="Güne dengeli bir başlangıç sağlar."):
        self.ana, self.ekler, self.aciklama = ana, ekler, aciklama
        self.cagrilar: list[tuple[str, type]] = []

    def __call__(self, istem, sema):
        self.cagrilar.append((istem, sema))
        return sema.model_validate({"giris": "Kahvaltı için birkaç seçenek:", "secimler": [
            {"aday_id": _kimlik(istem, self.ana), "ek_aday_idleri": [_kimlik(istem, e) for e in self.ekler],
             "aciklama": self.aciklama}], "kisa_not": ""})


def _ayristirici(monkeypatch, ekstra=()):
    """Mesaj → öneri niyeti; taslak → metindeki sözlük adları önerilmiş (+ testin eklediği öğeler)."""
    def ayr(metin, kaynak):
        if kaynak == "mesaj":
            return sa.Ayristirma(niyet="oneri")
        return sa.Ayristirma(niyet="oneri", besinler=[oge(a, (), "oneriliyor") for a in besin_adlarini_cikar(metin)]
                             + [o for anahtar, o in ekstra if anahtar in metin])

    sahte = SahteAyristirici(ayr)
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", sahte)
    return sahte


def _serbest_yasak(monkeypatch):
    monkeypatch.setattr("src.routers.chat.generate_curebot_natural_answer",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("serbest üretim çalışmamalı")))


@pytest.mark.parametrize("telefon,profil", [
    ("5555062101", {"alerjiler": ["fıstık"]}),
    ("5555062102", {"ilaclar": ["warfarin"]}),
    ("5555062103", {"hastaliklar": ["hipertansiyon", "tip 2 diyabet"], "alerjiler": ["fıstık"], "ilaclar": ["warfarin"]}),
])
def test_kacin_duzeyi_profil_havuz_yolundan_denetlenmis_cevap_alir(client, llm_yok, monkeypatch, telefon, profil):  # noqa: F811
    from src.routers import chat as chat_modulu
    from tests.test_api import login_with_profile

    model = SahteModel()
    monkeypatch.setattr("src.sohbet_oneri.secim_uret", model)
    _serbest_yasak(monkeypatch)
    _ayristirici(monkeypatch)
    denetim = []
    gercek = chat_modulu.cikis_celiskisi
    monkeypatch.setattr(chat_modulu, "cikis_celiskisi", lambda tg, t, **k: denetim.append(t) or gercek(tg, t, **k))
    login_with_profile(client, telefon, "Havuz Test", **profil)
    r = client.post("/api/chat", json={"mesaj": MESAJ, "kimin_icin": "kendim"})
    metin = _metin(r)
    assert r.status_code == 200 and not metin.startswith(NOTR_HATA_CEVABI), metin
    assert "Menemen" in metin and "Zeytinyağlı taze fasulye" in metin
    assert len(model.cagrilar) == 1 and denetim and denetim[-1] in metin  # CHECK havuz metninde çalıştı


def test_kacin_duzeyi_olmayan_kisitli_profil_serbest_yoldan(client, llm_yok, monkeypatch):  # noqa: F811
    from tests.test_api import login_with_profile

    monkeypatch.setattr("src.sohbet_oneri.secim_uret",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("havuz yolu çalışmamalı")))
    monkeypatch.setattr("src.routers.chat.generate_curebot_natural_answer",
                        lambda *a, **k: "Menemen yanında domates dengeli bir kahvaltı olabilir.")
    _ayristirici(monkeypatch)
    login_with_profile(client, "5555062104", "Serbest Test", hastaliklar=["tip 2 diyabet"])
    r = client.post("/api/chat", json={"mesaj": MESAJ, "kimin_icin": "kendim"})
    assert "Menemen yanında domates" in _metin(r)


def test_aciklamada_nutellali_krep_fail_closed_kalir(client, llm_yok, monkeypatch):  # noqa: F811
    from tests.test_api import login_with_profile

    model = SahteModel(aciklama="Yanına nutellalı krep de ekleyebilirsin.")
    monkeypatch.setattr("src.sohbet_oneri.secim_uret", model)
    _serbest_yasak(monkeypatch)
    _ayristirici(monkeypatch, ekstra=[("nutellalı krep", oge("krep", ["nutellalı"], "oneriliyor"))])
    login_with_profile(client, "5555062105", "Nutella Test", alerjiler=["fındık"])
    r = client.post("/api/chat", json={"mesaj": MESAJ, "kimin_icin": "kendim"})
    metin = _metin(r)
    assert metin.startswith(NOTR_HATA_CEVABI) and "nutellalı" not in metin.casefold(), metin
    assert len(model.cagrilar) == 3  # 1 üretim + en fazla 2 onarım (sınır değişmedi)


def test_havuz_esik_altinda_llm_cagrilmaz_taslak_yok(client, llm_yok, monkeypatch):  # noqa: F811
    """Eşik altı havuz = taslak yok (serbest üreticinin "" sözleşmesi): LLM çağrılmaz, serbest üretime de dönülmez;
    akış mevcut denetimli deterministik merdivene düşer (yeni terminal metin yok)."""
    from src.sohbet_oneri import Aday
    from tests.test_api import login_with_profile

    cagri = []
    monkeypatch.setattr("src.sohbet_oneri.aday_havuzu",
                        lambda *a, **k: [Aday("a0", "elma", "Kayıtlı kısıt bulunmadı", ()), Aday("a1", "muz", "Kayıtlı kısıt bulunmadı", ())])
    monkeypatch.setattr("src.sohbet_oneri.secim_uret", lambda *a, **k: cagri.append(1))
    _serbest_yasak(monkeypatch)
    _ayristirici(monkeypatch)
    login_with_profile(client, "5555062106", "Dar Havuz", alerjiler=["fındık"])
    r = client.post("/api/chat", json={"mesaj": MESAJ, "kimin_icin": "kendim"})
    assert r.status_code == 200 and _metin(r).strip()
    assert cagri == []


def test_sema_havuz_disi_kimligi_reddeder():
    from src.sohbet_oneri import secim_semasi

    sema = secim_semasi(["a0", "a1", "a2"])
    sema.model_validate({"giris": "x", "secimler": [{"aday_id": "a1", "ek_aday_idleri": ["a2"], "aciklama": "y"}]})
    with pytest.raises(ValidationError):
        sema.model_validate({"giris": "x", "secimler": [{"aday_id": "a9", "aciklama": "y"}]})
    with pytest.raises(ValidationError):
        sema.model_validate({"giris": "x", "secimler": [{"aday_id": "a0", "ek_aday_idleri": ["a9"], "aciklama": "y"}]})


def _havuz(**profil):
    from src.quality.food_constraints import resolve_food_constraints
    from src.sohbet_oneri import aday_havuzu

    fc = resolve_food_constraints({"hastaliklar": profil.get("hastaliklar", []), "alerjiler": profil.get("alerjiler", []),
                                   "ilaclar": profil.get("ilaclar", []), "intoleranslar": []})
    return aday_havuzu(fc, profil.get("ilaclar", []), profil.get("hastaliklar", []))


def test_onarim_geri_bildirimi_reddedilen_adayi_semadan_cikarir(monkeypatch):
    from src import sohbet_oneri

    havuz = _havuz(alerjiler=["fıstık"])
    model = SahteModel(ana="Menemen", ekler=())
    monkeypatch.setattr(sohbet_oneri, "secim_uret", model)
    sohbet_oneri.havuz_cevabi(havuz, MESAJ, {"blocked_ingredients": ["Açma", "taze elma"]})
    istem, sema = model.cagrilar[-1]
    acma = next(a.kimlik for a in havuz if a.ad == "Açma")
    assert not re.search(rf"^{acma}: ", istem, re.M)
    with pytest.raises(ValidationError):
        sema.model_validate({"giris": "x", "secimler": [{"aday_id": acma, "aciklama": "y"}]})
    assert "besin adı" in istem  # havuz dışı ret (açıklamadaki "taze elma") → açıklama değişkenine geri bildirim


def test_dikkat_adayi_uyari_cumlesiyle_yazilir(monkeypatch):
    from src import sohbet_oneri

    havuz = _havuz(ilaclar=["warfarin"])
    monkeypatch.setattr(sohbet_oneri, "secim_uret", SahteModel(ana="Çoban salata", ekler=()))
    metin = sohbet_oneri.havuz_cevabi(havuz, MESAJ, None)
    assert "Çoban salata" in metin and HAVUZ_DIKKAT_NOTU in metin
    assert "warfarin" not in metin.casefold()  # gerekçe kart kanalından gelir; ilaç adı taslak ayrıştırıcısına gitmez


def test_istem_niyet_ve_onceki_ogun_etiketini_tasir(monkeypatch):
    from src import sohbet_oneri

    istemler = []
    monkeypatch.setattr(sohbet_oneri, "secim_uret", lambda istem, sema: istemler.append(istem) or (_ for _ in ()).throw(RuntimeError()))
    sohbet_oneri.havuz_cevabi(_havuz(alerjiler=["fıstık"]), MESAJ, None, "meal_followup", "dinner", ("Menemen",))
    assert "INTENT: meal_followup; PREVIOUS MEAL LABEL: dinner" in istemler[0]
    assert "RECENTLY SUGGESTED (prefer different candidates unless the user asks for one of them): Menemen" in istemler[0]


def test_model_hatasi_bos_taslak_riza_hatasi_yutulmaz(monkeypatch, caplog):
    """Serbest üreticinin sözleşmesi: sağlayıcı/şema hatası = taslak yok ("" → denetimli merdiven); rıza hatası yukarı."""
    import logging

    from src import sohbet_oneri
    from src.privacy.consent import RizaGerekli

    havuz = _havuz(alerjiler=["fıstık"])
    monkeypatch.setattr(sohbet_oneri, "secim_uret", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("503")))
    with caplog.at_level(logging.ERROR, logger="src.sohbet_oneri"):
        assert sohbet_oneri.havuz_cevabi(havuz, MESAJ, None) == ""
    assert "event=sohbet_havuz_uretim component=chat status=failed error_type=RuntimeError" in caplog.text
    # İnceleme O3: kurulum (kod) hatası yutulmaz.
    orijinal_sema = sohbet_oneri.secim_semasi
    monkeypatch.setattr(sohbet_oneri, "secim_semasi", lambda *a: (_ for _ in ()).throw(TypeError("kod hatası")))
    with pytest.raises(TypeError):
        sohbet_oneri.havuz_cevabi(havuz, MESAJ, None)
    monkeypatch.setattr(sohbet_oneri, "secim_semasi", orijinal_sema)
    monkeypatch.setattr(sohbet_oneri, "secim_uret", lambda *a, **k: (_ for _ in ()).throw(RizaGerekli(["yurtdisi"])))
    with pytest.raises(RizaGerekli):
        sohbet_oneri.havuz_cevabi(havuz, MESAJ, None)


def test_havuz_gunlugu_yalniz_sayi(client, llm_yok, monkeypatch, caplog):  # noqa: F811
    import logging

    from tests.test_api import login_with_profile

    monkeypatch.setattr("src.sohbet_oneri.secim_uret", SahteModel())
    _serbest_yasak(monkeypatch)
    _ayristirici(monkeypatch)
    login_with_profile(client, "5555062107", "Gunluk Test", alerjiler=["fıstık"])
    with caplog.at_level(logging.INFO, logger="src.sohbet_oneri"):
        client.post("/api/chat", json={"mesaj": MESAJ, "kimin_icin": "kendim"})
    satirlar = [r.getMessage() for r in caplog.records if r.name == "src.sohbet_oneri"]
    assert any(re.fullmatch(r"event=sohbet_havuz aday_sayisi=\d+", s) for s in satirlar), satirlar
    assert not any(t in " ".join(satirlar).casefold() for t in ("fıstık", "menemen", "fasulye", "alerji"))
