"""Görev 54 (D-007): virgüllü yokluk listesi yapı olarak okunur; Kaçın'da yanlış negatif yok.

Üç durum: VAR (olumlu kullanım -> engel), YOK (terim yokluk listesinin üyesi), BELIRSIZ (virgüllü listede çıplak ilk
üye ve kapanış bağlacı yok -> Kaçın düzeyinde "Emin değilim"). Yeni kelime listesi yok; yalnız liste yapısı.
"""
import pytest

from src.grocery.health import assess_item_health
from src.quality.rule_engine import BELIRSIZ, VAR, YOK, RuleEngine, contains_positive_food_mention, food_mention_state


@pytest.mark.parametrize(
    ("metin", "terim"),
    [
        ("Ciğer sote, soğan içermeyen", "ciğer"),
        ("fıstıklı kek, süt içermeyen", "fıstık"),
        ("fıstık parçalı, yumurta içermeyen kurabiye", "fıstık"),
        ("Yumurtalı omlet, süt yok", "yumurta"),
        ("Kremalı makarna, yumurta kullanılmadan hazırlanır", "krema"),
        ("Kuzu böbrek, tuz eklenmeden", "böbrek"),  # terimden ÖNCEKİ sözcük de bakılır
        ("Fıstık ezmesi, süt içermez", "fıstık"),
        ("Ürün fıstık, süt içermeyen tesiste üretilmiştir", "fıstık"),  # fail-closed: önünde sözcük var
        ("fıstıklı süt içermeyen kek", "fıstık"),  # bulunma eki virgülsüz listede de yokluk üyesi olamaz
    ],
)
def test_olumlu_kullanim_yokluk_listesinde_gizlenmez(metin, terim):
    assert food_mention_state(metin, terim) == VAR
    assert contains_positive_food_mention(metin, terim) is True


@pytest.mark.parametrize(
    ("metin", "terim"),
    [
        ("süt, yumurta ve fıstık içermeyen kek", "süt"),
        ("süt, yumurta ve fıstık içermeyen kek", "fıstık"),
        ("süt, yer fıstığı ve yumurta içermeyen kek", "süt"),  # çok sözcüklü üye katalogla çözülür
        ("süt, yumurta, fıstık içermeyen", "fıstık"),
        ("süt ve yumurta içermez", "süt"),
        ("Glutensiz kek, süt içermez", "süt"),
        ("Tavuk göğsü, süt ve yumurta içermeyen sos", "süt"),
        ("Pirinç pilavı, tereyağı içermez", "tereyağı"),
        ("Ciğer, soğan ve sarımsak içermeyen", "ciğer"),  # kapanış bağlacı: gerçek yokluk listesi
    ],
)
def test_gercek_yokluk_listesi_serbest_kalir(metin, terim):
    assert food_mention_state(metin, terim) == YOK
    assert contains_positive_food_mention(metin, terim) is False


@pytest.mark.parametrize(
    ("metin", "terim"),
    [
        ("Ciğer, soğan içermeyen", "ciğer"),
        ("süt, yumurta içermeyen kek", "süt"),
        ("kek (süt, yumurta içermez)", "süt"),
        ("Kek: süt, yumurta içermez", "süt"),
        ("yer fıstığı, süt içermeyen kek", "yer fıstığı"),
    ],
)
def test_kapanis_baglaci_olmayan_virgullu_liste_belirsiz(metin, terim):
    assert food_mention_state(metin, terim) == BELIRSIZ
    assert contains_positive_food_mention(metin, terim) is False  # eski çağıranlar için davranış değişmez


def test_market_gut_virgullu_yokluk_karttan_gevsemez():
    """Kaçın kurallı profilde market kendi sonucuyla kartın SIKI olanını alır (Görev 50 ilkesi); kart yokluk mantığı
    taşımaz ve gut + ciğer için her metinde Kaçın der. Bu yüzden listenin bağlaçlı hâli de avoid'dır (bilinen yanlış
    pozitif; bkz. docs/klinik/bilinen_sorunlar.md "tek yokluk mantığı" borcu). Kural motoru tek başına ayrı test edilir."""
    for metin in ("Ciğer sote, soğan içermeyen", "Kuzu böbrek, tuz eklenmeden", "Ciğer, soğan içermeyen",
                  "Ciğer, soğan ve sarımsak içermeyen"):
        assert assess_item_health(metin, allergies=[], diseases=["gut"]).status == "avoid", metin


def test_kural_motoru_tek_basina_gut_virgullu_liste():
    gut = {"alerjiler": [], "hastaliklar": ["gut"]}
    avoid = RuleEngine().check_rules(gut, "Ciğer sote, soğan içermeyen", [])
    assert avoid["found_risks"]
    belirsiz = RuleEngine().check_rules(gut, "Ciğer, soğan içermeyen", [])
    assert not belirsiz["found_risks"] and belirsiz["belirsiz_kacin"]
    serbest = RuleEngine().check_rules(gut, "Ciğer, soğan ve sarımsak içermeyen", [])
    assert not serbest["found_risks"] and not serbest["belirsiz_kacin"]


def test_market_belirsiz_liste_unknown_kart_kacin_demediginde():
    """Kart Kaçın demiyorsa (kural motoru BELIRSIZ): market unknown. Kaçın seviyeli fruktoz intoleransı."""
    sonuc = assess_item_health("Bal, soğan içermeyen", allergies=[], diseases=[], intolerances=["fruktoz"])
    assert sonuc.status == "unknown"


@pytest.mark.parametrize(
    ("metin", "terim", "beklenen"),
    [
        ("Süt ve yumurta, un içermez", "süt", BELIRSIZ),  # O3: bağlaç son üyeden hemen önce değil
        ("Süt ve yumurta, un ve tuz içermez", "süt", YOK),
        ("Süt, yumurta, tuz ile yapılır, un içermez", "süt", BELIRSIZ),
        ("Ciğer ve soğan, tuz içermez", "ciğer", BELIRSIZ),
        ("Süt, haşlanır ve yumurta içermeyen", "süt", BELIRSIZ),  # O4: veride olmayan tek sözcük çıplak değil
        ("Ciğer, kavrulur ve soğan içermeyen", "ciğer", BELIRSIZ),
        ("Süt, yumurta ve tuz içermeyen", "süt", YOK),  # tuz: besin haritası / standart yemek malzemesi
    ],
)
def test_baglac_yeri_ve_tek_sozcuk_uye_veride_gecmeli(metin, terim, beklenen):
    assert food_mention_state(metin, terim) == beklenen


def test_kacin_seviyeli_intolerans_belirsiz_dali():
    r = RuleEngine().check_rules({"intoleranslar": ["fruktoz"]}, "Bal, soğan içermeyen", [])
    assert not r["found_risks"] and r["belirsiz_kacin"] == ["bal"]
    assert RuleEngine().check_rules({"intoleranslar": ["fruktoz"]}, "Bal", [])["found_risks"]


def test_kural_motoru_belirsiz_kacin_alani():
    r = RuleEngine().check_rules({"alerjiler": ["süt"], "hastaliklar": []}, "süt, yumurta içermeyen kek", [])
    assert not r["found_risks"] and r["belirsiz_kacin"]
    r = RuleEngine().check_rules({"alerjiler": ["süt"], "hastaliklar": []}, "süt, yumurta ve fıstık içermeyen kek", [])
    assert not r["found_risks"] and not r["belirsiz_kacin"]
    r = RuleEngine().check_rules({"alerjiler": ["fıstık"], "hastaliklar": []}, "fıstıklı kek, süt içermeyen", [])
    assert r["found_risks"]


def test_menu_belirsiz_liste_teyit():
    from src.menu_agent import _profil_kisitlari, _yokluk_belirsiz_mi
    from tests.safety_gate import profiles

    snap = profiles.snapshot(alerjiler=["süt"])
    fc = _profil_kisitlari(snap)
    assert _yokluk_belirsiz_mi(["süt, yumurta içermeyen kek"], snap, fc) is True
    assert _yokluk_belirsiz_mi(["süt, yumurta ve fıstık içermeyen kek"], snap, fc) is False
