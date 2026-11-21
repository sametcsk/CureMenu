"""Görev 84 Faz A2 (İş 1): 404 HEDEF_BULUNAMADI ön yüz davranışı E2E testi.

Gerçek sunucuyla sınar:
- Hesaba gerçek bir aile üyesi (`Ece`) eklenir ve seçilir.
- Üye sunucuda silinir (`DELETE /api/family/{uye_id}`), tarayıcıdaki seçim hâlâ eski kimliktedir.
- Sohbet veya plan isteği atıldığında gerçek sunucu 404 `HEDEF_BULUNAMADI` döner.
- `TargetStore` "kendim"e sıfırlanır (seçiciler + CureBot başlığı),
- Kullanıcıya "Seçili kişi bulunamadı, seçimin sıfırlandı" gösterilir,
- İstek otomatik yeniden gönderilmez.
"""
from __future__ import annotations

import json

SECICILER = ["#planTarget", "#menuTarget", "#fridgeTarget", "#tahlilTarget"]


def _gercek_uye_ekle(page, context, base_url: str, ad: str = "Ece") -> str:
    riza = context.request.get(f"{base_url}/api/consent").json()
    surum = riza["guncel_surumler"]["aile_beyan"]
    ekle = context.request.post(
        f"{base_url}/api/family/add",
        data={
            "ad": ad,
            "yas": 14,
            "cinsiyet": "kadın",
            "yakinlik": "kız",
            "hastaliklar": [],
            "alerjiler": [],
            "ilaclar": [],
            "aile_beyan_surumu": surum,
        },
    )
    assert ekle.status == 200, ekle.text()
    uye_id = ekle.json()["uye_id"]
    page.reload()
    page.wait_for_function("window.currentProfile && window.currentProfile.aile_uyeleri.length >= 1")
    page.wait_for_function("window.ChatWidget && document.querySelector('[data-cm-header-context]')")
    page.evaluate("switchTab('plan')")
    return uye_id


def test_sohbet_404_hedef_bulunamadi_secimi_sifirlar_ve_tekrar_gondermez(
    authenticated_page, e2e_base_url: str,
) -> None:
    page, context, runtime_errors, _user = authenticated_page
    uye_id = _gercek_uye_ekle(page, context, e2e_base_url)

    page.select_option("#planTarget", uye_id)
    assert page.locator("[data-cm-header-context]").inner_text() == "Ece için"
    page.wait_for_timeout(300)

    # Üye arka planda silinir (başka sekme/oturum); bu sekme hâlâ eski kimliği taşır.
    assert context.request.delete(f"{e2e_base_url}/api/family/{uye_id}").status == 200

    sohbet_istekleri: list[dict] = []
    plan_yeniden_yukleme: list[str] = []

    def sohbet_izle(route) -> None:
        sohbet_istekleri.append(json.loads(route.request.post_data or "{}"))
        route.continue_()

    def kayitli_plan_izle(route) -> None:
        plan_yeniden_yukleme.append(route.request.url)
        route.continue_()

    page.route("**/api/chat", sohbet_izle)
    page.route("**/api/weekly-plan/saved*", kayitli_plan_izle)

    page.locator("[data-cm-assistant-launcher]").click()
    page.fill("[data-cm-assistant-input]", "Elma yiyebilir miyim?")
    page.locator("[data-cm-assistant-form]").evaluate("form => form.requestSubmit()")

    bildirim = page.locator("#cm-target-reset-notice")
    bildirim.wait_for(state="visible", timeout=5000)
    assert "Seçili kişi bulunamadı, seçimin sıfırlandı" in bildirim.inner_text()

    page.wait_for_timeout(500)
    assert len(sohbet_istekleri) == 1
    assert sohbet_istekleri[0]["kimin_icin"] == uye_id
    assert plan_yeniden_yukleme == []
    assert page.evaluate("() => window.TargetStore.get()") == "kendim"
    for secici in SECICILER:
        assert page.locator(secici).input_value() == "kendim", secici
    assert page.locator("[data-cm-header-context]").inner_text() != "Ece için"
    assert runtime_errors == []


def test_plan_404_hedef_bulunamadi_secimi_sifirlar_ve_tekrar_gondermez(
    authenticated_page, e2e_base_url: str,
) -> None:
    page, context, runtime_errors, _user = authenticated_page
    uye_id = _gercek_uye_ekle(page, context, e2e_base_url)

    page.select_option("#planTarget", uye_id)
    page.wait_for_timeout(300)
    assert context.request.delete(f"{e2e_base_url}/api/family/{uye_id}").status == 200

    plan_istekleri: list[dict] = []

    def plan_izle(route) -> None:
        plan_istekleri.append(json.loads(route.request.post_data or "{}"))
        route.continue_()

    page.route("**/api/weekly-plan", plan_izle)

    page.locator("#generatePlanBtn").click()
    bildirim = page.locator("#cm-target-reset-notice")
    bildirim.wait_for(state="visible", timeout=5000)
    assert "Seçili kişi bulunamadı, seçimin sıfırlandı" in bildirim.inner_text()

    page.wait_for_timeout(500)
    assert len(plan_istekleri) == 1
    assert plan_istekleri[0]["kimin_icin"] == uye_id
    assert page.evaluate("() => window.TargetStore.get()") == "kendim"
    for secici in SECICILER:
        assert page.locator(secici).input_value() == "kendim", secici
    assert runtime_errors == []
