# Görev 49 — CureMenu Tam Kod Denetimi (2026-11-11)

> **Durum: TAMAMLANDI (daraltılmış kapsam; 2026-11-12 ikinci oturum).** A1 ve A2 kurucu daraltmasıyla tamamlandı. A3 ve A4 hedefli tarandı. A5, A6, A7, A9 hedefli tarandı (grep + hedefli okuma; tüm dosyalar okunmadı, ayrıntı §7). A8 repoda tanımlı değil (kapsam tablosunda dosyası yok); bu oturumda "göç gövdeleri + çapraz doğrulama" olarak ele alındı (varsayım). Kapsam daraltması (kurucu kararı): `.claude/skills/**` ve üçüncü taraf dosyalar yalnız yapı kontrolü.
> **Kapanan bulgular (kapandı = ilgili görev, commit):** D-001 (Görev 50 `d329b89` / merge `3b843ee`; 50b `533e514` / merge `616200f`), D-007 + D-011 (Görev 54 `e809de0` / merge `104854d`), D-010 + D-012 (Görev 50b `533e514` / merge `616200f`), D-013 (Görev 55 `3d6808d`) ve D-014 (Görev 55 `3324861`; merge `f00a275`). D-013/D-014 için çalışma ağacındaki kodu bu oturumda yeniden okudum (`src/auth.py:134` `expected_type="access"`, `src/routers/auth.py:227-229` `VeritabaniMesgul` → 503). D-001/D-007/D-010/D-011/D-012 için kapanış kurucu bildirimine ve commit başlıklarına dayanıyor; bu oturumda yeniden üretilmedi.
> İlk oturumda başlatılan salt okunur alt ajanların hepsi kullanım sınırı ya da takılma nedeniyle sonuç vermeden durdu. Raporda alt ajan bulgusu **yok**; buradaki her bulgu ana oturumda doğrulandı.

## 1. Yönetici özeti

- Karar çekirdeği (eşleştirici + `besin_karari`) çekim eki, bitişik yazım, büyük-küçük harf ve ı/i farklarında sağlam (§6 A1 deneme tablosu).
- **D-001 KRİTİK — KAPANDI.** Görev 50 ve 50b ile kapandı: alerjili profilde tanınmayan besin artık "Emin değilim".
- ~~D-007 (YÜKSEK, virgüllü yokluk fail-open)~~ **kapandı (Görev 54, `e809de0`).**
- ~~D-011 (YÜKSEK, "Canım" → Can)~~ **kapandı (Görev 54, `e809de0`).**
- **Açık en büyük risk 1 (D-002 + Görev 50c):** Kaçın kurallı ilaç ve hastalık profillerinde (linezolid, gut) içeriği bilinmeyen işlenmiş gıda "kısıt yok" alıyor. Ayrıntı: `docs/denetim/g50c_olcum.md`.
- **Açık en büyük risk 2 (D-017, ORTA, A4):** Kimlik anahtarı kayması: hafıza, analitik ve LLM-kullanım takma kimlikleri `sub` (telefon/e-posta) üzerinden türetiliyor; telefonsuz hesapta e-posta değişince eski kayıtlar hesap silmede kapsam dışı kalıyor (okuma kanıtı, yeniden üretilmedi).
- **Açık en büyük risk 3 (D-016, ORTA, A4):** Hesap silme çok mağazalı ve atomik değil; ilişkisel silme sonrası bir sonraki adım hata verirse istemci "Hiçbir veri silinmedi" diyor ama hesap gitmiş.
- **Açık en büyük risk 4 (D-023, ORTA, A5):** Mimari kapı kendini koruyamıyor: hook dosyası, `.claude/settings.json`, `.githooks/*` ve `scripts/kapi_denetimi.py` Write/Edit ile kapısız değiştirilebiliyor (probe ile doğrulandı); şema artık `src/db/sema_*.py`/`baglanti.py`'de ama kapı hâlâ `src/database.py` cephesini koruyor.
- ~~D-014 (ORTA, yenileme jetonu erişim jetonu)~~ **kapandı (Görev 55, `3324861`).** ~~D-013~~ **kapandı (Görev 55, `3d6808d`).**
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
| A3 | 0 | 0 | 0 (D-013 kapandı) | 0 | hedefli tarama |
| A4 | 0 | 0 | 2 (D-016, D-017; D-014 kapandı) | 5 (D-015, D-018, D-019, D-020, D-021) | hedefli tarama |
| A5 | 0 | 0 | 3 (D-022, D-023, D-024) | 2 (D-025, D-026) | hedefli tarama |
| A6 | 0 | 0 | 0 | 1 (D-028) | hedefli tarama |
| A7 | 0 | 0 | 1 (D-030) | 0 | hedefli tarama |
| A8 | 0 | 0 | 0 | 0 | göç gövdeleri: yalnız grep (ayrıntı §6 A8) |
| A9 | 0 | 0 | 1 (D-031) | 0 | hedefli tarama |

A1/A2 tablosunda D-007 ve D-011 (YÜKSEK) ile D-010/D-012 (ORTA) artık kapalı: açık sayılar A1: 1 YÜKSEK (D-002 kısmen), A2: 0 YÜKSEK. (Satırlar tarihî olarak korundu.)

Kapandı/yanlış alarm: D-001 (Görev 50/50b), D-007 + D-011 (54), D-010 + D-012 (50b), D-013 + D-014 (55), D-005 (yanlış alarm). Görev 50c KRİTİK bulguları (K-1…K-5) ayrı raporda: `g50c_olcum.md`.

## 3. En kritik (açık, öncelik sırasıyla)

Kapananlar (üstü çizili, gerekçe için 1. bölüm): D-001, D-007, D-010, D-011, D-012, D-013, D-014.

1. 50c K-1/K-3: linezolid/MAO-İ ve gut profilinde içeriği bilinmeyen işlenmiş gıda "kısıt yok" / market `safe`
2. D-002 YÜKSEK (kısmen): ilaç kural adı boşlukları (parmesan, pepperoni; varfarin + kızılcık)
3. D-023 ORTA: mimari kapı kendini (hook, settings, githooks, kapı betiği) ve gerçek şema modüllerini korumuyor
4. D-016 ORTA: hesap silme atomik değil; kısmi başarıda arayüz "hiçbir veri silinmedi" diyor
5. D-017 ORTA: takma kimlikler `sub`'dan türetiliyor; e-posta değişince eski kayıtlar silmede kapsam dışı
6. D-022 ORTA: 20 pakette 215 advisory (PyJWT, pillow, pypdf, aiohttp…); çoğu çalışma zamanı yolunda değil ama belge "tek advisory" diyor
7. D-024 ORTA: CI 30 dk sınırı ve seri koşu; safety_gate / kapı denetimi CI'da yok
8. D-031 ORTA: yedek/silme iddiaları tutarsız; geri yüklemede silinmiş hesap dirilir, hukuki metinler yedekten söz etmiyor
9. D-030 ORTA: bu bulguları sınayan test yok
10. D-004 ORTA: v2 araçları üretim engeli kapısının dışında; koruma testi zayıf
11. D-003 ORTA: hastalık alanına yazılan intolerans sessizce düşüyor
12. D-008 ORTA: alerji kurallarında kural başına onay/kaynak yok
13. DÜŞÜK: D-009, D-015, D-006, D-018…D-021, D-025, D-026, D-028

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

#### A4 devamı (2026-11-12, ikinci oturum): `routers/auth.py` (Görev 55 sonrası), `routers/privacy.py`, `routers/consent.py`, `db/privacy.py`, `db/consent.py`, `privacy/consent.py`

**Yöntem:** Dosyalar baştan sona okundu; silme/ihraç kapsamı `KVKK_TABLO_SINIFI` ile `delete_account_relational_db` karşılaştırıldı; takma kimlik türetme çağrıları grep ile izlendi (`set_llm_context`, `anonymize_account`, `pseudonymous_account_id`, `build_account_memory_key`). Hiçbir bulgu çalıştırılarak yeniden üretilmedi (salt okunur).

**Doğrulanmış temiz:**
- Silme kapsamı: `KVKK_TABLO_SINIFI`'ndaki her `export_sil`/`sadece_sil` tablo ya `delete_account_relational_db` içinde ya da yönlendirici tarafında siliniyor (`analytics_events`, `llm_usage`). Yetki: önce şifre doğrulaması (`privacy.py:151`), Chroma silme hata verirse hiçbir şey silinmeden 503 (`privacy.py:161-168`).
- Dışa aktarma: hafıza okunamazsa 503 (eksik ihraç sessiz verilmiyor), ödeme referansları bilerek dışarıda, medya sahiplik filtreli (`db/privacy.py:308-311`).
- Şifre sıfırlama (`db/profiles.py:427-482`): kod HMAC, tek kullanım, kod başına 5 deneme, hesap başına saatlik sınır, kod tüketimi ile şifre yazımı aynı işlemde, kilit alınamazsa fail-closed, hesap yoksa aynı yanıt ve benzer iş yükü. Giriş: bilinmeyen kimlikte de `hash_password` çalışıyor (zamanlama).
- Silinmiş hesabın jetonuyla profil yeniden doğmuyor: `profil_kaydet_db` bilinmeyen kimlikte hesap OLUŞTURUR (`db/profiles.py:288-302`), fakat `POST /api/profile/save` `saglik_rizasi_sart` bağımlılığına sahip ve `_hesap` çözülemeyen kimlikte 404 veriyor (`privacy/consent.py:89-95`); rıza satırları da silinmiş. Koruma tek bir bağımlılığa dayanıyor (bkz. D-021 notu).
- Rıza kapısı: `llm_izni_kontrol` hesap bağlamı yoksa gerçek kullanıcı ortamında reddediyor; Render `APP_ENV=staging` (`render.yaml:28`), `_REAL_USER_ENVIRONMENTS` içinde.

#### D-016 — ORTA — Hesap silme çok mağazalı ve atomik değil; kısmi başarıda arayüz "Hiçbir veri silinmedi" diyor
- **Dosya:** `src/routers/privacy.py:161-179` (sıra: Chroma → `delete_account_relational_db` (tek commit) → `analytics_delete_account_db` → `llm_usage_hesap_sil_db`; her biri ayrı bağlantı/commit). `frontend/modules/profile-privacy.js:108`: `!res.ok` → "Hesap silinemedi. Hiçbir veri silinmedi, biraz sonra tekrar dene."
- **Senaryo:** İlişkisel silme commit edildikten sonra analitik ya da LLM-kullanım silmesi hata verirse (ör. SQLite kilidi → Görev 55 sonrası `VeritabaniMesgul` 503, PG geçişinde bağlantı hatası) uç nokta 5xx döner, çerezler silinmez, istemci "hiçbir veri silinmedi" gösterir. Oysa profil, rıza, bütçe, hafıza gitmiştir. Yeniden denemede `sifre_hash_getir` `None` döner → 401 "Şifre doğrulanamadı": kullanıcı kalan satırları kendi başına tamamlayamaz.
- **Etki:** Kalan satırlar takma kimlikli sayaçlar (PHI içermez); yetim süpürme (`SILINMIS_HESAP_EN_GEC_GUN = 30`) garantiyi 30 güne bağlıyor. Asıl sorun kullanıcıya yanlış beyan ve silme hakkının yeniden denenememesi.
- **Düzeltme yönü:** Analitik ve LLM-kullanım silmesini `delete_account_relational_db` ile aynı işleme taşı (aynı bağlantı), ya da başarısızlıkta 207/200 + `kalan: [...]` dön ve çerezleri sil; arayüz metnini "bir kısmı silinmiş olabilir" diye düzelt.
- **Doğrulama:** Kod okuma; `tests/test_account_privacy.py` yalnız Chroma hatası senaryosunu (satır 61) ve tam başarıyı sınıyor, ilişkisel sonrası hata senaryosu yok.

#### D-017 — ORTA — Takma kimlikler `sub`'dan türetiliyor; e-posta değişince eski kayıtlar silme kapsamından düşüyor
- **Dosya:** `src/routers/chat.py:985`, `chat_v2.py:49`, `tools.py:625…` `set_llm_context(account_id=telefon)` (telefon = JWT `sub`: telefon ya da e-posta); `src/routers/analytics.py:34-46` `validate_event(account_id=sub)`; `privacy.py:162,174,179` silme de `telefon` ile. Buna karşılık `geri_bildirim` `anonymize_account(account_id)` (değişmez uuid): `chat_v2.py:104`, `db/privacy.py:437`. Aynı hesap için üç ayrı anahtar uzayı var.
- **Senaryo:** Yalnız e-postayla kayıtlı hesap `PUT /api/account/contact` ile e-postasını değiştirir (`privacy.py:113-118` yeni `sub` ile oturum kurar). Önceki e-posta altında yazılmış `llm_usage`, `analytics_events` ve Chroma hafıza kayıtları eski anahtarla duruyor; hesap silerken yalnız YENİ `sub` türetilip siliniyor. Eski satırlar 12 ay (`LLM_USAGE_SAKLAMA_GUN = 365`) / analitik saklama süresine kadar kalır.
- **Etki:** Sayaç kayıtları PHI içermez (takma kimlik + metrik). Hafıza kayıtları (`kullanici_hafizasi`: tercih notları, tahlil özetleri) ise sağlık içeriği taşır; `delete_account_memory` yalnız `account_key` ve profil meta verisinden çıkarılan ad alanlarını siler. Eski `sub` ad alanları `interaction_logs.metadata`'dan bulunuyor olabilir; eski anahtarlı `account_key` kayıtları için bu yol DOĞRULANMADI.
- **Düzeltme yönü:** Tüm takma kimlikleri değişmez `account_id` (uuid) üzerinden türet; geçişte eski `sub`'ı da silme listesine ekle (profil e-posta geçmişi tutulmuyorsa değişim anında eski anahtarı sil).
- **Doğrulama:** Kod okuma; yeniden üretilmedi. Test yok (`tests/test_account_contact_export.py` e-posta değişimini sınıyor, değişimden sonra silmeyi sınamıyor).

#### D-018 — DÜŞÜK — `POST /api/consent` oran sınırsız; yalnız-ekleme tablosu şişirilebilir
- **Dosya:** `src/routers/consent.py:64-90` (`@limiter` yok; `Limiter` varsayılan sınırı tanımsız: `rate_limit.py:40-43`). Her çağrı `consent_records`'a satır ekliyor (UPDATE tetikleyicisi kapalı).
- **Etki:** Kimlikli kullanıcı sınırsız satır yazabilir; ihraç dosyası (`consent_history`) ve `riza_guncel_durumlar_db` sorgusu büyür. Hesap silinince gider.
- **Düzeltme yönü:** `@limiter.limit("60/hour", key_func=authenticated_user_or_ip)`.

#### D-019 — DÜŞÜK — Kayıt iki ayrı işlemde: profil satırı ile şifre özeti; arada hata → şifresiz, kilitli hesap
- **Dosya:** `src/routers/auth.py:145-154` (`profil_olustur_db` commit, sonra `sifre_hash_kaydet`). Ayrıca `except sqlite3.IntegrityError` (satır 149) PostgreSQL'de `psycopg.errors.UniqueViolation`'ı yakalamaz → eşzamanlı kayıtta 409 yerine 500 (42-3 kapsamı).
- **Senaryo:** İki işlem arasında süreç ölürse ya da kilit hatası olursa e-posta/telefon alınmış, şifre `NULL`; yeniden kayıt 409, giriş 401, şifre sıfırlama kodu hesabı bulur ama kullanıcı admin olmadan çıkamaz.
- **Düzeltme yönü:** Şifreyi `profil_olustur_db` içinde aynı INSERT'e ver; PG için hata sınıfı `dialect`'ten.

#### D-020 — DÜŞÜK — E-posta doğrulanmıyor; admin destekli sıfırlama e-postaya güveniyor
- **Dosya:** `routers/auth.py:123-134` (kayıt), `routers/privacy.py:96-119` (iletişim güncelleme); `scripts/admin_sifre_sifirla.py` yalnız "hesap var" kontrolü yapıyor.
- **Senaryo:** Başkasının e-postasıyla kayıt/e-posta değiştirme mümkün; sıfırlama isteği geldiğinde admin kodu o e-postayı yazan kişiye iletir. Beta'da davet listesi (`beta_davetli_epostalar`) hafifletiyor ama davetlinin e-postasıyla ondan önce kayıt olan (squatting) engellenmiyor.
- **Düzeltme yönü:** Canlıya geçişte e-posta doğrulama akışı (CLAUDE.md "telefonla kayıtlı eski hesaplar" borcuyla birlikte).

#### D-021 — DÜŞÜK — Yenileme jetonu tekrar kullanımında aile iptali yok; profil oluşturma koruması tek bağımlılığa dayanıyor
- **Dosya:** `routers/auth.py:252-253`: kullanılmış jeton tekrar gelirse yalnız 401; çalındığı varsayılan jetonun yeni ürettiği zincir iptal edilmiyor (çalan ilk yenileyen taraf zinciri sürdürür). `db/profiles.py:288-302` `profil_kaydet_db` bilinmeyen kimlikte hesap yaratır; silinmiş hesaba yeniden doğuşu yalnız `saglik_rizasi_sart` engelliyor (bir yeni `profil_kaydet_db` çağıranı bu bağımlılığı unutursa silinmiş hesap şifresiz yeniden doğar).
- **Düzeltme yönü:** Tekrar kullanımda hesabın tüm yenileme jetonlarını iptal et (`pv` döndür); `profil_kaydet_db`'ye "yalnız var olan hesap" kipi.

### A5 — Hooks, kapı, betikler, yapılandırma, bağımlılıklar (hedefli, 2026-11-12)

**Yöntem:** `architecture_gate.py` ve `secret_env_guard.py` baştan sona okundu; kapı `_gate_reason` işlevi 31 yola karşı salt okunur sınandı (`importlib` ile yükleme, dosya yazılmadı); `.githooks/pre-commit`, `pre-push`, `.github/workflows/ci.yml`, `render.yaml`, `requirements.txt`, `constraints.txt` okundu; `pip-audit -r constraints.txt --no-deps` çalıştırıldı (yalnız paket adı/sürümü OSV/PyPI'ye gider; sonuç `.tmp/reports/pip_audit_2026-11-12.json`). `scripts/kapi_denetimi.py` (283 satır), `.githooks/post-commit`, `scripts/start_railway.py`, `zero_phi_temizlik_48.py` **okunmadı**.

**Doğrulanmış temiz:** Mutlak yollar `resolve()` ile kanonikleşiyor: `SRC\database.py`, `src\QUALITY\...`, `src\quality\..\database.py` hepsi doğru yola eşlendi (Windows büyük/küçük harf ve `..` atlatması yok). `--approve` TTY + elle yazılan onay kelimesi + glob reddi. Üretim ayarları: `render.yaml` `APP_ENV=staging`, `CUREMENU_COOKIE_SECURE=true`, LangSmith kapalı, `ALLOWED_HOSTS` dar, `/docs` üretimde kapalı, HSTS/`nosniff`/`X-Frame-Options: DENY`/`frame-ancestors 'none'` (`api.py:92-119`). Admin sıfırlama betiği: `https` zorunlu, parça (`#`) içinde kod, loga yazılmıyor.

#### D-022 — ORTA — Bağımlılık taraması: 20 pakette 215 advisory kaydı; belge "tek advisory" diyor
- **Kanıt:** `pip-audit -r constraints.txt --no-deps --disable-pip` → `.tmp/reports/pip_audit_2026-11-12.json`: aiohttp 3.14.1 (14), anyio (3), certifi (2), chromadb 1.5.9 (5; düzeltme sürümü yok), cryptography 49.0.0 (2; düzeltme 50.0.0), filelock (9), gitpython (39), langgraph-sdk (2), msgpack, multidict, oauthlib (3), opentelemetry-api, **pillow 12.2.0 (65; düzeltme 12.3.0)**, pyasn1 (10), **PyJWT 2.13.0 (15; düzeltme 2.14.0/2.15.0)**, **pypdf 6.14.2 (34; düzeltme 6.21.4)**, setuptools (3), soupsieve (2), torch 2.12.1, urllib3 2.7.0 (3).
- **Uygulanabilirlik (kod okuma + grep):**
  - PyJWT: uygulama yalnız `jwt.decode(..., algorithms=[ALGORITHM])` ile HS256 kullanıyor (`src/auth.py:85-88`); `PyJWKClient`/JWK/RSA yolları kullanılmıyor, bulguların çoğu bu yollara ait. `PYSEC-2026-4147` (base64url dışı imza karakteri kabulü) imza değişkenliği doğurur; iptal listesi `jti`'ye bağlı olduğu için jeton iptalini aşmaz. Yine de kimlik kütüphanesi: 2.15.0'a yükseltmek düşük maliyetli.
  - chromadb: `HttpClient`/sunucu kipi kullanılmıyor (grep boş), yalnız gömülü `PersistentClient` → "pre-auth code injection" sunucu bulguları uygulanamaz görünüyor.
  - pillow, pypdf, aiohttp, gitpython: `src/` içinde import yok (grep; yalnız `scripts/memory_probe.py` birini içe aktarıyor) → geçişli bağımlılık; çalışma zamanı yüzeyi doğrulanmadı.
  - cryptography (PKCS7 şifre çözme raporlama) ve urllib3/certifi: doğrudan kullanım izi bulunmadı; yükseltme önerilir.
- **Belge tutarsızlığı:** `docs/DEPENDENCY_SECURITY.md` (20 Temmuz) "tek advisory chromadb" diyor; bugün 20 paket. CI'da `pip-audit` adımı yok (`docs/plan/load_testing_plan.md` T.4 hâlâ plan).
- **Düzeltme yönü:** `constraints.txt` yükseltmesi (PyJWT 2.15.0, cryptography 50, urllib3 2.8, certifi, aiohttp 3.14.4, pillow 13/12.3, pypdf) + kontrollü tam paket; CI'ya haftalık `pip-audit`.

#### D-023 — ORTA — Mimari kapı kendini ve dayanaklarını korumuyor; şema koruması taşınmış dosyaya bakıyor
- **Kanıt (probe, `_gate_reason` çıktısı `None` = serbest):** `.claude/hooks/architecture_gate.py`, `.claude/hooks/secret_env_guard.py`, `.claude/settings.json`, `.githooks/pre-commit`, `scripts/kapi_denetimi.py` (`scripts/` `NEVER_GATED_PREFIXES` içinde), `src/db/sema_tablolar.py`, `src/db/baglanti.py`, `src/db/privacy.py`, `src/auth.py`, `src/llm_telemetry.py`, `src/privacy/consent.py`, `render.yaml`. Kapalı olanlar: `src/database.py` (130 satırlık cephe, CLAUDE.md "doğrudan düzenleme"), `src/graph.py`, `requirements.txt`, `src/quality/`, `src/rules/`, listelenen klinik `data/` dosyaları, `src/`/`apps/`/`alembic/versions/` altındaki YENİ dosyalar.
- **Senaryo:** (1) Bir ajan hook'u ya da `settings.json`'u düzenleyerek kapıyı kaldırabilir; `pre-commit`/`pre-push` de aynı dosyalara dayanıyor ve bu dosyalar `_gate_reason` listesinde olmadığından `kapi_denetimi.py` onları "korumalı yol" saymaz. (2) Gerçek şema (`CREATE TABLE` 28 adet) `src/db/sema_*.py`'de; var olan şema dosyasını değiştirmek (sütun/CHECK/tetikleyici silme) kapıdan geçmez, yalnız yeni alembic dosyası kapıdan geçer. (3) Kimlik/silme/rıza kodu (`auth.py`, `db/privacy.py`, `privacy/consent.py`, `llm_telemetry.py`) CLAUDE.md'de değişmez olarak sayılıyor ama kapıda değil.
- **Ek:** `_run_hook` her istisnada ve bozuk JSON'da izin veriyor (`architecture_gate.py:222-245`, tasarım gereği "oturumu kilitleme"); `secret_env_guard.py:182-190` yalnız `JSONDecodeError`'ı yakalıyor, başka istisna hook'u hata koduyla çökertir (engelleme değil uyarı sayılır) → fail-open.
- **Düzeltme yönü:** `GATED_FILES`'a `.claude/hooks/`, `.claude/settings.json`, `.githooks/`, `scripts/kapi_denetimi.py`, `src/db/sema_*.py`, `src/db/baglanti.py`, `src/db/dialect.py` ekle (kapı bu görevde açık olmalı; liste tek kaynak olduğundan pre-commit de otomatik izler). `NEVER_GATED_PREFIXES`'tan `scripts/kapi_denetimi.py` ayrıştır.
- **Doğrulama:** Probe betiği: `...\scratchpad\probe_gate.py` (salt okunur; `_gate_reason` çağrıları).

#### D-024 — ORTA — CI iş akışı yerel kapıları doğrulamıyor ve süre sınırına sığmıyor
- **Dosya:** `.github/workflows/ci.yml`: `timeout-minutes: 30`, seri `pytest -q tests --ignore=tests/e2e`; CLAUDE.md seri koşuyu ~40 dk (paralel ~11 dk, `pytest-xdist` `requirements-dev`'de) veriyor. CI `requirements.txt`'i yükler, `requirements-dev` ve xdist'i yüklemez. Python 3.11 (Render 3.12.13).
- **Etki:** (a) Tam paket CI'da zaman aşımına düşer ya da hiç kullanılmıyor (bilinmiyor: GitHub'daki geçmiş koşular okunamadı). (b) CI `safety_gate`, `kapi_denetimi` ve `-m postgres` koşturmuyor; `core.hooksPath` yerel yapılandırma olduğundan taze klonda yerel kancalar çalışmaz → kapı atlatmasını sunucu tarafında yakalayan bir şey yok. (c) Python sürüm farkı (3.11 vs 3.12) üretim davranışını denemiyor.
- **Düzeltme yönü:** Python 3.12, `-n 12 --dist loadfile`, `safety_gate` işi ve `scripts/kapi_denetimi.py pre-push` benzeri bir doğrulama adımı; `pip-audit` (D-022).

#### D-025 — DÜŞÜK — `opencv-python-headless` sürüm kısıtı yok; `constraints.txt` yanlış paketi sabitliyor
- **Dosya:** `requirements.txt` "opencv-python-headless", `constraints.txt:105` `opencv-python==4.13.0.92`. Kısıt dosyası kurulmayan pakete uygulanıyor; headless sürümü sınırsız (belge: `DEPENDENCY_SECURITY.md` temiz kurulumda `5.0.0.93`).
- **Düzeltme yönü:** `constraints.txt`'te `opencv-python-headless==<doğrulanan sürüm>`.

#### D-026 — DÜŞÜK — `secret_env_guard` yalnız Write/Edit içeriğine bakıyor, gizli anahtar biçimleri dar
- **Dosya:** `.claude/hooks/secret_env_guard.py:52-73`: yalnız listelenmiş ad = değer atamaları ve `api_key|secret|token|password=` kalıbı; adsız anahtar biçimleri (Google `AIza…`, `ghp_…`) tek başına yakalanmıyor. Bash/PowerShell ile yazma kapsam dışı (CLAUDE.md Görev 43 ile aynı sınır).
- **Düzeltme yönü:** Bilinen sağlayıcı önek kalıpları ekle; `pre-commit` içinde `git diff --cached` taraması.

### A6 — Frontend: sağlık verisi depolama, XSS, LLM metni (hedefli, 2026-11-12)

**Yöntem:** `frontend/` altında `localStorage|sessionStorage|indexedDB` kullanımı ve `innerHTML =` atamaları grep ile sayıldı (103 atama); `${}` içeren ve aynı satırda `escapeHtml/DOMPurify` bulunmayan atamalar tek tek açıldı (yalnız 2: `menu-scanner.js:275`, `smart-grocery.js:49`); `api-client.js`, `auth-manager.js`, `chat-widget.js`, `weekly-actions.js`, `smart-grocery.js`, `profile-privacy.js` ilgili aralıkları okundu. Çok satırlı şablonlarda `escapeHtml` eksikliği grep ile **taranamadı**; 103 atamanın tamamı tek tek okunmadı. Tarayıcıda çalıştırma **yapılmadı**.

**Doğrulanmış temiz:**
- LLM metni HTML'e `DOMPurify.sanitize(marked.parse(...))` (`api-client.js:126-127`, `chat-widget.js:393-394`, `consent-gate.js:57`, `yasal.js:5`) ya da `escapeHtml` ile basılıyor; hata durumunda düz metne düşüyor.
- `menu-scanner.js:275` önizleme değeri `safePreviewDataUrl` ile `data:image/(jpeg|png|webp);base64,` kalıbına zorlanıyor (satır 75-78); `smart-grocery.js:49` sabit yükleme göstergesi. `weekly-actions.js` modal alt başlığı `textContent`.
- Çıkış (`auth-manager.js:95-98`) sohbet, kayıtlı plan, sepet ve hedef önbelleklerini hesap anahtarıyla siliyor; oturum yenilenemezse `window.logout?.()` aynı yolu çalıştırıyor (`api-client.js:65-72`); hesap silme sonrası da `AuthManager.logout` (`profile-privacy.js:109`).
- CSP: `default-src 'self'`, dış kaynak yok, `frame-ancestors 'none'`; `'unsafe-inline'` bilinen zayıflık (`api.py:78-82` yorumu), yeniden raporlanmıyor. Vendored kütüphaneler sabit sürümlü ve `tests/test_frontend_dependencies.py` ile sınanıyor (DOMPurify 3.4.12, marked 12.0.2).

#### D-028 — DÜŞÜK — Sağlık içerikli sohbet ve plan önbelleği `localStorage`'da çıkış yapılmazsa kalıyor
- **Dosya:** `frontend/modules/chat-widget.js:92-107` (son 30 mesaj × 3000 karakter, `cm_chat_v3_<hesap>_<konuşma>`), `weekly-actions.js:181` / `weekly-plan-manager.js` (`cm_saved_plan_json_…`), `smart-grocery.js:213` (`cm_grocery_…`), ayrıca `cm_telefon` (telefon/e-posta).
- **Senaryo:** Ortak cihazda çıkış yapmadan sekme kapatılırsa (access çerezi 15 dk, yenileme 7 gün) sonraki kullanıcı DevTools ile önbelleği okuyabilir; temizlik yalnız `logout()` veya yenileme hatasında çalışıyor, boşta kalma/sekme kapama yolunda değil.
- **Etki:** Cihaz erişimi gerektirir; sağlık/PHI sınıfı içerik (sohbet metni). CLAUDE.md "Legacy frontend dondurulmuş, bug ve güvenlik düzeltmesi evet" kapsamında küçük düzeltme: `sessionStorage`'a taşıma ya da sohbet önbelleğini kaldırma (sunucu zaten geçmişi tutuyor).

### A7 — Testler (hedefli, 2026-11-12)

**Yöntem:** `tests/` 230 `test_*.py` dosyası; `pytest.skip|xfail` ve `except Exception` grep'i, `pyproject.toml` işaretçileri, KVKK/silme testlerinin test adları okundu. Test gövdelerinin çoğu **okunmadı**; hiçbir test bu oturumda koşturulmadı (CLAUDE.md "koşmadığın testi geçti sayma").

**Atlananlar (kod okuma, 11 yer):** `tests/test_batch_portion_fix.py:8` modül düzeyinde atlama (gerekçeli: "UYGULANMAYACAK"; ölü test, silinebilir); `tests/test_architecture_gate_data.py:62` kapı dosyası varken atlıyor (CLAUDE.md Görev 47(b) kuralı: o test koşmamış sayılır); `tests/conftest.py:511` PG sunucusu yoksa atlıyor (`-m postgres`); `tests/sozlesme/test_oneri_guvenlik.py:464,627` sağlayıcı kancası yoksa atlıyor (sessiz kapsam kaybı olabilir); `tests/safety_gate/test_safety_gate.py:481` yalnız `update_baseline`; `tests/e2e/*` harici sunucu; `tests/test_tiktok_harvester.py:153,159` yerel DB yoksa; `tests/test_drug_food_scenarios.py:96` `xfail(strict=True)` (kural yok işaretleri; bir kural eklenince test kırmızıya döner: iyi, bilinçli).

#### D-030 — ORTA — Kritik KVKK ve kimlik yolları için eksik test: kısmi silme, e-posta değişimi sonrası silme, kapı kendini koruma
- **Kanıt:** `tests/test_account_privacy.py` (12 test, adlar okundu): Chroma hatası, tam silme, analitik kapalıyken silme, Faz 2 satırları, e-posta-sadece hesap. Eksik: (i) ilişkisel silme sonrası analitik/LLM-kullanım hatası (D-016); (ii) e-posta değişiminden sonra silme (D-017); (iii) `profil_kaydet_db`'nin silinmiş kimlikle hesap yaratmadığını sınayan doğrudan test; (iv) `architecture_gate._gate_reason`'ın kapı/hook dosyalarını koruduğuna dair test (D-023).
- **Düzeltme yönü:** Önce bu dört testi kırmızı yaz (bulguların yeniden üretimi), sonra kodu düzelt (Görev 47(a) kök neden protokolü).

### A8 — Göç gövdeleri ve çapraz doğrulama (hedefli, 2026-11-12; kapsam varsayımı)

A8 repo belgelerinde tanımlı değil; bu oturumda A3'te "okunmadı" olarak bırakılan alembic göçleri ve bulguların çapraz tutarlılığı olarak ele alındı. Yapılan: `alembic/versions/` dosya adları listelendi (21 göç, son: `0021_sifre_sifirlama`); `DROP TABLE|drop_column|DELETE FROM` içerenler bulundu (`0001`, `0002`, `0003`, `0004`, `0005`, `0007`, `0008`, `0009`, `0010`, `0011`…). **Gövdeler okunmadı**; yıkıcı işlem içeren göçlerin (özellikle `0007_identity_contract`) geri alma (`downgrade`) davranışı ve veri kaybı sınanmadı. Çapraz tutarlılık: `KVKK_TABLO_SINIFI` 28 tablo + alembic 30 `CREATE TABLE` (A3: 28/28 parite) ile tutarlı; D-016/D-017 bulguları A2 `target_resolution` (D-011) ile çelişmiyor.
- **Açık iş:** `0007`, `0013_genetik_hastaliklar_sil` ve `0010_clear_icd11_cache` gövdelerinin okunması (özellikle `0013`: sağlık verisi silen göç; geri alınabilirliği ve KVKK silme kapsamıyla uyumu).

### A9 — Belgeler ve iddia–kod tutarlılığı (hedefli, 2026-11-12)

**Yöntem:** 110 belge dosyasından yalnız şunlar okundu/tarandı: `docs/BACKUP_RESTORE_RUNBOOK.md`, `docs/DEPENDENCY_SECURITY.md`, `docs/DATA_LIFECYCLE.md` (grep), `docs/legal/*` (grep "yedek"), `CLAUDE.md`. `docs/audit/*`, `specs/*`, `docs/plan/*` ve geri kalan belgeler **okunmadı**.

#### D-031 — ORTA — Yedek ve silme iddiaları belgeler arasında tutarsız; hukuki metinler yedekten söz etmiyor
- **Kanıt:** `docs/BACKUP_RESTORE_RUNBOOK.md:18` "Hesap silme artığı yedeklerde en çok 7 gün kalır"; aynı belge madde 6 yedeklerin sunucu dışı, şifreli bir depoda tutulmasını ve hosting snapshot'ını öneriyor (saklama süresi belirtilmemiş) ve geri yükleme adımlarında silinmiş hesapları yeniden silme (tombstone) adımı yok. `src/retention.py:40` yalnız disk üzerindeki günlük kopyayı 7 güne bağlıyor. `docs/legal/*` içinde "yedek" geçmiyor (grep). `docs/DATA_LIFECYCLE.md` yedekten söz etmiyor.
- **Senaryo:** (a) Sunucu dışı kopya veya hosting snapshot 7 günden uzun saklanırsa "en çok 7 gün" iddiası yanlış. (b) Yedekten geri yükleme silinmiş hesabı geri getirir; yeniden silme prosedürü yok. (c) Aydınlatma metni yedek saklama süresini bildirmiyor (KVKK aydınlatma yükümlülüğü için avukat sorusu).
- **Düzeltme yönü:** Runbook'a "geri yükleme sonrası silme günlüğünü yeniden uygula" adımı ve silinen `account_id`/HMAC günlüğü (PHI'sız); yedek süresi tek yerde tanımlı; hukuki metinde yedek maddesi (avukat). Not: `DEPENDENCY_SECURITY.md` "tek advisory" iddiası da bayat (D-022).

## 7. İncelenemeyenler ve devam noktası (2026-11-12)

- **A1 (tamam, daraltılmış):** `rule_engine.py`, `registry.py`, `provenance.py`, `medication_rules.py` ve kural JSON yapısı incelendi.
  - **Okunmadı:** `nutrition.py`, `measurements.py`, `metabolic.py`, `llm_constraints.py`, `retrieval_filter.py`, `recommendation_contract.py`, `food_search.py`, `standart_yemek.py`, `verified_recipes.py` (yalnız 95-115). Bunlar ikinci önceliktir (klinik sayı/üretim yardımcıları).
- **A2 (tamam, daraltılmış):** `chat.py:1440-1663`, onarım sözleşmesi, şef `_check`, `natural_fallback_answer`, `target_resolution._name_match` + çalıştırma, menü istemleri incelendi.
  - **Okunmadı:** `tools.py` üretim gövdeleri (yalnız `_check_tool_output_safety`), `curebot_tools.py`, `scanner.py`, `budget/**`, `target_resolution.py`'nin çoğul/çoklu-hedef dalları.
- **A3 (hedefli):** f-string SQL kaynağı, SQLite'a özgü yapılar, yazıcı kilidi ve göç paritesi.
  - **Okunmadı:** alembic göçlerinin gövdeleri, `privacy.py` silme kapsamı, `dietitians.py`, `billing.py` iş mantığı.
- **A3 ek (2. oturum):** `src/db/privacy.py` silme/ihraç kapsamı tamamen okundu (A4 devamı). Hâlâ okunmadı: alembic göç gövdeleri, `dietitians.py`, `billing.py`.
- **A4 (hedefli, 2. oturumla genişledi):** `auth.py` jeton doğrulama, sohbet oran sınırı/kotası, `routers/media.py`, `routers/auth.py`, `routers/privacy.py`, `routers/consent.py`, `db/privacy.py`, `db/consent.py`, `privacy/consent.py`, `privacy/legal.py` (ilk 60 satır).
  - **Okunmadı:** `privacy/llm_context.py`, `privacy/redaction.py`, `governance/**`, `llm_telemetry.py` (yalnız `anonymize_account`/bağlam), `analytics.py` (yalnız `validate_event`), `config.py` sır yönetimi, `db/profiles.py` (şifre sıfırlama ve iletişim güncelleme dışı), `memory.py` (yalnız silme işlevi).
- **A5 (hedefli):** `architecture_gate.py`, `secret_env_guard.py`, `.claude/settings.json`, `.githooks/pre-commit`, `pre-push`, `ci.yml`, `render.yaml` (bölümler), `requirements.txt`, `constraints.txt` (pip-audit), `scripts/bootstrap_staging.py`, `scripts/admin_sifre_sifirla.py`.
  - **Okunmadı:** `scripts/kapi_denetimi.py` (283 satır), `.githooks/post-commit`, `scripts/start_railway.py`, `zero_phi_temizlik_48.py`, kalan ~40 betik, `.agents/**` ve `.claude/skills/**` (yalnız yapı kontrolü; kurucu kararı), `config.py`.
- **A6 (hedefli):** `localStorage/innerHTML` taraması ve ilgili modül aralıkları (§6 A6). **Okunmadı:** 103 `innerHTML` atamasının çoğu (yalnız `${}`+kaçışsız olanlar süzüldü), `beta-admin.js`, `analytics-dashboard.js`, `kayit.html`/`giris.html` gövdeleri, tarayıcıda çalıştırma yok.
- **A7 (hedefli):** yalnız atlama/xfail grep'i, `pyproject.toml`, `test_account_privacy.py` test adları. Hiçbir test koşturulmadı.
- **A8:** tanımsız; göç dosya adları ve DROP/DELETE grep'i (gövdeler okunmadı).
- **A9:** `BACKUP_RESTORE_RUNBOOK.md`, `DEPENDENCY_SECURITY.md`, `DATA_LIFECYCLE.md` (grep), `CLAUDE.md`. 100+ belgenin kalanı okunmadı.
- **Yapılmayanlar (tümü):** hiçbir bulgu çalıştırılarak yeniden üretilmedi (D-016, D-017, D-019, D-021, D-023 kod okuma / probe; D-023 probe `_gate_reason` çağrısı); tam paket koşulmadı; GitHub CI geçmişi okunamadı.
- **Devam noktası (sonraki oturum, öncelik sırasıyla):**
  1. `scripts/kapi_denetimi.py` + `.githooks/post-commit` okuma (D-023'ün pre-commit tarafı).
  2. D-016/D-017 yeniden üretim testleri (kırmızı test önce; Görev 47(a)).
  3. A8: `alembic/versions/0007`, `0010`, `0013` gövdeleri.
  4. A6: kalan `innerHTML` atamaları (çok satırlı şablonlar) için `escapeHtml` eksiği taraması.
  5. A2 okunmayanlar: `tools.py` üretim gövdeleri, `curebot_tools.py`, `scanner.py`, `budget/**`.
