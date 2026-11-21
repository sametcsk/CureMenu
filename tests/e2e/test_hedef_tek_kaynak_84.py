"""Görev 84 A1-5: hedef (kimin için) tek kaynak.

Kök neden: chat-widget `activeTarget` yalnız bellekte; dashboard seçicileri seçici başına ayrı localStorage anahtarı
kullanıyor; `profile-family-manager.js` DOM'da olmayan `#chatTarget`'a bakıyordu. Sonuç: dashboard'da kişi seçince
CureBot `kendim` ile açılıyor, CureBot'ta kişi değişince dashboard güncellenmiyor, yenilemede seçim CureBot'a taşınmıyor.

İstemci hedefi güvenlik kararı DEĞİL: sunucu `kimin_icin`'i her istekte kendisi çözer (son test).
"""
from __future__ import annotations

import json

ECE = {"id": "member-ece", "ad": "Ece", "hastaliklar": [], "alerjiler": [], "ilaclar": [], "hedef": "Sağlıklı Yaşam"}
SECICILER = ["#planTarget", "#menuTarget", "#fridgeTarget", "#tahlilTarget"]


def _uye_ekle(page, context, base_url: str) -> str:
    """Hesaba gerçek bir aile üyesi ekler (Görev 84 A2: sunucu sahip olunmayan kimliğe 404 döner)."""
    riza = context.request.get(f"{base_url}/api/consent").json()
    surum = riza["guncel_surumler"]["aile_beyan"]
    ekle = context.request.post(
        f"{base_url}/api/family/add",
        data={
            "ad": "Ece",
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
    page.evaluate("switchTab('plan')")  # #planTarget plan sekmesinde
    return uye_id


def _sohbet_taklidi(page, cozulen: str | None = None) -> list[dict]:
    istekler: list[dict] = []

    def akis(route) -> None:
        istekler.append(json.loads(route.request.post_data or "{}"))
        basliklar = {"X-CureMenu-Resolved-Target": cozulen} if cozulen else {}
        route.fulfill(
            status=200,
            content_type="text/event-stream",
            headers=basliklar,
            body='event: token\ndata: {"chunk":"tamam."}\n\nevent: done\ndata: {}\n\n',
        )

    page.route("**/api/chat", akis)
    return istekler


def _gonder(page, metin: str) -> None:
    page.fill("[data-cm-assistant-input]", metin)
    page.locator("[data-cm-assistant-form]").evaluate("form => form.requestSubmit()")
    page.locator("[data-cm-assistant-body]").get_by_text("tamam.").last.wait_for()


def test_dashboard_secimi_curebotu_ayni_kisiyle_acar(authenticated_page, e2e_base_url: str) -> None:
    page, context, runtime_errors, _user = authenticated_page
    uye_id = _uye_ekle(page, context, e2e_base_url)
    istekler = _sohbet_taklidi(page)

    page.select_option("#planTarget", uye_id)

    # Gönderimden ÖNCE: başlık çipi ve diğer seçiciler aynı kişiyi göstermeli.
    assert page.locator("[data-cm-header-context]").inner_text() == "Ece için"
    for secici in SECICILER:
        assert page.locator(secici).input_value() == uye_id, secici

    page.locator("[data-cm-assistant-launcher]").click()
    _gonder(page, "Akşam ne yesem?")
    assert istekler[-1]["kimin_icin"] == uye_id
    assert runtime_errors == []


def test_curebot_kisi_degisimi_dashboardu_gunceller(authenticated_page, e2e_base_url: str) -> None:
    page, context, runtime_errors, _user = authenticated_page
    uye_id = _uye_ekle(page, context, e2e_base_url)
    _sohbet_taklidi(page, cozulen=uye_id)

    page.locator("[data-cm-assistant-launcher]").click()
    _gonder(page, "Ece için ne önerirsin?")
    for secici in SECICILER:
        assert page.locator(secici).input_value() == uye_id, secici
    assert page.locator("[data-cm-header-context]").inner_text() == "Ece için"
    assert runtime_errors == []


def test_secim_sayfa_yenilenince_korunur(authenticated_page, e2e_base_url: str) -> None:
    page, context, runtime_errors, _user = authenticated_page
    uye_id = _uye_ekle(page, context, e2e_base_url)
    page.select_option("#planTarget", uye_id)

    page.reload()
    page.wait_for_function("window.currentProfile && window.currentProfile.aile_uyeleri.length >= 1")
    page.wait_for_function("window.ChatWidget && document.querySelector('[data-cm-header-context]')")
    istekler = _sohbet_taklidi(page)

    for secici in SECICILER:
        assert page.locator(secici).input_value() == uye_id, secici
    assert page.locator("[data-cm-header-context]").inner_text() == "Ece için"
    page.evaluate("switchTab('plan')")
    page.locator("[data-cm-assistant-launcher]").click()
    _gonder(page, "Merhaba")
    assert istekler[-1]["kimin_icin"] == uye_id
    assert runtime_errors == []


def test_gecersiz_saklanan_hedef_kendime_duser_sunucu_yine_cozer(authenticated_page, e2e_base_url: str) -> None:
    """İstemci hedefi güvenlik kararı değil: bayat/sahte kimlik seçiciye girmez, `kendim`e düşer. Sunucu tarafı
    (başkasının/geçersiz kimlik) ayrıca sunucuda çözülür; burada istemcinin onu doğrulama sanmadığı sınanır."""
    page, context, runtime_errors, _user = authenticated_page
    _uye_ekle(page, context, e2e_base_url)
    page.evaluate(
        "() => { const k = Object.keys(localStorage).find(x => x.startsWith('cm_target_') && x.endsWith('_aktif'));"
        " localStorage.setItem(k || ('cm_target_' + window.AuthManager.getUser().telefon + '_aktif'), 'member-baskasi'); }"
    )
    page.reload()
    page.wait_for_function("window.currentProfile && window.currentProfile.ana_kullanici")
    for secici in SECICILER:
        assert page.locator(secici).input_value() == "kendim", secici
    assert page.locator("[data-cm-header-context]").inner_text() != "Seçili kişi için"
    assert runtime_errors == []
