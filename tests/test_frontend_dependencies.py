"""Frontend bağımlılıkları: hepsi yerel ve sürüm sabitli (KVKK Görev 21b: üçüncü tarafa IP/User-Agent sızmaz)."""
import re
from html.parser import HTMLParser
from pathlib import Path


FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"
VENDOR_DIR = FRONTEND_DIR / "vendor"
SAYFALAR = sorted(p.name for p in FRONTEND_DIR.glob("*.html"))


class VarlikAyristirici(HTMLParser):
    def __init__(self):
        super().__init__()
        self.varliklar: list[str] = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        url = values.get("src") if tag in {"script", "img", "iframe"} else values.get("href") if tag == "link" else None
        if url:
            self.varliklar.append(url)


def _varliklar(dosya: str) -> list[str]:
    ayristirici = VarlikAyristirici()
    ayristirici.feed((FRONTEND_DIR / dosya).read_text(encoding="utf-8"))
    return ayristirici.varliklar


# sayfa -> yerel varlıklar (sıra önemli değil, küme)
BEKLENEN_YEREL = {
    "dashboard.html": {
        "/static/vendor/tailwind-3.4.17.js", "/static/vendor/marked-12.0.2.min.js",
        "/static/vendor/dompurify-3.4.12.min.js", "/static/vendor/chart-4.4.7.umd.min.js",
        "/static/vendor/html5-qrcode-2.3.8.min.js", "/static/vendor/fonts.css",
    },
    "giris.html": {"/static/vendor/tailwind-3.4.17.js", "/static/vendor/fonts.css"},
    "yasal.html": {
        "/static/vendor/tailwind-3.4.17.js", "/static/vendor/fonts.css",
        "/static/vendor/marked-12.0.2.min.js", "/static/vendor/dompurify-3.4.12.min.js",
    },
    "guven.html": {
        "/static/vendor/tailwind-3.4.17.js", "/static/vendor/fonts.css",
        "/static/vendor/marked-12.0.2.min.js", "/static/vendor/dompurify-3.4.12.min.js",
    },
    "index.html": {
        "/static/vendor/tailwind-3.4.17.js", "/static/vendor/fonts.css",
        "/static/vendor/marked-12.0.2.min.js", "/static/vendor/dompurify-3.4.12.min.js",
    },
    "kayit.html": {
        "/static/vendor/tailwind-3.4.17.js", "/static/vendor/fonts.css",
        "/static/vendor/marked-12.0.2.min.js", "/static/vendor/dompurify-3.4.12.min.js",
    },
}


def test_html_sayfalarinda_harici_varlik_yok():
    for dosya in SAYFALAR:
        for varlik in _varliklar(dosya):
            assert not re.match(r"(https?:)?//", varlik), f"{dosya}: harici varlık {varlik}"


def test_beklenen_yerel_varliklar_mevcut_ve_baglanmis():
    for dosya, beklenen in BEKLENEN_YEREL.items():
        yerel = {v for v in _varliklar(dosya) if v.startswith("/static/vendor/")}
        assert beklenen <= yerel, f"{dosya}: eksik {beklenen - yerel}"
        for v in yerel:
            assert (FRONTEND_DIR / v.removeprefix("/static/")).is_file(), f"{dosya}: dosya yok {v}"


def test_dashboard_uses_local_pinned_qr_scanner():
    html = (FRONTEND_DIR / "dashboard.html").read_text(encoding="utf-8")
    vendor = VENDOR_DIR / "html5-qrcode-2.3.8.min.js"
    assert 'src="/static/vendor/html5-qrcode-2.3.8.min.js"' in html
    assert vendor.stat().st_size > 100_000


def test_yazi_tipi_css_yalniz_yerel_dosyalara_bakar():
    css = (VENDOR_DIR / "fonts.css").read_text(encoding="utf-8")
    adresler = re.findall(r"url\(([^)]+)\)", css)
    assert adresler and all(a.startswith("fonts/") and (VENDOR_DIR / a).is_file() for a in adresler)
    assert "googleapis" not in css and "gstatic" not in css


def test_js_ve_css_dosyalarinda_harici_kaynak_cagrisi_yok():
    desen = re.compile(r"""(?:src|href)\s*=\s*["']https?://|@import\s+url\(["']?https?://|importScripts\(["']https?://""")
    for yol in list(FRONTEND_DIR.glob("modules/*.js")) + list(FRONTEND_DIR.glob("*.js")) + list(VENDOR_DIR.glob("fonts.css")):
        assert not desen.search(yol.read_text(encoding="utf-8")), yol.name
