"""Registry v3 alias kapsamı: 0.2b denetiminde bulunan boşlukların kapanması.

0.2b denetimi canlı tariflerde üç sızıntı ölçtü:
  * `quark` süt alerjisi filtresinden geçiyordu (9 tarifte, 6'sı sızıyordu) --
    quark taze inek sütü peyniridir, süt proteini alerjisinde anafilaksi riski taşır.
  * `labne` aynı şekilde yakalanmıyordu (9 tarif, 4 sızıntı).
  * `lavaş`, `tortilla`, `bisküvi`, `wasa` çölyak filtresinden geçiyordu.

Bu dosya hem kapanan boşlukları hem de **bilinçli olarak kapatılmayan** yerleri
kilitler: `nişasta`, çıplak `fıstık` ve `kek` alias olarak EKLENMEZ, çünkü
mısır nişastası glutensizdir, "fıstık" Türkçede antep fıstığı anlamına da gelir
ve "kek" bir ürün adıdır.
"""

import pytest

from src.quality.rule_engine import RuleEngine
from src.rules.registry import load_food_constraint_registry


SUT_ALERJISI = {"alerjiler": ["inek sütü proteini"], "hastaliklar": []}
LAKTOZ = {"alerjiler": ["laktoz hassasiyeti"], "hastaliklar": []}
COLYAK = {"alerjiler": [], "hastaliklar": ["çölyak"]}
YUMURTA = {"alerjiler": ["yumurta"], "hastaliklar": []}
FISTIK = {"alerjiler": ["yer fıstığı"], "hastaliklar": []}


def _bloke(profile: dict, malzeme: str) -> bool:
    result = RuleEngine().check_rules(
        profile, "", [malzeme], structured_ingredients=True
    )
    return bool(result["found_risks"])


def test_registry_surumu_v3():
    """Kural içeriği değişti: provenans kayıtları eski karardan ayrılabilmeli."""
    assert load_food_constraint_registry()["version"] == "food_constraints:v3"


# ── SÜT ──

@pytest.mark.parametrize(
    "malzeme",
    ["quark", "yüksek proteinli quark", "labne", "lor", "kaşar", "whey protein tozu"],
)
def test_sut_alerjisi_sut_urunlerini_bloke_eder(malzeme):
    assert _bloke(SUT_ALERJISI, malzeme)


@pytest.mark.parametrize(
    "malzeme",
    ["quark", "yüksek proteinli quark", "labne", "lor", "kaşar", "whey protein tozu"],
)
def test_laktoz_hassasiyeti_ayni_urunleri_bloke_eder(malzeme):
    assert _bloke(LAKTOZ, malzeme)


@pytest.mark.parametrize(
    "malzeme", ["hindistan cevizi kreması", "hindistan cevizi sütü", "badem sütü"]
)
def test_bitkisel_alternatifler_sut_alerjisinde_serbest_kalir(malzeme):
    assert not _bloke(SUT_ALERJISI, malzeme)


# ── GLUTEN ──

@pytest.mark.parametrize(
    "malzeme",
    ["lavaş", "tortilla lavaş", "yufka", "bisküvi", "wasa", "soya sosu", "malt"],
)
def test_colyak_glutenli_urunleri_bloke_eder(malzeme):
    assert _bloke(COLYAK, malzeme)


@pytest.mark.parametrize(
    "malzeme",
    ["pirinç yufkası", "mısır tortilla", "glutensiz bisküvi", "glutensiz soya sosu"],
)
def test_glutensiz_muadiller_colyakta_serbest_kalir(malzeme):
    assert not _bloke(COLYAK, malzeme)


# ── YUMURTA ──

def test_mayonez_yumurta_alerjisinde_bloke_edilir():
    assert _bloke(YUMURTA, "mayonez")


def test_vegan_mayonez_yumurta_alerjisinde_serbest_kalir():
    assert not _bloke(YUMURTA, "vegan mayonez")


# ── BİLİNÇLİ OLARAK EKLENMEYENLER ──

@pytest.mark.parametrize("malzeme", ["mısır nişastası", "nişasta"])
def test_nisasta_colyakta_serbest_kalir(malzeme):
    """Yaygın kullanım mısır nişastasıdır; buğday nişastası `buğday` ile yakalanır."""
    assert not _bloke(COLYAK, malzeme)


@pytest.mark.parametrize("malzeme", ["antep fıstığı", "antep fıstığı içi"])
def test_antep_fistigi_yer_fistigi_alerjisinde_serbest_kalir(malzeme):
    """Antep fıstığı ağaç yemişi, yer fıstığı baklagildir; çapraz reaktivite varsayılamaz."""
    assert not _bloke(FISTIK, malzeme)


def test_yer_fistigi_ezmesi_hala_bloke(malzeme="yer fıstığı ezmesi"):
    assert _bloke(FISTIK, malzeme)
