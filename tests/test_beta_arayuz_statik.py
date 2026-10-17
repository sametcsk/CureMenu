"""Görev 28-2 arayüz istisnası: erken sürüm bandı + 375px alt sekme çubuğu + yüzen düğme (statik sözleşme; görsel kanıt .tmp/reports/g28_mobil/)."""
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
DASH = (FRONTEND / "dashboard.html").read_text(encoding="utf-8")
WIDGET = (FRONTEND / "modules" / "chat-widget.js").read_text(encoding="utf-8")


def test_erken_surum_bandi_metni_ve_oturum_boyunca_kapanma():
    assert "Erken sürüm — CureMenu karar destek aracıdır, tıbbi tavsiye değildir. Geri bildirimin çok değerli." in DASH
    assert 'id="earlyVersionClose"' in DASH
    assert "sessionStorage.setItem(KEY, '1')" in DASH  # localStorage değil: yalnız oturum boyunca


def test_alt_sekme_cubugu_sabit_genislik_dayatmaz():
    assert ".mobile-tab-btn{flex:0 0 72px}" not in DASH  # 7 sekme x 72px = 504px > 375px (taşma)
    assert ".mobile-nav .mobile-tab-btn{flex:1 1 0;min-width:0" in DASH


def test_modal_aciksa_yuzen_curebot_dugmesi_gizlenir():
    assert 'body:has(.fixed.inset-0:not(.hidden)) .cm-assistant-root:not([data-open="true"]) { display: none; }' in WIDGET


def test_geri_bildirim_widget_serbest_metin_alani_icermez_ve_sabit_nedenleri_tasir():
    assert 'event === "mesaj_id"' not in WIDGET and 'eventName === "mesaj_id"' in WIDGET
    for kod in ("yanlis_bilgi", "anlasilmadi", "gereksiz_uyari", "eksik_cevap", "diger"):
        assert f'"{kod}"' in WIDGET
    govde = WIDGET[WIDGET.index("geriBildirimGoster()"):WIDGET.index("showError(msg)")]
    assert "textarea" not in govde.lower() and 'createElement("input")' not in govde  # kurucu kararı: serbest not YOK
    assert "/api/chat/geri-bildirim" in govde


KAYIT = (FRONTEND / "kayit.html").read_text(encoding="utf-8")
GIRIS = (FRONTEND / "giris.html").read_text(encoding="utf-8")
AUTH = (FRONTEND / "modules" / "auth-manager.js").read_text(encoding="utf-8")


def test_kayit_eposta_zorunlu_telefon_istege_bagli():
    import re

    eposta = re.search(r'<input id="email"[^>]*>', KAYIT).group(0)
    telefon = re.search(r'<input id="phoneNumber"[^>]*>', KAYIT).group(0)
    assert 'type="email"' in eposta and " required" in eposta
    assert " required" not in telefon and "isteğe bağlı" in KAYIT


def test_giris_tek_alan_eposta_veya_telefon_ve_istemci_yollari():
    assert 'id="loginId"' in GIRIS and "E-posta veya telefon" in GIRIS and 'id="phoneNumber"' not in GIRIS
    assert "includes('@')" in AUTH and "{ email:" in AUTH and "telefon:" in AUTH  # iki API yolu
    assert "if (telefon) govde.telefon = telefon" in AUTH  # boş telefon gönderilmez
