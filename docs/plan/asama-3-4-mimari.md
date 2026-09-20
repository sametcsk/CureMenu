# Mimari Karar: Aşama 3 (Fernet Şifrelemesi) + Aşama 4 (Monolit Parçalanması)

Tarih: 2026-09-18 · Durum: **Onay bekliyor** · Kapı: **kapalı**

---

## 0. Önce rapor: Görev 1'in gerçek boyutu

CEO'm, "kalan 2 kırmızı test" dediniz. Ölçtüm; durum şu:

**`tests/test_hardcode_elimination.py` → çözüldü.** Gerçekten bayat bir fixture'dı: `ResolvedProfileSnapshot`'a var olmayan `preferences`/`dislikes` alanları veriyor ve 11 zorunlu alanı atlıyordu. Gerçek 18 alanlı kurucuyla değiştirdim. **14 passed.** Bu bir test düzeltmesiydi, `mentor-architect` kapısına girmiyor, o yüzden onay beklemeden yaptım.

**`tests/test_fail_closed_and_diagnostic_shield.py` → "eksik bir fonksiyon" değil.** Dosya collect bile edilemiyor (`ImportError`), yani içindeki ~32 test hiç çalışmıyor — "1 kırmızı test" değil, görünmez bir blok. İçinde üç ayrı eksik var:

| # | Eksik | Boyut |
|---|---|---|
| 1 | `is_medical_diagnosis_or_prescription_request` yok | **Yeni klinik sınıflandırıcı.** Test 20 "bloklanmalı" + 8 "bloklanmamalı" vakası tanımlıyor. |
| 2 | `CureBotIntentPlan.intent` Literal'ında `"medical_diagnosis_or_prescription"` yok; `safety_action` alanı **hiç yok** | **Tüm LangGraph'ın bağlı olduğu Pydantic modelinde şema değişikliği.** |
| 3 | Son 4 test `ResolvedProfileSnapshot`'ı hayali bir API ile kuruyor (`target_role`, `display_name`, `age`, `gender`) | Gerçek dataclass 18 alanlı; bu alanların hiçbiri yok. Test yeniden yazılmalı. |

Bu dosya hariç suite şu an **713 passed, 0 failed**.

Yani Görev 1 = *bir bayat fixture (bitti)* + *Aşama 2'nin yazılmamış klinik kalkanı (yeni klinik karar yolu → hem `mentor-architect` hem `clinical-safety-review` devrede)*. Bunu sessizce yazmam doğru olmaz; aşağıda tasarımın içine aldım.

Ayrıca: atıfta bulunduğunuz Mermaid diyagramı hiç dosyaya yazılmamıştı. Bu dosya o boşluğu kapatıyor — bundan sonra kalıcı.

---

## 1. Varsayımlar

- Beta ölçeği: birkaç yüz hesap. Hesap başına 1 `profiles` satırı, 20–200 `interaction_logs` satırı.
- SQLite/WAL tek dosya, tek sunucu. Postgres geçişi bu operasyonun kapsamında değil.
- Tehdit modeli: **disk/yedek sızıntısı** (çalınan `.db` dosyası, yedek kopyası, yanlış paylaşılan volume). Canlı süreç belleğine erişen bir saldırgan bu tasarımın kapsamı dışında — anahtar zaten o süreçte.
- Anahtar bir ortam değişkeninden gelir. Yoksa **kalıcı** bir yerel geliştirme anahtarı dosyası kullanılır.
- Şifreleme, sorguya giren hiçbir sütuna uygulanmaz. Bu bir tercih değil, teknik zorunluluk.

## 2. Yük Tahmini

| Kalem | Tahmin |
|---|---|
| Fernet boyut artışı | ~1.4× (base64 + 57 bayt başlık). 2 KB profil → ~2.8 KB. |
| Şifreleme/çözme maliyeti | Satır başına ~10–50 µs. Bir LLM çağrısı 1–50 s. **Ölçülemez düzeyde.** |
| Etkilenen satır (beta) | ~300 profil + ~30.000 log satırı. |
| Geri dönük okuma maliyeti | Eski düz metinde 1 başarısız `InvalidToken` denemesi/satır — ihmal edilebilir. |
| Yeni migration | **Yok.** Yerinde şifreleme; `TEXT` sütunu token'ı olduğu gibi tutar, şema değişmiyor. |

Migration paritesi kuralı (`_ensure_db()` ↔ `alembic/versions/`) **tetiklenmiyor** — yeni tablo ve yeni sütun yok.

---

## 3. Diyagramlar

### 3.1 Aşama 3 — Şifreleme katmanı ve Zero-Downtime okuma

```mermaid
flowchart TD
    subgraph WRITE["YAZMA yolu"]
        W1[profil_kaydet_db / etkilesim_logla] --> W2[redact_text — mevcut PII temizliği]
        W2 --> W3["encrypt() — Fernet"]
        W3 --> W4[(SQLite TEXT sütunu)]
    end

    subgraph READ["OKUMA yolu — geriye dönük uyumlu"]
        R1[(SQLite TEXT sütunu)] --> R2{"gAAAAA ile mi başlıyor?"}
        R2 -- hayır --> R3["ESKİ DÜZ METİN — olduğu gibi döndür"]
        R2 -- evet --> R4["Fernet.decrypt()"]
        R4 -- başarılı --> R5[düz metin]
        R4 -- InvalidToken --> R6{"sütun kritik mi?"}
        R6 -- "profil_data" --> R7["FAIL CLOSED — hata fırlat"]
        R6 -- "istek / cevap" --> R8["okunamadı işaretle, boş döndür"]
    end

    R7 -.-> SAFE["Boş profil ASLA üretime girmez"]

    style R7 fill:#c62828,color:#fff
    style SAFE fill:#c62828,color:#fff
    style W3 fill:#2e7d32,color:#fff
```

**Bu diyagramdaki tek kritik kutu kırmızı olan.** Sebebi aşağıda §4.1'de.

### 3.2 Aşama 4 — `src/database.py` → `src/db/` paketi

```mermaid
flowchart TD
    SHIM["src/database.py — ince re-export kabuğu, __all__"]

    SHIM --> CORE["db/core.py — _connect, get_db, get_connection, _ensure_db"]
    SHIM --> CRY["db/crypto.py — Fernet (Aşama 3 burada yaşar)"]

    CORE --> PRO["db/profiles.py"]
    CORE --> LOG["db/logs.py"]
    CORE --> TOK["db/auth_tokens.py"]
    CORE --> BETA["db/beta_admin.py"]
    CORE --> TEL["db/telemetry.py"]
    CORE --> ART["db/artifacts.py — artifact + media"]
    CORE --> CLI["db/clinical.py"]
    CORE --> DIE["db/dietitians.py"]
    CORE --> CAT["db/catalog.py — expert_rules, verified_recipes, icd11"]
    CORE --> MAC["db/macros.py"]
    CORE --> ANA["db/analytics.py"]
    CORE --> PRV["db/privacy.py — export, silme, retention"]

    CRY -.-> PRO
    CRY -.-> LOG

    PRV -.->|"çapraz bağımlılık"| LOG
    LOG -.->|"kullanici_adi fallback"| PRO

    style SHIM fill:#1565c0,color:#fff
    style CORE fill:#ef6c00,color:#fff
    style CRY fill:#2e7d32,color:#fff
```

`_ensure_db()` **tek global kapı** olarak `core.py`'de kalır — 14 alt modülün hepsi onu çağırır. Domain başına bölmek `_db_initialized` tek-gerçek-kaynağını kırar ve test DB semantiğini bozar.

### 3.3 Aşama 4 — `src/routers/tools.py` → `src/routers/tools/` paketi

```mermaid
flowchart TD
    INIT["tools/__init__.py — router birleştirir + HER sembolü re-export eder"]
    INIT --> SH["tools/_shared.py — _check_tool_output_safety, _safety_block_detail, _parse_json_model, _render_recipe, _run_model_with_timeout, sabitler"]
    INIT --> WP["tools/weekly_plan.py — /weekly-plan, /saved, /plan-action"]
    INIT --> SC["tools/scanning.py — /scan-menu, /scan-menu-image, /fridge-scan, /upload-health-record"]
    INIT --> SHOP["tools/shopping.py — /shopping-list, /saved"]
    INIT --> FB["tools/feedback.py — /feedback, /compliance"]

    SH --> WP
    SH --> SC
    SH --> SHOP
    CB["src/curebot_tools.py — 8 private sembole RUNTIME bağımlı"] -.-> SH
    T["8 test dosyası — src.routers.tools.X patch'liyor"] -.->|"KIRILMA RİSKİ"| INIT

    style INIT fill:#1565c0,color:#fff
    style T fill:#c62828,color:#fff
```

---

## 4. Neden Bu Mimari

### 4.1 En kritik karar: çözme hatası fail-closed olmalı

Bu tasarımın en önemli satırı şifreleme değil, **şifre çözme başarısız olduğunda ne olduğu**.

`profil_data`, kullanıcının hastalık/alerji/ilaç listesini taşır. `resolve_food_constraints` tam olarak bu veriden `hard_avoid_ingredients` üretir. Eğer çözme hatasında "boş profil" döndürürsek:

> yanlış anahtar → profil boş görünür → alerji listesi boş → `hard_avoid_ingredients` boş → **sistem alerjeni serbestçe menüye koyar.**

Bu, sessiz bir klinik güvenlik ihlalidir ve tam olarak fail-closed prensibinin yasakladığı şeydir. Bu yüzden `profil_data` çözülemezse **istisna fırlatır**, boş dönmez. Kullanıcı "profilini şu an okuyamıyorum" hatası alır — güvensiz bir menü değil.

`istek`/`cevap` (geçmiş log metni) için aynı sertlik gerekmez: bunlar üretime girmez, sadece geçmiş görüntüsüdür. Orada "okunamadı" işareti yeterli.

### 4.2 Hangi sütunlar şifrelenir — ve hangileri şifrelenemez

Fernet, bir sütunu `WHERE`/`LIKE`/`ORDER BY`/`GROUP BY`/`JOIN`'e sokulamaz hale getirir. Kodu taradım:

| Sütun | Hassas mı? | Sorguya giriyor mu? | Karar |
|---|---|---|---|
| `profiles.profil_data` | **Evet** — tam sağlık profili | Hayır. Sadece `telefon` ile seçiliyor (`database.py:445`) | ✅ **Şifrele** — sıfır kırılma |
| `interaction_logs.istek` | **Evet** — ham sohbet | **Evet** — `beta_interactions_ara` `LIKE` yapıyor (`:653`) | ⚠️ Şifrele, **admin arama bedeli var** |
| `interaction_logs.cevap` | **Evet** — ham cevap | **Evet** — aynı `LIKE` (`:653`) | ⚠️ Şifrele, aynı bedel |
| `interaction_logs.metadata` | Kısmen — zaten `redact_json_string`'den geçiyor | **Evet** — `metadata LIKE ?` konuşma zincirini kuruyor (`:693`) | ❌ **Şifreleme** — §6'da gerekçe |
| `profiles.sifre_hash` | Kimlik bilgisi | Hayır | ❌ **Şifreleme** — zaten hash; üstüne şifreleme fayda getirmez, kilitlenme riski getirir |

`clinical_decisions.istek` / `final_answer` de aynı derecede hassas ama siz bu iki tabloyu saymadınız; kapsamı büyütmeden önce sormak istiyorum (§9).

Ek iki kırılma noktası (`src/` dışında, ama gerçek):
- `clean_db.py:4` — `DELETE FROM interaction_logs WHERE cevap LIKE '%biomarkers%'`
- `scripts/backfill_family_yakinlik.py:37/:55/:67` — `profil_data`'yı ham SQL ile okuyup yazıyor. Şifrelemeden sonra bu script **sessizce bozuk veri yazar**; helper'lardan geçmeye çevrilmeli.

### 4.2.1 Bu soru daha önce sorulmuş — ve cevabı "hayır" olmuş

Denetim dosyalarında kayıtlı bir karar var ve talimatınızla çelişiyor. Bunu size göstermeden ilerlemem doğru olmaz:

> `docs/audit/OPEN_QUESTIONS.md:108-114` · **Q-09 — At-Rest Şifreleme**
> "Kolon seviyesi şifreleme anahtar yönetimi ve **arama kısıtı** getirir; ancak veritabanı sızıntısında notları korur. **MVP için disk şifrelemesi + strict RLS önerilir**; kurumsal aşamada KMS'e geçilebilir."

`docs/audit/AUDIT_INDEX.md:200` bunu "kullanıcı kararı bekleyen 7 açık konu"dan biri olarak listeliyor ve `OPEN_QUESTIONS.md:264` onu **Faz 3 (6-8 hafta)** olarak takvimlemiş.

Yani: denetim, tam olarak §6.1'de bulduğum arama kısıtı yüzünden kolon şifrelemesini MVP için **önermemiş**. Siz şimdi onu istiyorsunuz. Bu meşru bir karar değişikliği olabilir — tehdit modeliniz değişmiş olabilir — ama bilinçli olmalı. İki yol var:
- **Talimatı uygula:** kolon şifrelemesi, arama bedelini kabul ederek. (Aşağıdaki tasarım bu.)
- **Denetimin önerisini uygula:** Railway volume/disk şifrelemesi + sıkı erişim kontrolü. Kod değişikliği ~sıfır, arama korunur, ama çalınan `.db` dosyasına karşı koruma sağlamaz — yalnızca çalınan **diske** karşı.

### 4.3 Anahtar yönetimi — "otomatik fallback"in tehlikeli okuması

"Otomatik/geçici key" talimatınızı en riskli haliyle uygularsam — süreç başlarken `Fernet.generate_key()` — **her yeniden başlatmada tüm geçmiş veri kalıcı olarak okunamaz hale gelir.** Bu veri kaybıdır.

Bu yüzden şöyle yorumluyorum:
1. `CUREMENU_ENCRYPTION_KEY` ortam değişkeni varsa onu kullan (üretim yolu).
2. Yoksa `.curemenu_dev_key` dosyasına **kalıcı** bir anahtar üret/oku (gitignore'lu). Geliştirme kolaylığı sağlar, restart'a dayanır.
3. Her iki durumda da anahtar yokken **gürültülü bir uyarı** logla.

Anahtarın kendisi asla loglanmaz, telemetriye girmez.

### 4.4 Zero-Downtime: tembel geçiş (lazy migration)

Backfill script'i yok. Yazma daima şifreler; okuma token'ı tanır, tanımazsa düz metin kabul eder. Eski satırlar dokunulduklarında kendiliğinden şifrelenir. Backfill isterseniz ayrı bir `scripts/` işi olarak sonra eklenebilir — ama sistemin çalışması için gerekli değil.

### 4.5 Aşama 4: neden re-export kabuğu

`src/database.py`'den **50'den fazla sembol** 9 router, 3 `src/` modülü, 5 script/test tarafından import ediliyor; 4 dosya da `import src.database as db` ile tüm modülü alıyor. Bunları tek tek güncellemek geniş ve gereksiz bir diff üretir. `src/database.py`'yi `__all__` ile ince bir kabuğa çevirmek tüm bu yüzeyi olduğu gibi korur.

---

## 5. Elenen Alternatifler

| Alternatif | Neden elendi |
|---|---|
| **SQLCipher / tam-veritabanı şifrelemesi** | Disk sızıntısına karşı daha güçlü ve sorgu kırmıyor. Ama `sqlite3` yerine `pysqlcipher3` gerektirir — derlenmiş yeni bağımlılık, Railway dağıtım riski ve WAL yapılandırma farkları. "Gereksiz bağımlılık yok" kuralına çarpıyor. |
| **Arama için deterministik şifreleme / HMAC blind index** | `istek LIKE` aramasını kurtarırdı. Ama serbest metinde alt-dize araması için blind index çalışmaz (yalnızca tam eşleşmede), ve deterministik şifreleme aynı metin için aynı token üretip frekans analizine açık hale getirir. Sağlık verisinde bu kötü bir takas. |
| **`metadata` sütununu da şifrele** | `beta_konusma_kayitlari` (`:693`) `metadata LIKE ?` ile `conversation_id`'yi bulur. Şifrelersem CureBot konuşma görünümü tamamen çöker. Kazanç düşük (alan zaten redakte), bedel yüksek. |
| **Aşama 3 ve Aşama 4'ü tek seferde yapmak** | `src/database.py` hem şifreleme alacak hem 14 parçaya bölünecek. Bir test kırıldığında hangi operasyonun kırdığını ayırt etmek imkânsız hale gelir. §9'da sıralı yapmayı öneriyorum. |
| **`src/routers/tools.py`'yi bölüp patch hedeflerini güncellemek** | 8 test dosyasındaki onlarca `@patch("src.routers.tools.X")` satırını yeniden yazmak gerekir. Testleri koda uydurmak, kodu teste uydurmaktan daha risklidir — regresyonu görünmez kılar. |

---

## 6. Dezavantajlar (Ne pahasına)

1. **Beta admin serbest-metin araması ölür.** `beta_interactions_ara`'nın `istek LIKE ? OR cevap LIKE ?` filtresi şifreli sütunda hiçbir şey bulmaz. Üç seçenek var ve **bu sizin kararınız**:
   - (a) Arama alanını kaldır — en dürüst, en basit.
   - (b) Aramayı Python'da, satır sayısı sınırlı (örn. son 2.000 satır) bir pencerede çöz-ve-filtrele yap — sayfalama doğruluğu bozulur.
   - (c) `istek`/`cevap`'ı şifrelemeden bırak — ama o zaman Aşama 3'ün asıl amacı büyük ölçüde boşa çıkar.
   Önerim **(a)**. Kıracağı test nokta atışı belli: `tests/test_beta_admin.py:144 test_search_matches_redacted_input_output_only`.
2. **Telefon numarası düz metin kalır — ve bu kaçınılmaz.** `profiles.telefon` birincil anahtar, `interaction_logs.telefon` ise yabancı anahtar. Şifrelenirse `ON CONFLICT(telefon) DO UPDATE` upsert'i çöker (her kayıt yeni satır açar), `WHERE telefon = ?` hiçbir şey bulmaz. Aynı şekilde `sayfa` (GROUP BY) ve `tarih` (retention `DELETE ... WHERE tarih < ?`) da düz kalmak zorunda — `tarih`'i şifrelemek **veri saklama/silme uyumluluğunu** kırardı. Yani bu tasarım *sağlık içeriğini* korur, *kimliği* değil. Çalınan bir `.db` dosyası hâlâ "kim kullanıyor" sorusunu cevaplar, "neyi var" sorusunu cevaplamaz.
3. **Veri, anahtara rehin.** Anahtar kaybolursa veri kaybolur. Yedekleme prosedürü artık anahtarı da kapsamak zorunda.
4. **Boyut ~1.4×.** Beta ölçeğinde önemsiz, Postgres geçişinde hatırlanmalı.
5. **`re-export` + `patch` tuzağı (Aşama 4'ün en büyük riski).** `src/db/privacy.py` içinden `loglari_getir_db` çağrılırsa, `@patch("src.database.loglari_getir_db")` o çağrıyı **yakalamaz** — kabuktaki bağı yamalar, alt modüldeki adı değil. Aynı tuzak `src/routers/tools/` için daha da geniş: 8 test dosyası `src.routers.tools.X` yamalıyor. Bu, testlerin *sessizce yanlış kodu* test etmesine yol açabilir. Mitigasyon: alt modüller arası çağrılar modül niteliği üzerinden yapılır (`from src.db import logs` → `logs.loglari_getir_db(...)`), böylece yama görünür kalır.
6. **Diff büyük.** ~2.900 satır iki dosyadan 19 dosyaya taşınır. `git blame` geçmişi bu dosyalarda bulanıklaşır.

---

## 7. Etkilenecek Dosyalar

**Aşama 3**
- `src/db/crypto.py` — **YENİ** (kapı gerekli)
- `src/database.py` — `profil_getir_db`, `profil_kaydet_db`, `etkilesim_logla`, log okuyucuları (**kapı gerekli**)
- `requirements.txt` — `cryptography` **doğrudan** bağımlılık olarak eklenir. Şu an yalnızca `constraints.txt:28`'de `==49.0.0` olarak pinli, yani geçişli; pinlenmemiş/dolaylı bir kütüphaneye veri şifrelemesi bağlamak kabul edilemez. (**kapı gerekli**)
- `src/config.py` — `CUREMENU_ENCRYPTION_KEY` ayarı + `validate_startup_security()` (`:160-197`) içine üretimde zorunluluk kontrolü. Bu, `JWT_SECRET_KEY` için zaten var olan kalıbın aynısı.
- `scripts/backfill_family_yakinlik.py` — ham `profil_data` SQL'i helper'a çevrilir (aksi halde sessizce bozuk veri yazar)
- `clean_db.py` — `cevap LIKE` temizliği artık çalışmaz
- `alembic/versions/` — **gerekli değil** (şema değişmiyor)
- `tests/test_encryption.py` — YENİ (test, kapı dışı)

**Aşama 4**
- `src/db/*.py` — 14 yeni dosya (**kapı gerekli**)
- `src/database.py` → ince kabuk (**kapı gerekli**)
- `src/routers/tools/*.py` — 6 yeni dosya (**kapı gerekli**)
- `src/curebot_tools.py` — 8 private sembol import'u `_shared`'a yönlenir

**Görev 1 (Aşama 2 kalanı)**
- `src/curebot_intent.py` — `is_medical_diagnosis_or_prescription_request` + `CureBotIntentPlan` şema değişikliği
- `tests/test_fail_closed_and_diagnostic_shield.py` — son 4 testin snapshot kurulumu gerçek API'ye çevrilir

## 8. Güvenlik Etkisi

| Kural | Etki |
|---|---|
| **6 gıda değişmezi** | Doğrudan etkilenmiyor — **ama** §4.1'deki fail-closed çözme kuralı olmazsa 1. ve 2. değişmez sessizce delinir. O kural bu tasarımın ayrılmaz parçası. |
| **Zero-PHI telemetri** | **İyileşiyor.** Anahtar asla loglanmaz/telemetriye girmez. Telemetri zaten sadece skaler sayıyor; değişmiyor. |
| **Fail-closed üretim (422, GENERATE→CHECK→REPAIR≤2)** | Üretken yollar değişmiyor. Şifreleme yalnızca kalıcılık katmanında. Repair sınırı `2` sabit kalıyor. |
| **ORM yasağı** | **Korunuyor.** `cryptography` bir ORM değil; ham `sqlite3` ve `?` parametreleri aynen kalıyor. SQLAlchemy `src/` altına girmiyor. |
| **Migration paritesi** | Tetiklenmiyor — yeni tablo/sütun yok. |
| **Klinik kalkan (Görev 1)** | Yeni klinik karar yolu. `clinical-safety-review` içerik üzerinde ayrıca çalışmalı; 20 blok vakası tek başına yeterli kanıt değil. |

---

## 9. Size iki sorum var

1. **Beta admin serbest-metin araması** — §6.1'deki (a)/(b)/(c)'den hangisi? Önerim (a): arama alanını kaldır.
2. **Sıralama** — Aşama 3 ve 4'ü aynı anda yapmamı mı istersiniz, yoksa **önce 3 (küçük, izole, ölçülebilir) → suite yeşil → sonra 4 (büyük, riskli)** mi? Önerim ikincisi; tek bir kırmızı testin sebebini ayırt edebilmek için.

Ayrıca: `clinical_decisions.istek`/`final_answer` da en az `interaction_logs` kadar hassas. Kapsama dahil edeyim mi, yoksa bu tur `profiles` + `interaction_logs` ile mi sınırlı kalsın?

---

**Onayınızı bekliyorum. Kodu yazmam için "Mantığı anladım, kodu yaz" demeniz yeterli.**

Kapı şu an kapalı. Onaydan sonra Aşama 3 için şunu çalıştırmanız gerekiyor:

```bash
python .claude/hooks/architecture_gate.py --approve \
  --paths src/database.py requirements.txt src/db \
  --reason "Asama 3: Fernet at-rest sifreleme"
```
