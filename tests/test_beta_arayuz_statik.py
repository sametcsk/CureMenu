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
