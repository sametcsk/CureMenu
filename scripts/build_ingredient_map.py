"""USDA SR Legacy ve food_portion.csv tabanlı malzeme eşleme kataloğu üreticisi.

Bu araç, `verified_recipes` içinde geçen ve sık kullanılan Türk mutfağı malzemelerini
USDA SR Legacy gıda kimliklerine (food_id / NDB) ve `food_portion.csv` içindeki
deneysel porsiyon/hacim/adet gramajlarına deterministik olarak eşler.

Üretilen dosya: `data/ingredient_nutrition_map.json` ve
provenans kilidi: `data/ingredient_nutrition_map.provenance.json`

Kullanım:
    python scripts/build_ingredient_map.py
    python scripts/build_ingredient_map.py --zip .tmp/usda/sr_legacy.zip
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import sys
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

USDA_ZIP_ADRESLERI = (
    ".tmp/usda/sr_legacy.zip",
    ".tmp/usda_portion/sr_legacy.zip",
)
VARSAYILAN_CIKTI = "data/ingredient_nutrition_map.json"
VARSAYILAN_PROVENANS = "data/ingredient_nutrition_map.provenance.json"
CORE_FOODS_CSV = "data/core_foods_usda_sr_legacy.csv"

# ============================================================================
# GENEL EŞLEME KURALI (Kurucu onayı — bu dosyaya eklenen her satır için bağlayıcı)
# ============================================================================
# - Alias yalnızca aynı gıda + aynı durum (çiğ/kuru/pişmiş) + benzer yağ oranıysa.
# - Hacim ölçüsünde yoğunluk hedef kaydın kendi USDA portion verisinden gelir;
#   yoksa hacimle ölçülen malzeme unresolvable kalır.
# - Et/tavuk: tarif gramajı çiğ ağırlıktır -> çiğ kayıt; yalnızca "haşlanmış/
#   pişmiş" açıkça yazıyorsa pişmiş kayıt.
# - "X veya Y": iki seçeneğin kalori, karbonhidrat ve sodyum değerleri birbirinin
#   ±%15'i içindeyse ilk seçenek kullanılır ve besin_detay_json dökümüne "ilk
#   seçenek kullanıldı" notu düşülür; değilse malzeme unresolvable kalır.
#   (Bu karşılaştırma `src/quality/nutrition.py` içinde çalışır, katalogda değil.)
# ============================================================================

# ============================================================================
# TÜRKÇE MALZEME -> USDA SR LEGACY EŞLEŞTİRME KATALOĞU (KANONİK LİSTE)
# ============================================================================
# None: Bilinçli olarak USDA SR Legacy'de doğrudan biyokimyasal karşılığı olmayanlar
#       (örn. sumak, matcha, protein tozu, marka ürünler).
# Metin: USDA SR Legacy `name_en` arama deseni (regex).
MALZEME_DESENLERI: dict[str, str | None] = {
    # --- Tahıllar, Unlar ve Bakliyatlar ---
    "wasa": r"^crackers, crispbread, rye$",
    "yulaf": r"^cereals, oats, regular and quick, not fortified, dry$",
    "glutensiz yulaf": r"^cereals, oats, regular and quick, not fortified, dry$",
    "yulaf ezmesi": r"^cereals, oats, regular and quick, not fortified, dry$",
    "yulaf kepeği": r"^oat bran, raw$",
    "yulaf unu": r"^oat flour, partially debranned$",
    "glutensiz yulaf unu": r"^oat flour, partially debranned$",
    "karabuğday": r"^buckwheat$",
    "karabuğday unu": r"^buckwheat flour, whole-groat$",
    # Kavrulmuş karabuğday (greçka) tanesi; "patlak" TR pazarında kuru kavrulmuş
    # taneyi ifade eder, pişmiş kaydı değil.
    "karabuğday patlağı": r"^buckwheat groats, roasted, dry$",
    "haşlanmış karabuğday": r"^buckwheat groats, roasted, cooked$",
    "pirinç patlağı": r"^cereals ready-to-eat, rice, puffed, fortified$",
    "kinoa": r"^quinoa, uncooked$",
    "beyaz kinoa": r"^quinoa, uncooked$",
    "buğday": r"^wheat, hard red winter$",
    "tambuğday unu": r"^wheat flour, whole-grain \(includes",
    "tam buğday unu": r"^wheat flour, whole-grain \(includes",
    "un": r"^wheat flour, whole-grain \(includes",
    "beyaz un": r"^wheat flour, white, all-purpose",
    "irmik": r"^semolina, unenriched$",
    # Görev 24b: tarif gramajı çiğ (kuru) bulgurdur -> 20012 "Bulgur, dry" (pişmiş 20013 değil).
    "bulgur": r"^bulgur, dry$",
    "galeta unu": r"^bread, white, commercially prepared \(includes soft bread crumbs\)",
    # Panko, galeta unu ile aynı USDA ekmek kırıntısı kaydına düşer.
    "panko": r"^bread, white, commercially prepared \(includes soft bread crumbs\)",
    "mısır nişastası": r"^cornstarch$",
    "pirinç unu": r"^rice flour, white, unenriched$",
    "pirinç": r"^rice, white, long-grain, regular, raw, unenriched$",
    "esmer pirinç": r"^rice, brown, long-grain, raw",
    "haşlanmış pirinç": r"^rice, white, long-grain, regular, cooked",
    "mercimek": r"^lentils, raw$",
    "kırmızı mercimek": r"^lentils, raw$",
    "yeşil mercimek": r"^lentils, raw$",
    "haşlanmış mercimek": r"^lentils, mature seeds, cooked, boiled, without salt$",
    "nohut": r"^chickpeas \(garbanzo beans, bengal gram\), mature seeds, raw$",
    "haşlanmış nohut": r"^chickpeas \(garbanzo beans, bengal gram\), mature seeds, cooked, boiled, without salt$",
    "leblebi": r"^chickpeas \(garbanzo beans, bengal gram\), mature seeds, raw$",
    "meksika fasulyesi": r"^beans, pinto, mature seeds, cooked, boiled, without salt",
    "haşlanmış meksika fasulyesi": r"^beans, pinto, mature seeds, cooked, boiled, without salt",
    "kuru fasulye": r"^beans, kidney, all types, mature seeds, raw$",
    "barbunya": r"^beans, pinto, mature seeds, raw",
    "chia tohumu": r"^seeds, chia seeds, dried$",
    "keten tohumu": r"^seeds, flaxseed$",
    "susam": r"^seeds, sesame seeds, whole, dried$",
    "haşhaş": r"^spices, poppy seed$",
    "ay çekirdeği içi": r"^seeds, sunflower seed kernels, dried$",
    "kabak çekirdeği içi": r"^seeds, pumpkin and squash seed kernels, dried$",
    "kabak çekirdeği": r"^seeds, pumpkin and squash seed kernels, dried$",

    # --- Süt, Peynir ve Yumurta Ürünleri ---
    "yumurta": r"^egg, whole, raw, fresh$",
    "yumurta akı": r"^egg, white, raw, fresh$",
    "yumurta beyazı": r"^egg, white, raw, fresh$",
    "yumurta sarısı": r"^egg, yolk, raw, fresh$",
    "haşlanmış yumurta": r"^egg, whole, cooked, hard-boiled$",
    "süt": r"^milk, whole, 3.25% milkfat, without added vitamin a and vitamin d$",
    "yarım yağlı süt": r"^milk, reduced fat, fluid, 2% milkfat, with added vitamin a and vitamin d$",
    "yağsız süt": r"^milk, nonfat, fluid, with added vitamin a and vitamin d \(fat free or skim\)$",
    "badem sütü": r"^beverages, almond milk, unsweetened, shelf stable$",
    "soya sütü": r"^soymilk, original and vanilla, unfortified$",
    "hindistan cevizi sütü": r"^nuts, coconut milk, raw \(liquid expressed from grated meat and water\)$",
    "yoğurt": r"^yogurt, plain, whole milk$",
    "probiyotik yoğurt": r"^yogurt, plain, whole milk$",
    "yarım yağlı yoğurt": r"^yogurt, plain, low fat$",
    "süzme yoğurt": r"^yogurt, greek, plain, whole milk$",
    "sade yoğurt": r"^yogurt, plain, whole milk$",
    "quark": r"^cheese, cottage, lowfat, 2% milkfat$",
    "sade quark": r"^cheese, cottage, lowfat, 2% milkfat$",
    "yüksek proteinli quark": r"^cheese, cottage, lowfat, 1% milkfat$",
    "protein quark": r"^cheese, cottage, lowfat, 1% milkfat$",
    "labne": r"^cheese, cream$",
    "labne peyniri": r"^cheese, cream$",
    "lor peyniri": r"^cheese, cottage, nonfat, uncreamed, dry, large or small curd$",
    "yağsız lor peyniri": r"^cheese, cottage, nonfat, uncreamed, dry, large or small curd$",
    "yarım yağlı lor peyniri": r"^cheese, cottage, lowfat, 2% milkfat$",
    "az yağlı lor peyniri": r"^cheese, cottage, lowfat, 2% milkfat$",
    "peynir": r"^cheese, feta$",
    "beyaz peynir": r"^cheese, feta$",
    "süzme peynir": r"^cheese, feta$",
    "feta peyniri": r"^cheese, feta$",
    "kaşar peyniri": r"^cheese, cheddar",
    "cheddar": r"^cheese, cheddar \(includes",
    "cheddar peyniri": r"^cheese, cheddar \(includes",
    "light cheddar peyniri": r"^cheese, cheddar, reduced fat \(includes",
    "mozzarella": r"^cheese, mozzarella, whole milk$",
    "mozarella": r"^cheese, mozzarella, whole milk$",
    "mozzarella peyniri": r"^cheese, mozzarella, whole milk$",
    "parmesan": r"^cheese, parmesan, hard$",
    "ricotta": r"^cheese, ricotta, whole milk$",
    "yağsız taze ricotta peyniri": r"^cheese, ricotta, part skim milk$",
    "tereyağı": r"^butter, salted$",
    "tuzsuz tereyağı": r"^butter, without salt$",
    "kaymak": r"^cream, fluid, heavy whipping$",

    # --- Yağlar ve Soslar ---
    "zeytinyağı": r"^oil, olive, salad or cooking$",
    "sızma zeytinyağı": r"^oil, olive, salad or cooking$",
    "ayçiçek yağı": r"^oil, sunflower, linoleic \(less than 60%\)$",
    "hindistan cevizi yağı": r"^oil, coconut$",
    "susam yağı": r"^oil, sesame, salad or cooking$",
    "tahin": r"^seeds, sesame butter, tahini, from roasted and toasted kernels",
    "yer fıstığı ezmesi": r"^peanut butter, smooth style, without salt$",
    "fıstık ezmesi": r"^peanut butter, smooth style, without salt$",
    "şekersiz fıstık ezmesi": r"^peanut butter, smooth style, without salt$",
    "badem ezmesi": r"^nuts, almond butter, plain, without salt added$",
    "fındık ezmesi": r"^nuts, hazelnuts or filberts$",
    "hardal": r"^mustard, prepared, yellow$",
    "dijon hardal": r"^mustard, prepared, yellow$",
    "soya sosu": r"^soy sauce made from soy and wheat \(shoyu\)$",
    "tamari": r"^soy sauce made from soy and wheat \(shoyu\)$",
    "acı sos": r"^sauce, hot chile, sriracha$",
    "elma sirkesi": r"^vinegar, cider$",
    "üzüm sirkesi": r"^vinegar, red wine$",
    "balsamik sirke": r"^vinegar, balsamic$",
    "limon suyu": r"^lemon juice, raw$",
    "nar ekşisi": r"^pomegranate juice, bottled$",
    "domates salçası": r"^tomato products, canned, paste, without salt added",
    "salça": r"^tomato products, canned, paste, without salt added",
    "karışık salça": r"^tomato products, canned, paste, without salt added",
    "domates püresi": r"^tomato products, canned, puree, without salt added",
    "light mayonez": r"^salad dressing, mayonnaise, light$",
    "pesto sos": r"^sauce, pesto, ready-to-serve, refrigerated$",

    # --- Tatlandırıcılar ve Kuru Meyveler ---
    "bal": r"^honey$",
    # Görev 24b: tariflerde "şeker" = beyaz toz şeker -> 19335 "Sugars, granulated".
    "şeker": r"^sugars, granulated$",
    "toz şeker": r"^sugars, granulated$",
    "pekmez": r"^molasses$",
    "harnup pekmezi": r"^molasses$",
    "keçiboynuzu pekmezi": r"^molasses$",
    "keçiboynuzu unu": r"^carob flour$",
    "akçaağaç şurubu": r"^syrups, maple$",
    "hurma": r"^dates, deglet noor$",
    "hurma ezmesi": r"^dates, deglet noor$",
    "kuru incir": r"^figs, dried, uncooked$",
    "kuru kayısı": r"^apricots, dried, sulfured, uncooked$",
    "kurutulmuş kayısı": r"^apricots, dried, sulfured, uncooked$",
    # "gün kurusu" TR'de çekirdeği çıkarılmamış kuru kayısıdır.
    "gün kurusu": r"^apricots, dried, sulfured, uncooked$",
    "günkurusu": r"^apricots, dried, sulfured, uncooked$",
    "kuru erik": r"^plums, dried \(prunes\), uncooked$",
    "kuru üzüm": r"^raisins, golden, seedless$",
    "kuru yaban mersini": r"^blueberries, dried, sweetened$",
    "kuru kızılcık": r"^cranberries, dried, sweetened",
    "turna yemişi": r"^cranberries, dried, sweetened",

    # --- Kuruyemişler ve Çerezler ---
    "ceviz": r"^nuts, walnuts, english$",
    # USDA kaydı zaten kabuksuz içtir; "içi" eki gıdayı değiştirmez.
    "ceviz içi": r"^nuts, walnuts, english$",
    "badem": r"^nuts, almonds$",
    "çiğ badem": r"^nuts, almonds$",
    # Badem unu = kabuğu soyulmuş öğütülmüş badem. Öğütme yoğunluğu değiştirdiği
    # için 12062'nin cup/tbsp porsiyonu MİRAS ALINMAZ (bkz. YOGUNLUK_MIRAS_ALMAYANLAR).
    "badem unu": r"^nuts, almonds, blanched$",
    "fındık": r"^nuts, hazelnuts or filberts$",
    "çiğ fındık": r"^nuts, hazelnuts or filberts$",
    "kaju": r"^nuts, cashew nuts, raw$",
    "fıstık": r"^peanuts, all types, raw$",
    "yer fıstığı": r"^peanuts, all types, raw$",
    "çam fıstığı": r"^nuts, pine nuts, dried$",
    "antep fıstığı": r"^nuts, pistachio nuts, raw$",
    # USDA kaydı zaten kabuksuz iç fıstıktır; "içi" eki gıdayı değiştirmez.
    "antep fıstığı içi": r"^nuts, pistachio nuts, raw$",
    # TR tariflerinde "hindistan cevizi" kuru/rendelenmiş üründür (raw taze et
    # değil); hepsi 12108 "dried (desiccated), not sweetened" kaydına gider.
    "rendelenmiş hindistancevizi": r"^nuts, coconut meat, dried \(desiccated\), not sweetened$",
    "rendelenmiş hindistan cevizi": r"^nuts, coconut meat, dried \(desiccated\), not sweetened$",
    "hindistan cevizi": r"^nuts, coconut meat, dried \(desiccated\), not sweetened$",
    "hindistan cevizi rendesi": r"^nuts, coconut meat, dried \(desiccated\), not sweetened$",
    "hindistan cevizi tozu": r"^nuts, coconut meat, dried \(desiccated\), not sweetened$",
    "hindistan cevizi unu": r"^nuts, coconut meat, dried \(desiccated\), not sweetened$",

    # --- Meyveler ---
    "muz": r"^bananas, raw$",
    "olgun muz": r"^bananas, raw$",
    "elma": r"^apples, raw, with skin",
    "kırmızı elma": r"^apples, raw, with skin",
    "yeşil elma": r"^apples, raw, with skin",
    "armut": r"^pears, raw",
    "portakal": r"^oranges, raw, all commercial varieties$",
    "portakal suyu": r"^orange juice, raw \(includes",
    "portakal kabuğu rendesi": r"^orange peel, raw$",
    "mandalina": r"^tangerines, \(mandarin oranges\), raw$",
    "limon": r"^lemons, raw, without peel$",
    "limon kabuğu": r"^lemon peel, raw$",
    "limon kabuğu rendesi": r"^lemon peel, raw$",
    "greyfurt": r"^grapefruit, raw, pink and red, all areas$",
    "çilek": r"^strawberries, raw$",
    "yaban mersini": r"^blueberries, raw$",
    "ahududu": r"^raspberries, raw$",
    "frambuaz": r"^raspberries, raw$",
    "böğürtlen": r"^blackberries, raw$",
    "böğürtlen ve frambuaz": r"^raspberries, raw$",
    "orman meyvesi": r"^blueberries, raw$",
    "orman meyveleri": r"^blueberries, raw$",
    "kırmızı orman meyveleri": r"^raspberries, raw$",
    "karışık kırmızı orman meyvesi": r"^raspberries, raw$",
    "dondurulmuş kırmızı orman meyvesi": r"^raspberries, frozen, red, unsweetened",
    "dondurulmuş vişne": r"^cherries, sour, red, frozen, unsweetened",
    "kiraz": r"^cherries, sweet, raw$",
    "vişne": r"^cherries, sour, red, raw$",
    "avokado": r"^avocados, raw, all commercial varieties$",
    "karpuz": r"^watermelon, raw$",
    "kavun": r"^melons, cantaloupe, raw$",
    "üzüm": r"^grapes, red or green \(european type, such as thompson seedless\), raw$",
    "kivi": r"^kiwifruit, green, raw$",
    "ananas": r"^pineapple, raw, all varieties$",
    "mango": r"^mangos, raw$",
    "şeftali": r"^peaches, yellow, raw",
    "nektarin": r"^nectarines, raw$",
    "erik": r"^plums, raw$",
    "kayısı": r"^apricots, raw$",
    "incir": r"^figs, raw$",
    "nar": r"^pomegranates, raw$",
    "cennet hurması": r"^persimmons, japanese, raw$",

    # --- Sebzeler ve Yeşillikler ---
    "domates": r"^tomatoes, red, ripe, raw, year round average$",
    "çeri domates": r"^tomatoes, red, ripe, raw, year round average$",
    "cherry domates": r"^tomatoes, red, ripe, raw, year round average$",
    "salatalık": r"^cucumber, with peel, raw$",
    "havuç": r"^carrots, raw$",
    "kabak": r"^squash, summer, all varieties, raw$",
    "bal kabağı": r"^pumpkin, raw$",
    "balkabağı": r"^pumpkin, raw$",
    "patlıcan": r"^eggplant, raw$",
    "patates": r"^potatoes, flesh and skin, raw$",
    "tatlı patates": r"^sweet potato, raw, unprepared",
    "soğan": r"^onions, raw$",
    "kuru soğan": r"^onions, raw$",
    "mor soğan": r"^onions, raw$",
    "kırmızı soğan": r"^onions, raw$",
    "taze soğan": r"^onions, spring or scallions \(includes tops and bulb\), raw$",
    "soğan suyu": r"^onions, raw$",
    "sarımsak": r"^garlic, raw$",
    "taze sarımsak": r"^garlic, raw$",
    "ıspanak": r"^spinach, raw$",
    "bebek ıspanak": r"^spinach, raw$",
    "pazı": r"^chard, swiss, raw$",
    "karalahana": r"^kale, raw$",
    "kale": r"^kale, raw$",
    "marul": r"^lettuce, cos or romaine, raw$",
    "kıvırcık": r"^lettuce, cos or romaine, raw$",
    "roka": r"^arugula, raw$",
    "maydanoz": r"^parsley, fresh$",
    "dereotu": r"^dill weed, fresh$",
    "taze nane": r"^spearmint, fresh$",
    "nane": r"^spearmint, dried",
    "kuru nane": r"^spearmint, dried",
    "semizotu": r"^purslane, raw$",
    "taze kişniş": r"^coriander \(cilantro\) leaves, raw$",
    "fesleğen": r"^basil, fresh$",
    "taze fesleğen": r"^basil, fresh$",
    "brokoli": r"^broccoli, raw$",
    "karnabahar": r"^cauliflower, raw$",
    "lahana": r"^cabbage, raw$",
    "kırmızı lahana": r"^cabbage, red, raw$",
    "mor lahana": r"^cabbage, red, raw$",
    "brüksel lahanası": r"^brussels sprouts, raw$",
    "mantar": r"^mushrooms, white, raw$",
    "kültür mantarı": r"^mushrooms, white, raw$",
    "kestane mantarı": r"^mushrooms, brown, italian, or crimini, raw$",
    "istiridye mantarı": r"^mushrooms, oyster, raw$",
    "pancar": r"^beets, raw$",
    "kereviz": r"^celery, raw$",
    "enginar": r"^artichokes, \(globe or french\), raw$",
    "kuşkonmaz": r"^asparagus, raw$",
    "yeşil biber": r"^peppers, sweet, green, raw$",
    "çarliston biber": r"^peppers, sweet, green, raw$",
    "sivri biber": r"^peppers, sweet, green, raw$",
    "kapya biber": r"^peppers, sweet, red, raw$",
    "kırmızı biber": r"^peppers, sweet, red, raw$",
    "közlenmiş kırmızı biber": r"^peppers, sweet, red, cooked, boiled, drained, without salt$",
    "sarı biber": r"^peppers, sweet, yellow, raw$",
    "acı biber": r"^peppers, hot chili, green, raw$",
    "jalapeno": r"^peppers, jalapeno, raw$",
    "yeşil zeytin": r"^olives, pickled, canned or bottled, green$",
    "siyah zeytin": r"^olives, ripe, canned \(small-extra large\)$",
    "zeytin": r"^olives, ripe, canned \(small-extra large\)$",
    "mısır": r"^corn, sweet, yellow, raw$",
    "haşlanmış mısır": r"^corn, sweet, yellow, cooked, boiled, drained, without salt$",
    "konserve mısır": r"^corn, sweet, yellow, canned, whole kernel, drained solids$",
    "bezelye": r"^peas, green, raw$",
    "haşlanmış bezelye": r"^peas, green, cooked, boiled, drained, without salt$",
    "taze fasulye": r"^beans, snap, green, raw$",
    "kornişon turşu": r"^pickles, cucumber, sour$",
    "turşu": r"^pickles, cucumber, sour$",

    # --- Et, Tavuk, Balık ve Deniz Ürünleri ---
    "tavuk göğsü": r"^chicken, broilers or fryers, breast, meat only, cooked, roasted$",
    "çiğ tavuk göğsü": r"^chicken, broiler or fryers, breast, (?:skinless, boneless, )?meat only, raw$",
    # Tarif gramajı çiğ ağırlıktır -> çiğ kayıt (genel eşleme kuralı).
    "tavuk bonfile": r"^chicken, broiler or fryers, breast, (?:skinless, boneless, )?meat only, raw$",
    # "Haşlanmış" açıkça yazdığı için pişmiş (stewed) kayıt.
    "haşlanmış tavuk göğsü": r"^chicken, broilers or fryers, breast, meat only, cooked, stewed$",
    "tavuk but": r"^chicken, broilers or fryers, thigh, meat only, cooked, roasted$",
    "hindi": r"^turkey, whole, meat only, raw$",
    "hindi göğsü": r"^turkey, whole, breast, meat only, cooked, roasted$",
    "hindi füme": r"^turkey breast, sliced, prepackaged$",
    "dana kıyma": r"^beef, ground, 90% lean meat / 10% fat, raw$",
    "yağsız dana kıyma": r"^beef, ground, 95% lean meat / 5% fat, raw$",
    # Tariflerde geçen kıyma varyantları: yağ oranı belirtilmemişse %90 yağsız
    # (daha yağlı olan) seçilir; böylece kalori/yağ eksik gösterilmez.
    "kıyma": r"^beef, ground, 90% lean meat / 10% fat, raw$",
    "az yağlı kıyma": r"^beef, ground, 90% lean meat / 10% fat, raw$",
    "az yağlı dana kıyma": r"^beef, ground, 90% lean meat / 10% fat, raw$",
    "yağsız kıyma": r"^beef, ground, 95% lean meat / 5% fat, raw$",
    "dana biftek": r"^beef, loin, top sirloin cap steak, boneless, separable lean only, trimmed to 1/8\" fat, all grades, raw$",
    "dana kuşbaşı": r"^beef, round, top round roast, boneless, separable lean only, trimmed to 0\" fat, all grades, raw$",
    "somon": r"^fish, salmon, atlantic, wild, raw$",
    "fırında somon": r"^fish, salmon, atlantic, wild, cooked, dry heat$",
    "ton balığı": r"^fish, tuna, light, canned in water, drained solids",
    "konserve ton balığı": r"^fish, tuna, light, canned in water, drained solids",
    "levrek": r"^fish, sea bass, mixed species, raw$",
    "karides": r"^crustaceans, shrimp, mixed species, raw",

    # --- Ekmekler ve Hamur İşleri ---
    "tam buğday ekmeği": r"^bread, whole-wheat, commercially prepared$",
    "tambuğday ekmeği": r"^bread, whole-wheat, commercially prepared$",
    "çavdar ekmeği": r"^bread, rye$",
    "ekmek": r"^bread, white, commercially prepared",
    "normal ekmek": r"^bread, white, commercially prepared",
    "köy ekmeği": r"^bread, wheat$",
    "tortilla": r"^tortillas, ready-to-bake or -fry, flour",
    "tortilla lavaş": r"^tortillas, ready-to-bake or -fry, flour",
    "lavaş": r"^tortillas, ready-to-bake or -fry, flour",
    "tam buğday lavaş": r"^tortillas, ready-to-bake or -fry, whole wheat",
    "tam buğday mini tortilla": r"^tortillas, ready-to-bake or -fry, whole wheat",
    "wasa": r"^crackers, crispbread, rye$",
    "makarna": r"^pasta, dry, unenriched$",
    "tam buğday makarna": r"^pasta, whole-wheat, dry",
    "şekersiz granola": r"^cereals ready-to-eat, granola, homemade$",

    # --- Baharatlar, Mayalar ve Kabartıcılar ---
    "tuz": r"^salt, table$",
    "kaya tuzu": r"^salt, table$",
    "deniz tuzu": r"^salt, table$",
    "karabiber": r"^spices, pepper, black$",
    "tarçın": r"^spices, cinnamon, ground$",
    "çubuk tarçın": r"^spices, cinnamon, ground",
    "toz tarçın": r"^spices, cinnamon, ground$",
    "kimyon": r"^spices, cumin seed$",
    "kekik": r"^spices, thyme, dried$",
    "dağ kekiği": r"^spices, thyme, dried$",
    "pul biber": r"^spices, pepper, red or cayenne$",
    "kırmızı toz biber": r"^spices, paprika$",
    "toz biber": r"^spices, paprika$",
    "tatlı toz biber": r"^spices, paprika$",
    "sarımsak tozu": r"^spices, garlic powder$",
    "soğan tozu": r"^spices, onion powder$",
    "zencefil": r"^ginger root, raw$",
    "taze zencefil": r"^ginger root, raw$",
    "toz zencefil": r"^spices, ginger, ground$",
    "zerdeçal": r"^spices, turmeric, ground$",
    "toz zerdeçal": r"^spices, turmeric, ground$",
    "köri": r"^spices, curry powder$",
    "karanfil": r"^spices, cloves, ground$",
    "muskat": r"^spices, nutmeg, ground$",
    "kakule": r"^spices, cardamom$",
    "vanilya": r"^vanilla extract$",
    "vanilya özütü": r"^vanilla extract$",
    "şekersiz vanilya": r"^vanilla extract$",
    "şekersiz vanilin": r"^vanilla extract$",
    "karbonat": r"^leavening agents, baking soda$",
    "kabartma tozu": r"^leavening agents, baking powder, double-acting, sodium aluminum sulfate$",
    "kuru maya": r"^leavening agents, yeast, baker's, active dry$",
    "yaş maya": r"^leavening agents, yeast, baker's, compressed$",
    "toz jelatin": r"^gelatins, dry powder, unsweetened$",
    "kakao": r"^cocoa, dry powder, unsweetened$",
    "kakao tozu": r"^cocoa, dry powder, unsweetened$",
    "şekersiz kakao": r"^cocoa, dry powder, unsweetened$",
    "bitter çikolata": r"^chocolate, dark, 70-85% cacao solids$",
    "filtre kahve": r"^beverages, coffee, brewed, prepared with tap water$",
    "türk kahvesi": r"^beverages, coffee, brewed, prepared with tap water$",
    "espresso": r"^beverages, coffee, brewed, espresso, restaurant-prepared$",
    "yeşil çay": r"^beverages, tea, green, brewed, regular$",
    "siyah çay": r"^beverages, tea, black, brewed, prepared with tap water$",
    # Musluk suyu: 0 kcal, 0 makro. USDA porsiyon verisinde cup/tbsp/tsp satırı
    # YOKTUR; hacimle ölçülen su bu yüzden hâlâ çözülemez kalır (yoğunluk mirası
    # yasağı). Gram ile verilen su ise artık hesaplanabilir.
    "su": r"^beverages, water, tap, municipal$",
    "soğuk su": r"^beverages, water, tap, municipal$",
    "kaynar su": r"^beverages, water, tap, municipal$",
    "sıcak su": r"^beverages, water, tap, municipal$",
    "ılık su": r"^beverages, water, tap, municipal$",
    "buz": r"^beverages, water, tap, municipal$",

    # --- USDA SR Legacy'de Doğrudan Olmayanlar / Özel Formülasyonlar (None) ---
    "maden suyu": None,
    "soda": None,
    "sumak": None,
    "cajun baharatı": None,
    "kajun baharatı": None,
    "matcha": None,
    "protein tozu": None,
    "whey proteini": None,
    "kazein proteini": None,
    "vegan protein tozu": None,
    "proteinli pancake tozu": None,
    "karnıyarık otu tozu": None,
    "psyllium": None,
    "psyllium husk": None,
    "dut şekeri": None,
    # Kurutulmuş dut USDA SR Legacy'de YOKTUR; tek dut kaydı 09190 "Mulberries,
    # raw" yani TAZE duttur. Kurutma suyu uçurur, 100 g kuru dut 100 g taze duta
    # eşit değildir ("kurutulmuş kayısı -> taze kayısı" hatasının aynısı).
    "kuru dut": None,
    "dut kurusu": None,
    "dut kurusu (öğütülmüş)": None,
    # Biber salçası yoğunlaştırılmış ve tuzludur; USDA'daki karşılık adayı 11821
    # "Peppers, sweet, red, raw" ÇİĞ biberdir. Su oranı ve sodyum uyuşmaz.
    "biber salçası": None,
    # İşlenmiş ürün ≠ bütün meyve: hurma şurubu ve suyu yoğunlaştırılmış/süzülmüş
    # şeker çözeltileridir; 09087 (Dates, deglet noor) bütün meyvenin bileşimidir.
    # "hurma ezmesi" bu kuralın DIŞINDADIR: ezme bütün hurmanın kendisidir,
    # bileşimi değişmez -> eşleme korunur (bkz. YOGUNLUK_MIRAS_ALMAYANLAR).
    "hurma şurubu": None,
    "hurma suyu": None,
    "hibiskus": None,
    "turşu suyu": None,
    "stevia": None,
    # TR sade kefir çoğunlukla tam yağlıdır; USDA'daki tek kayıt (01289) lowfat
    # 43 kcal/100g olduğu için ±%15 bandının dışında kalır -> eşleme yapılmaz.
    "kefir": None,
    "sade kefir": None,
    # Şeker ilavesiz / tatlandırıcılı çikolatalar: USDA SR Legacy'de karşılığı yok
    # (maltitol-eritritol formülasyonları kakao yüzdesinden bağımsız kalori verir).
    "şekersiz bitter çikolata": None,
    "şeker ilavesiz bitter çikolata": None,
    "şekersiz beyaz çikolata": None,
    "şekersiz çikolata": None,
    "şeker ilavesiz proteinli çikolata": None,
    # TR pazarına özgü marka/formülasyon ürünleri.
    "eti burçak bisküvi": None,
    "örgü peynir": None,
    "light ketçap": None,
    "pirinç yufkası": None,
    "şekersiz hindistan cevizi sütü": None,
    # Şeker oranı üretici bazlı değişir; USDA elma suyu (09410) ile ±%15 bandı
    # doğrulanmadan eşlenmez.
    "elma suyu konsantresi": None,
    # Sodyum oranı TR üreticilerinde çok değişken; per-nutrient "sodyum bilinmiyor"
    # mekanizması kurulana kadar fail-closed.
    "domates sosu": None,
    "dana jambon": None,
    "dana füme": None,
    "dana füme et": None,
    # Hangi parça olduğu belirsiz (göğüs/but/kanat yağ oranı 3 kata kadar değişir).
    "tavuk": None,
}

# ============================================================================
# YOĞUNLUK MİRASI ALMAYAN MALZEMELER
# ============================================================================
# Genel eşleme kuralı: "Hacim ölçüsünde yoğunluk hedef kaydın kendi USDA portion
# verisinden gelir." Aşağıdaki TR malzemeler besin bileşimi açısından hedef USDA
# kaydıyla aynı, ancak FİZİKSEL FORMU farklıdır (öğütülmüş / patlatılmış). Hedefin
# cup/tbsp/tsp porsiyonu bu forma ait olmadığı için devralınmaz; bu malzemeler
# hacimle ölçüldüğünde fail-closed olarak çözülemez kalır.
#
# - badem unu -> 12062 (blanched almonds): USDA "cup whole kernels" = 145 g,
#   bütün bademin yoğunluğudur; öğütülmüş unun değil.
# - karabuğday patlağı -> 20009 (roasted groats, dry): USDA "cup" = 164 g,
#   bütün tanenin yoğunluğudur; patlatılmış ürünün değil.
# - fındık ezmesi -> 12120 (hazelnuts or filberts): USDA "cup chopped" = 115 g,
#   bütün/kıyılmış fındığın yoğunluğudur; sürülebilir ezmenin değil. Besin
#   bileşimi aynı gıda ve aynı yağ oranı olduğu için eşleme KORUNUR.
# - hurma ezmesi -> 09087 (dates, deglet noor): USDA "cup chopped" = 147 g,
#   doğranmış bütün hurmanın yoğunluğudur; sıkıştırılmış ezmenin değil. Ezme
#   bütün hurmanın kendisi olduğu için bileşim değişmez, eşleme KORUNUR.
YOGUNLUK_MIRAS_ALMAYANLAR: frozenset[str] = frozenset({
    "badem unu",
    "karabuğday patlağı",
    "fındık ezmesi",
    "hurma ezmesi",
})

# Hacim ve adet regex filtreleri
RE_CUP = re.compile(r"\bcup\b", re.I)
RE_TBSP = re.compile(r"\b(tbsp|tablespoon)\b", re.I)
RE_TSP = re.compile(r"\b(tsp|teaspoon)\b", re.I)
# Sıvı kayıtlarda birim hacim porsiyonları. Tam eşleşme (fullmatch) şarttır:
# 'bottle 8 fl oz' bir kap, 'ice cube (3/4 fl oz)' bir parçadır; ikisi de
# birim hacim değildir ve yoğunluk türetmesinde kullanılamaz.
RE_FL_OZ_EXACT = re.compile(r"(?:1\s*)?fl\.?\s*oz\.?", re.I)
RE_LITER_EXACT = re.compile(r"(?:1\s*)?(?:liter|litre|l)", re.I)
RE_ML_EXACT = re.compile(r"(?:1\s*)?(?:ml|milliliter|millilitre)", re.I)

# US customary: 1 cup = 8 fl oz = 236.5882365 ml (tanım gereği, ölçüm değil)
FL_OZ_PER_US_CUP = 8.0
ML_PER_US_CUP = 236.5882365

RE_CONTAINER_VOLUME = re.compile(r"\b(cup|tbsp|tablespoon|tsp|teaspoon|pint|quart|gallon|can|package|bottle|jar|serving|nlea|bar|cake|pat|fl oz|cubic)\b", re.I)
RE_COUNT_IN_PAREN = re.compile(r"\((\d+)\s+(?:whole\s+)?(?:kernels|halves|nuts|almonds|pieces|units)\)", re.I)

RE_PIECE_MODIFIERS = {
    "piece": re.compile(r"\b(piece|unit|each|item|whole|fruit|egg|almond|hazelnut|walnut|cashew|kernel|cherry|berry|clove|date|olive|figs?|prunes?|crispbread)\b", re.I),
    "cherry": re.compile(r"\bcherry\b", re.I),
    "medium": re.compile(r"\bmedium\b", re.I),
    "large": re.compile(r"\blarge\b", re.I),
    "small": re.compile(r"\bsmall\b", re.I),
    "extra_large": re.compile(r"\bextra large\b", re.I),
    "slice": re.compile(r"\bslice\b", re.I),
    "clove": re.compile(r"\bclove\b", re.I),
    "leaf": re.compile(r"\b(leaf|leaves)\b", re.I),
    "sprig": re.compile(r"\bsprig\b", re.I),
    "stalk": re.compile(r"\bstalk\b", re.I),
    "head": re.compile(r"\bhead\b", re.I),
    "date": re.compile(r"\bdate\b", re.I),
    "olive": re.compile(r"\bolive\b", re.I),
    "berry": re.compile(r"\b(?:berry|berries|raspberr(?:y|ies)|strawberr(?:y|ies)|blueberr(?:y|ies))\b", re.I),
    "nut": re.compile(r"\b(nut|nuts)\b", re.I),
    "kernel": re.compile(r"\bkernel\b", re.I),
}


def _arsiv_yolunu_bul(verilen_zip: str | None) -> Path:
    if verilen_zip and Path(verilen_zip).exists():
        return Path(verilen_zip)
    for aday in USDA_ZIP_ADRESLERI:
        p = Path(aday)
        if p.exists():
            return p
    raise FileNotFoundError(
        f"USDA SR Legacy arşivi bulunamadı. Denenen yollar: {USDA_ZIP_ADRESLERI}"
    )


def _taban_dizin(z: zipfile.ZipFile) -> str:
    for ad in z.namelist():
        if ad.endswith("/sr_legacy_food.csv"):
            return ad[: -len("sr_legacy_food.csv")]
    raise RuntimeError("Arşivde sr_legacy_food.csv bulunamadı")


def _csv_oku(z: zipfile.ZipFile, taban: str, dosya_adi: str):
    with z.open(taban + dosya_adi) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))


def _sayi_ve_birim_ayikla(modifier: str) -> str:
    return modifier.strip()


def build_ingredient_map(
    zip_path: Path,
    core_foods_csv: Path,
    out_json: Path,
    out_provenance: Path,
) -> dict[str, Any]:
    """USDA arşivi ve core_foods ile malzeme eşleştirme haritasını inşa eder."""
    with open(core_foods_csv, encoding="utf-8", newline="") as f:
        core_foods = {row["food_id"]: row for row in csv.DictReader(f)}

    with zipfile.ZipFile(zip_path) as z:
        taban = _taban_dizin(z)

        # fdc_id <-> NDB
        ndb_to_fdc: dict[str, str] = {}
        fdc_to_ndb: dict[str, str] = {}
        for satir in _csv_oku(z, taban, "sr_legacy_food.csv"):
            ndb = satir["NDB_number"].strip().zfill(5)
            fdc = satir["fdc_id"].strip()
            ndb_to_fdc[ndb] = fdc
            fdc_to_ndb[fdc] = ndb

        # food_portion.csv: fdc_id -> porsiyon kayıtları
        raw_portions: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for satir in _csv_oku(z, taban, "food_portion.csv"):
            fdc = satir["fdc_id"].strip()
            try:
                amount = float(satir["amount"]) if satir["amount"] else 1.0
                gram_weight = float(satir["gram_weight"]) if satir["gram_weight"] else 0.0
            except ValueError:
                continue
            if amount <= 0 or gram_weight <= 0:
                continue
            raw_portions[fdc].append(
                {
                    "portion_id": satir.get("id"),
                    "amount": amount,
                    "modifier": satir.get("modifier", "").strip(),
                    "gram_weight": gram_weight,
                    "gram_per_unit": round(gram_weight / amount, 4),
                }
            )

    # USDA gıdaları name_en arama indeksi
    usda_by_name = list(core_foods.values())

    ingredient_map: dict[str, dict[str, Any]] = {}
    mapped_count = 0
    unmapped_count = 0
    no_usda_count = 0

    for tr_ad, desen in sorted(MALZEME_DESENLERI.items(), key=lambda x: x[0]):
        if desen is None:
            no_usda_count += 1
            ingredient_map[tr_ad] = {
                "ad": tr_ad,
                "food_id": None,
                "food_name_en": None,
                "status": "no_usda_equivalent",
                "unresolvable_reason": "USDA SR Legacy veri tabanında doğrudan kimyasal eşdeğeri yok veya su/buz gibi kalorisiz madde",
                "density_cup_g": None,
                "density_tbsp_g": None,
                "density_tsp_g": None,
                "piece_weights_g": {},
                "portions": [],
            }
            continue

        rx = re.compile(desen, re.I)
        eslesenler = [g for g in usda_by_name if rx.search(g["name_en"])]

        if not eslesenler:
            unmapped_count += 1
            ingredient_map[tr_ad] = {
                "ad": tr_ad,
                "food_id": None,
                "food_name_en": None,
                "status": "unmapped",
                "unresolvable_reason": f"Arama deseni core_foods tablosunda eşleşmedi: {desen}",
                "density_cup_g": None,
                "density_tbsp_g": None,
                "density_tsp_g": None,
                "piece_weights_g": {},
                "portions": [],
            }
            continue

        # En spesifik / en kısa ismi seç (canonical SR Legacy food)
        gida = min(eslesenler, key=lambda g: len(g["name_en"]))
        food_id = gida["food_id"]
        fdc = ndb_to_fdc.get(food_id)
        portions = raw_portions.get(fdc, []) if fdc else []

        # Hacim yoğunlukları
        cup_g: float | None = None
        tbsp_g: float | None = None
        tsp_g: float | None = None

        # 1. Doğrudan porsiyon araması
        for p in portions:
            mod = p["modifier"]
            if RE_CUP.search(mod) and cup_g is None:
                cup_g = p["gram_per_unit"]
            if RE_TBSP.search(mod) and tbsp_g is None:
                tbsp_g = p["gram_per_unit"]
            if RE_TSP.search(mod) and tsp_g is None:
                tsp_g = p["gram_per_unit"]

        # 1b. Sıvı kayıtlarda `fl oz` / `liter` porsiyonundan cup türetmesi.
        #     USDA bazı sıvı kayıtlarında (14429 musluk suyu, 14210 espresso)
        #     cup satırı yoktur ama fl oz ve liter satırı vardır. US tanımı
        #     gereği 1 cup = 8 fl oz olduğundan bu bir varsayım değil birim
        #     çevrimidir. Kaynak DAİMA kaydın KENDİ porsiyon verisidir; başka
        #     kayıttan yoğunluk devralınmaz (yoğunluk mirası yasağı).
        #     Modifier tam eşleşmeli: 'bottle 8 fl oz' ve 'ice cube (3/4 fl oz)'
        #     gibi kap/parça satırları birim hacim değildir, kullanılmaz.
        if cup_g is None and tbsp_g is None and tsp_g is None:
            for p in portions:
                mod_norm = p["modifier"].strip().lower()
                if RE_FL_OZ_EXACT.fullmatch(mod_norm):
                    cup_g = round(p["gram_per_unit"] * FL_OZ_PER_US_CUP, 4)
                    break
                if RE_LITER_EXACT.fullmatch(mod_norm):
                    cup_g = round(
                        p["gram_per_unit"] * ML_PER_US_CUP / 1000.0, 4
                    )
                    break
                if RE_ML_EXACT.fullmatch(mod_norm):
                    cup_g = round(p["gram_per_unit"] * ML_PER_US_CUP, 4)
                    break

        # 2. Hacim dönüşüm türetmeleri (US standart: 1 cup = 16 tbsp = 48 tsp)
        if cup_g is not None:
            if tbsp_g is None:
                tbsp_g = round(cup_g / 16.0, 4)
            if tsp_g is None:
                tsp_g = round(cup_g / 48.0, 4)
        elif tbsp_g is not None:
            if cup_g is None:
                cup_g = round(tbsp_g * 16.0, 4)
            if tsp_g is None:
                tsp_g = round(tbsp_g / 3.0, 4)
        elif tsp_g is not None:
            if tbsp_g is None:
                tbsp_g = round(tsp_g * 3.0, 4)
            if cup_g is None:
                cup_g = round(tsp_g * 48.0, 4)

        # 3. Yoğunluk mirası yasağı: TR malzemesi hedef USDA kaydından fiziksel
        #    olarak farklı bir formdaysa (öğütülmüş / patlatılmış), hedefin hacim
        #    porsiyonu bu malzemeye ait DEĞİLDİR ve devralınmaz.
        if tr_ad in YOGUNLUK_MIRAS_ALMAYANLAR:
            cup_g = None
            tbsp_g = None
            tsp_g = None

        # Adet ağırlıkları
        piece_weights: dict[str, float] = {}
        for p in portions:
            mod = p["modifier"]
            is_volume = bool(RE_CONTAINER_VOLUME.search(mod))

            # Parantez içi çoklu adet hesabı (örn. 'oz (23 whole kernels)' -> 28.35 / 23 = 1.23g)
            m_count = RE_COUNT_IN_PAREN.search(mod)
            if m_count:
                adet_sayisi = int(m_count.group(1))
                if adet_sayisi > 0:
                    birim_g = round(p["gram_weight"] / adet_sayisi, 2)
                    if "piece" not in piece_weights:
                        piece_weights["piece"] = birim_g
                    if "kernel" not in piece_weights:
                        piece_weights["kernel"] = birim_g
                    if "nut" not in piece_weights:
                        piece_weights["nut"] = birim_g

            # Eğer hacim/paket ifadesi değilse doğrudan adet modifiyerlerini eşle
            if not is_volume:
                for key, rx_mod in RE_PIECE_MODIFIERS.items():
                    if rx_mod.search(mod) and key not in piece_weights:
                        piece_weights[key] = p["gram_per_unit"]

        # Varsayılan "adet" ağırlığı:
        # Yumurta ve kümes hayvanları için mutfak standardı "large" (50g),
        # meyve/sebzeler için "medium" (orta boy) veya "piece", çeri domates için "cherry".
        if tr_ad in ("yumurta", "haşlanmış yumurta") or "egg" in gida["name_en"].lower():
            default_piece = piece_weights.get("large") or piece_weights.get("medium")
        elif tr_ad == "çeri domates":
            default_piece = piece_weights.get("cherry") or piece_weights.get("small") or 17.0
        elif tr_ad in ("badem", "fındık", "ceviz", "antep fıstığı", "kaju"):
            default_piece = (
                piece_weights.get("piece")
                or piece_weights.get("kernel")
                or piece_weights.get("nut")
                or (list(piece_weights.values())[0] if piece_weights else None)
            )
        else:
            default_piece = (
                piece_weights.get("medium")
                or piece_weights.get("piece")
                or piece_weights.get("large")
                or piece_weights.get("whole")
                or (list(piece_weights.values())[0] if piece_weights else None)
            )
        if default_piece is not None:
            piece_weights["default"] = default_piece

        mapped_count += 1
        ingredient_map[tr_ad] = {
            "ad": tr_ad,
            "food_id": food_id,
            "food_name_en": gida["name_en"],
            "status": "mapped",
            "unresolvable_reason": None,
            "density_cup_g": cup_g,
            "density_tbsp_g": tbsp_g,
            "density_tsp_g": tsp_g,
            "piece_weights_g": piece_weights,
            "portions": portions,
        }

    # Çıktı JSON dosyasını yaz
    out_json.parent.mkdir(parents=True, exist_ok=True)
    cikti_icerik = json.dumps(ingredient_map, ensure_ascii=False, indent=2) + "\n"
    with open(out_json, "w", encoding="utf-8", newline="\n") as f:
        f.write(cikti_icerik)

    # SHA256 provenans dosyası
    sha256 = hashlib.sha256(cikti_icerik.encode("utf-8")).hexdigest()
    provenans = {
        "dataset": "ingredient_nutrition_map",
        "version": "usda_sr_legacy_v1",
        "sha256": sha256,
        "byte_count": len(cikti_icerik.encode("utf-8")),
        "total_ingredients": len(ingredient_map),
        "mapped_count": mapped_count,
        "unmapped_count": unmapped_count,
        "no_usda_count": no_usda_count,
        "source_archive": str(zip_path.name),
        "source_core_foods": str(core_foods_csv.name),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    with open(out_provenance, "w", encoding="utf-8", newline="\n") as f:
        json.dump(provenans, f, ensure_ascii=False, indent=2)
        f.write("\n")

    return provenans


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", dest="zip_path", help="USDA zip arşivi yolu")
    parser.add_argument("--core-foods", default=CORE_FOODS_CSV, help="core_foods CSV yolu")
    parser.add_argument("--out", default=VARSAYILAN_CIKTI, help="Çıktı JSON dosya yolu")
    parser.add_argument("--provenance", default=VARSAYILAN_PROVENANS, help="Provenans JSON dosya yolu")
    args = parser.parse_args(argv)

    zip_path = _arsiv_yolunu_bul(args.zip_path)
    core_foods_csv = Path(args.core_foods)
    out_json = Path(args.out)
    out_provenance = Path(args.provenance)

    print(f"USDA SR Legacy arşivi okunuyor: {zip_path}")
    print(f"Core foods CSV okunuyor: {core_foods_csv}")
    provenans = build_ingredient_map(zip_path, core_foods_csv, out_json, out_provenance)

    print("=" * 60)
    print("MALZEME EŞLEME KATALOĞU BAŞARIYLA ÜRETİLDİ")
    print("=" * 60)
    print(f"Toplam malzeme      : {provenans['total_ingredients']}")
    print(f"Eşleşen (mapped)    : {provenans['mapped_count']}")
    print(f"Eşleşmeyen (unmapped): {provenans['unmapped_count']}")
    print(f"USDA karşılığı yok  : {provenans['no_usda_count']}")
    print(f"Dosya               : {out_json} ({provenans['byte_count']:,} bayt)")
    print(f"SHA-256             : {provenans['sha256']}")
    print(f"Provenans           : {out_provenance}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
