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
    assert metin.count("Veri henüz yok") == 2  # potasyum + eklenmiş şeker: gizlenmez, 0 yazılmaz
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
    maddeler = sayfa.locator("#budgetWeek ul.sr-only li").all_text_contents()
    assert len(maddeler) == 7 and all("kayıt yok" in m for m in maddeler[3:]) and not any(re.search(r"(?<![\d.])0 kcal", m) for m in maddeler)
    assert json.dumps(sayfa.locator("#budgetWeek canvas").get_attribute("role")) == '"img"'
