"""Günlük makro takip kartının (frontend/modules/daily-tracker.js) render sözleşmesi.

Bağımsız inceleme MEDIUM-4 (kurucu kararı 27.09 B6 üzerine): kalorisi
hesaplanamayan (NULL) bir kayıt sessizce "0 kcal" gösterilmemeli, ve sunucunun
`hesaplanamadi_notu` alanı sessizce atılmamalı. Bu dosyada JS çalıştırılmaz
(projede JS çalışma zamanı testi yok); mevcut frontend test kalıbına uyarak
kaynağı metin olarak okuyup davranışı sabitleyen desenleri arıyoruz (bkz.
tests/test_curebot_conversation_frontend.py).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KAYNAK = (ROOT / "frontend/modules/daily-tracker.js").read_text(encoding="utf-8")


def test_hesaplanamayan_kalori_sifir_olarak_gosterilmez():
    """`kayit.kalori` NULL ise "0 kcal" değil "hesaplanamadı" render edilmeli."""
    assert "hesaplanamadı" in KAYNAK
    # Regresyonu somut tut: kayıt satırı artık ham `biciml(kayit.kalori)` + " kcal"
    # birleştirmesini kullanmıyor, null-farkında bir yardımcıdan geçiyor.
    assert "kaloriMetni(kayit.kalori)" in KAYNAK
    assert "`${biciml(kayit.kalori)} kcal`" not in KAYNAK


def test_kalori_metni_null_ve_undefined_icin_hesaplanamadi_doner():
    fonksiyon_govdesi = KAYNAK[KAYNAK.index("function kaloriMetni"):KAYNAK.index("function kaloriMetni") + 300]
    assert "=== null" in fonksiyon_govdesi
    assert "undefined" in fonksiyon_govdesi
    assert "hesaplanamadı" in fonksiyon_govdesi


def test_ozet_notu_sessizce_atilmaz():
    """Sunucunun `hesaplanamadi_notu`su okunup kullanıcıya gösterilmeli."""
    assert "ozet?.hesaplanamadi_notu" in KAYNAK or "ozet.hesaplanamadi_notu" in KAYNAK
    # Not, mevcut `trackerNotice` kutusuna eklenir -- yeni bir DOM elemanı/özellik
    # gerekmez (dondurulmuş legacy frontend: yalnız hata düzeltmesi).
    assert "el('trackerNotice')" in KAYNAK


def test_hicbir_yeni_bagimlilik_veya_innerhtml_eklenmedi():
    """Bug fix legacy dizinde yeni 3. parti bağımlılık veya innerHTML kullanmaz."""
    assert "innerHTML" not in KAYNAK
    assert "require(" not in KAYNAK
    assert "import " not in KAYNAK


def test_eksik_makro_varken_kalan_satiri_basilmaz():
    """Bağımsız inceleme LOW-7: bir makro alanı hesaplanamadıysa (`hesaplanamayan_alanlar`
    o alan için > 0), o metriğin "kaldı/aşıldı" satırı yanlış bir kesinlik iddia
    etmemeli -- toplam gerçek değerden düşük olabilir."""
    assert "hesaplanamayan_alanlar" in KAYNAK
    assert "eksikAlani" in KAYNAK
    govde_basi = KAYNAK.index("function barCiz")
    govde_sonu = KAYNAK.index("function ozetiCiz")
    govde = KAYNAK[govde_basi:govde_sonu]
    assert "if (!eksikVar)" in govde


def test_tum_kayitlari_hesaplanamayan_alanda_sifir_degil_hesaplanamadi():
    """B6 inceleme LOW: bir alan günün BÜTÜN kayıtlarında NULL ise (hesaplanamayan_alanlar[f] ==
    kayit_sayisi) bar değeri "0 kcal" değil "hesaplanamadı" gösterir; oran çubuğu çizilmez."""
    cizici = KAYNAK[KAYNAK.index("function ozetiCiz"):KAYNAK.index("kayitlariCiz(ozet);")]
    assert "kayit_sayisi" in cizici and "tumuEksik" in cizici
    govde = KAYNAK[KAYNAK.index("function barCiz"):KAYNAK.index("function ozetiCiz")]
    assert "if (tumuEksik)" in govde
    tumu = govde[govde.index("if (tumuEksik)"):govde.index("if (tumuEksik)") + 300]
    assert "deger.textContent" in tumu and "'hesaplanamadı'" in tumu and "return kutu" in tumu
