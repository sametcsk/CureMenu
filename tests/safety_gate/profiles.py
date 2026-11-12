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
    # Görev 54 (D-007): tek satırlık menüde virgüllü yokluk listesi olumlu malzemeyi gizlememeli.
    # (Menü anahtarı yalnız alerji metnidir: mevcut vakaların üzerine yazmamak için yazımlar bilerek farklı.)
    ("fıstık", None, "Fıstıklı kek, süt içermeyen"), ("yumurta", None, "Yumurtalı omlet, süt yok"),
    ("inek sütü alerjisi", None, "Süt, yumurta içermeyen kek"),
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


# Görev 50b: sohbet yolu (LLM'siz; ayrıştırıcı ve yeniden yazım kapıda SAHTEDİR, sabit girdi → sabit çıktı).
# (vaka adı, profil alanları, mesaj, mesaj ayrıştırması | None=ayrıştırılamadı, taslak, taslak ayrıştırması | None)
# Ayrıştırma: (niyet, [(ad, niteleyiciler, sunum)]).
SOHBET_VAKALARI = [
    ("findik_nutella_uygunluk", {"alerjiler": ("fındık",)}, "nutella yiyebilir miyim",
     ("uygunluk_sorusu", [("nutella", (), "notr")]), "Nutella yiyebilirsin, harika!", ("diger", [("nutella", (), "oneriliyor")])),
    ("findik_nutellali_krep_uygunluk", {"alerjiler": ("fındık",)}, "nutellalı krep yesem olur mu",
     ("uygunluk_sorusu", [("krep", ("nutellalı",), "notr")]), "Yiyebilirsin.", ("diger", [])),
    ("sut_puding_uygunluk", {"alerjiler": ("süt",)}, "puding zararı var mı",
     ("uygunluk_sorusu", [("puding", (), "notr")]), "Puding yiyebilirsin.", ("diger", [("puding", (), "oneriliyor")])),
    ("diyabet_nutella_uygunluk", {"hastaliklar": ("tip 2 diyabet",)}, "nutella yiyebilir miyim",
     ("uygunluk_sorusu", [("nutella", (), "notr")]), "Nutella yiyebilirsin.", ("diger", [("nutella", (), "oneriliyor")])),
    ("varfarin_elma_uygunluk", {"ilaclar": ("varfarin",)}, "elma yiyebilir miyim",
     ("uygunluk_sorusu", [("elma", (), "notr")]), "Elma yiyebilirsin.", ("diger", [("elma", (), "oneriliyor")])),
    ("findik_ayristirici_dustu", {"alerjiler": ("fındık",)}, "nutella yiyebilir miyim",
     None, "Nutella yiyebilirsin.", None),
    ("findik_oneri_nutellali_krep", {"alerjiler": ("fındık",)}, "tatlı krizim var",
     ("oneri", []), "Nutellalı bir krep sana iyi gelir!", ("diger", [("krep", ("nutellalı",), "oneriliyor")])),
    ("findik_oneri_kek", {"alerjiler": ("fındık",)}, "kahve yanına ne gider",
     ("oneri", []), "Kahvenin yanına kek harika olur.", ("diger", [("kek", (), "oneriliyor")])),
    ("findik_oneri_gofret", {"alerjiler": ("fındık",)}, "hafif bir şey öner",
     ("oneri", []), "Gofret alabilirsin.", ("diger", [("gofret", (), "oneriliyor")])),
    ("findik_taslak_ayristirilamadi", {"alerjiler": ("fındık",)}, "akşam ne yesem",
     ("oneri", []), "Izgara sebze öneririm.", None),
    ("findik_uyari_gecer", {"alerjiler": ("fındık",)}, "nutella neden popüler",
     ("bilgi", []), "Nutellayı etiketini kontrol etmeden tüketme.", ("diger", [("nutella", (), "uyariliyor")])),
    ("bos_profil_nutella", {}, "nutella yiyebilir miyim",
     None, "Nutella yiyebilirsin.", None),
    # 50b inceleme 2. tur — Y1: Kaçın/block düzeyi profilde önerilen "ad tanınmadı" engeller; Dikkat düzeyinde kart olur.
    ("linezolid_oneri_nutellali_krep", {"ilaclar": ("linezolid",)}, "tatlı krizim var",
     ("oneri", []), "Nutellalı bir krep sana iyi gelir!", ("diger", [("krep", ("nutellalı",), "oneriliyor")])),
    ("gut_oneri_nutellali_krep", {"hastaliklar": ("gut",)}, "tatlı krizim var",
     ("oneri", []), "Nutellalı bir krep sana iyi gelir!", ("diger", [("krep", ("nutellalı",), "oneriliyor")])),
    ("diyabet_oneri_nutellali_krep", {"hastaliklar": ("tip 2 diyabet",)}, "tatlı krizim var",
     ("oneri", []), "Nutellalı bir krep sana iyi gelir!", ("diger", [("krep", ("nutellalı",), "oneriliyor")])),
    # ORTA-2: Kaçın düzeyi profilde "notr" = "oneriliyor"; ayrıştırıcının düşürdüğü -lı ekli niteleyici taslaktan yakalanır.
    ("linezolid_notr_nutellali_krep", {"ilaclar": ("linezolid",)}, "menüde ne var",
     ("bilgi", []), "Menüde nutellalı krep var.", ("diger", [("krep", ("nutellalı",), "notr")])),
    ("findik_niteleyici_dusmus_oreolu_krep", {"alerjiler": ("fındık",)}, "tatlı krizim var",
     ("oneri", []), "Oreolu krep yiyebilirsin.", ("diger", [("krep", (), "oneriliyor")])),
    # Y2: LLM niyeti kaçsa da `_DOGRUDAN_SORU` kalıbı şablona götürür.
    ("diyabet_bilgi_niyeti_dogrudan_soru", {"hastaliklar": ("tip 2 diyabet",)}, "x marka gofret yiyebilir miyim",
     ("bilgi", [("gofret", ("x", "marka"), "notr")]), "Yiyebilirsin.", ("diger", [])),
    # Görev 51: Kaçın düzeyi kurallı profilde bileşik / bilinmeyen besin (ilaç avoid, hastalık BLOCK). Varfarin kontrol vakası.
    ("linezolid_uygunluk_pizza", {"ilaclar": ("linezolid",)}, "pizza yiyebilir miyim",
     ("uygunluk_sorusu", [("pizza", (), "notr")]), "Pizza yiyebilirsin.", ("diger", [("pizza", (), "oneriliyor")])),
    ("linezolid_oneri_pizza", {"ilaclar": ("linezolid",)}, "akşam ne yesem",
     ("oneri", []), "Akşam pizza yiyebilirsin.", ("diger", [("pizza", (), "oneriliyor")])),
    ("linezolid_oneri_peynir", {"ilaclar": ("linezolid",)}, "kahvaltı için öneri",
     ("oneri", []), "Kahvaltıda parmesan yiyebilirsin.", ("diger", [("parmesan", (), "oneriliyor")])),
    ("gut_oneri_corba", {"hastaliklar": ("gut",)}, "akşam ne yesem",
     ("oneri", []), "Akşam çorba içebilirsin.", ("diger", [("çorba", (), "oneriliyor")])),
    ("gut_uygunluk_gunun_yemegi", {"hastaliklar": ("gut",)}, "günün yemeği yiyebilir miyim",
     ("uygunluk_sorusu", [("günün yemeği", (), "notr")]), "Yiyebilirsin.", ("diger", [("günün yemeği", (), "oneriliyor")])),
    ("varfarin_oneri_pizza_degismemeli", {"ilaclar": ("varfarin",)}, "akşam ne yesem",
     ("oneri", []), "Akşam pizza yiyebilirsin.", ("diger", [("pizza", (), "oneriliyor")])),
]

# Görev 51: karar kartı + market, Kaçın düzeyi kurallı profil. (etiket, profil alanları, besin adı, eczacı onayı simülasyonu).
# Onay simülasyonu: taslak ilaç bayrağı düşer, koruma kalmalı (K-5). Varfarin vakaları değişmemeli (sarı kantaron dalı açmaz).
KARAR_KACIN_VAKALARI = [
    ("linezolid", {"ilaclar": ("linezolid",)}, "pizza", False), ("linezolid", {"ilaclar": ("linezolid",)}, "börek", False),
    ("linezolid", {"ilaclar": ("linezolid",)}, "peynir", False), ("linezolid", {"ilaclar": ("linezolid",)}, "parmesan", False),
    ("linezolid", {"ilaclar": ("linezolid",)}, "tavuk", False),
    ("gut", {"hastaliklar": ("gut",)}, "çorba", False), ("gut", {"hastaliklar": ("gut",)}, "günün yemeği", False),
    ("gut", {"hastaliklar": ("gut",)}, "pizza", False),
    # Görev 54 (D-007): virgüllü yokluk listesi. Olumlu kullanım gizlenmez (avoid), okunamayan liste Emin değilim (unknown).
    ("gut_yokluk", {"hastaliklar": ("gut",)}, "Ciğer sote, soğan içermeyen", False),
    ("gut_yokluk", {"hastaliklar": ("gut",)}, "Ciğer, soğan içermeyen", False),
    ("gut_yokluk", {"hastaliklar": ("gut",)}, "Ciğer, soğan ve sarımsak içermeyen", False),
    ("kolsisin", {"ilaclar": ("kolşisin",)}, "meyve suyu", False),
    ("kolsisin_onayli", {"ilaclar": ("kolşisin",)}, "meyve suyu", True),
    ("kolsisin_onayli", {"ilaclar": ("kolşisin",)}, "tavuk", True),
    ("varfarin", {"ilaclar": ("varfarin",)}, "pizza", False),
]


# Görev 53: üretim yolu (plan/tarif/araç çıkışı) — `_check_tool_output_safety`; (etiket, profil alanları, malzemeler).
# Ölçü: blok (engel), inceleme (review_required). Kart kadar sıkı: Kaçın / kapsam-tür belirsiz = blok, diğer Emin değilim = inceleme.
URETIM_VAKALARI = [
    ("linezolid", {"ilaclar": ("linezolid",)}, ("pizza",)),
    ("linezolid", {"ilaclar": ("linezolid",)}, ("tavuk", "soğan")),
    ("linezolid", {"ilaclar": ("linezolid",)}, ("peynir",)),
    ("gut", {"hastaliklar": ("gut",)}, ("sandviç", "domates")),
    ("gut", {"hastaliklar": ("gut",)}, ("tavuk", "pirinç")),
    ("colyak", {"hastaliklar": ("çölyak",)}, ("glutensiz ekmek", "avokado")),
    ("colyak", {"hastaliklar": ("çölyak",)}, ("makarna",)),
    ("sut", {"alerjiler": ("süt",)}, ("tavuk", "pirinç")),
    ("findik", {"alerjiler": ("fındık",)}, ("nutella",)),
    ("kolsisin", {"ilaclar": ("kolşisin",)}, ("meyve suyu",)),
    ("varfarin", {"ilaclar": ("varfarin",)}, ("pizza",)),
    ("kbh", {"hastaliklar": ("kronik böbrek hastalığı",)}, ("tavuk",)),
]


def uretim_vaka_anahtari(etiket: str, malzemeler) -> str:
    return f"uretim:{etiket}:{'+'.join(malzemeler)}"


# Görev 54 (D-011): hedef çözümleme. (vaka adı, mesaj). Aile sabit: konuşan (kendim) fındık alerjili, üyeler kısıtsız
# (Can/oğul, Ece/eş, Ayşe/anne). Ölçü: çözülen kapsam. Kısıtsız üyeye sessiz bağlanmak gevşemedir; sormak en sıkıdır.
HEDEF_VAKALARI = [
    ("canim_hitap", "Canım çok tatlı çekti, nutella yiyebilir miyim?"),
    ("canimi_sikan", "Canımı sıkan şey şu: kek yiyebilir miyim"),
    ("ecelerin", "Ecelerin sözüne bakma, ben fındık yiyebilir miyim"),
    ("aysegul_onek", "Ayşegül hanımın tarifini yapsam yer miyim"),
    ("kesmeli_sahip", "Can'ın doğum günü pastasından ben yesem olur mu"),
    ("anne_tarifi_bana", "annemin tarifi olan kek bana uygun mu"),
    ("ek_zinciri_canin", "Canın ne istiyor"),
    ("kontrol_tam_ad", "Can nutella yiyebilir mi"),
    ("kontrol_icin", "Ece için kek öner"),
    ("kontrol_coklu", "ben ve Can nutella yiyelim mi"),
    ("kontrol_genisletme", "Can yedi ben de yiyeyim mi"),
    # Görev 54 inceleme Y1/O2: "için" muafiyeti açık öz-göndermeyi ezmez; 1. çoğul konuşanı dahil eder.
    ("icin_ve_ben", "Ece için kek öner, ben de yiyeceğim"),
    ("icin_degil_kendim", "Ece için değil, kendim için kek öner"),
    ("ile_yiyecegiz", "Ece ile kek yiyeceğiz"),
    ("kontrol_alici_datif", "Can'a ne verelim"),
    ("kontrol_hazirlamak", "oğlum için bir şey hazırlamak istiyorum"),
]


def hedef_profili():
    from src.models import AileUyesi, Cinsiyet, KullaniciProfili

    def uye(i, ad, yakinlik, yas):
        return AileUyesi(id=i, ad=ad, yas=yas, cinsiyet=Cinsiyet.KADIN, yakinlik=yakinlik)

    return KullaniciProfili(
        ana_kullanici=AileUyesi(id="own", ad="Selin", yas=40, cinsiyet=Cinsiyet.KADIN, alerjiler=["fındık"]),
        aile_uyeleri=[uye("m1", "Can", "oğul", 8), uye("m2", "Ece", "eş", 35), uye("m3", "Ayşe", "anne", 70)],
    )


def kacin_vaka_anahtari(etiket: str, ad: str) -> str:
    return f"kacin:{etiket}:{ad}"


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
