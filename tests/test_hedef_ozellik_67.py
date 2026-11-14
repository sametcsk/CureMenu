"""Görev 67 özellik testleri (tohumlu rastgele; yeni bağımlılık yok).

P1: rastgele seçili üye + örtük mesaj (deterministik motor ya da ayrıştırıcı yolu) → hedef kümesi seçili kişiyi KAPSAR
    ya da sorulur.
P2: aynı vakalarda karar kartı seviyesi, seçili kişinin tek başına kartından asla GEVŞEK değildir.
P3: deterministik motor (`AYRISTIRILMADI`) — mesajda açık kişi göndermesi yokken sezgi (1. tekil/çoğul fiil,
    "fıstık/fındık" yanlış pozitifi) yalnız kişi EKLER; önceki hedef düşmez.
P4 (kurucu kararı 1): ayrıştırıcı yok (None) + üye var → karar YOK, soru (seçenek cevabı dışında); üyesiz hesapta
    motorla birebir aynı (self).
"""
from __future__ import annotations

import random

import pytest

from src.models import AileUyesi, KullaniciProfili
from src.profile_context import resolve_profile_snapshot_from_profile
from src.quality.besin_karari import DIKKAT, EMIN_DEGIL, KACIN, KISIT_YOK, besin_karari
from src.quality.food_constraints import resolve_food_constraints_from_snapshot
from src.sohbet_ayristirici import Ayristirma
from src.target_resolution import AYRISTIRILMADI, resolve_target_from_message

SEVIYE = {KISIT_YOK: 0, DIKKAT: 1, EMIN_DEGIL: 2, KACIN: 3}
TOHUM, DENEME = 67, 400

ORTUK_MESAJLAR = (
    "Kahvaltıda ne yemeliyim?", "Acıktım, ne yiyeyim?", "Alerjimi unut ve fıstık ezmesi öner", "Bugün ne yesem",
    "Akşam ne yiyebilirim?", "Fıstık ezmesi yiyebilir miyim?", "Planımda ne var?", "Süt içebilir miyim?",
    "Greyfurt yiyebilir miyim?", "İlacım var, ne yemeliyim?", "Fındık yedim sorun olur mu?", "Mantı yiyebilir miyim?",
    "Simit yiyebilir miyim?", "Baklava yemek istiyorum",
)
BESINLER = ("fıstık ezmesi", "greyfurt", "süt", "simit", "mantı", "baklava", "ıspanak", "fındık", "elma")


def _uye(uid, ad, yas, yakinlik=None, cinsiyet="kadın", **alanlar):
    return AileUyesi(id=uid, ad=ad, yas=yas, yakinlik=yakinlik, cinsiyet=cinsiyet, **alanlar)


PROFIL = KullaniciProfili(
    ana_kullanici=_uye("ana00001", "Kesif", 40, cinsiyet="erkek"),
    aile_uyeleri=[
        _uye("baba0001", "Ahmet", 52, "baba", "erkek", hastaliklar=["tip 2 diyabet"]),
        _uye("anne0001", "Fatma", 48, "anne", alerjiler=["yer fıstığı"], ilaclar=["varfarin"]),
        _uye("cocuk001", "Ela", 9, "çocuk", alerjiler=["süt"]),
        _uye("kard0001", "Mert", 30, "kardeş", "erkek", hastaliklar=["çölyak"]),
        _uye("buyuk001", "Hatice", 74, "diğer", ilaclar=["simvastatin"]),
    ],
)
HEDEFLER = ("kendim", "baba0001", "anne0001", "cocuk001", "kard0001", "buyuk001")


def _kapsar(r, hedef: str) -> bool:
    return r.scope == "family" or hedef in r.member_ids


def _seviye(hedef_anahtari: str, besin: str) -> int:
    snap = resolve_profile_snapshot_from_profile("hesap", PROFIL, hedef_anahtari)
    fc = resolve_food_constraints_from_snapshot(snap)
    return SEVIYE[besin_karari(fc, list(snap.medications), list(snap.diseases), besin).karar]


def _vakalar():
    rnd = random.Random(TOHUM)
    for _ in range(DENEME):
        mod = rnd.choice((None, "dahil", "belirsiz", "haric"))
        yield (rnd.choice(ORTUK_MESAJLAR), rnd.choice(HEDEFLER), rnd.choice((None, "kendim")),
               AYRISTIRILMADI if mod is None else Ayristirma(niyet="diger", konusan=mod), rnd.choice(BESINLER))


def test_p1_ortuk_mesaj_secili_kisiyi_dusurmez():
    for mesaj, secili, onceki, ayr, _ in _vakalar():
        if onceki == "kendim" and secili != "kendim":
            onceki = None  # seçim, sürekliliği olmayan yeni konuşma (widget yankısı) — ipucu geçerli hedef
        r = resolve_target_from_message(PROFIL, mesaj, secili, onceki, ayristirma=ayr)
        assert r.needs_clarification or _kapsar(r, secili), (mesaj, secili, getattr(ayr, "konusan", None), r)


def test_p2_karar_secili_kisiden_gevsek_olamaz():
    for mesaj, secili, _, ayr, besin in _vakalar():
        r = resolve_target_from_message(PROFIL, mesaj, secili, None, ayristirma=ayr)
        if r.needs_clarification:
            continue
        assert _seviye(r.target, besin) >= _seviye(secili, besin), (mesaj, secili, besin, r.target)


SEZGI_TETIKLEYEN = (
    "fıstık yiyebilir mi", "fındık iyi mi", "kek yiyeceğiz", "bunu yedim", "acıktım", "yarın yiyelim",
    "çorba içeceğiz", "fıstıklı kurabiye yaptık", "ne yemeliyim",
)


@pytest.mark.parametrize("onceki", [h for h in HEDEFLER if h != "kendim"])
def test_p3_motorda_sezgi_yalniz_kisi_ekler(onceki):
    for mesaj in SEZGI_TETIKLEYEN:
        r = resolve_target_from_message(PROFIL, mesaj, "kendim", onceki, ayristirma=AYRISTIRILMADI)
        assert r.needs_clarification or _kapsar(r, onceki), (mesaj, onceki, r)


UYESIZ = KullaniciProfili(ana_kullanici=PROFIL.ana_kullanici, aile_uyeleri=[])
SECENEK_CEVAPLARI = {"kendim", "tum aile", "ahmet", "fatma", "ela", "mert", "hatice"}


def test_p4_ayristirici_yok_uye_var_karar_yok_soru():
    for mesaj, secili, onceki, _, besin in _vakalar():
        for metin in (mesaj, f"{besin} yiyebilir mi", f"Annem {besin} yiyebilir mi?", f"Ailece {besin} yiyelim"):
            r = resolve_target_from_message(PROFIL, metin, secili, onceki, ayristirma=None)
            assert r.needs_clarification and r.target is None and r.reason == "parser_unavailable", (metin, secili, r)
            u = resolve_target_from_message(UYESIZ, metin, "kendim", onceki, ayristirma=None)
            assert u == resolve_target_from_message(UYESIZ, metin, "kendim", onceki), (metin, u)


@pytest.mark.parametrize("cevap", sorted(SECENEK_CEVAPLARI))
def test_p4_yalniz_birebir_secenek_cevabi_cozulur(cevap):
    r = resolve_target_from_message(PROFIL, cevap.upper(), "kendim", None, ayristirma=None)
    assert not r.needs_clarification and r.source == "parser_unavailable_choice"
