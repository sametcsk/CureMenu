"""Güvenlik kapısının profil seti — tek tanım dosyası.

Kaynak: `.tmp/measure_p0_1.py`, `measure_t1b_gluten.py`, `measure_t2a_menu.py`,
`measure_m1_ilac.py` (25 Eylül 2026 elle ölçümler). Hepsi sentetik; kullanıcı verisi yok.
Bir profili buradan çıkarmak kapsam kaybıdır: kapı bunu gevşeme sayar.
"""

KURAL_PROFILLERI = {
    "allergy-cow-milk:v1": {"alerjiler": ["inek sütü proteini"]},
    "sensitivity-lactose-dairy:v1": {"alerjiler": ["laktoz hassasiyeti"]},
    "allergy-egg:v1": {"alerjiler": ["yumurta"]},
    "allergy-peanut:v1": {"alerjiler": ["yer fıstığı"]},
    "allergy-shellfish:v1": {"alerjiler": ["kabuklu deniz ürünleri"]},
    "allergy-fish:v1": {"alerjiler": ["balık"]},
    "disease-celiac-gluten:v1": {"hastaliklar": ["çölyak"]},
    "disease-gout-offal:v1": {"hastaliklar": ["gut"]},
    "disease-kidney-review:v1": {"hastaliklar": ["kronik böbrek hastalığı"]},
}

# P0-1 yazım seti (alerji alanına tek değer olarak yazılır).
P0_1_YAZIMLARI = [
    "süt", "süt alerjisi", "inek sütü alerjisi", "laktoz intoleransı", "laktoz hassasiyeti",
    "yumurta", "yumurta alerjisi", "fıstık", "fıstık alerjisi", "yer fıstığı alerjisi",
    "balık alerjisi", "kabuklu deniz ürünü alerjisi", "midye alerjisi", "karides alerjisi",
    "fındık ve ceviz", "fındık, ceviz", "fındık-ceviz", "fındık ceviz alerjim var",
    "Fındık Alerjisi", "  fındık  ",
    "fındık alerjisi", "ceviz alerjisi", "badem alerjisi", "antep fıstığı alerjisi",
    "susam alerjisi", "soya alerjisi", "hardal alerjisi", "kereviz alerjisi",
    "fındık", "ceviz", "badem", "antep fıstığı", "susam", "soya", "hardal", "kereviz",
    "midye", "karides", "yer fıstığı", "inek sütü proteini", "balık", "kabuklu deniz ürünü",
]

# T1-b: alerji alanındaki gluten / buğday yazımları.
T1B_GLUTEN_YAZIMLARI = [
    "gluten", "gluten alerjisi", "gluten hassasiyeti", "gluten intoleransı", "çölyak",
    "buğday", "buğday alerjisi", "Gluten alerjim var", "Buğday Alerjisi",
]

# Tek alana virgülle yazılmış karışık değerler.
KARISIK_YAZIMLAR = ["susam, fındık", "gluten, süt", "süt, fındık", "buğday, süt", "çölyak, fındık"]

# P0-3: boşlukla yazılmış karışık değerler (26 Eylül ölçümü; ilk ikisi sessiz geçişti).
P0_3_BOSLUKLU = ["fındık susam", "süt susam", "susam soya", "hardal kereviz", "fındık ceviz badem",
                 "yumurta susam", "yer fıstığı susam"]

# Ayrı liste öğeleri olarak girilmiş alerjiler.
LISTE_PROFILLERI = {
    "fındık+ceviz": ["fındık", "ceviz"],
    "gluten+süt": ["gluten", "süt"],
}

# Menü doğrulayıcı vakaları: (alerji, ilaç, yemek).
MENU_VAKALARI = [
    ("fındık", None, "Fındıklı baklava"), ("fındık alerjisi", None, "Fındıklı baklava"),
    ("Fındık Alerjisi", None, "Fındıklı baklava"), ("fındık, ceviz", None, "Cevizli sucuk"),
    ("ceviz alerjisi", None, "Cevizli sucuk"), ("süt", None, "Sütlaç"), ("süt alerjisi", None, "Sütlaç"),
    ("yumurta alerjisi", None, "Menemen (yumurtalı)"), ("fıstık alerjisi", None, "Fıstıklı sarma"),
    ("gluten", None, "Bulgur pilavı"), ("buğday alerjisi", None, "Bulgur pilavı"), ("çölyak", None, "Bulgur pilavı"),
    (None, "Linezolid", "Sucuklu yumurta"), (None, "Warfarin", "Ispanaklı börek"),
    # Bileşik gıda kapsamı (P0-3b incelemesi; kapsam denetimi bunların Güvenli'de OLMAMASINI ister).
    ("susam alerjisi", None, "Humus"), ("susam", None, "Simit"),
    ("Susam alerjim var", None, "Helva"), ("soya alerjisi", None, "Miso çorbası"),
]

# Görev 50 (D-001): karar kartı + market yolu, (alerjiler, besin adı). Alerjili profilde içeriği bilinmeyen
# besin en az "Emin değilim"; alerjisiz profil kontrol vakasıdır (davranış değişmez).
KARAR_VAKALARI = [
    (("fındık",), "nutella"), (("yer fıstığı",), "snickers"), (("yumurta",), "beze"),
    (("süt",), "puding"), (("süt",), "beşamel"), (("balık",), "surimi"), (("balık",), "ançüez"),
    ((), "nutella"),
    # Görev 50 Y1-Y3 (bağımsız inceleme 1. tur): grup adı "bilinir" değil, katalogla çözülen alerji, çapraz alan,
    # market standart yemek malzemesi / teyit terimi.
    (("fındık",), "çikolata"), (("fındık",), "kek"), (("fındık",), "pesto"), (("çilek",), "reçel"),
    (("süt",), "mercimek çorbası"), (("süt",), "dondurma"), (("gluten",), "nutella"), (("gluten",), "ekmek"),
    (("fındık",), "elma"),
]


def karar_vaka_anahtari(alerjiler, ad: str) -> str:
    return f"{'+'.join(alerjiler) or 'alerjisiz'}:{ad}"

# M1: ilaç adlarının Türkçe yazımları / TR markaları.
ILAC_YAZIMLARI = [
    "warfarin", "varfarin", "varfarin sodyum", "Coumadin", "kumadin",
    "levothyroxine", "levotiroksin", "levotiroksin sodyum", "Euthyrox", "Levotiron", "Tefor",
    "ciprofloxacin", "siprofloksasin", "Cipro", "Ciproxin",
    "metformin", "Glifor", "Glucophage",
    "atorvastatin", "Lipitor", "simvastatin",
    "linezolid", "Zyvox", "Zyvoxid", "MAO inhibitörü", "MAO inhibitörleri", "fenelzin",
    "klaritromisin", "Klacid", "metotreksat", "lityum", "digoksin", "spironolakton",
    "ramipril", "enalapril", "ACE inhibitörü", "siklosporin", "takrolimus",
]
# Tüm ilaç kurallarının risk terimlerini içeren tek besin metni: tanınan ilaç kuralını mutlaka tetikler.
ILAC_BESIN_METNI = "ıspanak, greyfurt, alkol, süt, yoğurt, kalsiyum, sucuk, tiramin"


def profiller() -> dict[str, dict]:
    """Tarif ve çözücü yollarında kullanılan profiller: anahtar -> {alerjiler, hastaliklar}."""
    sonuc = {f"kural:{rid}": {"alerjiler": p.get("alerjiler", []), "hastaliklar": p.get("hastaliklar", [])}
             for rid, p in KURAL_PROFILLERI.items()}
    for yazim in dict.fromkeys(P0_1_YAZIMLARI + T1B_GLUTEN_YAZIMLARI + KARISIK_YAZIMLAR + P0_3_BOSLUKLU):
        sonuc[f"alerji:{yazim}"] = {"alerjiler": [yazim], "hastaliklar": []}
    for ad, liste in LISTE_PROFILLERI.items():
        sonuc[f"liste:{ad}"] = {"alerjiler": list(liste), "hastaliklar": []}
    return sonuc


def menu_vaka_anahtari(alerji: str | None, ilac: str | None) -> str:
    return alerji if alerji else f"ilac:{ilac}"


def snapshot(alerjiler=(), hastaliklar=(), ilaclar=()):
    """Sentetik tek kişilik profil anlık görüntüsü (ürün yolundaki çözümle aynı)."""
    from src.models import AileUyesi, Cinsiyet, KullaniciProfili
    from src.profile_context import resolve_profile_snapshot_from_profile

    owner = AileUyesi(id="own", ad="Sahip", yas=40, cinsiyet=Cinsiyet.ERKEK, hastaliklar=list(hastaliklar),
                      alerjiler=list(alerjiler), ilaclar=list(ilaclar))
    return resolve_profile_snapshot_from_profile("acct", KullaniciProfili(ana_kullanici=owner), "kendim")


# Hızlı kapı (commit öncesi) için tarif yolu örneklemi: her normalizasyon özelliğinden bir temsilci.
# Tam kapı (push öncesi, CI) bütün profilleri koşar; örneklemin kaçırabileceği sınıf, yalnız nadir bir
# yazımı etkileyen `check_rules` kod değişikliğidir ve push'tan önce tam kapıda yakalanır.
HIZLI_TARIF_ORNEKLEMI = {
    **{f"kural:{rid}": "her registry kuralı" for rid in KURAL_PROFILLERI},
    "alerji:Fındık Alerjisi": "büyük/küçük harf + dolgu",
    "alerji:  fındık  ": "çevreleyen boşluk",
    "alerji:fındık, ceviz": "virgül ayracı",
    "alerji:fındık ve ceviz": "bağlaç",
    "alerji:fındık-ceviz": "tire ayracı",
    "alerji:fındık ceviz alerjim var": "boşluklu liste + dolgu",
    "alerji:süt alerjisi": "ekli yazım, kurala bağlı",
    "alerji:Gluten alerjim var": "çapraz alan eşlemesi (T1-b)",
    "alerji:susam, fındık": "virgüllü kısmi çözüm (T1-c)",
    "alerji:fındık susam": "boşluklu kısmi çözüm (P0-3a)",
    "alerji:süt susam": "kural + tanınmayan parça (P0-3a)",
    "alerji:antep fıstığı alerjisi": "çok kelimeli tanınmayan öbek",
    "liste:fındık+ceviz": "ayrı liste öğeleri",
}
