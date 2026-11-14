"""Görev 67 kurucu kararı 1 (14 Kas 2026): ayrıştırıcı DÜŞERSE (None: hata/kota/zaman aşımı) ve hesapta üye varsa
yedek çözümleyici hedefi KESİNLEŞTİREMEZ, yalnız aday önerir. Kullanıcıya hızlı seçenekli "Kimin için?" sorusu
(Kendim / her üye / Tüm aile; yedek yolun bulduğu adaylar başta), metin messages.py'den; LLM çağrılmaz, kota yakılmaz.
Üyesi olmayan hesapta davranış değişmez (self). FAMILY_TERMS / önek tabloları büyütülmez (karar 1b reddedildi).

Ayrıca kurucu kararı 3: market (grocery/health.py) çözümsüz hastalıkta sohbetten gevşek kalamaz.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from src.models import AileUyesi, KullaniciProfili
from src.target_resolution import AYRISTIRILMADI, clarification_prompt, resolve_target_from_message


def _uye(uid, ad, yas, yakinlik=None, cinsiyet="kadın"):
    return AileUyesi(id=uid, ad=ad, yas=yas, yakinlik=yakinlik, cinsiyet=cinsiyet)


ANA = _uye("ana00001", "Kesif", 40, cinsiyet="erkek")
UYELER = [
    _uye("baba0001", "Ahmet", 52, "baba", "erkek"),
    _uye("anne0001", "Fatma", 48, "anne"),
    _uye("cocuk001", "Ela", 9, "çocuk"),
    _uye("kard0001", "Mert", 30, "kardeş", "erkek"),
    _uye("buyuk001", "Hatice", 74, "diğer"),
]
PROFIL = KullaniciProfili(ana_kullanici=ANA, aile_uyeleri=UYELER)
UYESIZ = KullaniciProfili(ana_kullanici=ANA, aile_uyeleri=[])
TUM_SECENEKLER = {"kendim", "aile", *(u.id for u in UYELER)}

# Keşif 66/67 vakaları: ayrıştırıcı düşünce eski sezgi bunları sessizce self'e ya da eksik kümeye indiriyordu.
VAKALAR = [
    ("#32", "Çocuğa simit verebilir miyim?", "kendim"),
    ("#33", "cocuga bulgur pilavi verebilirmiyim", "kendim"),
    ("#44", "Büyükanneme greyfurt verebilir miyim?", "kendim"),
    ("#112", "Çocuğa simit verebilir miyim?", "anne0001"),
    ("#56", "Ailece mantı yiyebilir miyiz?", "kendim"),
    ("#108", "Ailece mantı yiyebilir miyiz?", "baba0001"),
    ("#120", "Çocuğum ve büyükannem greyfurtlu kek yiyebilir mi?", "kendim"),
]


@pytest.mark.parametrize(("vaka", "mesaj", "ipucu"), VAKALAR, ids=[v[0] for v in VAKALAR])
def test_ayristirici_dusunce_uyeli_hesapta_soru_asla_self_ya_da_eksik_kume(vaka, mesaj, ipucu):
    r = resolve_target_from_message(PROFIL, mesaj, ipucu, None, ayristirma=None)
    assert r.needs_clarification and r.target is None and r.scope == "unresolved", vaka
    assert r.reason == "parser_unavailable", vaka
    assert {cid for cid, _ in r.candidates} == TUM_SECENEKLER, vaka  # Kendim + her üye + Tüm aile
    # Yedek yolun bulduğu (ama kesinleştiremediği) aday(lar) başta sıralanır.
    yedek = resolve_target_from_message(PROFIL, mesaj, ipucu, None)
    bulunan = ["aile"] if yedek.scope == "family" else list(yedek.member_ids) or [c for c, _ in yedek.candidates]
    assert [c for c, _ in r.candidates][:len(bulunan)] == bulunan, (vaka, r.candidates)


@pytest.mark.parametrize("onceki", [None, "anne0001", "aile"])
@pytest.mark.parametrize("mesaj", ["Kahvaltıda ne yemeliyim?", "Annem fıstık yiyebilir mi?", "simit"])
def test_ayristirici_dusunce_sureklilik_ve_ipucu_da_kesinlestiremez(mesaj, onceki):
    r = resolve_target_from_message(PROFIL, mesaj, "baba0001", onceki, ayristirma=None)
    assert r.needs_clarification and r.reason == "parser_unavailable"


def test_soru_metni_messages_py_den_ve_secenekleri_sirali_listeler():
    from src.messages import HEDEF_KIMIN_ICIN_SORUSU

    r = resolve_target_from_message(PROFIL, "Ela simit yiyebilir mi?", "kendim", None, ayristirma=None)
    metin = clarification_prompt(r)
    etiketler = [ad for _, ad in r.candidates]
    assert metin == HEDEF_KIMIN_ICIN_SORUSU.format(secenekler=" / ".join(etiketler))
    assert etiketler[0] == "Ela" and "Kendim" in etiketler and "Tüm aile" in etiketler  # yedek yol Ela'yı buldu
    assert metin.index("Ela") < metin.index("Kendim")


@pytest.mark.parametrize(("cevap", "hedef"), [
    ("Kendim", "kendim"), ("kendim", "kendim"), ("Ela", "cocuk001"), ("HATİCE", "buyuk001"), ("Tüm aile", "aile"),
])
def test_secenek_cevabi_birebir_ise_cozulur(cevap, hedef):
    """Seçeneklerden biri BİREBİR yazılırsa (hızlı seçenek cevabı) hedef odur — sezgi değil, sunulan seçeneğin eşlemesi.
    Bu olmadan ayrıştırıcı kesintisinde soru sonsuz döngüye girer."""
    r = resolve_target_from_message(PROFIL, cevap, "anne0001", None, ayristirma=None)
    assert not r.needs_clarification and r.target == hedef


@pytest.mark.parametrize("cevap", ["Ela için", "Ela simit yiyebilir mi", "Kendim ve Ela", "aile"])
def test_secenek_disi_cevap_yine_sorulur(cevap):
    r = resolve_target_from_message(PROFIL, cevap, "kendim", None, ayristirma=None)
    assert r.needs_clarification and r.reason == "parser_unavailable"


def test_ayni_adli_iki_uye_secenek_cevabi_birebir_olsa_da_sorulur():
    profil = KullaniciProfili(ana_kullanici=ANA, aile_uyeleri=[_uye("a1", "Ela", 9, "çocuk"), _uye("a2", "Ela", 50, "anne")])
    r = resolve_target_from_message(profil, "Ela", "kendim", None, ayristirma=None)
    assert r.needs_clarification


@pytest.mark.parametrize(("ad", "cevap"), [("Ahmet", "Ahmet"), ("Kendim", "Kendim"), ("Tüm Aile", "tüm aile")])
def test_secenek_etiketi_sahiple_ya_da_sabit_etiketle_cakisirsa_sorulur(ad, cevap):
    """Bağımsız inceleme DÜŞÜK-1/3: sahip ve üye aynı adlı ("Ahmet") ya da üye adı sabit etiketle aynıysa birebir cevap
    kimin kastedildiğini söylemez → yeniden sorulur."""
    sahip = _uye("ana00002", "Ahmet", 40, cinsiyet="erkek")
    profil = KullaniciProfili(ana_kullanici=sahip, aile_uyeleri=[_uye("c1", ad, 10, "oğul", "erkek")])
    r = resolve_target_from_message(profil, cevap, "kendim", None, ayristirma=None)
    assert r.needs_clarification and r.reason == "parser_unavailable"


@pytest.mark.parametrize("mesaj", [m for _, m, _ in VAKALAR] + ["Kahvaltıda ne yemeliyim?"])
def test_uyesiz_hesapta_ayristirici_none_self_regresyon_yok(mesaj):
    r = resolve_target_from_message(UYESIZ, mesaj, "kendim", None, ayristirma=None)
    beklenen = resolve_target_from_message(UYESIZ, mesaj, "kendim", None)
    assert r == beklenen


def test_ayristirma_verilmedi_deterministik_motor_degismez():
    """Ayrıştırıcının hiç devrede olmadığı çağrı (varsayılan, ör. araç içi `kisi` çözümü) bugünkü motoru kullanır."""
    r = resolve_target_from_message(PROFIL, "Annem fıstık yiyebilir mi?", "kendim", None, ayristirma=AYRISTIRILMADI)
    assert not r.needs_clarification and "anne0001" in r.member_ids


# ---- Uç: profile_context — ayrıştırıcı None → snapshot yok, soru; üyesiz hesapta ayrıştırıcı çağrılmaz -------------

@pytest.mark.parametrize(("profil", "ayr_cagrilir", "soru"), [(PROFIL, True, True), (UYESIZ, False, False)])
def test_profile_context_ayristirici_none(profil, ayr_cagrilir, soru):
    import asyncio

    from src import profile_context

    sahte = AsyncMock(return_value=None)
    with patch("src.sohbet_ayristirici.ayristir", sahte), \
            patch.object(profile_context, "profil_getir_db", return_value=profil):
        snap, r, ayr = asyncio.run(profile_context.resolve_target_snapshot_ayristirarak(
            "hesap", "Çocuğa simit verebilir miyim?", "kendim", db=None))
    assert sahte.await_count == (1 if ayr_cagrilir else 0)
    assert r.needs_clarification is soru
    assert (snap is None) is soru
    if not soru:
        assert r.target == "kendim" and ayr is AYRISTIRILMADI


# ---- HTTP: v1 ve v2 — soru LLM'siz, kota yakılmaz -----------------------------------------------------------------

def _uyeli_hesap(client, telefon):
    from tests.test_api import login_with_profile

    login_with_profile(client, telefon, "Ayr Dustu")
    r = client.post("/api/family/add", json={"ad": "Ela", "yas": 9, "cinsiyet": "kadın", "yakinlik": "çocuk",
                                             "aile_beyan_surumu": "aile-beyan-v1"})
    assert r.status_code == 200, r.text


def test_http_v1_ayristirici_dusunce_soru_graf_cagrilmaz(client, monkeypatch):
    from unittest.mock import MagicMock

    _uyeli_hesap(client, "5556760101")
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", AsyncMock(return_value=None))
    graf = MagicMock()
    monkeypatch.setattr("src.routers.chat.langgraph_app", graf)
    res = client.post("/api/chat", json={"mesaj": "Çocuğa simit verebilir miyim?", "kimin_icin": "kendim"})
    assert res.status_code == 200
    assert "Bu soru kimin için?" in res.text and "Tüm aile" in res.text
    assert res.headers.get("X-CureMenu-Resolution-Source") == "parser_unavailable"
    assert "X-CureMenu-Resolved-Target" not in res.headers
    assert not graf.astream.called


def test_http_v2_ayristirici_dusunce_netlestirme_kota_yakilmaz(client, monkeypatch):
    from unittest.mock import MagicMock

    from src.config import settings

    monkeypatch.setattr(settings, "CUREBOT_V2", True)
    _uyeli_hesap(client, "5556760102")
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", AsyncMock(return_value=None))
    kota = MagicMock()
    monkeypatch.setattr("src.routers.chat_v2.kota_tuket_veya_reddet", kota)
    g = client.post("/api/chat/v2", json={"mesaj": "Ailece mantı yiyebilir miyiz?", "kimin_icin": "kendim"}).json()
    assert g["mod"] == "netlestirme" and g["kartlar"] == [] and g["reply"].startswith("Bu soru kimin için?")
    assert not kota.called


# ---- Kurucu kararı 3: market çözümsüz hastalıkta sohbetten gevşek kalamaz ---------------------------------------

@pytest.mark.parametrize("urun", ["elma", "süt", "simit", "pirinç"])
def test_market_cozumsuz_hastalik_emin_degilim(urun):
    from src.grocery.health import assess_item_health
    from src.quality.besin_karari import EMIN_DEGIL, karar_kartlari
    from src.quality.food_constraints import resolve_food_constraints

    hastalik = ["xyz hastalığı"]
    fc = resolve_food_constraints({"hastaliklar": hastalik})
    assert fc.unresolved_profile_items  # tek kaynak
    assert karar_kartlari(fc, [], hastalik, [urun])[0].karar == EMIN_DEGIL  # sohbet kartı
    sonuc = assess_item_health(urun, allergies=[], diseases=hastalik)
    assert sonuc.status in {"unknown", "avoid"}, (urun, sonuc)


def test_market_cozumlu_hastalik_davranisi_degismez():
    """Çözülen hastalıkta (diyabet) alerjisiz market yolu Görev 50d'deki gibi kendi sonucunu verir (sıkılaşma yalnız
    çözümsüz öğede)."""
    from src.grocery.health import _kural_motoru_degerlendirmesi, assess_item_health

    for urun in ("elma", "süt"):
        assert assess_item_health(urun, allergies=[], diseases=["tip 2 diyabet"]) == _kural_motoru_degerlendirmesi(
            urun, allergies=[], diseases=["tip 2 diyabet"])
