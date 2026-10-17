"""Görev 28-3: /sifre-sifirla sayfası (E2E; ağ yanıtları sahte). Bağlantı parçası okunur ve adres çubuğundan silinir."""
from __future__ import annotations

import json


def _kur(page, durum: int, govde: dict, gonderilen: list[dict]) -> None:
    def api(route) -> None:
        gonderilen.append(json.loads(route.request.post_data or "{}"))
        route.fulfill(status=durum, content_type="application/json", body=json.dumps(govde))

    page.route("**/api/sifre-sifirla", api)


def test_baglanti_parcasi_alanlari_doldurur_ve_adres_cubugundan_silinir(browser_page, e2e_base_url: str) -> None:
    page, _ctx, hatalar = browser_page
    gonderilen: list[dict] = []
    _kur(page, 200, {"success": True}, gonderilen)
    page.goto(f"{e2e_base_url}/sifre-sifirla#e=ali%40ornek.com&k=ABCD-EFGH-JKMN", wait_until="domcontentloaded")
    assert page.input_value("#eposta") == "ali@ornek.com" and page.input_value("#kod") == "ABCD-EFGH-JKMN"
    assert page.evaluate("() => location.hash") == "" and "ABCD" not in page.url
    page.fill("#yeniSifre", "yeniSifre789")
    page.fill("#yeniSifre2", "yeniSifre789")
    page.click("#submitBtn")
    page.locator("#resetOk").get_by_text("Şifren belirlendi").wait_for()
    assert gonderilen == [{"eposta": "ali@ornek.com", "kod": "ABCD-EFGH-JKMN", "yeni_sifre": "yeniSifre789"}]
    assert page.input_value("#kod") == "" and page.input_value("#yeniSifre") == ""
    assert not hatalar


def test_gecersiz_kod_genel_hata_gosterir_sifreler_uyusmazsa_istek_gitmez(browser_page, e2e_base_url: str) -> None:
    page, _ctx, _h = browser_page
    gonderilen: list[dict] = []
    _kur(page, 400, {"detail": "Kod geçersiz ya da süresi dolmuş. Yeni bir kod için bizimle iletişime geç."}, gonderilen)
    page.goto(f"{e2e_base_url}/sifre-sifirla", wait_until="domcontentloaded")
    page.fill("#eposta", "ali@ornek.com")
    page.fill("#kod", "ABCD-EFGH-JKMN")
    page.fill("#yeniSifre", "yeniSifre789")
    page.fill("#yeniSifre2", "baskaSifre000")
    page.click("#submitBtn")
    page.locator("#resetError").get_by_text("Yeni şifreler aynı değil.").wait_for()
    assert gonderilen == []
    page.fill("#yeniSifre2", "yeniSifre789")
    page.click("#submitBtn")
    page.locator("#resetError").get_by_text("Kod geçersiz ya da süresi dolmuş").wait_for()
    assert len(gonderilen) == 1
