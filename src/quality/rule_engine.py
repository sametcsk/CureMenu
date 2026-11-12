import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Dict, List

from src.quality.ingredient_catalog import (
    IngredientCatalog,
    IngredientMatch,
    normalize_catalog_text,
)
from src.messages import INTOLERANS_MESAJI
from src.quality.turkce_eslestirici import YALIN_ETIKETI, govde_deseni, normalize as turkce_normalize, terim_deseni
from src.quality.evidence import SafetyFinding
from src.rules.registry import load_food_constraint_registry, resolve_intolerances


_I_TABLOSU = str.maketrans({"ı": "i"})


@lru_cache(maxsize=65536)
def _normalize_str(value: str) -> str:
    """Saf: yalnız girdi str'ine bağlı (global/ayar okumaz). Sınırlı önbellek: kullanıcı metni de geçer."""
    folded = unicodedata.normalize("NFKD", value.casefold())
    without_marks = "".join(char for char in folded if not unicodedata.combining(char))
    return without_marks.translate(_I_TABLOSU)


_ONBELLEK_ESIGI = 256  # terim/takma ad kısadır; uzun kullanıcı metni önbelleği şişirmesin


def _normalize(value: str) -> str:
    metin = str(value or "")
    if len(metin) > _ONBELLEK_ESIGI:
        return _normalize_str.__wrapped__(metin)
    return _normalize_str(metin)


_NON_INGREDIENT_SUFFIX = re.compile(
    r"^\s*(?:urunu\s+)?(?:"
    r"icermez|icermeyen|bulunmaz|yok(?:tur)?|kullanilmadan|yerine|alerjisi?|"
    r"riski|risklidir|riskli(?:dir)?|onerilmez|onermiyorum|onermeyin|"
    r"tuketmeyin|tuketilmemeli|kacinin|uzak\s+durun|uygun\s+degil|sız|siz|suz|süz"
    r")"
)

_SHARED_ABSENCE_CLAIM = re.compile(
    r"\b(?:icermez|icermeyen|bulunmaz|yok(?:tur)?|kullanilmadan|eklenmeden)\b"
)
_POSITIVE_INGREDIENT_CLAIM = re.compile(
    r"\b(?:icerir|iceren|bulunur|kullanilir|eklenir)\b"
)


_ETIKET_ONEKLERI = ("glutensiz", "laktozsuz")  # "glütensiz" normalizasyonda buraya düşer
_ETIKET_KESICI = re.compile(r"\b(?:ve|veya|ile|ayrica)\b|[,;+/&]")


def _etiket_muafiyeti(before: str, safe_prefixes: tuple[str, ...]) -> bool:
    """Ürün etiketi ("glutensiz yulaf unu") alias'a bitişik olmasa da muaf tutulur.

    Muafiyet yalnızca etiketi `allowed_prefixes` içinde tanımlayan gruba açıktır ve
    etiket ile alias arasında ayraç bulunmamalıdır: "glutensiz makarna ve buğday unu"
    muaf sayılmaz. Gerekçe malzemenin kendisi değil, ürünün glutensiz etiketidir.
    """
    tanimli = {_normalize(prefix) for prefix in safe_prefixes}
    for etiket in _ETIKET_ONEKLERI:
        konum = before.rfind(etiket) if etiket in tanimli else -1
        if konum != -1 and not _ETIKET_KESICI.search(before[konum + len(etiket):]):
            return True
    return False


# Görev 54 (D-007): yokluk listesi üç durumlu. "var" = olumlu kullanım (engel), "yok" = terim yokluk listesinin üyesi,
# "belirsiz" = virgüllü listede çıplak ilk üye ve kapanış bağlacı yok ("Ciğer, soğan içermeyen"): olumlu da yokluk da
# okunabilir. Kaçın düzeyindeki çağıranlar belirsizi "Emin değilim"e çevirir; diğerleri eski davranışta (yok) kalır.
VAR, YOK, BELIRSIZ = "var", "yok", "belirsiz"
_LISTE_AYRACI = re.compile(r"\s*(?:,|\bve\b|\bveya\b|\bile\b|\bya da\b)\s*")
_KAPANIS_BAGLACI = re.compile(r"\b(?:ve|veya|ile|ya da)\b")
_SOL_UYE_KESICI = re.compile(r"[,;:()/\n]|\b(?:ve|veya|ile)\b")


@lru_cache(maxsize=1)
def _katalog() -> IngredientCatalog:
    return IngredientCatalog()


@lru_cache(maxsize=1)
def _bilinen_malzeme_adlari() -> frozenset[str]:
    """Veride geçen malzeme adları: besin haritası ∪ standart yemek malzemeleri (katalog ayrıca `_katalog()` ile sorulur)."""
    from src.quality.besin_karari import _json  # tembel: besin_karari bu modülü tembel içe aktarır
    from src.standart_yemek import yemekler

    adlar = {turkce_normalize(k) for k in _json("ingredient_nutrition_map.json") if not k.startswith("_")}
    adlar.update(turkce_normalize(m["ham_ad"]) for y in yemekler() for m in y.get("malzemeler") or ())
    return frozenset(adlar)


def _uye_sinifi(uye: str) -> str:
    """Liste üyesi: "cirak" (veride geçen malzeme adı), "belirsiz" (veride olmayan tek sözcük: fiil/sıfat/ek bilgi olabilir)
    ya da "var" (veride çözülmeyen çok sözcüklü ifade: yemek adı gibi, olumlu içerik sayılır).

    Tek sözcük yalnız katalog ∪ besin haritası ∪ standart yemek malzemelerinde geçiyorsa çıplaktır (Görev 54, O4)."""
    uye = uye.strip()
    if not uye:
        return "cirak"
    if len(uye.split()) == 1:
        bilinen = turkce_normalize(uye) in _bilinen_malzeme_adlari() or bool(_katalog().resolve_all(uye))
        return "cirak" if bilinen else "belirsiz"
    kalan = uye
    for eslesme in _katalog().resolve_all(uye):
        kalan = kalan.replace(_normalize(eslesme.matched_alias), " ")
    return "cirak" if not kalan.strip() else "var"


def _bulunma_eki_var(eslesen: str, needle: str) -> bool:
    """Eşleşen sözcük terim + "-lı/-li/-lu/-lü" mü ("fıstıklı"): ek bulunmayı söyler, yokluk listesinin üyesi olamaz."""
    son = needle.split()[-1] if needle.split() else ""
    sozcuk = eslesen.split()[-1] if eslesen.split() else ""
    return bool(son) and sozcuk.startswith(son) and re.match(r"l[iu]", sozcuk[len(son):]) is not None


def _liste_durumu(value: str, match: re.Match, needle: str) -> str:
    """Terim eşleşmesinin yokluk listesi içindeki durumu (VAR / YOK / BELIRSIZ). `value` normalize metindir.

    Virgülsüz liste eski davranışta kalır ("süt ve yumurta içermez" -> YOK). Virgüllü listede terimin yokluğu yalnız
    terim üyenin TAMAMIYSA (öncesinde/sonrasında başka sözcük yok), bulunma eki taşımıyorsa ve diğer üyeler çıplak
    malzeme adıysa kabul edilir; aksi VAR ("Kuzu böbrek, tuz eklenmeden", "fıstıklı kek, süt içermeyen").
    Kapanış bağlacı olmayan virgüllü liste BELIRSIZ'dir."""
    cumle = re.split(r"[.;:!?\n]", value[match.end():], maxsplit=1)[0][:160]
    yokluk = _SHARED_ABSENCE_CLAIM.search(cumle)
    if not yokluk:
        return VAR
    liste = cumle[:yokluk.start()]
    if _POSITIVE_INGREDIENT_CLAIM.search(liste):
        return VAR
    if _bulunma_eki_var(value[match.start():match.end()], needle):
        return VAR
    if "," not in liste:
        return YOK
    if _SOL_UYE_KESICI.split(value[:match.start()])[-1].strip():
        return VAR
    uyeler = _LISTE_AYRACI.split(liste)
    if uyeler[0].strip():
        return VAR
    siniflar = {_uye_sinifi(uye) for uye in uyeler[1:]}
    if "var" in siniflar:
        return VAR
    # Kapanış bağlacı yalnız son üyeden hemen önce sayılır: son virgülden sonraki parçada ("A, B ve C").
    kapanis = _KAPANIS_BAGLACI.search(liste.rsplit(",", 1)[-1]) is not None
    return YOK if kapanis and "belirsiz" not in siniflar else BELIRSIZ


# Ürün etiketi grubun her terimini muaf tutar; malzeme adı öneki ("badem", "yulaf", "mısır", "bitkisel")
# yalnız temel terimi: "badem sütü", "mısır unu" muaf; "yulaf bisküvi", "badem pesto", "mısır ekmeği" değil.
_URUN_ETIKETLERI = frozenset({"glutensiz", "laktozsuz", "vegan"})
# Önekin ürünün alternatif tabanını söylediği terimler ("pirinç yufkası", "hindistan cevizi kreması").
_ONEK_TABAN_TERIMLERI = frozenset({"sut", "un", "krema", "yufka", "tortilla", "protein tozu"})
# "bitkisel krema" sık sık kazein içerir: "bitkisel" yalnız süt ve protein tozunda muaf tutar.
_DAR_ONEKLER = {
    "bitkisel": frozenset({"sut", "protein tozu"}),
    # Görev 44 (G2): "hindistan cevizi" ceviz değildir; muafiyet yalnız tree_nut grubunun `allowed_prefixes`'indedir
    # (ceviz alerjisi grubu `walnut` muaf tutmaz -> Kaçın kalır). Hindistan cevizi için ayrı Dikkat kuralı var.
    "hindistan": frozenset({"ceviz"}),
}


def gecerli_onekler(term: str, safe_prefixes) -> tuple[str, ...]:
    terim = _normalize(term).strip()

    def gecerli(onek: str) -> bool:
        onek = _normalize(onek).strip()
        if onek in _URUN_ETIKETLERI:
            return True
        return terim in _DAR_ONEKLER.get(onek, _ONEK_TABAN_TERIMLERI)

    return tuple(p for p in safe_prefixes or () if gecerli(p))


def food_mention_state(
    text: str,
    term: str,
    *,
    safe_prefixes: tuple[str, ...] = (),
) -> str:
    """Terimin metindeki durumu: VAR (olumlu kullanım), BELIRSIZ (yokluk listesi okunamıyor) ya da YOK.

    Tüm eşleşmeler taranır: biri bile VAR ise VAR; yoksa biri BELIRSIZ ise BELIRSIZ."""
    value = _normalize(text)
    needle = _normalize(term).strip()
    if not needle:
        return YOK
    safe_prefixes = gecerli_onekler(term, safe_prefixes)
    sade_needle = needle.removesuffix(YALIN_ETIKETI)
    belirsiz = False

    pattern = terim_deseni(needle)
    for match in pattern.finditer(value):
        before = value[max(0, match.start() - 40):match.start()]
        # Önceki kelimenin "-siz"i başka bir şeyin yokluğudur ("yağsız süt", "şekersiz fıstık ezmesi"):
        # muafiyet yalnız grubun tanımlı etiketiyle (allowed_prefixes, ör. "glutensiz") verilir.
        if any(before.rstrip().endswith(f"{_normalize(prefix)} ".rstrip()) for prefix in safe_prefixes):
            continue
        if _etiket_muafiyeti(before, safe_prefixes):
            continue
        after = value[match.end():match.end() + 60]
        if not _NON_INGREDIENT_SUFFIX.match(after):
            durum = _liste_durumu(value, match, sade_needle)
            if durum == VAR:
                return VAR
            belirsiz = belirsiz or durum == BELIRSIZ
    return BELIRSIZ if belirsiz else YOK


def contains_positive_food_mention(
    text: str,
    term: str,
    *,
    safe_prefixes: tuple[str, ...] = (),
) -> bool:
    """Return true for ingredient use, not warnings or explicit absence.

    Belirsiz yokluk listesi burada False'tur (eski davranış); Kaçın düzeyi çağıranlar `food_mention_state` ile
    BELIRSIZ'i ayrıca ele alır."""
    return food_mention_state(text, term, safe_prefixes=safe_prefixes) == VAR


# Çekimle gelen YENİ profil eşleşmesinde, solundaki sözcükle başka bir besine dönüşen terimler (eski tam eşleşme etkilenmez):
# "hindistan cevizi alerjisi" çekimle "ceviz" (ceviz kuralı) sayılmaz; hindistan cevizi ayrı bir alerjidir.
_PROFIL_SOL_ISTISNA: dict[str, tuple[str, ...]] = {"ceviz": ("hindistan",)}


def _contains_profile_alias(
    value: str, aliases: list[str], karsi: tuple[list[str], ...] = (), *, cekim: bool = True,
) -> bool:
    """Profil değeri alias'ı çekimli biçimiyle de içeriyor mu (Görev 39)?

    1) Eski tam sözcük eşleşmesi HER ZAMAN geçerlidir (gevşeme yok). `cekim=False`: yalnız bu (alerji PARÇALARI için:
       bölücü bağlamı kopardığından "cevizi" parçası "hindistan" önekini göremez; çekim değer düzeyinde aranır).
    2) Çekimle gelen YENİ eşleşme: `turkce_eslestirici.terim_deseni(..., sag_acik=False)` (sınırlı ek zinciri, en çok 3 ek;
       sağ-açık DEĞİL — profilde yanlış eşleşme kullanıcıya yanlış alerji atar). `karsi` listelerindeki (diğer kurallar,
       grup/katalog alias'ları) daha uzun bir eşleşmenin İÇİNDE kalıyorsa sayılmaz: "yer fıstığı" bare "fıstık"
       (Antep/çam kuralı) ya da "hindistan cevizi alerjisi" "ceviz" olarak da eşleşip yanlış alerji atamasın."""
    normalized = _normalize(value)
    if any(
        re.search(rf"(?<![a-z0-9]){re.escape(_normalize(alias))}(?![a-z0-9])", normalized)
        for alias in aliases
        if _normalize(alias)
    ):
        return True
    if not cekim:
        return False
    metin = turkce_normalize(value)

    def aralik(liste) -> list[tuple[int, int]]:
        sonuc: list[tuple[int, int]] = []
        for alias in liste:
            anahtar = turkce_normalize(alias)
            if anahtar and anahtar[:3] in metin:  # ucuz ön süzgeç: kökün ilk harfleri metinde yoksa eşleşemez
                for m in terim_deseni(anahtar, False).finditer(metin):
                    onceki = metin[:m.start()].split()
                    if onceki and onceki[-1] in _PROFIL_SOL_ISTISNA.get(anahtar, ()):
                        continue
                    sonuc.append(m.span())
        return sonuc

    kendi = aralik(aliases)
    if not kendi:
        return False
    if not karsi:
        return True
    baskalari = [span for liste in karsi for span in aralik(liste)]
    return any(
        not any(ks <= bs and be <= ke and (ke - ks) > (be - bs) for ks, ke in baskalari)
        for bs, be in kendi
    )


_ALERJI_DOLGU = frozenset({
    "alerjisi", "alerjim", "alerji", "alerjik", "hassasiyeti", "hassasiyetim",
    "intoleransi", "intoleransim", "var", "yok",
})
_ALERJI_BAGLAC = frozenset({"ve", "ile"})
_ALERJI_AYRAC = re.compile(r"[,;/\-]")


@dataclass(frozen=True)
class AlerjiBolumu:
    """Tek alerji bölücünün çıktısı (P0-3a).

    `parcalar` aranacak iğnelerdir (özgün yazım). `taninan` registry veya katalogda tam
    karşılığı olan parçalardır; yalnız bunlar katalogdan çözülür. `taninmayan` doluysa değer
    kısmen çözülemez: çözücü onu `unresolved`'a alır (422), tanınan parçalar yine kısıtlanır.
    """
    parcalar: tuple[str, ...]
    taninan: tuple[str, ...]
    taninmayan: tuple[str, ...]


def _alerji_alias_anahtari(registry: dict[str, Any], catalog: IngredientCatalog) -> tuple[str, ...]:
    """Alerji alanında tanınan yazımlar: alerji kuralı + çapraz alan + grup alias'ları + katalog."""
    aliaslar: set[str] = set()
    for rule in registry["profile_rules"]:
        if rule["profile_field"] == "alerjiler":
            aliaslar.update(rule["profile_aliases"])
        aliaslar.update(rule["cross_field_aliases"].get("alerjiler", ()))
    for group in registry["ingredient_groups"].values():
        aliaslar.update(group["aliases"])
    aliaslar.update(normalized for normalized, _display, _ingredient in catalog._aliases)
    return tuple(sorted(aliaslar))


@lru_cache(maxsize=8)
def _alerji_desenleri(anahtar: tuple[str, ...]) -> tuple[re.Pattern[str], ...]:
    normalized = sorted({normalize_catalog_text(alias) for alias in anahtar} - {""})
    return tuple(re.compile(govde_deseni(alias, False)) for alias in normalized)


@lru_cache(maxsize=4096)
def _alerji_bol(value: str, anahtar: tuple[str, ...]) -> AlerjiBolumu:
    desenler = _alerji_desenleri(anahtar)

    def tanindi(kelimeler: list[str]) -> bool:
        metin = normalize_catalog_text(" ".join(kelimeler))
        return any(desen.fullmatch(metin) for desen in desenler)

    parcalar: list[str] = []
    taninan: list[str] = []
    taninmayan: list[str] = []

    def oblek(kelimeler: list[str]) -> None:
        # En uzun tam eşleşme: "yer fıstığı susam" -> ["yer fıstığı", "susam"].
        bulunan: list[str] = []
        eksik: list[str] = []
        i = 0
        while i < len(kelimeler):
            for j in range(len(kelimeler), i, -1):
                if tanindi(kelimeler[i:j]):
                    bulunan.append(" ".join(kelimeler[i:j]))
                    i = j
                    break
            else:
                eksik.append(kelimeler[i])
                i += 1
        if eksik and not bulunan and len(kelimeler) > 1:
            parcalar.append(" ".join(kelimeler))  # tamamen tanınmayan öbek özgün haliyle de aranır
        parcalar.extend(bulunan + eksik)
        taninan.extend(bulunan)
        taninmayan.extend(eksik)

    for kisim in _ALERJI_AYRAC.split(value):
        kelimeler: list[str] = []
        for kelime in kisim.split():
            anahtar_kelime = _normalize(kelime)
            if anahtar_kelime in _ALERJI_BAGLAC:
                oblek(kelimeler)
                kelimeler = []
            elif anahtar_kelime not in _ALERJI_DOLGU:
                kelimeler.append(kelime)
        if kelimeler:
            oblek(kelimeler)

    def tekil(degerler: list[str]) -> tuple[str, ...]:
        ilk: dict[str, str] = {}
        for deger in degerler:
            ilk.setdefault(_normalize(deger), deger)
        return tuple(ilk.values())

    return AlerjiBolumu(tekil(parcalar), tekil(taninan), tekil(taninmayan))


def alerji_bol(value: str, registry: dict[str, Any], catalog: IngredientCatalog) -> AlerjiBolumu:
    """TEK alerji bölücü: "Fındık ve ceviz alerjim var" -> ["Fındık", "ceviz"].

    Dolgu kelimeler soyulur, ayraçlarda (, ; / -) ve bağlaçlarda (ve, ile) bölünür. Boşlukla
    yan yana yazılmış kelimeler YALNIZ her parça registry veya katalog alias'ıyla (Türkçe ek
    deseniyle) tam eşleşiyorsa ayrılır; çok kelimeli alias bölünmez ("antep fıstığı", "yer
    fıstığı"). Tanınmayan kelime iğne olarak yine aranır ama değeri `unresolved` yapar:
    kısmi çözümle devam edilmez ("fındık susam" -> susam tanınmıyor -> 422).
    """
    return _alerji_bol(str(value or ""), _alerji_alias_anahtari(registry, catalog))


@dataclass(frozen=True)
class KuralEslesmesi:
    """Profilin eşleştiği registry kuralı; değerler mesajda gösterilen yazımdır.

    `alan` değerlerin geldiği profil alanıdır; kuralın kendi alanından farklıysa eşleşme
    `cross_field_aliases` üzerindendir ve `cross_field_message` ile konuşur.
    """
    kural: dict[str, Any]
    profil_degerleri: tuple[str, ...]
    alan: str

    @property
    def capraz(self) -> bool:
        return self.alan != self.kural["profile_field"]

    @property
    def mesaj(self) -> str:
        sablon = self.kural["cross_field_message"] if self.capraz else self.kural["message"]
        return sablon.format(profile=self.profil_degerleri[0])


@dataclass(frozen=True)
class IgneCozumu:
    """Alerji değerinden çıkan iğne. Kurala bağlı değilse katalog karşılığı taşır."""
    metin: str
    kaynak: str
    kurala_bagli: bool
    katalog: tuple[IngredientMatch, ...]


@dataclass(frozen=True)
class ProfilCozumu:
    kurallar: tuple[KuralEslesmesi, ...]
    igneler: tuple[IgneCozumu, ...]
    eslesen_degerler: frozenset[str]  # doğrudan ya da iğnesiyle bir kurala eşleşen profil değerleri
    # değer -> tanınmayan kelimeler (tek bölücü); dolu değer unresolved olur (P0-3a)
    taninmayan: tuple[tuple[str, tuple[str, ...]], ...] = ()


def cozumle_profil(
    profile: Dict[str, Any],
    *,
    registry: dict[str, Any] | None = None,
    catalog: IngredientCatalog | None = None,
) -> ProfilCozumu:
    """Profil -> registry kural eşleşmeleri + alerji iğneleri (tek çözücü).

    `check_rules` ve `resolve_food_constraints` aynı eşleşmeyi buradan alır. Alerji
    kuralları özgün metin ile normalize iğnelerin birleşimiyle eşleşir; iğne yalnız
    özgün metin kurala eşleşmediğinde eklenir, böylece mevcut eşleşme ve mesaj değişmez.
    Alerji değerleri yalnız `alerji_bol` ile bölünür (ikinci bir bölme yolu yok).
    """
    registry = registry or load_food_constraint_registry()
    catalog = catalog or IngredientCatalog()
    bolumler = {str(value): alerji_bol(str(value), registry, catalog) for value in profile.get("alerjiler") or []}
    alerji_igneleri = {value: list(bolum.parcalar) for value, bolum in bolumler.items()}
    kurallar: list[KuralEslesmesi] = []
    eslesen: set[str] = set()
    alerji_aliaslari: list[list[str]] = []
    alan_aliaslari: dict[str, list[list[str]]] = {}
    for rule in registry["profile_rules"]:
        for alan, aliases in [(rule["profile_field"], rule["profile_aliases"]), *rule["cross_field_aliases"].items()]:
            alan_aliaslari.setdefault(alan, []).append(aliases)

    gida_aliaslari = [
        [a for a in grup["aliases"] if " " in a] for grup in registry["ingredient_groups"].values()
    ] + [[display for _n, display, _i in catalog._aliases if " " in display]]

    def karsi_listeler(alan: str, aliases: list[str]) -> tuple[list[str], ...]:
        digerleri = tuple(liste for liste in alan_aliaslari.get(alan, ()) if liste is not aliases)
        return digerleri + tuple(gida_aliaslari) if alan == "alerjiler" else digerleri

    for rule in registry["profile_rules"]:
        hedefler = [(rule["profile_field"], rule["profile_aliases"]), *rule["cross_field_aliases"].items()]
        for alan, aliases in hedefler:
            karsi = karsi_listeler(alan, aliases)
            degerler = [
                str(value) for value in profile.get(alan) or []
                if _contains_profile_alias(str(value), aliases, karsi)
            ]
            eslesen.update(degerler)
            if alan == "alerjiler":
                alerji_aliaslari.append(aliases)
                ek: list[str] = []
                for value, igneler in alerji_igneleri.items():
                    if _contains_profile_alias(value, aliases, karsi):
                        continue
                    bulunan = [igne for igne in igneler if _contains_profile_alias(igne, aliases, karsi, cekim=False)]
                    if bulunan:
                        eslesen.add(value)
                        ek.extend(bulunan)
                degerler.extend(dict.fromkeys(ek))
            if degerler:
                kurallar.append(KuralEslesmesi(rule, tuple(degerler), alan))

    configured = {
        _normalize(deger) for eslesme in kurallar if eslesme.alan == "alerjiler"
        for deger in eslesme.profil_degerleri
    }
    igne_cozumleri: list[IgneCozumu] = []
    for value, igneler in alerji_igneleri.items():
        taninan = {_normalize(parca) for parca in bolumler[value].taninan}
        for igne in igneler:
            bagli = _normalize(igne) in configured or any(
                _contains_profile_alias(igne, aliases, cekim=False) for aliases in alerji_aliaslari
            )
            # Yalnız tanınan parça katalogdan çözülür: kısmi eşleşmeyle yasak terim uydurulmaz.
            katalog = () if bagli or _normalize(igne) not in taninan else tuple(catalog.resolve_all(igne))
            igne_cozumleri.append(IgneCozumu(igne, value, bagli, katalog))
    taninmayan = tuple((value, bolum.taninmayan) for value, bolum in bolumler.items() if bolum.taninmayan)
    return ProfilCozumu(tuple(kurallar), tuple(igne_cozumleri), frozenset(eslesen), taninmayan)


def _grup_terimleri(group: dict[str, list[str]]) -> list[str]:
    """Grubun aranan terimleri: alias'lar + tür belirtmeyen yalın terimler (Görev 26-5)."""
    return [*(group.get("aliases") or []), *(group.get("tur_belirsiz_aliases") or [])]


def _group_matches(texts: list[str], group: dict[str, list[str]]) -> bool:
    safe_prefixes = tuple(group.get("allowed_prefixes") or [])
    return any(
        contains_positive_food_mention(text, alias, safe_prefixes=safe_prefixes)
        for text in texts
        for alias in _grup_terimleri(group)
    )


def _group_evidence(texts: list[str], group: dict[str, list[str]]) -> list[tuple[str, str]]:
    safe_prefixes = tuple(group.get("allowed_prefixes") or [])
    evidence: list[tuple[str, str]] = []
    for text in texts:
        for alias in _grup_terimleri(group):
            if contains_positive_food_mention(text, alias, safe_prefixes=safe_prefixes):
                evidence.append((str(text).strip(), str(alias).replace(" (yalın)", "").strip()))
    return evidence


def _group_belirsiz(texts: list[str], group: dict[str, list[str]]) -> str:
    """Grubun yokluk listesi okunamayan ilk terimi ("" yoksa)."""
    safe_prefixes = tuple(group.get("allowed_prefixes") or [])
    for text in texts:
        for alias in _grup_terimleri(group):
            if food_mention_state(text, alias, safe_prefixes=safe_prefixes) == BELIRSIZ:
                return str(alias).replace(" (yalın)", "").strip()
    return ""


def _catalog_belirsiz(catalog: IngredientCatalog, texts: list[str], conditions: list[dict[str, Any]],
                      safe_prefixes: tuple[str, ...]) -> str:
    """Katalog koşuluna uyan malzemelerden yokluk listesi okunamayan ilk alias ("" yoksa)."""
    if not conditions:
        return ""
    for text in texts:
        for match in catalog.resolve_all(text):
            if (_catalog_condition_matches(match.ingredient, conditions)
                    and food_mention_state(match.raw_value, match.matched_alias, safe_prefixes=safe_prefixes) == BELIRSIZ):
                return match.matched_alias
    return ""


def _finding(
    *,
    restriction_type: str,
    restriction_identifier: str,
    evidence_level: str,
    evidence_source: str,
    explanation: str,
    matched_ingredient: str = "",
    matched_catalog_entry: str = "",
    input_span: str = "",
    confidence: float = 0.0,
) -> dict[str, Any]:
    return SafetyFinding(
        restriction_type=restriction_type,
        restriction_identifier=restriction_identifier,
        evidence_level=evidence_level,
        evidence_source=evidence_source,
        matched_ingredient=matched_ingredient,
        matched_catalog_entry=matched_catalog_entry,
        input_span=input_span,
        explanation=explanation,
        confidence=confidence,
        new_evidence_this_turn=bool(
            matched_ingredient
            and evidence_source not in {"", "legacy_or_unspecified", "profile_review_policy"}
        ),
    ).persisted()


def _catalog_condition_matches(
    ingredient: dict[str, Any],
    conditions: list[dict[str, Any]],
) -> bool:
    if not conditions:
        return False

    for condition in conditions:
        actual = ingredient.get(condition["field"])
        expected = condition["value"]
        if condition["operator"] == "contains":
            if not isinstance(actual, list) or expected not in actual:
                return False
        elif actual != expected:
            return False
    return True


def _positive_catalog_matches(
    catalog: IngredientCatalog,
    texts: list[str],
) -> list[IngredientMatch]:
    matches: list[IngredientMatch] = []
    for text in texts:
        for match in catalog.resolve_all(text):
            if contains_positive_food_mention(text, match.matched_alias):
                matches.append(match)
    return matches


class RuleEngine:
    """Apply deterministic, data-driven profile constraints to food content."""

    def check_rules(
        self,
        profile: Dict[str, Any],
        meal: str,
        ingredients: List[str],
        *,
        structured_ingredients: bool = False,
    ) -> Dict[str, Any]:
        found_risks: list[str] = []
        found_warnings: list[str] = []
        matched_rules: list[str] = []
        matched_groups: set[str] = set()
        evidence_findings: list[dict[str, Any]] = []
        risk_score = 0.0
        texts = [meal or "", *(ingredients or [])]

        registry = load_food_constraint_registry()
        catalog = IngredientCatalog()
        catalog_matches = _positive_catalog_matches(catalog, texts)
        groups = registry["ingredient_groups"]
        cozum = cozumle_profil(profile, registry=registry, catalog=catalog)

        unknown_ingredients: list[str] = []
        belirsiz_kacin: list[str] = []
        if structured_ingredients:
            for ingredient in ingredients or []:
                ingredient_text = str(ingredient).strip()
                if not ingredient_text:
                    continue
                if _positive_catalog_matches(catalog, [ingredient_text]):
                    continue
                unknown_ingredients.append(ingredient_text)
                found_warnings.append(
                    registry["unknown_ingredient_message"].format(
                        ingredient=ingredient_text
                    )
                )
                risk_score = max(risk_score, 0.2)

        for eslesme in cozum.kurallar:
            rule = eslesme.kural
            matching_profiles = list(eslesme.profil_degerleri)
            ingredient_group = rule.get("ingredient_group")
            catalog_conditions = rule.get("catalog_conditions") or []
            # Katalog yolu da grubun `allowed_prefixes` muafiyetine tabidir: "mısır ekmeği"
            # serbest metin yolunda muafken katalog yolunda tetiklerse iki yol ayrışır.
            group_safe_prefixes = (
                tuple(groups[ingredient_group].get("allowed_prefixes") or [])
                if ingredient_group else ()
            )
            catalog_rule_matches = [
                match for match in catalog_matches
                if _catalog_condition_matches(match.ingredient, catalog_conditions)
                and contains_positive_food_mention(
                    match.raw_value, match.matched_alias, safe_prefixes=group_safe_prefixes
                )
            ] if catalog_conditions else []
            group_matches = _group_evidence(texts, groups[ingredient_group]) if ingredient_group else []
            triggered = bool(rule.get("always_review") or catalog_rule_matches or group_matches)
            if not triggered:
                if rule["outcome"] == "block":
                    # Görev 54: Kaçın kuralında yokluk listesi okunamıyorsa serbest değil, "Emin değilim".
                    terim = _group_belirsiz(texts, groups[ingredient_group]) if ingredient_group else ""
                    terim = terim or _catalog_belirsiz(catalog, texts, catalog_conditions, group_safe_prefixes)
                    if terim:
                        belirsiz_kacin.append(terim)
                evidence_level = "CLEAR" if structured_ingredients and not unknown_ingredients else "UNKNOWN"
                evidence_findings.extend(
                    _finding(
                        restriction_type="allergy" if eslesme.alan == "alerjiler" else "disease",
                        restriction_identifier=profile_value,
                        evidence_level=evidence_level,
                        evidence_source="structured_ingredients" if evidence_level == "CLEAR" else "missing_or_unverified_ingredients",
                        explanation=(
                            "Yapılandırılmış içerikte bu kısıtla eşleşme bulunmadı."
                            if evidence_level == "CLEAR"
                            else "İçerik verisi bu kısıt için kesin eşleşme kararı vermeye yeterli değil."
                        ),
                        confidence=0.9 if evidence_level == "CLEAR" else 0.25,
                    )
                    for profile_value in matching_profiles
                )
                continue

            message = eslesme.mesaj
            matched_rules.append(rule["rule_id"])
            if ingredient_group and (catalog_rule_matches or group_matches):
                # Yalnız gerçek içerik kanıtı grubu "karşılanmış" sayar; always_review (kanıtsız) tetik
                # intolerans uyarısını bastırmaz.
                matched_groups.add(ingredient_group)
            if catalog_rule_matches:
                matched_ingredient = catalog_rule_matches[0].canonical_name
                matched_catalog_entry = catalog_rule_matches[0].canonical_name
                input_span = catalog_rule_matches[0].matched_alias
                evidence_level = "CONFIRMED"
                evidence_source = "ingredient_catalog"
                confidence = 1.0
            elif group_matches:
                matched_ingredient = group_matches[0][1]
                matched_catalog_entry = ""
                input_span = group_matches[0][1]
                evidence_level = "CONFIRMED"
                evidence_source = "explicit_input"
                confidence = 0.95
            else:
                matched_ingredient = matched_catalog_entry = input_span = ""
                evidence_level = "UNKNOWN"
                evidence_source = "profile_review_policy"
                confidence = 0.25
            evidence_findings.extend(
                _finding(
                    restriction_type="allergy" if eslesme.alan == "alerjiler" else "disease",
                    restriction_identifier=profile_value,
                    evidence_level=evidence_level,
                    evidence_source=evidence_source,
                    matched_ingredient=matched_ingredient,
                    matched_catalog_entry=matched_catalog_entry,
                    input_span=input_span,
                    explanation=message,
                    confidence=confidence,
                )
                for profile_value in matching_profiles
            )
            if rule["outcome"] == "block":
                found_risks.append(message)
                risk_score = 1.0
            else:
                found_warnings.append(message)
                risk_score = max(risk_score, 0.4)

        # Görev 19: intolerans yalnız Dikkat üretir (alerji/Kaçın yoluna girmez). Aynı kural alerjiyle
        # zaten tetiklendiyse alerji kazanır ve intolerans uyarısı eklenmez.
        # Görev 20: seçim listesi id'leri bir malzeme grubuna bağlıdır; aynı grup bir alerji/hastalık
        # kuralıyla zaten tetiklendiyse (en sıkı karar) tek uyarı: intolerans uyarısı eklenmez.
        secenekler, _ = resolve_intolerances(profile.get("intoleranslar"))
        for secenek in secenekler:
            for grup in secenek["ingredient_groups"]:
                if grup in matched_groups:
                    continue
                if not _group_evidence(texts, groups[grup]):
                    if secenek.get("seviye") == "kacin" and (terim := _group_belirsiz(texts, groups[grup])):
                        belirsiz_kacin.append(terim)  # Görev 54 (O6): Kaçın seviyeli intoleransta okunamayan yokluk listesi
                    continue
                mesaj = INTOLERANS_MESAJI.format(malzeme=secenek["etiket"].casefold())
                if secenek.get("seviye") == "kacin":
                    # Görev 44: kalıtsal/genel fruktoz — liste içindeki besin Kaçın (menü/tarif reddedilir).
                    found_risks.append(mesaj)
                    risk_score = 1.0
                else:
                    found_warnings.append(f"{mesaj} {secenek['uyari']}" if secenek.get("uyari") else mesaj)
                    risk_score = max(risk_score, 0.4)

        for allergy_text in dict.fromkeys(igne.metin for igne in cozum.igneler if not igne.kurala_bagli):
            matches = [text for text in texts if contains_positive_food_mention(text, allergy_text)]
            if matches:
                found_risks.append(f"Alerji riski (Kesin İhlal): {allergy_text}")
                risk_score = 1.0
                evidence_findings.append(_finding(
                    restriction_type="allergy",
                    restriction_identifier=allergy_text,
                    evidence_level="CONFIRMED",
                    evidence_source="explicit_input",
                    matched_ingredient=allergy_text,
                    input_span=allergy_text,
                    explanation=f"Alerji riski (Kesin İhlal): {allergy_text}",
                    confidence=0.95,
                ))
            else:
                if any(food_mention_state(text, allergy_text) == BELIRSIZ for text in texts):
                    belirsiz_kacin.append(allergy_text)
                evidence_level = "CLEAR" if structured_ingredients and not unknown_ingredients else "UNKNOWN"
                evidence_findings.append(_finding(
                    restriction_type="allergy",
                    restriction_identifier=allergy_text,
                    evidence_level=evidence_level,
                    evidence_source="structured_ingredients" if evidence_level == "CLEAR" else "missing_or_unverified_ingredients",
                    explanation=(
                        "Yapılandırılmış içerikte bu alerjenle eşleşme bulunmadı."
                        if evidence_level == "CLEAR"
                        else "Alerjen profilde kayıtlı, ancak incelenen içerikte bulunduğuna dair kanıt yok. Etiket doğrulaması gerekebilir."
                    ),
                    confidence=0.9 if evidence_level == "CLEAR" else 0.2,
                ))

        return {
            "found_risks": list(dict.fromkeys(found_risks)),
            "found_warnings": list(dict.fromkeys(found_warnings)),
            "medical_risk_score": risk_score,
            "matched_rules": list(dict.fromkeys(matched_rules)),
            "registry_version": registry["version"],
            "catalog_version": catalog.version,
            "catalog_matches": list(
                dict.fromkeys(match.canonical_name for match in catalog_matches)
            ),
            "unknown_ingredients": list(dict.fromkeys(unknown_ingredients)),
            "belirsiz_kacin": list(dict.fromkeys(belirsiz_kacin)),
            "evidence_findings": evidence_findings,
            "confirmed_conflicts": [
                finding for finding in evidence_findings
                if finding["evidence_level"] == "CONFIRMED"
                and finding["explanation"] in found_risks
            ],
        }


def profile_hard_avoid_ingredients(profile: Dict[str, Any]) -> List[str]:
    """Deterministic hard-avoid FOOD/ingredient terms for a profile.

    Thin wrapper over the central food-constraint layer so there is a single source
    of truth. Raw disease names are never returned; allergy strings yield only the
    registry/catalog terms they resolve to, never the raw text itself.
    """
    from src.quality.food_constraints import resolve_food_constraints  # lazy: avoid import cycle

    return list(resolve_food_constraints(profile).hard_avoid_ingredients)
