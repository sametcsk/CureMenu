# CureMenu — PostgreSQL Migration Plan (Geçiş 1)

**Durum:** Taslak · Uygulanmadı · Kod / migration / veri taşıma içermez
**Kapsam:** **Yalnızca** SQLite → PostgreSQL şema ve veri geçişi.
**Kapsam dışı:** Tenant/diyetisyen/rol modeli → [multi_tenant_dietitian_plan.md](multi_tenant_dietitian_plan.md). Bu iki geçiş **aynı sürümde birleştirilmemelidir**; birleştirilirse bir üretim hatasının hangi geçişten geldiği ayırt edilemez ve geri dönüş imkânsızlaşır.

---

## 1. Mevcut Durum

### 1.1 Veri katmanı

| Boyut | Değer |
|---|---|
| Motor | SQLite 3, WAL modu, `check_same_thread=False` |
| Erişim | **Ham `sqlite3`** — uygulama yolunda ORM yok |
| Bağlantı fabrikası | `src/database.py:23-31` `_connect()` |
| Dependency | `src/database.py:52-61` `get_db()` — senkron generator |
| Fonksiyon sayısı | 41, tamamı elle yazılmış SQL |
| `sqlite3.Connection` tip imzası | **89** (13 `src/` dosyası) |
| `_ensure_db()` çağrısı | 37 |
| Ham `sqlite3.connect` | 4 |

`sqlite3` modülünü doğrudan import eden katmanlar: `src/auth.py`, `src/database.py`, `src/profile_context.py`, `src/readiness.py`, **10 router'ın tamamı**, 4 script, 7 test dosyası. Yani sürücü, sunum katmanına kadar sızmış durumdadır.

### 1.2 Şema

10 tablo. 6'sı Alembic zincirinde, **4'ü yalnızca `_ensure_db()` içinde** (`analytics_events`, `llm_usage`, `saved_artifacts`, `media_assets`) — A-01 bulgusu.

**A-01 Faz 0 ölçümleri (tamamlandı):**
- Her iki DB de `alembic_version = 20260715_0002` (zincir başı).
- `_ensure_db()` ile canlı şema arasında **sıfır kolon, sıfır index farkı**.
- 4 drift tablosu ve 4 drift index'i için normalize DDL sha1 parmak izleri iki DB'de **birebir aynı** (`analytics_events` 75e65ad5…, `llm_usage` a42b7200…, `saved_artifacts` 8da4920b…, `media_assets` da7b1265…).
- Yinelenen UNIQUE anahtar grubu: **0**.
- `PRAGMA foreign_key_check`: lokal DB'de **72 ihlal** (36 `interaction_logs` + 36 `clinical_decisions`, ayrıca 240 bağımlı `decision_events`) — hepsi silinmiş **tek** bir hesaptan (maskeli: `050******00`). **Production anlık görüntüsü temiz.**
- Zaman damgası formatı karışık: bir kısım tz-aware, bir kısım naive yerel saat.

### 1.3 PostgreSQL'e taşınamayacak yapılar

| Yapı | Sayı | Nerede | PostgreSQL karşılığı |
|---|:--:|---|---|
| `AUTOINCREMENT` | 8 | `_ensure_db()`, migration 0001 | `GENERATED ALWAYS AS IDENTITY` / `BIGSERIAL` |
| `PRAGMA table_info` | 1 | `alembic/versions/20260706_0001` `_column_exists()` | `sa.inspect(conn).get_columns()` |
| `PRAGMA journal_mode` | 1 | `src/database.py:30` | karşılığı yok — kaldırılır |
| `PRAGMA integrity_check` | 1 | yedek doğrulama scripti | `pg_dump` / `amcheck` |
| `INSERT OR REPLACE` | 1 | `_ensure_db` bölgesi | `INSERT … ON CONFLICT DO UPDATE` |
| `INSERT OR IGNORE` | 1 | " | `INSERT … ON CONFLICT DO NOTHING` |
| `BLOB` sütunu | 1 | `media_assets.data` | `BYTEA` (tercihen nesne depolamaya taşınır) |
| TEXT ISO zaman damgası | 9 sütun | tüm tablolar | `TIMESTAMPTZ` |
| `sqlite3.Row` | çok | tüm router'lar | `RowMapping` / dict |

**Kritik semantik fark:** SQLite'ta `PRAGMA foreign_keys` hiç açılmadığı için tanımlı FK'lar **dekoratiftir**. PostgreSQL'de FK'lar **her zaman uygulanır**. Bu, ölçülen 72 ihlalin taşımayı doğrudan **durduracağı** anlamına gelir — veri temizliği geçişin ön koşuludur, iyileştirmesi değil.

### 1.4 Yapılandırma durumu

- **`DATABASE_URL` ayarı yok.** `src/config.py` içinde PostgreSQL için hiçbir yapılandırma yüzeyi bulunmuyor; yalnızca `CUREMENU_DB_PATH` var.
- **PostgreSQL sürücüsü yok.** `requirements.txt` içinde `psycopg` / `asyncpg` yok.
- **`SQLAlchemy==2.0.51` zaten kurulu ama veri katmanı tarafından kullanılmıyor** — soyutlama maliyetinin bir kısmı önceden ödenmiş durumda.
- `alembic/env.py:19-27` yalnızca `CUREMENU_DB_PATH` okur, `DATABASE_URL`'i yok sayar.
- `alembic/env.py:16` `target_metadata = None` → autogenerate kapalı.
- `src/readiness.py:43-68` doğrudan `sqlite3.connect` ile açar ve **yalnızca damgalanmış `alembic_version`'ı** kontrol eder, fiziksel şemaya hiç bakmaz — A-01 drift'inin aylarca görünmez kalmasının nedeni budur.

---

## 2. Risk

| # | Risk | Şiddet | Azaltma |
|---|---|:--:|---|
| P1 | **FK ihlalleri taşımayı durdurur** — 72 ihlal + 240 bağımlı satır | KRİTİK | Taşımadan önce zorunlu temizlik; silinecek satırların maskeli dökümü alınır |
| P2 | **Sessiz veri bozulması** — TEXT zaman damgalarının karışık tz'si `TIMESTAMPTZ`'ye çevrilirken naive değerler UTC sanılır → ~3 saat kayma | KRİTİK | Taşımadan **önce** tüm yazma yollarını UTC'ye sabitle; taşımada kolon-bazlı açık tz varsayımı ve fark raporu |
| P3 | **89 imzanın tek seferde değişmesi** — dev bir PR, gözden geçirilemez | YÜKSEK | F1'de (repository soyutlaması) SQLite üzerinde önce yapılır; PG geçişi yalnızca sürücü değişimi olur |
| P4 | **Sürücü sızıntısı test edilemez hale getirir** — 7 test dosyası `sqlite3` import eder; PG'de tüm fixture'lar kırılır | YÜKSEK | Test fixture'ları F1'de repository arayüzüne taşınır; `testcontainers` veya yerel PG servisi |
| P5 | **`_ensure_db()` ile Alembic ikiliği** — PG'de `_ensure_db()` ham SQLite SQL'i ile çalışmaz | YÜKSEK | A-01 tamamlandıktan sonra `_ensure_db()` yalnızca test yardımcısı olur; production şeması **sadece** Alembic |
| P6 | **BLOB'lar taşıma süresini ve DB boyutunu şişirir** — `media_assets.data` × 700 KB | ORTA | Taşımadan önce nesne depolamaya çıkar veya retention ile budayarak taşı |
| P7 | **Bağlantı havuzu yokluğu** — `get_db()` senkron generator; PG'de her istekte yeni bağlantı = bağlantı tükenmesi | ORTA | SQLAlchemy `QueuePool` + `pool_pre_ping`; sağlayıcı bağlantı limiti worker sayısıyla çarpılarak hesaplanır |
| P8 | **`sqlite3.IntegrityError` yakalamaları PG'de tetiklenmez** | ORTA | Hata sınıfları `sqlalchemy.exc.*`'e taşınır; UNIQUE ihlali testleri eklenir |
| P9 | **Kesinti penceresi** — SQLite dosyasından PG'ye kopyalama sırasında yazma durur | ORTA | Küçük veri seti (~3 MB) → dakikalar mertebesinde; bakım penceresi ilan edilir |
| P10 | **Geri dönüşte veri kaybı** — PG'de yazılan yeni satırlar SQLite'a geri taşınmaz | YÜKSEK | Cutover sonrası **geri dönüş penceresi** tanımlanır (§7) |

---

## 3. Hedef Durum

```
FastAPI handler
   │  Depends(get_session)
   ▼
SQLAlchemy 2.0 Session (QueuePool, pool_pre_ping)
   │
   ▼
PostgreSQL 16 (yönetilen)
   ├── Gerçek FK + ON DELETE davranışı
   ├── TIMESTAMPTZ (tüm zaman sütunları)
   ├── IDENTITY birincil anahtarlar
   ├── JSONB (profil geçiş dönemi için)
   └── Otomatik yedek + PITR
```

**Hedef değişmezler:**

1. Uygulama kodunda `import sqlite3` **sıfır** olur (test yardımcıları hariç).
2. Şema yalnızca Alembic ile üretilir; `alembic upgrade head` boş PG'de tam şemayı kurar.
3. Tüm zaman sütunları `TIMESTAMPTZ`, tüm yazmalar UTC.
4. FK'lar uygulanır; yetim satır sayısı sürekli **0**.
5. `/ready` fiziksel şema paritesini de doğrular, yalnızca `alembic_version` damgasını değil.

**Bu geçişte kasten YAPILMAYAN:** `profil_data` normalize edilmez. Blob, `JSONB` olarak olduğu gibi taşınır. Normalizasyon ayrı bir revizyondur (bkz. multi_tenant_dietitian_plan §3.2); motor değişimiyle aynı anda yapılmaz.

---

## 4. Bağımlılıklar

**Ön koşullar (geçiş başlamadan tamamlanmalı)**

| # | Ön koşul | Neden |
|:--:|---|---|
| Ö1 | A-01 parite migration'ı (`0003`) uygulanmış | PG şeması Alembic'ten üretilecek; 4 tablo zincirde olmalı |
| Ö2 | FK ihlalleri temizlenmiş, `foreign_key_check` **0** | PG taşımayı reddeder |
| Ö3 | Zaman damgaları UTC'ye sabitlenmiş | `TIMESTAMPTZ` dönüşümü kayıpsız olsun |
| Ö4 | F1 repository soyutlaması tamam (SQLite üstünde yeşil) | Motor değişimi tek boyutlu risk olsun |
| Ö5 | Yönetilen PG sağlayıcısı ve bağlantı limiti kararı | Havuz boyutlandırması |
| Ö6 | Doğrulanmış yedek + geri yükleme provası | Geri dönüş gerçek olsun |

**Yeni bağımlılıklar**
- `psycopg[binary,pool]` (senkron) veya `asyncpg` (async yol seçilirse)
- Yönetilen PostgreSQL 16 örneği (Railway PG / Neon / Supabase)
- Testler için PG servisi (CI service container veya `testcontainers`)

**Değişecek yapılandırma**
- `src/config.py`'ye `DATABASE_URL` eklenir; `CUREMENU_DB_PATH` yalnızca test/geliştirme için kalır.
- `alembic/env.py` `DATABASE_URL`'i önceliklendirir; `target_metadata` bağlanır.
- `src/readiness.py` sürücü-bağımsız hale gelir.

---

## 5. Tahmini Efor

| Adım | İçerik | Efor (AG) |
|:--:|---|:--:|
| G1.0 | Ön koşullar (A-01, temizlik, zaman damgası) | 2-3 |
| G1.1 | `DATABASE_URL` + engine/session + havuz yapılandırması | 1 |
| G1.2 | Alembic'in çift-motor çalışır hale getirilmesi (`env.py`, `PRAGMA` bağımlılığı sökülmesi) | 1-2 |
| G1.3 | PG'ye özel şema revizyonu (IDENTITY, TIMESTAMPTZ, JSONB, BYTEA, gerçek FK) | 2-3 |
| G1.4 | Veri taşıma scripti + doğrulama (satır sayısı, checksum, örnekleme) | 2-3 |
| G1.5 | Hata sınıfı / dialect farklarının düzeltilmesi (`ON CONFLICT`, IntegrityError) | 1-2 |
| G1.6 | Test altyapısının PG'ye alınması (fixture, CI service) | 2-3 |
| G1.7 | Cutover provası (staging'de uçtan uca) | 1 |
| **Toplam** | | **12-18 AG** |

> F1 (repository soyutlaması, 8-12 AG) bu tabloya **dahil değildir**; ayrı fazdır. F1 atlanırsa G1 toplamı ~25 AG'ye çıkar.

---

## 6. Başarı Kriteri

| # | Kriter | Doğrulama yöntemi |
|---|---|---|
| K1 | Boş PostgreSQL'de `alembic upgrade head` tam şemayı kurar | CI'da temiz kurulum testi |
| K2 | Uygulama kodunda `import sqlite3` = 0 | grep tabanlı CI kontrolü |
| K3 | Satır sayıları birebir eşleşir | Taşıma sonrası tablo-bazlı `COUNT(*)` karşılaştırma raporu |
| K4 | İçerik bütünlüğü korunur | Her tablodan örneklem + kritik alanların checksum'ı |
| K5 | Yetim satır = 0 | FK'lar uygulanıyor; ihlal denemesi hata veriyor |
| K6 | Zaman damgaları kaymamış | Taşıma öncesi/sonrası min/max/örneklem karşılaştırması, tolerans 0 |
| K7 | Test paketi PG üzerinde yeşil | CI kapsamı **645 test öğesi** (`--ignore=tests/e2e`; repo kökü toplamı 675) SQLite'takiyle aynı sonucu verir. Bugün yalnızca collect-only ölçülmüştür; geçiş oranı bu kriterin parçası olarak **ilk kez PG üzerinde ölçülecektir** |
| K8 | Eşzamanlı yazma çalışır | 2+ worker ile paralel profil yazma; `database is locked` yok |
| K9 | `/ready` fiziksel şema paritesini doğrular | Kasıtlı drift enjekte edilince 503 döner |
| K10 | p95 gecikme regresyonu yok | Kritik endpoint'lerde geçiş öncesi/sonrası karşılaştırma |

---

## 7. Geri Dönüş Planı

**İlke:** Geri dönüş, **cutover'dan sonra yazılan veriyi kaybetmeden** mümkün olmalıdır. Bu ancak sınırlı bir pencerede gerçektir.

### Aşama A — Cutover öncesi (risk sıfır)
Kod sürümü geri alınır. SQLite hâlâ tek gerçek kaynaktır. Kayıp yok.

### Aşama B — Cutover anı (0-30 dk)
1. Bakım moduna al (yazma durur).
2. SQLite yedeği alınır ve **doğrulanır** (SHA-256 + integrity_check).
3. Veri taşınır, doğrulama raporu üretilir.
4. Doğrulama başarısızsa: taşıma iptal, bakım modundan çıkılır, SQLite ile devam.
   → **Kayıp: 0.** En güvenli geri dönüş noktası burasıdır.

### Aşama C — Cutover sonrası geri dönüş penceresi (0-24 saat)
- SQLite dosyası **salt-okunur** olarak canlıda tutulur (silinmez, taşınmaz).
- Geri dönüş kararı verilirse: PG'de bu pencerede yazılan satırlar **elle geri taşınır** (küçük hacim varsayımıyla) veya kabul edilebilir kayıp olarak yazılı onayla feda edilir.
- Bu pencerede yapılacak her geri dönüş **veri kaybı riski taşır** ve yazılı onay gerektirir.

### Aşama D — Pencere sonrası (24 saat +)
Geri dönüş yok. İleriye doğru düzeltme (fix-forward) tek seçenektir. Bu nedenle Aşama C içinde **açık bir "kalıcı" kararı** verilmeli ve kaydedilmelidir.

**Geri dönüşü mümkün kılan koşullar:**
- SQLite yedeği doğrulanmış ve erişilebilir.
- Önceki kod sürümü etiketli ve deploy edilebilir.
- `alembic_version` her iki tarafta kayıt altında.
- Geri dönüş kararını verecek kişi ve kanal cutover öncesi belirlenmiş.

---

## 8. İlk Uygulanacak Görevler

**Faz 0 — Karar ve doğrulama (kod yok)**

| # | Görev | Çıktı |
|:--:|---|---|
| 1 | Yönetilen PG sağlayıcısı seçimi: sürüm, bağlantı limiti, yedek/PITR politikası, bölge, maliyet | Karar kaydı |
| 2 | Canlı Railway DB'sinde `PRAGMA foreign_key_check` çalıştır; silinecek satırların **maskeli** dökümünü çıkar | Temizlik onay dosyası |
| 3 | 9 zaman sütununun tz durum envanteri; hangi kolonun hangi varsayımla çevrileceği | Dönüşüm matrisi |
| 4 | `media_assets` boyut analizi: satır sayısı, toplam bayt, retention sonrası kalan | BLOB stratejisi kararı |
| 5 | Kabul edilebilir kesinti süresi ve bakım penceresi | Cutover takvimi |
| 6 | Geri dönüş penceresi süresi (öneri: 24 saat) ve karar sahibi | Runbook girdisi |

**Faz 1 — Ön koşullar (onaya tabi kod değişikliği)**

| # | Görev |
|:--:|---|
| 7 | A-01 parite migration'ı `0003` yazılır ve uygulanır |
| 8 | CI'ya şema parite testi eklenir (Alembic head ↔ `_ensure_db()`) |
| 9 | FK ihlalleri temizlenir (doğrulanmış yedek sonrası) |
| 10 | Tüm yazma yollarında zaman damgası UTC tz-aware'e sabitlenir |
| 11 | F1 repository soyutlaması başlar — 89 imza aşamalı olarak arayüz arkasına alınır (**hâlâ SQLite üzerinde**) |

> **Bu doküman uygulama içermez.** 7-11 arası her görev ayrı onay gerektirir. Hiçbir veri taşınmadan önce doğrulanmış yedek zorunludur.
