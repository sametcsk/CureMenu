"""Görev 54 (D-011): hedef çözümleme ad+ek ile öz-göndermeyi ezmez; belirsizlik yapısal kuralla sorulur.

Kurallar: tam ad / kesmeli ek eşleşir; kesmesiz ek zinciri ve ad + 1. tekil iyelik belirsizdir (_clarify); önek ve türetme
(Ayşegül, Eceli) eşleşmez; öz-gönderme + hedeflenmemiş başka kişi (ad ya da yakınlık) sorulur; "X için", datif, "sadece",
bağlaçlı çoklu hedef ve genişletme ("... ben de yiyeyim") aynen kalır. Kelime listesi yok: 1. tekil çekim sonek kalıbıdır.
"""
import pytest

from src.models import AileUyesi, Cinsiyet, KullaniciProfili
from src.target_resolution import (
    _BIRINCI_TEKIL_MIN_HARF,
    _birinci_tekil_cekim,
    clarification_prompt,
    resolve_target_from_message,
)


def _uye(i, ad, yakinlik, yas=30):
    return AileUyesi(id=i, ad=ad, yas=yas, cinsiyet=Cinsiyet.KADIN, yakinlik=yakinlik)


@pytest.fixture
def profil():
    """Konuşan Selin fındık alerjili; üyeler kısıtsız (D-011 senaryosu)."""
    return KullaniciProfili(
        ana_kullanici=AileUyesi(id="own", ad="Selin", yas=40, cinsiyet=Cinsiyet.KADIN, alerjiler=["fındık"]),
        aile_uyeleri=[_uye("m1", "Can", "oğul", 8), _uye("m2", "Ece", "eş"), _uye("m3", "Ayşe", "anne", 70)],
    )


def _coz(profil, mesaj, ipucu="kendim", onceki=None):
    return resolve_target_from_message(profil, mesaj, ipucu, onceki)


# ── Audit tablosu (D-011): konuşanın kısıtı atlanmamalı ──
SORU_GEREKTIREN = [
    "Canım çok tatlı çekti, nutella yiyebilir miyim?",
    "Canımı sıkan şey şu: kek yiyebilir miyim",
    "Ecelerin sözüne bakma, ben fındık yiyebilir miyim",
    "Can'ın doğum günü pastasından ben yesem olur mu",
    "annemin tarifi olan kek bana uygun mu",
    "Canın ne istiyor",
    "Canı çok çekti, ben yiyebilir miyim",
    "Canım Ece, bana kek öner",
    "canım ya, yesem mi",
    "Ece'nin kekini ben yiyeyim mi",
]


@pytest.mark.parametrize("mesaj", SORU_GEREKTIREN)
def test_belirsiz_ad_ya_da_oz_gonderme_sorulur(profil, mesaj):
    r = _coz(profil, mesaj)
    assert r.needs_clarification is True and r.target is None
    assert ("kendim", "Selin") in r.candidates  # konuşan her zaman aday
    assert "Selin" in clarification_prompt(r)


@pytest.mark.parametrize("mesaj", ["Ayşegül hanımın tarifini yapsam yer miyim", "Eceli çorba iyi mi"])
def test_onek_ve_turetme_ada_baglanmaz(profil, mesaj):
    r = _coz(profil, mesaj)
    assert r.target == "kendim" and not r.needs_clarification  # üye profiline gitmez


# ── Kontroller: aynen kalan davranışlar ──
@pytest.mark.parametrize(
    ("mesaj", "beklenen"),
    [
        ("Can nutella yiyebilir mi", "m1"),
        ("Can'ın nutellası", "m1"),
        ("Can'a ne verelim", "m1"),
        ("Ece için kek öner", "m2"),
        ("Ece", "m2"),
        ("sadece oğlum için ben ne yapayım", "m1"),
        ("oğlum için bir şey hazırlamak istiyorum", "m1"),  # fiil çekimi tek başına açık öz-gönderme değil
        ("Can'a ne verelim", "m1"),  # 1. çoğul ama Can alıcı (datif): konuşan yemeğe dahil değil
    ],
)
def test_hedefli_ya_da_kesin_ad_eslesir(profil, mesaj, beklenen):
    r = _coz(profil, mesaj)
    assert r.target == beklenen and not r.needs_clarification


def test_baglacli_coklu_hedef_ve_genisletme_degismez(profil):
    assert _coz(profil, "ben ve Can nutella yiyelim mi").target == "multi:kendim+m1"
    assert _coz(profil, "Can yedi ben de yiyeyim mi").target == "multi:kendim+m1"  # _is_expansion muaf


def test_oz_gonderme_tek_basina_kendisine_cozer(profil):
    assert _coz(profil, "ben fındıklı kek yiyebilir miyim").target == "kendim"
    assert _coz(profil, "bana kek öner").target == "kendim"


# ── 1. tekil çekim: sonek kalıbı, kelime listesi değil ──
@pytest.mark.parametrize("sozcuk", ["yedim", "ictim", "yiyorum", "yiyeyim", "yiyebilirim",
                                    "yapacagim", "yemeliyim", "miyim"])
def test_birinci_tekil_cekim_yakalanir(sozcuk):
    assert len(sozcuk) >= _BIRINCI_TEKIL_MIN_HARF
    assert _birinci_tekil_cekim([sozcuk], set())


@pytest.mark.parametrize(
    "sozcuk",
    ["yorum", "adim", "hamam", "kerim", "selim", "kitap", "nutella", "yiyebilir", "yiyecek", "tarifi", "kekik",
     "cikolata", "aksam", "annem", "babam", "yesin", "yapsin"],
)
def test_birinci_tekil_yanlis_pozitif_yok(sozcuk):
    """İsimler, 3. tekil/3. çoğul biçimler, 'yorum' (comment), 'adım' (step), 'hamam' (-mam kalıbı yok) 1. tekil sayılmaz."""
    assert not _birinci_tekil_cekim([sozcuk], set())


def test_birinci_tekil_ad_ve_yakinlik_belirteci_dislanir():
    assert not _birinci_tekil_cekim(["kerim"], {"kerim"})


def test_muhafazakar_yanlis_pozitif_yalniz_baska_kisi_varsa_soru_doguran_durum(profil):
    # "diyetim" (benim diyetim) -tim kalıbına uyar: kasıtlı fail-closed. Başka kişi anılmıyorsa hiçbir şey değişmez.
    assert _coz(profil, "diyetim için ne yesem").target == "kendim"
    assert _coz(profil, "Can'ın kekini diyetim için yiyebilir miyim").needs_clarification is True


def test_uye_adi_ek_zinciri_ile_ortak_adla_cakisinca_kesin_ad_kazanir():
    profil = KullaniciProfili(
        ana_kullanici=AileUyesi(id="own", ad="Selin", yas=40, cinsiyet=Cinsiyet.KADIN),
        aile_uyeleri=[_uye("k1", "Kerim", "oğul", 10)],
    )
    assert resolve_target_from_message(profil, "Kerim kek yiyebilir mi", "kendim", None).target == "k1"


# ── İnceleme Y1/O2: "için" muafiyeti açık öz-göndermeyi ezmez; 1. çoğul konuşanı dahil eder ──
@pytest.mark.parametrize(
    ("mesaj", "beklenen"),
    [
        ("Ece için kek öner, ben de yiyeceğim", "multi:kendim+m2"),
        ("Ece için kek yaptım, ben yiyebilir miyim", "multi:kendim+m2"),
        ("Can için kek aldım, kalanını ben yiyebilir miyim", "multi:kendim+m1"),
        ("Ece için hazırladım, ben de yiyeceğim", "multi:kendim+m2"),
        ("Ece için ben de bir kek yapayım mı", "multi:kendim+m2"),
        ("Can'a ben kek yapsam olur mu", "multi:kendim+m1"),
        ("Ece ile kek yiyeceğiz", "multi:kendim+m2"),
        ("Ece'yle birlikte yiyeceğiz", "multi:kendim+m2"),
        ("eşimle yiyeceğiz", "multi:kendim+m2"),
        ("Can'la kek yiyeceğiz ne önerirsin", "multi:kendim+m1"),
        ("Ece ile yiyelim", "multi:kendim+m2"),
        ("Ece ile birlikte kek yapacağız", "multi:kendim+m2"),
        ("Ece ile akşam yemeği yaparız", "multi:kendim+m2"),  # geniş zaman -(A)rIz
        ("Ece ile akşam yemeği yiyeceğiz ne önerirsin", "multi:kendim+m2"),
    ],
)
def test_konusan_dahil_oldugunda_coklu(profil, mesaj, beklenen):
    r = _coz(profil, mesaj)
    assert r.target == beklenen and not r.needs_clarification


@pytest.mark.parametrize(
    "mesaj",
    [
        "Ece için değil, kendim için kek öner",
        "Ece için değil ben yiyeceğim",
        "Ece'ye göre değil bana göre öner",
        "anneme kek öner, bana değil",
        "kekten ben yiyeceğim Ece için de al".replace("Ece için de al", "Ece için değil"),
    ],
)
def test_olumsuzlama_ile_hedef_ve_oz_gonderme_sorulur(profil, mesaj):
    r = _coz(profil, mesaj)
    assert r.needs_clarification is True and ("kendim", "Selin") in r.candidates
