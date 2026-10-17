"""Görev 28-2: sohbet widget'ında 👍/👎 + 👎'da sabit neden (E2E; ağ yanıtları sahte, gerçek LLM yok)."""
from __future__ import annotations

import json

MESAJ_ID = "a1b2c3d4e5f60718293a4b5c6d7e8f90"


def _json(route, payload: dict) -> None:
    route.fulfill(status=200, content_type="application/json", body=json.dumps(payload))


def _hazirla(page, gonderilen: list[dict], e2e_base_url: str) -> None:
    profil = {"ana_kullanici": {"id": "main", "ad": "Test Kullanıcı", "hastaliklar": [], "alerjiler": [], "ilaclar": [], "hedef": "Sağlıklı Yaşam"},
              "aile_uyeleri": []}

    def api(route) -> None:
        url = route.request.url
        if "/api/chat/geri-bildirim" in url:
            gonderilen.append(json.loads(route.request.post_data or "{}"))
            _json(route, {"success": True})
        elif "/api/chat" in url:
            route.fulfill(
                status=200, content_type="text/event-stream",
                body=('event: tool\ndata: {"ad": "besin_karar", "durum": "tamamlandi"}\n\n'
                      'event: token\ndata: {"chunk":"Yanıt hazır."}\n\n'
                      f'event: mesaj_id\ndata: {{"mesaj_id": "{MESAJ_ID}"}}\n\nevent: done\ndata: {{}}\n\n'),
            )
        elif "/api/profile/me" in url:
            _json(route, {"success": True, "profil": profil, "profile_fingerprints": {"self": "f", "family": "f", "members": {}}})
        elif "/api/public/metinler" in url:
            _json(route, {"tibbi_feragat_kisa": "Test", "ornek_sorular": [], "yaygin_ilaclar": []})
        else:
            _json(route, {"success": True, "items": [], "loglar": []})

    page.route("**/api/**", api)
    page.add_init_script(
        "localStorage.setItem('cm_telefon', '05000000000');localStorage.setItem('cm_kullanici_adi', 'Test Kullanıcı');"
        "localStorage.setItem('cm_has_profile', 'true');localStorage.setItem('cm_onboarding_done', 'true');"
    )
    page.goto(f"{e2e_base_url}/dashboard", wait_until="domcontentloaded")
    page.wait_for_function("window.ChatWidget && window.currentProfile && window.currentProfile.ana_kullanici")
    page.locator("[data-cm-assistant-launcher]").click()
    page.fill("[data-cm-assistant-input]", "Bugün ne yiyebilirim?")
    page.locator("[data-cm-assistant-form]").evaluate("form => form.requestSubmit()")
    page.locator("[data-cm-assistant-body]").get_by_text("Yanıt hazır.", exact=True).wait_for()
    page.locator("[data-cm-geri-bildirim]").wait_for()


def test_begeni_tek_tikla_gonderilir(browser_page, e2e_base_url: str) -> None:
    page, _context, runtime_errors = browser_page
    gonderilen: list[dict] = []
    _hazirla(page, gonderilen, e2e_base_url)
    page.get_by_role("button", name="Evet, işe yaradı").click()
    page.locator("[data-cm-geri-bildirim]").get_by_text("Teşekkürler!").wait_for()
    assert gonderilen == [{"mesaj_id": MESAJ_ID, "konusma_id": gonderilen[0]["konusma_id"], "yol": "v1", "araclar": ["besin_karar"], "deger": 1, "neden": None}]
    assert not runtime_errors


def test_begenmeme_once_oy_sonra_sabit_neden_secimi(browser_page, e2e_base_url: str) -> None:
    page, _context, runtime_errors = browser_page
    gonderilen: list[dict] = []
    _hazirla(page, gonderilen, e2e_base_url)
    page.get_by_role("button", name="Hayır, işe yaramadı").click()
    page.get_by_role("button", name="Gereksiz uyarı").wait_for()
    assert page.locator("[data-cm-geri-bildirim] textarea, [data-cm-geri-bildirim] input").count() == 0  # serbest metin alanı YOK
    assert [b.inner_text() for b in page.locator("[data-cm-geri-bildirim] button").all()] == [
        "Yanlış bilgi", "Anlaşılmadı", "Gereksiz uyarı", "Eksik cevap", "Diğer"]
    page.get_by_role("button", name="Gereksiz uyarı").click()
    page.locator("[data-cm-geri-bildirim]").get_by_text("kaydedildi").wait_for()
    assert [(g["deger"], g["neden"]) for g in gonderilen] == [(-1, None), (-1, "gereksiz_uyari")]
    assert {g["mesaj_id"] for g in gonderilen} == {MESAJ_ID}
    assert not runtime_errors


def test_yeni_mesaj_eski_geri_bildirim_cubugunu_kaldirir(browser_page, e2e_base_url: str) -> None:
    page, _context, _errors = browser_page
    _hazirla(page, [], e2e_base_url)
    page.fill("[data-cm-assistant-input]", "Bir soru daha")
    page.locator("[data-cm-assistant-form]").evaluate("form => form.requestSubmit()")
    page.locator("[data-cm-geri-bildirim]").wait_for()
    assert page.locator("[data-cm-geri-bildirim]").count() == 1
