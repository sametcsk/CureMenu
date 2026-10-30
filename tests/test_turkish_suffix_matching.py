"""0.2c: Türkçe iyelik ekleri (-ı/-i/-u/-ü, -sı/-si/-su/-sü) ve ünsüz yumuşaması (p/ç/t/k → b/c/d/ğ) testleri."""
import pytest

from src.quality.ingredient_catalog import IngredientCatalog
from src.quality.rule_engine import RuleEngine, contains_positive_food_mention

SUT_PROFILI = {"alerjiler": ["inek sütü proteini"], "hastaliklar": []}
LAKTOZ_PROFILI = {"alerjiler": ["laktoz hassasiyeti"], "hastaliklar": []}
COLYAK_PROFILI = {"alerjiler": [], "hastaliklar": ["çölyak"]}
YUMURTA_PROFILI = {"alerjiler": ["yumurta"], "hastaliklar": []}


def _bloke(profil: dict, malzemeler: list[str]) -> bool:
    engine = RuleEngine()
    sonuc = engine.check_rules(profil, "", malzemeler, structured_ingredients=True)
    return bool(sonuc.get("found_risks"))


# ── SÜT ALERJİSİ: İYELİK VE ÜNSÜZ YUMUŞAMASI ──

@pytest.mark.parametrize(
    "malzeme",
    [
        "kreması",
        "kaşarı",
        "peyniri",
        "yoğurdu",
        "süzme yoğurdu",
        "kaymağı",
        "sütü",
        "labnesi",
    ],
)
def test_sut_alerjisi_iyelik_ve_yumusama_bloke(malzeme: str) -> None:
    """Süt ve süt ürünlerinin iyelik ekli ve yumuşamış biçimleri süt alerjisinde bloke edilir."""
    assert _bloke(SUT_PROFILI, [malzeme]) is True, f"{malzeme} bloke edilmeliydi"


@pytest.mark.parametrize(
    "malzeme",
    [
        "kreması",
        "kaşarı",
        "peyniri",
        "yoğurdu",
        "süzme yoğurdu",
        "kaymağı",
        "sütü",
        "labnesi",
    ],
)
def test_laktoz_hassasiyeti_iyelik_ve_yumusama_bloke(malzeme: str) -> None:
    """Süt ve süt ürünlerinin iyelik ekli ve yumuşamış biçimleri laktoz profilinde bloke edilir."""
    assert _bloke(LAKTOZ_PROFILI, [malzeme]) is True, f"{malzeme} bloke edilmeliydi"


# ── ÇÖLYAK: İYELİK VE ÜNSÜZ YUMUŞAMASI ──

@pytest.mark.parametrize(
    "malzeme",
    [
        "yufkası",
        "lavaşı",
        "simidi",
        "ekmeği",
        "köy ekmeği",
        "bisküvisi",
        "hamuru",
        "makarnası",
        "bulguru",
        "irmiği",
        "şehriyesi",
    ],
)
def test_colyak_iyelik_ve_yumusama_bloke(malzeme: str) -> None:
    """Glutenli gıdaların iyelik ekli ve yumuşamış biçimleri çölyakta bloke edilir."""
    assert _bloke(COLYAK_PROFILI, [malzeme]) is True, f"{malzeme} bloke edilmeliydi"


# ── YUMURTA ALERJİSİ: İYELİK ──

def test_yumurta_alerjisi_iyelik_bloke() -> None:
    """Yumurta iyelik eki aldığında da bloke edilir."""
    assert _bloke(YUMURTA_PROFILI, ["yumurtası"]) is True


# ── YANLIŞ POZİTİF KİLİTLERİ (FALSE POSITIVE GUARDS) ──

@pytest.mark.parametrize(
    ("profil", "malzeme"),
    [
        (COLYAK_PROFILI, "kekik"),
        (COLYAK_PROFILI, "arpacık soğan"),
        (COLYAK_PROFILI, "maltodekstrin"),
        (COLYAK_PROFILI, "koyun eti"),
        (COLYAK_PROFILI, "pirinç yufkası"),
        (COLYAK_PROFILI, "badem unu"),
        (COLYAK_PROFILI, "glutensiz bisküvisi"),
        (COLYAK_PROFILI, "glutensiz köy ekmeği"),
        (SUT_PROFILI, "hindistan cevizi kreması"),
        (SUT_PROFILI, "badem sütü"),
        (LAKTOZ_PROFILI, "laktozsuz yoğurt"),
    ],
)
def test_yanlis_pozitif_kilitleri_serbest_kalir(profil: dict, malzeme: str) -> None:
    """Doğal muafiyetler, safe prefix'ler ve etiket muafiyetleri iyelik/yumuşama genişlemesinden etkilenmez."""
    assert _bloke(profil, [malzeme]) is False, f"{malzeme} serbest kalmalıydı"


def test_unlu_mamul_colyakta_bloke_kalir() -> None:
    """'un' alias'ının türevi olan 'unlu mamul' bloke kalır."""
    assert _bloke(COLYAK_PROFILI, ["unlu mamul"]) is True


# ── DOĞRUDAN FONKSİYON SEVİYESİ TESTLERİ ──

def test_contains_positive_food_mention_direct_assertions() -> None:
    # İyelik -sı/-si
    assert contains_positive_food_mention("pasta kreması", "krema") is True
    assert contains_positive_food_mention("baklava yufkası", "yufka") is True
    assert contains_positive_food_mention("bebe bisküvisi", "bisküvi") is True
    assert contains_positive_food_mention("çorba şehriyesi", "şehriye") is True

    # Ünsüz yumuşaması k -> ğ
    assert contains_positive_food_mention("köy ekmeği", "ekmek") is True
    assert contains_positive_food_mention("manda kaymağı", "kaymak") is True
    assert contains_positive_food_mention("buğday irmiği", "irmik") is True

    # Ünsüz yumuşaması t -> d
    assert contains_positive_food_mention("süzme yoğurdu", "yoğurt") is True
    assert contains_positive_food_mention("susam simidi", "simit") is True

    # Safe prefix muafiyeti
    assert contains_positive_food_mention(
        "hindistan cevizi kreması", "krema", safe_prefixes=("hindistan cevizi",)
    ) is False
    assert contains_positive_food_mention(
        "pirinç yufkası", "yufka", safe_prefixes=("pirinç",)
    ) is False
    # Güvenlik çekirdeği 2b/2c: malzeme adı öneki yalnız muadil tabanını muaf tutar; mısır ekmeği
    # Türkiye'de çoğunlukla buğday unu içerir (belirsiz -> engelle, diyetisyen sorusu).
    assert contains_positive_food_mention(
        "mısır ekmeği", "ekmek", safe_prefixes=("mısır",)
    ) is True


# ── TEK HECELİ KÖK KİLİDİ: YUMUŞAMA "suda"YI SÜT SAYMAMALI ──

@pytest.mark.parametrize(
    "metin",
    [
        "1 gece suda bekletilmiş nohut",
        "suda haşlanmış brokoli",
        "önceden suda bekletip süzdüğünüz mercimek",
    ],
)
def test_suda_sut_alerjisinde_serbest(metin: str) -> None:
    """'süt' tek heceli: 'sut' → 'sud' + -a yumuşaması üretilmez, 'suda' süt sayılmaz."""
    assert contains_positive_food_mention(metin, "süt") is False, f"{metin} serbest kalmalıydı"
    assert _bloke(SUT_PROFILI, [metin]) is False
    assert _bloke(LAKTOZ_PROFILI, [metin]) is False


@pytest.mark.parametrize(
    ("metin", "alias"),
    [
        ("malda", "malt"),
        ("friga", "frik"),
    ],
)
def test_tek_heceli_gluten_kokleri_yumusamaz(metin: str, alias: str) -> None:
    """Yapay desen kilidi: 'malt' ve 'frik' tek heceli, yumuşamış dalları üretilmez."""
    assert contains_positive_food_mention(metin, alias) is False
    assert _bloke(COLYAK_PROFILI, [metin]) is False


@pytest.mark.parametrize("metin", ["sütü", "sütlü", "bir bardak süt", "süt tozu"])
def test_sut_dogru_bicimleri_bloke_kalir(metin: str) -> None:
    """Hece kısıtı yumuşamamış dalı etkilemez: düz ve iyelik ekli 'süt' bloke kalır."""
    assert contains_positive_food_mention(metin, "süt") is True
    assert _bloke(SUT_PROFILI, [metin]) is True


# ── İKİ YOLUN SİMETRİSİ: rule_engine ve IngredientCatalog aynı deseni kullanır ──

SIMETRI_ORNEKLERI = [
    ("köy ekmeği", "ekmek", True),
    ("manda kaymağı", "kaymak", True),
    ("buğday irmiği", "irmik", True),
    ("süzme yoğurdu", "yoğurt", True),
    ("bir bardak süt", "süt", True),
    ("haşlanmış nohudu", "nohut", True),
    ("fırında kabağı", "kabak", True),
    ("1 gece suda bekletilmiş mercimek", "süt", False),
    ("suda haşlanmış brokoli", "süt", False),
    ("kekik", "kek", False),
]


@pytest.mark.parametrize(("metin", "alias", "beklenen"), SIMETRI_ORNEKLERI)
def test_iki_yol_ayni_vurusu_verir(metin: str, alias: str, beklenen: bool) -> None:
    """Aynı girdi için serbest metin yolu ile katalog yolu aynı sonucu vermelidir."""
    katalog = IngredientCatalog()
    metin_vurusu = contains_positive_food_mention(metin, alias)
    katalog_vurusu = any(
        eslesme.matched_alias.casefold() == alias.casefold()
        for eslesme in katalog.resolve_all(metin)
    )
    assert metin_vurusu is beklenen
    assert katalog_vurusu is beklenen, (
        f"katalog yolu '{alias}' için {katalog_vurusu}, metin yolu {metin_vurusu} verdi"
    )


# ── KATALOG YOLU ÖNEK MUAFİYETİ: İKİ YOL AYNI MUAFİYETE TABİ ──
#
# Yumuşama açıldığında katalog alias'ı "ekmek" artık "ekmeği"ye de vuruyor. Katalog
# yolu grubun allowed_prefixes'ini görmediği sürece "mısır ekmeği" serbest metin
# yolunda muafken katalog yolundan sızıyordu; aşağıdaki testler iki yolu birlikte
# kilitler.

@pytest.mark.parametrize("malzeme", ["glutensiz köy ekmeği"])
def test_onek_muafiyeti_katalog_yolundan_da_serbest(malzeme: str) -> None:
    """Önek muaf malzeme çölyakta hiçbir yoldan tetiklemez; katalog vuruşu ayrıca doğrulanır."""
    assert _bloke(COLYAK_PROFILI, [malzeme]) is False, f"{malzeme} serbest kalmalıydı"
    assert contains_positive_food_mention(
        malzeme, "ekmek", safe_prefixes=("mısır", "glutensiz")
    ) is False
    # Katalog ham eşleşmeyi hâlâ görür; muafiyeti kural döngüsü uygular.
    katalog = IngredientCatalog()
    assert any(
        eslesme.matched_alias.casefold() == "ekmek"
        for eslesme in katalog.resolve_all(malzeme)
    ), "katalog ham eşleşmeyi kaybetmemeli; muafiyet kural katmanının işi"


def test_koy_ekmegi_colyakta_bloke_kalir() -> None:
    """Muafiyet dar kalmalı: öneksiz 'köy ekmeği' çölyakta bloke edilir."""
    assert _bloke(COLYAK_PROFILI, ["köy ekmeği"]) is True


# ── OLUMSUZLUK FİLTRESİ KATALOG KURALLARINI SESSİZCE SERBEST BIRAKMAZ ──
#
# Katalog yoluna contains_positive_food_mention eklendi; bu filtre olumsuzluk
# bağlamı da uyguladığı için katalog kurallarını serbest bırakabilir. Aşağıdaki
# pozitif örnekler catalog_conditions içeren yedi kuralın hepsini kilitler.
# (Ölçüm 25 Eyl 2026: registry v3'te ingredient_group'suz katalog kuralı yok.)

KATALOG_KURALI_POZITIFLERI = [
    ("allergy-cow-milk:v1", {"alerjiler": ["inek sütü proteini"], "hastaliklar": []}, "kaşar peyniri"),
    ("sensitivity-lactose-dairy:v1", {"alerjiler": ["laktoz hassasiyeti"], "hastaliklar": []}, "süzme yoğurt"),
    ("allergy-egg:v1", {"alerjiler": ["yumurta"], "hastaliklar": []}, "haşlanmış yumurta"),
    ("allergy-peanut:v1", {"alerjiler": ["yer fıstığı"], "hastaliklar": []}, "yer fıstığı ezmesi"),
    ("allergy-shellfish:v1", {"alerjiler": ["kabuklu deniz ürünleri"], "hastaliklar": []}, "karides"),
    ("allergy-fish:v1", {"alerjiler": ["balık"], "hastaliklar": []}, "somon balığı"),
    ("disease-celiac-gluten:v1", {"alerjiler": [], "hastaliklar": ["çölyak"]}, "buğday unu"),
]


@pytest.mark.parametrize(("kural", "profil", "malzeme"), KATALOG_KURALI_POZITIFLERI)
def test_katalog_kurallari_pozitifte_tetiklemeye_devam_eder(
    kural: str, profil: dict, malzeme: str
) -> None:
    """catalog_conditions içeren her kural, açık pozitif örnekte tetiklenmiş kalır."""
    sonuc = RuleEngine().check_rules(profil, "", [malzeme], structured_ingredients=True)
    assert kural in sonuc["matched_rules"], f"{kural} '{malzeme}' için tetiklemeliydi"
    assert sonuc["found_risks"], f"{malzeme} bloke edilmeliydi"


def test_gut_profili_yuksek_purinli_sakatatta_uyarir() -> None:
    """Gut kuralı 'block' çıktılı (Hüsna Gökçel, form madde 4, 2026-10-30: sakatat Kaçın): risk üretir, sessizleşmez."""
    profil = {"alerjiler": [], "hastaliklar": ["gut"]}
    sonuc = RuleEngine().check_rules(profil, "", ["dana ciğeri"], structured_ingredients=True)
    assert "disease-gout-offal:v1" in sonuc["matched_rules"]
    assert sonuc["found_risks"]


# ── HÂL EKLERİ (G4 K1): "sütte", "tereyağında" eskiden eşleşmiyordu ──

@pytest.mark.parametrize(
    ("metin", "terim"),
    [
        ("sütte pişmiş tavuk", "süt"),
        ("tereyağında kavrulmuş pirinç", "tereyağı"),
        ("sıcak sütün içine ekleyin", "süt"),
        ("yumurtayı çırpın", "yumurta"),
        ("ekmeğinde susam var", "ekmek"),
        ("fındıkla süslenmiş", "fındık"),
        ("kaymağa bulayın", "kaymak"),
    ],
)
def test_hal_ekli_bicim_eslesir(metin: str, terim: str) -> None:
    assert contains_positive_food_mention(metin, terim) is True, f"{metin} '{terim}' içermeliydi"


def test_hal_ekli_sut_alerjisinde_bloke() -> None:
    assert _bloke(SUT_PROFILI, ["sütte pişmiş tavuk"]) is True
    assert _bloke(SUT_PROFILI, ["tereyağında kavrulmuş pirinç"]) is True


@pytest.mark.parametrize("metin", ["suda haşlanmış brokoli", "sudan çıkarın", "suya atın"])
def test_hal_eki_tek_heceli_kok_kilidini_bozmaz(metin: str) -> None:
    assert contains_positive_food_mention(metin, "süt") is False
