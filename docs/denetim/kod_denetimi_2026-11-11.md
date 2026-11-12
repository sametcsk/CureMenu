# Görev 49 — CureMenu Tam Kod Denetimi (2026-11-11)

> **Durum: YARIM (2026-11-12 güncellemesi).** A1 ve A2 kurucu daraltmasıyla tamamlandı. A3 ve A4 hedefli tarandı (ayrıntı §6, §7). A5–A9 başlamadı. Kapsam daraltması (kurucu kararı): `.claude/skills/**` ve üçüncü taraf dosyalar yalnız yapı kontrolü.
> İlk oturumda başlatılan salt okunur alt ajanların hepsi kullanım sınırı ya da takılma nedeniyle sonuç vermeden durdu. Raporda alt ajan bulgusu **yok**; buradaki her bulgu ana oturumda doğrulandı.

## 1. Yönetici özeti

- Karar çekirdeği (eşleştirici + `besin_karari`) çekim eki, bitişik yazım, büyük-küçük harf ve ı/i farklarında sağlam (§6 A1 deneme tablosu).
- **D-001 KRİTİK — KAPANDI.** Görev 50 ve 50b ile kapandı: alerjili profilde tanınmayan besin artık "Emin değilim".
- **Açık en büyük risk 1 (D-007, YÜKSEK):** Ortak kural motoru virgülden sonraki yokluk ifadesiyle önceki pozitif malzemeyi siliyor. Örnek: gut profilinde markette `"Ciğer sote, soğan içermeyen"` → `safe`.
- **Açık en büyük risk 2 (D-011, YÜKSEK):** Aile hedef çözümlemesi "Canım …" mesajını "Can" adlı üyeye bağlıyor. Konuşanın alerjisi yerine kısıtsız üyenin profiliyle karar veriliyor.
- **Açık en büyük risk 3 (D-002 + Görev 50c):** Kaçın kurallı ilaç ve hastalık profillerinde (linezolid, gut) içeriği bilinmeyen işlenmiş gıda "kısıt yok" alıyor. Ayrıntı: `docs/denetim/g50c_olcum.md`.
- **Güvenlik (D-014, ORTA):** Yenileme jetonu erişim jetonu olarak kabul ediliyor. Çıkış sonrası iptal ve şifre değişikliği, ele geçirilmiş jetonun erişim kullanımını kesmiyor.
- **Doğrulanmış temiz alanlar:**
  - Yönetici uçları `require_admin`.
  - Sohbet uçlarında hem oran sınırı hem kota var (D-005 yanlış alarm).
  - Medya ucu sahiplik filtreli.
  - SQL f-string'lerinde kullanıcı girdisi yok.
  - Göç paritesi 28/28.

## 2. Özet tablo (aşama × önem; açık bulgular)

| Aşama | KRİTİK | YÜKSEK | ORTA | DÜŞÜK | Durum |
|---|---|---|---|---|---|
| A1 | 0 (D-001 kapandı) | 2 (D-002 kısmen, D-007) | 2 (D-003, D-008) | 1 (D-009) | tamam (daraltılmış) |
| A2 | 0 | 1 (D-011) | 3 (D-004, D-010, D-012) | 1 (D-006) | tamam (daraltılmış) |
| A3 | 0 | 0 | 1 (D-013) | 0 | hedefli tarama |
| A4 | 0 | 0 | 1 (D-014) | 1 (D-015) | hedefli tarama |
| A5–A9 | – | – | – | – | başlamadı |

Kapandı/yanlış alarm: D-001 (kapandı, Görev 50/50b), D-005 (yanlış alarm). Görev 50c KRİTİK bulguları (K-1…K-5) ayrı raporda: `g50c_olcum.md`.

## 3. En kritik (açık, öncelik sırasıyla)

1. D-007 YÜKSEK: kural motorunda virgüllü yokluk ifadesi fail-open (market, gut: `block` → `safe`)
2. D-011 YÜKSEK: hedef çözümleme "Canım" → üye "Can"; konuşanın alerjisi uygulanmıyor
3. 50c K-1/K-3: linezolid/MAO-İ ve gut profilinde içeriği bilinmeyen işlenmiş gıda "kısıt yok" / market `safe`
4. D-002 YÜKSEK (kısmen): ilaç kural adı boşlukları (parmesan, pepperoni; varfarin + kızılcık)
5. D-010 ORTA: hata ve yedek öğün şablonları ilaç, KBH ve "Emin değilim" kümelerini görmüyor
6. D-014 ORTA: yenileme jetonu erişim jetonu olarak kabul ediliyor
7. D-013 ORTA: SQLite yazıcı kilidi alınamazsa sessizce kilitsiz devam (kota, jeton)
8. D-012 ORTA: niyet hızlı cevabı uygunluk şablonunu ve kartları kaybediyor
9. D-004 ORTA: v2 araçları üretim engeli kapısının dışında; koruma testi zayıf
10. D-003 ORTA: hastalık alanına yazılan intolerans sessizce düşüyor
11. D-008 ORTA: alerji kurallarında kural başına onay/kaynak yok
12. D-009 DÜŞÜK, D-015 DÜŞÜK, D-006 DÜŞÜK

## 4. PostgreSQL geçişini doğrudan etkileyen bulgular (A3, 2026-11-12)

- **f-string SQL — değer kaynağı doğrulandı:** `src/db/**` ve `src/retention.py` içindeki her f-string yalnız şu öğeleri taşıyor:
  - sabit tablo/sütun adları (modül içi demetler, ör. `YETIM_TABLOLAR`, `budget.py:172`),
  - `?` yer tutucu listeleri (`macros.py:89`, `privacy.py:363`, `beta_admin.py:116`),
  - sabit `WHERE` parçaları (`retention.py:18`).

  Kullanıcı girdisi SQL metnine girmiyor. **Enjeksiyon yok.**
- **SQLite'a özgü yapılar** (`dialect.py` dışında):
  - `PRAGMA`: 10 (`baglanti.py`, `sema_*`, `retention.py`)
  - `AUTOINCREMENT`: 13
  - `BEGIN IMMEDIATE`: 3 (`baglanti.py`, `profiles.py:413`)
  - `INSERT OR IGNORE`: 1 (`tokens.py`)
  - `INSERT OR REPLACE`: 1 (`clinical.py`)
  - `lastrowid`: 2 (`budget.py`, `consent.py`)
  - `sqlite_master`: 1 (`readiness.py`)
  - `ON CONFLICT`: 15 (PG uyumlu sözdizimi; hedef sütunlarda benzersiz kısıt PG'de de olmalı)

  `dialect.py` çeviri katmanı (`cevir`, `tablo_sutunlari`, `eklenen_id`, `yazici_kilidi`) hazır, ama bu çağrılar henüz ona geçirilmedi (Görev 42-3 kapsamı).
- **Göç paritesi:** `CREATE TABLE` sayımı `src/db` 28, alembic 30. src'de olup alembic'te olmayan tablo yok. `tests/test_migration_parity.py` mevcut.
- **D-013** aşağıda (§6 A3).

## 5. Güçlü yanlar (korunmalı)

- Tek Türkçe eşleştirici (`src/quality/turkce_eslestirici.py`): ek zinciri, sağ-açık eşleşme, `-siz/-suz` yokluğu ve açık istisna listesi. Denemelerde `fıstıkezmesi`, `sutlac`, `ISPANAK`, `kurukayısı`, `yerfıstığı` doğru yakalandı.
- `besin_karari` karar sırası: Kaçın > Emin değilim > (böbrek) > Dikkat > kısıt yok. Bu sıra çözümsüz alerjide, tanınmayan ilaçta ve taslak kapsam dışında fail-closed davranıyor. Denemeler: `kivi` alerjisi, `fıstk` alerjisi, `metformin + xyzabc`, böbrek profili → hepsi "Emin değilim".
- İlaç adı normalizasyonu: kombinasyon izi ve iki ilaç adı birlikte geçtiğinde eşleme yapmıyor (`normalizer.py:67,146`). Tek kaynak `medications_unified.json`, çakışan alias'ta açılışta hata veriyor.
- `kural_taslak_mi`: kanıt kaydı yoksa kuralı taslak sayıyor (`medication_rules.py:75-81`). `eczaci_onayi_bekliyor_mu` bayrağı da fail-closed.
- `require_admin`: `hmac.compare_digest` kullanıyor; token tanımlı değilse 403 dönüyor (`src/admin_auth.py`).
- `GET /api/clinical-decisions/{id}`: sahiplik `account_id` üzerinden denetleniyor (`src/routers/governance.py:27-43`).

## 6. Aşama aşama bulgular

### A1 — Klinik çekirdek

**Yöntem:** `turkce_eslestirici.py`, `besin_karari.py`, `food_constraints.py`, `medical_knowledge/{safety_checker,medication_rules,normalizer}.py` baştan sona okundu. Ardından `resolve_food_constraints` + `besin_karari` 27 profil ve yaklaşık 150 besinle salt okunur olarak çalıştırıldı. Veritabanına yazma yapılmadı. Betik: oturum karalama dizininde `a1_dene.py`.

#### D-001 — KRİTİK — Tanınmayan besin adı alerjili profilde "Kayıtlı kısıt bulunmadı" alıyor
- **Dosya:** `src/quality/besin_karari.py:197-251` (son `else` dalı, satır 251)
- **Senaryo:** Salt okunur çalıştırmada her biri "Kayıtlı kısıt bulunmadı" döndü (beklenen: en az "Emin değilim"):
  - `alerjiler=[fındık]`, `nutella`
  - `alerjiler=[yer fıstığı]`: `snickers`, `satay sos`, `pad thai`, `fıstk` (yazım hatası)
  - `alerjiler=[yumurta]`: `beze`, `makarna`
  - `alerjiler=[süt]`: `puding`, `beşamel`
  - `alerjiler=[balık, kabuklu]`: `surimi`, `ançüez`
- **Kök neden:** `_malzemeler(ad)` yalnız standart yemekler için malzeme döndürüyor. Ad sözlükte yoksa (`besin_adlarini_cikar` → `[]`) metin yalnız adın kendisinden oluşuyor ve hiçbir kural eşleşmiyor. Karar KISIT_YOK oluyor. Fail-closed yardımcı `alerji_icerik_belirsiz` (`food_constraints.py:151`) zaten var, ama `besin_karari` onu çağırmıyor.
- **Etkilenen yollar:**
  - CureBot v2 `besin_karar` aracı (`src/curebot_v2/araclar/besin_karar.py:21-24`). Adlar LLM'den serbest metin olarak geliyor ve doğrudan karta dönüşüyor.
  - v1 sohbet: `celiskili_sunumlar` yalnız sözlükte bilinen adlar için kart üretiyor (`besin_karari.py:393`). Bilinmeyen ad için LLM'in "yiyebilirsin" cevabını hiçbir deterministik katman yakalamıyor. Bu yolda karar fiilen LLM'de kalıyor (ilke 3).
- **Neden önemli:** İlke 1. Hasta adı sözlükte olmayan bir ürünü sorduğunda alerjeni yakalanmıyor.
- **Düzeltme yönü:** Profilde alerji ya da Kaçın düzeyinde kısıt varken, adı sözlükte olmayan veya malzemesi bilinmeyen besin "Emin değilim" almalı (`alerji_icerik_belirsiz` ile aynı mantık). Yaygın marka ve yemek adları (nutella, beze, puding, beşamel, surimi) uzman onayıyla sözlüğe eklenmeli. v1 çıkış denetimi kartsız besin adlarını da görmeli.
- **Doğrulama:** Doğrulandı (salt okunur çalıştırma + kod okuma). v1 sohbetin uçtan uca davranışı **doğrulanmadı**, çünkü LLM çağrısı gerekiyor.

#### D-002 — YÜKSEK — Kural kapsamında Türkçe ad ve besin boşlukları
- **Dosyalar:** `src/rules/medications_unified.json`, `src/rules/food_constraints.json`
- **Senaryolar** (hepsi "Kayıtlı kısıt bulunmadı" aldı):
  - `ilaclar=[linezolid]`: `eski kaşar` (kuralda `eski peynir`, `olgunlaştırılmış peynir` var, ama yaygın ad eşleşmiyor) ve `turşu` (yalnız `lahana turşusu` var). Kural **avoid** düzeyinde olduğu için bu bir Kaçın yanlış negatifi.
  - `ilaclar=[varfarin]`: `pazı`, `roka`, `semizotu`, `kızılcık suyu`, `yeşil çay`. Kuralda ıspanak, lahana, brokoli, maydanoz var.
  - `ilaclar=[atorvastatin]`: `pomelo`
  - `hastaliklar=[gut]`: `hamsi`, `bira`
  - `hastaliklar=[tip 2 diyabet]`: `şeker` (`_GENEL` yüzünden ad hiç çıkarılmıyor; `besin_karari.py:41`) ve `kola`
- **Neden önemli:** İlke 1. Kaçın düzeyinde yanlış negatif kabul edilmez. Diğerleri Dikkat düzeyinde kapsam açığı.
- **Düzeltme yönü:** Kural içeriği uzmanın alanında. Liste Hüsna'ya ve eczacıya toplu soru olarak gitmeli; kod tarafında yeni alias eklenmemeli. Linezolid + eski kaşar öncelikli.
- **Doğrulama:** Ad eksikliği doğrulandı (salt okunur çalıştırma + kuralların `ingredients` listesi). Klinik doğruluk **doğrulanmadı**; uzman onayı gerekiyor.

#### D-003 — ORTA — Hastalık alanına yazılan intolerans sessizce düşüyor
- **Dosya:** `src/quality/besin_karari.py:215`
- **Senaryo:** `hastaliklar=["laktoz intoleransı"]` ile `süt` ve `peynir` sorgulandığında "Kayıtlı kısıt bulunmadı" dönüyor. Öğe `unresolved_profile_items` içinde duruyor, ancak hastalık kaynaklı çözümsüz öğe karardan bilinçli olarak çıkarılıyor.
- **Neden önemli:** Değişmez 1 (hastalık asla besin olmaz) korunuyor. Ama sonuç "kısıt yok" ve kullanıcı yanlış alana yazdığını bilmiyor. İlke 1'e göre gri alan.
- **Düzeltme yönü:** Hastalık alanında bilinen bir intolerans adı geçiyorsa karar "Emin değilim" olmalı ya da kullanıcı profil formunda intolerans alanına yönlendirilmeli. Bu bir ürün kararı; kurucuya sorulmalı.
- **Doğrulama:** Doğrulandı (salt okunur çalıştırma).

#### Kapanış durumu (2026-11-12, çalışma ağacı)
- **D-001 — KAPANDI.**
  - Görev 50 (`d329b89`, main'de): alerjili profilde içeriği bilinmeyen besin artık "Emin değilim" alıyor.
  - Görev 50b (commit edilmedi): sohbet kartı ve ikinci hat eklendi.
  - Yeniden deneme: `nutella`, `snickers`, `beze`, `puding`, `surimi` → hepsi "Emin değilim".
- **D-002 — KISMEN.**
  - `eski kaşar` (linezolid) artık "Emin değilim". Ancak bu yalnız 50b'nin "ad tanınmadı" dalından geliyor; main'de hâlâ "Kayıtlı kısıt bulunmadı". Kural ad eksiği duruyor.
  - `parmesan` (linezolid) → "Kayıtlı kısıt bulunmadı".
  - Ayrıntı: `docs/denetim/g50c_olcum.md` K-1/K-2.

#### A1 devamı (2026-11-12): `rule_engine.py`, `registry.py`, `provenance.py`, kural JSON yapısı

**Yöntem:** Aşağıdaki aralıklar okundu:
- `rule_engine.py`: 59-198 ve 490-694.
- `registry.py`: 76-210 ve 340-507.
- `medication_rules.py`: 60-115.
- `provenance.py`: fonksiyon taraması.

Ardından `contains_positive_food_mention`, `RuleEngine.check_rules`, `assess_item_health` ve `validate_rule_provenance(verify_files=True)` salt okunur çalıştırıldı. `validate_rule_provenance` sonucu `[]`.

#### D-007 — YÜKSEK — Virgülden sonra gelen yokluk ifadesi önceki pozitif malzemeyi siliyor (kural motoru, market, menü tarayıcı)
- **Dosya:** `src/quality/rule_engine.py:74-80` (`_belongs_to_shared_absence_list`) ve `:133`.
- **Mekanizma:**
  - Yokluk yan cümlesi yalnız `[.;:!?\n]` ile kesiliyor, virgülle kesilmiyor.
  - Pozitif iddia ise yalnız `içerir/içeren/bulunur/kullanılır/eklenir` fiilleriyle aranıyor.
  - Bu yüzden "Fıstıklı kek, süt içermeyen" metnindeki `fıstık`, "fıstık … içermeyen" ortak yokluk listesinin parçası sayılıyor.
- **Senaryolar** (salt okunur çalıştırma):
  - `contains_positive_food_mention("fıstıklı kek, süt içermeyen", "fıstık")` → False.
  - Aynı sonuç: "fıstık parçalı, yumurta içermeyen kurabiye".
  - `RuleEngine.check_rules` hiçbir ihlal bulmuyor (risk listesi boş). Denenen 5 vakanın hepsinde aynı (yer fıstığı, süt, yumurta alerjisi: "Yumurtalı omlet, süt yok", "Kremalı makarna, yumurta kullanılmadan hazırlanır").
  - **Market, gut profili:** `assess_item_health("Ciğer sote, soğan içermeyen", diseases=["gut"])` → `safe`. Karşılaştırma: "Ciğer sote" → `avoid`. Aynı sonuç "Kuzu böbrek, tuz eklenmeden" → `safe`.
  - Bu, `block` kuralının sessizce `safe` vermesi demek.
- **Kapsam:**
  - `besin_karari` etkilenmiyor: ayrı eşleştiriciyi (`avoided_ingredients_in_text`) kullanıyor ve aynı metinlerde doğru sonucu veriyor.
  - Alerjili profilde market kartı sıkı olanı seçtiği için market alerjide korunuyor.
  - **Açık kalan yollar:**
    - Alerjisiz kısıtlı profilde market (`health.py:43`).
    - v1 `_simple_chat_state` (`chat.py:526`). 50b'nin ikinci hattı kısıtlı profilde bunu besin_karari ile kısmen örtüyor.
    - `menu_agent._yemek_denetimi` hard-avoid taraması (`menu_agent.py:58`). Malzemeler ayrı satırda geldiğinde yakalanıyor; tek satırlık menü metninde yakalanmıyor.
    - `RuleEngine` kullanan diğer çağrılar: `tools.py:286` (market kartıyla örtülü), `chat.py:722`.
- **Neden önemli:** Değişmez 2 ve ilke 1. Ortak bir alt yordamda fail-open var; virgüllü menü ya da ürün adı yaygın bir yazım.
- **Düzeltme yönü:**
  - Yokluk yan cümlesini virgülde de kes.
  - Ya da `contains_positive_food_mention`'ı `turkce_eslestirici`'ye dayanan `avoided_ingredients_in_text` mantığına yaklaştır: tek eşleştirici.
  - Önce/sonra derlem ve `test_eslestirici_gevseme_yok` şart. `src/quality/` korumalı yol, mimari kapı gerekir.
- **Doğrulama:** Doğrulandı (salt okunur çalıştırma).

#### D-008 — ORTA — 19 alerji kuralında kural başına onay/kaynak alanı yok; yükleyici zorunlu tutmuyor
- **Dosyalar:** `src/rules/food_constraints.json` (`profile_rules`), `src/rules/registry.py:191-244`.
- **Bulgu:**
  - 29 profil kuralının dağılımı: alerji `block` 19, alerji `caution` 3, hastalık `block` 2, hastalık `caution` 4, hastalık `unknown` 1.
  - `onaylayan`/`onay_kaynagi` alanı yalnız Hüsna formundan gelen 9 kuralda var.
  - Temel alerji kuralları (`allergy-cow-milk`, `allergy-egg`, `allergy-peanut`, …) kural başına kaynak taşımıyor. `get_rule_provenance` yalnız ilaç kurallarını kapsıyor.
  - Yükleyici onayı yalnız `terim_onaylari` olan gruplarda zorunlu tutuyor.
- **Neden önemli:** Değişmez 4 (deterministik kanıt) kural kimliğiyle sağlanıyor. Ancak "kim onayladı" sorusu ilaç kurallarına göre zayıf. `block` kuralları sıkı olduğu için güvenlik açığı yok; konu yönetişim.
- **Düzeltme yönü:** Alerji kuralları için bir kaynak kaydı eklenmeli (ör. AB 14 alerjen listesi, TGK Etiketleme Yönetmeliği) ve yükleyici bunu zorunlu tutmalı. Veri değişikliği, onay gerekir.
- **Doğrulama:** Doğrulandı (yükleme betiği).

#### D-009 — DÜŞÜK — Üç ilaç kuralı "anahtar yok = onaylı" eski varsayımıyla onaylı sayılıyor
- **Dosya:** `src/medical_knowledge/medication_rules.py:75-81`.
- **Bulgu:**
  - `warfarin-vitamin-k-consistency:v2`, `levothyroxine-absorption-timing:v2` ve `ciprofloxacin-dairy-alone-timing:v2` kayıtlarında `onaylayan` anahtarı yok. `kural_taslak_mi` False dönüyor.
  - Üçü de `caution` düzeyinde ve kaynakları kayıtlı (`source_id`, `pages`).
  - Kalan 21 kuraldan 1'i taslak (`simvastatin-grapefruit-juice:v1`), 11'i `eczaci_onayi_bekliyor`.
- **Düzeltme yönü:** Eski kayıtlara açık `onaylayan` yazılmalı. Ardından "anahtar yok" durumu da taslak sayılmalı (fail-closed). Önce kurucuya sorulmalı.
- **Doğrulama:** Doğrulandı.

**Temiz bulunanlar (A1 devamı):**
- `registry.py` yükleyicileri fail-closed çalışıyor: şema sürümü, bilinmeyen seviye, tekrar eden kimlik, bilinmeyen grup ve boş alias durumlarında `RuleRegistryError` veriyor.
- Varsayılan dışı intolerans davranışı `onaylayan` olmadan yüklenmiyor (`registry.py:467`).
- `get_condition_aliases`/`get_medication_aliases` içindeki gevşek alt dizgi eşlemesi yalnız koddaki sabitlerle çağrılıyor (`chat_intents.py`; yalnız ipucu metni). Kullanıcı girdisiyle çağrılmıyor.
- `eczaci_onayi_bekliyor_mu` fail-closed: dolu her değer bayrağı açık sayıyor.

### A2 — Karar ve üretim yolları

**Yöntem:** Bütün router dekoratörleri betikle çıkarıldı. `otomatik_uretim_engeli` çağrıları grep ile bulundu. `admin_auth.py`, `routers/budget.py`, `routers/governance.py` (kısmen), `routers/profile.py:360-572`, `curebot_v2/araclar/{besin_karar,tarif_ara}.py` ve `clean_db.py` okundu. `chat.py`'de yalnız SSE `yield` noktalarına bakıldı.

#### Uç nokta envanteri (özet)
- 95 uç nokta tarandı. `/api/*` altında kimlik doğrulamasız olanlar yalnız `POST /api/analytics/event`, `GET /api/legal/{sayfa}` ve `GET /api/public/metinler`; bunlar tasarım gereği açık.
- `/api/admin/analytics/*` (8 uç) ve `/api/admin/beta/*` (4 uç): her birinde `require_admin(request)` çağrısı var. Çağrı sayısı uç sayısına eşit.
- `/api/budget/*`: router düzeyinde `saglik_rizasi_sart` var. Kaldırılan giriş uçları 410 dönüyor (ilke 4 korunuyor). `/api/macros/entry` POST ve `/summary` de 410.
- Üretim engelini çağıranlar:
  - `tools.py:642` → `/api/weekly-plan`
  - `tools.py:1016` → `/api/fridge-scan`
  - `tools.py:1266` → `/api/plan-action`
  - `chat.py:1351`
  - `curebot_tools.py:142`
  - `nodes.py:794`
- Menü tarama (`scan-menu*`) analiz sayıldığı için engel dışında. Bu, `food_constraints.py:331`'deki docstring'le tutarlı.
- Satır içi sahiplik kontrolleri: `clinical-decisions/{id}` ve `macros/entry/{id}` (`_hedef_anahtari_dogrula` + sahip filtreli silme). Diğer uç noktaların IDOR denetimi A4'e bırakıldı.

#### D-004 — ORTA — CureBot v2 araçları üretim engeli kapısının dışında; koruma testi metin sayıyor
- **Dosyalar:** `src/curebot_v2/araclar/tarif_ara.py:26-43`, `plan_oku.py`; test `tests/test_fruktoz_plan_yonlendirme_44.py:134-140`
- **Senaryo:** Kalıtsal ya da türü seçilmemiş fruktoz profiliyle v2 bayrağı açıkken `tarif_ara` çağrılıyor. Araç `otomatik_uretim_engeli` yerine yalnız `siki` süzgecine güveniyor. Koruma testi yalnız `tools.py`, `curebot_tools.py`, `nodes.py` ve `chat.py` dosyalarında `"otomatik_uretim_engeli("` dizgesini sayıyor. `curebot_v2/` testin kapsamında değil; kullanılmayan bir çağrı satırı da testi geçirir.
- **Neden önemli:** İlke 6.
- **Düzeltme yönü:** v2 tarif ve plan araçları ortak kapıyı çağırmalı. Test metin saymak yerine davranışı denetlemeli: fruktoz profilinde her üretim aracının engel metnini döndürdüğünü assert etmeli. Ayrıca v2 araç kayıt listesini otomatik kapsamalı.
- **Doğrulama:** Kapının çağrılmadığı ve testin zayıf olduğu doğrulandı (grep + test okuma). `siki` süzgecinin fruktozda her adayı eleyip elemediği **doğrulanmadı**. Eliyorsa pratik zarar yok, ama ilke yine ihlal ediliyor.

#### D-005 — ORTA — Sohbet uçlarında oran sınırlama dekoratörü yok
- **Dosyalar:** `src/routers/chat.py:973` (`POST /api/chat`), `src/routers/chat_v2.py:45`
- **Senaryo:** Diğer LLM üreten uçların çoğu (`weekly-plan`, `scan-menu`, `fridge-scan`) `@limiter.limit` taşıyor. Sohbet uçlarında dekoratör görülmedi.
- **Neden önemli:** Maliyet ve kötüye kullanım. Kota kapısı (`quota_gate`) bunu karşılıyor olabilir.
- **Düzeltme yönü:** Kota kapısının sohbette istek başına uygulandığı doğrulanmalı; uygulanmıyorsa dekoratör eklenmeli.
- **Doğrulama:** **Doğrulanmadı.** Yalnız dekoratör taraması yapıldı; kota çağrısı okunmadı.
- **2026-11-12 — YANLIŞ ALARM:** İki uçta da dekoratör var:
  - `chat.py:973-974`: `@router.post(...)` ardından `@chat_siniri`.
  - `chat_v2.py:45-46`: aynı.
  - `chat_siniri` = `limiter.shared_limit("12/minute", scope="chat")`, `rate_limit.py:47`.
  - İlk tarama, ikinci satırdaki dekoratörü kaçırmıştı.
  - Kota da uygulanıyor: `chat.py:1042` ve `chat_v2.py:58` → `kota_tuket_veya_reddet`.

#### D-006 — DÜŞÜK — `clean_db.py` onay sormadan canlı veritabanını değiştiriyor
- **Dosya:** `clean_db.py:1-6`
- **Senaryo:** `python clean_db.py` çalışma dizinindeki `healmenu.db` üzerinde, onay ya da yedek almadan `DELETE FROM interaction_logs WHERE cevap LIKE '%biomarkers%'` çalıştırıyor. Kökte durduğu için yanlışlıkla çalıştırılabilir. Sorgu PG'de de taşınmaz.
- **Düzeltme yönü:** Silinmeli ya da `scripts/oneoff/rejected/` altına taşınmalı.
- **Doğrulama:** Doğrulandı (kod okuma).

#### SSE notu — kapandı (2026-11-12)
`chat.py:1440-1663` okundu: CureBot aracı, LLM grafiği ve hata yolları. Her yolda metin tek parça gönderiliyor (`yield _sse("message", {"chunk": …})`). Denetimden önce parça parça akıtma yok. Bu bulgu değil.

#### A2 devamı (2026-11-12): `chat.py:1440` sonrası, `nodes.py` onarım döngüsü, `target_resolution.py`, prompt enjeksiyonu

**Yöntem:** Okunanlar:
- `chat.py:1440-1663`
- `food_constraints.py:342-374` (`generate_with_safety_repair[_sync]`)
- `nodes.py:855-930` (şef `_check` + döngü)
- `curebot_intent.py:717-796` (`natural_fallback_answer`)
- `chat_guvenlik.py:344-358`
- `menu_agent.py:118-162` (istemler)
- `target_resolution.py` fonksiyon taraması ve `_name_match`

`resolve_target_from_message` 8 mesajla salt okunur çalıştırıldı. Bu bölüm 50b bağımsız incelemesiyle (silent-failure-hunter, 1. tur) kesişiyor; kesişen maddeler belirtildi.

#### D-011 — YÜKSEK — Hedef çözümleme: üye adı sözcük başına önek olarak eşleniyor ("Canım" → Can), açık öz-göndermeyi eziyor
- **Dosya:** `src/target_resolution.py:202-208` (`_name_match`: `token.startswith(name_norm)`, ad ≥3 harf). Ad eşleşmesi öz-göndermeden ("ben", "bana", "kendim") önce kazanıyor.
- **Senaryolar** (ana kullanıcı fındık alerjili; üyeler Can/oğul, Ece/eş, Ayşe/anne; hepsi kısıtsız):

  | Mesaj | Çözülen hedef | Doğru hedef |
  |---|---|---|
  | "Canım çok tatlı çekti, nutella yiyebilir miyim?" | `m1` (Can) | kendisi |
  | "Canımı sıkan şey şu: kek yiyebilir miyim" | `m1` | kendisi |
  | "Ecelerin sözüne bakma, ben fındık yiyebilir miyim" | `m2` (Ece) | kendisi |
  | "Ayşegül hanımın tarifini yapsam yer miyim" | `m3` (Ayşe) | kendisi |
  | "Can'ın doğum günü pastasından ben yesem olur mu" | `m1` | kendisi |
  | "annemin tarifi olan kek bana uygun mu" | `m3` | kendisi |

  - Karşılaştırma: "kızım için değil kendim için…" → `unresolved` (fail-closed, doğru).
- **Sonuç:** Karar kısıtsız üyenin profiliyle veriliyor. Fındık alerjili konuşan, "nutella" için "Kayıtlı kısıt bulunmadı" alabilir.
  - Yanıt başlığında hedef anahtarı var (`X-CureMenu-Resolved-Target`), istemci etiketi gösteriyor olabilir. Bu **doğrulanmadı**.
- **Neden önemli:** İlke 1, değişmez 2. "Canım" Türkçede çok yaygın bir hitap.
- **Düzeltme yönü:**
  - Önek eşleşmesi yalnız iyelik/ilgi eki zinciriyle sınırlansın (`can'ın`, `canın`). Ama "canım" hem ad+ek hem hitap olduğu için belirsiz; bu durumda `_clarify`.
  - Mesajda açık öz-gönderme (ben/bana/kendim) ile başka bir hedef birlikte geçiyorsa `_clarify` (fail-closed).
  - Ürün kararı, kurucuya sorulmalı.
- **Doğrulama:** Doğrulandı (salt okunur çalıştırma). Uçtan uca HTTP **doğrulanmadı**.

#### D-010 — ORTA — Yedek/hızlı öğün şablonları yalnız `hard_avoid` ile süzülüyor; ilaç Kaçın, KBH ve "Emin değilim" kümelerini görmüyor
- **Dosyalar:**
  - `src/curebot_intent.py:735-746` (`_is_safe` yalnız `constraints.hard_avoid_ingredients`)
  - `src/chat_guvenlik.py:344-358` (`hata_cevabi` → `sablon()`)
  - `src/routers/chat.py:1594` ve `:1648` (istisna yollarında şablon `cikisi_denetle`'den geçmiyor)
  - `chat.py:1464-1487` (`intent_answer`: `_simple_chat_state` hesaplanıyor ama `guvenli_mi` kontrol edilmiyor; yorum bunu bilinçli diyor)
- **Senaryo:**
  - İlaç kuralları `hard_avoid`'a girmiyor. KBH profilinde `hard_avoid` boş (`resolve_food_constraints(kbh).hard_avoid_ingredients == ()`). Linezolidde `hard_avoid` boş, ilaç ayrı alanda.
  - KBH profilinde LLM grafiği hata verirse (süre aşımı, sağlayıcı) ve niyet öğünse, kullanıcı "Avokadolu tost", "Sebzeli mercimek çorbası" önerilerini alıyor. Kartta her besin "Emin değilim" olduğu hâlde şablon denetimsiz gidiyor.
  - 50b incelemesinin O3 bulgusu (doğal yolda ayrıştırılamayan taslak → `natural_fallback_answer`) aynı kökten geliyor.
- **Neden önemli:** İlke 1. Hata yolunda "Emin değilim" karşılığı olan besin öneriliyor.
- **Düzeltme yönü:**
  - Şablon da `cikisi_denetle`'den geçsin. Ya da `_is_safe` `besin_karari` + `cikista_engelleyici_mi` kullansın.
  - Kısıtlı profilde (`kisitli_profil`) hata yolu yalnız `NOTR_HATA_CEVABI` dönsün.
- **Doğrulama:** Kod okuma + `hard_avoid` boşluğu çalıştırmayla doğrulandı. Uçtan uca hata yolu **doğrulanmadı**.

#### D-012 — ORTA — `mevcut_yol` (niyet hızlı cevabı) uygunluk şablonunu ve kartları kaybediyor (50b O2 ile aynı)
- **Dosya:** `chat.py:1241` (`uygunluk_cevabi(..., mevcut_yol=True)` → `tg.sablon` ve `tg.kartlar` kuruluyor) ve `chat.py:1481-1485` (`intent_stream` kart olayı göndermiyor, şablonu kullanmıyor).
- **Senaryo:** Kısıtlı profilde "tatlı canım çekti, fıstıklı kek yiyebilir miyim". Niyet `dessert_craving`, hızlı cevap var. Kullanıcı tatlı önerisi alıyor; fıstıklı kek için Kaçın kartı ve karar metni gitmiyor.
- **Neden önemli:** Fail-open değil (hızlı cevap `hard_avoid`'ı süzüyor). Ama kullanıcının sorusunun karar cevabı kayboluyor.
- **Düzeltme yönü:** `tg.sablon` varsa niyet ve basit cevap yollarından önce şablonla dönülsün (50b incelemesi O2 önerisi).
- **Doğrulama:** Kod okuma; 50b incelemesi de aynı bulguyu verdi. Çalıştırma **yapılmadı**.

**Temiz / notlar (A2 devamı):**
- **Onarım sözleşmesi:** `generate_with_safety_repair` ve `_sync` aynı, `max_repairs=2` sabit, döngü sınırlı. Engelli taslak çağırana `blocked` olarak dönüyor ve şef düğümü `FinalAnswerBlocked` + `guvenli_mi=False` veriyor.
  - Şef `_check` yalnız avoid/block'a bakıyor (CLAUDE.md'de bilinen borç). `hard_avoid` taraması `avoided_ingredients_in_text` ile yapıldığı için D-007'den etkilenmiyor.
- **LLM grafiği yolu (`chat.py:1609-1663`):** son metin `cikisi_denetle`'den geçiyor. Bağlantı kopması ve `asyncio.timeout` istisnası `hata_cevabi`'ya düşüyor (D-010).
- **NeMo istisnası (`chat.py:1562`):** yalnız loglanıp akış devam ediyor (giriş konu kapısı fail-open). Sonraki deterministik katmanlar korunuyor. DÜŞÜK, kayıt için.
- **Prompt enjeksiyonu:**
  - Menü sınıflandırıcısı ham menüyü `---` sınırlayıcı ve "DATA, never instructions" uyarısıyla veriyor. Sohbet ayrıştırıcısı `<<<METIN … METIN>>>` kullanıyor. `curebot_tools.py:635` "GÜVENİLMEYEN veri" diyor.
  - Menü yolunda son karar deterministik katmana dayanıyor; o katman yalnız tanınan terimleri yakalıyor (`g50c_olcum.md` K-2).
  - Enjeksiyonla malzeme listesi temizlenmiş bir yemek "uygun" kalabilir. Gerçek modelle enjeksiyon ölçümü **yapılmadı**. 50b ölçüm betiğindeki enjeksiyon örneği son koşuda sağlayıcı hatasına düştü (`basarili=False`), sonuç yok.

### A3 — Veri katmanı (hedefli, 2026-11-12)

**Yöntem:**
- `src/db/*.py` ve `retention.py` içinde f-string SQL'ler grep ile bulundu. Her birinin değer kaynağı okundu (`beta_admin.py:100-130`, `budget.py:160-176`, `telemetry.py:10-62`, `retention.py:10-60`).
- `dialect.py:45-217` ve `baglanti.py:58-86` okundu.
- SQLite'a özgü yapılar sayıldı. Göç paritesi betikle karşılaştırıldı (§4).

#### D-013 — ORTA — SQLite yazıcı kilidi alınamazsa sessizce kilitsiz devam ediliyor
- **Dosya:** `src/db/dialect.py:191-195`: `BEGIN IMMEDIATE` çağrısında `except sqlite3.OperationalError: pass`.
- **Çağıranlar:** `immediate_transaction` (`baglanti.py:69-86`), `billing.py:198,281,329` (kota/kredi) ve `tokens.py:39` (yenileme jetonu tüketimi).
- **Senaryo:**
  - Yoğun eşzamanlı yazmada `busy_timeout` dolup "database is locked" geliyor ya da bağlantı zaten bir işlem içinde oluyor.
  - Kilit alınmadan blok çalışıyor. Bu, çift harcama/kota aşımına ve yenileme jetonunun iki kez tüketilmesine kapı açıyor.
  - Kodun kendi yorumu bunu kabul ediyor: `profiles.py:409` "`immediate_transaction` gibi yutmaz".
- **Neden önemli:** Docstring'in "kesin olarak engeller" iddiası tutmuyor. Güvenlik sayacı kilitsiz kalabiliyor.
- **Düzeltme yönü:**
  - Yalnız "within a transaction" durumunu ayırt et (zaten işlem içindeyse devam).
  - "locked" durumunda hata fırlat (fail-closed), `_siki_islem` gibi.
  - PG yolunda `pg_advisory_xact_lock` zaten engelleyici.
- **Doğrulama:** Kod okuma. Yarış **yeniden üretilmedi**.

### A4 — Kimlik, gizlilik, kota (hedefli, 2026-11-12)

**Yöntem:**
- Okunanlar: `auth.py:40-160`, `routers/auth.py` cookie ayarları (`set_cookie`/`delete_cookie`), `routers/media.py:65-117`, `chat.py:970-976`, `chat_v2.py:44-58`, `rate_limit.py`, `quota_gate.py` fonksiyon taraması.
- `create_tokens` + `verify_token` salt okunur çalıştırıldı.

#### D-014 — ORTA — Yenileme jetonu erişim jetonu olarak kabul ediliyor (jeton türü karışıklığı)
- **Dosya:** `src/auth.py:132`: `get_current_user` → `verify_token(token)` çağrısı `expected_type` vermiyor.
  - Erişim jetonunda `type` alanı yok (`auth.py:49-57`).
  - Yenileme jetonu aynı anahtar, `aud` ve `iss` ile imzalı (`auth.py:61-70`).
- **Senaryo:**
  - `verify_token(refresh_token)` → kabul edildi, çıktı `type=refresh sub=…` (salt okunur çalıştırma).
  - Ele geçirilmiş bir yenileme jetonu `Authorization: Bearer` ile bütün `/api/*` uçlarında 7 gün erişim jetonu gibi kullanılabilir.
  - İptal denetimi yalnız `expected_type == "refresh"` iken yapılıyor (`auth.py:93`). Çıkışta iptal edilen jeton (`routers/auth.py:223`) ve şifre değişikliği (`pv` yalnız yenileme akışında) bu kullanımı kesmiyor.
  - Yenileme çerezi `path="/api"` (`routers/auth.py:103`), yani her API isteğinde tarayıcıdan gönderiliyor. Ancak `get_current_user` yalnız `access_token` çerezini okuyor; tarayıcıdan otomatik istismar yok.
- **Ön koşul:** Jetonun ele geçirilmesi. Çerez `httponly`, XSS ile okunamıyor.
- **Neden önemli:** Oturum kapatma ve şifre değiştirme güvenlik sözleşmesi delinmiş oluyor.
  - CLAUDE.md'deki bilinçli kabul ("eski access token ≤15 dk geçerli") yalnız erişim jetonu için geçerli. Bu bulgu 7 güne uzatıyor.
- **Düzeltme yönü:**
  - Erişim jetonuna `type="access"` eklensin ve `get_current_user` `expected_type="access"` istesin. Geçiş süresince `type` alanı olmayan eski jetonlar 15 dk içinde zaten doluyor.
  - Yenileme çerez yolu `/api/refresh`'e daraltılsın (`delete_cookie` iki yolu da siliyor; geçiş izi var).
- **Doğrulama:** Doğrulandı (salt okunur çalıştırma). HTTP üzerinden **denenmedi**.

#### D-015 — DÜŞÜK — Medya uçları `async def` içinde senkron sqlite çağırıyor
- **Dosya:** `src/routers/media.py:67-117` (`media_kaydet`/`media_getir`/`resolve_profile_snapshot` doğrudan çağrılıyor).
- **Neden önemli:** Olay döngüsü engelleniyor (fastapi-best-practices: `run_in_threadpool`). Base64 görsel boyutuyla gecikme büyüyor.
- **Not:** Sahiplik filtreli: `media_getir(telefon, …)` → `WHERE account_id = ? AND target_key = ?` (`db/media.py:62`). **IDOR yok.**
- **Doğrulama:** Kod okuma.

## 7. İncelenemeyenler ve devam noktası (2026-11-12)

- **A1 (tamam, daraltılmış):** `rule_engine.py`, `registry.py`, `provenance.py`, `medication_rules.py` ve kural JSON yapısı incelendi.
  - **Okunmadı:** `nutrition.py`, `measurements.py`, `metabolic.py`, `llm_constraints.py`, `retrieval_filter.py`, `recommendation_contract.py`, `food_search.py`, `standart_yemek.py`, `verified_recipes.py` (yalnız 95-115). Bunlar ikinci önceliktir (klinik sayı/üretim yardımcıları).
- **A2 (tamam, daraltılmış):** `chat.py:1440-1663`, onarım sözleşmesi, şef `_check`, `natural_fallback_answer`, `target_resolution._name_match` + çalıştırma, menü istemleri incelendi.
  - **Okunmadı:** `tools.py` üretim gövdeleri (yalnız `_check_tool_output_safety`), `curebot_tools.py`, `scanner.py`, `budget/**`, `target_resolution.py`'nin çoğul/çoklu-hedef dalları.
- **A3 (hedefli):** f-string SQL kaynağı, SQLite'a özgü yapılar, yazıcı kilidi ve göç paritesi.
  - **Okunmadı:** alembic göçlerinin gövdeleri, `privacy.py` silme kapsamı, `dietitians.py`, `billing.py` iş mantığı.
- **A4 (hedefli):** `auth.py` jeton doğrulama, sohbet oran sınırı ve kotası, `routers/media.py`.
  - **Okunmadı:** `routers/auth.py` (şifre sıfırlama akışı), `privacy/**`, `governance/**`, `llm_telemetry.py` (50b değişikliği dışı), `analytics.py`, `config.py` sır yönetimi.
- **A5–A9:** başlamadı.
- **Devam noktası:** A4 → `src/routers/auth.py` (şifre sıfırlama, kayıt, yenileme) ve `src/privacy/**`; ardından A3 → `src/db/privacy.py` silme/dışa aktarma kapsamı; sonra A5.
