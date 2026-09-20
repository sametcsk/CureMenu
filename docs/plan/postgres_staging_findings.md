# CureMenu — PostgreSQL Staging Durum Analizi ve Düzeltme Planı

**Belge Konumu:** `docs/plan/postgres_staging_findings.md`  
**Tarih:** 2026-09-08  
**Kapsam:** PostgreSQL 16 Staging ortamı doğrulaması, mevcut SQLite & PostgreSQL şema/veri drift bulguları ve B1-B5 düzeltme yol haritası.  
**Durum:** Taslak · Salt-Okunur İnceleme · Kod / Migration / Veritabanı Değişikliği İçermez.

---

## 1. Ortam ve Veritabanı Durumu Doğrulaması

### 1.1 PostgreSQL 16 Staging Cluster
- **Cluster Konumu:** `C:\Users\samet\pg_curemenu_staging\data` (Mevcut dizin doğrulandı; sıfırdan kurulum veya `initdb` yapılmadı).
- **Motor Sürümü:** PostgreSQL 16.15 (Visual C++ 64-bit).
- **Süreç & Port:** `127.0.0.1:5433` üzerinde dinlemede (PID `28000`).
- **Cluster Sağlık & Log İncelemesi:** `C:\Users\samet\pg_curemenu_staging\server.log` incelenmiş, son kapanmanın temiz bir shutdown olduğu (12:24:56) ve veri bozulması bulunmadığı doğrulanmıştır.

### 1.2 `curemenu_staging` Veritabanı & `alembic_version` Durumu
- **Hedef Veritabanı:** `curemenu_staging`
- **Alembic Versiyon Tablosu Gerçek Durumu:**
  - `alembic_version` tablosu mevcuttur.
  - Kayıtlı `version_num`: `20260715_0002` (Alembic migration zincir başı / head revizyonu).
  - SQLite canlı veritabanı (`curemenu.db`) ve PostgreSQL staging veritabanı (`curemenu_staging`) her ikisi de `20260715_0002` olarak damgalanmıştır.
- **`alembic/env.py` Yapılandırması:**
  - `CUREMENU_DATABASE_URL` ortam değişkeni desteği `alembic/env.py:27-38` içinde mevcuttur; değişken tanımlı olduğunda PostgreSQL URL'ine yönlenir, aksi takdirde `CUREMENU_DB_PATH` SQLite yoluna geri düşer.

---

## 2. Doğrulanan Bulgular ve Dosya:Satır Kanıtları

### Bulgu 1: PostgreSQL Migration Başarısızlığı & SQLite Sözdizimi Uyuşmazlığı
- **Dosya & Satır:** `alembic/versions/20260706_0001_manual_sqlite_baseline.py:22`
  - `rows = connection.exec_driver_sql(f"PRAGMA table_info({table_name})").fetchall()`
  - **Sorun:** `PRAGMA table_info` SQLite'a özgüdür. PostgreSQL üzerinde çalıştırıldığında `ERROR: syntax error at or near "PRAGMA"` hatası üretir (`server.log:12:16:34`).
- **Dosya & Satır:** `alembic/versions/20260706_0001_manual_sqlite_baseline.py:49` ve `alembic/versions/20260706_0001_manual_sqlite_baseline.py:96`
  - `id INTEGER PRIMARY KEY AUTOINCREMENT`
  - **Sorun:** `AUTOINCREMENT` sözdizimi PostgreSQL'de geçersizdir; `ERROR: syntax error at or near "AUTOINCREMENT"` hatası verir (`server.log:12:17:39`). PostgreSQL'de `IDENTITY` veya `BIGSERIAL` gereklidir.

### Bulgu 2: Alembic ile `_ensure_db()` Arasındaki Şema Drift'i
- **Dosya & Satır:** `src/database.py:172-198` (`analytics_events` tablosu ve 2 indeks), `src/database.py:202-234` (`llm_usage` tablosu ve 2 indeks), `src/database.py:240-250` (`saved_artifacts` tablosu), `src/database.py:255-266` (`media_assets` tablosu).
- **Dosya & Satır:** `alembic/versions/20260706_0001_manual_sqlite_baseline.py` ve `alembic/versions/20260715_0002_refresh_token_revocation.py`
  - **Tablo Envanteri:**
    - Alembic zincirinde tanımlı: **6 tablo** (`profiles`, `interaction_logs`, `icd11_cache`, `clinical_decisions`, `decision_events`, `revoked_refresh_tokens`).
    - `_ensure_db()` içinde tanımlı: **10 tablo** (yukarıdaki 6 tablo + 4 drift tablosu).
  - **Fark:** 4 tablo (`analytics_events`, `llm_usage`, `saved_artifacts`, `media_assets`) ve 4 indeks Alembic zincirinde bulunmamaktadır.
  - **Risk:** Boş bir PostgreSQL veritabanında `alembic upgrade head` çalıştırıldığında bu 4 tablo oluşmaz; uygulama çalışma zamanında `relation does not exist` hatası verir.

### Bulgu 3: 36 + 36 + 240 Yetim Kayıt (Foreign Key İhlalleri)
- **Dosya & Satır:** `docs/plan/postgres_migration_plan.md:35`, `docs/plan/postgres_migration_plan.md:52` ve `src/database.py:87-160`
- **Kaynak ve Tablo Bazında İhlal Dökümü:**
  - `interaction_logs` tablosu: `profiles` tablosunda karşılığı olmayan **36 kayıt**.
  - `clinical_decisions` tablosu: `profiles` tablosunda karşılığı olmayan **36 kayıt**.
  - `decision_events` tablosu: Üst kaydı silinmiş `clinical_decisions` kayıtlarına bağlı **240 kayıt**.
  - **Toplam İhlal Sayısı:** **312 kayıt** (36 + 36 + 240). Tüm kayıtlar geçmişte silinmiş tek bir kullanıcı hesabından kalmıştır.
- **PostgreSQL Etkisi:** SQLite'ta `PRAGMA foreign_keys = OFF` olduğu için bu kayıtlar SQLite'ta barınabilmektedir. Ancak PostgreSQL'de FK kısıtlamaları varsayılan olarak zorunludur; temizlik yapılmadan veri taşınırsa aktarım `ERROR: insert or update on table "clinical_decisions" violates foreign key constraint` ile kesilir (`server.log:12:19:02`).

### Bulgu 4: Boş `downgrade()` Gövdeleri (Rollback Güvencesi Yokluğu)
- **Dosya & Satır:** `alembic/versions/20260706_0001_manual_sqlite_baseline.py:110-112`
  ```python
  def downgrade() -> None:
      # Baseline downgrade is intentionally non-destructive for existing SQLite data.
      pass
  ```
- **Dosya & Satır:** `alembic/versions/20260715_0002_refresh_token_revocation.py:37-39`
  ```python
  def downgrade() -> None:
      # Security records are intentionally retained; no destructive downgrade.
      pass
  ```
- **Değerlendirme:** Her iki migration dosyasında da `downgrade()` fonksiyonu **no-op, rollback sağlamıyor**. Geri alma senaryolarında şema temizlenememektedir.

### Bulgu 5: Veri Tipi Uyumsuzlukları (Timestamp, BLOB, REAL, JSON)
- **Timestamp:** `profiles.kayit_tarihi` (`src/database.py:92`), `interaction_logs.tarih` (`:112`), `clinical_decisions.created_at` (`:142`), `decision_events.created_at` (`:157`), `analytics_events.event_time` (`:179`), `llm_usage.ts` (`:204`), `saved_artifacts.updated_at` (`:247`), `media_assets.created_at` (`:263`) sütunları SQLite'ta serbest `TEXT` formatındadır. PostgreSQL'de zaman dilimi (timezone) kaymasını önlemek için `TIMESTAMPTZ` gereklidir.
- **BLOB:** `media_assets.data` (`src/database.py:261`) sütunu SQLite'ta `BLOB`, PostgreSQL'de `BYTEA` tipidir.
- **REAL:** `clinical_decisions.risk_score`, `confidence_score` (`src/database.py:137-138`) ve `llm_usage.estimated_cost` (`src/database.py:223`) SQLite'ta `REAL`, PostgreSQL'de `DOUBLE PRECISION` olmalıdır.

---

## 3. Düzeltme Eylem Planı (B1 - B5)

### Bölüm B1: Migration Uyumluluğu (Dialect-Agnostic Alembic)
1. **Dialect Tespiti ve Kolon Denetimi:**
   - `alembic/versions/20260706_0001_manual_sqlite_baseline.py` içindeki `_column_exists()` fonksiyonu `PRAGMA table_info` yerine SQLAlchemy Inspector (`sa.inspect(op.get_bind()).get_columns(table_name)`) ile yeniden düzenlenecek.
2. **Dialect-Aware Primary Key Tanımları:**
   - `AUTOINCREMENT` anahtar kelimesi kaldırılarak, SQLite için `INTEGER PRIMARY KEY AUTOINCREMENT`, PostgreSQL için `sa.BigInteger, sa.Identity(always=True)` veya `BIGSERIAL` üreten dialect-uyumlu DDL kurgulanacak.
3. **Rollback Fonksiyonlarının Yapılandırılması:**
   - `downgrade()` gövdeleri **no-op, rollback sağlamıyor** durumundan çıkarılacak; kontrollü `op.drop_table` ve `op.drop_index` ifadeleri eklenecektir.

### Bölüm B2: Canonical Şema ve Alembic Drift Kapatma
1. **Parite Migration Revizyonu (`20260908_0003_parity_schema.py`):**
   - `_ensure_db()` içindeki 4 eksik tablo ve 4 indeks Alembic zincirine dahil edilecek:
     - `analytics_events` + 2 indeks (`idx_analytics_events_user_time`, `idx_analytics_events_name_time`)
     - `llm_usage` + 2 indeks (`idx_llm_usage_feature_ts`, `idx_llm_usage_user_ts`)
     - `saved_artifacts` + `UNIQUE (telefon, target_key, artifact_type)`
     - `media_assets` (`BYTEA` veri sütunu) + `UNIQUE (telefon, target_key, media_type)`
2. **Şema Yönetiminin Tek Kaynağa İndirgenmesi:**
   - Üretim ve staging ortamlarında şema yetkisi yalnızca Alembic'e devredilecek; `_ensure_db()` yalnızca izole test yardımcı katmanı olarak sınırlandırılacaktır.

### Bölüm B3: Yetim Kayıtların Güvenli Temizliği
1. **Temizlik Prensibi & PII İzolasyonu:**
   - Hiçbir kullanıcı metni, telefon numarası veya e-posta açığa çıkarılmayacak; silme işlemleri yalnızca ilişkisel ID bazında filtrelenecektir.
2. **Taslak Temizlik SQL'leri (UYGULANMAZ - YALNIZCA TASLAK):**
   ```sql
   -- DRAFT ONLY: Yetim decision_events kayıtlarını temizleme (240 kayıt)
   DELETE FROM decision_events 
   WHERE decision_id NOT IN (
       SELECT decision_id FROM clinical_decisions 
       WHERE telefon IN (SELECT telefon FROM profiles)
   );

   -- DRAFT ONLY: Yetim clinical_decisions kayıtlarını temizleme (36 kayıt)
   DELETE FROM clinical_decisions 
   WHERE telefon NOT IN (SELECT telefon FROM profiles);

   -- DRAFT ONLY: Yetim interaction_logs kayıtlarını temizleme (36 kayıt)
   DELETE FROM interaction_logs 
   WHERE telefon NOT IN (SELECT telefon FROM profiles);
   ```

### Bölüm B4: SQLite → PostgreSQL Veri Taşıma Provası
1. **Deterministik Taşıma Sırası (Foreign Key Hiyerarşisi):**
   - 1. `profiles`
   - 2. `icd11_cache`, `revoked_refresh_tokens`
   - 3. `interaction_logs`, `saved_artifacts`, `media_assets`
   - 4. `clinical_decisions`
   - 5. `decision_events`
   - 6. `analytics_events`, `llm_usage`
2. **Tip Dönüşüm Kuralları:**
   - ISO `TEXT` tarih formatları -> UTC `TIMESTAMPTZ`
   - `BLOB` veri -> PostgreSQL `BYTEA`
   - `REAL` skorlar -> `DOUBLE PRECISION`
3. **Parite Doğrulama Geçidi (Gate):**
   - SQLite `COUNT(*)` == PostgreSQL `COUNT(*)`.
   - `PRAGMA foreign_key_check` (SQLite) ve `SELECT count(*) FROM ... WHERE fk NOT IN ...` (PostgreSQL) = 0.

### Bölüm B5: Backup/Restore ve Geri Dönüş Güvencesi
1. **SQLite Anlık Yedek:**
   - Taşıma öncesinde `sqlite3` Backup API ile `tmp/pgstage/` dizinine snapshot alınacak, SHA-256 bütünlüğü hesaplanacak.
2. **PostgreSQL Rollback Noktası:**
   - Staging ortamı için `pg_dump` yedeği hazır tutulacak.
3. **Geri Dönüş Protokolü:**
   - Herhangi bir doğrulama hatası durumunda SQLite ana kaynak olarak korunacak; kesinti ve veri kaybı riski sıfırlanacaktır.

---

## 4. Değişen Dosyalar ve Git Durumu

Bu işlem sırasında yalnızca dokümantasyon plan dosyası oluşturulmuş; hiçbir kod, migration, veritabanı veya bağımlılık dosyası değiştirilmemiştir.

- **Oluşturulan Belge:** `docs/plan/postgres_staging_findings.md`
- **Mevcut Çalışma Ağacı Değişiklikleri (Önceki oturumlardan devralınan, dokunulmayan dosyalar):**
  - `alembic/env.py`
  - `docs/RAILWAY_DEPLOYMENT_CHECKLIST.md`
  - `scripts/cost_report.py`
  - `src/routers/tools.py`
  - `tests/test_llm_telemetry.py`
