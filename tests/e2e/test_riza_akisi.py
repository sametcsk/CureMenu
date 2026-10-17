"""KVKK rıza akışı (Görev 21c) — gerçek sunucu, gerçek tarayıcı.

Yeni kayıt -> rıza ekranı -> yalnız sağlık -> CureBot "yurt dışı rızası gerekli", deterministik uçlar çalışır
-> Ayarlar'dan yurt dışı ver -> CureBot kapısı açılır -> geri al -> yine kapalı.
"""
from __future__ import annotations

from conftest import next_phone

GEREKLI_METIN = "yurt dışına aktarım rızanız gerekli"


def _sohbet_gonder(page, mesaj: str) -> int:
    """CureBot'a mesaj yollar, /api/chat yanıtının durum kodunu döndürür."""
    # Önceki istek akışı bitene kadar widget girdiyi kilitler (setBusy); durum bazlı bekle.
    page.wait_for_selector("[data-cm-assistant-send]:not([aria-busy='true']):not([disabled])", timeout=120_000)
    with page.expect_response(lambda r: r.url.endswith("/api/chat") and r.request.method == "POST") as bilgi:
        page.fill("[data-cm-assistant-input]", mesaj)
        page.locator("[data-cm-assistant-form]").evaluate("form => form.requestSubmit()")
    return bilgi.value.status


def _sohbet_istegi_gitti(page, mesaj: str) -> None:
    """Kapı açıkken: widget isteği gerçekten yollar. Yanıtı (LLM gecikmesi) beklemez, akışı durdurur."""
    page.wait_for_selector("[data-cm-assistant-send]:not([aria-busy='true']):not([disabled])", timeout=120_000)
    with page.expect_request(lambda r: r.url.endswith("/api/chat") and r.method == "POST"):
        page.fill("[data-cm-assistant-input]", mesaj)
        page.locator("[data-cm-assistant-form]").evaluate("form => form.requestSubmit()")
    page.evaluate("window.ChatWidget.stopGeneration()")


def _kapi_durumu(context, base_url: str) -> int:
    """/api/chat ile aynı `yurtdisi_rizasi_sart` kapısına sahip, LLM'siz uç: 403 = kapalı, 422 = kapı geçildi."""
    return context.request.post(f"{base_url}/api/shopping-list", data={}).status


def _rıza_penceresini_kapat(page) -> None:
    page.get_by_role("button", name="Şimdi değil").click()
    page.locator("dialog").wait_for(state="detached")


def test_riza_akisi_kayittan_geri_almaya(browser_page, e2e_base_url: str) -> None:
    page, context, runtime_errors = browser_page
    phone = next_phone()

    # 1) Kayıt: üç zorunlu kutu önceden işaretsiz; sağlık rızası ayrı ekranda, profilden ÖNCE.
    page.goto(f"{e2e_base_url}/kayit", wait_until="domcontentloaded")
    page.fill("#fullName", "Riza Test")
    page.fill("#email", f"{phone}@ornek.com")
    page.fill("#phoneNumber", phone)
    page.fill("#password", "E2ePass123")
    page.select_option("#activityLevel", "orta")
    page.click("#nextBtn")
    page.fill("#conditions", "hipertansiyon")
    page.click("#nextBtn")
    for kutu in ("#aydinlatmaCheck", "#kosullarCheck", "#yasCheck"):
        assert not page.is_checked(kutu)
        page.check(kutu)
    page.click("#submitBtn")
    page.locator("#cmRiza_saglik").wait_for()
    assert not page.is_checked("#cmRiza_saglik") and not page.is_checked("#cmRiza_yurtdisi")
    page.locator("#cmRiza_saglik").locator("xpath=ancestor::div[contains(@class,'border')][1]").get_by_text("metnin tamamını oku").first.click()
    page.get_by_text("Sürüm: riza-saglik-v1").wait_for()
    # Yalnız sağlık işaretlenir; yurt dışı kapalıysa bilgi metni görünür.
    assert page.get_by_text("CureBot, plan üretimi, fotoğraf ve tahlil okuma kapalı olacak.").is_visible()
    page.check("#cmRiza_saglik")
    page.click("#cmRizaKaydet")
    page.wait_for_url("**/dashboard", timeout=15_000)
    page.wait_for_function("window.currentProfile && window.currentProfile.ana_kullanici")

    durum = context.request.get(f"{e2e_base_url}/api/consent").json()
    assert durum["eksik_zorunlu"] == [] and durum["yurtdisi_gecerli"] is False

    # 2) Deterministik uçlar yurt dışı rızası olmadan çalışır; CureBot kapalı.
    assert context.request.get(f"{e2e_base_url}/api/profile/me").ok
    assert context.request.get(f"{e2e_base_url}/api/budget/today").ok  # Görev 29: macros/summary 410 oldu; bütçe kartı sağlık rıza kapısı probu
    page.wait_for_function("window.ChatWidget")
    page.locator("[data-cm-assistant-launcher]").click()
    assert _sohbet_gonder(page, "Bugün ne yiyebilirim?") == 403
    page.locator("[data-cm-assistant-body]").get_by_text(GEREKLI_METIN, exact=False).first.wait_for()
    page.get_by_role("button", name="Şimdi değil").click()  # 403 yakalanınca açılan rıza penceresi
    page.locator("dialog").wait_for(state="detached")

    # 3) Ayarlar -> Gizlilik: yurt dışı rızasını ver.
    page.evaluate("switchTab('profile')")
    page.locator("[data-consent-status='yurtdisi']").get_by_text("Verilmedi").wait_for()
    page.click("#consent-ver-yurtdisi")
    assert not page.is_checked("#cmRiza_yurtdisi")
    page.check("#cmRiza_yurtdisi")
    page.click("#cmRizaKaydet")
    page.locator("[data-consent-status='yurtdisi']").get_by_text("Verildi · ").wait_for()
    assert "riza-yurtdisi-v1" in page.locator("[data-consent-status='yurtdisi']").inner_text()

    # 4) CureBot kapısı açık.
    assert _kapi_durumu(context, e2e_base_url) != 403
    _sohbet_istegi_gitti(page, "Bugün ne yiyebilirim?")

    # 5) Geri al: onay penceresi neyin kapanacağını söyler.
    page.click("#consent-geri-al-yurtdisi")
    page.get_by_text("CureBot, plan üretimi, fotoğraf ve tahlil okuma kapanır").wait_for()
    page.get_by_role("button", name="Rızamı geri al").click()
    page.locator("[data-consent-status='yurtdisi']").get_by_text("Geri alındı").wait_for()
    assert _sohbet_gonder(page, "Bir daha deneyeyim") == 403
    assert context.request.get(f"{e2e_base_url}/api/consent").json()["yurtdisi_gecerli"] is False

    # 6) Sağlık rızasını geri almak veri silme teklifini açar.
    page.get_by_role("button", name="Şimdi değil").click()
    page.locator("dialog").wait_for(state="detached")
    page.click("#consent-geri-al-saglik")
    page.get_by_text("kişiselleştirilmiş tüm özellikler kapanır").wait_for()
    page.get_by_role("button", name="Rızamı geri al").click()
    page.get_by_text("Verilerinizi silmek ister misiniz?").wait_for()
    assert not runtime_errors


def test_mevcut_hesap_rizasiz_girince_rıza_ekrani_acilir(browser_page, e2e_base_url: str) -> None:
    page, context, runtime_errors = browser_page
    phone = next_phone()
    kayit = context.request.post(
        f"{e2e_base_url}/api/register",
        data={"telefon": phone, "kullanici_adi": "Eski Hesap", "sifre": "E2ePass123"},
    )
    assert kayit.ok, kayit.text()  # rıza satırı YOK: kayıtta rıza alınmayan eski hesap
    page.goto(f"{e2e_base_url}/giris", wait_until="domcontentloaded")
    page.fill("#loginId", phone)
    page.fill("#password", "E2ePass123")
    page.click("button[type=submit]")
    page.wait_for_url("**/dashboard", timeout=15_000)
    for tur in ("aydinlatma_okundu", "kullanim_kosullari", "saglik"):
        assert not page.is_checked(f"#cmRiza_{tur}")
    assert page.locator("#cmRizaKaydet").is_disabled()
    # Kapatılamaz: Esc ile de kapanmaz.
    page.keyboard.press("Escape")
    assert page.locator("dialog[open]").count() == 1
    for tur in ("aydinlatma_okundu", "kullanim_kosullari", "saglik"):
        page.check(f"#cmRiza_{tur}")
    page.click("#cmRizaKaydet")
    page.locator("dialog").wait_for(state="detached")
    assert context.request.get(f"{e2e_base_url}/api/consent").json()["eksik_zorunlu"] == []
    assert not runtime_errors
