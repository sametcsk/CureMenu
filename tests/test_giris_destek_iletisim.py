"""Görev 28-3 merge: giriş sayfasındaki "Şifreni mi unuttun? Bize yaz: {{DESTEK_ILETISIM}}" — yasal alanlarla aynı yer tutucu kapısı."""
import pytest

from src.config import settings


def test_destek_iletisim_yasal_alan_kapisinda_ve_render_panelinde():
    assert "DESTEK_ILETISIM" in settings.LEGAL_TEXT_FIELDS
    assert "DESTEK_ILETISIM" in settings.legal_placeholder_fields()  # varsayılan yer tutucu: üretimde açılmaz


@pytest.mark.parametrize("app_env", ["production", "staging", "beta"])
@pytest.mark.parametrize("bad", ["", "  ", "[DESTEK İLETİŞİMİ]", "{{DESTEK_ILETISIM}}"])
def test_uretimde_bos_ya_da_yer_tutucu_destek_iletisimiyle_acilmaz(monkeypatch, app_env, bad):
    from test_production_readiness import _set_safe_production_config

    _set_safe_production_config(monkeypatch)
    monkeypatch.setattr(settings, "APP_ENV", app_env)
    monkeypatch.setattr(settings, "DESTEK_ILETISIM", bad)
    with pytest.raises(ValueError, match="DESTEK_ILETISIM"):
        settings.validate_startup_security()


def test_dolu_destek_iletisimiyle_uretim_acilir(monkeypatch):
    from test_production_readiness import _set_safe_production_config

    _set_safe_production_config(monkeypatch)
    monkeypatch.setattr(settings, "APP_ENV", "staging")
    monkeypatch.setattr(settings, "DESTEK_ILETISIM", "destek@ornek.com")
    settings.validate_startup_security()


def test_giris_sayfasi_degeri_basar_yer_tutucu_kalmaz(client, monkeypatch):
    monkeypatch.setattr(settings, "DESTEK_ILETISIM", "destek@ornek.com")
    r = client.get("/giris")
    assert r.status_code == 200 and "Şifreni mi unuttun? Bize yaz: destek@ornek.com" in r.text
    assert "{{" not in r.text and r.headers["cache-control"] == "no-store"


def test_deger_html_kacislanarak_girer(client, monkeypatch):
    monkeypatch.setattr(settings, "DESTEK_ILETISIM", '<script>alert(1)</script> & "x"')
    html = client.get("/giris").text
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt; &amp; &quot;x&quot;" in html


def test_gelistirmede_yer_tutucu_gorunur(client):
    assert "[DESTEK İLETİŞİMİ]" in client.get("/giris").text
