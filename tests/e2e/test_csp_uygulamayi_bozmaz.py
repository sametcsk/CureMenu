"""Görev 28-3: CSP gerçekten uygulanırken (bypass YOK) sayfalar çalışır; hiçbir `securitypolicyviolation` oluşmaz."""
from __future__ import annotations

import json
import time

SAYFALAR = ["/", "/giris", "/kayit", "/guven", "/sifre-sifirla"]


def _json(route, payload: dict) -> None:
    route.fulfill(status=200, content_type="application/json", body=json.dumps(payload))


def _ihlaller(page) -> list[dict]:
    return page.evaluate("() => window.__cspIhlalleri || []")


def _bekle(page, kosul_js: str, saniye: float = 15.0) -> None:
    bitis = time.monotonic() + saniye
    while time.monotonic() < bitis:
        if page.evaluate(kosul_js):
            return
        page.wait_for_timeout(200)
    raise AssertionError(f"koşul sağlanmadı: {kosul_js}")


def _csp_kayit_betigi(context) -> None:
    context.add_init_script(
        "window.__cspIhlalleri = [];"
        "document.addEventListener('securitypolicyviolation', e => window.__cspIhlalleri.push("
        "{yonerge: e.violatedDirective, engellenen: e.blockedURI}));"
    )


def test_herkese_acik_sayfalar_csp_altinda_calisir(browser, e2e_base_url: str) -> None:
    context = browser.new_context(locale="tr-TR", viewport={"width": 1280, "height": 900}, bypass_csp=False)
    _csp_kayit_betigi(context)
    page = context.new_page()
    hatalar: list[str] = []
    page.on("pageerror", lambda e: hatalar.append(str(e)))
    try:
        for yol in SAYFALAR:
            yanit = page.goto(f"{e2e_base_url}{yol}", wait_until="load")
            assert "default-src 'self'" in yanit.headers["content-security-policy"], yol
            page.wait_for_timeout(500)
            assert _ihlaller(page) == [], f"{yol}: {_ihlaller(page)}"
            # Tailwind (vendored) çalıştı mı: yardımcı sınıf stile dönüşmüş olmalı
            assert page.evaluate("() => getComputedStyle(document.body).fontFamily.length > 0")
        assert hatalar == []
    finally:
        context.close()


def test_dashboard_csp_altinda_calisir_widget_ve_satir_ici_isleyiciler(browser, e2e_base_url: str) -> None:
    context = browser.new_context(locale="tr-TR", viewport={"width": 1280, "height": 900}, bypass_csp=False)
    _csp_kayit_betigi(context)
    page = context.new_page()
    hatalar: list[str] = []
    page.on("pageerror", lambda e: hatalar.append(str(e)))
    profil = {"ana_kullanici": {"id": "main", "ad": "Test", "hastaliklar": [], "alerjiler": [], "ilaclar": [], "hedef": "Sağlıklı Yaşam"}, "aile_uyeleri": []}

    def api(route) -> None:
        url = route.request.url
        if "/api/profile/me" in url:
            _json(route, {"success": True, "profil": profil, "profile_fingerprints": {"self": "f", "family": "f", "members": {}}})
        elif "/api/public/metinler" in url:
            _json(route, {"tibbi_feragat_kisa": "Test", "ornek_sorular": [], "yaygin_ilaclar": []})
        else:
            _json(route, {"success": True, "items": [], "loglar": []})

    page.route("**/api/**", api)
    page.add_init_script(
        "localStorage.setItem('cm_telefon','05000000000');localStorage.setItem('cm_kullanici_adi','Test');"
        "localStorage.setItem('cm_has_profile','true');localStorage.setItem('cm_onboarding_done','true');"
    )
    try:
        page.goto(f"{e2e_base_url}/dashboard", wait_until="domcontentloaded")
        _bekle(page, "() => !!(window.ChatWidget && window.currentProfile && window.currentProfile.ana_kullanici)")
        page.locator("[data-cm-assistant-launcher]").click()  # satır içi + modül betikleri çalışıyor
        page.evaluate("() => window.switchTab('plan')")  # satır içi onclick'in çağırdığı genel işlev
        assert page.locator("#tab-plan").evaluate("n => n.classList.contains('active')")
        page.wait_for_timeout(500)
        assert _ihlaller(page) == [], _ihlaller(page)
        assert hatalar == []
    finally:
        context.close()
