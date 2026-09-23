"""Tests for interaction logs identity resolution (phone vs email vs account_id)."""
from src.db.core import get_connection
from src.db.logs import etkilesim_logla, loglari_getir_db
from src.db.profiles import profil_olustur_db
from src.models import AileUyesi, KullaniciProfili


def test_etkilesim_logla_resolves_kullanici_adi_for_email_user(test_db_path):
    """Email-registered user without phone should have their username resolved properly."""
    profile = KullaniciProfili(ana_kullanici=AileUyesi(ad="EpostaTest", yas=32, cinsiyet="kadın"))
    account_id = profil_olustur_db(
        kullanici_adi="EpostaKullanicisi",
        profil=profile,
        email="test.user@example.com",
        telefon=None,
    )

    # Call etkilesim_logla passing email as identity and empty kullanici_adi
    etkilesim_logla(
        telefon="test.user@example.com",
        kullanici_adi="",
        sayfa="CureBot",
        istek="Tarif öner",
        cevap="Sebze çorbası",
    )

    logs = loglari_getir_db("test.user@example.com")
    assert len(logs) == 1
    assert logs[0]["kullanici_adi"] == "EpostaKullanicisi"
    assert logs[0]["istek"] == "Tarif öner"


def test_etkilesim_logla_resolves_kullanici_adi_for_phone_user(test_db_path):
    """Regression test: phone-registered user still resolves username as before."""
    profile = KullaniciProfili(ana_kullanici=AileUyesi(ad="TelefonTest", yas=28, cinsiyet="erkek"))
    account_id = profil_olustur_db(
        kullanici_adi="TelefonKullanicisi",
        profil=profile,
        telefon="5559998877",
        email=None,
    )

    # Call etkilesim_logla passing phone and empty kullanici_adi
    etkilesim_logla(
        telefon="5559998877",
        kullanici_adi="",
        sayfa="CureBot",
        istek="Kahvaltı ne yiyeyim?",
        cevap="Yulaf ezmesi",
    )

    logs = loglari_getir_db("5559998877")
    assert len(logs) == 1
    assert logs[0]["kullanici_adi"] == "TelefonKullanicisi"
    assert logs[0]["istek"] == "Kahvaltı ne yiyeyim?"


def test_etkilesim_logla_preserves_explicit_kullanici_adi(test_db_path):
    """Explicitly provided kullanici_adi is retained and redacted without DB lookup override."""
    profile = KullaniciProfili(ana_kullanici=AileUyesi(ad="Ali", yas=40, cinsiyet="erkek"))
    profil_olustur_db(
        kullanici_adi="VeritabaniAdi",
        profil=profile,
        telefon="5554443322",
    )

    etkilesim_logla(
        telefon="5554443322",
        kullanici_adi="OzelGonderilenAd",
        sayfa="CureBot",
        istek="Plan",
        cevap="Menü",
    )

    logs = loglari_getir_db("5554443322")
    assert len(logs) == 1
    assert logs[0]["kullanici_adi"] == "OzelGonderilenAd"


def test_etkilesim_logla_handles_unregistered_identity(test_db_path):
    """Unregistered caller logs with empty kullanici_adi and None account_id without error."""
    etkilesim_logla(
        telefon="kayitsiz@example.com",
        kullanici_adi="",
        sayfa="CureBot",
        istek="Merhaba",
        cevap="Hoş geldiniz",
    )

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT account_id, kullanici_adi, sayfa FROM interaction_logs WHERE sayfa = 'CureBot'")
        row = cursor.fetchone()
        assert row is not None
        assert row[0] is None
        assert row[1] == ""
