# CureMenu — Production Architecture Plan

**Durum:** Taslak · Uygulanmadı · Kod değişikliği içermez
**Kapsam:** Mobil mağaza yayını + eşzamanlı kullanıcı + B2B diyetisyen + izlenebilir sağlık/ilaç verisi hedefine geçiş için çatı mimari planı.
**Kardeş dokümanlar:** [postgres_migration_plan.md](postgres_migration_plan.md) · [multi_tenant_dietitian_plan.md](multi_tenant_dietitian_plan.md) · [async_jobs_and_scaling_plan.md](async_jobs_and_scaling_plan.md) · [load_testing_plan.md](load_testing_plan.md) · [mobile_release_readiness.md](mobile_release_readiness.md) · [production_cutover_runbook.md](production_cutover_runbook.md)

---

## 0. Yönetici Özeti

CureMenu bugün **tek instance, tek dosya, tek kiracı (single-tenant)** bir kapalı-beta uygulamasıdır. Kod bunu gizlemiyor; `src/config.py:190-197` çoklu instance başlatmayı **açıkça reddediyor**:

```python
if self.CUREMENU_INSTANCE_COUNT > 1:
    raise ValueError("Multi-instance production is not supported while CureMenu uses SQLite.")
```

Bu, kusur değil bilinçli bir emniyet supabıdır — ama aynı zamanda hedeflenen dört yeteneğin **tamamının önündeki tek ortak engeldir**. Bu nedenle plan, iki geçişi kasten birbirinden ayırır:

| | Geçiş | Neyi çözer | Neyi çözmez |
|---|---|---|---|
| **G1** | SQLite → PostgreSQL (şema + veri) | Yatay ölçek, eşzamanlı yazma, FK bütünlüğü, yönetilen yedek | Diyetisyen/B2B, rol modeli |
| **G2** | B2C tekil hesap → tenant'lı diyetisyen yapısı | B2B satış, yetkili erişim, denetim izi | Ölçek, altyapı |

**G2, G1'e teknik olarak bağımlıdır.** Tenant izolasyonu, `profiles.profil_data` JSON blob'u ve FK'ları uygulanmayan bir SQLite şeması üzerinde güvenli biçimde inşa edilemez. Ters sırayla ilerlemek, sağlık verisinde çapraz-kiracı sızıntısı riskini kabul etmek demektir.

---

## 1. Mevcut Durum

### 1.1 Çalışma zamanı topolojisi

```
[Tarayıcı / frontend/*.html]
   │ HttpOnly cookie (samesite=lax)
   ▼
[Railway · tek konteyner · uvicorn --workers 1]      scripts/start_railway.py:116-129
   ├── FastAPI (api.py) — 44 router endpoint (10 router) + 11 api.py rotası
   ├── SQLite dosyası          $VOLUME/healmenu.db      (WAL)
   ├── Chroma PersistentClient $VOLUME/chroma_db        (dosya tabanlı)
   ├── HuggingFace embedding modeli — process içi (sentence-transformers MiniLM)
   └── slowapi rate limit — process belleğinde
        │
        ▼
   [Google Gemini API]  ← senkron, tek çağrı noktası (src/llm.py:81)
```

### 1.2 Ölçülen envanter

| Boyut | Ölçüm | Kanıt |
|---|---|---|
| Endpoint sayısı | 44 (yalnızca `src/routers/*.py`) | `@router.get/post/put/patch/delete` sayımı |
| `api.py` üzerindeki ek rota | 11 (7 sayfa + `/health`, `/live`, `/ready` + `/api/public/metinler`) | 44'ün **dışındadır**; aşağıdaki kapsam notuna bakınız |
| Rate limit'li endpoint | 15 / 44 | `@limiter.limit` sayımı |
| `sqlite3.Connection` tip imzası | **89** yerde, 13 `src/` dosyasında | veri katmanı sızıntısı |
| `_ensure_db()` çağrı noktası | 37 | `src/database.py` |
| Ham `sqlite3.connect` | 4 | `src/database.py:25`, `src/readiness.py:48`, scripts |
| Alembic revision | 2 | `alembic/versions/` |
| Alembic dışı tablo | **4** (`analytics_events`, `llm_usage`, `saved_artifacts`, `media_assets`) | A-01 Faz 0 |
| Toplanan test öğesi | **675** (repo kökü) · **645** (CI kapsamı, `tests/e2e` hariç) · 58 test dosyası, 620 `def test_` tanımı — kanonik envanter: `load_testing_plan` §1.1 | `pytest --collect-only -q` (collect-only; testler çalıştırılmadı) |
| Yük testi | **0** | locust/k6/artillery yok |
| Worker | 1 | `--workers 1` |
| Rol modeli | **yok** (JWT'de `role` var, DB'de yok, hiçbir yerde kontrol edilmiyor) | `src/auth.py:29-46` |

#### Endpoint sayımının kapsamı

Bu dokümandaki **44** rakamı ve ona bağlı tüm oranlar (`15 / 44`, "29 limitsiz") **yalnızca `src/routers/*.py` altındaki 10 router'ın `@router.*` dekoratörlerini** kapsar. Kapsam dışında bırakılanlar:

| Kapsam dışı | Adet | Not |
|---|:--:|---|
| `api.py` içindeki HTML sayfa rotaları | 7 | Kimlik doğrulama gerektirmeyen statik sayfa sunumu |
| `/api/public/metinler` | 1 | **Public API** — rate limit'siz, kimliksiz erişilebilir |
| `/health`, `/live`, `/ready` | 3 | **Health / readiness** — platform prob'ları tarafından çağrılır, bilinçli olarak limit dışıdır |

Toplam gerçek HTTP rota sayısı bu nedenle **44 + 11 = 55**'tir. Rate limit kapsama oranı hesaplanırken health/readiness rotalarının paydaya alınmaması bilinçli bir tercihtir: bunlar platformun kendi prob'larıdır ve limitlenmeleri sahte kesinti üretir. Buna karşılık **`/api/public/metinler` gerçek bir public API yüzeyidir ve limitsizdir** — F1 kapsamında ele alınmalıdır.

### 1.3 Veri modeli

Tüm sağlık verisi tek bir TEXT sütununda:

```python
# src/models.py:68-77
class KullaniciProfili(BaseModel):
    ana_kullanici: Optional[AileUyesi] = None
    aile_uyeleri: list[AileUyesi] = Field(default_factory=list)
```

`profil_kaydet_db` (`src/database.py:350-369`) bu nesnenin tamamını `model_dump_json()` ile serileştirip **blob'u komple ezer**. Aile üyesi, hastalık, alerji ve ilaç kayıtlarının hiçbiri satır değildir.

---

## 2. Risk

| # | Risk | Şiddet | Kanıt / Gerekçe |
|---|---|:--:|---|
| R1 | **Tek instance sınırı** — trafik artışı yatay ölçekle karşılanamaz; tek pod düşerse tam kesinti | KRİTİK | `src/config.py:190-197`, `--workers 1` |
| R2 | **Profil blob'unda kayıp güncelleme** — aynı hesabın iki eşzamanlı isteği (web + mobil) birbirinin aile üyesini siler | KRİTİK | `src/database.py:350-369` tam blob overwrite, satır kilidi yok |
| R3 | **FK'lar uygulanmıyor** — `PRAGMA foreign_keys` hiç açılmıyor; lokal DB'de ölçülen **72 ihlal / 312 yetim satır** | YÜKSEK | `src/database.py:23-31`; A-01 Faz 0 ölçümü |
| R4 | **Rol/yetki modeli yok** — diyetisyen erişimi bugün teknik olarak imkânsız; admin tek statik bearer token | YÜKSEK | `src/admin_auth.py:22-26` |
| R5 | **Sağlık verisi sorgulanamaz** — "Warfarin kullanan hastalarım" sorgusu tam tablo taraması + Python JSON parse gerektirir | YÜKSEK | denormalize blob |
| R6 | **Mobil refresh akışı kırık** — `/api/refresh` yalnızca cookie okur, Bearer kabul etmez | YÜKSEK | `src/routers/auth.py:174` |
| R7 | **Yedekleme otomasyonu yok** — prosedür yazılı, uygulaması sağlayıcıya bırakılmış | YÜKSEK | `docs/BACKUP_RESTORE_RUNBOOK.md` son paragraf |
| R8 | **Embedding modeli process içi** — her worker RAM'e model yükler; ölçek RAM×N maliyeti | ORTA | `src/memory.py:63-71` |
| R9 | **`render.yaml` JWT secret'ı yeniden üretiyor** (`generateValue: true`) — bu secret aynı zamanda hafıza namespace HMAC anahtarı; rotasyon tüm kullanıcı hafızasını erişilemez kılar | ORTA | `render.yaml`; `src/memory.py:38-44`; `scripts/start_railway.py:88-94` bunu açıkça yasaklıyor |
| R10 | **Yük davranışı bilinmiyor** — hiçbir eşzamanlılık ölçümü yok; kapasite iddiaları kanıtsız | ORTA | yük testi aracı yok |
| R11 | **Zaman damgası formatı karışık** — 3 kolon tz-aware, 6 kolon naive yerel; retention karşılaştırmaları ~3 saat kayıyor | ORTA | A-01 Faz 0 ölçümü |
| R12 | **`streamlit` production imajında** — kullanılmayan ~50 MB bağımlılık ve saldırı yüzeyi | DÜŞÜK | `requirements.txt:1` |

---

## 3. Hedef Durum

```
                      [CDN / Mobil istemciler]
                               │  Bearer (mobil) + Cookie (web)
                               ▼
                     ┌──────────────────┐
                     │  API katmanı      │  N×uvicorn worker, stateless
                     │  FastAPI          │  tenant + rol middleware
                     └────────┬─────────┘
        ┌─────────────┬───────┴────────┬──────────────┐
        ▼             ▼                ▼              ▼
 [PostgreSQL]   [Redis]        [İş kuyruğu]    [Vektör servisi]
  normalize      rate limit      LLM/plan/OCR    Chroma-server veya
  şema + RLS     + cache         işleri          yönetilen pgvector
  + gerçek FK    + oturum        (worker havuzu)
        │
        ▼
 [Yönetilen yedek + PITR]
```

**Hedef değişmezler (invariants):**

1. API katmanı **durumsuzdur** — hiçbir istek yerel dosyaya yazmaz.
2. Her sağlık verisi satırı **bir tenant'a ve bir özneye (subject) aittir**; sorgu katmanı tenant filtresi olmadan çalıştırılamaz.
3. Uzun süren her iş (LLM, OCR, plan üretimi) **HTTP isteğinden ayrıdır**.
4. Her klinik çıktı **kaynaklı ve yeniden üretilebilirdir** (mevcut `clinical_decisions` + `decision_events` zinciri korunur ve genişletilir).
5. Şema değişikliği **yalnızca Alembic üzerinden** yapılır; `_ensure_db()` yalnızca test DB'si üretir.

---

## 4. Faz Haritası

| Faz | Ad | İçerik | Bağımlılık | Efor |
|:--:|---|---|---|:--:|
| **F0** | Temizlik ve doğruluk | A-01 migration paritesi, yetim satır temizliği, zaman damgası standardı, `streamlit` kaldırma | — | 3-4 AG |
| **F1** | Veri katmanı soyutlaması | 89 `sqlite3.Connection` imzasının repository arayüzüne çekilmesi, SQLAlchemy 2.0 Core/ORM devreye alma (hâlâ SQLite üstünde) | F0 | 8-12 AG |
| **F2** | **G1 — PostgreSQL geçişi** | Şema + veri taşıma, connection pool, gerçek FK | F1 | 10-14 AG |
| **F3** | Ölçek ve async | Redis rate limit/cache, iş kuyruğu, embedding servisi ayrıştırma, N worker | F2 | 10-14 AG |
| **F4** | **G2 — Tenant + diyetisyen** | `tenants`, `memberships`, rol modeli, onay (consent) akışı, denetim izi | F2 (F3 önerilir) | 15-20 AG |
| **F5** | Mobil hazırlık | Token tabanlı auth, sürüm/zorunlu güncelleme, mağaza uyumluluk paketi | F2 | 8-12 AG |
| **F6** | Kanıt | Yük testi, kaos/failover provası, geri yükleme provası | F3 | 5-7 AG |

**Kritik yol:** F0 → F1 → F2 → (F3 ∥ F4 ∥ F5) → F6.
F1'in atlanması F2'yi 10-14 AG'den ~25 AG'ye çıkarır; 89 imzayı taşırken aynı anda veritabanı değiştirmek iki riski birleştirir.

---

## 5. Bağımlılıklar

**Teknik**
- A-01 (Alembic parite migration'ı) — F0'ın ilk maddesi, tüm zincirin ön koşulu.
- `alembic/env.py:16` `target_metadata = None` → autogenerate kapalı; F1'de model metadata'sı bağlanmalı.
- `alembic/env.py:19-27` yalnızca `CUREMENU_DB_PATH` okuyor, `DATABASE_URL` yok sayılıyor → F2'nin ilk teknik adımı.
- `alembic/versions/20260706_0001` içindeki `PRAGMA table_info` tabanlı `_column_exists()` → PostgreSQL'de çalışmaz, kopyalanmamalı.

**Operasyonel**
- Yönetilen PostgreSQL sağlayıcısı seçimi (Railway PG / Neon / Supabase) — F2 başlamadan karara bağlanmalı.
- Redis örneği — F3.
- Nesne depolama (S3-uyumlu) — `media_assets` BLOB'larının DB dışına çıkarılması için.

**Hukuki / uyumluluk**
- Diyetisyen erişimi için **açık rıza (explicit consent)** metni ve saklama politikası — F4 kod yazımından önce.
- KVKK veri işleyen/veri sorumlusu ayrımı B2B'de değişir; sözleşme şablonu F4 ile paralel.
- Mağaza sağlık verisi beyanları (App Store Health, Play Data Safety) — F5.

---

## 6. Tahmini Efor

| Kalem | Efor (AG) |
|---|:--:|
| F0 Temizlik | 3-4 |
| F1 Veri katmanı soyutlaması | 8-12 |
| F2 PostgreSQL geçişi (G1) | 10-14 |
| F3 Ölçek ve async | 10-14 |
| F4 Tenant + diyetisyen (G2) | 15-20 |
| F5 Mobil hazırlık | 8-12 |
| F6 Kanıt (yük + failover) | 5-7 |
| **Toplam** | **59-83 AG** |

Tek geliştirici ile ~3-4 ay; iki geliştirici ile ~2 ay. Uyumluluk/hukuk süresi dahil değildir.

#### 6.1 Toplama neyin dahil olduğu

**Cutover hazırlık eforu bu 59-83 AG toplamına DAHİL DEĞİLDİR.** `production_cutover_runbook.md` §6'daki **3,5-5,5 AG** hazırlık eforu (prova koşuları, kesinti sayfası, doğrulama betikleri, iletişim planı) ayrı bir kalemdir. Cutover, F2'nin (PostgreSQL geçişi) *yürütme* adımıdır; F2'nin 10-14 AG'si geçiş kodunu ve şema çalışmasını kapsar, kesinti gününün operasyonel hazırlığını kapsamaz.

**Kapsam dahil gerçekçi toplam: 62,5-88,5 AG.**

Alt planlarla toplam farkları da bilinçlidir; alt planlar kendi kapsamlarının tamamını, çatı plan yalnızca G1/G2 kritik yolunu sayar:

| Kalem | Çatı plan | Alt plan | Fark neden |
|---|:--:|:--:|---|
| F2 PostgreSQL | 10-14 | 12-18 (`postgres_migration_plan` §5) | Alt plan ayrıca yedek/prova ve doğrulama araçlarını sayar |
| F3 Ölçek/async | 10-14 | 21-30 (`async_jobs_and_scaling_plan` §5) | Alt plan kuyruk altyapısını da kapsar; çatı planda kuyruk F3 sonrası opsiyoneldir |
| F4 Tenant (G2) | 15-20 | 35-47 (`multi_tenant_dietitian_plan` §5) | Çatı plan yalnızca çekirdek izolasyonu (G2.0-G2.7, 25-34 AG) sayar; diyetisyen ürün yüzeyi kapsam dışıdır |
| F5 Mobil hazırlık | 8-12 | 26,5-44 (`mobile_release_readiness` §5) | **En büyük fark.** Çatı plan yalnızca sunucu tarafı API hazırlığının kritik yolunu (Bearer refresh, sürümleme, zorunlu güncelleme, hesap silme) sayar. Alt plan ayrıca API hazırlığının tamamını (11,5-19), istemci uygulamasını (Seçenek A: 8-14) ve mağaza uyumluluk paketini (7-11) kapsar; istemci geliştirme ve mağaza süreci çatı planın kapsamı dışındadır |
| F6 Kanıt (yük) | 5-7 | 8-13 (`load_testing_plan` §5) | Kapsamlar **doğrudan karşılaştırılabilir değildir**: çatı planın F6'sı yük testinin yanında kaos/failover ve geri yükleme provasını da içerir (§4); alt plan yalnızca yük testi hattını (Y.0-Y.6) ayrıntılandırır, kaos/failover ve geri yükleme provası orada yoktur |
| Cutover hazırlık | **yok** | 3,5-5,5 (`production_cutover_runbook` §6) | Ayrı kalem — yukarıya bakınız |

---

## 7. Başarı Kriteri

| # | Kriter | Ölçüm |
|---|---|---|
| B1 | `CUREMENU_INSTANCE_COUNT > 1` ile uygulama başlar ve doğru çalışır | `src/config.py:190-197` bloğu kaldırılmış, en az 3 worker ile smoke geçer |
| B2 | Şema kaynağı tektir | Boş DB'ye `alembic upgrade head` → `_ensure_db()` ile üretilen şemanın parmak izi ile birebir aynı; CI bunu test eder |
| B3 | FK bütünlüğü uygulanır | PostgreSQL'de yetim satır **0**; ihlal denemesi hata verir |
| B4 | Eşzamanlı profil güncellemesi kayıpsız | İki paralel aile üyesi ekleme → iki üye de kalıcı (bugün biri kayboluyor) |
| B5 | Sağlık verisi sorgulanabilir | "X ilacını kullanan hastalar" sorgusu index üzerinden, tam tablo taraması olmadan |
| B6 | Tenant izolasyonu kanıtlı | Çapraz-kiracı okuma/yazma denemesi test paketinde reddedilir |
| B7 | Yük profili ölçülü | Hedef eşzamanlılıkta p95 gecikme ve hata oranı yayımlanmış (bkz. load_testing_plan) |
| B8 | Mobil oturum akışı çalışır | Cookie'siz istemci login → refresh → çıkış tam döngü |
| B9 | Yedek geri yüklenebilir | Aylık prova, RPO/RTO ölçülmüş |

---

## 8. Geri Dönüş Planı

Her faz **kendi başına geri alınabilir** olmalıdır; plan bunu üç mekanizmayla sağlar:

1. **Faz sınırında etiketli sürüm.** Her fazın sonunda git tag + yedek anlık görüntüsü + `alembic_version` kaydı. Geri dönüş = önceki tag'e deploy + o etiketin yedeği.
2. **Çift yazma penceresi (G1'de).** PostgreSQL'e geçişte SQLite salt-okunur olarak korunur; geri dönüş kod sürümünü geri almakla sınırlıdır (detay: postgres_migration_plan §7).
3. **Özellik bayrağı (G2'de).** Tenant/diyetisyen yolu bayrak arkasında açılır; bayrak kapatıldığında B2C davranışı bozulmadan geri gelir.

**Geri alınamayan tek adım:** yıkıcı veri temizliği (yetim satır silme). Bu nedenle temizlik **her zaman** doğrulanmış yedek + dışa aktarılmış silinecek satır dökümü ile yapılır.

---

## 9. İlk Uygulanacak Görevler

Aşağıdakiler onay verildiğinde sırayla yapılabilir; hiçbiri PostgreSQL kararına bağlı değildir.

| # | Görev | Çıktı | Efor |
|:--:|---|---|:--:|
| 1 | **A-01 parite migration'ı** (`0003`): 4 tablo + 4 index + 2 UNIQUE, `IF NOT EXISTS`, `downgrade = pass` | Alembic zinciri gerçek şemayı tam kapsar | 0,5 AG |
| 2 | **CI parite testi**: boş DB'ye `alembic upgrade head` çalıştır, `_ensure_db()` şemasıyla DDL parmak izi karşılaştır | Drift bir daha sessizce geri gelemez | 0,5 AG |
| 3 | **Yetim satır raporu ve temizlik kararı**: canlı Railway DB'sinde `PRAGMA foreign_key_check`, silinecek satırların maskeli dökümü | Temizlik onayı için kanıt | 0,5 AG |
| 4 | **Zaman damgası standardı kararı**: tüm yazma yollarında UTC tz-aware ISO-8601'e sabitleme (kod değişikliği ayrı onayla) | A-06'da `TIMESTAMPTZ` dönüşümü mümkün | 0,5 AG |
| 5 | **`streamlit` bağımlılığını kaldır** ve `requirements.txt`'i çalışma zamanı/geliştirme olarak ayır | İmaj küçülür, saldırı yüzeyi azalır | 0,25 AG |
| 6 | **`render.yaml` JWT `generateValue: true` düzeltmesi** → `sync: false` | Secret rotasyonu hafızayı yok etmez | 0,25 AG |
| 7 | **Veri katmanı sınır envanteri**: 89 `sqlite3.Connection` imzasının repository arayüzü taslağı (yalnızca doküman) | F1 için sözleşme | 1 AG |

> **Not:** Bu doküman uygulama içermez. 1-7 arası görevlerin herhangi biri için kod/migration yazılmadan önce ayrıca onay alınmalıdır.
