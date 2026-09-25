"""Gluten grubu — "un" alias'ının doğal glutensiz un kaynaklarında yanlış pozitifi (Madde 0.2 / A1).

Kök neden: `gluten` grubunun alias listesinde çıplak `"un"` var ve
`contains_positive_food_mention` eki toleranslı eşleşiyor ("un" → "unu").
`allowed_prefixes` muafiyeti ise yalnızca alias'ın **bitişiğindeki** kelimeye
bakıyordu; bu yüzden "badem unu" ve "glutensiz yulaf unu" çölyakta bloke oluyordu.

Klinik karar (Kurucu, 25 Eylül 2026):
- Doğal glutensiz un kaynakları muaf: badem, mısır, pirinç, nohut, karabuğday,
  hindistan cevizi, kestane, soya.
- **Yulaf muaf DEĞİL** — sertifikasız yulaf buğdayla çapraz bulaşıktır ve
  çölyaklıların bir kısmı avenine de tepki verir.
- "glutensiz" etiketi aynı malzeme metninde alias'tan önce geçiyorsa muaftır;
  gerekçe malzemenin kendisi değil, ürün etiketidir.
"""

import pytest

from src.quality.rule_engine import RuleEngine

COLYAK_PROFILI = {"alerjiler": [], "hastaliklar": ["çölyak"]}


def _bloke_mu(malzemeler: list[str]) -> bool:
    sonuc = RuleEngine().check_rules(COLYAK_PROFILI, "", malzemeler, structured_ingredients=True)
    return bool(sonuc.get("found_risks"))


@pytest.mark.parametrize(
    "malzeme",
    ["badem unu", "mısır unu", "pirinç unu", "nohut unu", "karabuğday unu", "glutensiz yulaf unu"],
)
def test_dogal_glutensiz_un_kaynaklari_colyakta_serbest(malzeme: str) -> None:
    """Doğal glutensiz un kaynakları ve "glutensiz" etiketli ürün bloke edilmez."""
    assert _bloke_mu([malzeme]) is False, malzeme


@pytest.mark.parametrize(
    "malzeme",
    ["yulaf unu", "buğday unu", "tam buğday unu", "ekmek unu", "un", "beyaz un", "irmik"],
)
def test_glutenli_ve_sertifikasiz_yulaf_unu_colyakta_bloke(malzeme: str) -> None:
    """Buğday türevleri bloke kalır; sertifikasız yulaf unu da bloke kalır (klinik karar)."""
    assert _bloke_mu([malzeme]) is True, malzeme


def test_glutensiz_etiketi_yalnizca_kendi_malzeme_metninde_gecerlidir() -> None:
    """"glutensiz makarna" ayrı bir malzemedir; yanındaki buğday ununu muaf kılmaz."""
    assert _bloke_mu(["glutensiz makarna", "buğday unu"]) is True


def test_glutensiz_etiketi_ayrac_asamaz() -> None:
    """Tek metinde bile etiket ile alias arasında ayraç varsa muafiyet düşer."""
    assert _bloke_mu(["glutensiz makarna ve buğday unu"]) is True


def test_sut_gruplarinin_onekleri_etiket_muafiyetinden_etkilenmez() -> None:
    """Etiket muafiyeti yalnızca "glutensiz" tanımlayan gruba açıktır; süt alerjisi gevşemez."""
    profil = {"alerjiler": ["süt"], "hastaliklar": []}
    sonuc = RuleEngine().check_rules(profil, "", ["badem sütü ve inek sütü"], structured_ingredients=True)

    assert sonuc.get("found_risks")
