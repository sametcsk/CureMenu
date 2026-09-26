# Mimari Karar: P0-3 — 14 büyük alerjenin kapsamı, bölme kontrolü, alias öneri hattı

26 Eylül 2026. **Kurucu onayı alındı** (aşağıda "Kurucu kararları"). Uygulama P0-3a ile başlar. Klinik içerik
(`clinical-safety-review`) bu dokümanın her kural önerisini veto edebilir.
İlgili: `handoff_context.md` §11.4-17, §11.4-20, §11.5.0; ilkeler 2, 3, 4, 5, 7.
Ölçüm: scratchpad `p0_3_olcum.py`, ham çıktı `.tmp/reports/p0_3_olcum.json` (commit edilmez).

## 0. Kurucu kararları (26 Eylül 2026)

- Tasarım onaylandı. Sıra: **önce P0-3a** (P0 sızıntı), sonra kalan kapsam.
- **P0-3a — tek bölücü:** alerji değerini bölen TEK fonksiyon; `cozumle_profil` ve `check_rules`
  ikisi de onu kullanır, ikinci bölme yolu kalmaz. Önce ayraçlar (`,` `;` `/` `-` `ve` `ile`),
  sonra boşluk bölmesi yalnız her parça registry veya katalog alias'ıyla tam eşleşiyorsa. Dolgu
  kelime soyma aynen korunur.
- **Tanınmayan parça:** değer `unresolved` → 422 (fail-closed); kısmi çözümle devam edilmez.
  Tanınan parça yine kısıtlanır (güvenli üst küme).
- **Değişmezler (tabana bağlı değil):** (1) çapraz yol: çözücünün `hard_avoid`'i → tarif yolu o
  terimi içeren her fikstür tarifini bloke eder; (2) sessiz düşme yok. Ters yön (tarif yolunun
  bloke edip çözücünün görmediği) yalnız bilgi.
- **Güvenlik kapısı iki kademe:** hızlı kapı (commit öncesi) ve tam kapı (push öncesi, CI);
  "hızlı kapı kırmızıysa commit yok; tam kapı kırmızıysa push yok". Tam kapı `pre-push` hook'uyla
  otomatik; `--no-verify` yasak.
- Fıstık üst kümesi (bölüm d) ve kapsam sırası (bölüm 7) olduğu gibi onaylandı.

## 1. Varsayımlar

- Referans liste: Türk Gıda Kodeksi Etiketleme Yönetmeliği ve AB 1169/2011 Ek II'deki 14 alerjen.
- Ölçüm ürün yolunda yapıldı: `resolve_food_constraints_from_snapshot` (çözücü, 422 kapısı) ve
  `suz_tarifleri` (tarif filtresi), dondurulmuş 146 tarif fikstürüyle, canlı DB'ye dokunmadan.
- "Sızıntı adayı" kelime tabanlı bir sezgiseldir; her aday elle doğrulandı (aşağıda).
- Tek başına tanınmayan alerjen bugün her yüzeyde fail-closed: HTTP yolları `422
  UNRESOLVED_PROFILE_HEALTH` (`src/routers/tools.py:631`), CureBot araçları `_unresolved_engeli`
  (`src/curebot_tools.py:198-200`). Bu bir kullanılabilirlik sorunudur, sızıntı değil.

## 2. Ölçüm: 14 alerjen (a)

Durum sütunu: `hard_avoid` = çözüldü ve kısıtlanıyor; `unresolved` = 422 (güvenli ama özellik
kilitli); **SESSİZ GEÇİŞ** = ne kısıtlanıyor ne 422 (P0).

| # | Alerjen | Registry kuralı | Katalog (kod: girdi) | "X alerjim var" sonucu | Bloke / 146 | Sızıntı ve notlar |
|---|---|---|---|---|---|---|
| 1 | Gluten içeren tahıllar | `disease-celiac-gluten:v1` (alan eşlemesi, v4); grup 27 alias | `wheat`: 6, `gluten_status=contains`: 8 | gluten/buğday: `hard_avoid` 27 · arpa: 1 · çavdar: 2 | 43 · 43 · 0 · 0 | 15 aday, **hepsi yanlış pozitif** (karabuğday, pirinç yufkası, glutensiz yulaf unu, "olgun muz"/"limonun" içindeki "un"). Düz yulaf açık klinik karar (§11.4-11). |
| 2 | Kabuklular | `allergy-shellfish:v1`, 10 alias | `shellfish`: 6 (midye/kalamar/istiridye dahil) | `hard_avoid` 10 · karides 1 · yengeç 1 | 0 | Fikstürde kabuklu yok. |
| 3 | Yumurta | `allergy-egg:v1`, 3 alias | `egg`: 1 | `hard_avoid` 3 | 36 | — |
| 4 | Balık | `allergy-fish:v1`, 8 alias | `fish`: 5 | `hard_avoid` 8 | 2 | — |
| 5 | Yer fıstığı | `allergy-peanut:v1`, 4 alias | `peanut`: 2 | `hard_avoid` 4 · "fıstık": `unresolved` | 15 · 18 | "fıstık" kararı: bölüm (d). |
| 6 | Soya | **yok** | `soy`: 2 (soya sütü, tofu) | `unresolved` | 2 | `soya sosu` yalnız gluten grubunda; soya alerjeni olarak bağlı değil. |
| 7 | Süt | `allergy-cow-milk:v1` (+ laktoz), 16 alias | `cow_milk`: 8 | `hard_avoid` 16 | 96 | 2 aday, **yanlış pozitif** (hindistan cevizi sütü). Menüde "Sütlaç" katalog boşluğu (F4, §11.4-20). |
| 8 | Sert kabuklu yemişler | **yok** (yalnız katalog) | `tree_nut`: 4 (fındık, ceviz, badem, badem sütü) | fındık/ceviz/badem: `hard_avoid` 1 · kaju, antep fıstığı, çam fıstığı, kuruyemiş, sert kabuklu yemiş: `unresolved` | 5 · 26 · 5 · 2 · 3 · 0 · 0 · 0 | Ceviz: 1 aday, yanlış pozitif (hindistancevizi). Kaju: 1 aday (quesadilla). |
| 9 | Kereviz | **yok** | **yok** | `unresolved` | 0 | Fikstürde kereviz yok. |
| 10 | Hardal | **yok** | **yok** | `unresolved` | 9 | 9 tarifi ham metin yolu bloke ediyor (`check_rules` ham iğne). |
| 11 | Susam | **yok** | **yok** | `unresolved` | 4 | **13 tahinli tarif**: susam çözülür de `tahin → susam` kurulmazsa 13 tarif sızar. Menüde "Tahinli simit" (§11.4-17). |
| 12 | Sülfit | **yok** | **yok** | `unresolved` | 0 | 7 aday (kuru kayısı/üzüm, sirke). Sülfit ürün/etiket düzeyinde; malzeme adından güvenilir çıkarılamaz. |
| 13 | Acı bakla (lupin) | **yok** | **yok** | `unresolved` | 0 | — |
| 14 | Yumuşakçalar | **yok** (kısmen `shellfish` içinde) | midye, kalamar, istiridye `shellfish` kodunda | "yumuşakça": `unresolved` · midye/kalamar: `hard_avoid` 1 · ahtapot: `unresolved` | 0 | AB ayrı sayar; bugün "kabuklu deniz ürünleri" midye ve kalamarı da blokluyor (fazla bloklama, güvenli yön). Ahtapot katalogda yok. |

**Tek alerjen yazımında sessiz geçiş: 0/31 yazım.** Hepsi `hard_avoid` ya da `unresolved`.

### ⚠ SESSİZ GEÇİŞLER (P0 bulguları)

| Yazım (tek alan değeri) | Çözücü | Tarif yolu (146) | Sonuç |
|---|---|---|---|
| `fındık susam` | `hard=['fındık']`, `unresolved=[]` → **422 yok** | **5 fındıklı** (Ev Yapımı Granola, Fit Kayısı Topları, …) + **17 susamlı/tahinli** tarif geçiyor | **Çift sızıntı.** Çözücü fındığı görüyor, `check_rules` ham "fındık susam" iğnesini bölemiyor ve fındığı da kaçırıyor. Üretim yollarının son `check_rules` denetimi aynı motor: LLM'in fındıklı planı da denetimden geçebilir. |
| `süt susam` | `hard` 16 süt terimi, `unresolved=[]` → **422 yok** | Süt bloke (0 sütlü), **10 susamlı/tahinli** tarif geçiyor | Susam sessizce düşüyor. |

Karşılaştırma (sızıntı yok): `fındık, susam` / `susam, fındık` (virgül) → `unresolved=['susam']`
→ 422 (T1-c). `susam soya`, `hardal kereviz` → bütün değer `unresolved` → 422. `fındık ceviz` →
ikisi de katalogda, 29 tarif bloke.

**Kök neden:** iki yol aynı değeri farklı bölüyor (ilke 4 ihlali). Çözücü `resolve_all` ile değerin
içindeki katalog terimini buluyor ve kalanını yok sayıyor. `check_rules` boşluklu değeri yalnız her
kelime katalogda tam alias ise bölüyor (`_katalog_tam_alias`, §11.4-17), aksi halde ham iğne
olarak arıyor.

## 3. Diyagram

```mermaid
flowchart TD
    V["alerji alanı değeri<br/>ör. 'fındık susam alerjim var'"] --> N[normalize: dolgu soy<br/>'alerjim var', 'alerjisi', 'yok']
    N --> S{"ayraç: virgül / 've' / '-' / boşluk"}
    S --> T1[parça 1]
    S --> T2[parça 2]
    T1 --> R{"tek çözücü (cozumle_profil)<br/>registry profile_aliases<br/>+ ingredient_groups aliases<br/>+ katalog alias"}
    T2 --> R
    R -- tanındı --> K[kural / katalog alerjeni → hard_avoid + provenans]
    R -- tanınmadı --> U["unresolved_profile_items<br/>(parça DEĞİL, bütün değer) → 422"]
    K --> C1[çözücü: hard_avoid]
    K --> C2[check_rules: aynı iğneler]
    C1 & C2 --> INV{{"çapraz yol değişmezi (yeni test):<br/>çözücünün hard_avoid'i ⇒ tarif yolu bloke"}}
    U --> F[fail-closed: HTTP 422 / araç hatası]
```

## 4. Bileşenler

### b) Bölme kontrolü (§11.4-17)

- **Tek bölücü:** değer normalize edilir (dolgu kelimeler soyulur), ayraçlarla (virgül, "ve",
  "-", boşluk) parçalanır. **Boşluk bölmesi** yalnız her parça bir registry `profile_aliases`,
  registry `ingredient_groups` alias'ı veya katalog alias'ı ile **tam** eşleşiyorsa geçerlidir
  (bugünkü `_katalog_tam_alias` kontrolünün registry'yi de kapsayan hali). Çok kelimeli alias'lar
  (yer fıstığı, antep fıstığı, kabuklu deniz ürünleri) açgözlü en uzun eşleşmeyle korunur.
- **Tanınmayan kelime:** bölme geçerli değilse ya da bir parça hiçbir yerde tanınmıyorsa **bütün
  değer** `unresolved_profile_items`'a girer → 422. Kısmi çözümle devam edilmez (fındığı çözüp
  susamı düşürmek bugünkü sızıntının ta kendisi).
- **Tek çözücü:** çözücü ve `check_rules` aynı bölünmüş iğne listesini kullanır
  (`cozumle_profil`, `src/quality/rule_engine.py:188`). `resolve_food_constraints`'in paralel
  katalog taraması (F1, §11.4-20) bu listeye bağlanır.
- **Test tasarımı:**
  1. `fındık susam` (susam henüz tanınmıyorken): `unresolved` bütün değeri içerir; HTTP yolları
     422; tarif yolunda 0 fındıklı tarif.
  2. Susam tanındıktan sonra: `fındık susam` = `fındık` ∪ `susam` (tarif kümeleri birebir eşit).
  3. **Çapraz yol değişmezi** (genel, profil bağımsız): kapıdaki her profil için, çözücünün
     `hard_avoid` terimlerinden birini içeren her fikstür tarifi tarif yolunda bloke olmalı. Bu test
     bugün `fındık susam`'da kırmızıdır; tek tek vaka yazmadan bu sınıfı kapatır (ilke 5).
  4. Yanlış bölme yok: `yer fıstığı`, `antep fıstığı`, `kabuklu deniz ürünleri` tek parça kalır.

### c) Genel alias öneri hattı (ilke 5, 7)

Tek tek elle alias ekleme yok. Hat çevrimdışı çalışır, canlı akışa dokunmaz.

- **Kaynaklar:** yalnız `verified_recipes` malzeme adları (`ad`, `ham_ad`; kullanıcı verisi
  YOK), TGK/AB 14 alerjen listesi, mevcut katalog ve registry.
- **Öneri üreticisi:**
  - *Deterministik türetme:* ek varyantları üretilmez (eşleme anında `build_turkish_stem_pattern`
    zaten çözüyor); asıl açık **ürün → alerjen** ilişkisi. Aday listesi: fikstürde katalogda
    olmayan malzeme adları (tahin, helva, pesto, humus, marzipan, pralin, simit, …). İlk tur
    örneği: `tahin → susam` (13 tarif).
  - *Çevrimdışı LLM önerisi:* her aday için N=5 bağımsız örnekleme; yalnız **alerjen ekleyen**
    (kısıtlama yönü) öneriler; konsensüs ≥ 4/5. Alerjen kaldıran veya daraltan öneri hat
    tarafından atılır. Prompt'a yalnız malzeme adı gider (sağlık verisi yok).
  - *Çok aileli konsensüs (kurucu kararı, 26 Eylül 2026):* bir LLM önerisi yalnız **en az iki
    farklı model ailesi** (ör. Gemini + ikinci bir sağlayıcı) aynı alerjende hemfikirse
    "konsensüs" sayılır; tek bir ailenin kendi içindeki tekrarları bağımsız görüş değildir.
    İkinci aile anahtarı yoksa geçici yedek: Gemini 5 örnek / ≥ 4 ve öneri `tek_aile` diye
    işaretlenir (diyetisyen paketinde görünür, otomatik onaylı sayılmaz).
- **Çıktı:** `data/catalog_decisions.provenance.json`'a aday kayıt:
  `tur=alias_onerisi`, `yon=kisitlama`, `onay_turu=gecici_kisitlama`, `gerekli_uzman=diyetisyen`,
  `uzman_onayi=bekliyor`, `kaynak` (fikstür tarif id'leri), `oneri_uretici` (deterministik /
  llm_konsensus 5/5 vb.).
- **Onay:** kurucu onayıyla merge (§11.5.0 kısıtlama yönü). Diyetisyen paketi için otomatik satır:
  **CSV** (`.tmp/reports/diyetisyen_paketi_<tarih>.csv`, Excel'de açılır). `openpyxl`
  bağımlılıkta yok; gerçek `.xlsx` gerekiyorsa yeni bağımlılık gerekçelendirilir.
- **Güvenlik kapısı:** her aday dal kapıdan geçer. Yeni alias yalnız sıkılaşma üretebilir;
  kapıda **tek bir gevşeme** (ör. yanlış eşleşmenin yan etkisi) görülürse hat durur ve aday
  reddedilir.
- **Yanlış pozitif kontrolü ("suda"/"süt" dersi):** her yeni alias için gündelik kelime
  çakışma testi. `build_turkish_stem_pattern` kuralları: tek heceli kökler yumuşatılmaz
  (`süt` → `sud` yok). Kısa kökler (≤ 4 harf: `un`, `lor`, `soya`, `tahin`?) bir Türkçe gündelik
  kelime listesine ve 146 tarifin tüm malzeme/hazırlanış metnine karşı taranır; eşleşme = insan
  incelemesi. Bu turda da görüldü: "olgun muz" ve "limonun" içindeki "un" gluten adayı sanıldı.

### d) Fıstık (kurucu kararı, 26 Eylül 2026)

- **Karar:** bare "fıstık" yazımı = yer fıstığı + Antep fıstığı + çam fıstığı (üst küme,
  kısıtlama yönü). Bugün `fıstık alerjim var` → `unresolved` (422); ham metin yolu 18 tarifi bloke
  ediyor (yer fıstığının 15'i + 3 Antep fıstıklı).
- **Registry/katalog eşlemesi:**
  - Yeni grup `pistachio_pine` (Antep fıstığı, şam fıstığı, çam fıstığı) ve kural
    `allergy-pistachio-pine:v1`; katalogda iki girdi (`antep fıstığı`, `çam fıstığı`,
    `allergens=["tree_nut"]`).
  - Bare "fıstık" profil yazımı iki kuralı birden tetikler: `allergy-peanut:v1` ve
    `allergy-pistachio-pine:v1`.
  - **Motor detayı:** bugün `_contains_profile_alias("yer fıstığı", ["fıstık"])` Türkçe ek
    deseni yüzünden eşleşir (fıstık → fıstığ + ı). "fıstık" alias'ı olduğu gibi eklenirse yer
    fıstığı alerjisi olan kullanıcıda Antep fıstığı da bloke olur (gereksiz fazla bloklama). Profil
    alias'ına "önünde yer/antep/çam/şam varsa eşleşme" dışlaması gerekir; bu `src/quality/` motor
    değişikliğidir (ayrı mimari onay).
- **F-UI (not):** profil ekranında "hangi fıstık?" netleştirmesi (yer fıstığı / Antep / çam /
  hepsi). Faz 2 arayüz işi; o gelene kadar üst küme geçerli.
- **Diyetisyen sorusu:** Antep fıstığı ↔ kaju çapraz reaksiyonu; hindistan cevizinin sert kabuklu
  sayılıp sayılmayacağı (AB: hayır; FDA: evet).

## 5. Elenen Alternatifler

| Alternatif | Neden elendi |
|---|---|
| Her alerjen için tek tek alias ekleyip vakayı kapatmak | Bugünkü 8d19dea deseni; her yeni yazım yeniden sızıyor (ilke 5). |
| Boşluklu değeri her zaman kelimelere bölmek | "yer fıstığı" → "yer" + "fıstığı" yanlış bölünür; tanınmayan kelime yine sessizce düşer. |
| Tanınmayan parçayı düşürüp kalanla devam etmek | Bugünkü `fındık susam` sızıntısının kendisi (ilke 3). |
| Alias önerilerini canlı akışta LLM'e sormak | Sağlık verisi dışarı gider, deterministik değil, onaysız (ilke 1, 7, 12). |
| 14 alerjeni tek seferde tam alias zenginliğiyle eklemek | Diyetisyen onayı gerektirir; 10 Ekim'e sığmaz. Önce "sessiz geçiş yok" tabanı. |

## 6. Dezavantajlar

- Bölme sıkılaşınca bugün kısmen çözülen bazı değerler 422'ye düşer (ilke 13 gerilimi); bunun
  karşılığı eksik alerjenlerin registry'ye hızla girmesidir.
- Yeni kurallar registry'yi büyütür; her grup veri kapısı tabanını günceller.
- Fıstık üst kümesi, yer fıstığı alerjisi olmayan "fıstık" yazan kullanıcıda Antep fıstığını da
  kapatır (F-UI gelene kadar).
- Sülfit malzeme adından çıkarılamaz; kalıcı olarak `unresolved` ya da "etiket kontrolü" uyarısı
  kalır.

## 7. Kapsam ve sıra (e)

**Çekirdek dondurmaya (10 Ekim 2026) kadar minimum:**

| İş | Tahmin |
|---|---|
| Çapraz yol değişmezi testi (kapıya) + tek bölücü (`cozumle_profil` hem çözücü hem `check_rules`) | 2-3 gün |
| `tahin → susam` ve susam grubu (kısıtlama yönü, kurucu geçici onayı) | 0,5-1 gün |
| 14 alerjenin her birinin profil yazımı en azından bir kurala ya da `unresolved`'a düşer (bugün sağlanıyor; bölme sonrası kapıyla kilitlenir) | 0,5 gün |
| Fıstık üst kümesi (grup + kural + profil alias dışlaması) | 1-1,5 gün |
| Kapı profilleri (bölüm 8) + `update_baseline` | 0,5 gün |

Toplam: ~5-6,5 iş günü.

**Sonraya kalanlar:** soya/hardal/kereviz/lupin/yumuşakça/sert kabuklu tam grupları, alias öneri
hattının tamamı (4-5 gün), diyetisyen onay paketleri, sülfit için etiket modeli, yumuşakça ↔
kabuklu ayrımı (AB uyumu), yulaf kararı (§11.4-11).

## 8. Güvenlik kapısına eklenecek profiller (f) — `profiles.py` taslağı

```python
# P0-3: 14 büyük alerjen (TGK / AB 1169/2011 Ek II), "X alerjim var" biçimi
P0_3_ALERJEN_YAZIMLARI = [
    "gluten alerjim var", "arpa alerjim var", "çavdar alerjim var",
    "kabuklu deniz ürünleri alerjim var", "karides alerjim var", "yengeç alerjim var",
    "yumurta alerjim var", "balık alerjim var",
    "yer fıstığı alerjim var", "fıstık alerjim var", "fıstık",
    "soya alerjim var", "süt alerjim var",
    "fındık alerjim var", "ceviz alerjim var", "badem alerjim var", "kaju alerjim var",
    "antep fıstığı alerjim var", "çam fıstığı alerjim var", "kuruyemiş alerjim var",
    "sert kabuklu yemiş alerjim var",
    "kereviz alerjim var", "hardal alerjim var", "susam alerjim var", "sülfit alerjim var",
    "acı bakla alerjim var", "lupin alerjim var",
    "yumuşakça alerjim var", "midye alerjim var", "kalamar alerjim var", "ahtapot alerjim var",
]
# Boşluklu karışık yazımlar (tek alan değeri): bugünkü sessiz geçişler dahil
P0_3_BOSLUKLU = [
    "fındık susam", "süt susam", "susam soya", "hardal kereviz", "fındık ceviz badem",
    "yumurta susam", "yer fıstığı susam", "fındık susam alerjim var",
]
```

Bu profiller eklendiğinde kapı bugünkü sessiz geçişleri tabana "kabul edilmiş başlangıç" olarak
alır; P0-3 düzeltmeleri sıkılaşma olarak görünür. **Çapraz yol değişmezi testi** ise tabana bağlı
değildir: `fındık susam` için bugün kırmızıdır ve P0-3 düzeltmesiyle yeşile döner (düzeltmenin
kabul ölçütü).

## 9. Güvenlik etkisi

- **6 değişmez:** 2 (katalog üzerinden çözüm), 4 (provenans), 5 (`unresolved`) ve 6 (tek çözücü)
  doğrudan güçlenir; 1 ve 3 etkilenmez.
- **Zero-PHI:** alias öneri hattının girdisi yalnız tarif malzeme adları; telemetri değişmez.
- **Fail-closed:** tanınmayan parça bütün değeri 422'ye götürür; kısmi çözüm yok.
