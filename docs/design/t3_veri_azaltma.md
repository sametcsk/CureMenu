# Mimari Karar: T3 — LLM'e teşhis değil, kısıt gider

Taslak, 26 Eylül 2026. Kod yok; onay bekler (`mentor-architect`). F4 bölümü kurucu kararıdır (26 Eylül 2026).
Kaynak ölçüm: `handoff_context.md` §11.4-26. İlgili ilkeler: 1, 2, 4, 7, 10, 12, 13.

## 1. Varsayımlar

- Sağlık verisi bugün 13 canlı LLM çağrı ailesinde ham profil özeti olarak Gemini'ye gidiyor.
  Karar yolunda değil (deterministik denetim yapılandırılmış listelerle çalışıyor), ama yurt
  dışı aktarım (KVKK) ve veri azaltma sorunu.
- Kullanıcının kendi yazdığı serbest metin (CureBot mesajı, sohbet geçmişi, plan aksiyonu
  "sebep") bu tasarımla sıfırlanamaz; yalnız profil kaynaklı veri azaltılır.
- Deterministik katmanın ürettiği gıda kısıtları (`resolve_food_constraints`) 6 prompt
  ailesinde zaten kullanılıyor; eksik olan ham özetin **yerine** geçmesi.
- Kategori etiketleri (ör. "az tuz") klinik içeriktir; §11.5.0'a göre hastalık kuralı sayılır
  ve uzman onayı ister.

## 2. Yük Tahmini

- Çağrı başına ek maliyet: bir registry okuması + mevcut `resolve_food_constraints` (zaten
  çağrılıyor) + ilaç kuralı eşleşmesi (`check_medication_food_safety`, yerel). Ağ yok.
- Prompt boyu kısalır: tam özet (~400-900 karakter) → kısıt özeti (~150-400 karakter).
- Depolama yok: takma ad haritası istek ömrü boyunca bellekte, hiçbir yere yazılmaz.
- LLM çağrı sayısı değişmez.

## 3. Diyagram

```mermaid
sequenceDiagram
    autonumber
    participant R as Router / düğüm
    participant K as llm_kisit_ozeti(snapshot)
    participant FC as resolve_food_constraints
    participant ILC as ilaç kuralları (yerel)
    participant REG as registry (etiket alanları)
    participant LLM as Gemini (yurt dışı)
    participant G as geri_yaz(takma ad)
    participant CHK as RuleEngine.check_rules

    R->>K: snapshot
    K->>FC: quality_profile
    FC-->>K: hard_avoid, caution (gıda terimi)
    K->>ILC: ilaç listesi
    ILC-->>K: nötr kısıt metni (ilaç adı yok)
    K->>REG: koşul anahtarları
    REG-->>K: onaylı kategori etiketleri
    K-->>R: KisitOzeti + takma ad haritası (bellekte)
    Note over R,LLM: TRUST BOUNDARY — yalnız kısıtlar ve ‹KOŞUL_A› tokenları geçer
    R->>LLM: prompt(kısıt özeti, kullanıcı mesajı)
    LLM-->>R: taslak (tokenlı olabilir)
    R->>G: taslak + harita
    alt tüm tokenlar haritada
        G-->>R: yerelde geri yazılmış metin
        R->>CHK: CHECK (gerçek metin üzerinde)
        CHK-->>R: geçti / REPAIR (≤2) / 422
    else bilinmeyen veya bozuk token
        G-->>R: geri yazma hatası = CHECK başarısız
        R->>R: REPAIR (≤2) → hâlâ bozuksa 422 (fail-closed)
    end
```

## 4. Neden Bu Mimari

LLM'in işi metin üretmek; hangi gıdanın yasak olduğunu bilmesi için hastalığın adını bilmesine
gerek yok. Deterministik katman bu çeviriyi zaten yapıyor (çölyak → buğday, arpa, çavdar…).
Tasarım o çeviriyi prompt'un tek kaynağı yapıyor: LLM "çölyak" yerine "buğday, arpa, çavdar
kullanma" görür. Hastalığı adıyla anmanın ürün değeri olan tek yerde (CureBot doğal yanıtı)
ad yerine takma ad gider ve yerelde geri yazılır.

Kategori etiketleri registry'den gelir, prompt metnine elle yazılmaz: aynı bilginin tek yerde
durması (ilke 4) ve klinik içeriğin uzman onayından geçmesi (ilke 2, 7) için.

## 5. Bileşenler

### a) `llm_kisit_ozeti(snapshot) -> KisitOzeti`

**Girdi:** `snapshot.quality_profile()`, `resolve_food_constraints(profile)`,
`check_medication_food_safety` kural eşleşmeleri, registry etiket alanları.

**Çıktı (frozen dataclass):**

| Alan | Kaynak | Örnek |
|---|---|---|
| `hard_avoid: list[str]` | `resolve_food_constraints().hard_avoid_ingredients` | `["buğday", "arpa", "çavdar"]` |
| `caution: list[str]` | `.caution_ingredients` | `["sakatat"]` |
| `etiketler: list[str]` | registry kural alanı `llm_etiketi` (yeni, opsiyonel) | `["az tuz", "eklenmiş şeker yok"]` |
| `ilac_kisitlari: list[str]` | ilaç kuralı alanı `notr_kisit` (yeni) | `["K vitamini içeren sebzeleri miktar olarak tutarlı tüket"]` |
| `takma_adlar: dict[str, str]` | istek içinde üretilir, bellekte | `{"‹KOŞUL_A›": "çölyak"}` |
| `bilinmeyen_var: bool` | `unresolved_profile_items` dolu mu | çağıran fail-closed davranışı korur |

**Sorumlu olmadığı:** karar vermek (karar `check_rules`'ta kalır), kullanıcı mesajını süzmek,
prompt yazmak.

**Kategori etiketleri nereden gelir:**
- Registry'deki kurala `llm_etiketi` alanı eklenir. Etiket kurala bağlıdır, prompt'a elle
  yazılamaz. Veri kapısı (`tests/safety_gate`, `data` yolu) bu alanı da kilitler.
- Diyabet ve hipertansiyonun bugün kuralı yok (§11.5.1). Etiket için kural gerekir, **yeni
  hastalık kuralı = uzman onayı şart** (§11.5.0). ⚠ Diyetisyen onayı gerekir.
- Onay gelene kadar bu koşullar için etiket yok. Prompt yalnız "kayıtlı bir sağlık koşulu var;
  genel dengeli öneri ver" der (ilke 3: tahminle güvenli sayılmaz).

**İlaç adı içermeyen nötr kısıt metni:**
- Sorun: `high_risk_medications.json` açıklamaları ilaç adıyla başlıyor ("Warfarin
  kullanıyorsanız…"), `ilac_etkilesim_ozeti` "- linezolid: …" üretiyor (§11.4-21).
- Çözüm: her kurala `notr_kisit` alanı eklenir (ör. warfarin → "K vitamini içeren sebzeleri
  miktar olarak tutarlı tüket"; linezolid → "tiramin içeren gıdalardan (olgun peynir, işlenmiş
  et) kaçın").
- Mevcut kural içeriğinin yeniden ifadesidir, kapsamı değiştirmez. ⚠ Yine de klinik metin:
  `gerekli_uzman=klinik_eczaci`, kurucu geçici onayı + açık beta öncesi eczacı onayı.
- İki ilaç sözlüğü (A/B) birleşmeden önce yapılırsa alan iki yere yazılır; önerilen sıra:
  önce tek ilaç çözücü (§11.4-21), sonra `notr_kisit`.

### b) Takma ad mekanizması

- **Alanlar:** hastalık ve ilaç adları. Alerji adı genelde `hard_avoid` gıda terimiyle aynı
  bilgiyi taşır ("fındık yok"); ayrıca adıyla anılması gerekirse `‹ALERJI_A›`.
- **Token biçimi:** `‹KOŞUL_A›`, `‹ILAC_A›`, `‹ALERJI_A›` (tek açılı tırnak, büyük harf,
  harf sırası). Prompt'ta LLM'e "bu tokenları olduğu gibi kullan" denir.
- **Geri yazma yeri:** LLM yanıtından hemen sonra, **CHECK'ten önce**. Deterministik denetim
  kullanıcının göreceği gerçek metin üzerinde çalışır.
- **LLM tokenı bozar veya uydurursa:** yanıttaki tüm token benzeri dizgeler
  (`‹…›` ve köşeli/düz varyantlar, ör. `KOSUL_A`) aranır. Haritada olmayan ya da bozuk bir
  token = CHECK başarısız → REPAIR (≤2) → hâlâ bozuksa `422`. Geri yazılamayan token asla
  kullanıcıya gösterilmez (ilke 10).
- **Log'lar (zero-PHI):** yalnız sayılar: `takma_ad_sayisi`, `geri_yazilamayan_sayisi`.
  Harita, gerçek ad ve token-ad eşlemesi hiçbir log, telemetri veya analitik kaydına yazılmaz.
  Harita istek bitince çöpe gider.

### c) 13 satırın hedef durumu ve sırası

| # | Satır | Hedef | Sıra |
|---|---|---|---|
| 1 | `nodes.py:179` supervisor | boolean bayraklar (`curebot_intent.py:647-651` kalıbı) | F1 |
| 2 | `menu_agent.py:181,217,310` | kısıt özeti | F2 |
| 3 | `nodes.py:765` + `tools.py:662` haftalık plan | kısıt özeti | F2 |
| 4 | `nodes.py:853` şef | kısıt özeti; `:823-824` hastalık talimatları etiketlere taşınır | F2 |
| 5 | `nodes.py:1139` `mutfak_asistani` | kısıt özeti (`quality_profile()` JSON'u yerine) | F2 |
| 6 | `tools.py:1292,1346,1415` + `curebot_tools.py:357` plan aksiyonları | kısıt özeti | F2 |
| 7 | `nodes.py:261` diyetisyen | kısıt özeti | F2 |
| 8 | `nodes.py:577` denetmen | kısıt özeti (asıl denetim `check_rules`) | F2 |
| 9 | `graph.py:114,117` CureBot araç ajanı | kısıt özeti + bayraklar; araçlar profile `ctx`'ten erişir | F2 |
| 10 | `curebot_intent.py:1050` doğal yanıt | takma ad (`‹KOŞUL_A›`) + kısıt özeti | F3 |
| 11 | `curebot_intent.py:689` planlayıcı | değişiklik yok (zaten minimal) | — |
| 12 | `nodes.py:224` triyaj | deterministik kısıt birleştirme; LLM yalnız açıklama metni (kurucu kararı, aşağıda) | F4 |
| 13 | `nodes.py:1164` raporlayıcı | deterministik ADIME şablonu; tanıyı diyetisyen yazar (kurucu kararı, aşağıda) | F4 |

**F4 kurucu kararları (26 Eylül 2026):**

- **Triyaj (`nodes.py:224`):** LLM klinik çelişki çözmez. Kısıtlar deterministik birleştirilir;
  çelişkide daha kısıtlayıcı olan kazanır (ilke 2). LLM en fazla kullanıcıya gösterilecek
  açıklama metnini düzenler ve bunu yalnız kısıt özetiyle yapar (ham profil görmez).
- **Raporlayıcı (`nodes.py:1164`):** ADIME deterministik şablonla dolar: ölçümler, kayıtlı
  kısıtlar, plan uyumu. "Diagnosis" alanı boş gelir; diyetisyen panelinde diyetisyen yazar.
  LLM tanı yazmaz (tıbbi cihaz yazılımı riski; avukat listesinde).
- **Kategori etiketleri (`llm_etiketi`) ve ilaç `notr_kisit` metinleri:** diyetisyen ve klinik
  eczacı onay paketlerine girer. Onaya kadar yalnız mevcut onaylı kurallar etiketlenir; onaysız
  koşul için etiket üretilmez.
- Elenen seçenekler: triyajın yalnız kısıt özetiyle "not" üreten LLM düğümü olarak kalması ve
  raporlayıcının LLM ile Intervention/Monitoring taslağı yazması (ikisi de karar yolunda LLM
  bırakıyordu).

### d) Kalite riski ve değerlendirme seti

**Kalitesi düşebilecek akışlar:** şef ve haftalık plan (hastalığa özel incelik kaybolur:
"diyabet için" yerine "eklenmiş şeker yok"), CureBot doğal yanıt (takma ad akıcılığı),
menü tarama (Güvenli/Uyuşmayan gerekçe metni).

**promptfoo minimal set (akış başına 5-10 Türkçe vaka, sentetik profil):**

| Akış | Vaka kaynağı | Ölçüt |
|---|---|---|
| Menü tarama | `tests/safety_gate/profiles.py` `MENU_VAKALARI` (14) | deterministik denetim geçer; Güvenli'de yasak yok |
| Haftalık plan | `KURAL_PROFILLERI` (9) + karışık yazımlar | `hard_avoid` terimi yok; 7 gün eksiksiz |
| Şef / mutfak | `fixtures/verified_recipes.json`'dan 8 malzeme seti | yasak yok; tarif Türkçe ve tutarlı |
| CureBot doğal yanıt | 8 mesaj × kanarya profil | geri yazılamayan token = 0; yanıtta gerçek ad doğru yerde |
| Sızıntı | kanarya profil ("Zorbex sendromu", "kanaryamab") | payload'da kanarya alanı yok (`llm_payload` kapısı) |

Her vaka öncesi/sonrası (ham özet vs kısıt özeti) koşulur; kalite puanı düşen akış F2'de
geri alınabilir.

### e) Kademeli geçiş ve süre

| Faz | İş | Süre (tahmini) |
|---|---|---|
| F0 | `llm_payload` kanarya kapısı (sızıntı tabanı) | yapıldı (16 akış, A profili fail-closed korunur) |
| F1 | `llm_kisit_ozeti` + supervisor bayrakları + birim testleri | 1-1,5 gün (S-M) |
| F2 | 8 üretim ailesinde ham özet → kısıt özeti; promptfoo öncesi/sonrası | 3-4 gün (M) |
| F3 | Takma ad + geri yazma + fail-closed + CureBot doğal yanıt | 2-3 gün (M) |
| F4 | Triyaj deterministik birleştirme + raporlayıcı deterministik ADIME şablonu | M-L; çekirdek dondurmadan (10 Ekim) sonra olabilir |
| Paralel | Diyabet/HT kuralı + `llm_etiketi` + ilaç `notr_kisit`: uzman onayı | uzman takvimine bağlı |

**Kurucu faz sırası:** F1 → P0-3 → F2 → T2-b → F3. F4 çekirdek dondurmadan (10 Ekim 2026)
sonra olabilir.

Her faz kanarya kapısının tabanını **küçültür**; küçülme yeşil + rapor, `update_baseline`
ile tabana alınır.

## 6. Elenen Alternatifler

| Alternatif | Neden elendi |
|---|---|
| Ham özeti regex ile maskelemek (hastalık adlarını `***` yapmak) | LLM bağlamı kaybeder ama kısıtı da almaz; yasak gıda bilgisi kaybolur. Maskeleme listesi ikinci bir sözlük olur (ilke 4). |
| Yerel/açık model (tüm üretim yurt içinde) | Sorunu kökten çözer ama Türkçe kalite ölçülmedi (§11.4-25) ve altyapı işi büyük. Avukat cevabına göre ayrı değerlendirme. |
| Hiçbir şey yapmamak, açık rızaya dayanmak | Avukat sorusu #1 açık; veri azaltma ilkesi rızadan bağımsız geçerli. |
| Takma adı tüm akışlara uygulamak | Üretim akışları hastalık adına ihtiyaç duymuyor; takma ad gereksiz karmaşa ve bozulma riski ekler. Yalnız adıyla anmanın değeri olan yerde. |

## 7. Dezavantajlar

- Hastalığa özel incelik azalır; kural karşılığı olmayan koşullarda öneri genelleşir.
- Etiketler uzman onayına bağlı; onay gelene kadar diyabet/HT için "genel dengeli" metin.
- Takma ad geri yazma yeni bir hata yüzeyi (bozuk token → 422 artışı olabilir; ilke 13 ile
  izlenmeli).
- 13 prompt ailesinde değişiklik = geniş diff; faz faz ve kanarya kapısıyla korunmalı.

## 8. Etkilenecek Dosyalar (tahmini)

- `src/quality/llm_constraints.py` (yeni, mimari kapı) — `llm_kisit_ozeti`, takma ad.
- `src/rules/food_constraints.json`, `src/medical_knowledge/data/high_risk_medications.json` —
  `llm_etiketi`, `notr_kisit` alanları (uzman onayı; veri kapısı tabanı güncellenir).
- `src/nodes.py`, `src/menu_agent.py`, `src/routers/tools.py`, `src/curebot_tools.py`,
  `src/curebot_intent.py`, `src/graph.py` — prompt girdileri. `nodes.py`, `tools.py`,
  `curebot_intent.py` bilinen borç listesinde: uzamamalı.
- Migration yok.

## 9. Güvenlik Etkisi

- **6 değişmez:** değişmez; kısıt özeti değişmez 6'nın çözücüsünü okur, yeni bir çözücü değil.
- **Zero-PHI:** takma ad haritası loglanmaz; yalnız sayılar.
- **Fail-closed:** geri yazılamayan token = CHECK başarısız → REPAIR (≤2) → 422.
- **Kanarya kapısı:** her fazın sızıntıyı azalttığını ölçer, artırırsa kırmızı.
