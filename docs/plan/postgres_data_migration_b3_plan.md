# CureMenu — PostgreSQL Veri Taşıma ve Yetim Kayıt Analiz Planı (Faz B3)

**Belge Konumu:** `docs/plan/postgres_data_migration_b3_plan.md`  
**Tarih:** 2026-09-08  
**Kapsam:** SQLite (`healmenu.db` & `railway_healmenu_readonly.db`) → PostgreSQL 16 Staging/Production veri taşıma stratejisi, Foreign Key (FK) ilişkisel bütünlük analizi, Yetim (Orphan) kayıt ölçümleri ve Sıfır-PHI (Zero-PHI) veri göç protokolü.  
**Durum:** Taslak & Karar Aşaması · Salt-Okunur İnceleme · Kod / Migration / Veri Silme İşlemi İçermez.

---

## 1. Kaynak ve Hedef Ortam Doğrulaması

### 1.1 Kaynak Veritabanı Yolları ve Nitelikleri
CureMenu veri katmanında incelenen iki temel SQLite kaynak veritabanı bulunmaktadır:

1. **Aktif Yerel Geliştirme Veritabanı (Primary Local Source):**
   - **Tam Dosya Yolu:** `C:\Users\samet\PycharmProjects\healmenu\healmenu.db`
   - **Boyut:** ~5.54 MB (5,541,888 bayt)
   - **Yapılandırma:** `src/config.py:43` (`CUREMENU_DB_PATH = "healmenu.db"` varsayılanı)
   - **Nitelik:** Aktif geliştirme, test senaryoları ve yerel kullanıcı oturumlarını içeren ana çalışma kopyası.

2. **Salt-Okunur Canlı Anlık Görüntüsü (Railway Production Snapshot):**
   - **Tam Dosya Yolu:** `C:\Users\samet\PycharmProjects\healmenu\railway_healmenu_readonly.db`
   - **Boyut:** ~3.33 MB (3,330,048 bayt)
   - **Nitelik:** Canlı Railway dağıtımından referans ve denetim amacıyla alınmış, üzerinde hiçbir yazma işlemi yapılmayan salt-okunur üretim anlık görüntüsü.

3. **Yedek Arşivleri:**
   - **Dizin:** `C:\Users\samet\PycharmProjects\healmenu\database_backups\`
   - **Örnek Snapshot:** `healmenu_backup_20260715_204426_764644.db` (~933 KB)

### 1.2 Hedef PostgreSQL Ortamları
- **PostgreSQL 16 Staging Cluster:**
  - **Cluster Konumu:** `C:\Users\samet\pg_curemenu_staging\data`
  - **Erişim:** `127.0.0.1:5433` (Veritabanları: `curemenu_staging`, izole test için `curemenu_test_clean`)
- **PostgreSQL 16 Production:**
  - **Dağıtım Hedefi:** Railway Managed PostgreSQL 16
  - **Şema Kapsamı:** B1 ve B2 Alembic revizyonları ile tanımlanmış **10 uygulama tablosu + `alembic_version` (toplam 11 tablo)**, 5 indeks ve 2 UNIQUE constraint.

### 1.3 Gizlilik ve Sıfır-PHI (Zero-PHI) Güvenlik İlkesi
Bu analiz ve müteakip taşıma sürecinde **HIPAA, KVKK ve CureMenu Gizlilik Sözleşmesi** gereği:
- Terminal çıktılarına, loglara, hata kayıtlarına veya dokümanlara hiçbir telefon numarası, kullanıcı adı, şifre özeti, e-posta adresi, chat mesajı, tahlil/biyobelirteç değeri veya sağlık geçmişi yazdırılamaz.
- Tüm analizler **yalnızca tablosal kayıt sayıları, aggregate metrikler, sha256 hash parmak izleri ve yapısal schema doğrulamaları** üzerinden yürütülür.
- Kaynak veritabanlarına kesinlikle `DELETE`, `UPDATE`, `INSERT` veya `DROP` komutları çalıştırılmaz; tüm sorgular salt-okunur (`mode=ro` URI) bağlantılar üzerinden icra edilir.

---

## 2. Foreign Key Bütünlüğü ve Yetim (Orphan) Kayıt Analizi

### 2.1 SQLite ve PostgreSQL Arasındaki Foreign Key Semantik Farkı
- **SQLite Davranışı:** SQLite motorunda foreign key kısıtlamaları varsayılan olarak devre dışıdır (`PRAGMA foreign_keys = OFF`). Uygulama katmanı bağlantı açılışında `PRAGMA foreign_keys = ON` çalıştırmadığı sürece, üst (parent) kaydı silinmiş alt (child) kayıtlar veritabanında sessizce varlığını sürdürebilir.
- **PostgreSQL Davranışı:** PostgreSQL ilişkisel motorunda foreign key kısıtlamaları **her zaman zorunludur ve kapatılamaz**. Üst tablosunda (`profiles`) karşılığı olmayan bir `telefon` değeri içeren alt kayıt (`interaction_logs` veya `clinical_decisions`) aktarılmaya çalışıldığında, PostgreSQL işlemi `ERROR: insert or update on table violates foreign key constraint` ile derhal reddeder.
- **Sonuç:** Yetim kayıtların tespiti ve ele alınması, veri göçünün isteğe bağlı bir optimizasyonu değil; **taşımanın başarıyla tamamlanabilmesi için zorunlu bir ön koşuldur**.

### 2.2 36 + 36 + 240 Yetim Kayıt Bulgusunun Analizi ve Yeniden Doğrulanması

Önceki denetimlerde (`docs/audit/database_audit.md` ve `docs/plan/postgres_migration_plan.md:35`) yerel veritabanında tespit edilen **312 yetim kayıt (36 + 36 + 240)** ilişkisel yapısı itibarıyla incelenmiştir:

| Tablo | İlişki | FK Kolonu | Hedef (Parent) | Yetim Kayıt Sayısı | Kök Neden / Açıklama |
|---|---|---|---|:---:|---|
| `interaction_logs` | FK -> `profiles` | `telefon` | `profiles.telefon` | **36** | Geçmişte `DELETE /api/account` veya manuel geliştirme testi sırasında silinen tek bir test profiline ait etkileşim kayıtları. |
| `clinical_decisions` | FK -> `profiles` | `telefon` | `profiles.telefon` | **36** | Aynı silinmiş test profiline ait klinik karar kayıtları. |
| `decision_events` | FK -> `clinical_decisions` | `decision_id` | `clinical_decisions.decision_id` | **240** | Yukarıdaki 36 yetim klinik karar kaydına bağlı olay/adım denetim izi (audit trail) kayıtları. |
| **TOPLAM İHLAL** | - | - | - | **312** | **Tüm ihlaller geçmişte silinmiş tek bir test hesabından kaynaklanmaktadır.** |

#### Doğrulama Bulguları:
1. **Yerel Veritabanı (`healmenu.db`):** 
   - `PRAGMA foreign_key_check;` çalıştırıldığında toplam **72 doğrudan FK ihlali** (`interaction_logs`: 36, `clinical_decisions`: 36) listelenir.
   - `decision_events` tablosunda `decision_id` referansları `clinical_decisions` tablosunda fiziksel olarak mevcut olduğu için `decision_events` tablosunun doğrudan FK kontrolü geçer; ancak bu kayıtların bağlı olduğu 36 `clinical_decisions` kaydının `profiles` üst kaydı bulunmadığı için zincirleme olarak **240 adet yetim karar olayı** bulunmaktadır.
2. **Canlı Veritabanı Anlık Görüntüsü (`railway_healmenu_readonly.db`):**
   - `PRAGMA foreign_key_check;` sonucu: **0 ihlal (Temiz)**.
   - Canlı ortamda hesap silme akışı `src/routers/privacy.py` üzerinden çağrıldığında `interaction_logs` ve `clinical_decisions` temizliği düzgün işletildiği için canlı veri kümesinde yetim kayıt bulunmamaktadır.

### 2.3 Diğer Tabloların FK ve İlişkisel Durumu

| Tablo | Kolon | İlişkisel Durum | Yetim Kayıt Sayısı |
|---|---|---|:---:|
| `saved_artifacts` | `telefon` | Mantıksal referans (`profiles.telefon`) | **0** |
| `media_assets` | `telefon` | Mantıksal referans (`profiles.telefon`) | **0** |
| `revoked_refresh_tokens` | `jti_hash` | Bağımsız güvenlik tablosu (FK yok) | **0** |
| `icd11_cache` | `cache_key` | Bağımsız önbellek tablosu (FK yok) | **0** |
| `analytics_events` | `anonymous_user_id` | Anonim telemetri (FK yok) | **0** |
| `llm_usage` | `anon_user_id` | Anonim maliyet/token telemetrisi (FK yok) | **0** |

---

## 3. Salt-Okunur Kanıt Sorguları Kataloğu (Zero-PHI SQL)

Taşıma öncesinde ve sırasında veritabanlarının bütünlüğünü doğrulamak için kullanılacak **salt-okunur SQL kanıt sorguları** aşağıda listelenmiştir. Hiçbir sorgu kişisel veri çekmez (`COUNT`, `EXISTS` ve `NOT IN` aggregate mantığı kullanılır).

### 3.1 Tablo Kayıt Sayıları Ölçüm Sorguları
```sql
-- SQLite & PostgreSQL Ortak: Her tablodaki toplam satır sayısı ölçümü
SELECT 'profiles' AS tablo, COUNT(*) AS toplam_kayit FROM profiles
UNION ALL
SELECT 'interaction_logs', COUNT(*) FROM interaction_logs
UNION ALL
SELECT 'icd11_cache', COUNT(*) FROM icd11_cache
UNION ALL
SELECT 'clinical_decisions', COUNT(*) FROM clinical_decisions
UNION ALL
SELECT 'decision_events', COUNT(*) FROM decision_events
UNION ALL
SELECT 'revoked_refresh_tokens', COUNT(*) FROM revoked_refresh_tokens
UNION ALL
SELECT 'analytics_events', COUNT(*) FROM analytics_events
UNION ALL
SELECT 'llm_usage', COUNT(*) FROM llm_usage
UNION ALL
SELECT 'saved_artifacts', COUNT(*) FROM saved_artifacts
UNION ALL
SELECT 'media_assets', COUNT(*) FROM media_assets;
```

### 3.2 Foreign Key Bütünlük ve Yetim Tespit Sorguları (SQLite)
```sql
-- 1. SQLite yerel FK denetim mekanizması
PRAGMA foreign_key_check;

-- 2. interaction_logs tablosundaki yetim kayıt sayısı
SELECT COUNT(*) AS orphan_interaction_logs_count
FROM interaction_logs
WHERE telefon NOT IN (SELECT telefon FROM profiles);

-- 3. clinical_decisions tablosundaki yetim kayıt sayısı
SELECT COUNT(*) AS orphan_clinical_decisions_count
FROM clinical_decisions
WHERE telefon NOT IN (SELECT telefon FROM profiles);

-- 4. decision_events tablosunda üst kararı bulunmayan doğrudan yetim kayıt sayısı
SELECT COUNT(*) AS orphan_decision_events_direct_count
FROM decision_events
WHERE decision_id NOT IN (SELECT decision_id FROM clinical_decisions);

-- 5. decision_events tablosunda üst kararı yetim olan (zincirleme) kayıt sayısı
SELECT COUNT(*) AS orphan_decision_events_chained_count
FROM decision_events
WHERE decision_id IN (
    SELECT decision_id FROM clinical_decisions
    WHERE telefon NOT IN (SELECT telefon FROM profiles)
);

-- 6. saved_artifacts tablosunda yetim telefon referansı kontrolü
SELECT COUNT(*) AS orphan_saved_artifacts_count
FROM saved_artifacts
WHERE telefon NOT IN (SELECT telefon FROM profiles);

-- 7. media_assets tablosunda yetim telefon referansı kontrolü
SELECT COUNT(*) AS orphan_media_assets_count
FROM media_assets
WHERE telefon NOT IN (SELECT telefon FROM profiles);
```

### 3.3 PostgreSQL Hedef Veritabanı Bütünlük Doğrulama Sorguları
```sql
-- PostgreSQL Hedefinde FK İhlali Olmadığının Matematiksel Kanıtı
SELECT 
    (SELECT COUNT(*) FROM interaction_logs l WHERE NOT EXISTS (SELECT 1 FROM profiles p WHERE p.telefon = l.telefon)) AS orphan_logs,
    (SELECT COUNT(*) FROM clinical_decisions d WHERE NOT EXISTS (SELECT 1 FROM profiles p WHERE p.telefon = d.telefon)) AS orphan_decisions,
    (SELECT COUNT(*) FROM decision_events e WHERE NOT EXISTS (SELECT 1 FROM clinical_decisions d WHERE d.decision_id = e.decision_id)) AS orphan_events,
    (SELECT COUNT(*) FROM saved_artifacts a WHERE NOT EXISTS (SELECT 1 FROM profiles p WHERE p.telefon = a.telefon)) AS orphan_artifacts,
    (SELECT COUNT(*) FROM media_assets m WHERE NOT EXISTS (SELECT 1 FROM profiles p WHERE p.telefon = m.telefon)) AS orphan_media;
-- Beklenen Çıktı: Tüm kolonlar 0 olmalıdır.
```

---

## 4. Deterministik Veri Taşıma Sırası ve Bağımlılık Ağacı

PostgreSQL'de foreign key kısıtlamaları anlık olarak denetlendiği için veri aktarımı kesin bir hiyerarşik sırada (`topological sort`) gerçekleştirilmelidir.

```
[VERİ TAŞIMA HİYERARŞİSİ - DEPENDENCY ORDER]

  KATMAN 1 (Kök & Bağımsız Tablolar)
    ├── 1. profiles               (Kök Tablo: telefon [PK])
    ├── 2. icd11_cache            (Bağımsız Önbellek: cache_key [PK])
    └── 3. revoked_refresh_tokens (Bağımsız Güvenlik: jti_hash [PK])

  KATMAN 2 (1. Derece Bağımlı Tablolar)
    ├── 4. interaction_logs       (FK -> profiles.telefon)
    ├── 5. clinical_decisions     (FK -> profiles.telefon, decision_id [PK])
    ├── 6. saved_artifacts        (telefon -> profiles.telefon)
    └── 7. media_assets           (telefon -> profiles.telefon)

  KATMAN 3 (2. Derece Bağımlı Tablolar)
    └── 8. decision_events        (FK -> clinical_decisions.decision_id)

  KATMAN 4 (Telemetri & Analitik Tabloları)
    ├── 9. analytics_events       (Anonim Telemetri)
    └── 10. llm_usage             (Anonim Maliyet / Token Telemetrisi)
```

### 4.1 Tablo Bazında Veri Tipi Dönüşüm Kuralları

| Tablo | Kolon | SQLite Kaynak Tipi | PostgreSQL Hedef Tipi | Dönüşüm & Normalizasyon Kuralı |
|---|---|---|---|---|
| `profiles` | `kayit_tarihi`, `son_guncelleme` | `TEXT` (ISO/Naive) | `TEXT` / `TIMESTAMPTZ` | Naive formatlar `Europe/Istanbul` (UTC+3) kabul edilerek UTC'ye normalize edilir. Boşlar `NULL` korunur. |
| `profiles` | `profil_data` | `TEXT` (JSON) | `TEXT` | `json.loads()` ile geçerli JSON sözdizimi doğrulanır; bozuk kayıtlar karantinaya alınır. |
| `clinical_decisions` | `risk_score`, `confidence_score` | `REAL` (Float) | `DOUBLE PRECISION` | `float(val)` olarak Python üzerinden cast edilir; `None` değerler korunur. |
| `decision_events` | `id` | `INTEGER AUTOINCREMENT` | `BIGINT IDENTITY` | `OVERRIDING SYSTEM VALUE` ile orijinal ID değerleri korunarak taşınır; aktarım sonrası identity sequence `MAX(id)` değerine senkronize edilir (`setval`). |
| `analytics_events` | `id` | `INTEGER AUTOINCREMENT` | `BIGINT IDENTITY` | Sequence senkronizasyonu ile aktarılır. |
| `llm_usage` | `estimated_cost` | `REAL` | `DOUBLE PRECISION` | Mikro-dolar hassasiyetli float değeri birebir aktarılır. |
| `media_assets` | `data` | `BLOB` (Binary) | `BYTEA` | Binary stream (`bytes`) olarak chunk'lar halinde okunup `psycopg.Binary` ile aktarılır. SHA-256 hash doğrulaması yapılır. |

---

## 5. Doğrulama Geçitleri (Parity Verification Gates)

Veri taşıma işlemi her tablo için otomatik olarak şu 4 aşamalı geçitten geçmelidir:

1. **Gate 1 — Satır Sayısı Eşitliği (Row Count Parity):**
   $$\text{COUNT}(\text{PostgreSQL Tablosu}) == \text{COUNT}(\text{SQLite Tablosu}) - \text{Ayıklanan Yetim Sayısı}$$
2. **Gate 2 — İlişkisel Bütünlük (Foreign Key Invariant):**
   $$\text{PostgreSQL'de Ölçülen FK İhlali} == 0$$
3. **Gate 3 — Zaman Damgası ve Veri Bozulma Kontrolü (Timestamp Invariant):**
   - Kaynakta `NULL` olan değerler hedefte kesinlikle `NULL` kalmalıdır (sentetik `CURRENT_TIMESTAMP` atanması yasaktır).
   - Ayrıştırılabilen tüm tarihler UTC ISO-8601 standardına kavuşturulmalıdır.
4. **Gate 4 — Medya / BLOB Veri Bütünlüğü (Binary Hash Invariant):**
   - Her `media_assets` kaydı için `SHA256(data_sqlite) == SHA256(data_postgres)` doğrulanmalıdır.

---

## 6. Geri Dönüş ve Rollback Planı (Disaster Recovery Runbook)

Veri taşıma provasında veya canlı geçiş penceresinde beklenmedik bir hata oluşması durumunda uygulanacak acil durum prosedürü:

```
[MIGRATION ROLLBACK FLOW]
  
  Hata Tespiti (Gate Başarısızlığı / FK Kısıt Hatası)
       │
       ▼
  1. ADIM: PostgreSQL Transaction ROLLBACK
       │ (Taşıma betiği transaction içinde çalışır; hata anında otomatik geri alınır)
       ▼
  2. ADIM: Staging / Test Veritabanı Temizliği
       │ (curemenu_test_clean veya staging public şeması sıfırlanır: DROP/CREATE SCHEMA)
       ▼
  3. ADIM: SQLite Ana Kaynak Olarak Korunur
       │ (Kaynak SQLite dosyaları taşımada sadece 'ro' okunduğu için sıfır veri kaybı riski)
       ▼
  4. ADIM: Uygulama Yapılandırması SQLite Modunda Kalır
       │ (CUREMENU_DATABASE_URL kaldırılır/devre dışı bırakılır)
       ▼
  5. ADIM: Hata Analizi ve Log İncelemesi
       │ (Kişisel veri içermeyen hata raporu üretilir, migration durdurulur)
```

### RTO ve RPO Hedefleri:
- **RPO (Recovery Point Objective):** **0 saniye** (Kaynak SQLite veritabanı taşımada salt-okunur modda olduğu için hiçbir veri kaybı riski yoktur).
- **RTO (Recovery Time Objective):** **< 30 saniye** (Ortam değişkeni `CUREMENU_DATABASE_URL`'in geri çekilmesi veya SQLite bağlantısına dönülmesi).

---

## 7. B3 Sonunda Uygulanacak Temizlik İçin Onay Bekleyen Kararlar

Taşıma betiği (Faz B4) yazılmadan ve icra edilmeden önce teknik yöneticinin / ürün sahibinin onayına sunulan kritik mimari kararlar:

### Karar 1: Yerel Veritabanındaki 312 Yetim Kaydın Tasfiye Yöntemi
- **Seçenek A (Tavsiye Edilen — Temiz Silme):**
  - Üst kaydı bulunmayan 36 `interaction_logs`, 36 `clinical_decisions` ve 240 `decision_events` kaydı PostgreSQL'e **aktarılmaz (filtrelenir)**.
  - *Gerekçe:* Bu kayıtlar silinmiş eski bir geliştirme/test kullanıcısına aittir; aktif bir kullanıcıyla ilişkisi yoktur ve canlı sistemde bulunmamaktadır.
- **Seçenek B (Karantina / Arşiv Tablosu):**
  - Yetim kayıtlar ana tablolara aktarılmaz; PostgreSQL üzerinde `orphan_quarantine_logs` ve `orphan_quarantine_decisions` isimli geçici tablolara arşivlenir.
- **Seçenek C (Sentetik Kök Profil Oluşturma):**
  - PostgreSQL'de `DELETED_USER_PLACEHOLDER` isimli sentetik bir `profiles` kaydı oluşturulur ve yetim kayıtlar bu profile bağlanır.
  - *Risk:* Klinik ve hukuki denetim izinde silinmiş hesap verisinin sahte bir kullanıcıya bağlanması tavsiye edilmez.

### Karar 2: Canlı Ortamdaki `media_assets` BLOB Verilerinin Depolama Stratejisi
- **Seçenek A (Doğrudan PostgreSQL BYTEA — Faz B4 İçin):**
  - Mevcut görsel BLOB verileri PostgreSQL `media_assets.data` tablosuna `BYTEA` olarak taşınır.
- **Seçenek B (Nesne Depolamaya Ayrıştırma — İleriki Faz):**
  - Görseller AWS S3 / Cloudflare R2 / MinIO üzerine yüklenir; veritabanında yalnızca `storage_url` ve `metadata` tutulur.

### Karar 3: Zaman Damgalarında (Timestamp) Naive Format Normalizasyonu
- Yerel saat dilimi belirtilmemiş (naive) `kayit_tarihi` veya `tarih` sütunları için sunucu yerel saatinin (`Europe/Istanbul` / UTC+3) standart kabul edilerek UTC `TIMESTAMPTZ` formatına çevrilmesi onaylanacaktır.

---

## 8. Değişiklik ve Dosya Durumu Özeti

Bu analiz sürecinde:
- Hiçbir kaynak kod, test dosyası, migration dosyası veya SQLite / PostgreSQL veritabanı içeriği değiştirilmemiştir.
- Yalnızca salt-okunur plan ve karar belgesi olan `docs/plan/postgres_data_migration_b3_plan.md` oluşturulmuştur.
- Proje durumu: **Faz B1 & B2 Tamamlandı -> Faz B3 Planlandı -> Onay Sonrası Faz B4 (Taşıma Betiği & İcra Provası) Hazır.**
