""""Bugün" kartı (daily-tracker.js) ve plan öğün detayı (weekly-plan-manager.js)
render sözleşmesi.

Görev 2 ile ayrı elle öğün girme formu ve makro çubukları kaldırıldı; öğün kaydı
haftalık plana taşındı. Önceki testlerin koruduğu klinik kural aynen sürer:
hesaplanamayan bir kalori asla "0 kcal" görünmez. Ek kurallar: hedef
hesaplanamıyorsa hiçbir sayı basılmaz; "girilmedi" asla "yemedim" gösterilmez.
JS çalıştırılmaz; kaynak metin olarak okunur (mevcut frontend test kalıbı).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KAYNAK = (ROOT / "frontend/modules/daily-tracker.js").read_text(encoding="utf-8")
PLAN = (ROOT / "frontend/modules/weekly-plan-manager.js").read_text(encoding="utf-8")


def _govde(kaynak: str, bas: str, son: str) -> str:
    return kaynak[kaynak.index(bas):kaynak.index(son)]


def test_hedef_hesaplanamiyorsa_sayi_basilmaz_yonlendirme_basilir():
    govde = _govde(KAYNAK, "function hedefCiz", "function bugunCiz")
    erken_donus = govde[govde.index("if (!hedef?.hesaplanabilir)"):govde.index("notice.classList.add('hidden')")]
    assert "hedef?.mesaj" in erken_donus
    assert "return;" in erken_donus
    assert "kcal(" not in erken_donus


def test_hesap_zinciri_kullaniciya_gosterilir():
    govde = _govde(KAYNAK, "function hedefCiz", "function bugunCiz")
    for adim in ("bazal_enerji", "hareket", "hedef_farki", "gunluk_hedef"):
        assert f"'{adim}'" in govde


def test_oneri_hedefi_diyetisyen_onayi_bekliyor_olarak_etiketlenir():
    assert "onay_durumu === 'oneri'" in KAYNAK
    assert "diyetisyen onayı bekleniyor" in KAYNAK


def test_girilmedi_yemedim_olarak_gosterilmez():
    assert "DURUM_METNI[o.durum] || 'Girilmedi'" in KAYNAK
    assert "'Girilmedi'" in PLAN
    # Durumsuz öğün hücresi boş data-durum ile doğar; "yemedim" varsayılanı yok.
    assert 'data-durum=""' in PLAN


def test_dogrulanmis_tarif_kalorisi_null_ise_hesaplanamadi():
    govde = _govde(PLAN, "mealDetailHtml(detay)", "async openMealDetail")
    assert "v === null || v === undefined ? 'hesaplanamadı'" in govde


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
