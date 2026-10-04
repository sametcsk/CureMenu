from __future__ import annotations

GUVEN = "Girdiğiniz bilgiler, beslenme önerilerinin size özel sunulabilmesi içindir."


def _profil(context, base_url: str) -> dict:
    yanit = context.request.get(f"{base_url}/api/profile/me")
    assert yanit.ok, yanit.text()
    return yanit.json()["profil"]["ana_kullanici"]


def test_profil_formu_yeni_alanlar_kaydedilir_ve_yenilemede_durur(authenticated_page, e2e_base_url: str) -> None:
    page, context, _errors, _user = authenticated_page
    page.wait_for_function("window.currentProfile && window.currentProfile.ana_kullanici")
    page.evaluate("window.ProfileManager.openProfileEditor()")
    page.wait_for_selector("#ob_intoleranslar input[value=laktoz]")

    assert page.locator("#ob_guven").text_content() == GUVEN
    assert "Notlar bölümüne yazabilirsiniz" in page.locator("#ob_intoleranslar").text_content()
    page.locator("#ob_intoleranslar input[value=laktoz]").check()
    page.locator("#ob_takviyeler").fill("balık yağı, K vitamini")
    page.locator("#ob_su").select_option("1_2l")
    page.locator("#ob_ogun").select_option("degisken")
    page.locator("#ob_hazirlama").select_option("kismen")
    page.locator("#ob_notlar").fill("Sabahları aceleci")
    page.evaluate("window.ProfileManager.completeOnboarding()")
    page.wait_for_function(
        "() => document.getElementById('onboardingModal').classList.contains('hidden')", timeout=15_000
    )

    kayitli = _profil(context, e2e_base_url)
    assert kayitli["intoleranslar"] == ["laktoz"]
    assert kayitli["takviyeler"] == ["balık yağı", "K vitamini"]
    assert (kayitli["su_tuketimi"], kayitli["ogun_duzeni"], kayitli["yemek_hazirlama"]) == ("1_2l", "degisken", "kismen")
    assert kayitli["alerjiler"] == ["fistik"]  # alerji alanı intolerans alanından ayrı kalır

    page.reload(wait_until="domcontentloaded")
    page.wait_for_function("window.currentProfile && window.currentProfile.ana_kullanici")
    page.evaluate("window.ProfileManager.openProfileEditor()")
    page.wait_for_selector("#ob_intoleranslar input[value=laktoz]")
    assert page.locator("#ob_intoleranslar input[value=laktoz]").is_checked()
    assert not page.locator("#ob_intoleranslar input[value=sulfit]").is_checked()
    assert page.locator("#ob_takviyeler").input_value() == "balık yağı, K vitamini"
    assert page.locator("#ob_su").input_value() == "1_2l"
    assert page.locator("#ob_ogun").input_value() == "degisken"
    assert page.locator("#ob_hazirlama").input_value() == "kismen"
    assert page.locator("#ob_notlar").input_value() == "Sabahları aceleci"


def test_kayitli_asiri_aktif_formdan_degismez(authenticated_page, e2e_base_url: str) -> None:
    page, context, _errors, user = authenticated_page
    ilk = context.request.post(
        f"{e2e_base_url}/api/profile/save",
        data={
            "kullanici_adi": user["name"], "ad": user["name"], "yas": 35, "cinsiyet": "erkek", "boy": 178,
            "kilo": 78, "hedef": "Sağlıklı Yaşam", "aktivite_duzeyi": "asiri_aktif", "kalori_hedefi": "koru",
            "alerjiler": ["fistik"], "ilaclar": ["warfarin"],
        },
    )
    assert ilk.ok, ilk.text()

    def _hedef() -> dict:
        yanit = context.request.get(f"{e2e_base_url}/api/profile/goals")
        assert yanit.ok, yanit.text()
        return yanit.json()["hedefler"][0]

    onceki = _hedef()
    assert onceki["aktivite_duzeyi"] == "asiri_aktif" and onceki["hesaplanabilir"]

    page.reload(wait_until="domcontentloaded")
    page.wait_for_function("window.currentProfile && window.currentProfile.ana_kullanici")
    page.evaluate("window.ProfileManager.openProfileEditor()")
    page.wait_for_selector("#ob_aktivite")
    assert page.locator("#ob_aktivite").input_value() == "asiri_aktif"
    page.locator("#ob_su").select_option("2_3l")  # başka bir alan değişir
    page.evaluate("window.ProfileManager.completeOnboarding()")
    page.wait_for_function(
        "() => document.getElementById('onboardingModal').classList.contains('hidden')", timeout=15_000
    )

    sonra = _hedef()
    assert _profil(context, e2e_base_url)["aktivite_duzeyi"] == "asiri_aktif"
    assert sonra["aktivite_duzeyi"] == "asiri_aktif"
    assert sonra["hedef_kcal"] == onceki["hedef_kcal"] and sonra["tdee_kcal"] == onceki["tdee_kcal"]
