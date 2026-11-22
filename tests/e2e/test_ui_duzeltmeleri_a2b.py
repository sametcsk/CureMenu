"""Görev 84 Faz A2 (İş 2): küçük ön yüz düzeltmeleri Playwright E2E testleri (masaüstü + 390px mobil)."""
from __future__ import annotations

import json
import os
from pathlib import Path

_ORNEK_PLAN = {
    "summary": "Haftalık örnek plan özeti",
    "warnings": [],
    "days": [
        {
            "day": gun,
            "breakfast": f"Yulaf Kasesi ({gun})",
            "lunch": f"Izgara Tavuk Salatası ({gun})",
            "dinner": f"Zeytinyağlı Sebze Tabağı ({gun})",
            "snacks": ["Elma ve yoğurt"],
            "notes": [],
        }
        for gun in ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
    ],
}


def _shot(page, ad: str) -> None:
    prefix = os.environ.get("A2B_SHOT_PREFIX", "").strip()
    if not prefix:
        return
    hedef = Path(".tmp/reports") / f"{prefix}_{ad}.png"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(hedef), full_page=False)


def test_kayit_link_favicon_ve_select_stili(browser_page, e2e_base_url: str) -> None:
    page, _context, _errors = browser_page
    page.set_viewport_size({"width": 1280, "height": 800})
    favicon_statuses: list[int] = []
    page.on("response", lambda r: favicon_statuses.append(r.status) if "favicon" in r.url else None)

    page.goto(f"{e2e_base_url}/kayit", wait_until="domcontentloaded")
    _shot(page, "kayit_desktop")
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(150)
    _shot(page, "kayit_mobile")
    page.set_viewport_size({"width": 1280, "height": 800})

    guven_link = page.locator("a", has_text="Güven & Hakkında")
    assert guven_link.count() == 1
    assert guven_link.get_attribute("href") == "/guven"
    assert page.locator('link[rel="icon"]').count() >= 1
    assert all(s == 200 for s in favicon_statuses)

    select_stili = page.evaluate(
        """() => {
            const s = document.getElementById('activityLevel');
            const cs = getComputedStyle(s);
            return { appearance: cs.appearance, bgImage: cs.backgroundImage, pr: parseFloat(cs.paddingRight) };
        }"""
    )
    assert select_stili["appearance"] == "none"
    assert "svg+xml" in select_stili["bgImage"]
    assert select_stili["pr"] >= 32


def test_aile_modal_aktivite_ve_fab_gizleme(authenticated_page, e2e_base_url: str) -> None:
    page, context, runtime_errors, _user = authenticated_page
    page.set_viewport_size({"width": 1280, "height": 800})
    page.wait_for_function("window.ChatWidget && document.querySelector('[data-cm-assistant-launcher]')")

    # Modal kapalıyken FAB sayfa öğelerinin üstünde ve tıklanabilir olmalı
    fab_ustte = page.evaluate(
        """() => {
            const btn = document.querySelector('[data-cm-assistant-launcher]');
            const r = btn.getBoundingClientRect();
            const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
            return Boolean(hit && (hit === btn || btn.contains(hit)));
        }"""
    )
    assert fab_ustte is True

    page.evaluate("switchTab('profile')")
    page.evaluate("window.ProfileManager.openAddMember()")
    page.wait_for_selector("#addModal:not(.hidden)")
    _shot(page, "aile_modal_desktop")
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(150)
    _shot(page, "aile_modal_mobile")
    page.set_viewport_size({"width": 1280, "height": 800})

    assert page.locator("[data-cm-assistant-launcher]").is_hidden()
    assert page.locator("#m_aktivite").count() == 1
    page.fill("#m_ad", "Deniz")
    page.fill("#m_yas", "28")
    page.fill("#m_boy", "168")
    page.fill("#m_kilo", "62")
    page.select_option("#m_cinsiyet", "kadın")
    page.select_option("#m_yakinlik", "kardes")
    page.select_option("#m_aktivite", "orta")
    page.locator("#m_aile_beyan").check()
    page.locator("#addModal button", has_text="Kaydet").click()
    page.wait_for_selector("#addModal.hidden", state="attached", timeout=5000)

    me = context.request.get(f"{e2e_base_url}/api/profile/me").json()
    deniz = next(u for u in me["profil"]["aile_uyeleri"] if u["ad"] == "Deniz")
    assert deniz["aktivite_duzeyi"] == "orta"

    page.evaluate(f"window.ProfileManager.editMember('{deniz['id']}')")
    page.wait_for_selector("#addModal:not(.hidden)")
    assert page.locator("#m_aktivite").input_value() == "orta"
    page.locator("#addModal button", has_text="Vazgeç").click()
    assert runtime_errors == []


def test_plan_tablo_mobil_kirpilmaz_yukleme_mesaji_ve_select_oku(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    page.set_viewport_size({"width": 1280, "height": 800})
    page.wait_for_function("window.ChatWidget && document.querySelector('[data-cm-assistant-launcher]')")
    page.evaluate("switchTab('plan')")

    def gecikmeli_plan(route) -> None:
        page.wait_for_timeout(500)
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({"ok": True, "plan": _ORNEK_PLAN}, ensure_ascii=False),
        )

    page.route("**/api/weekly-plan", gecikmeli_plan)
    page.locator("#generatePlanBtn").click()
    yukleme = page.locator("#planResult").get_by_text("Planın hazırlanıyor, 1 dakikayı bulabilir")
    yukleme.wait_for(state="visible", timeout=3000)
    _shot(page, "plan_yukleme_desktop")

    page.locator("#planResult table").wait_for(state="visible", timeout=5000)
    _shot(page, "plan_tablo_desktop")

    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(200)
    _shot(page, "plan_tablo_mobile")
    mobil_tasma = page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")
    mobil_fab_ustte = page.evaluate(
        """() => {
            const btn = document.querySelector('[data-cm-assistant-launcher]');
            const r = btn.getBoundingClientRect();
            const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
            return Boolean(hit && (hit === btn || btn.contains(hit)));
        }"""
    )

    page.set_viewport_size({"width": 1280, "height": 800})
    plan_select = page.evaluate(
        """() => {
            const s = document.getElementById('planTarget');
            const cs = getComputedStyle(s);
            return { appearance: cs.appearance, bgImage: cs.backgroundImage, pr: parseFloat(cs.paddingRight) };
        }"""
    )
    gun_sticky = page.evaluate(
        "() => getComputedStyle(document.querySelector('#planResult table tbody td')).position"
    )
    desktop_tasma = page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")

    assert plan_select["appearance"] == "none"
    assert "svg+xml" in plan_select["bgImage"]
    assert plan_select["pr"] >= 36
    assert gun_sticky == "sticky"
    assert desktop_tasma is True
    assert mobil_tasma is True
    assert mobil_fab_ustte is True
    assert runtime_errors == []


def test_action_modal_kapat_butonu_fab_altinda_kalmaz(authenticated_page) -> None:
    page, _context, runtime_errors, _user = authenticated_page
    page.set_viewport_size({"width": 1280, "height": 800})
    page.wait_for_function("window.ChatWidget && window.WeeklyActions")
    page.evaluate("window.WeeklyActions.openModal('Örnek Öğün', 'Öğün detayı', '<p>İçerik</p>')")
    page.wait_for_selector("#actionModal:not(.hidden)")
    _shot(page, "action_modal_desktop")
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(150)
    _shot(page, "action_modal_mobile")
    page.set_viewport_size({"width": 1280, "height": 800})

    assert page.locator("[data-cm-assistant-launcher]").is_hidden()
    kapat_ustte = page.evaluate(
        """() => {
            const btn = document.querySelector('#actionModal button.btn-secondary[data-weekly-action="close"]');
            const r = btn.getBoundingClientRect();
            const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
            return Boolean(hit && (hit === btn || btn.contains(hit)));
        }"""
    )
    assert kapat_ustte is True
    page.locator('#actionModal button.btn-secondary[data-weekly-action="close"]').click()
    page.wait_for_selector("#actionModal.hidden", state="attached")
    assert runtime_errors == []


def test_modalsiz_ekranlarda_fab_gorunur_masaustu_ve_mobil(authenticated_page) -> None:
    """Hiçbir modal açık değilken FAB dashboard (bütçe kartı dahil), plan ve profil sekmelerinde görünür ve tıklanabilir."""
    page, _context, runtime_errors, _user = authenticated_page
    page.wait_for_function("window.ChatWidget && document.querySelector('[data-cm-assistant-launcher]')")

    def _fab_gorunur_ve_ustte() -> bool:
        return bool(
            page.evaluate(
                """() => {
                    const btn = document.querySelector('[data-cm-assistant-launcher]');
                    if (!btn) return false;
                    const cs = getComputedStyle(btn);
                    if (cs.display === 'none' || cs.visibility === 'hidden') return false;
                    const r = btn.getBoundingClientRect();
                    if (r.width <= 0 || r.height <= 0) return false;
                    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
                    return Boolean(hit && (hit === btn || btn.contains(hit)));
                }"""
            )
        )

    for vp in ({"width": 1280, "height": 800}, {"width": 390, "height": 844}):
        page.set_viewport_size(vp)
        for sekme in ("dashboard", "plan", "profile"):
            page.evaluate(f"switchTab('{sekme}')")
            page.wait_for_timeout(120)
            if sekme == "dashboard":
                # Bütçe bölümü Ana Sayfa (dashboard) sekmesinde yer alır; onun üzerinde de FAB görünür kalmalı.
                page.evaluate("document.getElementById('budgetCard')?.scrollIntoView({block:'center'})")
                page.wait_for_timeout(80)
            assert _fab_gorunur_ve_ustte() is True, f"FAB gizli veya örtülü: vp={vp}, sekme={sekme}"
    assert runtime_errors == []


def test_buzdolabi_gecmis_yarisi_ikinci_yuklemeyi_ve_hatayi_ezmez(authenticated_page) -> None:
    """Kök neden (a2b E2E): yavaş /api/history yanıtı ne ikinci taramayı kilitlemeli ne de hata sonucunu silmeli."""
    page, _context, runtime_errors, _user = authenticated_page
    page.wait_for_function("window.MenuScanner")

    def yavas_gecmis(route) -> None:
        page.wait_for_timeout(800)
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({"success": True, "loglar": [], "has_more": False}),
        )

    page.route("**/api/history**", yavas_gecmis)
    page.route(
        "**/api/fridge-scan",
        lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(
                {
                    "success": True,
                    "malzemeler": "Yumurta, domates",
                    "tarif": "E2E sebzeli omlet",
                    "recipe_ingredients": ["yumurta", "domates"],
                }
            ),
        ),
    )

    page.evaluate("switchTab('buzdolabi')")
    page.set_input_files(
        "#fridgeImageInput",
        {"name": "fridge.png", "mimeType": "image/png", "buffer": b"fake-png"},
    )
    page.locator("#fridgeScanResult").get_by_text("E2E sebzeli omlet").wait_for(timeout=5000)
    page.locator("#fridgeHistoryList").get_by_text("Fotoğrafı ve tarifi aç").wait_for(timeout=5000)

    # /api/history hâlâ 800ms gecikmeyle uçuşta iken hemen ikinci (hatalı) yükleme yapılır.
    page.unroute("**/api/fridge-scan")
    page.route(
        "**/api/fridge-scan",
        lambda route: route.fulfill(
            status=400,
            content_type="application/json",
            body=json.dumps({"detail": "E2E gecersiz buzdolabi gorseli."}),
        ),
    )
    page.set_input_files(
        "#fridgeImageInput",
        {"name": "broken.jpg", "mimeType": "image/jpeg", "buffer": b"not-an-image"},
    )
    page.locator("#fridgeScanResult").get_by_text("E2E gecersiz buzdolabi gorseli.").wait_for(timeout=5000)
    # Eski /api/history yanıtı döndükten sonra bile hata mesajı silinmemeli.
    page.wait_for_timeout(1000)
    assert page.locator("#fridgeScanResult").get_by_text("E2E gecersiz buzdolabi gorseli.").is_visible()
    assert runtime_errors == []


