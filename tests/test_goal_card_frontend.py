""""Profilim "Hedefim" kartı (goal-card.js) ve plan öğün detayı (weekly-plan-manager.js)
render sözleşmesi.

Günlük takip kartı ürün kararıyla kaldırıldı (daily-tracker.js yok); öğün kaydı
haftalık plandadır. Önceki testlerin koruduğu klinik kural aynen sürer:
hesaplanamayan bir kalori asla "0 kcal" görünmez. Ek kurallar: hedef
hesaplanamıyorsa hiçbir sayı basılmaz; "girilmedi" asla "yemedim" gösterilmez.
JS çalıştırılmaz; kaynak metin olarak okunur (mevcut frontend test kalıbı).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KAYNAK = (ROOT / "frontend/modules/goal-card.js").read_text(encoding="utf-8")
PLAN = (ROOT / "frontend/modules/weekly-plan-manager.js").read_text(encoding="utf-8")


def _govde(kaynak: str, bas: str, son: str) -> str:
    return kaynak[kaynak.index(bas):kaynak.index(son)]


def test_hedef_hesaplanamiyorsa_sayi_basilmaz_yonlendirme_basilir():
    govde = _govde(KAYNAK, "function ciz()", "async function load")
    erken_donus = govde[govde.index("if (!hedef?.hesaplanabilir)"):govde.index("const sayilar")]
    assert "hedef?.mesaj" in erken_donus
    assert "return;" in erken_donus
    assert "kcal(" not in erken_donus


def test_kart_bazal_harcama_ve_hedef_kaloriyi_gosterir():
    govde = _govde(KAYNAK, "function ciz()", "async function load")
    for alan in ("bmr_kcal", "tdee_kcal", "hedef_kcal", "hiz_kodu", "alt_sinir_uygulandi"):
        assert alan in govde


def test_onay_durumu_sade_dille_ve_dusen_onay_acik_yazilir():
    for metin in ("Hesaplanan öneri", "Diyetisyen onayı bekleniyor", "Diyetisyen onayladı"):
        assert metin in KAYNAK
    assert "hedef.onay_dustu" in KAYNAK
    assert "geçersiz oldu" in KAYNAK


def test_nötr_ton_kirmizi_sinif_yok():
    assert "status-risk" not in KAYNAK and "text-error" not in KAYNAK


def test_gunluk_takip_karti_tamamen_kaldirildi():
    assert not (ROOT / "frontend/modules/daily-tracker.js").exists()
    for yol in ("frontend/dashboard.html", "frontend/app.js", "frontend/modules/weekly-plan-manager.js"):
        metin = (ROOT / yol).read_text(encoding="utf-8")
        assert "dailyTrackerCard" not in metin and "DailyTracker" not in metin and "daily-tracker" not in metin


def test_girilmedi_yemedim_olarak_gosterilmez():
    assert "'Girilmedi'" in PLAN
    # Durumsuz öğün hücresi boş data-durum ile doğar; "yemedim" varsayılanı yok.
    assert 'data-durum=""' in PLAN


def test_dogrulanmis_tarif_kalorisi_null_ise_alan_gosterilmez():
    """null değer 0 olmaz ve ham "hesaplanamadı" metni de yazılmaz: alan hiç görünmez (C2)."""
    govde = _govde(PLAN, "mealDetailHtml(detay)", "async openMealDetail")
    assert "v === null || v === undefined ? ''" in govde
    assert "'hesaplanamadı'" not in govde


def test_eslesme_yoksa_tarif_detayinda_sayi_alani_yok():
    govde = _govde(PLAN, "mealDetailHtml(detay)", "async openMealDetail")
    eslesmesiz = govde[govde.index("} else {"):govde.index("mealStatusActions")]
    assert "kalori" not in eslesmesiz and "porsiyon" not in eslesmesiz


def test_bugun_kartinda_innerhtml_ve_bagimlilik_yok():
    assert "innerHTML" not in KAYNAK
    assert "require(" not in KAYNAK
    assert "import " not in KAYNAK


def test_eski_localstorage_ogun_tiki_kaldirildi():
    assert "toggleMealCheck" not in PLAN
    assert "cm_check_" not in PLAN
    assert "/api/compliance" not in PLAN


def test_engelli_uc_grupta_yalniz_diyetisyen_hekim_yonlendirmesi():
    from src.messages import HEDEF_UZMANLA_BELIRLE, hedef_engel_metni

    for neden in ("pediatrik_yas", "gebelik_emzirme_beyani", "bobrek_yetmezligi_beyani"):
        assert hedef_engel_metni([neden]) == HEDEF_UZMANLA_BELIRLE
    assert "diyetisyen ya da hekimle birlikte" in HEDEF_UZMANLA_BELIRLE


def test_haftalik_uyum_satiri_formul_sunucudan_ve_notr_dil():
    govde = _govde(PLAN, "mealComplianceText(ozet)", "applyMealStatuses(ogunler, ozet)")
    assert "Henüz işaretleme yok" in govde
    assert "Math.round(ozet.uyum * 100)" in govde  # oran sunucuda hesaplanır, istemci yalnız biçimler
    assert "girilmedi" in govde and "yemedim" in govde
    assert 'id="mealComplianceLine"' in PLAN
    # nötr: satırda kırmızı/yeşil sınıf yok
    satir = PLAN[PLAN.index('id="mealComplianceLine"'):][:140]
    assert "text-error" not in satir and "text-success" not in satir
