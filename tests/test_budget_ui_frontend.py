"""Bütçe arayüzü kaynak sözleşmesi (Görev 23b): güvenli DOM, nötr dil, tek yerde metin, yerel kütüphane.

Mevcut frontend test kalıbı gibi kaynak metni okur; davranış DOM testi `tests/e2e/test_butce_ui_dom.py`'dedir.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HAM = (ROOT / "frontend/modules/budget-ui.js").read_text(encoding="utf-8")
KAYNAK = re.sub(r"/\*.*?\*/|(?<!:)//[^\n]*", "", HAM, flags=re.S)  # yorumlar çıkarılır: yalnız çalışan kod denetlenir
HTML = (ROOT / "frontend/dashboard.html").read_text(encoding="utf-8")


def test_ham_html_yazilmaz():
    assert "innerHTML" not in KAYNAK and "insertAdjacentHTML" not in KAYNAK and "document.write" not in KAYNAK


def test_yargilayici_dil_yok():
    for kelime in ("aştın", "aştınız", "kötü", "fazla yedin", "telafi et", "ceza"):
        assert kelime not in KAYNAK.lower()


def test_ekranda_sayi_uretilmez_yalniz_biçimlenir():
    # Toplama/çıkarma ile görünür sayı üretilmez; yüzde yalnız çizim (stil/aria-valuenow) için hesaplanır.
    assert not re.search(r"kcal\([^)]*[+\-*/]", KAYNAK)
    assert "bilinmiyor" in KAYNAK and "'~'" in KAYNAK


def test_yeni_kutuphane_yok_yerel_chart_kullanilir():
    assert not re.search(r"^\s*import\s|require\(", KAYNAK, flags=re.M)
    assert re.findall(r"https?://[^'\"]+", KAYNAK) == ["http://www.w3.org/2000/svg"]  # yalnız SVG ad alanı
    assert "chart-4.4.7.umd.min.js" in HTML and "/static/modules/budget-ui.js" in HTML


def test_taslak_notu_apiden_gelir_ve_potasyum_kbh_metni_var():
    assert "tablo_durumu" in KAYNAK and ".taslak" in KAYNAK
    assert "Sınır belirlenmedi — hekiminize danışın" in KAYNAK


def test_alisklik_ve_atistirmalik_girisi_kalkti():
    """Görev 29 (Ürün değişmezi): bütçe kartı yalnız gösterim; giriş alanı/paneli yok."""
    assert 'id="habitsPanel"' not in HTML and 'id="ob_aliskanlik_adim"' not in HTML and 'id="budgetSnack"' not in HTML
    assert "snackFormu" not in KAYNAK and "habitFormuKur" not in KAYNAK and "onboardingAliskanligiKaydet" not in KAYNAK
