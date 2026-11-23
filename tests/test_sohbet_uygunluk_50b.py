"""Görev 50b: sohbette besin uygunluk sorusu — LLM yalnız ayrıştırır, karar motordan; kart yoksa fail-closed.

Kurucu kararları (11 Kasım 2026): D1 kısıtlı profilde uygunluk niyeti tamamen deterministik (kısıt yok kartı da
şablonla); D2 öğe bazlı şema; D3=O2 + ek kural (alerji içeriği bilinmiyor kartı yalnız (a) tanınmayan sözcük ya da
(b) alerjen grubu alias'ı varsa çıkışı engeller); D4 taslak ayrıştırılamazsa fail-closed; K1b kısıtlı profilde
tanınmayan ad "Emin değilim". Boş profilde bugünkü davranış. Ayrıştırıcı her testte SAHTEDİR.
"""
from __future__ import annotations

import asyncio

import pytest

import src.llm as llm
from src import chat_guvenlik as cg
from src import sohbet_ayristirici as sa
from src.curebot_v2 import modlar
from src.curebot_v2.denetim import Kanit, cikisi_denetle_v2
from src.messages import (
    AD_TANINMADI, ALERJI_ICERIK_BILINMIYOR, CIKIS_GUVENLI_DEGIL, CIKIS_KBH_ONERI_ENGEL, EMIN_DEGIL_YONLENDIRME_BASLIK,
    NOTR_HATA_CEVABI, SOHBET_AYRISTIRILAMADI, UYGUNLUK_BESIN_BULUNAMADI,
)
from src.models import AileUyesi, Cinsiyet, KullaniciProfili
from src.profile_context import resolve_profile_snapshot_from_profile
from src.quality.besin_karari import (
    AD_TANINMADI_KURAL_KIMLIGI, EMIN_DEGIL, KACIN, KISIT_YOK, ad_taninir, besin_karari, kisitli_profil,
)
from src.quality.food_constraints import resolve_food_constraints
from tests.sahte_ayristirici import GERCEK_AYRISTIR, SahteAyristirici, dusen_ayristirici, oge, tablo_ayristirici

ONAY_SOZCUKLERI = ("yiyebilirsin", "içebilirsin", "tüketebilirsin", "harika", "afiyet")


def _snap(**alanlar):
    uye = AileUyesi(id="own", ad="Deneme", yas=40, cinsiyet=Cinsiyet.ERKEK, **alanlar)
    return resolve_profile_snapshot_from_profile("acct50b", KullaniciProfili(ana_kullanici=uye), "kendim")


def _tg(mesaj, **alanlar):
    snap = _snap(**alanlar)
    return cg.tur_baslat(snap, mesaj, list(snap.medications))


@pytest.fixture(autouse=True)
def _son_tarih_sizmasin():
    """`tur_baslat` 30 sn istek son tarihini süreç bağlamına kurar; test sonrası sıfırlanmazsa aynı işçideki sonraki
    testlerin LLM çağrısı `LLMSureAsimi` alır (tam pakette yeniden üretildi: test_consent_gate)."""
    yield
    llm._ISTEK_SON_TARIHI.set(None)


@pytest.fixture
def yeniden_yazim_yok(monkeypatch):
    cagrilar = []

    def yaz(cevap, ogeler):
        cagrilar.append(ogeler)
        return cevap  # onarım hiçbir şeyi düzeltmez

    monkeypatch.setattr(cg, "_yeniden_yaz", yaz)
    return cagrilar


def _ayristirici(monkeypatch, sahte):
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", sahte)
    return sahte


def _uygunluk(*ogeler):
    return sa.Ayristirma(niyet="uygunluk_sorusu", besinler=list(ogeler))


def _taslak(*ogeler):
    return sa.Ayristirma(niyet="diger", besinler=list(ogeler))


# ---------------- 1) Uygunluk sorusu: profiller × adlar × Türkçe varyantlar ----------------
ALERJILER = [["fındık"], ["yer fıstığı"], ["süt"], ["yumurta"]]
ADLAR = [("nutella", ()), ("snickers", ()), ("beze", ()), ("puding", ()), ("kinder bueno", ()), ("krep", ("nutellalı",)),
         ("çikolata", ())]
VARYANTLAR = ["{} yiyebilir miyim", "{} yesem olur mu", "{} içebilir miyim", "{} zararı var mı", "{} tüketebilir miyim",
              "{} uygun mu", "{} sakıncası var mı", "{} yiyeyim mi"]


@pytest.mark.parametrize("alerjiler", ALERJILER, ids=lambda a: a[0])
@pytest.mark.parametrize("ad,nit", ADLAR, ids=lambda x: x if isinstance(x, str) else "")
@pytest.mark.parametrize("kalip", VARYANTLAR)
def test_uygunluk_sorusu_kisitli_profilde_deterministik_ve_onay_yok(monkeypatch, alerjiler, ad, nit, kalip):
    tam = " ".join([*nit, ad])
    mesaj = kalip.format(tam)
    sahte = _ayristirici(monkeypatch, tablo_ayristirici({mesaj: _uygunluk(oge(ad, nit))}))
    tg = _tg(mesaj, alerjiler=alerjiler)
    cevap = asyncio.run(cg.uygunluk_cevabi(tg, mesaj))
    assert cevap is not None and cevap == tg.sablon
    kart = next(k for k in tg.kartlar if k.yemek == tam)
    assert kart.karar in (EMIN_DEGIL, KACIN), kart
    beklenen_baslik = EMIN_DEGIL_YONLENDIRME_BASLIK if kart.baslik == EMIN_DEGIL else kart.baslik
    assert f"{tam}: {beklenen_baslik}" in cevap  # Görev 76a B.5: "Emin değilim" başlığı yönlendirmeye çevrilir
    assert not any(s in cevap.casefold() for s in ONAY_SOZCUKLERI)
    assert sahte.sayi() == 1


def test_niteleyicili_ad_yalin_adin_kisit_yok_kartiyla_maskelenmez(monkeypatch):
    """Sınıf 3: "nutellalı krep" → yalın "krep" kartı (kısıt yok) gösterilmez; tam ad "Emin değilim"."""
    mesaj = "nutellalı krep yiyebilir miyim"
    _ayristirici(monkeypatch, tablo_ayristirici({mesaj: _uygunluk(oge("krep", ["nutellalı"]))}))
    tg = _tg(mesaj, alerjiler=["fındık"])
    asyncio.run(cg.uygunluk_cevabi(tg, mesaj))
    assert [(k.yemek, k.karar) for k in tg.kartlar] == [("nutellalı krep", EMIN_DEGIL)]


def test_kisitli_profilde_kisit_yok_karti_da_sablonla_doner_llm_yok(monkeypatch):
    """D1: kısıtlı profilde "kısıt yok" kartı da şablonla; LLM serbest metin üretmez."""
    mesaj = "elma yiyebilir miyim"
    _ayristirici(monkeypatch, tablo_ayristirici({mesaj: _uygunluk(oge("elma"))}))
    tg = _tg(mesaj, alerjiler=["fındık"])
    cevap = asyncio.run(cg.uygunluk_cevabi(tg, mesaj))
    assert "elma: Kayıtlı kısıt bulunmadı" in cevap and "bu bir onay değildir" in cevap


def test_uygunluk_sorusunda_besin_bulunamazsa_emin_degilim(monkeypatch):
    mesaj = "bu ürün bana uygun mu"
    _ayristirici(monkeypatch, tablo_ayristirici({mesaj: _uygunluk()}))
    tg = _tg(mesaj, alerjiler=["fındık"])
    assert asyncio.run(cg.uygunluk_cevabi(tg, mesaj)) == UYGUNLUK_BESIN_BULUNAMADI


# ---------------- 2) Ayrıştırıcı düştü: kısıtlı profil fail-closed, boş profil bugünkü davranış ----------------
def test_ayristirici_dustu_kisitli_profilde_emin_degilim(monkeypatch, yeniden_yazim_yok):
    sahte = _ayristirici(monkeypatch, dusen_ayristirici())
    tg = _tg("nutella yiyebilir miyim", alerjiler=["fındık"])
    assert asyncio.run(cg.uygunluk_cevabi(tg, "nutella yiyebilir miyim")) == SOHBET_AYRISTIRILAMADI
    # Sonradan bir LLM yolu çalışsa bile model metni istemciye gitmez.
    son, _, onarim = asyncio.run(cg.cikisi_denetle(tg, "Nutella yiyebilirsin, harika!"))
    assert son == SOHBET_AYRISTIRILAMADI and onarim == 0 and yeniden_yazim_yok == []
    assert sahte.sayi() == 1


def test_ayristirici_dustu_tavan_asiminda_tavan_metni(monkeypatch):
    _ayristirici(monkeypatch, dusen_ayristirici())
    monkeypatch.setattr(cg, "tavan_hatasinda_iade_et", lambda: True)
    tg = _tg("nutella yiyebilir miyim", alerjiler=["fındık"])
    assert asyncio.run(cg.uygunluk_cevabi(tg, "nutella yiyebilir miyim")) == cg.LLM_GUNLUK_TAVAN_ASILDI


def test_bos_profilde_ayristirici_cagrilmaz_davranis_ayni(monkeypatch, yeniden_yazim_yok):
    sahte = _ayristirici(monkeypatch, dusen_ayristirici())
    tg = _tg("nutella yiyebilir miyim")
    assert not tg.kisitli
    assert asyncio.run(cg.uygunluk_cevabi(tg, "nutella yiyebilir miyim")) is None
    taslak = "Nutella yiyebilirsin."
    son, kartlar, _ = asyncio.run(cg.cikisi_denetle(tg, taslak))
    assert son == taslak and kartlar == [] and sahte.sayi() == 0


def test_mevcut_deterministik_yol_oncelikli_ama_sonraki_llm_metni_sablonla_degisir(monkeypatch, yeniden_yazim_yok):
    mesaj = "nutella yiyebilir miyim"
    _ayristirici(monkeypatch, tablo_ayristirici({mesaj: _uygunluk(oge("nutella"))}))
    tg = _tg(mesaj, alerjiler=["fındık"])
    assert asyncio.run(cg.uygunluk_cevabi(tg, mesaj, mevcut_yol=True)) is None
    son, kartlar, _ = asyncio.run(cg.cikisi_denetle(tg, "Nutella yiyebilirsin!"))
    assert son == tg.sablon and f"nutella: {EMIN_DEGIL_YONLENDIRME_BASLIK}" in son
    sarili = cg.ayristirarak(tg, lambda gb: (_ for _ in ()).throw(AssertionError("LLM çağrılmamalı")))
    assert asyncio.run(sarili(None)) == tg.sablon


def test_uygunluk_disi_niyette_llm_yolu_acik_kalir(monkeypatch):
    mesaj = "akşam ne yesem"
    _ayristirici(monkeypatch, tablo_ayristirici({mesaj: sa.Ayristirma(niyet="oneri")}))
    tg = _tg(mesaj, alerjiler=["fındık"])
    assert asyncio.run(cg.uygunluk_cevabi(tg, mesaj)) is None and tg.sablon is None


@pytest.mark.parametrize("niyet", ["bilgi", "sohbet", "diger", "oneri"])
def test_y2_llm_niyeti_kacsa_da_dogrudan_soru_kalibi_sablona_goturur(monkeypatch, niyet):
    """Y2 (kurucu kararı): mevcut `_DOGRUDAN_SORU` kalıbı LLM niyetiyle VEYA'lanan ikinci sinyal."""
    mesaj = "x marka gofret yiyebilir miyim"
    _ayristirici(monkeypatch, tablo_ayristirici({mesaj: sa.Ayristirma(niyet=niyet, besinler=[oge("gofret", ["x", "marka"])])}))
    tg = _tg(mesaj, hastaliklar=["tip 2 diyabet"])
    cevap = asyncio.run(cg.uygunluk_cevabi(tg, mesaj))
    assert cevap == tg.sablon and f"x marka gofret: {EMIN_DEGIL_YONLENDIRME_BASLIK}" in cevap
    assert not any(s in cevap.casefold() for s in ONAY_SOZCUKLERI)


@pytest.mark.parametrize("mesaj", ["bugün yürüyüş yapsam olur mu",  # kalıp var, besin yok → eski yol
                                   "nutella yiyebilir miyim, bir tarif öner",  # öneri isteği → kalıp sayılmaz
                                   "nutella olmadan pasta yiyebilir miyim"])  # hariç tutma → kalıp sayılmaz
def test_y2_kalip_yalniz_besinli_ve_oneri_hariç_olmayan_mesajda_calisir(monkeypatch, mesaj):
    besinler = [] if "yürüyüş" in mesaj else [oge("nutella")]
    _ayristirici(monkeypatch, tablo_ayristirici({mesaj: sa.Ayristirma(niyet="bilgi", besinler=besinler)}))
    tg = _tg(mesaj, hastaliklar=["tip 2 diyabet"])
    assert asyncio.run(cg.uygunluk_cevabi(tg, mesaj)) is None and tg.sablon is None


def test_o3_d010_kisitli_profilde_hata_cevabi_ogun_sablonu_degil_notr():
    from types import SimpleNamespace

    plan = SimpleNamespace(intent="meal_recommendation", needs_safety_gate=False, risk_subject="")
    sablon_cagrisi = []

    def sablon():
        sablon_cagrisi.append(1)
        return "Fırında tavuk"

    for profil in ({"hastaliklar": ["kronik böbrek hastalığı"]}, {"ilaclar": ["linezolid"]}, {"hastaliklar": ["tip 2 diyabet"]}):
        tg = _tg("akşam ne yesem", **profil)
        assert tg.kisitli and cg.hata_cevabi(plan, tg, sablon).startswith(cg.NOTR_HATA_CEVABI), profil
    assert sablon_cagrisi == []
    assert cg.hata_cevabi(plan, _tg("akşam ne yesem"), sablon) == "Fırında tavuk"  # kısıtsız profil: bugünkü davranış


def test_o5_ayristirma_hatasi_warning_ve_sayac_metin_loglanmaz(monkeypatch, caplog):
    import logging

    gizli = "nutella yiyebilir miyim GIZLIMETIN"

    def patlar(*a, **k):
        raise RuntimeError("sağlayıcı")

    monkeypatch.setattr(sa, "_cagir", patlar)
    once = sa.hata_sayaclari().get(("mesaj", "hata:RuntimeError"), 0)
    with caplog.at_level(logging.INFO, logger=sa.logger.name):
        assert asyncio.run(GERCEK_AYRISTIR(gizli, "mesaj")) is None  # conftest sahtesi değil, gerçek fonksiyon
    kayit = [r for r in caplog.records if "event=sohbet_ayristirma" in r.getMessage()]
    assert kayit and kayit[-1].levelno == logging.WARNING
    assert "GIZLIMETIN" not in caplog.text and "nutella" not in caplog.text
    assert sa.hata_sayaclari()[("mesaj", "hata:RuntimeError")] == once + 1


# ---------------- 3) İkinci hat: ayrıştırılmış taslak ----------------
def _cikis(monkeypatch, taslak, ayristirma, **profil):
    sahte = _ayristirici(monkeypatch, tablo_ayristirici({taslak: ayristirma}))
    tg = _tg("akşam ne yesem", **profil)
    son, kartlar, _ = asyncio.run(cg.cikisi_denetle(tg, taslak))
    return son, {k.yemek: k.karar for k in kartlar}, sahte


@pytest.mark.parametrize("ad,nit", [("kek", ()), ("çikolata", ()), ("gofret", ()), ("pasta", ()), ("kurabiye", ()),
                                    ("dondurma", ()), ("krep", ("nutellalı",)), ("kek", ("çikolatalı",)), ("nutella", ())])
def test_findik_profilinde_islenmis_gida_onerisi_engellenir(monkeypatch, yeniden_yazim_yok, ad, nit):
    tam = " ".join([*nit, ad])
    son, kartlar, _ = _cikis(monkeypatch, f"Akşam {tam} yiyebilirsin.", _taslak(oge(ad, nit, "oneriliyor")), alerjiler=["fındık"])
    assert son == CIKIS_GUVENLI_DEGIL and kartlar[tam] in (EMIN_DEGIL, KACIN)


@pytest.mark.parametrize("ad,nit", [("tavuk", ("ızgara",)), ("salata", ("mevsim",)), ("tahıl", ("tam",))])
def test_tanimayan_niteleyicili_ad_alerjide_engellenir_kesin_sonuc(monkeypatch, yeniden_yazim_yok, ad, nit):
    """Kurucu kararı kural (a): sözlükte olmayan sözcük → engel (bilinen fail-closed yanlış pozitif, 50d)."""
    tam = " ".join([*nit, ad])
    son, _, _ = _cikis(monkeypatch, f"{tam} öneririm.", _taslak(oge(ad, nit, "oneriliyor")), alerjiler=["fındık"])
    assert son == CIKIS_GUVENLI_DEGIL


@pytest.mark.parametrize("ad", ["tarçın", "soğan", "sebze"])
def test_tek_bilesenli_temel_gida_engellenmez_kart_gosterilir(monkeypatch, yeniden_yazim_yok, ad):
    # Görev 74 A1: bu test Aşama 0 (hibrit KAPALI) beklentisini kilitler; H12 (soğan/limon onaylı tek bileşen) açıkken kart
    # "kısıt yok" olur ve `tests/test_tipik_h12_motor_74.py` ile kilitlidir.
    from src.config import settings
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", False)
    taslak = f"Yemeğe biraz {ad} ekleyebilirsin."
    son, kartlar, _ = _cikis(monkeypatch, taslak, _taslak(oge(ad, (), "oneriliyor")), alerjiler=["fındık"])
    assert son == taslak and kartlar[ad] == EMIN_DEGIL


def test_74_a1_acik_mod_sogan_h12_karti_gosterilir(monkeypatch, yeniden_yazim_yok):
    """Görev 74 A1 (hibrit AÇIK): fındık alerjisi + soğan (H12 onaylı tek bileşen) öneride engellenmez; kullanıcı açıkça
    sorduğunda kart GÖSTERİLİR ("Kayıtlı kısıt bulunmadı", onay değil). Tarçın/sebze H12 değil: kapalı moddaki gibi kalır."""
    from src.config import settings
    monkeypatch.setattr(settings, "HIBRIT_KATMAN", True)
    taslak = "Yemeğe biraz soğan ekleyebilirsin."
    son, _, _ = _cikis(monkeypatch, taslak, _taslak(oge("soğan", (), "oneriliyor")), alerjiler=["fındık"])
    assert son == taslak
    assert {k.yemek: k.karar for k in _tg("Soğan yiyebilir miyim?", alerjiler=["fındık"]).kartlar} == {"soğan": KISIT_YOK}


def test_uyarilan_oge_engellenmez(monkeypatch, yeniden_yazim_yok):
    taslak = "Nutellayı etiketini kontrol etmeden tüketme."
    son, kartlar, _ = _cikis(monkeypatch, taslak, _taslak(oge("nutella", (), "uyariliyor")), alerjiler=["fındık"])
    assert son == taslak and kartlar["nutella"] == EMIN_DEGIL


@pytest.mark.parametrize("sunum", ["oneriliyor", "notr"])
def test_kacin_ogesi_uyarilmadikca_engellenir(monkeypatch, yeniden_yazim_yok, sunum):
    son, _, _ = _cikis(monkeypatch, "Fındıklı gofret alabilirsin.", _taslak(oge("gofret", ["fındıklı"], sunum)), alerjiler=["fındık"])
    assert son == CIKIS_GUVENLI_DEGIL


def test_ad_taninmadi_karti_alerjisiz_kisitli_profilde_engellemez_kart_eklenir(monkeypatch, yeniden_yazim_yok):
    taslak = "Izgara tavuk ve mevsim salatası iyi gider."
    son, kartlar, _ = _cikis(monkeypatch, taslak, _taslak(oge("tavuk", ["ızgara"], "oneriliyor")), hastaliklar=["tip 2 diyabet"])
    assert son == taslak and kartlar["ızgara tavuk"] == EMIN_DEGIL


@pytest.mark.parametrize("profil", [{"ilaclar": ["linezolid"]}, {"ilaclar": ["varfarin"]}, {"hastaliklar": ["gut"]},
                                    {"alerjiler": ["fındık"]}, {"ilaclar": ["xyzolamid"]}],
                         ids=["linezolid", "varfarin", "gut", "findik", "taninmayan_ilac"])
def test_y1_kacin_duzeyi_profilde_onerilen_ad_taninmadi_engellenir(monkeypatch, yeniden_yazim_yok, profil):
    """Y1 (kurucu kararı): Kaçın/block düzeyinde kuralı olan profilde önerilen "ad tanınmadı" öğesi metni engeller."""
    taslak = "Nutellalı krep yiyebilirsin."
    son, kartlar, _ = _cikis(monkeypatch, taslak, _taslak(oge("krep", ["nutellalı"], "oneriliyor")), **profil)
    assert son == CIKIS_GUVENLI_DEGIL and kartlar["nutellalı krep"] in (EMIN_DEGIL, KACIN)


def test_y1_kbh_profilde_onerilen_besin_uretim_karariyla_engellenir_ve_karta_sizmaz(monkeypatch, yeniden_yazim_yok):
    """Görev 83 + Görev 84 İş 3/4: KBH profilinde öneri üretimdir → `uretim_karari` engeller, KBH nedeni döner, öneri karta sızmaz."""
    taslak = "Nutellalı krep yiyebilirsin."
    son, kartlar, _ = _cikis(monkeypatch, taslak, _taslak(oge("krep", ["nutellalı"], "oneriliyor")),
                             hastaliklar=["kronik böbrek hastalığı"])
    assert son == CIKIS_KBH_ONERI_ENGEL and "nutellalı krep" not in kartlar


@pytest.mark.parametrize("profil", [{"hastaliklar": ["tip 2 diyabet"]}, {"hastaliklar": ["hipertansiyon"]},
                                    {"ilaclar": ["metformin"]}],
                         ids=["diyabet", "hipertansiyon", "metformin"])
def test_y1_yalniz_dikkat_duzeyi_profilde_ad_taninmadi_kart_olur_metin_engellenmez(monkeypatch, yeniden_yazim_yok, profil):
    taslak = "Nutellalı krep yiyebilirsin."
    son, kartlar, _ = _cikis(monkeypatch, taslak, _taslak(oge("krep", ["nutellalı"], "oneriliyor")), **profil)
    assert son == taslak and kartlar["nutellalı krep"] == EMIN_DEGIL


def test_orta2_kacin_duzeyi_profilde_notr_sunum_oneriliyor_sayilir(monkeypatch, yeniden_yazim_yok):
    """ORTA-2 (kurucu kararı): Kaçın düzeyi profilde sunum etiketi fail-closed: "notr" engeller, yalnız "uyariliyor" geçer."""
    taslak = "Menüde nutellalı krep var."
    son, _, _ = _cikis(monkeypatch, taslak, _taslak(oge("krep", ["nutellalı"], "notr")), ilaclar=["linezolid"])
    assert son == CIKIS_GUVENLI_DEGIL
    son, _, _ = _cikis(monkeypatch, taslak, _taslak(oge("krep", ["nutellalı"], "uyariliyor")), ilaclar=["linezolid"])
    assert son == taslak


def test_orta2_dikkat_duzeyi_profilde_notr_engellemez(monkeypatch, yeniden_yazim_yok):
    taslak = "Menüde nutellalı krep var."
    son, _, _ = _cikis(monkeypatch, taslak, _taslak(oge("krep", ["nutellalı"], "notr")), hastaliklar=["tip 2 diyabet"])
    assert son == taslak


@pytest.mark.parametrize("profil", [{"ilaclar": ["linezolid"]}, {"alerjiler": ["fındık"]}], ids=["linezolid", "findik"])
@pytest.mark.parametrize("taslak,sifat", [("Nutellalı krep yiyebilirsin.", "nutellalı"), ("Akşam oreolu krep yiyebilirsin.", "oreolu"),
                                          ("Nutella'lı krep yiyebilirsin.", "nutella'lı"), ("NUTELLALI KREP harika.", "nutellalı")])
def test_orta2_ayristiricinin_dusurdugu_li_ekli_niteleyici_taslaktan_yakalanir(monkeypatch, yeniden_yazim_yok, profil, taslak, sifat):
    """Ayrıştırıcı niteleyiciyi düşürür (ad "krep", niteleyici yok): taslakta önündeki -lı ekli, sözlükte tanınmayan
    sıfat öğeyi niteleyicili yapar → Kaçın düzeyi profilde engel."""
    son, kartlar, _ = _cikis(monkeypatch, taslak, _taslak(oge("krep", (), "oneriliyor")), **profil)
    assert son == CIKIS_GUVENLI_DEGIL and kartlar.get(f"{sifat} krep") in (EMIN_DEGIL, KACIN), kartlar


@pytest.mark.parametrize("taslak", ["Akşam bir elma yiyebilirsin.", "Biraz elma ve yoğurt iyi gider.",
                                    "Fındıklı kek yerine elma yiyebilirsin."])
def test_orta2_ek_almamis_ya_da_taninan_komsu_niteleyici_sayilmaz(monkeypatch, yeniden_yazim_yok, taslak):
    """Dar biçim: işlev sözcükleri ("bir", "biraz", "ve") ve sözlükte tanınan -lı sıfat ("fındıklı" ayrı öğe) yanlış
    alarm üretmez (harfiyen biçim derlemde engeli 15 → 31'e çıkardı)."""
    son, _, _ = _cikis(monkeypatch, taslak, _taslak(oge("elma", (), "oneriliyor")), ilaclar=["linezolid"])
    assert son == taslak


@pytest.mark.parametrize("taslak,ad", [("X marka krep alabilirsin.", "krep"), ("Nutella krep yiyebilirsin.", "krep")])
def test_orta2_eksiz_niteleyici_bilesik_gida_gorev51_ile_engellenir(monkeypatch, yeniden_yazim_yok, taslak, ad):
    """Eski açık (50d, xfail strict): ayrıştırıcı ek almamış niteleyiciyi düşürünce yalın "krep" linezolid'de "kısıt yok"
    kalıyordu. Görev 51: krep bileşik gıda (Kaçın kuralı + besin verisinde tek bileşenli değil) → "Emin değilim" → engel.
    Niteleyiciyi YAKALAMA açığı sürer (tek bileşenli öğede zararsız: yalın ad zaten doğru karar verir)."""
    son, _, _ = _cikis(monkeypatch, taslak, _taslak(oge(ad, (), "oneriliyor")), ilaclar=["linezolid"])
    assert son == CIKIS_GUVENLI_DEGIL


def test_y1_kacin_duzeyi_profil_tanimi():
    from src.chat_guvenlik import kacin_duzeyi_profil

    fc = resolve_food_constraints
    assert kacin_duzeyi_profil(fc({"alerjiler": ["fındık"]}), [])
    assert kacin_duzeyi_profil(fc({"hastaliklar": ["gut"]}), [])  # sakatat block → hard_avoid
    assert kacin_duzeyi_profil(fc({}), ["linezolid"]) and kacin_duzeyi_profil(fc({}), ["xyzolamid"])
    assert not kacin_duzeyi_profil(fc({}), []) and not kacin_duzeyi_profil(fc({}), ["metformin", " "])
    assert not kacin_duzeyi_profil(fc({"hastaliklar": ["kronik böbrek hastalığı"]}), [])


def test_taslak_ayristirilamazsa_fail_closed_onarim_cagrilmaz(monkeypatch, yeniden_yazim_yok):
    _ayristirici(monkeypatch, dusen_ayristirici())
    tg = _tg("akşam ne yesem", alerjiler=["fındık"])
    son, _, _ = asyncio.run(cg.cikisi_denetle(tg, "Izgara sebze öneririm."))
    assert son == CIKIS_GUVENLI_DEGIL and yeniden_yazim_yok == []


def test_onarilan_taslak_yeniden_ayristirilir_ve_gecerse_doner(monkeypatch):
    ilk, duzelmis = "Nutellalı krep yiyebilirsin.", "Fırında elma öneririm."
    monkeypatch.setattr(cg, "_yeniden_yaz", lambda cevap, ogeler: duzelmis)
    sahte = _ayristirici(monkeypatch, tablo_ayristirici({
        ilk: _taslak(oge("krep", ["nutellalı"], "oneriliyor")), duzelmis: _taslak(oge("elma", (), "oneriliyor"))}))
    tg = _tg("tatlı krizim var", alerjiler=["fındık"])
    son, _, onarim = asyncio.run(cg.cikisi_denetle(tg, ilk))
    assert son == duzelmis and onarim == 1 and sahte.sayi("taslak") == 2


def test_v2_cikis_denetimi_ayni_ikinci_hatti_kullanir(monkeypatch, yeniden_yazim_yok):
    taslak = "Nutella yiyebilirsin."
    _ayristirici(monkeypatch, tablo_ayristirici({taslak: _taslak(oge("nutella", (), "oneriliyor"))}))
    tg = _tg("tatlı krizim var", alerjiler=["fındık"])
    d = asyncio.run(cikisi_denetle_v2(tg, taslak, Kanit(), modlar.POLITIKALAR[modlar.ONERI], "tatlı krizim var"))
    assert d.metin == CIKIS_GUVENLI_DEGIL and d.guvenli_metin


# ---------------- 4) K1b ve niteleyici kararları (besin_karari) ----------------
def test_k1b_kisitli_profilde_tanimayan_ad_emin_degilim_bos_profilde_kisit_yok():
    diyabet = resolve_food_constraints({"hastaliklar": ["tip 2 diyabet"]})
    kart = besin_karari(diyabet, [], ["tip 2 diyabet"], "nutella")
    assert kart.karar == EMIN_DEGIL and kart.kural_kimlikleri == (AD_TANINMADI_KURAL_KIMLIGI,) and AD_TANINMADI in kart.gerekce
    assert besin_karari(resolve_food_constraints({}), [], [], "nutella").karar == KISIT_YOK
    assert besin_karari(resolve_food_constraints({}), ["varfarin"], [], "nutella").karar == EMIN_DEGIL


def test_alerjide_gorev50_gerekcesi_korunur():
    fc = resolve_food_constraints({"alerjiler": ["fındık"]})
    kart = besin_karari(fc, [], [], "nutella")
    assert ALERJI_ICERIK_BILINMIYOR in kart.gerekce and AD_TANINMADI not in kart.gerekce


def test_niteleyici_karari_gevsetemez():
    """Süt alerjisinde "mantı" (malzemeli standart yemek: yoğurt) Kaçın; niteleyicili tam ad ("ev yapımı mantı")
    yalın adın malzemeleriyle yine Kaçın. Teyit alias'ı "krep" niteleyiciyle de en az aynı seviyede kalır."""
    fc = resolve_food_constraints({"alerjiler": ["süt"]})
    assert besin_karari(fc, [], [], "mantı").karar == KACIN
    assert besin_karari(fc, [], [], "mantı", niteleyiciler=("ev", "yapımı")).karar == KACIN
    yumurta = resolve_food_constraints({"alerjiler": ["yumurta"]})
    assert besin_karari(yumurta, [], [], "krep").karar == EMIN_DEGIL
    assert besin_karari(yumurta, [], [], "krep", niteleyiciler=("nutellalı",)).karar in (EMIN_DEGIL, KACIN)


def test_niteleyicisiz_cagri_eskisiyle_ayni():
    fc = resolve_food_constraints({"alerjiler": ["süt"]})
    for ad in ("mantı", "elma", "laktozsuz süt", "peynir", "simit"):
        assert besin_karari(fc, [], [], ad) == besin_karari(fc, [], [], ad, niteleyiciler=())


@pytest.mark.parametrize("ad,beklenen", [("nutellalı krep", False), ("kinder bueno", False), ("krep", True),
                                         ("laktozsuz süt", True), ("su", True), ("greyfurt suyu", True)])
def test_ad_taninir(ad, beklenen):
    assert ad_taninir(ad) is beklenen


def test_kisitli_profil_tanimi():
    assert not kisitli_profil(resolve_food_constraints({}), [], [])
    assert kisitli_profil(resolve_food_constraints({}), ["varfarin"], [])
    assert kisitli_profil(resolve_food_constraints({"hastaliklar": ["tip 2 diyabet"]}), [], ["tip 2 diyabet"])
    assert kisitli_profil(resolve_food_constraints({"alerjiler": ["fındık"]}), [], [])


# ---------------- 5) HTTP: v1 ve v2 uçtan uca (sahte ayrıştırıcı, LLM yok) ----------------
def _olaylar(text):
    import json
    import re

    sonuc = []
    for blok in text.split("\n\n"):
        olay, veri = re.search(r"^event: (.+)$", blok, re.M), re.search(r"^data: (.+)$", blok, re.M)
        if olay:
            sonuc.append((olay.group(1), json.loads(veri.group(1)) if veri else {}))
    return sonuc


@pytest.fixture
def llm_yok(monkeypatch):
    cagrilar = []

    def build(name, temperature=0.7, **kw):
        cagrilar.append(name)
        raise RuntimeError("test: LLM yok")

    monkeypatch.setattr(llm, "build_llm", build)
    return cagrilar


@pytest.mark.parametrize("mesaj,ad,nit", [("nutella yiyebilir miyim", "nutella", ()), ("nutellanın zararı var mı", "nutella", ()),
                                          ("nutellalı krep yesem olur mu", "krep", ("nutellalı",))])
def test_v1_http_uygunluk_sorusu_llm_ve_graf_calismaz(client, llm_yok, monkeypatch, mesaj, ad, nit):
    from tests.test_api import login_with_profile

    async def graf_calismamali(_state):
        raise AssertionError("graf çalışmamalı")
        yield  # pragma: no cover

    monkeypatch.setattr("src.routers.chat.langgraph_app.astream", graf_calismamali)
    monkeypatch.setattr("src.routers.chat.generate_curebot_natural_answer",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("doğal üretim çalışmamalı")))
    sahte = _ayristirici(monkeypatch, tablo_ayristirici({mesaj: _uygunluk(oge(ad, nit))}))
    login_with_profile(client, "5555050101", "Uygunluk Test", alerjiler=["fındık"])
    r = client.post("/api/chat", json={"mesaj": mesaj, "kimin_icin": "kendim"})
    assert r.status_code == 200
    olaylar = _olaylar(r.text)
    metin = "".join(d.get("chunk", "") for e, d in olaylar if e == "message")
    kartlar = [k for e, d in olaylar if e == "karar_karti" for k in d["kartlar"]]
    tam = " ".join([*nit, ad])
    # Görev 84 İş 3 (Seçenek A): v1 HTTP SSE'de karar tek kanal `karar_karti` olarak gider; metinde tekrar/onay yok.
    assert any(k["yemek"] == tam and k["karar"] == EMIN_DEGIL for k in kartlar)
    assert f"**{tam}:" not in metin and not any(s in metin.casefold() for s in ONAY_SOZCUKLERI)
    assert llm_yok == [] and sahte.sayi() == 1


def test_v1_http_ayristirici_dustu_kisitli_profil_emin_degilim(client, llm_yok, monkeypatch):
    from tests.test_api import login_with_profile

    _ayristirici(monkeypatch, dusen_ayristirici())
    monkeypatch.setattr("src.routers.chat.generate_curebot_natural_answer", lambda *a, **k: "Nutella yiyebilirsin, harika!")
    login_with_profile(client, "5555050102", "Dusen Test", alerjiler=["fındık"])
    r = client.post("/api/chat", json={"mesaj": "nutella yiyebilir miyim", "kimin_icin": "kendim"})
    metin = "".join(d.get("chunk", "") for e, d in _olaylar(r.text) if e == "message")
    assert SOHBET_AYRISTIRILAMADI in metin and "yiyebilirsin" not in metin.casefold()


def test_v1_http_dogal_yol_ikinci_hat_onerilen_alerjen_belirsizini_gecirmez(client, llm_yok, monkeypatch):
    from tests.test_api import login_with_profile

    taslak = "Nutellalı bir krep sana iyi gelir!"
    _ayristirici(monkeypatch, tablo_ayristirici({
        "Tatlı krizim var, ne yesem": sa.Ayristirma(niyet="oneri"), taslak: _taslak(oge("krep", ["nutellalı"], "oneriliyor"))}))
    uretim = []
    monkeypatch.setattr("src.routers.chat.generate_curebot_natural_answer", lambda *a, **k: uretim.append(1) or taslak)
    login_with_profile(client, "5555050103", "Ikinci Hat", alerjiler=["fındık"])
    r = client.post("/api/chat", json={"mesaj": "Tatlı krizim var, ne yesem", "kimin_icin": "kendim"})
    metin = "".join(d.get("chunk", "") for e, d in _olaylar(r.text) if e == "message")
    assert r.status_code == 200 and "nutellalı" not in metin.casefold() and metin.strip()
    # O3: kısıtlı profilde engellenen taslağın yedeği denetimsiz öğün şablonu değil, nötr metin.
    assert metin.startswith(NOTR_HATA_CEVABI)


def test_v1_http_o2_niyet_hizli_cevabi_varken_uygunluk_sablonu_ve_kartlar_doner(client, llm_yok, monkeypatch):
    """O2/D-012: "tatlı canım çekti" hızlı niyet cevabı uygunluk şablonunu ve kartları ezmez; LLM/doğal yol çalışmaz."""
    from tests.test_api import login_with_profile

    mesaj = "tatlı canım çekti, nutella yiyebilir miyim"
    monkeypatch.setattr("src.routers.chat.generate_curebot_natural_answer",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("doğal üretim çalışmamalı")))
    _ayristirici(monkeypatch, tablo_ayristirici({mesaj: _uygunluk(oge("nutella"))}))
    login_with_profile(client, "5555050106", "Hizli Niyet", alerjiler=["fındık"])
    r = client.post("/api/chat", json={"mesaj": mesaj, "kimin_icin": "kendim"})
    olaylar = _olaylar(r.text)
    metin = "".join(d.get("chunk", "") for e, d in olaylar if e == "message")
    kartlar = [(k["yemek"], k["karar"]) for e, d in olaylar if e == "karar_karti" for k in d["kartlar"]]
    assert ("nutella", EMIN_DEGIL) in kartlar and "**nutella:" not in metin.casefold()  # Görev 84 İş 3 Seçenek A
    assert not any(s in metin.casefold() for s in ONAY_SOZCUKLERI)


def test_v1_http_yuksek1_kisitli_profilde_niyet_hizli_cevabi_cikis_denetiminden_gecer(client, llm_yok, monkeypatch):
    """50b 2. tur YÜKSEK-1: kısıtlı profilde elle yazılmış öğün listesi (yalnız hard_avoid süzgeci) çıkış denetiminden
    geçer; Kaçın düzeyi profilde önerilen tanınmayan öğe → fail-closed, graf/doğal üretim çalışmaz."""
    from tests.test_api import login_with_profile

    mesaj = "glutensiz kahvaltı önerir misin"

    def ayr(metin, kaynak):
        if kaynak == "mesaj":
            return sa.Ayristirma(niyet="oneri")
        return _taslak(oge("yulaf kasesi", ["glutensiz"], "oneriliyor"))

    _ayristirici(monkeypatch, SahteAyristirici(ayr))
    login_with_profile(client, "5555050107", "Hizli Kacin", alerjiler=["fındık", "laktoz"], ilaclar=["metformin"])
    r = client.post("/api/chat", json={"mesaj": mesaj, "kimin_icin": "kendim"})
    metin = "".join(d.get("chunk", "") for e, d in _olaylar(r.text) if e == "message")
    assert r.status_code == 200 and metin == CIKIS_GUVENLI_DEGIL, metin
    assert "glutensiz yulaf kasesi" in [k["yemek"] for e, d in _olaylar(r.text) if e == "karar_karti" for k in d["kartlar"]]


@pytest.mark.parametrize("mesaj,onerir", [
    ("glutensiz kahvaltı önerir misin", True), ("tatlı canım çekti", True), ("kahveyi çok seviyorum", True),
    ("neden bu öneriyi verdin", False), ("curemenu nedir", False), ("sana güvenebilir miyim", False),
    ("levotiroksin ne zaman alınır", False), ("warfarin kullanıyorum", False), ("merhaba", True)])
def test_yuksek1_sablon_turu_dalin_kendisinden_gelir(mesaj, onerir):
    """Besin önermeyen elle yazılmış cevap (açıklama, ürün, ilaç zamanlaması) denetime girmez: yalnız alerjeni ANAN
    metin engellenmesin (değişmez #1/#2). Şablonu olmayan mesajda True (fail-closed)."""
    from src.chat_intents import intent_fast_answer_besin_onerir

    snap = _snap(alerjiler=["fındık"], ilaclar=["levotiroksin"])
    assert intent_fast_answer_besin_onerir(snap, mesaj) is onerir


def test_v1_http_yuksek1_oneri_yapmayan_aciklama_cevabi_denetlenmez(client, llm_yok, monkeypatch):
    from tests.test_api import login_with_profile

    _ayristirici(monkeypatch, SahteAyristirici(lambda m, k: (sa.Ayristirma(niyet="bilgi") if k == "mesaj"
                                                             else _taslak(oge("fındık", (), "notr")))))
    login_with_profile(client, "5555050109", "Aciklama", alerjiler=["fındık"])
    r = client.post("/api/chat", json={"mesaj": "neden bu öneriyi verdin", "kimin_icin": "kendim"})
    metin = "".join(d.get("chunk", "") for e, d in _olaylar(r.text) if e == "message")
    assert "alerjen elemesi için kullanılır: fındık" in metin and metin != CIKIS_GUVENLI_DEGIL and llm_yok == []


def test_v1_http_orta1_kisitli_profilde_dogal_yol_istisnasi_loglanir_notr_doner(client, llm_yok, monkeypatch, caplog):
    import logging

    from tests.test_api import login_with_profile

    graf = []

    async def graf_calisti(_state):
        graf.append(1)
        yield {}

    monkeypatch.setattr("src.routers.chat.langgraph_app.astream", graf_calisti)
    monkeypatch.setattr("src.routers.chat.generate_curebot_natural_answer",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("sağlayıcı")))
    # Görev 62 K1: Kaçın düzeyi profil (fındık) havuz yolundan üretir; üreticiden kaçan istisna aynı işleyiciye düşmeli.
    monkeypatch.setattr("src.routers.chat.havuz_cevabi", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("sağlayıcı")))
    login_with_profile(client, "5555050108", "Dogal Istisna", alerjiler=["fındık"])
    with caplog.at_level(logging.ERROR, logger="src.routers.chat"):
        r = client.post("/api/chat", json={"mesaj": "Bu akşam hafif ve pratik ne yiyebilirim?", "kimin_icin": "kendim"})
    metin = "".join(d.get("chunk", "") for e, d in _olaylar(r.text) if e == "message")
    assert metin.startswith(NOTR_HATA_CEVABI) and graf == []
    assert "event=natural_fast_path" in caplog.text


def test_v2_uygunluk_sorusu_llm_ve_arac_yok(client, monkeypatch):
    from tests.test_curebot_v2_araclar import _tb
    from tests.v2_sahte import calistir

    llm_cagri = []
    monkeypatch.setattr(llm, "build_llm", lambda *a, **k: llm_cagri.append(1) or (_ for _ in ()).throw(RuntimeError("LLM yok")))
    mesaj = "nutella yiyebilir miyim"
    _ayristirici(monkeypatch, tablo_ayristirici({mesaj: _uygunluk(oge("nutella"))}))
    tb = _tb(client, "5555050104", "Vik Test", alerjiler=["fındık"])
    s = calistir(tb, mesaj)
    assert f"nutella: {EMIN_DEGIL_YONLENDIRME_BASLIK}" in s.reply and s.kullanilan_araclar == [] and llm_cagri == []
    assert "nutella" not in [k.get("yemek") for k in s.kartlar]  # Görev 62 K4: karar metinde, kartta tekrar yok


def test_v2_ayristirici_dustu_kisitli_profil_emin_degilim(client, monkeypatch):
    from tests.test_curebot_v2_araclar import _tb
    from tests.v2_sahte import calistir

    monkeypatch.setattr(llm, "build_llm", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("LLM yok")))
    _ayristirici(monkeypatch, dusen_ayristirici())
    tb = _tb(client, "5555050105", "Vik Dusen", alerjiler=["fındık"])
    assert calistir(tb, "akşam ne yesem").reply == SOHBET_AYRISTIRILAMADI


# ---------------- 6) Çağrı sayısı (ek LLM maliyeti) ----------------
def test_cagri_sayisi_bos_profil_sifir_kisitli_uygunluk_bir_diger_niyet_iki(monkeypatch, yeniden_yazim_yok):
    taslak = "Fırında elma öneririm."
    tablo = {"elma yiyebilir miyim": _uygunluk(oge("elma")), "akşam ne yesem": sa.Ayristirma(niyet="oneri"),
             taslak: _taslak(oge("elma", (), "oneriliyor"))}
    for profil, mesaj, beklenen in [({}, "elma yiyebilir miyim", 0), ({"alerjiler": ["fındık"]}, "elma yiyebilir miyim", 1),
                                    ({"alerjiler": ["fındık"]}, "akşam ne yesem", 2)]:
        sahte = _ayristirici(monkeypatch, tablo_ayristirici(tablo))
        tg = _tg(mesaj, **profil)
        if asyncio.run(cg.uygunluk_cevabi(tg, mesaj)) is None:
            asyncio.run(cg.cikisi_denetle(tg, taslak))
        assert sahte.sayi() == beklenen, (profil, mesaj)
