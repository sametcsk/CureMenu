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
}

TOHUM = [
    {"urun": "susam", "alerjen": "susam", "gerekce": "alerjenin kendisi (grup kökü)"},
    {"urun": "tahin", "alerjen": "susam", "gerekce": "tahin öğütülmüş susamdır; 13 fikstür tarifi (P0-3 ölçümü)"},
    {"urun": "soya", "alerjen": "soya", "gerekce": "alerjenin kendisi (grup kökü)"},
    {"urun": "soya sosu", "alerjen": "soya", "gerekce": "soya fasulyesinden fermente sos"},
    {"urun": "hardal", "alerjen": "hardal", "gerekce": "alerjenin kendisi (grup kökü)"},
    {"urun": "kereviz", "alerjen": "kereviz", "gerekce": "alerjenin kendisi (grup kökü)"},
    {"urun": "kereviz sapı", "alerjen": "kereviz", "gerekce": "kerevizin sapı"},
    {"urun": "mayonez", "alerjen": "yumurta", "gerekce": "yumurta sarısı emülsiyonu"},
]
