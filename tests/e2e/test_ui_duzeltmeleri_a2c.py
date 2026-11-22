"""Görev 84 Faz A2c: ekran görüntüsü incelemesinden kalan 3 görsel/yerleşim düzeltmesi E2E testleri."""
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
    prefix = os.environ.get("A2C_SHOT_PREFIX", "").strip()
    if not prefix:
        return
    hedef = Path(".tmp/reports") / f"{prefix}_{ad}.png"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(hedef), full_page=False)


def test_mobil_haftalik_plan_son_satir_tarifi_al_fab_altinda_kalmaz(authenticated_page) -> None:
    """390×844 mobilde son satırdaki Tarifi Al (Kahvaltı + Öğle) FAB altında kalmamalı ve tıklanabilmeli."""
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
    page.locator("#planResult table tbody tr").nth(6).wait_for(state="visible", timeout=5000)

    # Masaüstü ekran görüntüsü (sayfa sonu)
    page.set_viewport_size({"width": 1280, "height": 800})
    page.evaluate("window.scrollTo({ top: document.documentElement.scrollHeight, behavior: 'instant' })")
    page.wait_for_timeout(150)
    _shot(page, "plan_alt_desktop")

    # 390×844 mobil: gün gün kart görünümünde son karttaki Öğle ve Kahvaltı Tarifi Al bağlantıları
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(150)

    son_kart = page.locator("#planResult [data-plan-day-card]").last
    ogle_tarifi_al = son_kart.locator('[data-plan-meal-type="lunch"] [data-weekly-action="recipe"]')
    kahvalti_tarifi_al = son_kart.locator('[data-plan-meal-type="breakfast"] [data-weekly-action="recipe"]')

    # Son karttaki Öğle bağlantısını görünür alana al (anında kaydır)
    ogle_tarifi_al.evaluate("el => el.scrollIntoView({ block: 'end', inline: 'center', behavior: 'instant' })")
    page.wait_for_timeout(150)
    _shot(page, "plan_alt_mobile")

    def _hit_kontrol(locator) -> dict:
        return locator.evaluate(
            """el => {
                const r = el.getBoundingClientRect();
                const fab = document.querySelector('.cm-assistant-root');
                const fabRect = fab ? fab.getBoundingClientRect() : null;
                const nav = document.querySelector('.mobile-nav');
                const navRect = nav ? nav.getBoundingClientRect() : null;
                const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
                const hitsButton = Boolean(hit && (hit === el || el.contains(hit)));
                const hitsFab = Boolean(hit && fab && (hit === fab || fab.contains(hit)));
                const hitsNav = Boolean(hit && nav && (hit === nav || nav.contains(hit)));
                return {
                    hitsButton,
                    hitsFab,
                    hitsNav,
                    btnBottom: Math.round(r.bottom),
                    fabTop: fabRect ? Math.round(fabRect.top) : null,
                    navTop: navRect ? Math.round(navRect.top) : null,
                };
            }"""
        )

    ogle_durum = _hit_kontrol(ogle_tarifi_al)
    assert ogle_durum["hitsFab"] is False, f"Öğle Tarifi Al FAB altında: {ogle_durum}"
    assert ogle_durum["hitsNav"] is False, f"Öğle Tarifi Al mobil menü altında: {ogle_durum}"
    assert ogle_durum["hitsButton"] is True, f"Öğle Tarifi Al tıklanamıyor: {ogle_durum}"

    # Sayfa en alta kaydırıldığında da hem Kahvaltı hem Öğle Tarifi Al + Yeniden Oluştur FAB'ın üstünde kalmalı
    page.evaluate("window.scrollTo({ top: document.documentElement.scrollHeight, behavior: 'instant' })")
    page.wait_for_timeout(150)
    alt_bosluk = page.evaluate(
        """() => {
            const regen = document.getElementById('regeneratePlanBtn');
            const fab = document.querySelector('.cm-assistant-root');
            return {
                regenBottom: Math.round(regen.getBoundingClientRect().bottom),
                fabTop: Math.round(fab.getBoundingClientRect().top),
            };
        }"""
    )
    assert alt_bosluk["regenBottom"] <= alt_bosluk["fabTop"], f"Sayfa sonu FAB altında kalıyor: {alt_bosluk}"

    kahvalti_tarifi_al.evaluate("el => el.scrollIntoView({ block: 'end', inline: 'center', behavior: 'instant' })")
    page.wait_for_timeout(120)
    kahvalti_durum = _hit_kontrol(kahvalti_tarifi_al)
    assert kahvalti_durum["hitsFab"] is False, f"Kahvaltı Tarifi Al FAB altında: {kahvalti_durum}"
    assert kahvalti_durum["hitsButton"] is True, f"Kahvaltı Tarifi Al tıklanamıyor: {kahvalti_durum}"
    assert runtime_errors == []


def test_kayit_mobil_baslik_linki_ve_input_stilleri_esit(browser_page, e2e_base_url: str) -> None:
    """/kayit mobilde giriş linki başlığın altında yer almalı ve tüm input alanları aynı stile sahip olmalı."""
    page, _context, runtime_errors = browser_page

    page.set_viewport_size({"width": 1280, "height": 800})
    page.goto(f"{e2e_base_url}/kayit", wait_until="domcontentloaded")
    page.wait_for_selector("#email")
    _shot(page, "kayit_desktop")

    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(150)
    _shot(page, "kayit_mobile")

    yerlesim = page.evaluate(
        """() => {
            const h2 = document.querySelector('h2');
            const link = document.querySelector('a[href="/giris"]');
            const h2r = h2.getBoundingClientRect();
            const lr = link.getBoundingClientRect();
            return {
                h2Bottom: Math.round(h2r.bottom),
                linkTop: Math.round(lr.top),
                linkWidth: Math.round(lr.width),
                linkHeight: Math.round(lr.height),
            };
        }"""
    )
    assert yerlesim["linkTop"] >= yerlesim["h2Bottom"] - 2, f"Giriş linki mobilde başlığın altında değil: {yerlesim}"
    assert yerlesim["linkWidth"] >= 180, f"Giriş linki dar sütuna sıkışmış: {yerlesim}"

    stiller = page.evaluate(
        """() => {
            const ids = ['fullName', 'email', 'phoneNumber', 'password', 'age'];
            return Object.fromEntries(ids.map(id => {
                const cs = getComputedStyle(document.getElementById(id));
                return [id, {
                    borderColor: cs.borderTopColor,
                    borderRadius: cs.borderTopLeftRadius,
                    borderWidth: cs.borderTopWidth,
                    paddingTop: cs.paddingTop,
                }];
            }));
        }"""
    )
    ref = stiller["fullName"]
    for alan in ("email", "phoneNumber", "password", "age"):
        assert stiller[alan] == ref, f"{alan} stili fullName ile farklı: {stiller[alan]} != {ref}"
    assert ref["borderRadius"] == "8px", f"Beklenen yuvarlatma 8px: {ref}"
    assert runtime_errors == []


def test_action_modal_icerige_gore_yukseklik_ve_uzun_icerikte_kaydirma(authenticated_page) -> None:
    """#actionModal tek satır içerikte ekranı kaplamamalı; uzun içerikte max-h + kaydırma çalışmalı."""
    page, _context, runtime_errors, _user = authenticated_page
    page.wait_for_function("window.WeeklyActions")

    # 1) Tek satır içerik — masaüstü + mobil
    page.set_viewport_size({"width": 1280, "height": 800})
    page.evaluate("window.WeeklyActions.openModal('Örnek Öğün', 'Kısa özet', '<p>Tek satır içerik.</p>')")
    page.wait_for_selector("#actionModal:not(.hidden)")
    page.wait_for_timeout(120)
    _shot(page, "action_modal_kisa_desktop")

    kisa_desktop = page.evaluate(
        "() => Math.round(document.querySelector('#actionModal > .card').getBoundingClientRect().height)"
    )
    assert kisa_desktop < 420, f"Tek satır modal masaüstünde çok uzun: {kisa_desktop}px"

    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(120)
    _shot(page, "action_modal_kisa_mobile")
    kisa_mobile = page.evaluate(
        "() => Math.round(document.querySelector('#actionModal > .card').getBoundingClientRect().height)"
    )
    assert kisa_mobile < 440, f"Tek satır modal mobilde çok uzun: {kisa_mobile}px"

    # 2) Uzun içerik — max-h + iç kaydırma + Kapat görünür
    uzun_html = "".join(f"<p class='mb-3'>Adım {i}: Sebzeleri doğrayıp zeytinyağında soteleyin.</p>" for i in range(1, 45))
    page.set_viewport_size({"width": 1280, "height": 800})
    page.evaluate(
        "html => window.WeeklyActions.openModal('Uzun Tarif', 'Detaylı tarif', html)",
        uzun_html,
    )
    page.wait_for_timeout(120)
    _shot(page, "action_modal_uzun_desktop")

    for ad, vp in (("desktop", {"width": 1280, "height": 800}), ("mobile", {"width": 390, "height": 844})):
        page.set_viewport_size(vp)
        page.wait_for_timeout(120)
        if ad == "mobile":
            _shot(page, "action_modal_uzun_mobile")
        olcum = page.evaluate(
            """() => {
                const card = document.querySelector('#actionModal > .card');
                const body = document.getElementById('actionModalContent');
                const closeBtn = document.querySelector('#actionModal button.btn-secondary[data-weekly-action="close"]');
                const cr = card.getBoundingClientRect();
                const br = closeBtn.getBoundingClientRect();
                return {
                    cardHeight: Math.round(cr.height),
                    viewportHeight: window.innerHeight,
                    scrollable: body.scrollHeight > body.clientHeight,
                    closeInView: br.top >= 0 && br.bottom <= window.innerHeight,
                };
            }"""
        )
        assert olcum["cardHeight"] <= int(olcum["viewportHeight"] * 0.90), f"Uzun modal taşıyor ({ad}): {olcum}"
        assert olcum["scrollable"] is True, f"Uzun modal kaydırılabilir değil ({ad}): {olcum}"
        assert olcum["closeInView"] is True, f"Kapat düğmesi görünüm dışında ({ad}): {olcum}"

    page.locator('#actionModal button.btn-secondary[data-weekly-action="close"]').click()
    page.wait_for_selector("#actionModal.hidden", state="attached")
    assert runtime_errors == []
