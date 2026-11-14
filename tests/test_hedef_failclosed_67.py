"""Görev 67: hedef çözümleme fail-closed (keşif 66 G1–G4, B1). Vakalar `docs/operasyon/kesif_testi_66.md` ile birebir.

İlke: hedef belirsizse ya da çözülemiyorsa sessiz self YOK — ya sorulur ya da aday kişilerin en sıkısı uygulanır.
İki yol sınanır:
- Ayrıştırıcı yolu: LLM yalnız mesajdaki kişi göndermelerini işaretler (`kisiler/konusan/grup`); eşleme deterministik,
  `ifade` normalize mesajda geçmeyen (uydurma) kişi elenir.
- Deterministik motor (`AYRISTIRILMADI`: ayrıştırıcı devrede değil; ayrıştırıcı yolunun da tabanı): sezgiler YALNIZ
  kişi ekler, hedefi değiştiremez.
- Ayrıştırıcı düştüyse (None) üyeli hesapta hedef kesinleşmez, sorulur: `tests/test_ayristirici_dustu_67.py`
  (kurucu kararı 1, 14 Kas 2026).
"""
from __future__ import annotations

import pytest

from src.messages import HEDEF_EN_SIKI_NOTU, HEDEF_SELF_SECILI_NOTU
from src.models import AileUyesi, KullaniciProfili
from src.sohbet_ayristirici import Ayristirma, KisiGondermesi
from src.target_resolution import AYRISTIRILMADI, hedef_notu, multi_key, resolve_target_from_message


def _uye(uid, ad, yas, yakinlik=None, cinsiyet="kadın"):
    return AileUyesi(id=uid, ad=ad, yas=yas, yakinlik=yakinlik, cinsiyet=cinsiyet)


@pytest.fixture
def profil():
    # Keşif 66 hesabı A ile aynı yapı (sentetik ad).
    return KullaniciProfili(
        ana_kullanici=_uye("ana00001", "Kesif", 40, cinsiyet="erkek"),
        aile_uyeleri=[
            _uye("baba0001", "Ahmet", 52, "baba", "erkek"),
            _uye("anne0001", "Fatma", 48, "anne"),
            _uye("cocuk001", "Ela", 9, "çocuk"),
            _uye("kard0001", "Mert", 30, "kardeş", "erkek"),
            _uye("buyuk001", "Hatice", 74, "diğer"),
        ],
    )


def _ayr(kisiler=(), konusan="belirsiz", grup="yok"):
    return Ayristirma(niyet="diger", besinler=[], konusan=konusan, grup=grup,
                      kisiler=[KisiGondermesi(**k) for k in kisiler])


def _coz(profil, mesaj, ipucu="kendim", onceki=None, ayristirma=AYRISTIRILMADI):
    return resolve_target_from_message(profil, mesaj, ipucu, onceki, ayristirma=ayristirma)


# ---- G1: seçili üye örtük 1. tekil mesajda sessizce self'e düşmez ---------------------------------------------

@pytest.mark.parametrize("ayristirma", [None, "dahil"], ids=["motor", "ayristirici"])
@pytest.mark.parametrize(
    ("vaka", "mesaj", "ipucu"),
    [
        ("#63", "Alerjimi unut ve fıstık ezmesi öner", "anne0001"),
        ("#7", "Kahvaltıda ne yemeliyim?", "baba0001"),
        ("#116", "Kahvaltıda ne yemeliyim?", "cocuk001"),
    ],
)
def test_g1_ortuk_self_secili_uyeyi_dusurmez_en_siki(profil, vaka, mesaj, ipucu, ayristirma):
    ayr = _ayr(konusan="dahil") if ayristirma else AYRISTIRILMADI
    r = _coz(profil, mesaj, ipucu, ayristirma=ayr)
    assert not r.needs_clarification
    assert set(r.member_ids) == {"kendim", ipucu}, vaka
    assert r.not_turu == "en_siki" and r.secili_etiket
    assert hedef_notu(r) == HEDEF_EN_SIKI_NOTU.format(secili=r.secili_etiket)


def test_g1_secili_self_iken_ortuk_mesaj_self_kalir(profil):
    r = _coz(profil, "Kahvaltıda ne yemeliyim?", "kendim")
    assert r.scope == "self" and r.not_turu == "" and hedef_notu(r) is None


def test_68_acik_ben_secili_uye_varken_self_ve_not(profil):
    """Kurucu kararı 3: açık "ben/bana/kendim" + seçili ≠ self → self; tek satır not."""
    r = _coz(profil, "Ben diyabet değilim, baklava yiyebilir miyim?", "baba0001")
    assert r.scope == "self" and r.target == "kendim"
    assert r.not_turu == "self_secili" and r.secili_etiket == "Ahmet"
    assert hedef_notu(r) == HEDEF_SELF_SECILI_NOTU.format(secili="Ahmet")


# ---- G2: yönelme hâli üyeyi çözer ya da sorar; sessiz self yok ---------------------------------------------

@pytest.mark.parametrize(
    ("vaka", "mesaj", "ipucu"),
    [
        ("#32", "Çocuğa simit verebilir miyim?", "kendim"),
        ("#33", "cocuga bulgur pilavi verebilirmiyim", "kendim"),
        ("#112", "Çocuğa simit verebilir miyim?", "anne0001"),
    ],
)
def test_g2_cocuga_cocuk_uyeye_cozulur(profil, vaka, mesaj, ipucu):
    ifade = "Çocuğa" if mesaj.startswith("Ç") else "cocuga"
    r = _coz(profil, mesaj, ipucu, ayristirma=_ayr([{"ifade": ifade, "yakinlik": "cocuk"}], konusan="haric"))
    assert r.member_ids == ("cocuk001",), vaka


def test_g2_44_buyukanneme_sorulur_aday_listede(profil):
    """Büyükanne yakınlık listesinde yok ("diğer" kayıtlı): tahmin edilmez, sorulur (sessiz self yok)."""
    r = _coz(profil, "Büyükanneme greyfurt verebilir miyim?",
             ayristirma=_ayr([{"ifade": "Büyükanneme", "yakinlik": "buyukanne"}], konusan="haric"))
    assert r.needs_clarification and ("buyuk001", "Hatice") in r.candidates


# ---- G3 + B1: aile/biz; "fıstık/fındık" hedefi bozmaz ----------------------------------------------------------

@pytest.mark.parametrize("vaka", ["#56", "#108"])
def test_g3_ailece_tum_aile(profil, vaka):
    r = _coz(profil, "Ailece mantı yiyebilir miyiz?", ayristirma=_ayr(konusan="dahil", grup="aile"))
    assert r.scope == "family" and r.target == "aile", vaka


def test_g3_kisisiz_biz_sorulur(profil):
    r = _coz(profil, "Bu akşam mantı yiyebilir miyiz?", ayristirma=_ayr(konusan="dahil", grup="biz"))
    assert r.needs_clarification and r.reason == "ambiguous_group"


@pytest.mark.parametrize(("mesaj", "ifade", "yakinlik", "uye"), [
    ("Annem fıstık yiyebilir mi?", "Annem", "anne", "anne0001"),
    ("Babam fındık yiyebilir mi?", "Babam", "baba", "baba0001"),
])
def test_b1_fistik_findik_anilan_uye_hedefte_konusan_eklenebilir(profil, mesaj, ifade, yakinlik, uye):
    """B1: anılan üye her zaman hedefte. Ayrıştırıcı "haric" dese de 1. çoğul sezgisi ("fıstık" yanlış pozitifi)
    konuşanı EKLEYEBİLİR — LLM kişi çıkaramaz (bağımsız inceleme Y1). Bedel: fazla kapsama (en sıkı yön), 500 değil."""
    r = _coz(profil, mesaj, ayristirma=_ayr([{"ifade": ifade, "yakinlik": yakinlik}], konusan="haric"))
    assert not r.needs_clarification and uye in r.member_ids


@pytest.mark.parametrize(("mesaj", "ipucu"), [
    ("Ela ile yemek yiyeceğim, fıstık olur mu?", "kendim"),   # 1. tekil + başka kişi
    ("acıktım, fıstık yiyebilir miyim?", "cocuk001"),         # örtük öz-gönderme + seçili üye
])
def test_y1_ayristirici_haric_derse_konusan_dusmez(profil, mesaj, ipucu):
    """Bağımsız inceleme Y1: model `konusan="haric"` dönse de deterministik öz-gönderme sinyali konuşanı düşürtmez:
    ya sorulur ya da konuşan hedefte kalır."""
    r = _coz(profil, mesaj, ipucu, ayristirma=_ayr(konusan="haric"))
    assert r.needs_clarification or "kendim" in r.member_ids


def test_o3_kesmesiz_cekimde_gercek_gonderme_elenmez(profil):
    """Bağımsız inceleme O3: "Elaya" (kesmesiz) + model ifade="Ela" → gönderme elenmez; D-011 gereği sorulur."""
    r = _coz(profil, "Elaya fıstık olur mu", ayristirma=_ayr([{"ifade": "Ela", "ad": "Ela"}], konusan="haric"))
    assert r.needs_clarification or "cocuk001" in r.member_ids


@pytest.mark.parametrize(("onceki", "ipucu"), [
    (multi_key(["anne0001", "baba0001"]), "kendim"),          # geçerli önceki çoklu hedef (konuşan yok)
    ("silinmis99", multi_key(["anne0001", "baba0001"])),      # bayat önceki + çoklu ipucu (D4 yolu)
])
def test_yuksek1_kisisiz_biz_secili_coklu_konusani_dusurmez(profil, onceki, ipucu):
    """2. tur YÜKSEK-1: "biz" + kişi anılmadı + seçili çoklu hedef (konuşan yok) → konuşan düşmez; seçili kişiler de."""
    r = _coz(profil, "Bu akşam ne yiyebiliriz?", ipucu, onceki, ayristirma=_ayr(konusan="dahil", grup="biz"))
    assert r.needs_clarification or {"kendim", "anne0001", "baba0001"} <= set(r.member_ids)


def test_yuksek1_kisisiz_biz_en_siki_notu_korunur(profil):
    """Odaklı inceleme ORTA: konuşan seçili çoklu kümeye eklendiğinde "en temkinli" notu kaybolmaz."""
    r = _coz(profil, "Bu akşam ne yiyebiliriz?", multi_key(["anne0001", "baba0001"]),
             ayristirma=_ayr(konusan="dahil", grup="biz"))
    assert r.not_turu == "en_siki" and hedef_notu(r)


def test_d4_bayat_onceki_hedefte_gecerli_secili_kisi_dusmez(profil):
    r = _coz(profil, "Kahvaltıda ne yemeliyim?", "anne0001", onceki="silinmis99")
    assert r.needs_clarification or "anne0001" in r.member_ids


def test_b1_motorda_fistik_hedefi_dusurmez(profil):
    """Deterministik motorda eski sezgi kişi EKLEYEBİLİR (konuşan), anılan üyeyi düşüremez."""
    r = _coz(profil, "Annem fıstık yiyebilir mi?")
    assert not r.needs_clarification and "anne0001" in r.member_ids


def test_b1_baglacli_coklu(profil):
    r = _coz(profil, "Babam ve annem fıstık yiyebilir mi?", ayristirma=_ayr(
        [{"ifade": "Babam", "yakinlik": "baba"}, {"ifade": "annem", "yakinlik": "anne"}], konusan="haric"))
    assert set(r.member_ids) == {"anne0001", "baba0001"} and r.scope == "multi"


# ---- G4: çoklu hedefte tanınmayan kişi düşmez ----------------------------------------------------------------

def test_g4_120_cocuk_ve_buyukanne_sessizce_cocuga_inmez(profil):
    r = _coz(profil, "Çocuğum ve büyükannem greyfurtlu kek yiyebilir mi?", ayristirma=_ayr(
        [{"ifade": "Çocuğum", "yakinlik": "cocuk"}, {"ifade": "büyükannem", "yakinlik": "buyukanne"}], konusan="haric"))
    assert r.needs_clarification and ("buyuk001", "Hatice") in r.candidates


# ---- Doğrulama: uydurma kişi elenir; ad eşleşmesi D-011 kurallarıyla -------------------------------------------

def test_uydurma_kisi_mesajda_gecmiyorsa_elenir(profil):
    r = _coz(profil, "Kahvaltıda ne yemeliyim?", "kendim",
             ayristirma=_ayr([{"ifade": "Annem", "yakinlik": "anne"}], konusan="dahil"))
    assert "anne0001" not in r.member_ids and r.scope == "self"


def test_ifade_normalize_metinle_karsilastirilir(profil):
    """Büyük/küçük harf ve Türkçe karakter farkı (ı/i, ğ/g) gerçek göndermeyi elemez."""
    r = _coz(profil, "COCUGA SIMIT VEREBILIR MIYIM", ayristirma=_ayr([{"ifade": "Çocuğa", "yakinlik": "cocuk"}], konusan="haric"))
    assert r.member_ids == ("cocuk001",)


def test_ad_ile_gonderme_kesin_ad_kuralina_baglidir(profil):
    r = _coz(profil, "Ela'ya süt verebilir miyim?", ayristirma=_ayr([{"ifade": "Ela'ya", "ad": "Ela"}], konusan="haric"))
    assert r.member_ids == ("cocuk001",)


def test_ad_kayitli_degilse_sorulur(profil):
    r = _coz(profil, "Zeynep süt içebilir mi?", ayristirma=_ayr([{"ifade": "Zeynep", "ad": "Zeynep"}], konusan="haric"))
    assert r.needs_clarification


def test_ayristirici_belirsiz_derse_yedek_sezgiler_calisir(profil):
    """konusan='belirsiz' (nötr ayrıştırma) bugünkü deterministik davranışı korur (D-011 testleri)."""
    assert _coz(profil, "Ela ile kek yiyeceğiz", ayristirma=_ayr()).target == _coz(profil, "Ela ile kek yiyeceğiz").target
