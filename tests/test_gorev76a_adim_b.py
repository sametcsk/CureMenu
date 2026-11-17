"""Görev 76a Adım B (Antigravity): havuz (gerçek yemek+tarif), şablonlu denetim, geçmiş ve eylem yönlendirmesi."""
from __future__ import annotations

import json
import re
from types import SimpleNamespace

import pytest

from src import sohbet_ayristirici as sa
from src import sohbet_oneri as so
from src.messages import (
    CUREBOT_V2_EMIN_DEGIL_EKI,
    KISI_BESIN_BELIRSIZ,
    NOTR_HATA_CEVABI,
    UYGUNLUK_BESIN_BULUNAMADI,
    karar_kisa_cevabi,
)
from src.quality.besin_karari import DIKKAT, EMIN_DEGIL, KISIT_YOK, besin_adlarini_cikar
from src.quality.food_constraints import resolve_food_constraints
from tests.sahte_ayristirici import SahteAyristirici, oge
from tests.test_api import login_with_profile
from tests.test_sohbet_uygunluk_50b import _olaylar, llm_yok  # noqa: F401


def _snap(hastaliklar=(), alerjiler=(), ilaclar=(), intoleranslar=()):
    from src.models import AileUyesi, Cinsiyet, KullaniciProfili
    from src.profile_context import resolve_profile_snapshot_from_profile

    uye = AileUyesi(
        id="own", ad="Deneme", yas=45, cinsiyet=Cinsiyet.KADIN,
        hastaliklar=list(hastaliklar), alerjiler=list(alerjiler),
        ilaclar=list(ilaclar), intoleranslar=list(intoleranslar),
    )
    return resolve_profile_snapshot_from_profile("acct76b", KullaniciProfili(ana_kullanici=uye), "kendim")


def _tarifleri_ekle(test_db_path, adet: int = 55) -> None:
    """`test_db_path` boş DB açtığı için testte doğrulanmış hazır tarif havuzunu tohumlar."""
    import sqlite3
    import src.database as db

    db._ensure_db()
    conn = sqlite3.connect(test_db_path)
    kayitlar = [(
        "rec_brownie", "3 Malzemeli Brownie", "tatlı",
        json.dumps([{"ham_ad": "muz", "ad": "muz"}, {"ham_ad": "kakao", "ad": "kakao"}, {"ham_ad": "hurma", "ad": "hurma"}], ensure_ascii=False),
        "1 porsiyon", "Muzu ezip kakao ve yulafla karıştırarak 180 C fırında pişirin.", 180.0,
    )]
    for i in range(1, adet):
        kayitlar.append((
            f"rec_t{i:03d}", f"Sebzeli Tavuk {i}", "ana yemek",
            json.dumps([{"ham_ad": "tavuk göğsü", "ad": "tavuk"}, {"ham_ad": "kabak", "ad": "kabak"}, {"ham_ad": "zeytinyağı", "ad": "zeytinyağı"}], ensure_ascii=False),
            "1 porsiyon", "Tavuk ve kabağı az zeytinyağı ile fırınlayın.", 260.0,
        ))
    conn.executemany(
        "INSERT OR REPLACE INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, porsiyon, hazirlanis, kalori, aktif, onaylayan_uzman, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, 1, 'dyt-test', '2026-10-01T00:00:00Z')",
        kayitlar,
    )
    conn.commit()
    conn.close()


# ---------- B.1: Havuz yalnız gerçek yemekler + çözülen hazır tarifler ----------

def test_b1_havuzda_tek_malzeme_yok_gercek_yemek_ve_tarifler_var(test_db_path):
    _tarifleri_ekle(test_db_path)
    snap = _snap(hastaliklar=["Hipertansiyon", "Tip 2 diyabet"], alerjiler=["Yer fıstığı"], ilaclar=["Metformin"])
    fc = resolve_food_constraints({"hastaliklar": list(snap.diseases), "alerjiler": list(snap.allergies), "ilaclar": list(snap.medications)})
    havuz = so.aday_havuzu(fc, list(snap.medications), list(snap.diseases), snapshot=snap)
    adlar = {a.ad.casefold() for a in havuz}
    for yasak_ham in ("muz", "zeytinyağı", "limon suyu", "susam", "tuz", "domates"):
        assert yasak_ham not in adlar, f"Ham malzeme havuzda olmamalı: {yasak_ham}"
    assert "menemen" in adlar
    tarif_sayisi = sum(1 for a in havuz if a.kaynak == "tarif")
    assert tarif_sayisi >= 50, f"Çözülen hazır tarifler havuza girmeli (bulunan: {tarif_sayisi})"


# ---------- B.2: Şablonlu yemek kısmı ayrıştırıcıdan geçmeden kimlikle doğrulanır; prose sıkı ----------

def test_b2_sablonlu_yemek_adi_taslak_ayristirmaya_gitmez_prose_denetlenir(client, llm_yok, monkeypatch):  # noqa: F811
    """Model prose cümlesinde yemek adı yoksa şablondaki tarif adı ('Zeytinyağlı barbunya' vb.) yeniden
    ayrıştırılmadan kimliğiyle geçer; model prose'a yemek adı sokarsa çıkış engellenir."""
    snap = _snap(alerjiler=["yer fıstığı"])
    fc = resolve_food_constraints({"alerjiler": ["yer fıstığı"]})
    havuz = so.aday_havuzu(fc, [], [], snapshot=snap)
    assert any(a.ad == "Menemen" for a in havuz)

    ayr_metinler = []

    def ayr(metin, kaynak):
        ayr_metinler.append((kaynak, metin))
        if kaynak == "mesaj":
            return sa.Ayristirma(niyet="oneri")
        return sa.Ayristirma(niyet="oneri", besinler=[oge(a, (), "oneriliyor") for a in besin_adlarini_cikar(metin)])

    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", SahteAyristirici(ayr))

    class _SafeProse:
        def __call__(self, istem, sema):
            m = re.search(r"^(a\d+): Menemen\b", istem, re.M)
            assert m
            return sema.model_validate({
                "giris": "Akşam için hafif ve dengeli bir seçenek hazırladım.",
                "secimler": [{"aday_id": m.group(1), "ek_aday_idleri": [], "aciklama": "Pratik ve doyurucu bir öğün alternatifi sunar."}],
                "kisa_not": "",
            })

    monkeypatch.setattr("src.sohbet_oneri.secim_uret", _SafeProse())
    login_with_profile(client, "5555076201", "Sablon Test", alerjiler=["yer fıstığı"])
    r = client.post("/api/chat", json={"mesaj": "Akşam ne yesem?", "kimin_icin": "kendim"})
    metin = "".join(d.get("chunk", "") for e, d in _olaylar(r.text) if e == "message")
    assert r.status_code == 200 and "Menemen" in metin and not metin.startswith(NOTR_HATA_CEVABI), metin
    taslak_metinleri = [m for k, m in ayr_metinler if k == "taslak"]
    assert taslak_metinleri and all("Menemen" not in m for m in taslak_metinleri)


def test_b2_model_prose_yemek_adi_yazarsa_engellenir(client, llm_yok, monkeypatch):  # noqa: F811
    """Çıkış denetimi GEVŞEMEZ: şablonlu cevapta bile model kendi bağlantı cümlesine yemek adı yazarsa engellenir."""
    monkeypatch.setattr(
        "src.sohbet_ayristirici.ayristir",
        SahteAyristirici(lambda m, k: sa.Ayristirma(niyet="oneri") if k == "mesaj"
                         else sa.Ayristirma(niyet="oneri", besinler=[oge(a, (), "oneriliyor") for a in besin_adlarini_cikar(m)])),
    )

    class _LeakyProse:
        def __init__(self):
            self.sayac = 0

        def __call__(self, istem, sema):
            self.sayac += 1
            m = re.search(r"^(a\d+): Menemen\b", istem, re.M)
            return sema.model_validate({
                "giris": "Güzel bir akşam seçeneği:",
                "secimler": [{"aday_id": m.group(1), "ek_aday_idleri": [], "aciklama": "Yanında elma ya da yoğurt tüketebilirsin."}],
                "kisa_not": "",
            })

    model = _LeakyProse()
    monkeypatch.setattr("src.sohbet_oneri.secim_uret", model)
    login_with_profile(client, "5555076202", "Sızıntı Test", alerjiler=["yer fıstığı"])
    r = client.post("/api/chat", json={"mesaj": "Akşam ne yesem?", "kimin_icin": "kendim"})
    metin = "".join(d.get("chunk", "") for e, d in _olaylar(r.text) if e == "message")
    assert metin.startswith(NOTR_HATA_CEVABI) and "elma" not in metin.casefold()
    assert model.sayac == 3


def test_b2_kbh_dar_havuzda_llm_cagirmadan_kbh_yonlendirmesi_verir(client, llm_yok, monkeypatch):  # noqa: F811
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", SahteAyristirici(lambda m, k: sa.Ayristirma(niyet="oneri")))
    monkeypatch.setattr("src.routers.chat.langgraph_app.astream", lambda *a, **k: (_ for _ in ()).throw(AssertionError("graf çağrılmamalı")))
    login_with_profile(client, "5555076203", "KBH Test", hastaliklar=["Kronik böbrek hastalığı"], ilaclar=["Ramipril"])
    r = client.post("/api/chat", json={"mesaj": "Öğle yemeği için öneri verir misin?", "kimin_icin": "kendim"})
    metin = "".join(d.get("chunk", "") for e, d in _olaylar(r.text) if e == "message")
    assert r.status_code == 200 and "diyetisyen" in metin.casefold() and "böbrek" in metin.casefold()


# ---------- B.4: Son 6-8 maskeli tur ve 'İkincisinin tarifi ne?' ----------

def test_b4_ikincisinin_tarifi_gecmisten_dogrulanmis_tarifi_getirir(client, llm_yok, monkeypatch, test_db_path):  # noqa: F811
    _tarifleri_ekle(test_db_path, adet=5)
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", SahteAyristirici(lambda m, k: sa.Ayristirma(niyet="tarif" if "tarif" in m.lower() else "oneri")))

    class _IkiOneri:
        def __call__(self, istem, sema):
            a1 = re.search(r"^(a\d+): Menemen\b", istem, re.M).group(1)
            a2 = re.search(r"^(a\d+): 3 Malzemeli Brownie\b", istem, re.M).group(1)
            return sema.model_validate({
                "giris": "İki güvenli seçenek hazırladım:",
                "secimler": [
                    {"aday_id": a1, "ek_aday_idleri": [], "aciklama": "Pratik bir tuzlu seçenek."},
                    {"aday_id": a2, "ek_aday_idleri": [], "aciklama": "Hafif tatlı alternatifi."},
                ],
                "kisa_not": "",
            })

    monkeypatch.setattr("src.sohbet_oneri.secim_uret", _IkiOneri())
    login_with_profile(client, "5555076204", "Tarif Takip", hastaliklar=["Çölyak"])
    r1 = client.post("/api/chat", json={"mesaj": "Akşam ne yesem?", "kimin_icin": "kendim", "conversation_id": "conv-tarif"})
    m1 = "".join(d.get("chunk", "") for e, d in _olaylar(r1.text) if e == "message")
    assert "3 Malzemeli Brownie" in m1

    r2 = client.post("/api/chat", json={"mesaj": "İkincisinin tarifi ne?", "kimin_icin": "kendim", "conversation_id": "conv-tarif"})
    m2 = "".join(d.get("chunk", "") for e, d in _olaylar(r2.text) if e == "message")
    assert r2.status_code == 200 and "3 Malzemeli Brownie" in m2 and "Malzemeler" in m2, m2


def test_b4_natural_fast_path_gecmis_turlari_iletir(client, llm_yok, monkeypatch):  # noqa: F811
    """Görev 76a B.4: hızlı yollar son 6-8 tur geçmişini alır ve havuz istemine maskeli olarak iletir."""
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", SahteAyristirici(lambda m, k: sa.Ayristirma(niyet="oneri")))
    gorulen_istemler = []

    def uret(istem, sema):
        gorulen_istemler.append(istem)
        a1 = re.search(r"^(a\d+): Menemen\b", istem, re.M).group(1)
        return sema.model_validate({
            "giris": "Yeni bir seçenek:",
            "secimler": [{"aday_id": a1, "ek_aday_idleri": [], "aciklama": "Pratik bir tercih olur."}],
            "kisa_not": "",
        })

    monkeypatch.setattr("src.sohbet_oneri.secim_uret", uret)
    login_with_profile(client, "5555076205", "Gecmis Test", alerjiler=["yer fıstığı"])
    client.post("/api/chat", json={"mesaj": "Akşam ne yesem?", "kimin_icin": "kendim", "conversation_id": "conv-hist"})
    client.post("/api/chat", json={"mesaj": "Yarın sabah kahvaltıda ne yesem?", "kimin_icin": "kendim", "conversation_id": "conv-hist"})
    assert len(gorulen_istemler) == 2
    assert "Akşam ne yesem?" in gorulen_istemler[1] and "Menemen" in gorulen_istemler[1]


# ---------- B.5: Emin değilim yerine eyleme dönük yönlendirme ----------

def test_b5_emin_degilim_mesajlarinda_eyleme_donuk_yonlendirme():
    assert "emin değilim" not in UYGUNLUK_BESIN_BULUNAMADI.casefold()
    assert "emin değilim" not in KISI_BESIN_BELIRSIZ.casefold()
    assert "emin değilim" not in CUREBOT_V2_EMIN_DEGIL_EKI.casefold()
    assert "doktorunuza veya diyetisyeninize" in CUREBOT_V2_EMIN_DEGIL_EKI

    kart_alerji = {
        "yemek": "x gofret",
        "karar": EMIN_DEGIL,
        "gerekce": ["Bu besinin içeriği bilinmiyor."],
        "kural_kimlikleri": ["allergy:icerik_bilinmiyor"],
        "ilac_dipnotlari": [],
        "kombinasyon_notlari": [],
    }
    metin = karar_kisa_cevabi([kart_alerji])
    assert "emin değilim" not in metin.casefold()
    assert "içindekiler" in metin.casefold() or "etiket" in metin.casefold()

    kart_kbh = {
        "yemek": "mercimek çorbası",
        "karar": EMIN_DEGIL,
        "gerekce": ["Böbrek hastalığında evreye göre değişir."],
        "kural_kimlikleri": ["disease-kidney-review:v1"],
        "ilac_dipnotlari": [],
        "kombinasyon_notlari": [],
    }
    metin_kbh = karar_kisa_cevabi([kart_kbh])
    assert "emin değilim" not in metin_kbh.casefold()
    assert "diyetisyen" in metin_kbh.casefold()
