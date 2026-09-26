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
    "sert_kabuklu": {"ad": "sert kabuklu yemişler", "grup": None,
                     "kokler": ["fındık", "ceviz", "badem", "kaju", "antep fıstığı", "çam fıstığı", "pekan"]},
    "kereviz": {"ad": "kereviz", "grup": "celery", "yeni_grup": True, "kokler": ["kereviz"],
                "profil_aliaslari": ["kereviz", "celery"]},
    "hardal": {"ad": "hardal", "grup": "mustard", "yeni_grup": True, "kokler": ["hardal"],
               "profil_aliaslari": ["hardal", "mustard"]},
    "susam": {"ad": "susam", "grup": "sesame", "yeni_grup": True, "kokler": ["susam"],
              "profil_aliaslari": ["susam", "sesame"]},
    "sulfit": {"ad": "sülfit", "grup": None, "kokler": ["sülfit"]},
    "aci_bakla": {"ad": "acı bakla (lupin)", "grup": None, "kokler": ["acı bakla", "lupin"]},
    "yumusakca": {"ad": "yumuşakçalar", "grup": None, "kokler": ["midye", "kalamar", "ahtapot", "istiridye"]},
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
]

# Mevcut bir alerji kuralına eklenecek PROFİL yazımları (malzeme alias'ı değil). Her satır kurucu
# kararıdır ve yalnız açık --apply ile uygulanır.
PROFIL_TOHUM = [
    {"alerjen": "yer_fistigi", "profil_aliasi": "fıstık",
     "gerekce": "yalın 'fıstık' profili yer fıstığını da kapsar; " + _K3},
]
