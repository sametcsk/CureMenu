"""Görev 72 K3: tanınmayan ilaç, hastalık/alerji ile aynı yoldan `unresolved_profile_items`'a girer.

- Tek çözüm noktası: `resolve_food_constraints`; alt küme `unresolved_medication_items` (gerekçe/mesaj için).
- Tanınma yalnız mevcut ilaç kataloğundan (`canonical_medication_name`); "tansiyon ilacı" için özel liste YOK.
- Kart seviyesi değişmez (Emin değilim) ve kural kimliği aynı kalır (`medication:unknown`); gerekçe ilacın adını gösterir.
- Plan → 422 + yönlendirici mesaj (messages.py). Profil kaydı reddedilmez; yanıt `taninmayan_ilaclar` döndürür.
- Ad loga yazılmaz (zero-PHI).
"""
from __future__ import annotations

import logging

from src.messages import ILAC_TANINMADI_MESAJI, HASTALIK_ALANI_DUZELT
from src.quality.besin_karari import EMIN_DEGIL, besin_karari
from src.quality.food_constraints import resolve_food_constraints

AD = "Tansiyon ilacı"


def test_tek_cozum_noktasi_unresolved_profile_items():
    fc = resolve_food_constraints({"ilaclar": [AD, "metformin"]})
    assert fc.unresolved_profile_items == (AD,)
    assert fc.unresolved_medication_items == (AD,)
    assert fc.unresolved_allergy_items == ()


def test_taninan_ilac_cozumsuz_sayilmaz():
    fc = resolve_food_constraints({"ilaclar": ["metformin", "Levotiroksin"]})
    assert fc.unresolved_profile_items == () and fc.unresolved_medication_items == ()


def test_kart_seviyesi_ve_kimligi_ayni_gerekce_ilac_adini_gosterir():
    fc = resolve_food_constraints({"ilaclar": [AD]})
    kart = besin_karari(fc, [AD], [], "elma")
    assert kart.karar == EMIN_DEGIL
    assert kart.kural_kimlikleri == ("medication:unknown",)
    assert any(AD in g for g in kart.gerekce)
    assert HASTALIK_ALANI_DUZELT not in kart.gerekce  # ilaç, hastalık alanı metnini almaz


def _profil(client, telefon, ilaclar):
    from tests.test_api import login_with_profile

    login_with_profile(client, telefon, "Ilac Test", ilaclar=ilaclar)


def test_plan_422_ve_yonlendirici_mesaj(client, monkeypatch, caplog):
    from unittest.mock import MagicMock

    _profil(client, "5557272301", [AD])
    kota = MagicMock()
    monkeypatch.setattr("src.routers.tools.kota_tuket_veya_reddet", kota)
    with caplog.at_level(logging.DEBUG):
        res = client.post("/api/weekly-plan", json={"kimin_icin": "kendim"})
    assert res.status_code == 422
    hata = res.json()["error"]
    assert hata["code"] == "UNRESOLVED_PROFILE_HEALTH"
    assert hata["message"] == ILAC_TANINMADI_MESAJI.format(ad=AD)
    assert not kota.called  # LLM'e ve kotaya ulaşmadan
    assert AD not in caplog.text  # zero-PHI: ilaç adı loga yazılmaz


def test_profil_kaydi_reddedilmez_taninmayan_ilaclari_dondurur(client):
    _profil(client, "5557272302", [])
    res = client.post("/api/profile/save", json={
        "kullanici_adi": "Ilac Test", "ad": "Ali", "yas": 31, "cinsiyet": "erkek",
        "hastaliklar": [], "alerjiler": [], "ilaclar": [AD, "metformin"],
    })
    assert res.status_code == 200
    assert res.json()["taninmayan_ilaclar"] == [AD]
    me = client.get("/api/profile/me").json()
    ana_id = me["profil"]["ana_kullanici"]["id"]
    assert me["taninmayan_ilaclar"][ana_id] == [AD]  # profil ekranındaki kalıcı uyarının verisi


def test_aile_uyesi_ekleme_taninmayan_ilaclari_dondurur(client):
    _profil(client, "5557272303", [])
    res = client.post("/api/family/add", json={"ad": "Ayse", "yas": 60, "cinsiyet": "kadın", "ilaclar": [AD],
                                               "aile_beyan_surumu": "aile-beyan-v1"})
    assert res.status_code == 200
    assert res.json()["taninmayan_ilaclar"] == [AD]
    me = client.get("/api/profile/me").json()
    assert me["taninmayan_ilaclar"][res.json()["uye_id"]] == [AD]


def test_menu_profil_dogrulanamadi_ilac_adini_gosterir_profile_yonlendirir_loga_yazmaz(caplog):
    """Kurucu şartı (Görev 72): menüdeki "profil doğrulanamadı" mesajı tanınmayan ilacın ADINI gösterir ve profile
    yönlendirir; ad loga yazılmaz. LLM çağrılmaz (çözümsüz profilde sınıflandırma yapılmaz)."""
    from src.menu_agent import menu_markdown, menu_yapisal_analiz
    from src.messages import ILAC_TANINMADI_MENU
    from src.models import AileUyesi, Cinsiyet, KullaniciProfili
    from src.profile_context import resolve_profile_snapshot_from_profile

    profil = KullaniciProfili(ana_kullanici=AileUyesi(id="a1", ad="Ayse", yas=60, cinsiyet=Cinsiyet.KADIN, ilaclar=[AD]))
    snap = resolve_profile_snapshot_from_profile("hesap", profil, "kendim")
    with caplog.at_level(logging.DEBUG):
        sonuc = menu_yapisal_analiz("Mercimek çorbası\nKarnıyarık", snap)
    assert sonuc.durum == "profil_dogrulanamadi" and sonuc.tanimlanamayan_ilac == [AD]
    metin = menu_markdown(sonuc)
    assert ILAC_TANINMADI_MENU.format(ad=AD) in metin and "Profil ekranında" in metin
    assert "durumunu tanıyamadık" not in metin  # yalnız ilaç çözümsüzse genel metin eklenmez
    assert AD not in caplog.text


def _snap(ilaclar, hastaliklar=()):
    from src.models import AileUyesi, Cinsiyet, KullaniciProfili
    from src.profile_context import resolve_profile_snapshot_from_profile

    uye = AileUyesi(id="a1", ad="Ayse", yas=60, cinsiyet=Cinsiyet.KADIN, ilaclar=list(ilaclar), hastaliklar=list(hastaliklar))
    return resolve_profile_snapshot_from_profile("hesap", KullaniciProfili(ana_kullanici=uye), "kendim")


def test_llm_araci_cozumsuz_profil_mesaji_ilac_adini_icermez():
    """Güvenlik kapısı (llm_payload): `_unresolved_engeli` metni araç sonucu olarak ajan LLM'ine döner; ilaç adı oraya
    gitmez (ad yalnız arayüze). Hastalık öğesi varsa metin eskisiyle aynı kalır (kapının fail-closed eşleşmesi)."""
    from src.curebot_tools import _unresolved_engeli
    from src.messages import unresolved_profil_hatasi

    _, hata = _unresolved_engeli(_snap([AD]))
    assert hata and AD not in hata  # yine fail-closed (araç durur), ad yok
    _, hata = _unresolved_engeli(_snap([AD], ["Zorbex sendromu"]))
    assert hata == unresolved_profil_hatasi(["Zorbex sendromu"])


def test_karar_karti_llm_sozlugu_ilac_adini_icermez_arayuz_sozlugu_icerir():
    fc = resolve_food_constraints({"ilaclar": [AD]})
    kart = besin_karari(fc, [AD], [], "elma")
    assert AD in str(kart.sozluk())  # arayüz: kurucu şartı, ad görünür
    llm = kart.sozluk(llm=True)
    assert AD not in str(llm) and llm["karar"] == EMIN_DEGIL and llm["gerekce"]


def test_v2_besin_karar_araci_ilac_adini_llme_vermez():
    from types import SimpleNamespace

    from src.curebot_v2.araclar import besin_karar

    sonuc = besin_karar.calistir(SimpleNamespace(snapshot=_snap([AD]), ilaclar=None), besin_karar.Girdi(adlar=["elma"]))
    assert AD not in str(sonuc) and sonuc["veri"]["kartlar"][0]["karar"] == EMIN_DEGIL


def test_sohbet_gecmisi_kaydinda_ilac_adi_gizlenir(client):
    """Bağımsız inceleme YÜKSEK-2: kart metni (adlı) `interaction_logs.cevap`a yazılıp sonraki turda LLM geçmişi olarak
    gidiyordu. Tek yazıcı `etkilesim_logla` adı şablondan türetilen kalıpla gizler; kalan metin anlamını korur."""
    from src.database import etkilesim_logla, get_connection, loglari_getir_db
    from src.messages import ILAC_TANINMADI_GEREKCE, ILAC_TANINMADI_MENU

    _profil(client, "5557272304", [])
    cevap = f"Elma: Emin değilim. {ILAC_TANINMADI_GEREKCE.format(ad=AD)} {ILAC_TANINMADI_MENU.format(ad=AD)}"
    with get_connection() as conn:
        etkilesim_logla("5557272304", "", "CureBot", f"{AD} kullanıyorum", cevap, None, conn=conn)
        kayit = loglari_getir_db("5557272304", limit=1, conn=conn)[0]
    assert AD not in kayit["cevap"] and "kural tabanında tanınmıyor" in kayit["cevap"]
    assert AD in kayit["istek"]  # kullanıcının kendi yazdığı istek şablon değil: dokunulmaz (yalnız üretilen metin)


def test_kisaltma_siniri_sablonu_bolse_de_ad_gizlenir(client):
    """2. tur inceleme ORTA-A: maske kısaltmadan ÖNCE uygulanır (geçmiş 3000, redact 4000 karakterde keser)."""
    from src.database import etkilesim_logla, get_connection, loglari_getir_db
    from src.messages import ILAC_TANINMADI_GEREKCE, ilac_adlarini_gizle
    from src.routers.chat import CHAT_HISTORY_RESPONSE_LIMIT, _history_response_text

    gerekce = ILAC_TANINMADI_GEREKCE.format(ad=AD)
    kesik = "x" * (CHAT_HISTORY_RESPONSE_LIMIT - 40) + gerekce
    assert AD not in _history_response_text(kesik)
    _profil(client, "5557272305", [])
    with get_connection() as conn:
        etkilesim_logla("5557272305", "", "CureBot", "soru", "y" * 3960 + gerekce, None, conn=conn)
        assert AD not in loglari_getir_db("5557272305", limit=1, conn=conn)[0]["cevap"]
    assert "kan\naryamab" not in ilac_adlarini_gizle(ILAC_TANINMADI_GEREKCE.format(ad="kan\naryamab"))  # DÜŞÜK-1


def test_arayuz_ilac_onerileri_katalogdan_hardcode_yok():
    """Girişte öneri listesi yalnız katalogdan (/api/public/metinler yaygin_ilaclar); ön yüzde sabit ilaç listesi yok."""
    from pathlib import Path

    kaynak = Path("frontend/app.js").read_text(encoding="utf-8")
    assert "'metformin'" not in kaynak and "'warfarin'" not in kaynak


def test_profil_ekrani_taninmayan_ilac_uyarisi_kacisli():
    from pathlib import Path

    kaynak = Path("frontend/modules/profile-family-manager.js").read_text(encoding="utf-8")
    assert "data.taninmayan_ilaclar" in kaynak
    govde = kaynak.split("function ilacTaninmadiUyarisi(memberId) {", 1)[1].split("\n}", 1)[0]
    assert "escapeHtml(v)" in govde  # ilaç adı kullanıcı verisi: HTML olarak yorumlanmaz
