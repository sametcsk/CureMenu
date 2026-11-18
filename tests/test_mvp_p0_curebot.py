"""Antigravity MVP P0 CureBot: başarısız tur sonrası bağlam sızıntısı engeli + timeout yedek havuz önerisi + aday kısaltma."""
from __future__ import annotations

from src import sohbet_ayristirici as sa
from src import sohbet_oneri as so
from src.messages import NOTR_HATA_CEVABI, ONCEKI_ONERI_YOK_TARIF_MESAJI, SOHBET_AYRISTIRILAMADI
from src.quality.besin_karari import KISIT_YOK
from tests.sahte_ayristirici import SahteAyristirici, oge
from tests.test_api import login_with_profile
from tests.test_gorev76a_adim_b import _tarifleri_ekle
from tests.test_sohbet_uygunluk_50b import _olaylar, llm_yok  # noqa: F401


def test_p0_ayristirma_zaman_asimindan_sonra_ikincisinin_tarifi_eski_baklavayi_tasimaz(client, llm_yok, monkeypatch):  # noqa: F811
    mod = {"cagri": 0}

    def ayr(metin, kaynak):
        mod["cagri"] += 1
        if "baklava" in metin.lower():
            return sa.Ayristirma(niyet="uygunluk_sorusu", besinler=[oge("fıstıklı baklava", [], "notr")])
        if "önerirsin" in metin.lower() or "onerirsin" in metin.lower():
            return None  # 2. tur ayrıştırma zaman aşımı -> notr_cevap
        return sa.Ayristirma(niyet="tarif")

    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", SahteAyristirici(ayr))
    login_with_profile(client, "5555099001", "Baglam Test", alerjiler=["yer fıstığı"])

    r1 = client.post("/api/chat", json={"mesaj": "Fıstıklı baklava yiyebilir miyim?", "kimin_icin": "kendim", "conversation_id": "conv-p0-baglam"})
    m1 = "".join(d.get("chunk", "") for e, d in _olaylar(r1.text) if e == "message")
    assert "baklava" in m1.lower() or "fıstık" in m1.lower()

    r2 = client.post("/api/chat", json={"mesaj": "Akşam için ne önerirsin?", "kimin_icin": "kendim", "conversation_id": "conv-p0-baglam"})
    m2 = "".join(d.get("chunk", "") for e, d in _olaylar(r2.text) if e == "message")
    assert SOHBET_AYRISTIRILAMADI in m2

    r3 = client.post("/api/chat", json={"mesaj": "İkincisinin tarifi ne?", "kimin_icin": "kendim", "conversation_id": "conv-p0-baglam"})
    m3 = "".join(d.get("chunk", "") for e, d in _olaylar(r3.text) if e == "message")
    assert ONCEKI_ONERI_YOK_TARIF_MESAJI in m3
    assert "baklava" not in m3.lower()


def test_p0_havuz_hazirken_secim_uret_zaman_asimi_yerse_yedek_oneri_doner(client, llm_yok, monkeypatch, test_db_path):  # noqa: F811
    _tarifleri_ekle(test_db_path, adet=25)
    cagrilar = []
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", SahteAyristirici(lambda m, k: sa.Ayristirma(niyet="oneri")))
    monkeypatch.setattr("src.sohbet_oneri.secim_uret", lambda *a, **k: (cagrilar.append(1), (_ for _ in ()).throw(TimeoutError("EVREN ReadTimeout")))[1])

    login_with_profile(client, "5555099002", "Yedek Test", alerjiler=["yer fıstığı"])
    r = client.post("/api/chat", json={"mesaj": "Akşam için ne önerirsin?", "kimin_icin": "kendim"})
    metin = "".join(d.get("chunk", "") for e, d in _olaylar(r.text) if e == "message")
    assert r.status_code == 200
    assert len(cagrilar) == 1
    assert not metin.startswith(NOTR_HATA_CEVABI)
    assert metin.count("- **") == 3
    assert any(ad in metin for ad in ("Sebzeli Tavuk", "Nohut yemeği", "Menemen"))


def test_p0_aday_kisalt_150_tarifi_tavan_icinde_cesitli_tutar():
    havuz = [so.Aday(f"a{i}", f"Standart {i}", KISIT_YOK, (), kaynak="standart", kategori="ana yemek") for i in range(18)]
    havuz += [so.Aday(f"a{18 + i}", f"Kahvaltı {i}", KISIT_YOK, (), kaynak="tarif", kategori="kahvaltı") for i in range(40)]
    havuz += [so.Aday(f"a{58 + i}", f"Ana {i}", KISIT_YOK, (), kaynak="tarif", kategori="ana yemek") for i in range(50)]
    havuz += [so.Aday(f"a{108 + i}", f"Tatlı {i}", KISIT_YOK, (), kaynak="tarif", kategori="tatlı") for i in range(42)]
    sec = so._aday_kisalt(havuz, "Akşam yemeği için ne önerirsin?", ("Ana 0",), sinir=36)
    assert len(sec) == 36
    assert sum(1 for a in sec if a.kaynak == "standart") == 18
    assert "Ana 0" not in {a.ad for a in sec}


def test_p0_triage_safety_gate_sonrasi_aksam_onerisi_yine_havuz_ve_sonraki_tarif_calisir(client, llm_yok, monkeypatch, test_db_path):  # noqa: F811
    import time
    from src.curebot_intent import CureBotIntentPlan

    _tarifleri_ekle(test_db_path, adet=25)

    def ayr(metin, kaynak):
        if "baklava" in metin.lower():
            return sa.Ayristirma(niyet="uygunluk_sorusu", besinler=[oge("fıstıklı baklava", [], "notr")])
        if "önerirsin" in metin.lower() or "onerirsin" in metin.lower():
            return sa.Ayristirma(niyet="oneri", besinler=[])
        if kaynak == "taslak":
            return sa.Ayristirma(niyet="diger", besinler=[])
        return sa.Ayristirma(niyet="tarif", besinler=[])

    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", SahteAyristirici(ayr))
    monkeypatch.setattr(
        "src.routers.chat.plan_curebot_semantically",
        lambda *a, **k: CureBotIntentPlan(intent="meal_recommendation", meal_context="dinner", needs_safety_gate=True),
    )
    monkeypatch.setattr("src.sohbet_oneri.secim_uret", lambda *a, **k: (_ for _ in ()).throw(TimeoutError("EVREN timeout")))

    login_with_profile(client, "5555099003", "Triage Havuz Test", alerjiler=["yer fıstığı"])
    r1 = client.post("/api/chat", json={"mesaj": "Fıstıklı baklava yiyebilir miyim?", "kimin_icin": "kendim", "conversation_id": "conv-triage-havuz"})
    assert r1.status_code == 200

    r2 = client.post("/api/chat", json={"mesaj": "Akşam için ne önerirsin?", "kimin_icin": "kendim", "conversation_id": "conv-triage-havuz"})
    m2 = "".join(d.get("chunk", "") for e, d in _olaylar(r2.text) if e == "message")
    assert r2.status_code == 200
    assert m2.count("- **") == 3
    assert "güvenle eşleştiremediğim" not in m2

    time.sleep(0.1)
    r3 = client.post("/api/chat", json={"mesaj": "İkincisinin tarifi ne?", "kimin_icin": "kendim", "conversation_id": "conv-triage-havuz"})
    m3 = "".join(d.get("chunk", "") for e, d in _olaylar(r3.text) if e == "message")
    assert r3.status_code == 200
    assert "### Poğaça (peynirli)" in m3 or "### " in m3
    assert "baklava" not in m3.lower()
