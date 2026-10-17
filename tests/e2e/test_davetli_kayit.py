"""Görev 28-3b: kapalı beta (BETA_DAVETLI_EPOSTALAR dolu) uçtan uca: e-postayla kayıt/giriş, davetsiz ret, admin kodlu şifre sıfırlama. Dış ağ yok."""
from __future__ import annotations

import subprocess
import sys
from urllib.parse import urlparse

import pytest

from conftest import REPO_ROOT

SIFRE = "E2ePass123"
YENI_SIFRE = "YeniSifre456"


@pytest.fixture()
def sayfa(browser, davetli_sunucu):
    base = davetli_sunucu["base_url"]
    context = browser.new_context(locale="tr-TR", viewport={"width": 1280, "height": 900})
    disari: list[str] = []

    def kapi(route) -> None:  # yalnız davetli sunucunun kendi kökeni; başka her şey kayda geçer ve reddedilir
        if urlparse(route.request.url).netloc == urlparse(base).netloc:
            route.continue_()
        else:
            disari.append(route.request.url)
            route.abort()

    context.route("**/*", kapi)
    page = context.new_page()
    hatalar: list[str] = []
    page.on("pageerror", lambda e: hatalar.append(str(e)))
    yield page, context, base, hatalar
    context.close()
    assert disari == [], f"beklenmeyen dış istek: {disari}"


def _kayit_formu(page, base: str, eposta: str, ad: str = "Davet Test", telefon: str | None = None) -> None:
    page.goto(f"{base}/kayit", wait_until="domcontentloaded")
    page.fill("#fullName", ad)
    page.fill("#email", eposta)
    if telefon:
        page.fill("#phoneNumber", telefon)
    page.fill("#password", SIFRE)
    page.select_option("#activityLevel", "orta")
    page.click("#nextBtn")
    page.fill("#conditions", "hipertansiyon")
    page.click("#nextBtn")
    for kutu in ("#aydinlatmaCheck", "#kosullarCheck", "#yasCheck"):
        page.check(kutu)
    page.click("#submitBtn")


def _api_kayit(context, base: str, eposta: str) -> None:
    r = context.request.post(f"{base}/api/register", data={"email": eposta, "kullanici_adi": "Davet Test", "sifre": SIFRE})
    assert r.ok, r.text()


def _sifirlama_baglantisi(davetli_sunucu, eposta: str) -> tuple[str, str]:
    """Gerçek betiği ayrı süreçte, sunucunun veritabanıyla çalıştırır; (kod, bağlantı) döner."""
    sonuc = subprocess.run(
        [sys.executable, "-m", "scripts.admin_sifre_sifirla", eposta, "--taban-url", davetli_sunucu["base_url"]],
        cwd=REPO_ROOT, env=davetli_sunucu["env"], capture_output=True, text=True, encoding="utf-8", timeout=120,
    )
    assert sonuc.returncode == 0, sonuc.stderr
    satirlar = dict(s.split(": ", 1) for s in sonuc.stdout.splitlines() if ": " in s)
    return satirlar["Kod (24 saat, tek kullanım)"], satirlar["Bağlantı"]


def test_a_davetli_eposta_ve_telefonsuz_arayuzden_kayit_panoya_ulasir(sayfa) -> None:
    page, _ctx, base, hatalar = sayfa
    _kayit_formu(page, base, "Davetli-A@Ornek.com")  # büyük harf: sunucu normalize eder; telefon boş (isteğe bağlı)
    page.locator("#cmRiza_saglik").wait_for()
    page.check("#cmRiza_saglik")
    page.click("#cmRizaKaydet")
    page.wait_for_url("**/dashboard", timeout=20_000)
    assert page.evaluate("localStorage.getItem('cm_telefon')") == "davetli-a@ornek.com"  # kanonik kimlik e-posta
    assert page.evaluate("localStorage.getItem('cm_has_profile')") == "true"
    assert not hatalar


def test_b_davetsiz_eposta_nazik_ret_metni_gorur(sayfa) -> None:
    page, _ctx, base, _h = sayfa
    _kayit_formu(page, base, "yabanci@ornek.com")
    page.locator("#wizardError").get_by_text("Beta şu an davetle; davet aldığın e-postayı kullan.").wait_for()
    assert "/dashboard" not in page.url
    assert "yabanci@ornek.com" not in page.locator("#wizardError").inner_text()  # liste/e-posta yankılanmaz


def test_c_eposta_ile_giris(sayfa) -> None:
    page, context, base, hatalar = sayfa
    _api_kayit(context, base, "davetli-c@ornek.com")
    context.clear_cookies()
    page.goto(f"{base}/giris", wait_until="domcontentloaded")
    page.fill("#loginId", "Davetli-C@Ornek.com")
    page.fill("#password", "yanlis-sifre")
    page.click("#submitBtn")
    page.locator("#loginError").wait_for(state="visible")
    page.fill("#password", SIFRE)
    page.click("#submitBtn")
    page.wait_for_url("**/dashboard", timeout=15_000)
    assert page.evaluate("localStorage.getItem('cm_telefon')") == "davetli-c@ornek.com"
    assert not hatalar


def test_d_admin_kodlu_sifirlama_sonra_yeni_sifreyle_giris(sayfa, davetli_sunucu) -> None:
    page, context, base, hatalar = sayfa
    eposta = "davetli-d@ornek.com"
    _api_kayit(context, base, eposta)
    kod, baglanti = _sifirlama_baglantisi(davetli_sunucu, eposta)
    context.clear_cookies()

    page.goto(baglanti, wait_until="domcontentloaded")  # bağlantı parçası alanları doldurur ve adres çubuğundan silinir
    assert page.input_value("#eposta") == eposta and page.input_value("#kod") == kod
    assert "#" not in page.url
    page.fill("#yeniSifre", YENI_SIFRE)
    page.fill("#yeniSifre2", YENI_SIFRE)
    page.click("#submitBtn")
    page.locator("#resetOk").get_by_text("Şifren belirlendi").wait_for()

    # kod tek kullanımlık: aynı kodla ikinci deneme genel hata verir
    page.goto(f"{base}/sifre-sifirla", wait_until="domcontentloaded")
    page.fill("#eposta", eposta)
    page.fill("#kod", kod)
    page.fill("#yeniSifre", "BaskaSifre789")
    page.fill("#yeniSifre2", "BaskaSifre789")
    page.click("#submitBtn")
    page.locator("#resetError").get_by_text("Kod geçersiz ya da süresi dolmuş").wait_for()

    assert context.request.post(f"{base}/api/login", data={"email": eposta, "sifre": SIFRE}).status == 401  # eski şifre kapandı
    page.goto(f"{base}/giris", wait_until="domcontentloaded")
    page.fill("#loginId", eposta)
    page.fill("#password", YENI_SIFRE)
    page.click("#submitBtn")
    page.wait_for_url("**/dashboard", timeout=15_000)
    assert not hatalar
