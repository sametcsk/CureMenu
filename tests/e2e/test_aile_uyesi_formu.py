from __future__ import annotations


def _uyeler(context, base_url: str) -> list[dict]:
    yanit = context.request.get(f"{base_url}/api/profile/me")
    assert yanit.ok, yanit.text()
    return yanit.json()["profil"]["aile_uyeleri"]


def test_aile_uyesi_yeni_alanlar_kaydedilir_ve_yenilemede_durur(authenticated_page, e2e_base_url: str) -> None:
    page, context, _errors, _user = authenticated_page
    page.wait_for_function("window.currentProfile && window.currentProfile.ana_kullanici")
    page.evaluate("window.ProfileManager.openAddMember()")
    page.wait_for_selector("#m_intoleranslar input[value=laktoz]")
    assert "Notlar bölümüne yazabilirsiniz" in page.locator("#m_intoleranslar").text_content()

    page.locator("#m_ad").fill("Ayse Test")
    page.locator("#m_yas").fill("8")
    page.locator("#m_boy").fill("128")
    page.locator("#m_kilo").fill("26")
    page.locator("#m_cinsiyet").select_option("kadın")
    page.locator("#m_intoleranslar input[value=laktoz]").check()
    page.locator("#m_takviyeler").fill("D vitamini")
    page.locator("#m_su").select_option("1_2l")
    page.locator("#m_ogun").select_option("3_ogun")
    page.locator("#m_hazirlama").select_option("hayir")
    # KVKK aile beyanı (Görev 21c): zorunlu, önceden işaretsiz; 18 yaş altında veli/vasi cümlesi vurgulanır.
    page.wait_for_selector("#m_aile_beyan_alani:not(.hidden)")
    page.wait_for_function("document.getElementById('m_aile_beyan_etiket').textContent.length > 20")
    assert not page.is_checked("#m_aile_beyan")
    assert page.locator("#m_aile_beyan_etiket strong").inner_text() == "18 yaşından küçükse velisi/vasisiyim"
    uyarilar: list[str] = []
    page.once("dialog", lambda dialog: (uyarilar.append(dialog.message), dialog.accept()))
    page.evaluate("window.ProfileManager.addMember()")
    assert uyarilar and "beyanını onaylamalısın" in uyarilar[0]
    assert page.evaluate("!document.getElementById('addModal').classList.contains('hidden')")
    page.check("#m_aile_beyan")
    page.evaluate("window.ProfileManager.addMember()")
    page.wait_for_function(
        "() => document.getElementById('addModal').classList.contains('hidden')", timeout=15_000
    )

    uye = _uyeler(context, e2e_base_url)[0]
    assert uye["intoleranslar"] == ["laktoz"]
    assert uye["takviyeler"] == ["D vitamini"]
    assert (uye["su_tuketimi"], uye["ogun_duzeni"], uye["yemek_hazirlama"]) == ("1_2l", "3_ogun", "hayir")

    page.reload(wait_until="domcontentloaded")
    page.wait_for_function("window.currentProfile && window.currentProfile.ana_kullanici")
    page.evaluate(f"window.ProfileManager.editMember('{uye['id']}')")
    page.wait_for_selector("#m_intoleranslar input[value=laktoz]")
    assert page.locator("#m_intoleranslar input[value=laktoz]").is_checked()
    assert not page.locator("#m_intoleranslar input[value=sulfit]").is_checked()
    assert page.locator("#m_takviyeler").input_value() == "D vitamini"
    assert page.locator("#m_su").input_value() == "1_2l"
    assert page.locator("#m_ogun").input_value() == "3_ogun"
    assert page.locator("#m_hazirlama").input_value() == "hayir"

    ana = context.request.get(f"{e2e_base_url}/api/profile/me").json()["profil"]["ana_kullanici"]
    assert not ana.get("intoleranslar")  # üyenin intoleransı ana profile karışmaz
