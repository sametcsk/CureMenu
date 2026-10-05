"""KVKK (Görev 21b ADIM 6): sayfalar tarayıcıdan hiçbir üçüncü tarafa istek atmaz (IP/User-Agent sızmaz)."""
from __future__ import annotations

from conftest import DISARI_ISTEKLER, seed_authenticated_user


def test_genel_sayfalar_ucuncu_tarafa_istek_atmaz(browser_page, e2e_base_url: str) -> None:
    page, _context, runtime_errors = browser_page
    for yol in ("/", "/giris", "/kayit", "/guven"):
        page.goto(e2e_base_url + yol, wait_until="networkidle")
    assert DISARI_ISTEKLER == []
    assert runtime_errors == []


def test_panel_ucuncu_tarafa_istek_atmaz_ve_yerel_yazi_tipi_yuklenir(browser_page, e2e_base_url: str) -> None:
    page, context, runtime_errors = browser_page
    seed_authenticated_user(page, context, e2e_base_url)
    page.goto(e2e_base_url + "/dashboard", wait_until="networkidle")
    assert DISARI_ISTEKLER == []
    # Yerel Inter gerçekten yüklenebiliyor (CDN'e düşmeden).
    for yuz, metin in (("16px Inter", "Merhaba şğİ"), ('24px "Material Symbols Outlined"', "home")):
        yuklenen = page.evaluate("([y, m]) => document.fonts.load(y, m).then(f => f.length)", [yuz, metin])
        assert yuklenen >= 1, yuz
    assert DISARI_ISTEKLER == []
    assert runtime_errors == []
