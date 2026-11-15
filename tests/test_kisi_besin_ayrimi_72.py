"""Görev 72 K2: kişi adı besin sanılmaz.

Hesabın kayıtlı kişi adlarının (ana kullanıcı + aile üyeleri) mesajda geçtiği aralıklar besin çıkarımından düşülür.
Aralık aynı zamanda besin adıysa: ayrıştırıcı aynı aralığı hem kişi hem besin işaretlediyse ya da ayrıştırıcı
düştüyse → soru (fail-closed, karar verilmez). Kelime listesi yok: kişi adları hesabın verisi, besinler mevcut sözlük.
"""
from __future__ import annotations

from src.chat_guvenlik import cikis_kartlari, tur_baslat
from src.messages import KISI_BESIN_BELIRSIZ
from src.models import AileUyesi, Cinsiyet, KullaniciProfili
from src.profile_context import resolve_profile_snapshot_from_profile
from src.quality.besin_karari import besin_adlarini_cikar
from src.sohbet_ayristirici import Ayristirma, KisiGondermesi, Oge
from src.target_resolution import AYRISTIRILMADI

ILAC = ["Tansiyon ilacı"]  # katalogda yok → kısıtlı profil, her besin kartı "Emin değilim" (seviye değişmez)


def _profil(ana_ad="Ayşe Demir", uyeler=(("e1", "Ece Demir"), ("k1", "Kiraz"))) -> KullaniciProfili:
    ana = AileUyesi(id="ana1", ad=ana_ad, yas=40, cinsiyet=Cinsiyet.KADIN, ilaclar=ILAC)
    return KullaniciProfili(ana_kullanici=ana, aile_uyeleri=[
        AileUyesi(id=i, ad=ad, yas=10, cinsiyet=Cinsiyet.KADIN) for i, ad in uyeler])


def _snap(profil=None):
    return resolve_profile_snapshot_from_profile("hesap", profil or _profil(), "kendim")


def _adlar(tg) -> set[str]:
    return {k.yemek.casefold() for k in tg.kartlar}


def test_on_kosul_sozluk_bu_adlari_besin_sayiyor():
    assert "demir" in besin_adlarini_cikar("Ece Demir", haric_dahil=True)
    assert "kiraz" in besin_adlarini_cikar("Kiraz", haric_dahil=True)


def test_ayristirici_araligi_kisi_saymadiysa_besin_karti_dusmez():
    """Bağımsız inceleme ORTA-4 (gevşeme adayı): ayrıştırıcı "Kiraz"ı ne kişi ne besin işaretledi (atladı) → aralık
    düşülmez; sözlük katmanı kirazı yakalar (Görev 50b), kart kalır. Aralık yalnız ayrıştırıcı onu kişi saydıysa düşer."""
    ayr = Ayristirma(niyet="diger", besinler=[Oge(ad="elma")])
    tg = tur_baslat(_snap(), "Kiraz ve elma yiyebilir miyim?", ILAC, ayr)
    assert {"kiraz", "elma"} <= _adlar(tg)


def test_soyadi_demir_kart_uretmez():
    ayr = Ayristirma(niyet="diger", kisiler=[KisiGondermesi(ifade="Ece Demir", ad="Ece")])
    tg = tur_baslat(_snap(), "Ece Demir", ILAC, ayr)
    assert "demir" not in _adlar(tg) and tg.sablon is None


def test_soyadi_demir_baska_besinle_yalniz_besin_karti():
    ayr = Ayristirma(niyet="uygunluk_sorusu", besinler=[Oge(ad="yoğurt")],
                     kisiler=[KisiGondermesi(ifade="Ece Demir", ad="Ece")])
    tg = tur_baslat(_snap(), "Ece Demir yoğurt yiyebilir mi?", ILAC, ayr)
    assert "demir" not in _adlar(tg) and tg.sablon is None


def test_ayristirici_dustuyse_ve_ad_besinse_soru():
    tg = tur_baslat(_snap(), "Ece Demir yoğurt yiyebilir mi?", ILAC, None)
    assert tg.sablon == KISI_BESIN_BELIRSIZ.format(ad="demir")
    assert "demir" not in _adlar(tg)


def test_ayristirici_ayni_araligi_hem_kisi_hem_besin_isaretlerse_soru():
    ayr = Ayristirma(niyet="uygunluk_sorusu", besinler=[Oge(ad="kiraz")], kisiler=[KisiGondermesi(ifade="Kiraz", ad="Kiraz")])
    tg = tur_baslat(_snap(), "Kiraz yiyebilir mi?", ILAC, ayr)
    assert tg.sablon == KISI_BESIN_BELIRSIZ.format(ad="kiraz")


def test_uye_adi_kiraz_ve_besin_kiraz_ayri_araliklar_kart_kalir():
    ayr = Ayristirma(niyet="uygunluk_sorusu", besinler=[Oge(ad="kiraz")], kisiler=[KisiGondermesi(ifade="Kiraz", ad="Kiraz")])
    tg = tur_baslat(_snap(), "Kiraz kiraz yiyebilir mi?", ILAC, ayr)
    assert "kiraz" in _adlar(tg) and tg.sablon is None


def test_ayristirici_yalniz_kisi_dediyse_kiraz_karti_dusulur():
    ayr = Ayristirma(niyet="diger", kisiler=[KisiGondermesi(ifade="Kiraz", ad="Kiraz")])
    tg = tur_baslat(_snap(), "Kiraz bugün ne yesin?", ILAC, ayr)
    assert "kiraz" not in _adlar(tg) and tg.sablon is None


def test_ayristirma_yoksa_ad_besinse_kart_kalir_fail_closed():
    """Üyesiz hesap (ayrıştırıcı hedef için çağrılmadı): kişi/besin ayrımı bilinmiyor → kart düşülmez."""
    profil = _profil(ana_ad="Kiraz", uyeler=())
    tg = tur_baslat(_snap(profil), "Kiraz yiyebilir miyim?", ILAC, AYRISTIRILMADI)
    assert "kiraz" in _adlar(tg)


def test_kisi_adi_olmayan_mesaj_degismez():
    ayr = Ayristirma(niyet="uygunluk_sorusu", besinler=[Oge(ad="kiraz")])
    tg = tur_baslat(_snap(), "kiraz yiyebilir miyim?", ILAC, ayr)
    assert "kiraz" in _adlar(tg) and tg.sablon is None


def test_cikis_metnindeki_kisi_adi_kart_uretmez():
    tg = tur_baslat(_snap(), "akşam ne yiyelim?", ILAC, Ayristirma(niyet="oneri"))
    assert "demir" not in {k.yemek.casefold() for k in cikis_kartlari(tg, "Ayşe Demir için mercimek çorbası olabilir.")}
