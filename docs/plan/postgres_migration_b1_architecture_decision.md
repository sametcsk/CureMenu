# CureMenu — B1: Migration Uyumluluğu Nihai Mimari Karar Belgesi

**Belge Konumu:** `docs/plan/postgres_migration_b1_architecture_decision.md`  
**Tarih:** 2026-09-08  
**Durum:** Onaylandı & Yürürlüğe Alındı  

---

## 1. Proje Durumu ve 0001 / 0002 Revizyonlarının Değiştirilme Kararı

CureMenu henüz canlıya (Production) çıkmamış, aktif geliştirme ve staging doğrulama aşamasında olan bir projedir. Canlıda dış kullanıcılara ait kalıcı bir veritabanı kilitlenmesi bulunmamaktadır.

### Mimari Karar:
Mevcut `20260706_0001` ve `20260715_0002` baseline dosyalarının **dialect-agnostic hale getirilmesine (düzenlenmesine) ONAY VERİLMİŞTİR**.

Bu kararın getirdiği kesin bağlayıcı kurallar:
1. **Staging Sıfırlama Garantisi:** Mevcut staging veritabanlarındaki tablolar sıfırlanacak (`clean slate`); eski bozuk çalıştırmalardan kalan sahte `alembic_version` damgaları **güvenilir kabul edilmeyecektir**.
2. **Commit Sonrası Katı İmmutability:** Bu baseline düzeltmesi tamamlanıp commit edildikten sonra, `0001` ve `0002` dosyaları **kesin olarak dondurulacak (immutable)** ve sonraki tüm şema değişiklikleri yalnızca yeni revizyon dosyaları (`0003`, `0004`...) üzerinden yapılacaktır.

---

## 2. Fazlara Ayrılmış Tablo ve İndeks Envanteri

| Faz | Kapsamdaki Tablolar | Kapsamdaki İndeksler | Toplam Tablo | Toplam İndeks |
|---|---|---|:---:|:---:|
| **Faz B1** (Mevcut Zincir) | `profiles`, `interaction_logs`, `icd11_cache`, `clinical_decisions`, `decision_events`, `revoked_refresh_tokens` | `idx_revoked_refresh_tokens_expires_at` | **6 Tablo** | **1 İndeks** |
| **Faz B2** (Parite Revizyonu) | (B1'deki 6 tablo) + `analytics_events`, `llm_usage`, `saved_artifacts`, `media_assets` | (B1'deki 1 indeks) + `idx_analytics_events_user_time`, `idx_analytics_events_name_time`, `idx_llm_usage_feature_ts`, `idx_llm_usage_user_ts` | **10 Tablo** | **5 İndeks** (+2 UNIQUE Kısıtı) |

---

## 3. Zaman Damgası (Timestamp) Dönüşüm ve Standardizasyon Politikası

SQLite üzerinde `TEXT` olarak saklanan zaman damgalarının PostgreSQL'de `TIMESTAMPTZ` tipine dönüştürülmesinde aşağıdaki deterministik kurallar uygulanacaktır:

| Durum | SQLite Giriş Durumu | Uygulanacak Kural | PostgreSQL Hedef Davranışı |
|---|---|---|---|
| **Zaman Dilimli (Timezone-Aware)** | `2026-09-08T12:15:12+03:00` veya `2026-09-08T09:15:12Z` | Zaman dilimi ofseti okunur, doğrudan UTC'ye normalize edilir. | `2026-09-08 09:15:12+00` |
| **Zaman Dilimsiz (Naive Yerel Saat)** | `2026-09-08 12:15:12` | Sunucu yerel saati (`Europe/Istanbul` / UTC+3) kabul edilerek UTC'ye çevrilir. | `2026-09-08 09:15:12+00` |
| **Boş Değerler** | `""` veya `NULL` | Veri zamanı uydurulmaz; değer **`NULL`** olarak korunur. | `NULL` |
| **Bozuk / Ayrıştırılamayan Değerler** | Geçersiz tarih dizgeleri | Sentetik zaman atanmaz; migration öncesi hata/karantina raporuna kaydedilir ve incelemeye alınır. | Karantina / Hata Raporu |

---

## 4. Tip Dönüşümleri Aşamalandırması

- **`REAL` → `DOUBLE PRECISION`:** `clinical_decisions.risk_score`, `confidence_score` (B1'de DDL seviyesinde, B4'te veri aktarım seviyesinde).
- **`BLOB` → `BYTEA`:** `media_assets.data` (B2'de DDL seviyesinde, B4'te binary stream aktarımı seviyesinde).
- **`TEXT (JSON)` → `JSONB`:** `profil_data`, `metadata` alanları (B1 & B2'de DDL seviyesinde, B4'te `json.loads()` doğrulamasıyla).

---

## 5. `alembic_version` Damgası Düzeltme Prosedürü (Yalnızca Boş Staging İçin)

> **GÜVENLİK KURALI:** `DROP SCHEMA ... CASCADE` komutu **kesinlikle üretim veya kullanıcı verisi barındıran ortamlarda kullanılmaz**. Yalnızca test/geliştirme amaçlı izole ve boş staging veritabanında çalıştırılır.

```sql
-- SADECE VE SADECE İZOLE BOŞ STAGING VERİTABANINDA ÇALIŞTIRILIR
DROP SCHEMA public CASCADE;
CREATE SCHEMA public;
GRANT ALL ON SCHEMA public TO postgres;
```

---

## 6. Downgrade Bağımlılık Hiyerarşisi

### Revizyon `20260715_0002` Downgrade Sırası:
1. `op.drop_index('idx_revoked_refresh_tokens_expires_at', table_name='revoked_refresh_tokens')`
2. `op.drop_table('revoked_refresh_tokens')`

### Revizyon `20260706_0001` Downgrade Sırası:
1. `op.drop_table('decision_events')` (FK -> `clinical_decisions`)
2. `op.drop_table('clinical_decisions')` (FK -> `profiles`)
3. `op.drop_table('interaction_logs')` (FK -> `profiles`)
4. `op.drop_table('icd11_cache')` (Bağımsız)
5. `op.drop_table('profiles')` (Kök Tablo)

---

## 7. Karar ve Değişiklik Özeti

1. **İmmutability:** Geliştirme aşamasındaki projemiz için `0001` ve `0002` dialect-aware hale getirilecek, bu adımdan sonra migration geçmişi kesinlikle dondurulacaktır.
2. **Faz Ayrımı:** B1'de 6 tablo + 1 indeks kurulacak; B2'de 10 tablo + 5 indeks tamamlanacaktır.
3. **Zaman Damgaları:** Sentetik tarih üretilmeyecek (`CURRENT_TIMESTAMP` atanmayacak), boşlar `NULL` kalacak, bozuklar karantinaya alınacaktır.
4. **Veri Güvenliği:** Yalnızca boş staging ve geçici test veritabanları üzerinde doğrulama yapılacaktır.
