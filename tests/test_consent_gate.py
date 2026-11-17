"""Rıza kapısı (Görev 21c, Adım 3): sağlık ve yurt dışı rızası olmadan fail-closed.

`@pytest.mark.rizasiz`: kayıttan sonra test yardımcısı rıza EKLEMEZ; her test rızayı kendisi verir/geri alır.
"""
from pathlib import Path
import importlib

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from starlette.concurrency import run_in_threadpool

from src.config import settings
from src.db.consent import riza_ekle_db
from src.db.profiles import account_id_cozumle
from src.privacy import consent as riza_modulu
from src.privacy import legal
from src.privacy.consent import (
    RizaGerekli,
    llm_izni_kontrol,
    saglik_rizasi_sart,
    sistem_cagrisi,
    yurtdisi_rizasi_sart,
)

pytestmark = pytest.mark.rizasiz

ROUTER_ADLARI = (
    "auth profile chat tools governance grocery privacy analytics beta_admin media dietitians legal consent budget foods chat_v2"
).split()

# (yöntem, yol) -> kapı. Yeni uç nokta bu haritaya yazılmadan testi geçemez: karar bilinçli verilir.
SAGLIK = "saglik"
YURTDISI = "yurtdisi"
ACIK = "acik"
KAPI_HARITASI = {
    # --- yurtdisi: LLM'e giden uç noktalar (saglik + yurtdisi) ---
    ("POST", "/api/chat"): YURTDISI,
    ("POST", "/api/chat/v2"): YURTDISI,  # Görev 25d-2: v1 ile ortak kapı
    ("POST", "/api/sifre-sifirla"): ACIK,  # Görev 28-3: oturumsuz; kod + e-posta ile şifre belirleme, sağlık verisi yok
    ("POST", "/api/account/password"): ACIK,  # Görev 28-3: şifre değiştirme; sağlık verisi/LLM yok
    ("POST", "/api/chat/geri-bildirim"): ACIK,  # Görev 28-2: yalnız 👍/👎 + sabit neden; sağlık verisi/LLM yok, oturum yeter
    ("POST", "/api/weekly-plan"): YURTDISI,
    ("POST", "/api/shopping-list"): YURTDISI,
    ("POST", "/api/scan-menu"): YURTDISI,
    ("POST", "/api/scan-menu-image"): YURTDISI,
    ("POST", "/api/fridge-scan"): YURTDISI,
    ("POST", "/api/upload-health-record"): YURTDISI,
    # --- saglik: sağlık verisi işleyen, LLM'siz ya da LLM'i merkez kapısında olan uç noktalar ---
    ("GET", "/api/profile/me"): SAGLIK,
    ("POST", "/api/profile/save"): SAGLIK,
    ("POST", "/api/profile/ilac-teyit"): SAGLIK,  # Görev 74
    ("GET", "/api/profile/goals"): SAGLIK,
    ("POST", "/api/family/add"): SAGLIK,
    ("PUT", "/api/family/{uye_id}"): SAGLIK,
    ("DELETE", "/api/family/{uye_id}"): SAGLIK,
    ("GET", "/api/macros/summary"): SAGLIK,
    ("POST", "/api/macros/entry"): SAGLIK,
    ("GET", "/api/foods/search"): SAGLIK,
    ("DELETE", "/api/macros/entry/{kayit_id}"): SAGLIK,
    ("GET", "/api/budget/today"): SAGLIK,  # Görev 23a: günlük bütçe, LLM'siz
    ("POST", "/api/budget/snack-preview"): SAGLIK,
    ("POST", "/api/budget/apply-suggestion"): SAGLIK,
    ("GET", "/api/budget/week"): SAGLIK,
    ("GET", "/api/budget/habits"): SAGLIK,
    ("POST", "/api/budget/habits"): SAGLIK,
    ("DELETE", "/api/budget/habits/{habit_id}"): SAGLIK,
    ("GET", "/api/weekly-plan/meal-status"): SAGLIK,
    ("PUT", "/api/weekly-plan/meal-status"): SAGLIK,
    ("POST", "/api/weekly-plan/meal-swap"): SAGLIK,
    ("GET", "/api/weekly-plan/meal-detail"): SAGLIK,
    ("POST", "/api/feedback"): SAGLIK,
    ("GET", "/api/weekly-plan/saved"): SAGLIK,
    ("GET", "/api/shopping-list/saved"): SAGLIK,
    ("POST", "/api/plan-action"): SAGLIK,  # doğrulanmış tarif dalı LLM'siz; LLM dalı yurtdisi_kontrol ister
    ("GET", "/api/clinical-kpis"): SAGLIK,
    ("GET", "/api/clinical-decisions"): SAGLIK,
    ("GET", "/api/clinical-decisions/{decision_id}"): SAGLIK,
    ("GET", "/api/history"): SAGLIK,
    ("POST", "/api/smart-grocery"): SAGLIK,
    ("GET", "/api/smart-grocery/saved"): SAGLIK,
    ("POST", "/api/media"): SAGLIK,
    ("GET", "/api/media"): SAGLIK,
    # --- açık: kimlik, haklar (dışa aktarma/silme rızasız çalışmalı), rıza uçları, diyetisyen, yönetim ---
    ("POST", "/api/register"): ACIK,
    ("POST", "/api/login"): ACIK,
    ("POST", "/api/logout"): ACIK,
    ("POST", "/api/refresh"): ACIK,
    ("GET", "/api/profile/intolerance-options"): ACIK,  # sabit seçenek listesi, kullanıcı verisi yok
    ("GET", "/api/account/export"): ACIK,
    ("PUT", "/api/account/contact"): ACIK,
    ("GET", "/api/account/export/media/{media_id}"): ACIK,
    ("DELETE", "/api/account"): ACIK,
    ("GET", "/api/me/consents"): ACIK,
    ("POST", "/api/me/consents/{consent_id}/accept"): ACIK,
    ("POST", "/api/me/consents/{consent_id}/revoke"): ACIK,
    ("POST", "/api/analytics/event"): ACIK,
    ("GET", "/api/legal/{sayfa}"): ACIK,
    ("GET", "/api/consent"): ACIK,
    ("POST", "/api/consent"): ACIK,
}
ACIK_ONEKLER = ("/api/admin/", "/api/dietitians/")  # yönetim jetonu / diyetisyen rolü; kendi kapıları var


def _tum_rotalar():
    for ad in ROUTER_ADLARI:
        modul = importlib.import_module(f"src.routers.{ad}")
        for rota in modul.router.routes:
            for yontem in sorted(rota.methods - {"HEAD", "OPTIONS"}):
                yield yontem, rota.path, rota


def _kapilar(rota) -> set:
    return {d.dependency for d in rota.dependencies}


def test_her_uc_nokta_kapi_haritasinda_ve_kapisi_dogru():
    gorulen = set()
    for yontem, yol, rota in _tum_rotalar():
        if yol.startswith(ACIK_ONEKLER):
            continue
        anahtar = (yontem, yol)
        assert anahtar in KAPI_HARITASI, f"{anahtar} için rıza kapısı kararı yok: KAPI_HARITASI'na yazın"
        gorulen.add(anahtar)
        beklenen = KAPI_HARITASI[anahtar]
        kapilar = _kapilar(rota)
        if beklenen == YURTDISI:
            assert yurtdisi_rizasi_sart in kapilar and saglik_rizasi_sart not in kapilar, anahtar
        elif beklenen == SAGLIK:
            assert saglik_rizasi_sart in kapilar and yurtdisi_rizasi_sart not in kapilar, anahtar
        else:
            assert not ({saglik_rizasi_sart, yurtdisi_rizasi_sart} & kapilar), anahtar
    assert set(KAPI_HARITASI) == gorulen, f"haritada olup rotası olmayan: {set(KAPI_HARITASI) - gorulen}"


def _kayit(client, telefon="5559002001"):
    r = client.post("/api/register", json={"telefon": telefon, "kullanici_adi": "Kapı", "sifre": "123456"})
    assert r.status_code == 200
    return account_id_cozumle(telefon)


def _ver(client, tur, granted=True, surum=None):
    surum = surum or client.get("/api/consent").json()["guncel_surumler"][tur]
    r = client.post("/api/consent", json={"consent_type": tur, "version": surum, "granted": granted})
    assert r.status_code == 200, r.text


def _profil_kaydet(client):
    r = client.post("/api/profile/save", json={"kullanici_adi": "Kapı", "ad": "Kapı", "yas": 40, "cinsiyet": "kadın"})
    assert r.status_code == 200, r.text


def test_rizasiz_saglik_uc_noktalari_403(client):
    _kayit(client)
    for yol in ("/api/profile/me", "/api/macros/summary", "/api/history", "/api/weekly-plan/saved"):
        r = client.get(yol)
        assert r.status_code == 403, yol
        assert r.json()["code"] == "consent_required" and r.json()["missing"] == ["saglik"], yol
    assert client.post("/api/profile/save", json={"kullanici_adi": "x", "ad": "x", "yas": 30, "cinsiyet": "kadın"}).status_code == 403


def test_rizasiz_llm_uc_noktasi_her_ikisini_ister(client):
    _kayit(client)
    r = client.post("/api/chat", json={"mesaj": "merhaba"})
    assert r.status_code == 403
    assert r.json()["code"] == "consent_required" and r.json()["missing"] == ["saglik", "yurtdisi"]


def test_saglik_var_yurtdisi_yok_deterministik_calisir_curebot_403(client):
    _kayit(client)
    _ver(client, "saglik")
    _profil_kaydet(client)  # deterministik: profil + kural motoru girdisi
    assert client.get("/api/profile/me").status_code == 200
    assert client.get("/api/macros/summary").status_code == 410  # Görev 29: uç kaldırıldı; 410 = rıza kapısı açık
    # doğrulanmış tarif dalı LLM'siz: rıza kapısı onu engellemez (yalnız LLM dalı 403 verir)
    r = client.post("/api/chat", json={"mesaj": "merhaba"})
    assert r.status_code == 403 and r.json()["missing"] == ["yurtdisi"]
    r = client.post("/api/weekly-plan", json={"kimin_icin": "kendim"})
    assert r.status_code == 403 and r.json()["missing"] == ["yurtdisi"]


def test_alerji_kural_motoru_yurtdisi_rizasi_olmadan_calisir(client, monkeypatch):
    """Deterministik alerjen kontrolü LLM'siz: yalnız `saglik` rızasıyla 200 döner ve yumurtayı eler."""
    import src.llm as llm

    monkeypatch.setattr(llm, "invoke_with_model_fallback", lambda *_a, **_k: pytest.fail("LLM çağrıldı"))
    _kayit(client)
    _ver(client, "saglik")
    r = client.post("/api/profile/save", json={
        "kullanici_adi": "Kapı", "ad": "Kapı", "yas": 40, "cinsiyet": "kadın", "alerjiler": ["yumurta"],
    })
    assert r.status_code == 200, r.text
    r = client.post("/api/smart-grocery", json={"shopping_items": [{"name": "Yumurta", "quantity": "10 adet"}]})
    assert r.status_code == 200, r.text
    assert r.json()["avoid_items"] == 1 and r.json()["excluded_items"][0]["health_status"] == "avoid"


def test_yurtdisi_verilince_curebot_kapisi_acilir(client):
    _kayit(client)
    _ver(client, "saglik")
    _ver(client, "yurtdisi")
    _profil_kaydet(client)
    r = client.post("/api/chat", json={"mesaj": "merhaba"})
    assert r.status_code != 403, r.text


def test_geri_alma_sonrasi_403(client):
    _kayit(client)
    _ver(client, "saglik")
    _ver(client, "yurtdisi")
    _profil_kaydet(client)
    assert client.post("/api/chat", json={"mesaj": "merhaba"}).status_code != 403
    _ver(client, "yurtdisi", granted=False)
    r = client.post("/api/chat", json={"mesaj": "merhaba"})
    assert r.status_code == 403 and r.json()["missing"] == ["yurtdisi"]
    _ver(client, "saglik", granted=False)
    assert client.get("/api/profile/me").status_code == 403


def test_eski_surumlu_riza_gecersiz(client, tmp_path, monkeypatch):
    _kayit(client)
    _ver(client, "saglik")
    assert client.get("/api/macros/summary").status_code == 410  # Görev 29: uç kaldırıldı; 410 = rıza kapısı açık
    # metin yükseltildi: riza-saglik-v2 yayımlandı
    for ad in ("riza-saglik-v1.md", "riza-saglik-v2.md"):
        (tmp_path / ad).write_text(
            f"---\nversion: {ad[:-3]}\nyururluk: 2027-01-01\nbaslik: x\n---\nmetin", encoding="utf-8"
        )
    for ad in legal.RIZA_TURU_ONEKI.values():
        if ad != "riza-saglik":
            for kaynak in legal.LEGAL_DIR.glob(f"{ad}-v*.md"):
                (tmp_path / kaynak.name).write_text(kaynak.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(legal, "LEGAL_DIR", tmp_path)
    legal._surumler.cache_clear()
    try:
        r = client.get("/api/macros/summary")
        assert r.status_code == 403 and r.json()["missing"] == ["saglik"]
        durum = client.get("/api/consent").json()
        assert durum["durumlar"]["saglik"]["gecerli"] is False and "saglik" in durum["eksik_zorunlu"]
        assert durum["guncel_surumler"]["saglik"] == "riza-saglik-v2"
        # v2'yi onaylayınca kapı açılır
        _ver(client, "saglik", surum="riza-saglik-v2")
        assert client.get("/api/macros/summary").status_code == 410  # Görev 29: uç kaldırıldı; 410 = rıza kapısı açık
    finally:
        legal._surumler.cache_clear()


def test_haklar_rizasiz_calisir_disa_aktarma_ve_silme(client):
    _kayit(client)
    assert client.get("/api/account/export").status_code == 200
    r = client.request("DELETE", "/api/account", json={"sifre": "123456", "confirmation": "DELETE"})
    assert r.status_code == 200


def test_aile_uyesi_beyansiz_eklenemez_beyanla_member_id_ile_kaydolur(client):
    _kayit(client)
    _ver(client, "saglik")
    _profil_kaydet(client)
    govde = {"ad": "Ece", "yas": 8, "cinsiyet": "kadın", "yakinlik": "kiz"}
    r = client.post("/api/family/add", json=govde)
    assert r.status_code == 422, r.text
    r = client.post("/api/family/add", json={**govde, "aile_beyan_surumu": "aile-beyan-v0"})
    assert r.status_code == 409
    r = client.post("/api/family/add", json={**govde, "aile_beyan_surumu": "aile-beyan-v1"})
    assert r.status_code == 200, r.text
    uye_id = r.json()["uye_id"]
    beyanlar = client.get("/api/consent").json()["aile_beyanlari"]
    assert [(b["member_id"], b["consent_type"], b["gecerli"]) for b in beyanlar] == [(uye_id, "aile_beyan", True)]


# --- LLM merkez kapısı -------------------------------------------------------------------------


class _SahteYanit:
    content = "tamam"
    usage_metadata = {}


class _SahteIstemci:
    def bind_tools(self, *_):
        return self

    def invoke(self, _payload):
        return _SahteYanit()


def _llm_cagrilari(monkeypatch):
    import src.llm as llm

    cagrilar = []

    def sahte(model_name, temperature=0.7):
        cagrilar.append(model_name)
        return _SahteIstemci()

    monkeypatch.setattr(llm, "build_llm", sahte)
    return cagrilar


def test_merkez_kapi_yurtdisi_yoksa_istemci_bile_kurulmaz(client, monkeypatch):
    from src.llm import invoke_with_model_fallback

    hesap = _kayit(client)
    cagrilar = _llm_cagrilari(monkeypatch)
    riza_modulu.llm_hesabini_ayarla(hesap)
    try:
        with pytest.raises(RizaGerekli) as hata:
            invoke_with_model_fallback("selam")
        assert hata.value.missing == ["saglik", "yurtdisi"]
        riza_ekle_db(hesap, "saglik", legal.guncel_surum("riza-saglik"), True, "ayarlar")
        with pytest.raises(RizaGerekli) as hata:
            invoke_with_model_fallback("selam")
        assert hata.value.missing == ["yurtdisi"]
        assert cagrilar == []
        riza_ekle_db(hesap, "yurtdisi", legal.guncel_surum("riza-yurtdisi"), True, "ayarlar")
        assert invoke_with_model_fallback("selam").content == "tamam"
        assert cagrilar
        riza_ekle_db(hesap, "yurtdisi", legal.guncel_surum("riza-yurtdisi"), False, "ayarlar")
        with pytest.raises(RizaGerekli):
            invoke_with_model_fallback("selam")
    finally:
        riza_modulu.llm_hesabini_ayarla(None)


def test_merkez_kapi_hesapsiz_cagri_gercek_ortamda_reddedilir(monkeypatch):
    from src.llm import invoke_with_model_fallback

    cagrilar = _llm_cagrilari(monkeypatch)
    monkeypatch.setattr(settings, "APP_ENV", "staging")
    riza_modulu.llm_hesabini_ayarla(None)
    with pytest.raises(RizaGerekli):
        invoke_with_model_fallback("selam")
    assert cagrilar == []
    with sistem_cagrisi():  # kullanıcı verisi taşımayan sistem işi açıkça işaretlenir
        assert invoke_with_model_fallback("selam").content == "tamam"
    monkeypatch.setattr(settings, "APP_ENV", "development")
    assert invoke_with_model_fallback("selam").content == "tamam"


def test_baglam_threadpool_ve_uc_nokta_icinde_tasinir(client, monkeypatch):
    """Uç nokta kapısı yalnız `saglik` ister ama hesabı bağlama koyar: threadpool'daki LLM çağrısı
    merkezde `yurtdisi` eksikliğiyle durur (403 gövdesi aynı)."""
    from api import riza_gerekli_handler
    from src.auth import get_current_user
    from src.llm import invoke_with_model_fallback

    hesap = _kayit(client, "5559002002")
    riza_ekle_db(hesap, "saglik", legal.guncel_surum("riza-saglik"), True, "ayarlar")
    cagrilar = _llm_cagrilari(monkeypatch)

    mini = FastAPI()
    mini.add_exception_handler(RizaGerekli, riza_gerekli_handler)
    mini.dependency_overrides[get_current_user] = lambda: "5559002002"

    @mini.get("/dolayli", dependencies=[Depends(saglik_rizasi_sart)])
    async def dolayli():
        await run_in_threadpool(invoke_with_model_fallback, "selam")
        return {"ok": True}

    with TestClient(mini) as mini_istemci:  # yalitim-istisnasi: yalnız bu testin kurduğu küçük uygulama sınanıyor
        r = mini_istemci.get("/dolayli")
        assert r.status_code == 403
        assert r.json()["code"] == "consent_required" and r.json()["missing"] == ["yurtdisi"]
        assert cagrilar == []
        riza_ekle_db(hesap, "yurtdisi", legal.guncel_surum("riza-yurtdisi"), True, "ayarlar")
        assert mini_istemci.get("/dolayli").json() == {"ok": True}


def test_rıza_modulunde_kapıyı_kapatan_bayrak_yok():
    kaynak = (importlib.import_module("src.privacy.consent").__file__)
    metin = Path(kaynak).read_text(encoding="utf-8").lower()
    for yasak in ("bypass", "disable", "skip_consent", "riza_kapali"):
        assert yasak not in metin.replace("kapıyı kapatan bir bayrak içermez", "")
