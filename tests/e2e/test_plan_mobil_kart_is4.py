"""Görev 84 İş 4: Mobilde (<768px) haftalık plan gün gün kart görünümü E2E testleri."""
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
    prefix = os.environ.get("IS4_SHOT_PREFIX", "").strip()
    if not prefix:
        return
    hedef = Path(".tmp/reports") / f"{prefix}_{ad}.png"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(hedef), full_page=False)


def test_mobil_haftalik_plan_gun_gun_kart_yatay_kaydirmasiz_ve_tiklanabilir(authenticated_page) -> None:
    """<768px'te haftalık plan tablo yerine 7 gün kartı gösterir; yatay kaydırma yok, tüm bağlantılar tıklanabilir."""
    page, _context, runtime_errors, _user = authenticated_page
    page.wait_for_function("window.ChatWidget && document.querySelector('[data-cm-assistant-launcher]')")
    page.evaluate("switchTab('plan')")

    page.route(
        "**/api/weekly-plan",
        lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({"ok": True, "plan": _ORNEK_PLAN}, ensure_ascii=False),
        ),
    )
    page.locator("#generatePlanBtn").click()
    page.locator("#planResult table tbody tr").nth(6).wait_for(state="attached", timeout=5000)

    # 1) Masaüstü (1280×800): tablo görünür, mobil kartlar gizli
    page.set_viewport_size({"width": 1280, "height": 800})
    page.wait_for_timeout(150)
    _shot(page, "desktop")
    assert page.locator("#planResult table").is_visible()

    # 2) Mobil (390×844): önce üst ve alt ekran görüntüsü al (kırmızı koşuda eski tabloyu da belgeler)
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(150)
    _shot(page, "mobile_ust")
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    page.wait_for_timeout(150)
    _shot(page, "mobile_alt")

    # Mobilde masaüstü tablosu gizli, 7 gün kartı görünür olmalı
    assert page.locator("#planResult table").is_hidden(), "Mobilde (<768px) tablo gizli olmalı"
    kartlar = page.locator("#planResult [data-plan-day-card]")
    assert kartlar.count() == 7, f"7 gün kartı bekleniyor, bulunan: {kartlar.count()}"
    assert kartlar.first.is_visible()

    # Yatay kaydırma olmamalı ve mobilde sticky Gün sütunu görünür olmamalı
    yatay_durum = page.evaluate(
        """() => {
            const docOverflow = document.documentElement.scrollWidth > window.innerWidth;
            const visibleSticky = Array.from(document.querySelectorAll('#planResult .sticky')).some(el => {
                const r = el.getBoundingClientRect();
                return r.width > 0 && r.height > 0;
            });
            return { docOverflow, visibleSticky };
        }"""
    )
    assert yatay_durum["docOverflow"] is False, f"Mobilde yatay kaydırma var: {yatay_durum}"
    assert yatay_durum["visibleSticky"] is False, f"Mobilde sticky Gün sütunu görünür: {yatay_durum}"

    # İlk kartta öğünler alt alta (öğün adı, durum, Tarifi Al, Alternatif öner)
    ilk_kart = kartlar.first
    assert ilk_kart.locator('[data-meal-slot]').count() == 4  # 3 ana öğün + 1 ara öğün
    assert ilk_kart.locator('[data-weekly-action="recipe"]').count() == 3
    assert ilk_kart.locator('[data-weekly-action="alternative"]').count() == 3
    assert ilk_kart.get_by_text("Girilmedi").count() >= 3

    # Son kart (Pazar): tüm bağlantılar (öğün slotu, Tarifi Al, Alternatif öner) elementFromPoint ile tıklanabilir
    son_kart = kartlar.last
    butonlar = son_kart.locator('[data-meal-slot], [data-weekly-action="recipe"], [data-weekly-action="alternative"]')
    assert butonlar.count() == 10  # 4 slot + 3 Tarifi Al + 3 Alternatif öner
    for i in range(butonlar.count()):
        btn = butonlar.nth(i)
        btn.evaluate("el => el.scrollIntoView({ block: 'center' })")
        page.wait_for_timeout(40)
        hit = btn.evaluate(
            """el => {
                const r = el.getBoundingClientRect();
                const fab = document.querySelector('.cm-assistant-root');
                const nav = document.querySelector('.mobile-nav');
                const grocery = document.querySelector('[data-grocery-action="calculate-budget"]');
                const h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
                return {
                    hitsSelf: Boolean(h && (h === el || el.contains(h))),
                    hitsFab: Boolean(h && fab && (h === fab || fab.contains(h))),
                    hitsNav: Boolean(h && nav && (h === nav || nav.contains(h))),
                    hitsGrocery: Boolean(h && grocery && (h === grocery || grocery.contains(h))),
                    text: (el.textContent || '').trim().slice(0, 40),
                };
            }"""
        )
        assert hit["hitsFab"] is False, f"FAB son kart bağlantısını örtüyor: {hit}"
        assert hit["hitsNav"] is False, f"Mobil menü son kart bağlantısını örtüyor: {hit}"
        assert hit["hitsGrocery"] is False, f"Bütçe butonu son kart bağlantısını örtüyor: {hit}"
        assert hit["hitsSelf"] is True, f"Son kart bağlantısı tıklanamıyor: {hit}"

    # Sayfa en alta kaydırıldığında son kart içeriği FAB ve "Alışveriş ve Bütçeyi Hesapla" butonunun üstünde
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    page.wait_for_timeout(120)
    alt_yerlesim = page.evaluate(
        """() => {
            const sonKart = document.querySelectorAll('#planResult [data-plan-day-card]')[6];
            const grocery = document.querySelector('[data-grocery-action="calculate-budget"]');
            const regen = document.getElementById('regeneratePlanBtn');
            const fab = document.querySelector('.cm-assistant-root');
            return {
                sonKartBottom: Math.round(sonKart.getBoundingClientRect().bottom),
                groceryTop: Math.round(grocery.getBoundingClientRect().top),
                regenBottom: Math.round(regen.getBoundingClientRect().bottom),
                fabTop: Math.round(fab.getBoundingClientRect().top),
            };
        }"""
    )
    assert alt_yerlesim["groceryTop"] >= alt_yerlesim["sonKartBottom"] - 1, f"Bütçe butonu son kartı örtüyor: {alt_yerlesim}"
    assert alt_yerlesim["sonKartBottom"] <= alt_yerlesim["fabTop"], f"FAB son kartı örtüyor: {alt_yerlesim}"
    assert alt_yerlesim["regenBottom"] <= alt_yerlesim["fabTop"], f"FAB sayfa sonunu örtüyor: {alt_yerlesim}"
    assert runtime_errors == []
