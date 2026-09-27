"""P0-3b tanım tabloları: 14 büyük alerjen ve kurucu tohum tablosu.

ALERJENLER: TGK Etiketleme / AB 1169/2011 Ek II'deki 14 alerjen. `grup` registry'deki
`ingredient_groups` anahtarıdır; `yeni_grup=True` olanlar için grup ve kural hat tarafından
oluşturulur (P0-3 tasarımı, kurucu onayı 26.09: susam/soya/hardal/kereviz kısıtlama yönünde).
Grubu olmayan alerjenlere (sert kabuklu, sülfit, acı bakla, yumuşakça) hat yalnız ÖNERİ üretir;
kural oluşturmak klinik karardır (ör. sert kabuklu kuralı "fındık" profilinde cevizi de kapatır).

TOHUM: küçük ve gerekçeli ürün -> alerjen tablosu. Her satır "kaynak: kurucu tohum"dur ve
otomatik uygulama kriterini (şüpheli değilse, simülasyonda gevşeme yoksa) tek başına karşılar.
"""

ALERJENLER = {
    "gluten": {"ad": "gluten içeren tahıllar", "grup": "gluten", "kokler": ["buğday", "arpa", "çavdar", "gluten"]},
    "kabuklu": {"ad": "kabuklular", "grup": "shellfish", "kokler": ["karides", "yengeç", "ıstakoz", "kerevit"]},
    "yumurta": {"ad": "yumurta", "grup": "egg", "kokler": ["yumurta"]},
    "balik": {"ad": "balık", "grup": "fish", "kokler": ["balık"]},
    "yer_fistigi": {"ad": "yer fıstığı", "grup": "peanut", "kokler": ["yer fıstığı"]},
    "soya": {"ad": "soya", "grup": "soy", "yeni_grup": True, "kokler": ["soya"],
             "profil_aliaslari": ["soya", "soy"], "katalog_kodu": "soy"},
    "sut": {"ad": "süt", "grup": "cow_milk", "kokler": ["süt"]},
    # Kurucu talimatı 27.09 (2c): şemsiye kural yalnız "sert kabuklu / kuruyemiş / tree nut" profiline;
    # tek yemiş profili otomatik genişlemez (Antep↔kaju ve ceviz↔pekan çapraz reaksiyonları hariç).
    "sert_kabuklu": {"ad": "sert kabuklu yemişler", "grup": "tree_nut", "yeni_grup": True, "katalog_kodu": "tree_nut",
                     "kokler": ["fındık", "ceviz", "badem", "kaju", "antep fıstığı", "pekan", "makadamya"],
                     "profil_aliaslari": ["sert kabuklu", "sert kabuklu yemiş", "sert kabuklu yemişler", "kuruyemiş",
                                          "tree nut", "tree nuts"]},
    "ceviz": {"ad": "ceviz", "grup": "walnut", "yeni_grup": True, "kokler": ["ceviz", "pekan"],
              "profil_aliaslari": ["ceviz", "pekan", "walnut", "pecan"]},
    # İnceleme 2b/2c ORTA: tek yemiş profili kendi bileşik gıdalarını ve İngilizce adını kaçırıyordu
    # (başka yemişe genişleme değil, aynı yemişin ürünleri).
    "findik": {"ad": "fındık", "grup": "hazelnut", "yeni_grup": True, "kokler": ["fındık"],
               "profil_aliaslari": ["fındık", "hazelnut"]},
    "badem": {"ad": "badem", "grup": "almond", "yeni_grup": True, "kokler": ["badem"],
              "profil_aliaslari": ["badem", "almond"]},
    "kereviz": {"ad": "kereviz", "grup": "celery", "yeni_grup": True, "kokler": ["kereviz"],
                "profil_aliaslari": ["kereviz", "celery"]},
    "hardal": {"ad": "hardal", "grup": "mustard", "yeni_grup": True, "kokler": ["hardal"],
               "profil_aliaslari": ["hardal", "mustard"]},
    "susam": {"ad": "susam", "grup": "sesame", "yeni_grup": True, "kokler": ["susam"],
              "profil_aliaslari": ["susam", "sesame"]},
    "sulfit": {"ad": "sülfit", "grup": "sulphite", "yeni_grup": True, "kokler": ["sülfit"],
               "profil_aliaslari": ["sülfit", "sulfit", "kükürt dioksit", "sülfür dioksit", "sulphite", "sulfite",
                                    "e220"]},
    "aci_bakla": {"ad": "acı bakla (lupin)", "grup": "lupin", "yeni_grup": True, "kokler": ["acı bakla", "lupin"],
                  "profil_aliaslari": ["acı bakla", "lupin", "termiye", "lupen"]},
    # Tekil yumuşakça profili sınıfı engeller (sınıf içi çapraz reaksiyon yaygın; diyetisyen sorusu).
    "yumusakca": {"ad": "yumuşakçalar", "grup": "mollusc", "yeni_grup": True,
                  "kokler": ["midye", "kalamar", "ahtapot", "istiridye"],
                  "profil_aliaslari": ["yumuşakça", "yumuşakçalar", "mollusc", "molluscs", "midye", "kalamar",
                                       "ahtapot", "istiridye", "salyangoz", "mürekkep balığı", "sübye"]},
    # Kurucu kararı 27.09 B2: yalın "fıstık" profili = yer + Antep + çam fıstığı (üst küme, kısıtlama yönü).
    # Antep/çam, sert kabuklu ailesinin kural alan iki üyesidir; sert_kabuklu satırı öneri için kalır.
    "antep_fistigi": {"ad": "Antep fıstığı", "grup": "pistachio", "yeni_grup": True, "kokler": ["antep fıstığı"],
                      "profil_aliaslari": ["antep fıstığı", "pistachio", "fıstık"]},
    "cam_fistigi": {"ad": "çam fıstığı", "grup": "pine_nut", "yeni_grup": True, "kokler": ["çam fıstığı"],
                    "profil_aliaslari": ["çam fıstığı", "pine nut", "fıstık"]},
}

_K = "kurucu kararı 26.09 (bileşik gıda kapsamı, P0-3b incelemesi)"
# Şüpheli işaretli LLM satırları; kapsam denetimi bunlar olmadan temizlenmiyordu (33 ihlal, 26.09).
_K2 = ("kurucu kararı 27.09 B1 (seçenek a): kısıtlama yönü (fazla engelleme olabilir), "
       "diyetisyen gevşetebilir")
_K4 = ("kurucu kararı 27.09 B1 kapsamında tekil/bileşik biçim: baharat karışımlarında hardal/kereviz yaygın; "
       "kısıtlama yönü (fazla engelleme olabilir), diyetisyen gevşetebilir")
_K3 = ("kurucu kararı 27.09 B2: yalın fıstık = yer + Antep + çam fıstığı (üst küme); kısıtlama yönü "
       "(fazla engelleme olabilir), diyetisyen gevşetebilir")
_K5 = ("kurucu kararı 27.09 B2 (genişletilmiş kurucu tohumu): kısıtlama yönü; baklava/dolma fazla "
       "engelleme olabilir, diyetisyen gevşetebilir")
_K6 = "kurucu talimatı 27.09 (güvenlik çekirdeği 2, genel onay; kısıtlama yönü, diyetisyen gevşetebilir)"
_AB = "AB 1169/2011 Ek II"
_FE = "fazla engelleme olabilir"
_YENI_TOHUM = [
    # 2b — önceden kararlaştırılanlar
    ("gluten", "panko", "yaygın bileşim: buğday ekmeği kırıntısı"),
    ("gluten", "granola", f"yaygın bileşim: yulaf/buğday gevreği; {_FE}"),
    ("gluten", "pancake tozu", "yaygın bileşim: buğday unu (proteinli pancake tozu dahil)"),
    ("gluten", "yulaf", f"{_AB}: yulaf gluten içeren tahıl; 'glutensiz yulaf' etiketi muaf"),
    ("sut", "cheddar", "süt peyniri"), ("sut", "mozzarella", "süt peyniri"), ("sut", "parmesan", "süt peyniri"),
    ("sut", "protein tozu", f"yaygın bileşim: whey (süt proteini); bitkisel protein tozu muaf; {_FE}"),
    ("sut", "bisküvi", f"yaygın bileşim: süt/tereyağı; {_FE}"),
    ("sut", "pesto", "yaygın bileşim: parmesan peyniri"),
    ("sut", "çikolata", f"yaygın bileşim: süt tozu (sütlü/bitter/beyaz tüm yazımlar); {_FE}"),
    ("sut", "chocolate", f"çikolatanın İngilizce adı; {_FE}"),
    ("yumurta", "bisküvi", f"yaygın bileşim: yumurta; {_FE}"),
    ("yumurta", "pancake tozu", "yaygın bileşim: yumurta tozu"),
    ("soya", "teriyaki", "yaygın bileşim: soya sosu"), ("soya", "shoyu", "Japon soya sosu"),
    ("soya", "lesitin", f"yaygın katkı: soya lesitini (E322); ayçiçek lesitini de engellenir; {_FE}"),
    ("susam", "zahter", "yaygın bileşim: zahter karışımı susam içerir"),
    ("antep_fistigi", "kaju", "çapraz reaksiyon: Antep fıstığı ↔ kaju (yerleşik klinik bilgi)"),
    ("antep_fistigi", "cashew", "kajunun İngilizce adı; çapraz reaksiyon Antep ↔ kaju"),
    ("antep_fistigi", "pistachio", "Antep fıstığının İngilizce adı"),
    ("cam_fistigi", "pine nut", "çam fıstığının İngilizce adı"),
    # 2c — sert kabuklu yemişler (şemsiye; AB listesi: badem, fındık, ceviz, kaju, pekan, Brezilya cevizi,
    # Antep fıstığı, makadamya). Hindistan cevizi ve çam fıstığı listede yok -> diyetisyen sorusu.
    *(("sert_kabuklu", u, f"{_AB}") for u in (
        "fındık", "ceviz", "badem", "kaju", "antep fıstığı", "şam fıstığı", "pekan", "brezilya cevizi",
        "makadamya", "hazelnut", "walnut", "almond", "cashew", "pecan", "macadamia", "pistachio")),
    *(("sert_kabuklu", u, f"yaygın bileşim: sert kabuklu yemiş içerir; {_AB}") for u in (
        "pralin", "nuga", "marzipan", "kuruyemiş")),
    ("sert_kabuklu", "fıstık", f"yalın fıstık Antep fıstığı olabilir; {_FE}"),
    ("sert_kabuklu", "baklava", f"yaygın bileşim: Antep fıstığı/ceviz; {_FE}"),
    ("sert_kabuklu", "künefe", f"yaygın bileşim: Antep fıstığı; {_FE}"),
    ("sert_kabuklu", "pestil", f"yaygın bileşim: cevizli pestil; {_FE}"),
    ("sert_kabuklu", "cevizli sucuk", "yaygın bileşim: ceviz"),
    # 2c — ceviz ↔ pekan çapraz reaksiyonu
    ("ceviz", "ceviz", "alerjenin kendisi (grup kökü)"),
    ("ceviz", "pekan", "çapraz reaksiyon: ceviz ↔ pekan (yerleşik klinik bilgi)"),
    ("ceviz", "walnut", "cevizin İngilizce adı"), ("ceviz", "pecan", "pekanın İngilizce adı"),
    ("ceviz", "baklava", f"yaygın bileşim: cevizli baklava; {_FE}"),
    ("ceviz", "pestil", f"yaygın bileşim: cevizli pestil; {_FE}"),
    ("ceviz", "cevizli sucuk", "yaygın bileşim: ceviz"),
    # Tek yemiş profillerinin kendi ürünleri (inceleme 2b/2c ORTA)
    ("findik", "fındık", "alerjenin kendisi (grup kökü)"), ("findik", "hazelnut", "fındığın İngilizce adı"),
    ("findik", "pralin", f"yaygın bileşim: fındık; {_FE}"), ("findik", "nuga", f"yaygın bileşim: fındık; {_FE}"),
    ("findik", "kakaolu fındık kreması", "yaygın bileşim: fındık"),
    ("badem", "badem", "alerjenin kendisi (grup kökü)"), ("badem", "almond", "bademin İngilizce adı"),
    ("badem", "marzipan", "yaygın bileşim: badem ezmesi"), ("badem", "acıbadem kurabiyesi", "yaygın bileşim: badem"),
    # Karışık kuruyemiş genellikle yer fıstığı içerir (inceleme DÜŞÜK)
    ("yer_fistigi", "kuruyemiş", f"yaygın bileşim: karışık kuruyemişte yer fıstığı; {_FE}"),
    # 2c — yumuşakçalar
    *(("yumusakca", u, _AB) for u in (
        "midye", "kalamar", "ahtapot", "istiridye", "salyangoz", "mürekkep balığı", "sübye", "deniz tarağı",
        "mussel", "squid", "octopus", "oyster", "snail", "escargot")),
    ("yumusakca", "deniz ürünleri", f"yaygın bileşim: karışık deniz ürünü yumuşakça içerir; {_FE}"),
    ("yumusakca", "deniz mahsulleri", f"yaygın bileşim: karışık deniz ürünü yumuşakça içerir; {_FE}"),
    # 2c — acı bakla (lupin)
    *(("aci_bakla", u, _AB) for u in ("acı bakla", "termiye", "lupin", "lupen")),
    # 2c — sülfit (≥10 mg/kg SO2 etiket zorunlu)
    *(("sulfit", u, f"{_AB}: yaygın olarak sülfitle korunur; {_FE}") for u in (
        "sülfit", "kükürt dioksit", "kuru kayısı", "kükürtlü", "kuru üzüm", "kuru meyve", "şarap", "sirke",
        "turşu", "nar ekşisi", "hazır patates püresi", "dondurulmuş patates", "patates cipsi", "wine", "vinegar")),
]

# Kurucu talimatı 27.09 akşam (G4a-ek): adında alerjen geçmeyen yaygın Türk mutfağı yemekleri.
# Kesin bileşim -> grup alias'ı (menüde Kaçın); belirsiz bileşim -> TEYIT_TOHUM (menüde en iyi "teyit").
_K7 = ("kurucu talimatı 27.09 akşam (G4a-ek, yetki bölüm 1: bilinen bilgi, kısıtlama yönü, genel onay; "
       "diyetisyen gevşetebilir)")
_YEMEK_KESIN = [
    # Sütlü tatlılar
    *(("sut", u, "sütlü tatlı: süt bazlıdır") for u in (
        "sütlaç", "muhallebi", "kazandibi", "tavukgöğsü", "tavuk göğsü tatlısı", "keşkül", "güllaç", "profiterol",
        "trileçe", "supangle")),
    ("badem", "keşkül", "yaygın bileşim: badem"), ("sert_kabuklu", "keşkül", "yaygın bileşim: badem"),
    ("ceviz", "güllaç", "yaygın bileşim: ceviz"), ("sert_kabuklu", "güllaç", "yaygın bileşim: ceviz"),
    ("gluten", "güllaç", "güllaç yaprağı buğday unu/nişastası içerir"),
    *(("yumurta", u, "yaygın bileşim: yumurta") for u in ("profiterol", "trileçe")),
    *(("gluten", u, "yaygın bileşim: buğday unu") for u in ("profiterol", "trileçe")),
    # Hamur işi / un
    *(("gluten", u, "hamur işi: buğday unu") for u in (
        "börek", "lahmacun", "mantı", "gözleme", "poğaça", "katmer", "kadayıf", "baklava", "revani",
        "tulumba", "bazlama", "tantuni", "tavuk dürüm", "et dürüm", "pizza", "hamburger", "tost",
        "lazanya", "krep", "pankek", "waffle", "kurabiye", "tempura", "midye tava",
        "kalamar tava", "iskender", "beyti", "künefe")),
    *(("yumurta", u, "yaygın bileşim: yumurta") for u in (
        "mantı", "revani", "tulumba", "pankek", "waffle", "omlet", "menemen", "çılbır")),
    *(("yumurta", u, f"yaygın bileşim: yumurta (hamurda ya da üstüne sürülür); {_FE}") for u in ("erişte", "poğaça")),
    *(("sut", u, "yaygın bileşim: süt/yoğurt/tereyağı/peynir") for u in (
        "mantı", "katmer", "künefe", "çılbır", "pizza", "lazanya", "pankek", "waffle", "kumpir", "iskender",
        "ali nazik", "cacık", "haydari")),
    *(("sut", u, f"yaygın bileşim: süt/tereyağı hamurda; {_FE}") for u in ("baklava", "poğaça")),
    # Diğer
    ("gluten", "aşure", "yaygın bileşim: buğday (aşurelik)"),
    ("sert_kabuklu", "aşure", f"yaygın bileşim: ceviz/fındık süslemesi; {_FE}"),
    *(("gluten", u, "yaygın bileşim: bulgur") for u in (
        "çiğ köfte", "çiğköfte", "içli köfte", "içliköfte", "kısır", "mercimek köfte")),
    *(("ceviz", u, "yaygın bileşim: ceviz") for u in ("içli köfte", "içliköfte", "muhammara")),
    *(("sert_kabuklu", u, "yaygın bileşim: ceviz/fındık") for u in ("içli köfte", "içliköfte", "muhammara", "tarator")),
    *(("gluten", u, "yaygın bileşim: ekmek içi/galeta") for u in ("tarator", "muhammara")),
    # Balık yemekleri: adında "balık" geçmeyen türler
    *(("balik", u, "balık türü") for u in (
        "lüfer", "palamut", "uskumru", "istavrit", "çupra", "kalkan", "mezgit", "lakerda", "alabalık",
        "sardalye", "çinekop", "orkinos", "anchovy")),
]
_YEMEK_TEYIT = [
    ("sut", "tavuk göğsü", "belirsiz: sütlü tatlı ya da tavuk eti olabilir"),
    *(("sut", u, "belirsiz: marine/sos/yanında yoğurt olabilir") for u in (
        "kebap", "kebab", "tavuk şiş", "tavuk kanat", "beyti", "döner")),
    *(("sut", u, "belirsiz: peynir/süt/tereyağı içerebilir") for u in (
        "börek", "pide", "gözleme", "erişte", "kadayıf", "revani", "tulumba", "lokma", "tost", "mücver", "kek",
        "kurabiye", "pasta")),
    *(("yumurta", u, "belirsiz: hamurda ya da üstüne sürülen yumurta olabilir") for u in (
        "börek", "pide", "açma", "lazanya", "kurabiye", "pasta", "köfte")),
    *(("gluten", u, "belirsiz: un/ekmek/galeta içerebilir") for u in ("supangle", "döner", "köfte", "hamsi tava")),
    # Lokma tatlısı buğday hamurudur, ama "lokmalık doğrayın" serbest metinde çok yaygın (hat şüpheli
    # taraması): yasak alias üretilen tarif metnini gereksiz onarım/422'ye iterdi. Yalnız menüde teyit.
    ("gluten", "lokma", "lokma tatlısı buğday hamurudur; 'lokmalık' yaygın kelime olduğu için yalnız menüde teyit"),
    # Restoranda krep/kek süt-yumurta içerir; ama bu profillerde "yumurtasız kek" / "sütsüz krep" etiket
    # muafiyeti yok: yasak alias şefin alternatif tarifini 422'ye iterdi (hat şüpheli taraması).
    *(("yumurta", u, "restoranda çoğunlukla yumurtalı; alternatif tarif adı yaygın, yalnız menüde teyit")
      for u in ("kek", "krep")),
    # "Yumurtasız sebzeli mücver" yumurta profilinde serbest (test_egg_allergy_allows_egg_free_recipe kilidi).
    ("yumurta", "mücver", "çoğunlukla yumurtalı; 'yumurtasız mücver' serbest kalır (mevcut kilit), yalnız menüde teyit"),
    ("sut", "krep", "restoranda çoğunlukla sütlü; alternatif tarif adı yaygın, yalnız menüde teyit"),
    # Bağımsız inceleme ORTA-1/ORTA-2/DÜŞÜK-1: üretilen metin denetimi (`_avoid_pattern`) sağ sınır koymaz;
    # kısa kök başka kelimenin başı olur ("kek"->"kekik", "pişi"->"pişirin", "açma"->"açmadan",
    # "dondurma"->"dondurmadan", "pasta"->"pastane", "salmon"->"salmonella", "barbun"->"barbunya").
    # Yemek kesin olsa da yasak alias tarif/plan metnini 422'ye iterdi: yalnız menüde teyit.
    *((a, u, "yemek bileşimi yaygın ama kök serbest metinde başka kelimenin başı; yalnız menüde teyit")
      for a, u in (("gluten", "kek"), ("gluten", "pişi"), ("gluten", "açma"), ("gluten", "pasta"),
                   ("sut", "açma"), ("sut", "dondurma"), ("balik", "salmon"), ("balik", "barbun"))),
    # "Glutensiz ekmek ile sebzeli sandviç" çölyakta serbest (test_weekly_plan_explicit_safe_substitutes kilidi).
    ("gluten", "sandviç", "çoğunlukla buğday ekmeği; 'glutensiz ekmek ile sandviç' serbest kalır, yalnız menüde teyit"),
    ("gluten", "mücver", "çoğunlukla unlu; 'yumurtasız sebzeli mücver' çölyakta serbest (aynı kilit), yalnız menüde teyit"),
    *(("ceviz", u, "belirsiz: ceviz içerebilir") for u in ("aşure", "kadayıf", "tarator")),
    *(("findik", u, "belirsiz: fındık içerebilir") for u in ("aşure", "tarator")),
    *(("sert_kabuklu", u, "belirsiz: ceviz/Antep fıstığı içerebilir") for u in ("kadayıf", "katmer")),
    *(("antep_fistigi", u, "belirsiz: Antep fıstığı içerebilir") for u in ("kadayıf", "katmer")),
    ("susam", "tarator", "belirsiz: bazı bölgelerde tahinle yapılır"),
    ("susam", "hamburger", "belirsiz: susamlı ekmek"),
    ("balik", "barbunya", "belirsiz: balık (barbun) ya da fasulye olabilir"),
    ("balik", "sushi", "belirsiz: çoğunlukla çiğ balık"),
    *((a, "paella", "belirsiz: deniz ürünlü olabilir") for a in ("balik", "kabuklu", "yumusakca")),
]
TEYIT_TOHUM = [{"urun": u, "alerjen": a, "gerekce": f"{g}; {_K7}"} for a, u, g in _YEMEK_TEYIT]

TOHUM = [
    {"urun": "susam", "alerjen": "susam", "gerekce": "alerjenin kendisi (grup kökü)"},
    {"urun": "tahin", "alerjen": "susam", "gerekce": "tahin öğütülmüş susamdır; 13 fikstür tarifi (P0-3 ölçümü)"},
    {"urun": "humus", "alerjen": "susam", "gerekce": f"tahin içerir; {_K}"},
    {"urun": "helva", "alerjen": "susam", "gerekce": f"tahin helvası; {_K}"},
    {"urun": "tahin helvası", "alerjen": "susam", "gerekce": _K},
    {"urun": "simit", "alerjen": "susam", "gerekce": f"susamla kaplanır; {_K}"},
    {"urun": "susam yağı", "alerjen": "susam", "gerekce": _K},
    {"urun": "soya", "alerjen": "soya", "gerekce": "alerjenin kendisi (grup kökü)"},
    {"urun": "soya sosu", "alerjen": "soya", "gerekce": "soya fasulyesinden fermente sos"},
    {"urun": "miso", "alerjen": "soya", "gerekce": f"fermente soya ezmesi; {_K}"},
    {"urun": "edamame", "alerjen": "soya", "gerekce": f"taze soya fasulyesi; {_K}"},
    {"urun": "tempeh", "alerjen": "soya", "gerekce": f"fermente soya; {_K}"},
    {"urun": "soya fasulyesi", "alerjen": "soya", "gerekce": _K},
    {"urun": "tofu", "alerjen": "soya", "gerekce": f"soya peyniri; {_K}"},
    {"urun": "soya sütü", "alerjen": "soya", "gerekce": _K},
    {"urun": "hardal", "alerjen": "hardal", "gerekce": "alerjenin kendisi (grup kökü)"},
    {"urun": "hardallı sos", "alerjen": "hardal", "gerekce": _K},
    {"urun": "kereviz", "alerjen": "kereviz", "gerekce": "alerjenin kendisi (grup kökü)"},
    {"urun": "kereviz sapı", "alerjen": "kereviz", "gerekce": "kerevizin sapı"},
    {"urun": "kereviz kökü", "alerjen": "kereviz", "gerekce": _K},
    {"urun": "mayonez", "alerjen": "yumurta", "gerekce": "yumurta sarısı emülsiyonu"},
    {"urun": "baharatlar", "alerjen": "hardal", "gerekce": f"baharat karışımlarında hardal yaygın; {_K2}"},
    {"urun": "baharatlar", "alerjen": "kereviz", "gerekce": f"baharat karışımlarında kereviz yaygın; {_K2}"},
    {"urun": "çikolata", "alerjen": "soya", "gerekce": f"çikolatada soya lesitini yaygın; {_K2}"},
    {"urun": "bitter çikolata", "alerjen": "soya", "gerekce": f"çikolatada soya lesitini yaygın; {_K2}"},
    # B1 bağımsız incelemesi: aynı kararın tekil/bileşik biçimi ("karışık baharat", "köfte baharatı",
    # "baharat karışımı"); "baharatsız" ürünün olumsuzluk denetimiyle dışarıda kalır.
    {"urun": "baharat", "alerjen": "hardal", "gerekce": f"tekil/bileşik biçim; {_K4}"},
    {"urun": "baharat", "alerjen": "kereviz", "gerekce": f"tekil/bileşik biçim; {_K4}"},
    {"urun": "hummus", "alerjen": "susam", "gerekce": "kurucu tohumu 'humus'un yazım çeşidi (tahin içerir); "
                                                      "B1 bağımsız incelemesi"},
    {"urun": "antep fıstığı", "alerjen": "antep_fistigi", "gerekce": f"alerjenin kendisi (grup kökü); {_K3}"},
    {"urun": "çam fıstığı", "alerjen": "cam_fistigi", "gerekce": f"alerjenin kendisi (grup kökü); {_K3}"},
    # Yalın "fıstık" malzemesi hangi fıstık olduğunu söylemez: Antep ve çam profillerinde de engellenir.
    # Yer fıstığı grubuna eklenmez ("yer fıstığı" profili yalnız yer fıstığını engeller, kurucu kararı).
    {"urun": "fıstık", "alerjen": "antep_fistigi", "gerekce": f"yalın fıstık belirsiz; {_K3}"},
    {"urun": "fıstık", "alerjen": "cam_fistigi", "gerekce": f"yalın fıstık belirsiz; {_K3}"},
    # Kurucu kararı 27.09 öğlen (B2 genişletilmiş tohum): Antep fıstıklı tatlılar ve çam fıstıklı pilav/dolma.
    *({"urun": u, "alerjen": "antep_fistigi", "gerekce": f"{g}; {_K5}"} for u, g in (
        ("şam fıstığı", "Antep fıstığının diğer adı"), ("fıstıklı baklava", "Antep fıstığıyla yapılır"),
        ("baklava", "çoğunlukla Antep fıstığıyla yapılır"), ("künefe", "üstüne Antep fıstığı serpilir"),
        ("fıstıklı lokum", "Antep fıstığı içerir"), ("fıstıklı dondurma", "Antep fıstığı içerir"))),
    *({"urun": u, "alerjen": "cam_fistigi", "gerekce": f"{g}; {_K5}"} for u, g in (
        ("dolmalık fıstık", "çam fıstığının diğer adı"), ("iç pilav", "çam fıstığı içerir"),
        ("dolma", "iç harcında çoğunlukla çam fıstığı vardır"), ("midye dolma", "iç harcında çam fıstığı vardır"),
        ("pesto", "çam fıstığıyla yapılır"))),
    # Kurucu talimatı 27.09 (güvenlik çekirdeği 2a, P0): "fıstık ezme" kökü fıstık ezmesi/ezmeli/şekersiz
    # fıstık ezmesi biçimlerini kapsar; Antep/çam profillerini değil yalnız yer fıstığı grubunu genişletir.
    {"urun": "fıstık ezme", "alerjen": "yer_fistigi",
     "gerekce": "yaygın bileşim: Türkiye'de fıstık ezmesi = yer fıstığı ezmesi; kurucu talimatı 27.09 (P0)"},
    # Kurucu talimatı 27.09 (güvenlik çekirdeği 2b/2c): yerleşik alerjen bilgisi, yalnız kısıtlama yönü.
    *({"urun": u, "alerjen": a, "gerekce": f"{g}; {_K6}"} for a, u, g in _YENI_TOHUM),
    *({"urun": u, "alerjen": a, "gerekce": f"{g}; {_K7}"} for a, u, g in _YEMEK_KESIN),
]

# Diyetisyen paketi (açık beta öncesi onay): başlık ve kurucunun diyetisyene bıraktığı sorular.
# Her CSV yazımında yeniden üretilir; elle eklenen satırlar --apply ile silinmez hale gelir.
DIYETISYEN_BASLIK = "kurala bağlanan alerjen + bileşik gıda listesi, açık beta öncesi onay"
DIYETISYEN_SORULARI = [
    # Kurucu talimatı 27.09 (2e): diyetisyen onayını bekleyen, UYGULANMAYAN kararlar.
    "2e: 'soya' kökü 'soyarak / soyulmuş' (soymak fiili) kelimelerine de uyuyor — fazla engelleme; soymak biçimleri dışlansın mı?",
    "2e: 'dolma' tohumu 'dolmalık biber' / 'biber dolması' gibi çiğ sebze adlarına uyuyor — çam fıstığı eşleşmesinden çıkarılsın mı?",
    "2e: hindistan cevizi sert kabuklu kuralına DAHİL DEĞİL (AB listesinde yok); ancak 'ceviz' kökü 'hindistan cevizi'ni de engelliyor — ayrılsın mı?",
    "2e: hastalık kuralları (diyabet, hipertansiyon vb., §11.5) ve LLM kategori etiketleri (llm_etiketi) diyetisyen tarafından yazılacak.",
    # Uygulandı, fazla engelleme olabilir: gevşetme diyetisyen kararıdır.
    "2c: çam fıstığı AB Ek II sert kabuklu listesinde yok; sert kabuklu kuralına eklensin mi (şu an eklenmedi)?",
    "2c: tekil yumuşakça profili (ör. yalnız 'midye') tüm yumuşakça sınıfını engelliyor — uygun mu?",
    "2c: tekil kabuklu profili (ör. yalnız 'karides') tüm kabuklu sınıfını; 'kabuklu deniz ürünleri' / 'deniz ürünleri' profili yumuşakçaları da engelliyor — uygun mu?",
    "2c: pralin / nuga fındık kuralına bağlandı; başka yemiş de içerebilir (şemsiye kural ayrı) — uygun mu?",
    "2c: sülfit kuralı sirke, turşu, şarap, kuru meyve, nar ekşisi, hazır patates ürünlerini engelliyor — daraltılsın mı?",
    "2c: sert kabuklu kuralı baklava, künefe, pestil ve yalın 'fıstık'ı engelliyor — ürün bazında daraltılsın mı?",
    "2b: malzeme adı öneki artık yalnız muadil tabanını muaf tutar (badem sütü, pirinç yufkası, mısır tortilla serbest); 'mısır ekmeği', 'pirinç bisküvi', 'yulaf bisküvi', 'bitkisel krema' engelleniyor — uygun mu?",
    "2b: 'yulaf' gluten kuralında; 'glutensiz yulaf' etiketi muaf, sertifikasız yulaf engelleniyor — uygun mu?",
    "2b: 'lesitin' soya kuralında; ayçiçek lesitini de engelleniyor — kalsın mı?",
    "2b: bisküvi, pancake tozu, protein tozu, granola, çikolata süt/yumurta/gluten kurallarında — ürün bazında daraltılsın mı?",
    "2a: yer fıstığı profili 'Antep fıstık ezmesi'ni 'fıstık ezme' kökü nedeniyle engelliyor — kalsın mı?",
    "2a: buğday alerjisi gluten grubuna çözülüyor; 'glutensiz' ürünler muaf ama buğday nişastası içerebilir (≤20 ppm) — buğday IgE alerjisinde muafiyet kalksın mı?",
    "B1: 'çikolata' soya kuralına bağlı; sütlü/beyaz çikolatalı tarifler de soya profilinde engelleniyor — kalsın mı?",
    "B2: Antep fıstığı profili fıstık ezmesini (yer fıstığı) de engellesin mi?",
    "B2: çam fıstığı profili Antep fıstığını ve yer fıstığını da engellesin mi?",
    "B2: baklava / künefe / dolma / midye dolma / pesto kurucu tohumu — ürün bazında daraltılsın mı?",
    "G4a-ek: yemek adı tablosu (sütlaç, börek, mantı, aşure, içli köfte …) Kaçın'a bağlandı — ürün bazında daraltılsın mı (ör. dondurma/sorbe, poğaça/açma yumurtası, baklava tereyağı)?",
    "G4a-ek: belirsiz yemekler (kebap/döner marinesi, börek/pide peyniri, köfte galetası, barbunya, sushi) yalnız menüde 'teyit' — Kaçın'a çıkarılsın ya da listeden düşülsün mü?",
    "G4a-ek: yumurta profilinde mantı/erişte/poğaça/pankek/waffle/revani/tulumba Kaçın; 'yumurtasız X' adlı alternatif tarif de engellenir (yalnız 'vegan' öneki muaf) — 'yumurtasız' öneki muaf sayılsın mı?",
    "G4a-ek: sütlü tatlılar yalnız süt alerjisi grubunda; laktoz intoleransı grubuna da eklensin mi (şu an eklenmedi)?",
]

# Mevcut bir alerji kuralına eklenecek PROFİL yazımları (malzeme alias'ı değil). Her satır kurucu
# kararıdır ve yalnız açık --apply ile uygulanır.
PROFIL_TOHUM = [
    {"alerjen": "yer_fistigi", "profil_aliasi": "fıstık",
     "gerekce": "yalın 'fıstık' profili yer fıstığını da kapsar; " + _K3},
    {"alerjen": "antep_fistigi", "profil_aliasi": "kaju",
     "gerekce": "çapraz reaksiyon: kaju ↔ Antep fıstığı (yerleşik klinik bilgi); " + _K6},
    {"alerjen": "antep_fistigi", "profil_aliasi": "cashew",
     "gerekce": "kajunun İngilizce adı; çapraz reaksiyon kaju ↔ Antep fıstığı; " + _K6},
    {"alerjen": "hardal", "profil_aliasi": "hardal tohumu", "gerekce": "hardal tohumu = hardal; " + _K6},
    {"alerjen": "soya", "profil_aliasi": "soya lesitini", "gerekce": "soya lesitini soya proteini içerebilir; " + _K6},
    # İnceleme 2b/2c ORTA: "kabuklu deniz ürünleri" Türkçede çoğunlukla yumuşakçaları da kapsar; tekil
    # kabuklu (karides) profili sınıfı engeller (tekil yumuşakça ile tutarlı). Belirsiz -> engelle + soru.
    *({"alerjen": "yumusakca", "profil_aliasi": p,
       "gerekce": f"belirsiz kullanım: kabuklu deniz ürünü yumuşakçaları da kapsayabilir; {_FE}; " + _K6}
      for p in ("kabuklu deniz ürünleri", "kabuklu deniz ürünü", "deniz ürünleri", "deniz ürünü")),
    *({"alerjen": "kabuklu", "profil_aliasi": p,
       "gerekce": f"kabuklu sınıfı içi çapraz reaksiyon yaygın; {_FE}; " + _K6}
      for p in ("karides", "yengeç", "ıstakoz", "kerevit", "shrimp", "deniz ürünleri", "deniz ürünü")),
]
