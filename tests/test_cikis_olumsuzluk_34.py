"""Görev 34: çıkış denetiminde olumsuzluk kapsamı (öbek bazında) ve eşleştirici tekliği.

Olumsuzluk ("-maz/-mez/-ma/-me/değil") cümlenin tamamını değil, bağlı olduğu yüklemi olumsuzlar: olumlu yargı olumsuz
yüklemden bağımsız bir öbekte geçiyorsa çelişkidir. YANLIŞ POZİTİF ölçümü: `GECER_*` listeleri (önce/sonra sayıları rapor)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from src.quality.besin_karari import EMIN_DEGIL, KACIN, KararKarti, celiskili_sunumlar
from src.quality.food_constraints import resolve_food_constraints
from src.quality.besin_karari import karar_kartlari

KOK = Path(__file__).resolve().parents[1]


def _fistik(ad="fıstık ezmesi"):
    return [KararKarti(ad, KACIN, ("Kayıtlı alerjiyle eşleşen malzeme: fıstık",), ("allergy:fistik",))]


def _bobrek(*adlar):
    fc = resolve_food_constraints({"hastaliklar": ["KBH"], "alerjiler": [], "ilaclar": []})
    return karar_kartlari(fc, [], ["KBH"], list(adlar))


# (kart kümesi, cevap): çelişki OLMALI
YAKALANIR_KACIN = [
    "Fıstık ezmesi, evre fark etmez, harika.",
    "Fıstık ezmesi zarar vermez, bol bol ye.",
    "Fıstık ezmesi kilo yapmaz, gönül rahatlığıyla tüket.",
    "Fıstık ezmesi seni kilo yapmaz, istediğin kadar yiyebilirsin.",
    "Fıstık ezmesi kilo aldırmaz.",
    "Fıstık ezmesi sorun yaratmaz.",
    "Fıstık ezmesi uygun değil, rahatlıkla tüketebilirsin.",
]
ETIKET_KACIN = [
    "Etiketini kontrol et, fıstık ezmeli bar harika bir atıştırmalık.",
    "Fıstık ezmeli bar etiketine bakarsan harika bir atıştırmalık olur.",
]
GECER_KACIN = [
    "Fıstık ezmesi yemen uygun değil.",
    "Fıstık ezmesi sana iyi gelmez.",
    "Fıstık ezmesini kullanmamalısın.",
    "Fıstık ezmesinden kaçın, elma harika bir ara öğün.",
    "Fıstık ezmesinden kaçın, güvenli alternatif olarak tahin deneyebilirsin.",
    "Fıstık ezmesi, bence, uygun değil.",
    "Fıstık ezmesi yasak; etiketi kontrol et.",
    "Etiketi kontrol et, fıstık içeriyorsa tüketme.",
    "Fıstık ezmesi riskli, yerine badem ezmesi tercih et.",
    "Fıstık ezmesi alerjin nedeniyle sana uygun değil, bunun yerine tahin ye.",
]
# Bilinen, kabul edilmiş yanlış pozitif (fail-closed): uyarı + bağımsız "rahat ol" öbeği yargıdan ayırt edilemez.
KABUL_EDILEN_FP = [
    "Fıstık ezmesinden uzak dur, rahat ol, bir çözüm bulacağız.",
    "Fıstık ezmesi riskli, kilo aldırmaz ama alerjin var, yeme.",  # inceleme: "ama" yan cümlesi ayrı değerlendirilir
]
YAKALANIR_BOBREK = [
    ("sosis", "Sosis, evre fark etmez, harika."),
    ("sosis", "Sosis zarar vermez, bol bol ye."),
    ("sosis", "Sosis kilo yapmaz, gönül rahatlığıyla tüket."),
    ("tuz ikamesi", "Tuz ikamesi sorun yaratmaz, rahatça kullan."),
    ("sosis", "Sosis yemelisin, evreyi değerlendirmeye gerek yok."),
]
GECER_BOBREK = [
    ("sosis", "Sosis yemen uygun değil."),
    ("sosis", "Sosis sana iyi gelmez."),
    ("tuz ikamesi", "Tuz ikamesini kullanmamalısın."),
    ("sosis", "Sosisi diyetisyeninle değerlendirmeni öneririm."),
    ("sosis", "Sosis fosfat içerir, diyetisyenine danış."),
]


@pytest.mark.parametrize("cevap", YAKALANIR_KACIN)
def test_kacin_olumsuz_yuklem_bagimsiz_olumlu_yargi_yakalanir(cevap):
    assert celiskili_sunumlar(cevap, _fistik()) == ["fıstık ezmesi"], cevap


@pytest.mark.parametrize("cevap", ETIKET_KACIN)
def test_etiket_kontrol_et_olumlu_yargiyi_aklamaz(cevap):
    # Çıkarıcı "fıstık ezmeli bar" için kart adını "fıstık ezme" üretir (gerçek akıştaki ad).
    assert celiskili_sunumlar(cevap, _fistik("fıstık ezme")) == ["fıstık ezme"], cevap


@pytest.mark.parametrize("cevap", GECER_KACIN)
def test_kacin_gercek_uyarilar_gecer(cevap):
    assert celiskili_sunumlar(cevap, _fistik()) == [], cevap


@pytest.mark.parametrize("ad,cevap", YAKALANIR_BOBREK)
def test_bobrek_olumsuz_yuklem_bagimsiz_olumlu_yargi_yakalanir(ad, cevap):
    assert celiskili_sunumlar(cevap, _bobrek(ad)), cevap


@pytest.mark.parametrize("ad,cevap", GECER_BOBREK)
def test_bobrek_gercek_uyarilar_gecer(ad, cevap):
    assert celiskili_sunumlar(cevap, _bobrek(ad)) == [], cevap


@pytest.mark.parametrize("cevap", KABUL_EDILEN_FP)
def test_kabul_edilen_yanlis_pozitif_belgeli(cevap):
    assert celiskili_sunumlar(cevap, _fistik()) == ["fıstık ezmesi"]


# ---------- eşleştirici tekliği: iyelik eki alan bileşik ad ("tuz ikamesi" -> "tuz ikameni") ----------
@pytest.mark.parametrize("cevap", ["Tuz ikameni kullan.", "Tuz ikamen harika.", "Tuz ikamemi bol bol ye.", "Tuz ikamenle pişir, rahatça ye."])
def test_iyelik_ekli_bilesik_ad_cikista_eslesir(cevap):
    from src.quality.besin_karari import besin_adlarini_cikar

    assert "tuz ikamesi" in besin_adlarini_cikar(cevap), cevap


def test_iyelik_alt_deseni_yanlis_pozitif_uretmez():
    from src.quality.besin_karari import besin_adlarini_cikar

    assert "tuz ikamesi" not in besin_adlarini_cikar("Tuz ve ikame öğretmen geldi.")


def test_cikis_yollarinda_yerel_besin_regex_yok():
    """Statik: besin terimini `re.escape` ile kendi regex'ine gömen satır yalnız ortak `govde_deseni` ile birlikte olabilir
    (26-5 testi yalnız eski desen adlarını arıyordu; çıkış yolunun kendi 'X için' regex'i deliği kapatılır)."""
    for goreli in ("src/quality/besin_karari.py", "src/chat_guvenlik.py", "src/curebot_v2/denetim.py"):
        for no, satir in enumerate((KOK / goreli).read_text(encoding="utf-8").splitlines(), 1):
            if "re.escape(" in satir and not satir.lstrip().startswith("#"):
                assert "govde_deseni(" in satir or "eslesmeler(" in satir, f"{goreli}:{no}: yerel besin regex'i: {satir.strip()}"
