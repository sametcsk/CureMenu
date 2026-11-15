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


def _goruntu(page, ad: str, klasor_adi: str = "gorev23b") -> None:
    """Rapor için ekran görüntüsü (.tmp/reports/gorev23b/); alınamazsa test etkilenmez."""
    try:
        klasor = os.path.join(os.path.dirname(__file__), "..", "..", ".tmp", "reports", klasor_adi)
        os.makedirs(klasor, exist_ok=True)
        page.locator("#budgetCard").screenshot(path=os.path.join(klasor, ad))
    except Exception:  # noqa: BLE001
        pass


def _eski_takip_kaydi(telefon: str, ogun: str, kalori: float) -> None:
    conn = sqlite3.connect(os.environ["CUREMENU_E2E_DB"])
    try:
        conn.execute(
            "INSERT INTO daily_macros (account_id, target_key, tarih, ogun, kaynak, aciklama, kalori, created_at, ek) "
            "VALUES (?, 'self', ?, ?, 'takip_karti', '', ?, ?, 0)",
            (kimlik_cozumle(conn, telefon), date.today().isoformat(), ogun, kalori, datetime.now().isoformat()),
        )
        conn.commit()
    finally:
        conn.close()


def _eski_takip_kaydi_id(telefon: str) -> int:
    conn = sqlite3.connect(os.environ["CUREMENU_E2E_DB"])
    try:
        return conn.execute("SELECT id FROM daily_macros WHERE account_id = ? ORDER BY id DESC LIMIT 1", (kimlik_cozumle(conn, telefon),)).fetchone()[0]
    finally:
        conn.close()


def _yedim(context, base_url: str, ogun: str):
    return context.request.put(f"{base_url}/api/weekly-plan/meal-status", data={"gun": GUN, "ogun": ogun, "durum": "yedim"})


def _bugun(context, base_url: str) -> dict:
    return context.request.get(f"{base_url}/api/budget/today").json()


def _ekrani_ac(page) -> None:
    page.reload(wait_until="domcontentloaded")
    page.wait_for_function("window.BudgetUI && document.querySelector('#budgetSummary p, #budgetSummary div')")


def test_d_cift_sayim_takip_kaydi_varken_plana_yedim_iki_secenek(butce_sayfasi, e2e_base_url: str) -> None:
    page, context, _errors, user = butce_sayfasi
    _hazirla(page, context, e2e_base_url, user)
    _eski_takip_kaydi(user["phone"], "ogle", 400.0)  # Görev 29: giriş ucu 410; ESKİ kayıt doğrudan DB'ye tohumlanır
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
    kid = _eski_takip_kaydi_id(user["phone"])
    assert context.request.delete(f"{e2e_base_url}/api/macros/entry/{kid}").ok
    d = _bugun(context, e2e_base_url)
    assert "takip_karti" not in {k["kaynak"] for k in d["tuketilen"]["kalemler"]}


def test_e_kbh_kalori_halkasi_yok_sodyum_var(butce_sayfasi, e2e_base_url: str) -> None:
    page, context, _errors, user = butce_sayfasi
    _hazirla(page, context, e2e_base_url, user, hastaliklar=["kronik böbrek hastalığı"], plan=False)
    _ekrani_ac(page)

    _goruntu(page, "kbh_karti.png")
    assert page.locator("#budgetSummary svg").count() == 0
    # Görev 74 Aşama 0 (a): KBH engeli uzman metnini alır (biyometri yönlendirmesi ve düğme yok).
    from src.messages import HEDEF_UZMANLA_BELIRLE

    assert HEDEF_UZMANLA_BELIRLE in page.locator("[data-kalori-yok]").text_content()
    assert page.locator("[data-kalori-eylem]").count() == 0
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


def test_h_plan_ogunu_fotografsiz_yedim_butce_karti_guncellenir(butce_sayfasi, e2e_base_url: str) -> None:
    """Ürün değişmezi (Görev 29): tek takip yolu plandaki öğün → "yedim"; kullanıcı sayı girmez, kart plandaki tariften güncellenir."""
    page, context, _errors, user = butce_sayfasi
    _hazirla(page, context, e2e_base_url, user)
    page.set_viewport_size({"width": 375, "height": 900})
    _ekrani_ac(page)
    assert page.locator("#budgetSnackOpen, #habitsPanel, #snackAd, #budgetCard input[type=number]").count() == 0  # giriş alanı yok
    assert page.locator("#budgetSummary [role=progressbar]").bounding_box()["width"] > 200  # 375px: sodyum sütunu sıkışıp taşmaz
    once = _bugun(context, e2e_base_url)["tuketilen"]["kalori"]
    _goruntu(page, "sonra_butce_karti_375.png", "gorev29")

    page.evaluate("WeeklyPlanManager.openMealDetail(%d, 'lunch')" % GUN)
    page.wait_for_selector('#actionModalContent [data-set-durum="yedim"]')
    assert "Fotoğrafla işaretle" in page.locator("#actionModalContent [data-yedim-foto]").text_content()
    try:
        page.locator("#actionModalContent").screenshot(path=os.path.join(os.path.dirname(__file__), "..", "..", ".tmp", "reports", "gorev29", "sonra_yedim_dugmeleri_375.png"))
    except Exception:  # noqa: BLE001
        pass
    page.locator('#actionModalContent [data-set-durum="yedim"]').click()  # "Fotoğrafsız işaretle"
    page.locator("#actionModalContent").get_by_text("Afiyet olsun, kaydedildi.").wait_for()

    sonra = _bugun(context, e2e_base_url)["tuketilen"]["kalori"]
    assert sonra == pytest.approx(once + 700.0)  # Tavuk Pilav: doğrulanmış tariften
    page.wait_for_function("(k) => document.getElementById('budgetSummary').textContent.includes(k)", arg=f"{int(sonra):,}".replace(",", "."))
