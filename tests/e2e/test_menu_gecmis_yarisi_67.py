"""Görev 67 e2e kök nedeni: menü hedefi değişince çağrılan `loadMenuHistory()` (gecikme 0) gerçek `/api/history`'yi
bekler; yanıt, kendisinden SONRA başlayıp biten bir taramanın sonucu çizildikten sonra gelir ve geçmiş boşsa
`#menuScanResult`'ı siler (`menu-scanner.js` "target switch" dalı). Tam e2e koşusunda yükte görüldü
(`test_curebot_upload_menu_fridge_and_qr_fallback`, iz: `.tmp/reports/e2e_iz/g67b_e2e_kirmizi/`).

Deterministik yeniden üretim: geçmiş isteği tutulur, tarama çizilir, sonra boş geçmiş bırakılır.
"""
from __future__ import annotations

import json


def _json(route, payload: dict, status: int = 200) -> None:
    route.fulfill(status=status, content_type="application/json", body=json.dumps(payload, ensure_ascii=False))


def test_hedef_degisimi_gecmisi_sonradan_gelen_tarama_sonucunu_silmez(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    page.evaluate("switchTab('tarayici')")
    page.locator("#menuHistoryList").wait_for(state="attached")

    tutulan: list = []
    page.route("**/api/history*", lambda route: tutulan.append(route))
    page.route("**/api/scan-menu", lambda route: _json(route, {"success": True, "analiz": "E2E yaris analizi tamam."}))

    # Hedef değişimiyle aynı çağrı (profile-family-manager menuTarget change); promise döndürülmez — istek tutuluyor.
    page.evaluate("() => { window.loadMenuHistory(); }")
    page.wait_for_function("() => true")
    page.fill("#menuUrlInput", "https://example.com/menu")
    page.evaluate("window.MenuScanner.scanMenu()")
    page.locator("#menuScanResult").get_by_text("E2E yaris analizi").wait_for()
    assert tutulan, "hedef değişimi geçmiş isteği tutulmadı"

    page.unroute("**/api/history*")
    for route in tutulan:  # geç gelen, BOŞ geçmiş (sahte tarama DB'ye yazılmaz)
        _json(route, {"loglar": []})
    page.locator("#menuHistoryList").get_by_text("Henüz kayıtlı menü analizi yok.").wait_for()
    page.wait_for_timeout(300)
    assert page.locator("#menuScanResult").get_by_text("E2E yaris analizi").is_visible()
    assert runtime_errors == []
