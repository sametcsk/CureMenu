# CureMenu — SQL & Database Architecture Audit

**Dosya:** `docs/audit/database_audit.md`  
**Kapsam:** Veritabanı şeması, ORM modelleri, index'ler, foreign key'ler, transaction'lar, migration drift'i, veri sınıflandırması ve PostgreSQL geçiş hazırlığı.

---

## 1. Veritabanı Şeması ve Tablo Envanteri

Mevcut veritabanı yapısı SQLite üzerinde **10 tablodan** oluşmaktadır. Bu 10 tablo iki farklı kaynaktan gelir ve ayrım §2.1'deki migration drift bulgusunun temelidir:

| Kaynak | Adet | Tablolar |
|---|:--:|---|
| **Alembic zinciri** (`20260706_0001` → `20260715_0002`) | 6 | `profiles`, `interaction_logs`, `icd11_cache`, `clinical_decisions`, `decision_events`, `revoked_refresh_tokens` |
| **Yalnızca `src/database.py:_ensure_db()`** (Alembic dışı — drift) | 4 | `analytics_events`, `llm_usage`, `saved_artifacts`, `media_assets` |

```
[VERİTABANI ŞEMASI - HEALMENU.DB]   (10 tablo: 6 Alembic + 4 _ensure_db)
  ├── profiles (telefon [PK], kullanici_adi, sifre_hash, profil_data [JSON], kayit_tarihi, son_guncelleme)
  ├── interaction_logs (id [PK], telefon [FK], kullanici_adi, sayfa, istek, cevap, metadata [JSON], tarih)
  ├── icd11_cache (cache_key [PK], sonuc)
  ├── clinical_decisions (decision_id [PK], telefon [FK], kimin_icin, istek, final_answer, final_action, risk_score, confidence_score, confidence_data [JSON], component_versions [JSON], citations [JSON], created_at, completed_at)
  ├── decision_events (id [PK], decision_id [FK], sequence_no, event_type, component, status, metadata [JSON], created_at)
  ├── revoked_refresh_tokens (jti_hash [PK], expires_at [INDEX], revoked_at)
  ├── analytics_events (id [PK], anonymous_user_id [INDEX], session_id, event_name [INDEX], screen, feature, event_time, active_duration_ms, app_version, research_cohort, metadata_json [JSON])
  ├── llm_usage (id [PK], ts [INDEX], request_id, conversation_id, anon_user_id [INDEX], feature [INDEX], provider, model, graph_used, node, input_tokens, output_tokens, total_tokens, cached_tokens, image_input, image_count, call_count, latency_ms, success, retry_count, estimated_cost, currency)
  ├── saved_artifacts (id [PK], telefon, target_key, artifact_type, ref_id, data_json [JSON], updated_at, UNIQUE(telefon, target_key, artifact_type))
  └── media_assets (id [PK], telefon, target_key, media_type, content_type, data [BLOB], byte_size, created_at, UNIQUE(telefon, target_key, media_type))
```

---

## 2. Kritik SQL ve Veritabanı Bulguları

### 2.1 P1: Alembic Migration Drift
- **Sorun:** `alembic/versions/` dizininde sadece iki migration bulunmaktadır:
  1. `20260706_0001_manual_sqlite_baseline.py`
  2. `20260715_0002_refresh_token_revocation.py`
- **Kanıt:** `analytics_events`, `llm_usage`, `saved_artifacts` ve `media_assets` tabloları Alembic yerine `src/database.py:_ensure_db()` içindeki ham SQL ile oluşturulmaktadır.
- **Risk:** Yeni bir staging/production ortamında `alembic upgrade head` çalıştırıldığında bu 4 tablo oluşmaz; uygulama runtime'da `no such table` hatası verir.
- **Öneri:** Alembic migration zinciri güncellenmeli ve tüm tablolar tek bir migration zincirine bağlanmalıdır.

### 2.2 P1: Denormalize JSON Profil Verisi (`profiles.profil_data`)
- **Sorun:** Hastalıklar, alerjiler, ilaçlar, boy, kilo ve tüm aile üyeleri `profil_data` isimli tek bir `TEXT` sütununda JSON olarak tutulmaktadır (`src/database.py:91` [kolon tanımı], `:353` [serileştirme]).
- **Riskler:**
  1. Belirli bir hastalığı (ör. "Diyabet") veya ilacı (ör. "Warfarin") kullanan kullanıcıları filtrelemek için tüm tablo taranmalı ve Python'da JSON parse edilmelidir (Full Table Scan & Yüksek CPU).
  2. Aile üyesi düzeyinde foreign key bütünlüğü ve veri tabanı kısıtı (constraint) uygulanamaz.
  3. Eşzamanlı profili güncelleme isteklerinde yarış durumu (race condition) ve veri ezilme riski vardır.
- **Öneri:** PostgreSQL'e geçişte ilişkisel normalize şemaya dönüştürülmelidir (`users`, `profiles`, `family_members`, `user_allergies`, `user_diseases`, `user_medications`).

### 2.3 P2: SQLite Tek Sunucu Sınırı (Single Instance Lock)
- **Sorun:** SQLite dosya kilit mekanizması nedeniyle birden fazla backend pod/worker'ı eşzamanlı yazma yaptığında `database is locked` hatası oluşur.
- **Mevcut Önlem:** `PRAGMA journal_mode=WAL` ve `CUREMENU_DB_TIMEOUT=30` devrededir; ayrıca `src/config.py:195` çoklu instance başlatılmasını engellemektedir.
- **Öneri:** Canlı production dağıtımı için PostgreSQL bağlantı katmanına (`psycopg3` / `asyncpg` + `SQLAlchemy 2.0`) geçilmelidir.

---

## 3. Sağlık Verisi Sınıflandırması ve Gizlilik Matrisi

| Veri Alanı | Hassasiyet | Saklama Yeri | Şifreleme / Koruma | Erişim Rolü | Retention Süresi | Log Sınırı |
|---|---|---|---|---|---|---|
| **Telefon Numarası** | Kişisel Veri (PII) | `profiles.telefon` | PBKDF2 hash ile eşleşir, DB'de plain | Kullanıcı (Kendi verisi), Admin | Hesap silinene kadar | Asla raw loglanamaz |
| **Şifre** | Kritik Güvenlik | `profiles.sifre_hash` | PBKDF2-HMAC-SHA256 (600k iterasyon) | Yalnızca Auth servisi | Hesap silinene kadar | Asla loglanamaz |
| **Sağlık Profili (Alerji, Hastalık, İlaç)** | Özel Nitelikli Sağlık Verisi | `profiles.profil_data` | DB seviyesinde izolasyon | Kullanıcı, Yetkili Diyetisyen | Hesap silinene kadar | Telemetriye sızamaz |
| **Tahlil Değerleri (Biomarkers)** | Özel Nitelikli Sağlık Verisi | `interaction_logs.metadata` | Redacted JSON | Kullanıcı, Yetkili Diyetisyen | 365 gün (yapılandırılabilir)| Telemetriye sızamaz |
| **Chat Soru-Cevap Geçmişi** | Sağlık & Kullanıcı İsteği | `interaction_logs` | Redacted JSON | Kullanıcı | 365 gün | Raw prompt maskelenir |
| **Klinik Kararlar & Olaylar** | Denetim İzi (Audit Trail) | `clinical_decisions`, `decision_events` | İmmutable Append-Only | Diyetisyen, Klinik Denetçi | 3-5 yıl (Regülasyon) | PII içermez |
| **AI Kullanım Telemetrisi** | Operasyonel / Maliyet | `llm_usage` | HMAC-SHA256 Anonim Hash | Admin, Mühendislik | 90 gün | **Sıfır PHI Garantisi** |
| **Ürün Analitik Olayları** | Davranışsal Analitik | `analytics_events` | Anonim User ID & Session ID | Admin, Ürün Ekibi | 90 gün | Sağlık metni yasak |
| **Yüklenen Menü/Buzdolabı Görselleri** | Multimodal Medya | `media_assets` | BLOB Storage (DB) | Kullanıcı | 30 gün (Önbellek) | Base64 loglanamaz |
