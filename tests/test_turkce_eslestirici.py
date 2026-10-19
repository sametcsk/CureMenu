"""Görev 26-5: tek Türkçe besin eşleştirici — tüm kural terimleri × 5 yol × 8 ek.

Bir yol başka eşleştirici kullanırsa (statik test) ya da bir terim bir yolda çekimle kaçarsa bu dosya kırılır.
"""
import re
from pathlib import Path

import pytest

from src.medical_knowledge.medication_rules import match_rules
from src.quality.besin_karari import _eslesmeler
from src.quality.food_constraints import avoided_ingredients_in_text
from src.quality.ingredient_catalog import IngredientCatalog
from src.quality.rule_engine import contains_positive_food_mention
from src.quality.turkce_eslestirici import eslesir
from src.rules.registry import load_food_constraint_registry, load_medications_unified

_ON = set("eiöü")  # ön ünlüler
_YUVARLAK = set("oöuü")
_UNLU = "aeıioöuü"


def _son_unlu(kelime: str) -> str:
    return next((c for c in reversed(kelime) if c in _UNLU), "a")


def _yumusat(kok: str) -> str:
    if len(kok) >= 4 and sum(c in _UNLU for c in kok) >= 2 and kok[-1] in "kpt":
        return kok[:-1] + {"k": "ğ", "p": "b", "t": "d"}[kok[-1]]
    return kok


def _ek_dort(son: str) -> str:
    on = _son_unlu(son) in _ON
    yuvarlak = _son_unlu(son) in _YUVARLAK
    return ("ü" if yuvarlak else "i") if on else ("u" if yuvarlak else "ı")


def _bicimler(terim: str) -> dict[str, str]:
    """Terimin son sözcüğüne 8 farklı ek: belirtme, yönelme, bulunma, ayrılma, araç, -lı, çoğul+ayrılma, iyelik+belirtme."""
    *bas, son = terim.split()
    unlu_biter = son[-1] in _UNLU
    ince = _son_unlu(son) in _ON
    e = "e" if ince else "a"
    d4 = _ek_dort(son)
    sert = son[-1] in "çfhkpsşt"
    yum = son if unlu_biter else _yumusat(son)
    y = "y" if unlu_biter else ""
    d = "t" if sert else "d"

    def kur(govde: str) -> str:
        return " ".join([*bas, govde])

    return {
        "belirtme": kur(yum + y + d4),
        "yönelme": kur(yum + y + e),
        "bulunma": kur(son + d + e),
        "ayrılma": kur(son + d + e + "n"),
        "araç": kur(son + ("y" if unlu_biter else "") + "l" + e),
        "-lı": kur(son + "l" + d4),
        "çoğul+ayrılma": kur(son + "l" + e + "r" + "d" + e + "n"),
        "iyelik+belirtme": kur(yum + ("s" if unlu_biter else "") + d4 + "n" + d4),
    }


def _kural_terimleri() -> list[str]:
    kayit = load_food_constraint_registry()
    terimler: set[str] = set()
    for grup in kayit["ingredient_groups"].values():
        terimler.update(grup["aliases"])
        terimler.update(grup.get("tur_belirsiz_aliases") or ())
    for ilac in load_medications_unified()["medications"]:
        for etkilesim in ilac["interactions"]:
            terimler.update(etkilesim["ingredients"])
    # yalnız Türkçe çekilebilen, ASCII/yabancı olmayan sözcük öbekleri
    return sorted(t for t in terimler if t.strip() and not re.search(r"[0-9]", t))


TERIMLER = _kural_terimleri()


def _kacagi_olan(yol):
    """Terim × ek çiftlerinden yolun kaçırdıklarını döndürür."""
    kacan = []
    for terim in TERIMLER:
        for ad, bicim in _bicimler(terim).items():
            if not yol(terim, f"tarifte {bicim} var"):
                kacan.append((terim, ad, bicim))
    return kacan


def _yol_rule_engine(terim, metin):
    return contains_positive_food_mention(metin, terim)


def _yol_kacinma(terim, metin):
    return bool(avoided_ingredients_in_text(metin, [terim]))


def _yol_cikarici(terim, metin):
    # Çıkarıcı yalnız sözlükteki adları bulur; sözlükte olmayan terim bu yolda sayılmaz.
    adlar = _eslesmeler(f" {terim} ")
    return not adlar or bool(_eslesmeler(metin))


_KATALOG = IngredientCatalog()
_KATALOG_ADLARI = {a for a, _, _ in _KATALOG._aliases}


def _yol_katalog(terim, metin):
    from src.quality.ingredient_catalog import normalize_catalog_text

    if normalize_catalog_text(terim) not in _KATALOG_ADLARI:
        return True  # katalog terimi değil
    return bool(_KATALOG.resolve_all(metin))


def _yol_ilac(terim, metin):
    for ilac in load_medications_unified()["medications"]:
        for etkilesim in ilac["interactions"]:
            if terim in etkilesim["ingredients"]:
                return bool(match_rules([ilac["id"]], metin)) or not match_rules([ilac["id"]], f"tarifte {terim} var")
    return True  # ilaç terimi değil


@pytest.mark.parametrize("yol", [_yol_rule_engine, _yol_kacinma, _yol_cikarici, _yol_katalog, _yol_ilac],
                         ids=lambda f: f.__name__)
def test_her_kural_terimi_her_yolda_8_ekle_eslesir(yol):
    kacan = _kacagi_olan(yol)
    assert not kacan, f"{len(kacan)} kaçak, ilk 10: {kacan[:10]}"


@pytest.mark.parametrize("terim", ["süt", "gluten", "yumurta", "fıstık", "susam", "alkol", "greyfurt", "ekmek"])
def test_siz_suz_yokluk_eki_kural_tetiklemez(terim):
    for ek in ("siz", "suz", "sız", "süz"):
        metin = f"tarifte {terim}{ek} ürün var"
        assert not eslesir(metin, terim), metin
        assert not avoided_ingredients_in_text(metin, [terim]), metin


@pytest.mark.parametrize(("metin", "terim"), [
    ("birazdan ekleyin", "bira"),
    ("salamura yapın", "salam"),
    ("sudan çıkarın", "süt"),
    ("tabloda sütun başlığı", "süt"),
    ("sütunlar hizalı", "süt"),
    ("malda gezdim", "malt"),
    ("fırında pişirin", "fırın tereyağı"),
])
def test_kok_benzeri_kelimeler_eslesmez(metin, terim):
    assert not eslesir(metin, terim)
    assert not avoided_ingredients_in_text(metin, [terim])


@pytest.mark.parametrize(("metin", "terim"), [
    ("sütünü içti", "süt"),
    ("sıcak sütün içine", "süt"),
    ("fıstığa alerjim", "fıstık"),
    ("greyfurt suyunu", "greyfurt suyu"),
    ("ıspanaklarından", "ıspanak"),
    ("tereyağında kavurun", "tereyağı"),
])
def test_cekimli_gercek_bicimler_eslesir(metin, terim):
    assert eslesir(metin, terim)


def test_yalin_fistik_antep_ve_cam_cesidinde_yer_fistigi_icin_eslesmez():
    assert eslesir("fıstıklı baklava", "fıstık (yalın)")
    assert eslesir("yer fıstığını", "fıstık (yalın)")
    assert not eslesir("antep fıstığı", "fıstık (yalın)")
    assert not eslesir("çam fıstığına", "fıstık (yalın)")
    # Muafiyet yalnız etiketli yalın terimde: çam/Antep alerjisinin düz "fıstık" alias'ı Antep'i eskisi gibi yakalar.
    assert eslesir("antep fıstığı", "fıstık")


def test_etiket_muafiyeti_laktozsuz_sut_alerjide_korunur():
    # Değişmez 2: etiket yalnız grubun tanımlı etiketiyle muaf tutulur; süt alerjisinde "laktozsuz süt" Kaçın kalır.
    assert avoided_ingredients_in_text("laktozsuz süt", ["süt"])
    assert not avoided_ingredients_in_text("sütsüz yoğurt", ["süt"])


def test_eslestirme_regex_yalniz_bu_modulde_derlenir():
    """Eski çekim desenleri ve eş anlamlıları silinmiş olmalı; eşleştirme yolları ortak modülü içe aktarmalı."""
    kok = Path(__file__).resolve().parents[1]
    yasak = ("build_turkish_stem_pattern", "_avoid_pattern", "_terim_deseni", "_HAL_EKLERI", "_EK_ZINCIRI",
             "_YUMUSAMA_TR")
    for yol in (kok / "src").rglob("*.py"):
        if yol.name == "turkce_eslestirici.py":
            continue
        metin = yol.read_text(encoding="utf-8")
        for ad in yasak:
            assert ad not in metin, f"{yol.relative_to(kok)}: eski eşleştirici izi {ad}"
    for goreli in ("src/medical_knowledge/medication_rules.py", "src/quality/ingredient_catalog.py",
                   "src/quality/food_constraints.py", "src/quality/besin_karari.py", "src/quality/rule_engine.py"):
        assert "turkce_eslestirici" in (kok / goreli).read_text(encoding="utf-8"), goreli


@pytest.mark.parametrize("metin", ["antep fıstıklı baklava", "antep fıstık ezmesi", "antep fıstığı ezmesi", "çam fıstıklı"])
def test_antep_cam_muafiyeti_yalniz_tam_bicimde_ezme_ve_turevler_yer_fistigi_icin_kacin(metin):
    """İnceleme ORTA-2: muafiyet yalnız 'antep/çam fıstığı' tam biçimine; ezme ve türevler yakalanır."""
    assert avoided_ingredients_in_text(metin, ["yer fıstığı", "fıstık"])


@pytest.mark.parametrize("metin", ["antep fıstığı", "antep fıstığı içi", "çam fıstığına"])
def test_antep_cam_fistigi_tam_bicimi_yer_fistigi_terimini_tetiklemez(metin):
    assert not avoided_ingredients_in_text(metin, ["yer fıstığı", "fıstık"])


# --- 26-5b: eskiden yakalanan bitişik/bileşik yazımlar (sağ-açık Kaçın düzeyi + bileşik alias) — xfail DEĞİL ---
def _kacin(alerji: str, metin: str) -> bool:
    from src.quality.food_constraints import resolve_food_constraints

    fc = resolve_food_constraints({"alerjiler": [alerji], "hastaliklar": []})
    return bool(avoided_ingredients_in_text(metin, fc.hard_avoid_ingredients, fc.etiket_onekleri))


@pytest.mark.parametrize(("alerji", "metin"), [
    ("Süt", "süttozu"), ("Süt", "sütkaymağı"), ("Süt", "sütlaç"), ("Süt", "fırın sütlaçlarından"), ("Süt", "sütlü nuriye"),
    ("Süt", "peynirsosu"), ("Süt", "yoğurtsosu"), ("Süt", "kremaşanti"), ("Süt", "süt tozu"), ("Süt", "sütkreması"), ("Süt", "lorpeyniri"), ("Gluten", "unkurabiyesi"),
    ("Yer fıstığı", "fıstıkezmesi"), ("Yer fıstığı", "fıstıkyağı"), ("Yer fıstığı", "fıstıklı baklava"), ("Yer fıstığı", "peanuts"),
    ("Gluten", "buğdayyağı"), ("Gluten", "soyasosu"), ("Gluten", "irmik helvası"), ("Gluten", "bulgur pilavı"),
    ("Gluten", "kuskus"), ("Gluten", "susamlı simit"),
    ("Susam", "susamyağı"), ("Susam", "tahin"), ("Susam", "susamlı simit"),
    ("Yumurta", "yumurtasarısı"), ("Yumurta", "mayonez"), ("Yumurta", "eggs"),
    ("Fındık", "fındıkezmesi"), ("Fındık", "hazelnuts"), ("Ceviz", "ceviztatlısı"), ("Ceviz", "walnuts"),
    ("Balık", "balıketi"), ("Badem", "almonds"), ("Çam fıstığı", "pine nuts"), ("Çam fıstığı", "antep fıstığı"),
])
def test_eskiden_yakalanan_bitisik_yazimlar_kacin_kalir(alerji, metin):
    assert _kacin(alerji, metin), (alerji, metin)


def test_sag_acik_etiket_ve_cesit_muafiyetleri_korunur():
    assert not _kacin("Yer fıstığı", "antep fıstığı")          # yer fıstığı için serbest (çapraz reaktivite varsayılmaz)
    assert not _kacin("Gluten", "glutensiz ekmek")             # grubun tanımlı etiketi muaf
    assert _kacin("Süt", "laktozsuz süt")                      # değişmez 2: laktozsuz süt hâlâ süttür


@pytest.mark.parametrize(("metin", "terim"), [
    ("bırakın dinlensin", "bira"), ("birazdan ekleyin", "bira"), ("mantık hatası", "mantı"), ("şirket menüsü", "sirke"),
    ("soyadı", "soya"), ("soyadi", "soya"), ("salamura", "salam"), ("dolmamış", "dolma"), ("arpacık soğan", "arpa"),
    ("sütun başlığı", "süt"), ("unsweetened", "un"), ("eggplant", "egg"),
])
def test_sag_acik_acik_istisnalar_yanlis_pozitif_vermez(metin, terim):
    """Her `_SAG_ACIK_ISTISNA` kaydı ve <4 harfli kök kuralı burada kilitli."""
    assert not eslesir(metin, terim)
    assert not avoided_ingredients_in_text(metin, [terim])


@pytest.mark.parametrize(("metin", "terim"), [
    ("birayı", "bira"), ("mantısı", "mantı"), ("sirkeli", "sirke"), ("soyası", "soya"), ("salamı", "salam"),
    ("dolması", "dolma"), ("arpa", "arpa"), ("soyada", "soya"), ("soyadan", "soya"),
])
def test_sag_acik_istisnalar_gercek_bicimleri_kacirmaz(metin, terim):
    assert eslesir(metin, terim)


def test_sag_acik_yokluk_eki_hala_yokluk():
    for metin, terim in (("sütsüz", "süt"), ("fıstıksız", "fıstık"), ("buğdaysız", "buğday"), ("glutensiz", "gluten")):
        assert not eslesir(metin, terim), metin


def test_yalin_etiketi_hard_avoid_listesine_sizmaz():
    """İnceleme 26-5b ORTA-1: iç 'fıstık (yalın)' etiketi kullanıcıya/LLM istemine giden listede olmamalı."""
    from src.quality.food_constraints import resolve_food_constraints

    fc = resolve_food_constraints({"alerjiler": ["Yer fıstığı"], "hastaliklar": []})
    assert "fıstık" in fc.hard_avoid_ingredients
    assert not any("yalın" in str(t) for t in fc.hard_avoid_ingredients)
    # Kanıt (provenans) etiketi taşır: yalnız eşleştirme muafiyeti için; kullanıcıya/istemlere gitmez.


def test_antep_muafiyeti_yalniz_saf_yer_fistigi_listesinde():
    from src.quality.food_constraints import resolve_food_constraints

    yer = resolve_food_constraints({"alerjiler": ["Yer fıstığı"], "hastaliklar": []})
    assert not avoided_ingredients_in_text("antep fıstığı", yer.hard_avoid_ingredients)
    assert avoided_ingredients_in_text("antep fıstıklı baklava", yer.hard_avoid_ingredients)
    cam = resolve_food_constraints({"alerjiler": ["Çam fıstığı"], "hastaliklar": []})
    assert avoided_ingredients_in_text("antep fıstığı", cam.hard_avoid_ingredients)  # eski davranış: gevşeme yok
    ikisi = resolve_food_constraints({"alerjiler": ["Yer fıstığı", "Çam fıstığı"], "hastaliklar": []})
    assert avoided_ingredients_in_text("antep fıstığı", ikisi.hard_avoid_ingredients)


# --- 26-5c: bileşik alias'lar SEVİYEDEN BAĞIMSIZ (Dikkat/teyit/intolerans/ilaç) ---
@pytest.mark.parametrize("metin", ["sütlaç", "fırın sütlaçlarından", "süttozu", "sütkaymağı", "sütkreması", "sutlac",
                                   "peynirsosu", "peynirtatlısı", "yoğurtsosu"])
def test_bilesik_yazim_dikkat_duzeyi_ilac_kuralinda_da_yakalanir(metin):
    from src.medical_knowledge.medication_rules import match_rules

    for ilac in ("levothyroxine", "ciprofloxacin"):
        eslesen = [m for m in match_rules([ilac], metin) if m["severity"] == "caution"]
        assert eslesen, (ilac, metin)


@pytest.mark.parametrize("metin", ["sütlaç", "süttozu", "kremaşanti", "peynirsosu", "yoğurtsosu", "buğdayyağı"])
def test_bilesik_yazim_intolerans_duzeyinde_yakalanir(metin):
    for grup in ("lactose_dairy", "gluten"):
        terimler = load_food_constraint_registry()["ingredient_groups"][grup]["aliases"]
        if avoided_ingredients_in_text(metin, terimler):
            break
    else:
        pytest.fail(metin)


def test_un_kurabiyesi_sut_alerjisinde_de_kacin():
    assert _kacin("Süt", "unkurabiyesi") and _kacin("Süt", "un kurabiyesi") and _kacin("Gluten", "unkurabiyesi")


def test_sag_acik_tum_seviyelerde_ve_kayit_yollarinda_sinirli():
    """26-5c Seçenek 3: sağ-açık eşleşme her seviyede (Dikkat/teyit/intolerans/ilaç dahil) açık; besin adı çıkarıcı ve
    profil çözümü gibi kayıt yolları sınırlı zincirde kalır."""
    assert eslesir("sakatatsosu", "sakatat")
    assert not eslesir("sakatatsosu", "sakatat", sag_acik=False)
    # <4 harfli kök yalnız yemek-adı soneki ile: "süttozu" evet, "sütun/unsweetened/eggplant" hayır.
    assert eslesir("süttozu", "süt") and eslesir("unhelvası", "un") and eslesir("eggs", "egg")
    for metin, terim in (("sütun", "süt"), ("unsweetened", "un"), ("eggplant", "egg"), ("unenriched", "un")):
        assert not eslesir(metin, terim), metin


@pytest.mark.parametrize(("metin", "terim"), [
    ("kapağı açmadan", "açma"), ("kapağı açmayın", "açma"), ("açmak", "açma"), ("açmaz", "açma"),
    ("pişirin", "pişi"), ("pişirme", "pişi"), ("dönerken", "döner"), ("dönerdi", "döner"), ("rakip", "rakı"),
    ("salmonella", "salmon"), ("hindistan cevizi", "hindi"), ("barbunya", "barbun"), ("kahverengi", "kahve"), ("elmas", "elma"), ("elmaslar", "elma"), ("birader", "bira"), ("baklava", "acı bakla"), ("bademcik", "badem"), ("demirhindi", "demir"), ("maltoz", "malt"),
])
def test_ortak_istisna_listesi_tum_seviyelerde_yanlis_pozitif_vermez(metin, terim):
    """26-5c Seçenek 3: istisna listesi tek kaynak (turkce_eslestirici._SAG_ACIK_ISTISNA); her kayıt testli."""
    assert not eslesir(metin, terim)
    assert not avoided_ingredients_in_text(metin, [terim])


@pytest.mark.parametrize(("metin", "terim"), [
    ("açması", "açma"), ("açmayı", "açma"), ("pişisi", "pişi"), ("dönerler", "döner"), ("rakıyı", "rakı"),
    ("somon", "somon"), ("hindi eti", "hindi"), ("barbun balığı", "barbun"), ("kahveyi", "kahve"), ("elmayı", "elma"), ("elması", "elma"), ("elmasını soyun", "elma"), ("dönerimiz", "döner"), ("acı baklayı", "acı bakla"), ("badem unu", "badem"), ("demiri", "demir"), ("malt", "malt"),
])
def test_ortak_istisna_listesi_gercek_bicimleri_kacirmaz(metin, terim):
    assert eslesir(metin, terim)
