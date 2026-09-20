# CureMenu — Async Jobs & Scaling Plan

**Durum:** Taslak · Uygulanmadı · Kod değişikliği içermez
**Kapsam:** Eşzamanlılık, event loop davranışı, arka plan işleri, LLM/RAG çağrı yönetimi, rate limit ve cache, yatay ölçek.
**İlişki:** Ölçek, [postgres_migration_plan.md](postgres_migration_plan.md)'e bağlıdır — veri katmanı tek dosyada kaldığı sürece worker sayısı artırılamaz.

---

## 1. Mevcut Durum

### 1.1 Süreç modeli

Tek konteyner, tek uvicorn worker:

```
scripts/start_railway.py:116-129 → os.execv(uvicorn ... --workers 1 --proxy-headers)
render.yaml                      → numInstances: 1
src/config.py:190-197            → CUREMENU_INSTANCE_COUNT > 1 ise başlatmayı reddeder
```

Yani **tek event loop, tüm trafiği taşıyor.**

### 1.2 Event loop'u bloke eden işler

Tüm endpoint'ler `async def`. Ancak aşağıdakiler senkron çalışır ve `run_in_threadpool` ile devredilmez:

| Bloke eden iş | Nerede | Süre büyüklüğü | Devredilmiş mi? |
|---|---|:--:|:--:|
| **PBKDF2-HMAC-SHA256, 600.000 iterasyon** | `src/routers/auth.py` login + register | ~200-500 ms **CPU** | **Hayır** |
| Tüm `sqlite3` işlemleri | 8 router | ms mertebesi ama I/O bloke | **Hayır** |
| LangChain `.invoke()` | `src/llm.py:81` | saniyeler | Kısmen (chat/tools) |
| Sentence-transformers embedding | `src/memory.py` | 10-100 ms CPU | Kısmen |
| Chroma sorgusu | `src/memory.py` | ms-yüz ms | Kısmen |

`run_in_threadpool` kullanımı: **18 çağrı, yalnızca 2 dosyada** — `src/routers/chat.py` (5) ve `src/routers/tools.py` (13). Kalan **8 router'da sıfır**.

**Sonuç:** Aynı anda 5 kullanıcı giriş yaparsa, PBKDF2 döngüleri event loop'u sırayla kilitler; bu sırada **tüm diğer istekler bekler** — sağlık kontrolü dahil.

### 1.3 LLM çağrı yönetimi

`src/llm.py`:
- Modül seviyesinde 4 istemci (`llm`, `vision_llm`, `fast_llm`, `eval_llm`) **import anında** oluşturulur.
- `invoke_with_model_fallback` **her çağrıda yeni istemci** kurar ve **senkron `.invoke(payload)`** kullanır.
- Kod tabanında `ainvoke` sayısı: **0**.
- **Timeout yok, `max_retries` yok, devre kesici (circuit breaker) yok, eşzamanlılık üst sınırı yok.**
- Yeniden deneme yalnızca `_model_not_found` durumunda; sağlayıcı 429/5xx için deneme yok.

### 1.4 Uzun süren istekler

`src/routers/chat.py` SSE akışı:

```python
async with asyncio.timeout(75):
    async for ... in langgraph_app.astream(...)
```

Tek worker'da **her sohbet 75 saniyeye kadar bağlantı tutar**. Eşzamanlı sohbet sayısı, bu süre boyunca aktif kalan bağlantı sayısıdır.

### 1.5 Arka plan işleri

Tek mekanizma: FastAPI `BackgroundTasks`.

```python
bg_tasks.add_task(klinik_karar_kaydet, ...)   # src/routers/chat.py
```

Bunun anlamı:
- İş **aynı process içinde**, yanıt gönderildikten sonra çalışır.
- **Yeniden deneme yok. Kalıcılık yok. Ölü mektup kuyruğu yok. Zamanlayıcı yok.**
- Process yeniden başlarsa bekleyen işler **kaybolur**.

Celery / RQ / Dramatiq / APScheduler: **hiçbiri yok.**

Zamanlanmış iş ihtiyacı olan ama otomasyonu olmayan işler:
- `scripts/enforce_data_retention.py` — KVKK/GDPR silme; **varsayılan dry-run, elle çalıştırılır.**
- Yedekleme — elle (`docs/BACKUP_RESTORE_RUNBOOK.md`).
- Token temizliği (`revoked_refresh_tokens` süresi geçmiş kayıtlar).

### 1.6 Rate limit ve cache

```python
# src/rate_limit.py:40-43
limiter = Limiter(key_func=get_remote_address,
                  storage_uri=settings.RATE_LIMIT_STORAGE_URI or None)
```

- Depolama `None` → **process belleği**. Her deploy'da sıfırlanır, worker'lar arasında paylaşılmaz.
- **44 router endpoint'inin 15'i** limitli; 29'u limitsiz — bunlara profil, governance, grocery ve beta_admin router'larının tamamı dahil. *(Kapsam: bu sayım yalnızca `src/routers/*.py` altındaki `@router.*` dekoratörlerini kapsar; `api.py` üzerindeki 11 rota — 7 sayfa + `/health`, `/live`, `/ready` + `/api/public/metinler` — paydaya dahil değildir. Health/readiness rotalarının limitsiz olması bilinçlidir; ancak `/api/public/metinler` gerçek bir public API yüzeyidir ve limitsizdir. Ayrıntı: `production_architecture_plan` §1.2 "Endpoint sayımının kapsamı".)*
- Auth endpoint'lerinin limitleri **IP tabanlı** (`get_remote_address`) — NAT arkasındaki kurumsal kullanıcılar birbirini etkiler; mobilde operatör NAT'ı bunu ciddi biçimde kötüleştirir.
- `authenticated_user_or_ip` (hesap-hash tabanlı anahtar) mevcut ama yaygın kullanılmıyor.

Cache: **Redis yok.** ICD-11 çevirileri için `icd11_cache` tablosu var; başka uygulama seviyesi cache yok.

### 1.7 Durum tutan yerel kaynaklar (yatay ölçeği engelleyenler)

| Kaynak | Konum | Ölçekte sorun |
|---|---|---|
| SQLite dosyası | yerel disk / volume | Çoklu writer → kilit |
| Chroma `PersistentClient` | yerel disk | Paylaşımlı dosya erişimi güvenli değil |
| HuggingFace embedding modeli | process RAM | Her worker ayrı kopya (RAM × N) |
| slowapi sayaçları | process RAM | Limit worker sayısı kadar gevşer |
| `media_assets` BLOB'ları | DB | Yedek ve WAL şişer |

`render.yaml` diski **1 GB** ve bunu SQLite + Chroma + model önbelleği + medya BLOB'ları paylaşıyor.

---

## 2. Risk

| # | Risk | Şiddet | Kanıt |
|---|---|:--:|---|
| A1 | **Login fırtınası servisi durdurur** — 600k iterasyon CPU, event loop'ta | KRİTİK | `src/routers/auth.py`, `run_in_threadpool` yok |
| A2 | **Yatay ölçek kodda kapalı** | KRİTİK | `src/config.py:190-197` |
| A3 | **SSE bağlantı doygunluğu** — 75 sn × tek worker | YÜKSEK | `src/routers/chat.py` |
| A4 | **Arka plan işi kaybı** — restart bekleyen görevleri siler; klinik karar kaydı bu yolla yazılıyor | YÜKSEK | `BackgroundTasks` |
| A5 | **LLM çağrısında timeout/retry yok** — sağlayıcı yavaşlarsa istek 75 sn boyunca worker tutar | YÜKSEK | `src/llm.py` |
| A6 | **Rate limit deploy'da sıfırlanır** ve worker'lar arası paylaşılmaz | YÜKSEK | `src/rate_limit.py:40-43` |
| A7 | **29 endpoint limitsiz** — kötüye kullanım ve maliyet riski | YÜKSEK | endpoint sayımı |
| A8 | **IP tabanlı auth limiti** mobilde yanlış kullanıcıyı cezalandırır | ORTA | `get_remote_address` |
| A9 | **Model RAM'i worker başına çoğalır** | ORTA | `src/memory.py` |
| A10 | **KVKK silmesi otomatik değil** — yasal yükümlülük elle çalıştırmaya bağlı | YÜKSEK | `scripts/enforce_data_retention.py` |
| A11 | **1 GB disk** dört tüketici arasında paylaşılıyor | ORTA | `render.yaml` |
| A12 | **Sağlık kontrolü `/live`'a bakıyor** — bağımlılıklar bozuk olsa da yeşil kalır | ORTA | `railway.json` `healthcheckPath: /live` |

---

## 3. Hedef Durum

```
              [Yük dengeleyici]
                     │
        ┌────────────┼────────────┐
        ▼            ▼            ▼
   [API worker]  [API worker]  [API worker]     durumsuz, N adet
        │  event loop'ta CPU yok
        │  DB/LLM/embedding → threadpool veya async istemci
        ├──────────────► [Redis]  rate limit + cache + kilit
        ├──────────────► [PostgreSQL] havuzlu
        └──────────────► [Kuyruk] ──► [Worker havuzu]
                                        ├── LLM/plan üretimi
                                        ├── OCR / görsel işleme
                                        ├── retention (zamanlanmış)
                                        └── yedek doğrulama (zamanlanmış)
                         [Embedding servisi]  ayrı, model bir kez yüklü
                         [Vektör servisi]     Chroma-server / pgvector
```

**Hedef değişmezler:**

1. Event loop'ta **hiçbir CPU-yoğun iş** çalışmaz (hash, embedding, görsel işleme → threadpool/servis).
2. Her dış çağrının **timeout'u, yeniden deneme politikası ve eşzamanlılık üst sınırı** vardır.
3. Kaybı kabul edilemeyen her iş **kalıcı kuyruğa** yazılır; en az bir kez işlenir, idempotenttir.
4. Rate limit **paylaşımlı depolamada** tutulur ve süreç yeniden başlatmasından etkilenmez.
5. Yazma yapan endpoint'lerin **tamamı** limitlidir.
6. Zamanlanmış işler (retention, yedek, temizlik) **otomatiktir ve gözlemlenir**.
7. Sağlık kontrolü `/ready`'ye bakar.

---

## 4. Bağımlılıklar

| Bağımlılık | Neden | Hangi adım için |
|---|---|---|
| PostgreSQL geçişi | Çoklu worker'ın ön koşulu | S3, S5 |
| Redis | Paylaşımlı rate limit + cache + dağıtık kilit | S2 |
| Kuyruk altyapısı (Redis+RQ veya Celery+Redis) | Kalıcı arka plan işleri | S4 |
| Zamanlayıcı (Celery beat / sağlayıcı cron) | Retention, yedek, temizlik | S6 |
| Vektör servisi kararı (Chroma-server / pgvector) | Yerel dosya bağımlılığını kaldırmak | S5 |
| Nesne depolama | `media_assets` BLOB'larını DB dışına almak | S5 |
| Yük testi altyapısı | Kazanımı ölçmek | load_testing_plan |

---

## 5. Tahmini Efor

| # | Adım | İçerik | Efor (AG) |
|:--:|---|---|:--:|
| S1 | **Event loop temizliği** | PBKDF2 → threadpool; DB çağrıları → threadpool veya async sürücü; LLM → `ainvoke` veya threadpool | 3-4 |
| S2 | **Redis rate limit + cache** | `RATE_LIMIT_STORAGE_URI` devreye alma, anahtar fonksiyonlarının kullanıcı-bazlıya çevrilmesi, limitsiz 29 endpoint'in kapsanması | 2-3 |
| S3 | **Çoklu worker** | `src/config.py` bloğunun kaldırılması, durum tutan yerel kaynakların ayrıştırılması, `--workers N` | 2-3 |
| S4 | **Kalıcı iş kuyruğu** | Kuyruk + worker konteyneri; `BackgroundTasks` kullanımlarının taşınması; idempotens + yeniden deneme + ölü mektup | 4-5 |
| S5 | **Durum ayrıştırma** | Chroma servis moduna, embedding ayrı servise, medya nesne depolamaya | 4-6 |
| S6 | **Zamanlanmış işler** | Retention, token temizliği, yedek doğrulama otomasyonu + uyarı | 2-3 |
| S7 | **LLM dayanıklılığı** | Timeout, üstel geri çekilme, devre kesici, eşzamanlılık semaforu, bütçe koruması | 2-3 |
| S8 | **Gözlemlenebilirlik** | Kuyruk derinliği, iş süresi, LLM gecikme/hata oranı, limit isabetleri | 2-3 |
| **Toplam** | | | **21-30 AG** |

**Sıralama:** S1 → S2 → S3 bağımsız ve **PostgreSQL'den önce bile yapılabilir** (S3 hariç); en yüksek kazanç/maliyet oranı S1 ve S2'dedir. S4-S8 PostgreSQL sonrasıdır.

---

## 6. Başarı Kriteri

| # | Kriter | Ölçüm |
|---|---|---|
| C1 | **Event loop bloke edilmiyor** | 20 eşzamanlı login sırasında `/live` p95 < 100 ms |
| C2 | **Çoklu worker çalışıyor** | ≥3 worker ile tam test paketi + smoke yeşil; `database is locked` yok |
| C3 | **Rate limit dayanıklı** | Deploy sonrası sayaçlar korunur; worker'lar arasında tutarlı |
| C4 | **Yazma endpoint'lerinin %100'ü limitli** | Kapsam raporu; limitsiz yazma endpoint'i = 0 |
| C5 | **Arka plan işi kaybolmuyor** | Worker öldürülür → iş yeniden işlenir; klinik karar kaydı kaybı 0 |
| C6 | **İşler idempotent** | Aynı iş iki kez işlenince yinelenen satır oluşmaz |
| C7 | **LLM hataları izole** | Sağlayıcı 500 dönerken diğer endpoint'ler etkilenmez; devre kesici açılır |
| C8 | **Retention otomatik** | Zamanlanmış çalışır, sonucu raporlanır, başarısızlık uyarı üretir |
| C9 | **Sağlık kontrolü anlamlı** | `healthcheckPath` = `/ready`; bağımlılık bozulunca deploy ilerlemez |
| C10 | **Kuyruk gözlemli** | Derinlik ve yaş metrikleri; eşik aşımında uyarı |

---

## 7. Geri Dönüş Planı

| Adım | Geri dönüş | Risk |
|---|---|---|
| S1 event loop | Kod sürümü geri alınır; davranışsal değişiklik yok | Düşük |
| S2 Redis limit | `RATE_LIMIT_STORAGE_URI` boşaltılır → bellek moduna döner | Düşük — Redis düşerse limit **fail-open** mu **fail-closed** mu olacağı **önceden karara bağlanmalıdır** |
| S3 çoklu worker | `--workers 1`'e dönülür | Düşük — ancak PG'ye bağımlı olduğu için PG geri dönüşüyle birlikte düşünülmeli |
| S4 kuyruk | `BackgroundTasks`'a geri dönülür; kuyrukta bekleyen işler **elle drenaj** edilmelidir | Orta |
| S5 durum ayrıştırma | Yerel dosya moduna dönüş; Chroma/medya verisinin geri kopyalanması gerekir | **Yüksek** — aşamalı ve çift-okuma ile yapılmalı |
| S6 zamanlanmış işler | Zamanlayıcı kapatılır, elle çalıştırmaya dönülür | Düşük |
| S7 LLM dayanıklılığı | Devre kesici kapatılabilir (bayrak) | Düşük |

**Karara bağlanması gereken:** Redis erişilemez olduğunda rate limit davranışı. Sağlık verisi işleyen bir sistemde **fail-closed** (istekleri reddet) güvenlik açısından doğru, kullanılabilirlik açısından maliyetlidir. Öneri: kritik yazma endpoint'lerinde fail-closed, okuma endpoint'lerinde düşük bir yerel yedek limitle fail-open.

---

## 8. İlk Uygulanacak Görevler

Aşağıdakiler **PostgreSQL geçişini beklemez** ve en yüksek kazanç/maliyet oranına sahiptir.

| # | Görev | Neden önce | Efor |
|:--:|---|---|:--:|
| 1 | **PBKDF2'yi `run_in_threadpool`'a al** (login + register) | Tek satırlık değişiklikle en büyük event loop riski (A1) kapanır | 0,25 AG |
| 2 | **Limitsiz 29 endpoint'in envanteri ve limit tasarımı** (yalnızca doküman) | Kapsam kararı kodun önünde gitmeli | 0,5 AG |
| 3 | **Auth limitlerini hesap+IP karma anahtara çevirme kararı** | NAT arkasındaki kullanıcıların birbirini kilitlemesi mobilde kritikleşir | 0,25 AG |
| 4 | **LLM çağrılarına timeout + üstel geri çekilme** | Tek worker'da askıda kalan çağrı doğrudan kesinti demek | 1 AG |
| 5 | **`healthcheckPath`'i `/live` → `/ready`** yapma kararı | Bozuk bağımlılıkla deploy'un yeşil görünmesini engeller | 0,25 AG |
| 6 | **Retention işinin zamanlanması** (sağlayıcı cron ile, `--apply` onaylı pencerede) | KVKK yükümlülüğü elle çalıştırmaya bağlı kalmamalı | 0,5 AG |
| 7 | **Kuyruk teknolojisi seçimi** (RQ vs Celery) — karar dokümanı | S4'ün ön koşulu | 0,5 AG |
| 8 | **Redis fail-open/fail-closed politikası** kararı | S2 uygulanmadan netleşmeli | 0,25 AG |

> **Bu doküman uygulama içermez.** 1, 4, 5, 6 numaralı maddeler kod/yapılandırma değişikliği gerektirir ve ayrı onaya tabidir.
