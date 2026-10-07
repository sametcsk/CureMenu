"""Günlük bütçe ekranları (Görev 23b) — gerçek tarayıcı, dış ağ yok, sabit bekleme yok.

Sunucunun DB'sine plan + doğrulanmış tarifler tohumlanır (conftest `CUREMENU_E2E_DB`); LLM çağrılmaz.
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import date, datetime

import pytest

from src.db.core import kimlik_cozumle

HAFTA = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
GUN = date.today().weekday()
_OGUNLER = {"breakfast": "Menemen", "lunch": "Tavuk Pilav", "dinner": "Fırın Tavuk"}
_TARIFLER = [
    ("r_kahvalti", "Menemen", "kahvaltı", ["yumurta", "domates"], 500.0, None),
    ("r_ogle", "Tavuk Pilav", "ana yemek", ["tavuk", "pirinç"], 700.0, 600.0),
    ("r_aksam", "Fırın Tavuk", "ana yemek", ["tavuk", "patates"], 600.0, 800.0),
]


_TEMIZLENECEK = ("meal_status", "budget_items", "budget_suggestions", "budget_portions", "budget_habits", "budget_overrides",
                 "daily_macros", "saved_artifacts")


@pytest.fixture(scope="module")
def butce_hesabi(e2e_base_url: str) -> dict:
    """Modül başına TEK hesap: kayıt ucu 8/dakika sınırlı; her teste yeni hesap açmak diğer testleri 429'a düşürür."""
    import httpx
    from conftest import next_phone

    telefon, sifre, ad = next_phone(), "E2ePass123", "Butce Kullanici"
    with httpx.Client(base_url=e2e_base_url) as c:
        r = c.post("/api/register", json={"telefon": telefon, "kullanici_adi": ad, "sifre": sifre})
        assert r.status_code == 200, r.text
        surumler = c.get("/api/consent").json()["guncel_surumler"]
        for tur in ("aydinlatma_okundu", "kullanim_kosullari", "saglik", "yurtdisi"):
            assert c.post("/api/consent", json={"consent_type": tur, "version": surumler[tur], "granted": True, "source": "kayit"}).is_success
        assert c.post("/api/profile/save", json={"kullanici_adi": ad, "ad": ad, "yas": 30, "cinsiyet": "kadın", "boy": 165,
                                                 "kilo": 60, "aktivite_duzeyi": "orta", "hastaliklar": [], "alerjiler": [], "ilaclar": []}).is_success
    return {"phone": telefon, "password": sifre, "name": ad}


@pytest.fixture()
def butce_sayfasi(browser_page, e2e_base_url: str, butce_hesabi: dict):
    page, context, errors = browser_page
    giris = context.request.post(f"{e2e_base_url}/api/login", data={"telefon": butce_hesabi["phone"], "sifre": butce_hesabi["password"]})
    assert giris.ok, giris.text()
    db_yolu = os.environ.get("CUREMENU_E2E_DB")
    if not db_yolu:
        pytest.skip("E2E DB yolu yok (harici sunucu)")
    conn = sqlite3.connect(db_yolu)
    try:  # önceki testin durumu bu teste sızmasın
        account_id = kimlik_cozumle(conn, butce_hesabi["phone"])
        for tablo in _TEMIZLENECEK:
            conn.execute(f"DELETE FROM {tablo} WHERE account_id = ?", (account_id,))
        conn.commit()
    finally:
        conn.close()
    page.add_init_script(
        "const v = %s; for (const [k, x] of Object.entries(v)) localStorage.setItem(k, x);" % json.dumps({
            "cm_telefon": butce_hesabi["phone"], "cm_kullanici_adi": butce_hesabi["name"],
            "cm_has_profile": "true", "cm_onboarding_done": "true"})
    )
    page.goto(f"{e2e_base_url}/dashboard", wait_until="domcontentloaded")
    page.wait_for_function("window.currentProfile && window.currentProfile.ana_kullanici")
    return page, context, errors, butce_hesabi


def _hazirla(page, context, base_url: str, user: dict, *, hastaliklar=(), ilaclar=(), plan: bool = True) -> None:
    """Profili kaloriyi hesaplatacak biçimde yeniden kaydeder; plan + tarifleri sunucu DB'sine yazar."""
    db_yolu = os.environ.get("CUREMENU_E2E_DB")
    if not db_yolu:
        pytest.skip("E2E DB yolu yok (harici sunucu)")
    kayit = context.request.post(f"{base_url}/api/profile/save", data={
        "kullanici_adi": user["name"], "ad": user["name"], "yas": 30, "cinsiyet": "kadın", "boy": 165, "kilo": 60,
        "aktivite_duzeyi": "orta", "hastaliklar": list(hastaliklar), "alerjiler": [], "ilaclar": list(ilaclar),
    })
    assert kayit.ok, kayit.text()
    if not plan:
        return
    gunler = [{"day": g, **_OGUNLER, "meal_details": {k: {"name": v, "ingredients": ["x"]} for k, v in _OGUNLER.items()}} for g in HAFTA]
    conn = sqlite3.connect(db_yolu)
    try:
        account_id = kimlik_cozumle(conn, user["phone"])
        conn.execute(
            "INSERT OR REPLACE INTO saved_artifacts (account_id, target_key, artifact_type, ref_id, data_json, updated_at) "
            "VALUES (?, 'kendim', 'weekly_plan', NULL, ?, ?)",
            (account_id, json.dumps({"plan": {"days": gunler, "summary": "test"}}, ensure_ascii=False), datetime.now().isoformat()),
        )
        for rid, ad, kat, malz, kal, sod in _TARIFLER:
            conn.execute(
                "INSERT OR IGNORE INTO verified_recipes (recipe_id, ad, kategori, malzemeler_json, hazirlanis, porsiyon, kalori, "
                "protein_g, karbonhidrat_g, yag_g, sodyum_mg, icerik_kaynagi, created_at) "
                "VALUES (?, ?, ?, ?, 'Adım 1.', '1 porsiyon', ?, 10, 20, 5, ?, 'uzman', ?)",
                (rid, ad, kat, json.dumps(malz, ensure_ascii=False), kal, sod, datetime.now().isoformat()),
            )
        conn.commit()
    finally:
        conn.close()


def _goruntu(page, ad: str) -> None:
    """Rapor için ekran görüntüsü (.tmp/reports/gorev23b/); alınamazsa test etkilenmez."""
    try:
        klasor = os.path.join(os.path.dirname(__file__), "..", "..", ".tmp", "reports", "gorev23b")
        os.makedirs(klasor, exist_ok=True)
        page.locator("#budgetCard").screenshot(path=os.path.join(klasor, ad))
    except Exception:  # noqa: BLE001
        pass


def _yedim(context, base_url: str, ogun: str):
    return context.request.put(f"{base_url}/api/weekly-plan/meal-status", data={"gun": GUN, "ogun": ogun, "durum": "yedim"})


def _bugun(context, base_url: str) -> dict:
    return context.request.get(f"{base_url}/api/budget/today").json()


def _ekrani_ac(page) -> None:
    page.reload(wait_until="domcontentloaded")
    page.wait_for_function("window.BudgetUI && document.querySelector('#budgetSummary p, #budgetSummary div')")


def _snack_onizle(page, ad: str, kalori: float, sodyum: float) -> None:
    page.locator("#budgetSnackOpen").click()
    page.locator("#snackAd").fill(ad)
    page.locator("#snackKalori").fill(str(int(kalori)))
    page.locator("#snackSodyum").fill(str(sodyum))
    page.get_by_role("button", name="Etkisini göster").click()
    page.wait_for_selector("[data-oneri-tur]")


def _porsiyon_senaryosu(butce_sayfasi, e2e_base_url: str):
    page, context, _errors, user = butce_sayfasi
    _hazirla(page, context, e2e_base_url, user)
    assert _yedim(context, e2e_base_url, "breakfast").ok and _yedim(context, e2e_base_url, "lunch").ok
    k = _bugun(context, e2e_base_url)["hedef"]["kcal"]
    _ekrani_ac(page)
    return page, context, int(k - 1800 + 100)


def test_a_atistirmalik_porsiyon_onerisi_uygula_ozet_degisir(butce_sayfasi, e2e_base_url: str) -> None:
    page, context, snack_kcal = _porsiyon_senaryosu(butce_sayfasi, e2e_base_url)
    once = page.locator("#budgetSummary").text_content()

    _snack_onizle(page, "Kek", snack_kcal, 50)
    assert page.locator("[data-oneri-tur]").get_attribute("data-oneri-tur") == "porsiyon_kucult"
    assert "porsiyonunun %" in page.locator("[data-oneri-tur]").text_content()
    assert "Kek (kullanıcı beyanı)" in page.locator("#snackSonuc").text_content()
    _goruntu(page, "atistirmalik_onizleme.png")
    page.get_by_role("button", name="Uygula").click()
    page.wait_for_selector("#budgetSnack.hidden", state="attached")
    page.wait_for_function("(onceki) => document.getElementById('budgetSummary').textContent !== onceki", arg=once)

    _goruntu(page, "ozet_uygula_sonrasi.png")
    d = _bugun(context, e2e_base_url)
    assert d["tuketilen"]["kalori"] == pytest.approx(1200 + snack_kcal)


def test_b_simdilik_degil_plani_degistirmez(butce_sayfasi, e2e_base_url: str) -> None:
    page, context, snack_kcal = _porsiyon_senaryosu(butce_sayfasi, e2e_base_url)
    once = _bugun(context, e2e_base_url)

    _snack_onizle(page, "Kek", snack_kcal, 50)
    page.get_by_role("button", name="Şimdilik değil").click()
    page.wait_for_selector("#budgetSnack.hidden", state="attached")

    sonra = _bugun(context, e2e_base_url)
    assert sonra["tuketilen"] == once["tuketilen"] and sonra["planlanan_kalan"] == once["planlanan_kalan"]


def test_c_aliskanlik_eklenir_listelenir_cakisan_reddedilir_sebep_gorunur(butce_sayfasi, e2e_base_url: str) -> None:
    page, context, _errors, user = butce_sayfasi
    _hazirla(page, context, e2e_base_url, user, ilaclar=["atorvastatin"], plan=False)
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#habitForm form", state="attached")
    page.evaluate("switchTab('profile')")
    page.wait_for_selector("#habitForm form", state="visible")

    def ekle(ad: str) -> None:
        page.locator("#habitForm input[type=text]").fill(ad)
        page.locator("#habitForm").get_by_role("button", name="Ekle").click()
        page.get_by_role("button", name="Onaylıyorum, kaydet").click()

    ekle("sabah kahvesi")
    page.wait_for_selector("#habitList [data-habit-id]")
    assert "sabah kahvesi" in page.locator("#habitList").text_content()

    ekle("greyfurt")
    page.wait_for_function("document.getElementById('habitMesaj').textContent.includes('Kaydedilmedi')")
    assert "greyfurt" not in page.locator("#habitList").text_content()
    mesaj = page.locator("#habitMesaj").text_content()
    assert "Atorvastatin kullanırken" in mesaj and "greyfurt" in mesaj  # okunur kural açıklaması
    assert "Kural: medication_food:atorvastatin" in mesaj  # kimlik yalnız küçük teknik ayrıntı


def test_d_cift_sayim_takip_kaydi_varken_plana_yedim_iki_secenek(butce_sayfasi, e2e_base_url: str) -> None:
    page, context, _errors, user = butce_sayfasi
    _hazirla(page, context, e2e_base_url, user)
    kayit = context.request.post(f"{e2e_base_url}/api/macros/entry", data={"ogun": "ogle", "kalori": 400, "aciklama": "çorba"})
    assert kayit.ok
    page.reload(wait_until="domcontentloaded")
    page.wait_for_function("window.WeeklyPlanManager")

    # 1) İkisi de ayrı, ek olarak say
    page.evaluate("async () => { try { await WeeklyPlanManager.setMealStatus(%d, 'lunch', 'yedim'); window.__hata = null; } catch (e) { window.__hata = e.cakisma || e.message; } }" % GUN)
    assert page.evaluate("window.__hata.code") == "ogun_zaten_kayitli"
    assert page.evaluate("WeeklyPlanManager.setMealStatus(%d, 'lunch', 'yedim', true).then(() => true)" % GUN)
    d = _bugun(context, e2e_base_url)
    kaynaklar = {k["kaynak"] for k in d["tuketilen"]["kalemler"]}
    assert {"plan", "takip_karti"} <= kaynaklar  # ikisi de sayılır

    # 2) Sil + işaretle: kayıt kaybolur, plan "yedim" kalır
    kid = context.request.get(f"{e2e_base_url}/api/macros/summary").json()["ozet"]["ogunler"][0]["id"]
    assert context.request.delete(f"{e2e_base_url}/api/macros/entry/{kid}").ok
    d = _bugun(context, e2e_base_url)
    assert "takip_karti" not in {k["kaynak"] for k in d["tuketilen"]["kalemler"]}


def test_e_kbh_kalori_halkasi_yok_sodyum_var(butce_sayfasi, e2e_base_url: str) -> None:
    page, context, _errors, user = butce_sayfasi
    _hazirla(page, context, e2e_base_url, user, hastaliklar=["kronik böbrek hastalığı"], plan=False)
    _ekrani_ac(page)

    _goruntu(page, "kbh_karti.png")
    assert page.locator("#budgetSummary svg").count() == 0
    assert "hekim/diyetisyen" in page.locator("[data-kalori-yok]").text_content()
    assert page.locator("#budgetSummary [role=progressbar]").count() == 1
    assert "Sınır belirlenmedi — hekiminize danışın" in page.locator("#budgetSummary").text_content()
    assert "Sınırlar diyetisyen onayı bekliyor." in page.locator("[data-taslak-notu]").text_content()


def test_f_rizasiz_kullanici_riza_penceresini_gorur(browser_page, e2e_base_url: str) -> None:
    page, context, _errors = browser_page
    from conftest import next_phone
    telefon = next_phone()
    assert context.request.post(f"{e2e_base_url}/api/register", data={"telefon": telefon, "kullanici_adi": "Rizasiz Kisi", "sifre": "E2ePass123"}).ok
    page.add_init_script(
        "localStorage.setItem('cm_telefon','%s');localStorage.setItem('cm_kullanici_adi','Rizasiz Kisi');"
        "localStorage.setItem('cm_has_profile','true');localStorage.setItem('cm_onboarding_done','true');" % telefon
    )
    page.goto(f"{e2e_base_url}/dashboard", wait_until="domcontentloaded")
    page.wait_for_function("window.BudgetUI")
    page.wait_for_selector("dialog[open]", timeout=15_000)  # rıza penceresi (ConsentGate)
    assert "rıza" in page.locator("#budgetSummary").text_content()


def test_g_arama_ile_secilen_kalem_kaynakli_yazilir_potasyum_fosfor_gorunur(butce_sayfasi, e2e_base_url: str) -> None:
    from scripts.build_core_foods_dataset import VARSAYILAN_CIKTI
    from scripts.seed_core_foods import core_foods_yukle

    page, context, _errors, user = butce_sayfasi
    _hazirla(page, context, e2e_base_url, user, plan=False)
    core_foods_yukle(VARSAYILAN_CIKTI, os.environ["CUREMENU_E2E_DB"])
    _ekrani_ac(page)

    page.locator("#budgetSnackOpen").click()
    page.locator("#snackAd").fill("haşlanmış yumurta")
    page.wait_for_selector("#snackOneri button")
    page.locator("#snackOneri button").first.click()
    assert "USDA (01129)" in page.locator("#snackSecilen").text_content()
    page.get_by_role("button", name="Etkisini göster").click()
    page.wait_for_selector("[data-oneri-tur]")
    assert "kaynak: USDA" in page.locator("#snackSonuc").text_content()
    page.get_by_role("button", name="Kaydet").or_(page.get_by_role("button", name="Uygula")).click()
    page.wait_for_selector("#budgetSnack.hidden", state="attached")
    page.wait_for_function("document.getElementById('budgetSummary').textContent.includes('63 mg')")

    d = _bugun(context, e2e_base_url)
    assert d["potasyum"]["tuketilen_mg"] == 63.0 and d["fosfor"]["tuketilen_mg"] == 86.0  # 1 adet = 50 g (USDA food_portion)
    _goruntu(page, "arama_potasyum_fosfor.png")
