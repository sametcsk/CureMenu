"""Bütçe arayüzü DOM sözleşmesi (Görev 23b): sunucusuz, API yanıtı stub'lanır; yalnız tarayıcı gerekir.

Kurallar: bilinmiyor → "bilinmiyor" (0 değil); yaklaşık → "~"; KBH kartında halka yok ama sodyum var;
taslak notu API'deki durum alanından gelir (sabit metin değil).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

MODUL = Path(__file__).resolve().parents[2] / "frontend/modules/budget-ui.js"

_SAYFA = """<section id="budgetCard"><button id="budgetSnackOpen"></button><div id="budgetSummary"></div>
<div id="budgetSnack" class="hidden"></div><div id="budgetWeek"></div></section>
<div id="habitList"></div><div id="habitMesaj"></div><div id="habitForm"></div>"""


def _hedef(**ust) -> dict:
    sodyum = {"deger": 2300, "kaynak": "x", "kaynak_turu": "who", "taslak": False}
    sodyum.update(ust)
    return {"kcal": 2000, "kcal_belirlendi": True, "kcal_mesaj": None, "sodyum_mg_ust": sodyum,
            "potasyum_mg_ust": {"deger": None, "taslak": False}, "potasyum_mesaj": None, "tablo_durumu": "onayli"}


def _gun(hedef: dict, **tuketilen) -> dict:
    t = {"kalori": 500.0, "sodyum_mg": 0.0, "kalori_bilinmeyen_kalem": 0, "sodyum_bilinmeyen_kalem": 2,
         "alt_sinir": True, "yaklasik": True, "kalemler": []}
    t.update(tuketilen)
    return {"success": True, "hedef": hedef, "tuketilen": t, "kalan": {"kalori": 1500.0, "sodyum_mg": 2300.0},
            "asim": {"kalori": 0.0, "sodyum_mg": 0.0}, "cakisan_takip_kayitlari": []}


def _ciz(browser, yanitlar: dict) -> tuple:
    sayfa = browser.new_page()
    sayfa.set_content(_SAYFA)
    sayfa.evaluate(
        "(y) => { window.API = ''; window.safeFetchJson = async (url) => {"
        " const anahtar = Object.keys(y).find(k => url.includes(k));"
        " return { res: { ok: true, status: 200 }, data: y[anahtar] }; }; }",
        yanitlar,
    )
    sayfa.add_script_tag(path=str(MODUL))
    sayfa.evaluate("window.BudgetUI.init()")
    sayfa.wait_for_function("document.getElementById('budgetSummary').children.length > 0")
    return sayfa, sayfa.locator("#budgetSummary")


def test_bilinmeyen_ve_yaklasik_dogru_gosterilir(browser) -> None:
    sayfa, ozet = _ciz(browser, {"today": _gun(_hedef()), "week": {"veri_gunu": 0}, "habits": {"aliskanliklar": [
        {"habit_id": "h1", "ad": "kahve", "kalori": None, "sodyum_mg": None, "saat_dilimi": "sabah", "siklik": "her_gun"}]}})
    metin = ozet.text_content()
    assert "~500 kcal" in metin and "en az" in metin  # yaklaşık "~", bilinmeyen kalemli toplam alt sınır
    assert "2 kalemin sodyumu bilinmiyor" in metin
    assert metin.count("Veri henüz yok") == 3  # potasyum + fosfor + eklenmiş şeker: gizlenmez, 0 yazılmaz
    sayfa.wait_for_selector("#habitList [data-habit-id]")
    liste = sayfa.locator("#habitList").text_content()
    assert "bilinmiyor" in liste and not re.search(r"(?<![\d.])0 (kcal|mg)", liste)
    assert "aria-label" in sayfa.locator("#budgetSummary svg").evaluate("e => e.outerHTML")
    assert "kalan" in sayfa.locator("#budgetSummary svg").get_attribute("aria-label")


def test_kbh_halka_yok_sodyum_var_taslak_notu_apiden(browser) -> None:
    hedef = _hedef(taslak=True)
    hedef.update({"kcal": None, "kcal_belirlendi": False, "kcal_mesaj": "Kalori hedefi belirlenmedi — hekim/diyetisyen belirlemeli.",
                  "potasyum_mesaj": "Potasyum sınırı belirlenmedi", "tablo_durumu": "taslak_diyetisyen_onayi_bekliyor"})
    sayfa, ozet = _ciz(browser, {"today": _gun(hedef, alt_sinir=False, yaklasik=False, sodyum_bilinmeyen_kalem=0), "week": {"veri_gunu": 0},
                                 "habits": {"aliskanliklar": []}})
    assert sayfa.locator("#budgetSummary svg").count() == 0
    assert "hekim/diyetisyen" in sayfa.locator("[data-kalori-yok]").text_content()
    assert sayfa.locator("#budgetSummary [role=progressbar]").count() == 1
    assert "Sınırlar diyetisyen onayı bekliyor." in sayfa.locator("[data-taslak-notu]").text_content()
    assert "Taslak sınır" in ozet.text_content()


def test_taslak_degilse_not_gorunmez(browser) -> None:
    sayfa, _ozet = _ciz(browser, {"today": _gun(_hedef(), alt_sinir=False), "week": {"veri_gunu": 0}, "habits": {"aliskanliklar": []}})
    assert sayfa.locator("[data-taslak-notu]").count() == 0


def test_haftalik_veri_olmayan_gun_bos_sifir_degil(browser) -> None:
    hafta = {"veri_gunu": 3, "hedef_kalori": 2000, "kalori_asim_gunu": 0, "sodyum_asim_gunu": 0, "alt_sinir": False,
             "sinyal": {"tekrarlayan_asim": False}, "gunler": [
                 {"tarih": f"2026-10-0{i}", "veri_var": i < 4, "kalori": 1800.0 if i < 4 else 0.0, "asim_kalori": 0.0, "asim_sodyum_mg": 0.0}
                 for i in range(1, 8)]}
    sayfa, _ozet = _ciz(browser, {"today": _gun(_hedef()), "week": hafta, "habits": {"aliskanliklar": []}})
    sayfa.wait_for_selector("#budgetWeek ul.sr-only li")
    maddeler = sayfa.locator("#budgetWeek ul.sr-only:not([data-sodyum-liste]) li").all_text_contents()
    assert len(maddeler) == 7 and all("kayıt yok" in m for m in maddeler[3:]) and not any(re.search(r"(?<![\d.])0 kcal", m) for m in maddeler)
    # Sodyum serisi (Görev 23c): alanı olmayan/veri olmayan gün "bilinmiyor", asla 0 mg değil.
    sodyum = sayfa.locator("#budgetWeek ul[data-sodyum-liste] li").all_text_contents()
    assert len(sodyum) == 7 and all("bilinmiyor" in m for m in sodyum) and not any(re.search(r"(?<![\d.])0 mg", m) for m in sodyum)
    roller = sayfa.locator("#budgetWeek canvas").evaluate_all("cs => cs.map(c => c.getAttribute('role'))")
    assert json.dumps(roller) == '["img", "img"]'  # kalori + sodyum grafiği


def test_haftalik_sodyum_alt_sinir_ve_dilim_notu(browser) -> None:
    gunler = [{"tarih": "2026-10-01", "veri_var": True, "kalori": 2400.0, "asim_kalori": 400.0, "asim_sodyum_mg": 0.0,
               "sodyum_mg": 900.0, "sodyum_alt_sinir_mg": None, "sodyum_bilinmiyor": False, "sodyum_asim": "yok"},
              {"tarih": "2026-10-02", "veri_var": True, "kalori": 2400.0, "asim_kalori": 400.0, "asim_sodyum_mg": 0.0,
               "sodyum_mg": None, "sodyum_alt_sinir_mg": 2600.0, "sodyum_bilinmiyor": True, "sodyum_asim": "kesin"}]
    hafta = {"veri_gunu": 2, "hedef_kalori": 2000, "kalori_asim_gunu": 2, "sodyum_asim_gunu": 1, "alt_sinir": True,
             "sodyum_ust_mg": 2000.0, "gunler": gunler,
             "sinyal": {"tekrarlayan_asim": False, "dilim": {"kalori": {"asim_gunu": 2, "pay": {}, "yogun_dilim": "aksam"},
                                                             "sodyum": {"asim_gunu": 1, "pay": {}, "yogun_dilim": None}}}}
    sayfa, _ozet = _ciz(browser, {"today": _gun(_hedef()), "week": hafta, "habits": {"aliskanliklar": []}})
    sayfa.wait_for_selector("#budgetWeek ul[data-sodyum-liste] li")
    sodyum = sayfa.locator("#budgetWeek ul[data-sodyum-liste] li").all_text_contents()
    assert "900 mg" in sodyum[0] and "en az 2.600 mg — bazı malzemelerin tuzu bilinmiyor" in sodyum[1]
    assert sayfa.locator("[data-dilim-notu='kalori']").text_content().endswith("akşam diliminde.")
    assert sayfa.locator("[data-dilim-notu='sodyum']").count() == 0


def test_gunluk_sodyum_alt_sinir_kesin_ve_kaynak_adi(browser) -> None:
    gun = _gun(_hedef(deger=2000, kaynak_etiketi={"durum": "taslak", "hastaliklar": ["hypertension"],
                                                   "metin": "Hipertansiyon için taslak sınır"}), sodyum_mg=0.0, sodyum_bilinmeyen_kalem=1)
    gun["sodyum_asimi"] = {"durum": "kesin", "alt_sinir_mg": 2600.0, "ust_sinir_mg": 2000.0, "bilinmeyen_kalem": 1}
    sayfa, ozet = _ciz(browser, {"today": gun, "week": {"veri_gunu": 0}, "habits": {"aliskanliklar": []}})
    metin = ozet.text_content()
    assert "en az 2.600 mg — bazı malzemelerin tuzu bilinmiyor" in metin
    assert sayfa.locator("[data-sodyum-asim='kesin']").count() == 1
    assert sayfa.locator("[data-sinir-kaynagi]").text_content() == "Hipertansiyon için taslak sınır"


def test_potasyum_fosfor_tuketimi_gosterilir_alt_sinir_ve_yaklasik(browser) -> None:
    gun = _gun(_hedef(), alt_sinir=False)
    gun["potasyum"] = {"durum": "kismen", "tuketilen_mg": 800.0, "bilinmeyen_kalem": 1, "alt_sinir": True, "yaklasik": True}
    gun["fosfor"] = {"durum": "bilinen", "tuketilen_mg": 300.0, "yaklasik": False}
    sayfa, ozet = _ciz(browser, {"today": gun, "week": {"veri_gunu": 0}, "habits": {"aliskanliklar": []}})
    metin = ozet.text_content()
    assert "Potasyumen az ~800 mg (1 kalemin değeri bilinmiyor)" in metin
    assert "Fosfor300 mg" in metin and metin.count("Veri henüz yok") == 1  # yalnız eklenmiş şeker


def test_kbh_potasyum_tuketimi_varken_sinir_belirlenmedi_yazar(browser) -> None:
    hedef = _hedef()
    hedef["potasyum_mesaj"] = "Potasyum sınırı belirlenmedi"
    gun = _gun(hedef, alt_sinir=False)
    gun["potasyum"] = {"durum": "bilinen", "tuketilen_mg": 126.0, "yaklasik": False}
    sayfa, ozet = _ciz(browser, {"today": gun, "week": {"veri_gunu": 0}, "habits": {"aliskanliklar": []}})
    assert "126 mg. Sınır belirlenmedi — hekiminize danışın" in ozet.text_content()  # takip var, sınır yok


def test_arama_onerisi_yaklasik_cozulen_adi_gosterir_secilince_kaynakli_ve_kilitli(browser) -> None:
    oneri = {"ref": "m:11529:100:y", "tur": "malzeme", "ad": "domates", "sorgu_adi": "domates salçası", "cozulen_ad": "domates",
             "yaklasik": True, "alt_sinir": True, "uyari": "'domates salçası' → 'domates' olarak hesaplandı (yaklaşık).",
             "porsiyon": {"metin": "100 g", "gram": 100.0, "varsayilan": True}, "kalori": 18.0, "sodyum_mg": 5.0,
             "potasyum_mg": 237.0, "fosfor_mg": 24.0, "kaynak": "usda_sr_legacy_v1", "food_id": "11529"}
    sayfa, _ozet = _ciz(browser, {"foods/search": {"success": True, "sonuclar": [oneri], "eslenemeyen": None},
                                  "today": _gun(_hedef()), "week": {"veri_gunu": 0}, "habits": {"aliskanliklar": []}})
    sayfa.locator("#budgetSnackOpen").click()
    sayfa.locator("#snackAd").fill("domates salçası")
    sayfa.wait_for_selector("#snackOneri button")
    assert "domates salçası → domates olarak hesaplandı" in sayfa.locator("#snackOneri").text_content()  # sessiz değil
    sayfa.locator("#snackOneri button").click()
    assert sayfa.locator("#snackKalori").input_value() == "18" and sayfa.locator("#snackKalori").evaluate("e => e.readOnly")
    sec = sayfa.locator("#snackSecilen").text_content()
    assert "Kaynak: USDA (11529)" in sec and "~237 mg" in sec and "yaklaşık" in sec
    sayfa.locator("#snackAd").fill("başka")  # ad değişince seçim düşer, serbest giriş döner
    assert not sayfa.locator("#snackKalori").evaluate("e => e.readOnly") and sayfa.locator("#snackSecilen").text_content() == ""


def test_eslenemeyen_yemekte_deger_uydurulmaz_neden_gosterilir(browser) -> None:
    sayfa, _ozet = _ciz(browser, {"foods/search": {"success": True, "sonuclar": [], "eslenemeyen": {"ad": "simit", "neden": "USDA'da açık karşılığı yok"}},
                                  "today": _gun(_hedef()), "week": {"veri_gunu": 0}, "habits": {"aliskanliklar": []}})
    sayfa.locator("#budgetSnackOpen").click()
    sayfa.locator("#snackAd").fill("simit")
    sayfa.wait_for_selector("#snackOneri li")
    assert "kaynaklı veri yok" in sayfa.locator("#snackOneri").text_content() and sayfa.locator("#snackOneri button").count() == 0


def test_taslak_yemekte_sayi_yok_onay_bekliyor_bilgisi_gorunur(browser) -> None:
    sayfa, _ozet = _ciz(browser, {"foods/search": {"success": True, "sonuclar": [], "eslenemeyen": None, "engellenen": None,
                                                  "taslak": {"ad": "Simit", "mesaj": "Bu yemek için değerler diyetisyen onayı bekliyor; onaylanana kadar sayı gösterilmez."}},
                                  "today": _gun(_hedef()), "week": {"veri_gunu": 0}, "habits": {"aliskanliklar": []}})
    sayfa.locator("#budgetSnackOpen").click()
    sayfa.locator("#snackAd").fill("simit")
    sayfa.wait_for_selector("[data-taslak-yemek]")
    assert "onayı bekliyor" in sayfa.locator("[data-taslak-yemek]").text_content()
    assert sayfa.locator("#snackOneri button").count() == 0  # seçilebilir sonuç yok: sayı gösterilmedi


def test_engellenen_yemekte_neden_gorunur_deger_yok(browser) -> None:
    sayfa, _ozet = _ciz(browser, {"foods/search": {"success": True, "sonuclar": [], "eslenemeyen": None, "taslak": None,
                                                  "engellenen": {"ad": "Menemen", "neden": "Bu yemek profilindeki bir kısıt nedeniyle gösterilmiyor."}},
                                  "today": _gun(_hedef()), "week": {"veri_gunu": 0}, "habits": {"aliskanliklar": []}})
    sayfa.locator("#budgetSnackOpen").click()
    sayfa.locator("#snackAd").fill("menemen")
    sayfa.wait_for_selector("[data-engellenen-yemek]")
    assert "kısıt" in sayfa.locator("[data-engellenen-yemek]").text_content() and sayfa.locator("#snackOneri button").count() == 0
