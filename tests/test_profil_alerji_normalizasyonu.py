"""Profil alerji metni, düz yazımla aynı bloklamayı üretmeli.

Ham-metin yolu (`RuleEngine.check_rules`, registry'de karşılığı olmayan alerji)
profildeki metnin tamamını iğne yapıyordu: "fındık alerjisi" yazan kullanıcı için
tarif metninde "fındık alerjisi" aranıyor, hiçbir tarif bloke edilmiyordu. Aynı
şekilde "fındık, ceviz" tek öğe olarak geldiğinde ikisi de kaçıyordu.

Normalizasyon yalnız ekler: registry eşleşmesi özgün metin ile normalize edilmiş
parçaların birleşimi üzerinden yapılır, mevcut bir eşleşme asla kaybolmaz.
"""

import pytest

from src.quality.rule_engine import RuleEngine


def _sonuc(alerjiler, malzeme):
    return RuleEngine().check_rules(
        {"alerjiler": list(alerjiler), "hastaliklar": []}, "", [malzeme], structured_ingredients=True
    )


def _bloke(alerjiler, malzeme) -> bool:
    return bool(_sonuc(alerjiler, malzeme)["found_risks"])


# (yazım, düz yazım referansı, tetikleyici malzeme)
EK_YAZIMLARI = [
    ("fındık alerjisi", ["fındık"], "fındık"),
    ("Fındık Alerjisi", ["fındık"], "fındık ezmesi"),
    ("ceviz alerjisi", ["ceviz"], "ceviz içi"),
    ("badem alerjisi", ["badem"], "badem unu"),
    ("antep fıstığı alerjisi", ["antep fıstığı"], "Antep fıstığı içi"),
    ("susam alerjisi", ["susam"], "susam"),
    ("soya alerjisi", ["soya"], "soya sosu"),
    ("hardal alerjisi", ["hardal"], "hardal"),
    ("kereviz alerjisi", ["kereviz"], "sap kereviz"),
    ("midye alerjisi", ["midye"], "midye"),
    ("karides alerjisi", ["karides"], "karides"),
    ("fıstık alerjisi", ["fıstık"], "fıstık ezmesi"),
    ("soya hassasiyetim", ["soya"], "soya sosu"),
    ("susam intoleransım var", ["susam"], "susam"),
    ("badem alerjim var", ["badem"], "badem"),
    ("kereviz alerjik", ["kereviz"], "kereviz"),
]


@pytest.mark.parametrize(("yazim", "referans", "malzeme"), EK_YAZIMLARI)
def test_ekli_yazim_duz_yazimla_ayni_bloklamayi_uretir(yazim, referans, malzeme):
    assert _bloke(referans, malzeme), "referans yazım bu malzemeyi bloke etmeli"
    assert _bloke([yazim], malzeme)


LISTE_YAZIMLARI = [
    "fındık ve ceviz",
    "fındık, ceviz",
    "fındık-ceviz",
    "fındık/ceviz",
    "fındık; ceviz",
    "fındık ile ceviz",
    "fındık ceviz alerjim var",
    "Fındık ve Ceviz alerjisi",
]


@pytest.mark.parametrize("yazim", LISTE_YAZIMLARI)
@pytest.mark.parametrize("malzeme", ["fındık", "ceviz içi"])
def test_tek_ogede_yazilan_liste_her_alerjeni_bloke_eder(yazim, malzeme):
    assert _bloke(["fındık", "ceviz"], malzeme)
    assert _bloke([yazim], malzeme)


@pytest.mark.parametrize(
    ("yazim", "kural", "malzeme"),
    [
        ("laktoz hassasiyeti", "sensitivity-lactose-dairy:v1", "yoğurt"),
        ("laktoz intoleransı", "sensitivity-lactose-dairy:v1", "yoğurt"),
        ("süt alerjisi", "allergy-cow-milk:v1", "peynir"),
        ("inek sütü alerjisi", "allergy-cow-milk:v1", "kefir"),
        ("yumurta alerjisi", "allergy-egg:v1", "mayonez"),
        ("yer fıstığı alerjisi", "allergy-peanut:v1", "yer fıstığı ezmesi"),
        ("balık alerjisi", "allergy-fish:v1", "somon"),
        ("kabuklu deniz ürünü alerjisi", "allergy-shellfish:v1", "karides"),
        ("süt, fındık", "allergy-cow-milk:v1", "peynir"),
    ],
)
def test_registry_eslesmesi_normalizasyonla_kaybolmaz(yazim, kural, malzeme):
    sonuc = _sonuc([yazim], malzeme)
    assert kural in sonuc["matched_rules"]
    assert sonuc["found_risks"]


def test_registrye_takilan_ogenin_listedeki_diger_alerjeni_de_bloke_edilir():
    """'süt, fındık' tek öğesi süt kuralına takılıyor diye fındık ham-metin yolundan düşmemeli."""
    assert _bloke(["süt, fındık"], "fındık")


def test_registry_mesaji_ozgun_yazimi_korur():
    """Mevcut yazımların mesajı değişmez: normalize parça yalnız özgün eşleşmezse eklenir."""
    assert _sonuc(["süt alerjisi"], "peynir")["found_risks"] == ["Alerji riski (Kesin İhlal): süt alerjisi"]


def test_ham_metin_mesaji_kullanicinin_kelimesini_gosterir():
    assert _sonuc(["Fındık Alerjisi"], "fındık")["found_risks"] == ["Alerji riski (Kesin İhlal): Fındık Alerjisi"]  # fındık artık kurallı (2b/2c)


@pytest.mark.parametrize("yazim", ["alerji", "alerjim var", "  ", "", "ve", " , / - "])
def test_bos_kalan_igne_atlanir(yazim):
    sonuc = _sonuc([yazim], "fındık")
    assert sonuc["found_risks"] == []
    assert all(f["restriction_identifier"].strip() for f in sonuc["evidence_findings"])


def test_cok_kelimeli_gida_kelimelerine_bolunmez():
    """'hindistan cevizi' öbeği 'ceviz' iğnesine dönüşmez; bölme yalnız her kelime katalog alias'ıysa."""
    assert _bloke(["hindistan cevizi alerjisi"], "hindistan cevizi")
    assert not _bloke(["hindistan cevizi alerjisi"], "ceviz içi")
