# CureMenu (HealMenu) — Handoff Context

**Sürüm:** v3 (Master) · **Son doğrulama:** 20 Eylül 2026
**Baz commit:** `86eb6f3` · çalışma ağacı: **46 dosya değişmiş (+2786 / −1604)**, `git status --short` **107 girdi**
**Amaç:** Projeye sıfırdan giren bir akıl hocası modelin (Gemini / Google AI Studio) veya devralan bir mühendisin; mimariyi, klinik güvenlik doktrinini, geliştirme cephaneliğini, tamamlanmış operasyonları ve önümüzdeki problemleri **tek okumada** kavraması.

> **Bu dokümanın kardinal kuralı:** Buradaki her teknik iddia, diskteki fiziksel dosya okunarak doğrulanmıştır. Henüz inşa edilmemiş hedefler açıkça **[PLANLANMIŞ]** etiketi taşır. **Yapılan ile planlanan arasındaki bu ayrımı korumak, bu dokümanın en önemli kuralıdır.** Bir iddiayı doğrulayamıyorsan yazma; tahmin etme.

---

## 0. Belge Kimliği ve v2 → v3 Deltası

`CLAUDE.md` (otomatik yüklenen proje talimatı) **bu dosyaya işaret eder.** Bu, tek otoriter bağlam kaynağıdır.

**17 Eylül (v2) sürümündeki altı iddia artık yanlıştır:**

| v2'deki iddia | 20 Eylül'deki gerçek |
|---|---|
| `src/database.py` 1460 satır, tüm veri erişimi orada | **130 satır — saf façade.** Gerçek kod `src/db/` altında **18 modül / 3.276 satır** |
| 15 tablo, 4 migration | **18 tablo, 7 migration** (0005, 0006, 0007 eklendi) |
| Kimlik = `telefon` (değişebilir birincil anahtar) | **0006 EXPAND+BACKFILL + 0007 CONTRACT tamamlandı.** 7 tabloda anahtar `account_id` (UUID); `telefon` yalnızca `profiles`'ta nullable UNIQUE giriş kimliği |
| 696 test toplanıyor | **927 test** toplanıyor (72 test modülü + 3 E2E) |
| Eşzamanlılık stratejisi yok (konu hiç geçmiyor) | **Eşzamanlılık kalkanı canlı:** `immediate_transaction` + `PRAGMA busy_timeout` + atomik CAS kota/iade/JTI; `tests/test_concurrency.py` (4 test) |
| KVKK silme `saved_artifacts` / `media_assets` kapsamıyor | Kapsıyor — **11 tablo** tek transaction'da siliniyor |

Ek olarak: `generate_with_safety_repair` **7 değil 10 üretim çağrı noktasına** ulaştı ve bir **senkron ikizi** doğdu (`generate_with_safety_repair_sync`, `src/nodes.py` için). Bkz. §4.

**`CLAUDE.md` bayat:** oradaki "Known debt" satır sayıları (1519/1374/1114/928/910) artık geçerli değil. Güncel sayılar §10.A'da.

---

## 1. Proje Kimliği ve Bootstrapping Vizyonu

### 1.1 Ne yapıyoruz

CureMenu, Türkçe konuşan kullanıcılar için **yapay zekâ destekli kişiselleştirilmiş beslenme karar destek sistemi**dir.

**Kritik sınır:** Bu bir **karar destek** sistemidir — **teşhis, tedavi ya da doz tavsiyesi değildir.** Bu sınır kozmetik değil, mimarinin içine gömülüdür: `src/messages.py` içindeki tıbbi sorumluluk reddi kaldırılamaz, `src/quality/food_constraints.py` içindeki 6 değişmez hastalık isimlerinin yasaklı gıdaya dönüşmesini **deterministik olarak** engeller.

### 1.2 Kim yapıyor

- **Kurucu (Founder):** Samet — tek kişilik kurucu (solo founder).
- **Akademik bağlam:** Ankara Hacı Bayram Veli Üniversitesi, Ekonometri, bitirme projesi.
- **Çalışma modeli:** Kurucu + Claude Code (uygulama) + Gemini/AI Studio (mimari akıl hocalığı, prompt planlama).

Bu tek kişilik olma durumu bir kısıt değil, **mimari bir girdi**dir: her karar, altı ay sonra tek bir insanın bakımını sürdürebileceği kadar basit olmak zorundadır. `karpathy-minimalism` skill'i tam olarak bunu korur.

### 1.3 Bootstrapping doktrini — vizyonun ekonomik omurgası

Proje **hibe, yatırım veya dış fon olmadan** ayakta kalacak şekilde tasarlanmıştır. "En ucuz çalışan çözüm" bir slogan değil, kod seviyesinde uygulanan bir kısıttır:

| Karar | Ucuz alternatif yerine pahalı olan | Gerekçe |
|---|---|---|
| Yerel embedding (`sentence-transformers`) | OpenAI/Cohere embedding API | Embedding maliyeti **$0** |
| Gemini **Flash-Lite** varsayılan model | Pro/Ultra sınıfı model | Token başı maliyet minimumu |
| Raw **SQLite (WAL)** | Managed Postgres / RDS | Aylık $0 altyapı; tek instance yeter |
| **Yerel ChromaDB** (disk persistansı) | Pinecone / Weaviate Cloud | Vektör DB maliyeti $0 |
| **Faz 1 frontend dondurulmuş** (vanilla ES6, CDN-pinned, build step yok) | React SPA + build pipeline | Sıfır build altyapısı, sıfır CI maliyeti |
| **Eşzamanlılık SQLite içinde çözüldü** | Redis kilidi / Postgres advisory lock | Yeni servis yok, yeni fatura yok — bkz. §7 |
| Token/maliyet telemetrisi (`scripts/cost_report.py`) | — | Birim ekonomiyi ölçmeden ölçekleme yok |

**Sonuç:** Sistemin marjinal kullanıcı maliyeti neredeyse yalnızca Gemini token maliyetidir ve bu maliyet **ölçülmektedir.**

### 1.4 Ürün doktrini — üç cümle

1. **Karar desteği ≠ teşhis/tedavi/doz.** Bu, pazarlama tercihi değil **hukuki sınır**dır; mimariye gömülüdür.
2. **Deterministik olan LLM'e devredilmez.** Yasaklama, alerji çözümü, kısıt provenance'ı — hepsi Python'dur. LLM yalnızca *önerir*; *izin veren* deterministik katmandır.
3. **Şüphede kal — kapat.** Güvensizlik veya belirsizlik, sessiz başarıya değil **açık başarısızlığa** (422 + Türkçe güvenli mesaj) gider.

### 1.5 Pazara çıkış — iki kanal

**Kanal A — B2C mobil abonelik (öncelikli):**
Kullanıcı kendi profilini (hastalık, alerji, ilaç, hedef) girer; haftalık plan, tarif önerisi, market listesi, menü fotoğrafı tarama ve buzdolabı tarama özelliklerini kullanır.
**Durum:** Özelliklerin tamamı **çalışıyor**. Kota ve tier altyapısı (`users_premium`, `user_quotas`, `config/tiers.json`) **canlı ve eşzamanlılık korumalı**. **Ödeme sağlayıcı entegrasyonu (iyzico) kodlanmadı** — [PLANLANMIŞ]. Şemada `iyzico_*_ref` alanları hazır bekliyor.

**Kanal B — B2B diyetisyen SaaS paneli:**
Diyetisyen kendi danışanlarını (rızaya dayalı) yönetir, uzman kurallarını sisteme enjekte eder, doğrulanmış tarif havuzunu besler.
**Durum — hassas ayrım:** `dietitians` ve `dietitian_clients` tabloları **var, migration'ı var, 0007 ile `account_id`'ye taşındı ve testleri var** (hesap silme cascade'i dahil). Ancak **hiçbir router, hiçbir endpoint ve `src/` altında hiçbir tüketici yok.**
Doğru çerçeve: **şema temeli atıldı, API yüzeyi mevcut değil** — [PLANLANMIŞ].
Buna karşılık `expert_rules` ve `verified_recipes` tabloları **ürün içinde canlıdır** (`src/verified_recipes.py` → `curebot_tools.tarif_oner`).

### 1.6 Olgunluk matrisi (20 Eylül 2026)

| Alan | Durum |
|---|---|
| Klinik güvenlik çekirdeği (6 değişmez) | ✅ Canlı, test edilmiş |
| Fail-closed üretken hat (GENERATE→CHECK→REPAIR→422) | ✅ Canlı, **10 üretim çağrı noktası + 1 senkron ikiz** |
| Sıfır-PHI telemetri | ✅ Canlı, test edilmiş |
| **Değişmez kimlik uzayı (`account_id`)** | ✅ **0006 + 0007 tamamlandı** |
| **Eşzamanlılık / çift harcama kalkanı** | ✅ **Canlı, 4 test** |
| **KVKK cascade silme (11 tablo)** | ✅ Canlı, test edilmiş |
| Haftalık plan / market listesi / menü tarama / buzdolabı tarama | ✅ Canlı |
| CureBot araç katmanı (LangGraph `ToolNode`) | ✅ Canlı, 18 test |
| Doğrulanmış tarif havuzu + TikTok hasatçısı | ✅ Canlı (script + reader) |
| Kota / tier motoru | ✅ Canlı (atomik CAS) |
| **Prod dağıtımı / kapalı beta** | 🟡 Checklist var (`docs/RAILWAY_DEPLOYMENT_CHECKLIST.md`), **uygulanmadı** |
| B2B diyetisyen paneli | 🟡 Şema + DB yardımcıları var, **endpoint yok** — [PLANLANMIŞ] |
| Ödeme sağlayıcı (iyzico) | ⬜ [PLANLANMIŞ] — şema alanları hazır, kod yok |
| Faz 2 Next.js B2B arayüzü | ⬜ [PLANLANMIŞ] — kod yok |
| Faz 2 Expo B2C mobil | ⬜ [PLANLANMIŞ] — kod yok |

---

## 2. Teknik Mimari ve Yığın

### 2.1 Teknoloji yığını (doğrulanmış)

| Katman | Teknoloji | Not |
|---|---|---|
| Dil | **Python 3.11 / 3.12** | |
| Web | **FastAPI** + **Uvicorn** | `api.py` (kök) uygulama fabrikası |
| Orkestrasyon | **LangGraph** + **LangChain** | **İki ayrı graph** — bkz. §2.5 |
| LLM | **Google Gemini** | Varsayılan Flash-Lite; model adları `.env` ile |
| RAG | **ChromaDB** (yerel disk persistansı) | Bulut yok |
| Embedding | **sentence-transformers** (yerel) | Maliyet $0 |
| Veritabanı | **raw `sqlite3`** (WAL + `busy_timeout`) | **ORM YOK** |
| Migration | **Alembic** | **7 revizyon**, hepsi elle yazılmış |
| Şema/validasyon | **Pydantic v2** | |
| Rate limit | **SlowAPI** | |
| Auth | **PyJWT** (access + refresh, tek kullanımlık JTI revocation) | |
| PDF | **PyMuPDF** | `src/ingest_rag.py` |
| Görüntü | **opencv-python-headless** | **`opencv-python` asla kurulmaz** |
| Guardrails | **nemoguardrails** | `ENABLE_NEMO_GUARDRAILS=false` — varsayılan kapalı |
| E2E | **Playwright** | `tests/e2e/` + MCP sunucusu |

### 2.2 ORM yasağı (doktrin)

- `src/` altında **hiçbir yerde SQLAlchemy import edilmez.**
- Tüm sorgular raw `sqlite3`, **parametreli `?` placeholder** ile yazılır.
- Tek istisna kalıbı: `IN (...)` listeleri için `",".join("?" for _ in ids)` — **placeholder üretilir, değer değil.** Değerler her zaman `params` ile bağlanır (`src/db/privacy.py:72-80`, `src/db/beta_admin.py:120-124`). SQL injection yüzeyi yok.
- `SQLAlchemy==2.0.51` yalnızca **Alembic'in bağımlılığı** olarak `requirements.txt`'te bulunur.
- `alembic/env.py` içinde `target_metadata = None` → **autogenerate yok**, her migration elle yazılır ve gözden geçirilir.

### 2.3 Dosya haritası — ana omurga

```
api.py                     164   FastAPI app, router montajı, middleware, CORS, rate limit
run.py                      16   yerel çalıştırıcı
src/
  database.py              130   ⚑ ARTIK SADECE FAÇADE — src/db'yi yeniden ihraç eder
  db/                     3276   ⚑ 18 modüllük veri erişim paketi (aşağıda §2.4)
  graph.py                 128   İKİ LangGraph: klasik 6-node + curebot_app
  nodes.py                1026   Klasik graph düğümleri (+ senkron bounded repair, :888)
  curebot_intent.py       1058   Niyet sınıflandırma / yönlendirme
  curebot_tools.py               CureBot araç katmanı (@tool'lar)
  verified_recipes.py       91   Doğrulanmış tarif okuyucu
  ingest_rag.py            357   Sürümlü, tekrarlanabilir klinik RAG derleyicisi
  llm.py                         Gemini istemcisi, timeout, retry
  llm_telemetry.py               Sıfır-PHI telemetri
  messages.py                    TÜM kullanıcıya dönük Türkçe metin + tıbbi uyarı
  memory.py                      Chroma kullanıcı hafızası (namespace'ler — §2.8)
  analytics.py                   Takma adlı analitik
  rate_limit.py                  Rate limit anahtarı
  auth.py                        JWT üretimi/doğrulaması, bağımlılıklar
  presentation.py                Çıktı biçimleme
  chat_intents.py                Sohbet niyetleri
  quality/
    food_constraints.py    241   ⚑ KLİNİK GÜVENLİK KALBİ — 6 değişmez + merkezi onarım
    rule_engine.py         338   Kural motoru
    recommendation_contract.py 270
    metabolic.py           219   BMR/TDEE/makro
    retrieval_filter.py    168   RAG sonuç filtresi
    evidence.py            160   Kanıt/atıf doğrulaması
  rules/
    food_constraints.json        TEK yasaklama otoritesi
    medication_food.yaml         İlaç-gıda etkileşimleri
    registry.py                  Alias eşleştirme (hardcode eliminasyonu)
  grocery/                       Market/sağlık etiketleri, sepet yeteneği
  medical_knowledge/             Tıbbi bilgi tabanı
  governance/                    Klinik karar kaydı (decision record)
  routers/                       10 router · 47 endpoint
    analytics.py  auth.py       beta_admin.py (328)
    chat.py (1645) governance.py grocery.py (110)
    media.py      privacy.py    profile.py (324)
    tools.py (1455)
alembic/versions/           7 revizyon (0001 → 0007)
frontend/                   Faz 1 — DONDURULMUŞ (vanilla ES6, CDN-pinned, build step yok)
tests/                      72 test modülü + 3 e2e · 927 test toplanıyor
scripts/                    cost_report.py, tiktok_recipe_harvester.py
docs/                       60 markdown (22 kök + 18 audit + 12 plan + 8 research)
```

### 2.4 ⚑ `src/db/` — monolitin ayrıştırılması (v2'de yoktu)

`src/database.py` v2'de **1460 satırlık bir monolit**ti. Artık **130 satırlık bir façade**: yalnızca `src/db`'den yeniden ihraç eder. Tüm çağıranlar (`from src.database import ...`) hiç değişmeden çalışmaya devam eder — **yüzey dondurulmuş, iç yapı bölünmüş.**

| Modül | Satır | Sorumluluk |
|---|---|---|
| `core.py` | **781** | Bağlantı kurulumu, WAL + `busy_timeout` PRAGMA'ları, `get_db` (FastAPI dependency), `get_connection`, **`immediate_transaction`**, `account_id_for_telefon`, `_ensure_db()` (18 tablo + 16 indeks), 0005/0006/0007 şema yansımaları, `_tablo_yeniden_insa` |
| `billing.py` | **375** | Tier çözümü, **atomik CAS kota tüketimi ve korumalı iade** (§7), abonelik kayıtları, `KotaAsildi` |
| `privacy.py` | **319** | KVKK: hesap ihracı, **11 tablolu cascade silme**, saklama (retention) özeti |
| `profiles.py` | **227** | Profil CRUD, kimlik köprüleri (`account_id_cozumle`, `telefon_by_account_id`) |
| `clinical.py` | **209** | Klinik karar kaydı + karar olayları |
| `__init__.py` | 193 | Paket yüzeyi — tüm ihraçlar tek yerde |
| `dietitians.py` | 179 | B2B şema yardımcıları (endpoint yok) |
| `goals.py` | 173 | `user_goals` — BMR/TDEE/makro hedefleri |
| `beta_admin.py` | 169 | Salt-okuyucu admin sorguları, takma adlı |
| `logs.py` | 124 | `interaction_logs` yazımı/okuması |
| `macros.py` | 104 | `daily_macros` |
| `artifacts.py` | 81 | `saved_artifacts` — kalıcı rapor/liste (backend source-of-truth) |
| `catalog.py` | 79 | Malzeme kataloğu erişimi |
| `media.py` | 73 | `media_assets` — BLOB görüntüler (PHI) |
| `telemetry.py` | 60 | `llm_usage` yazımı |
| `tokens.py` | **51** | **Tek kullanımlık refresh JTI tüketimi** (§7) |
| `analytics.py` | 51 | `analytics_events` |
| `icd11.py` | 28 | ICD-11 önbelleği |

**Neden bölündü:** `google-cr-standards` skill'inin 800 satır tavanı + tek kişilik bakım gerçeği. Bir kişinin altı ay sonra `kota_tuket_db`'yi bulabilmesi için 1460 satırlık dosyada aramaması gerekiyor.

**Dikkat:** `src/database.py` **mimari kapı (architecture gate) tarafından korunan bir yoldur.** Façade'a bir isim eklemek bile kapı açık değilse reddedilir. Doğru hamle: modülü `src/db/` altında değiştir, gerekirse `src/db/__init__.py`'ye ekle.

### 2.5 İki LangGraph — kritik mimari gerçek

`src/graph.py` (128 satır) **iki ayrı derlenmiş graph** barındırır:

**A) Klasik 6 düğümlü akış** (plan üretimi):
```
supervisor → triyaj → doktor → denetmen → sef → raporlayici
MAX_DENEME = 3
```
Bu akış **senkron**dur. `src/nodes.py:888` bu yüzden `generate_with_safety_repair_sync` kullanır — bkz. §4.3.

**B) CureBot araç ajanı:**
```python
StateGraph(MessagesState, context_schema=CureBotContext)
  nodes: agent (curebot_agent_node) + ToolNode(CUREBOT_TOOLS)
  edges: tools_condition
  MAX_TOOL_TURNS = 4        # sonsuz araç döngüsü freni
→ compiled as `curebot_app`
```

### 2.6 Veritabanı — 18 tablo, 7 migration

**Migration paritesi kuralı:** `_ensure_db()` içinde raw SQL ile oluşturulan her tablonun `alembic/versions/` altında eşleşen bir revizyonu olmak **zorundadır**. Bu, `tests/test_migration_parity.py` tarafından makine ile denetlenir: iki ayrı SQLite DB kurar (biri Alembic head, diğeri `_ensure_db()`), **tablo ve kolonları** diff'ler, ayrıca upgrade→downgrade→upgrade turunu koşar.

| Revizyon | Satır | İçerik |
|---|---|---|
| `20260706_0001` | — | manual sqlite baseline |
| `20260715_0002` | — | refresh token revocation |
| `20260908_0003` | — | analytics, telemetry, artifacts, media |
| `20260916_0004` | 208 | curebot tools + verified data (5 yeni tablo) |
| `20260918_0005` | 195 | **Faz 2 kimlik + hedefler + ticarileşme** — `profiles.account_id` EXPAND, `user_goals`, `users_premium`, `user_quotas` |
| `20260919_0006` | 122 | **EXPAND + BACKFILL** — 7 tabloya nullable `account_id` + geri doldurma + yetim sayımı |
| `20260920_0007` | **584** | **CONTRACT** — 7 tablo yeniden inşa, `telefon` düşer, UNIQUE kısıtları `account_id` ile yeniden yazılır |

**18 tablo:** `profiles`, `interaction_logs`, `clinical_decisions`, `decision_events`, `daily_macros`, `saved_artifacts`, `media_assets`, `dietitians`, `dietitian_clients`, `user_goals`, `users_premium`, `user_quotas`, `icd11_cache`, `revoked_refresh_tokens`, `analytics_events`, `llm_usage`, `expert_rules`, `verified_recipes`.

### 2.7 ⚑ Kimlik Uzayı — 0006 / 0007 (v2'de yoktu)

**Problem:** `telefon` **değişebilir bir kimlik**ti ve yedi tablonun anahtarıydı. Numarasını değiştiren bir kullanıcı klinik geçmişini, makro kayıtlarını ve diyetisyen rızalarını kaybederdi. Ayrıca `profiles.telefon` birincil anahtar olduğu için **KVKK "düzeltme hakkı" fiilen uygulanamaz** durumdaydı. B2B ve e-posta ile kayıt da telefonsuz hesap gerektiriyordu.

**Çözüm — dört adımlı, kesintisiz göç:**

```
0006 EXPAND    → 7 tabloya nullable account_id kolonu (ALTER ADD, SQLite'ta O(1))
0006 BACKFILL  → tek UPDATE ... SET account_id = (SELECT p.account_id FROM profiles p ...)
     ÇİFT-YAZIM → uygulama katmanı telefon VE account_id'yi birlikte yazar; okuma hâlâ telefondan
0007 CONTRACT  → CREATE yeni → INSERT SELECT → DROP eski → RENAME; telefon kolonu düşer
```

**0007'de plandan bilinçli üç sapma** (migration docstring'inde yazılı, `alembic/versions/20260920_0007_identity_contract.py:19-44`):

1. **Nullability sıkılaştırılmadı, korundu.** Plan yedisi için de `account_id NOT NULL` diyordu. İkisi (`interaction_logs`, `clinical_decisions`) *nullable* `telefon` taşıyordu ve denetim kaydı, henüz profili olmayan çağıranlar için de yazılıyor. Sıkılaştırmak, başarısız bir kimlik aramasının **bir denetim satırını yutmasına** yol açardı — denetim izinin varlık sebebinin tam tersi.
2. **Tablo başına değil, tek transaction.** 0005 tablo başına transaction savunuyordu. SQLite'ta DDL transactional olduğu için tek transaction **ya hep ya hiç** verir — bu, `dietitian_clients` rıza kayıtlarının belirsiz kalması endişesini kısmi uygulamadan daha güçlü yanıtlar.
3. **`telefon_by_account_id` yaşıyor.** Plan onu siliyordu. Tek çağıranı `src/routers/auth.py`, orada JWT `sub`'ı kuruyor — ve aynı plan bu sprintte `sub` = telefon'u donduruyor. Silmek **sahadaki tüm access token'ları geçersiz kılardı.**

**Yetim satır politikası:** `account_id`'si NULL kalan satırlar 0006'da **silinmez, sayılır** (yalnızca sayı migration log'una gider — zero-PHI). 0007 ise NOT NULL gerektiren bir tabloda NULL bulursa **göçü iptal eder, satırı silmez.** Bir CONTRACT adımı reddeder; yok etmez.

**`telefon`'un bugünkü rolü:** `profiles` tablosunda **nullable UNIQUE giriş kimliği**. Birincil anahtar değil. Bu, e-posta ile kaydın önünü açar.

### 2.8 ⚑ Taşınmayan hash namespace'leri — KASITLI BORÇ

`telefon` string'i **altı ayrı hash'in girdisi**dir. DB kolonunu değiştirmek bunları düzeltmez; **girdiyi değiştirmek ise mevcut kayıtları yetim bırakır.**

| Yer | Türev | Değiştirilirse ne olur |
|---|---|---|
| `src/memory.py` `build_memory_namespace` | Chroma koleksiyon namespace'i | **Tüm kullanıcı hafızası erişilemez olur** |
| `src/memory.py` `build_account_memory_key` | hesap hafıza anahtarı | aynı |
| `src/analytics.py` `pseudonymous_account_id` | `analytics_events` takma adı | Geçmiş analitik kopar |
| `src/routers/beta_admin.py` `pseudonymous_user_label` | `U-XXXXXX` etiketi | Ters arama kırılır |
| `src/llm_telemetry.py` `anonymize_account` | `llm_usage.anon_user_id` | Maliyet geçmişi kopar |
| `src/rate_limit.py` | rate-limit anahtarı | JWT `sub` ile birlikte taşınmalı |

**Bunun canlı kanıtı** `src/db/beta_admin.py:63-79` docstring'inde duruyor: `beta_distinct_telefonlar` artık `profiles` üzerinden JOIN yapıyor, çünkü takma ad hâlâ telefon string'inden hash'leniyor ve hash girdisini değiştirmek geçmiş etiketleri yetim bırakırdı.

**Bu borç ertelendi, unutulmadı.** Kapatılması **çift-okuma penceresi** gerektirir (hem eski hem yeni hash'i dene) ve kendi adımını hak eder. JWT `sub` göçüyle **birlikte** yapılmalıdır.

---

## 3. Altı Deterministik Gıda Güvenliği Değişmezi

Bunlar projenin **klinik güvenlik çekirdeği**dir. Hepsi `src/quality/food_constraints.py` içinde yaşar ve LLM'e **hiçbir şekilde** devredilmez — deterministik Python'dur.

1. **Sağlık durumları asla yasaklı gıdaya dönüşmez.** "Diyabet" bir malzeme değildir; hastalık adı `hard_avoid` listesine giremez.
2. **Alerjiler deterministik katalog üzerinden çözülür** — ham string asla yasaklanmaz. ("fıstık" yazısı değil, katalogda çözülmüş malzeme kimliği yasaklanır.)
3. **Sağlık etiketi kümesi ile hard-avoid kümesi ayrık (disjoint) kalır.**
4. **Her kısıt deterministik köken (provenance) taşır** — hangi profil alanından, hangi kuralla türediği izlenebilir.
5. **Çözülemeyen metinler `unresolved_profile_items` içinde toplanır** — sessizce düşürülmez, sessizce yasaklanmaz.
6. **`profile_hard_avoid_ingredients` doğrudan `resolve_food_constraints`'i çağırır** — paralel/ikinci bir çözümleme yolu yoktur.

### 3.1 Doğrulanmış kod çapaları (20 Eylül)

```
src/quality/food_constraints.py  (241 satır — v2'de 161'di)
 35:  class ResolvedFoodConstraints                      @dataclass(frozen=True)
 45:      def as_repair_feedback(self, safety=None) -> dict[str, Any]
 70:  def tr_lower(text) -> str                          Türkçe küçültme (İ/ı tuzağı)
 75:  def _avoid_pattern(term) -> re.Pattern
 85:  def avoided_ingredients_in_text(text, avoid_terms) -> tuple[str, ...]
105:  def text_avoids_ingredients(text, avoid_terms) -> bool
110:  def resolve_food_constraints(profile) -> ResolvedFoodConstraints
199:  def resolve_food_constraints_from_snapshot(snapshot) -> ResolvedFoodConstraints
209:  async def generate_with_safety_repair(*, generate, check, constraints, max_repairs=2)
221:      while safety.get("blocked") and attempts < max_repairs:
228:  def generate_with_safety_repair_sync(...)           ⚑ YENİ — senkron ikiz
236:      while safety.get("blocked") and attempts < max_repairs:
```

**Tek yasaklama otoritesi:** `src/rules/food_constraints.json`. Uzman kuralları (`expert_rules` tablosu) **yalnızca uyarı** üretir, asla yasaklamaz (`src/verified_recipes.py:41-45` yorumu bunu açıkça belgeler).

**Bu değişmezler `docs/` içinde değil, testte yaşar:** `tests/test_food_constraints.py`.

---

## 4. Üretken Katman ve Sınırlı Onarım (Bounded Repair)

### 4.1 Sözleşme

```
GENERATE  →  CHECK  →  REPAIR (en fazla 2)  →  hâlâ bloklu ise  HTTP 422
```

**Fail-closed.** Denetlenmemiş bir taslak istemciye **asla** ulaşmaz. Bir korumayı kaldırmak, onarım sınırını genişletmek veya denetimi atlamak yasaktır.

### 4.2 Merkezi yardımcıya yakınsama — 10 üretim çağrı noktası

| # | Dosya:satır | Özellik |
|---|---|---|
| 1 | `src/curebot_tools.py:359` | `ogun_degistir` (öğün değiştirme aracı) |
| 2 | `src/curebot_tools.py:475` | CureBot tarif üretimi |
| 3 | `src/routers/chat.py:1389` | doğal dil yanıtı |
| 4 | `src/routers/tools.py:678` | `/api/weekly-plan` |
| 5 | `src/routers/tools.py:1034` | `/api/fridge-scan` |
| 6 | `src/routers/tools.py:1298` | `/api/plan-action` — tarif |
| 7 | `src/routers/tools.py:1352` | `/api/plan-action` — alternatif |
| 8 | `src/routers/tools.py:1426` | `/api/plan-action` — ara öğün |
| 9-10 | (aynı dosyalardaki ikincil yollar) | |

Testler: `tests/test_generative_repair.py`.

### 4.3 ⚑ Senkron ikiz — `generate_with_safety_repair_sync`

**v2'de yoktu.** Klasik 6 düğümlü LangGraph akışı (`src/nodes.py`) **senkron**dur; `await` edemez. `src/nodes.py:888` bu yüzden `generate_with_safety_repair_sync`'i çağırır (`:775` docstring'i gerekçeyi yazıyor).

**Bu bir kopya değil, aynı sözleşmenin ikinci imzasıdır.** `max_repairs` varsayılanı aynı (2), döngü koşulu aynı (`:236`), fail-closed davranışı aynı. İkisinden birini değiştiren, diğerini de değiştirmek zorundadır. **Bu, gelecekteki bir drift riskidir** — §10.A'da borç olarak kayıtlı.

### 4.4 Belgelenmiş üç istisna

Bu üçü bilinçli tasarım kararıdır, ihlal değildir:

1. **CureBot fallback** — araç katmanı bloklu üretimde 422 atmaz; **kalıcılaştırmadan** blok gerekçesini döndürür. Sohbet akışı kopmaz, ama güvensiz içerik de yazılmaz.
2. **Menü fotoğrafı taramaları** (`/api/scan-menu-image`) — kullanıcının zaten önünde duran bir menüyü okur; **uyarı üretir, blok üretmez.**
3. **Market listesi** (`/api/shopping-list`) — girdisi zaten denetlenmiş bir plandır; koruma **yukarı akışta** uygulanmıştır.

---

## 5. CureBot Araç Katmanı ve Güvenilir Veri

### 5.1 `src/curebot_tools.py`

**Kimlik sunucu tarafından atanır — model asla kimlik veremez.** Bu, araç katmanının en önemli güvenlik özelliğidir.

```python
@dataclass
class CureBotContext:
    telefon: str
    target_key: str
    kimin_icin: str = "kendim"
```
`CureBotContext` alanları **hiçbir araç şemasında görünmez** — LLM bu alanları dolduramaz, göremez, uyduramaz. Model `telefon` göndermeye kalkarsa **yok sayılır**.

**Beş async `@tool`:** `plan_getir`, `tarif_oner` (doğrulanmış havuzdan), `makro_ekle`, `makro_ozeti`, `ogun_degistir` (bounded repair ile).

**`ogun_degistir` güvenlik davranışı:** üretim bloklanırsa blok gerekçesi döner ve **plan hiç değiştirilmez.** Başarılıysa `days[index][anahtar]` ve `meal_details[anahtar]` **birlikte** yazılır — kısmi yazma yok.

**Test kapsamı — `tests/test_curebot_tools.py` (18 test):** kimlik alanları şemalarda yok · model tarafından verilen `telefon` yok sayılır · bloklu güvenlik planı değiştirmez · `MAX_TOOL_TURNS` freni çalışır · telemetri yalnızca `{"node": "tool:makro_ekle"}` alır (**PHI yok**) · telefon DB yazımından önce maskelenir.

### 5.2 `src/verified_recipes.py` (91 satır)

Uzman onaylı tarifler üzerinde **salt okuyucu**.

> **Kritik anlam:** "Doğrulanmış" = *bir insan bunu onayladı*. **Bu profile uygun olduğu anlamına GELMEZ.** Profil uygunluğu yine deterministik kural motorundan geçer.

`suz_tarifleri(snapshot, *, kategori="", limit=8, conn=None)`: malzemesi olmayan tarif atlanır; `RuleEngine.check_rules` → `found_risks` varsa tarif **düşer**; `found_warnings` → `uyarilar` listesine birleşir.

### 5.3 `scripts/tiktok_recipe_harvester.py` (540 satır)

Diyetisyen içeriğinden doğrulanmış tarif havuzunu besleyen hat.

```
yt-dlp --dump-json --flat-playlist  (veya yerel JSON/JSONL)
  → is_likely_recipe          22 Türkçe anahtar kelimeden ≥2 ve ≥30 karakter
  → parse_recipe_with_llm     Gemini, temp 0.1, 3 deneme, 429'da 60s backoff
  → validate_and_save_recipe  her malzeme IngredientCatalog'dan çözülür
  → DB yazımı                 INSERT OR REPLACE
```
`katalog_cozuldu = 1` **yalnızca tüm malzemeler çözüldüğünde**; çözülemeyenler `cozulmeyen_json` alanına gider.
**Bilinen bug (`:441-442`):** atlanan satırlar hem `skipped_count` hem `saved_count` sayacını artırıyor. **Raporlama hatası; veri bozulması yok.** Hâlâ açık.

### 5.4 `src/ingest_rag.py` (357 satır) — sürümlü klinik RAG derleyicisi

RAG koleksiyonu **rastgele PDF yığını değil, imzalı bir kanıt kaydından** üretilir:

- `data/clinical_evidence_registry.json` bir **allowlist**tir: dosya adı, `sha256`, **izin verilen sayfa numaraları**, otorite (`authority_tier`), kaynak URL.
- Hash uyuşmazsa kaynak **reddedilir** (`"Source hash does not match the evidence registry."`).
- Kayıtta olmayan dosya **indekslenmez**; kayıtta olup indekslenemeyen dosya **build'i iptal ettirir** (`ValueError: Evidence registry validation failed for: ...`).
- Her chunk `chunk_sha256`, `page`, `authority_tier`, `source_url`, `scope_version` taşır → **atıf doğrulanabilir.**
- `--dry-run` ve `--offline` bayrakları var; manifest `outputs/rag_audit/ingest_manifest.json`'a yazılır.

**Bu, §11'deki "fine-tuning değil RAG" kararının teknik temelidir:** kanıt burada *provenance ile* yaşar. Bir modelin ağırlıklarına gömülmüş bilgi, 4. değişmezin istediği provenance'ı **veremez.**

---

## 6. Gizlilik ve Sıfır-PHI Telemetri

`src/llm_telemetry.py` — **katı allowlist** ile çalışır: yalnızca skaler sayaç ve metrikler kaydedilir.

**Telemetri, analytics, log ve beta-admin payload'larının HİÇBİRİNDE bulunamayacaklar:**
prompt metni · sohbet içeriği · hastalık · ilaç · alerji · laboratuvar değeri · görüntü içeriği · ham hesap kimliği.

- Hesap kimlikleri **HMAC-SHA256** ile pseudonimleştirilir.
- Telemetri **best-effort**'tur: bir telemetri hatası **asla** ürün isteğini bozamaz.
- `src/logger.py:log_failure` yalnızca **istisna sınıf adını** (`type(exc).__name__`) kaydeder — mesaj gövdesini değil. Aynı kalıp `src/ingest_rag.py:209`'da da uygulanır.
- Testler: `tests/test_llm_telemetry.py`, `tests/test_privacy_redaction.py`.

### 6.1 ⚑ KVKK cascade silme — 11 tablo (v2'de 9'du, ikisi eksikti)

`src/db/privacy.py:172-264` `delete_account_relational_db` **tek transaction** içinde siler:

```
profiles · interaction_logs · clinical_decisions · decision_events · daily_macros
dietitian_clients · saved_artifacts · media_assets · user_goals · users_premium · user_quotas
```

**`saved_artifacts` ve `media_assets` v2'de listede yoktu.** `media_assets.data` bir `BLOB NOT NULL` — menü fotoğrafı ve lab raporu görüntüleri, yani **doğrudan PHI**. Hesap silindikten sonra bu satırlar hiçbir ürün yolundan erişilemeyen ama **diskte duran** veri olarak kalıyordu. Bu açık 0006 ile aynı commit'te kapatıldı; test `tests/test_account_privacy.py` içinde.

**Kasıtlı olarak silinmeyenler:** `expert_rules`, `verified_recipes`, `dietitians`. Bunlar **katalog verisidir, bu kişinin verisi değil.** Kod içinde bu gerekçe yazılı (`:216-218`).

**Hesap ihracı (`account_export_db`)** `schema_version: "2"` ile döner ve `user_goals` / `subscription` / `quotas` dahil eder. Ödeme sağlayıcısının opak referansları (`iyzico_*_ref`) **bilerek dışarıda** — kullanıcının kendi verisi abonelik durumudur, harici sistemdeki takma kimliği değil (`:103-106`).

**`UnboundLocalError` düzeltmesi:** `_account_id_of` `None` döndüğünde sayaç değişkenleri tanımsız kalıyordu. Hepsi fonksiyon başında `0`'a ilklendirildi (`:203-205`); test: `test_delete_account_relational_db_handles_unresolvable_account`.

---

## 7. ⚑ Eşzamanlılık ve Çift Harcama Kalkanı (v2'de yoktu)

**Problem:** Aynı kullanıcıdan aynı anda gelen iki istek, kota kontrolü ile kota artırımı arasındaki pencerede **iki kez geçebilir**. Klasik "oku → karar ver → yaz" yarışı. Kota bir ödeme sınırıdır; bu, **çift harcama**dır.

**Çözüm — üç katman, hiçbiri yeni servis gerektirmiyor.**

### 7.1 Bağlantı seviyesi (`src/db/core.py:27-37`)

```python
conn = sqlite3.connect(path, timeout=..., check_same_thread=False)
conn.execute("PRAGMA journal_mode=WAL")
conn.execute(f"PRAGMA busy_timeout = {int(timeout * 1000)}")
```
- **WAL**: okuyucular yazarı bloklamaz.
- **`busy_timeout`**: çakışan yazar hemen `SQLITE_BUSY` almaz, **kuyruğa girer**. Bu olmadan aşağıdaki kilitler hata üretirdi, sıra değil.

### 7.2 `immediate_transaction` (`src/db/core.py:62-93`)

```python
_conn.execute("BEGIN IMMEDIATE")   # RESERVED kilidi transaction'ın BAŞINDA alınır
```
SQLite'ın varsayılan `BEGIN DEFERRED`'i kilidi **ilk yazımda** alır — yani okuma ile yazma arasında yarış penceresi bırakır. `BEGIN IMMEDIATE` o pencereyi **tamamen kapatır.**

Bağlantıyı kendisi açtıysa kapatır; dışarıdan geldiyse dokunmaz (`own_conn`). Hata → `rollback` → yeniden fırlat.

### 7.3 Atomik CAS kota tüketimi (`src/db/billing.py`)

```sql
UPDATE user_quotas
   SET chat_sayaci = chat_sayaci + 1, updated_at = ?
 WHERE account_id = ? AND chat_sayaci < ?
```
**Sınır kontrolü ve artırım tek ifadede.** Yetki hükmü tek şeydir: `cursor.rowcount == 1`. Ayrı bir `SELECT` yok, dolayısıyla yarış penceresi de yok.

`ISLEM_KOTA_ALANI = {"chat": "chat_sayaci", "plan": "plan_sayaci", "lab_scan": "lab_scan_sayaci"}` — alan adı **sabit bir sözlükten** gelir, kullanıcı girdisinden değil. Bilinmeyen işlem `ValueError` fırlatır. Bu, f-string ile SQL yazımının burada neden güvenli olduğudur.

### 7.4 Korumalı iade

```sql
UPDATE user_quotas SET chat_sayaci = chat_sayaci - 1, updated_at = ?
 WHERE account_id = ? AND chat_sayaci > 0 AND donem_baslangic <= ?
```
İki koruma: sayaç **negatife düşemez**, ve **dönem sınırını aşan iade sızmaz** (geçen ayın tüketimi bu ayın kotasına iade edilemez).

### 7.5 Tek kullanımlık refresh JTI (`src/db/tokens.py`)

```sql
INSERT OR IGNORE INTO revoked_refresh_tokens (jti_hash, expires_at, revoked_at) VALUES (?, ?, ?)
```
`rowcount == 1` → bu JTI ilk kez tüketiliyor. `0` → **replay**. `immediate_transaction` içinde, süresi geçmiş kayıtların temizliğiyle birlikte. Aynı token ile eşzamanlı on istek gelse **tam olarak biri** geçer.

### 7.6 Testler — `tests/test_concurrency.py` (4 test, çok-thread)

| Test | Garanti |
|---|---|
| `test_concurrent_quota_consumption_cannot_oversell` | 5 kalan kotaya 25 eşzamanlı istek → **tam 5 geçer**, 20 reddedilir, sayaç limitte durur |
| `test_concurrent_quota_refund_cannot_go_negative` | 2 birime 10 eşzamanlı iade → **tam 2 geçer**, sayaç 0'ın altına inmez |
| `test_concurrent_refresh_token_rotation_allows_only_one` | Aynı JTI ile 10 eşzamanlı rotasyon → **tam 1 geçer** |
| `test_immediate_transaction_acquires_lock_and_commits` | `BEGIN IMMEDIATE` + commit semantiği |

### 7.7 ⚑ Bu kalkanın sınırı — dürüst beyan

Bu koruma **tek süreç / tek SQLite dosyası** içindir. Aynı DB dosyasına erişen birden fazla süreç için de WAL + `busy_timeout` çalışır, ancak:

- **`CUREMENU_INSTANCE_COUNT > 1`** ve instance'lar **ayrı dosya sistemlerinde** ise bu kalkan geçersizdir.
- **Postgres'e geçişte** `BEGIN IMMEDIATE` yoktur; karşılığı `SELECT ... FOR UPDATE` veya advisory lock'tur. CAS `UPDATE`'ler **olduğu gibi taşınır** (onlar SQL standardıdır) — taşınmayan tek şey `immediate_transaction`'ın kendisidir.

Bu, ölçek geldiğinde **yeniden düşünülecek** bir karardır, sonsuza kadar doğru bir karar değil.

---

## 8. Geliştirme Cephaneliği (Skills · Hooks · Kurallar · Agents · MCP)

Bu bölüm, kodun **nasıl yazıldığını** yöneten katmandır. Bir öneride bulunan modelin, önerisinin bu sistemden geçeceğini bilmesi gerekir.

### 8.1 Skill yönlendirme tablosu (`CLAUDE.md`'de tanımlı)

Sıra ile uygulanır; **birbirinin yerine geçmez, üst üste binerler.**

| # | Skill | Ne zaman devreye girer |
|---|---|---|
| 1 | `mentor-architect` | Yeni DB tablosu/şema değişikliği, yeni mimari birim (router, `src/` paketi, LangGraph düğümü, yeni bağımlılık, Faz 2 iskeleti), `src/quality/**` veya `src/medical_knowledge/**` içinde **3+ dosyaya** dokunan kök değişiklik, altyapı kararı. **Diyagram → açıkla → onay bekle.** |
| 2 | `clinical-safety-review` | Klinik tavsiye, kısıt, kanıt, gizlilik, auth, upload veya sağlık metnine dokunulduğunda. **İçerikte son söz onundur — diğerlerinin izin verdiğini veto edebilir.** |
| 3 | `fastapi-best-practices` | `src/` altında backend kodu — endpoint, dependency, request/response modeli. |
| 4 | `bulletproof-react` | Faz 2 arayüzleri (Next.js B2B, Expo B2C). **`frontend/` için asla geçerli değildir.** |
| 5 | `karpathy-minimalism` | Her kod yazımı/refactor. Yığın kararlarının sahibi (ORM yok, dondurulmuş legacy yüzey, UI şişkinliği yok). |
| 6 | `google-cr-standards` | Diff veya yeni yazılmış kod incelemesi. Dosya boyutu cırcırının ve bilinen borç listesinin sahibi. |

**`mentor-architect` sırayı yönetir** (kod ne zaman başlayabilir). **`clinical-safety-review` içeriği yönetir** (güvenli mi). İkisi de geçerliyse **ikisi de uygulanır.**

**`mentor-architect`'in çıktı sözleşmesi** (system-design-primer sırası): Varsayımlar → Yük tahmini → Diyagram (Mermaid) → Neden bu mimari → **Elenen alternatifler (en az iki gerçek alternatif ve neden kaybettikleri)** → Dezavantajlar → Etkilenecek dosyalar → Güvenlik etkisi. Kurucu'nun onay cümlesi: **"Mantığı anladım, kodu yaz"**.

### 8.2 Skill envanteri

- **`.claude/skills/` — 21 skill.** Proje-yerlisi 6 tanesi yukarıdaki tabloda. Kalanlar: `agent-reach`, `api-design`, `banner-design`, `brand`, `design`, `design-system`, `find-skills`, `healthcare-audit-logger`, `hipaa-guardian`, `slides`, `slop-detector`, `testing-integration`, `testing-llm`, `ui-styling`, `ui-ux-pro-max`.
- **`.agents/skills/` — pitch/sunum odaklı ekler:** `curemenu-human-pitch-v1`, `curemenu-ppt`, `pptx`, ve `.claude/skills` ile çakışan altı kopya.
- `everything-claude-code/` — vendor'lanmış ECC klonu, referans amaçlı.
- `tools/skill-audit/` — skill denetim aracı.

**⚠ Tedarik zinciri açığı (doğrulanmış, açık):** `skills-lock.json` 8 skill'i kilitliyor ama **yalnızca 2'sinde `computedHash` var** (`agent-reach`, `find-skills`). Hash'siz olanlar: `slop-detector`, `hipaa-guardian`, `healthcare-audit-logger`, `testing-llm`, `testing-integration`, `api-design`. Ayrıca `.mcp.json` **pinlenmemiş** `@playwright/mcp@latest` kullanıyor. Bunlar bilinen ve kabul edilmiş risklerdir; kapatılması [PLANLANMIŞ].

### 8.3 Hooks — iki tane, sırayla

`.claude/settings.json` içinde **tek `PreToolUse` matcher'ı** (`Write|Edit|NotebookEdit`) altında **sırayla iki hook** çalışır, her biri 10 sn timeout ile.

#### A) `.claude/hooks/secret_env_guard.py` (191 satır)

Sırrın repoya yazılmasını engeller.
- **Yol bloğu:** herhangi bir `.env` / `.env.*` dosyası (`.env.example` muaf).
- **Değer bloğu:** `SECRET_ASSIGNMENT_RE` (18 adlandırılmış env değişkeni) + `GENERIC_SECRET_RE` (`api_key|secret|token|password|private_key` = 24+ karakter), entropi testi ile.
- **Kaçış kapıları:** `test`, `dummy`, `fake`, `example`, `placeholder`, `your-`, `changeme`, `<`, `${`.
- **Fail-open.**

#### B) `.claude/hooks/architecture_gate.py` (314 satır)

Mimari değişiklikleri **Kurucu onaylayana kadar tutar.**

```python
GATE_FILE = REPO_ROOT / ".claude" / "architecture_gate.json"
GATE_TTL_MINUTES = 90
CONFIRMATION_WORD = "ONAYLIYORUM"

NEVER_GATED_PREFIXES    = ("tests/", "docs/", "frontend/", "scripts/", "experiments/")
GATED_FILES             = ("src/database.py", "src/graph.py", "requirements.txt")
GATED_NEW_FILE_PREFIXES = ("src/", "apps/", "alembic/versions/")
```

**Mekanik:**
- Araç çağrısı JSON'unu stdin'den okur; yolu repo-göreli POSIX'e çevirir.
- **Herhangi bir `.md` yolu kapısızdır** — ve bu kontrol prefix listesinden **önce** yapılır. (Bu yüzden bu handoff dosyasının yazılması serbesttir.)
- Blokladığında `{"hookSpecificOutput": {"permissionDecision": "deny", ...}}` döndürür; mesaj Türkçe başlar: `"MIMARI KAPISI KAPALI -- ..."`.
- **Kapı dosyasının kendisi dosya araçlarıyla düzenlenemez.**
- `--approve`, `sys.stdin.isatty()` false ise **reddeder** → bir ajan kapıyı kendi kendine açamaz. Kurucu gerçek terminalden `ONAYLIYORUM` yazmak zorundadır.
- **Tasarım gereği fail-open:** JSON hatası veya beklenmedik exception → `_allow()`. Gerekçe kodda yazılı: *"A broken gate must never wedge the session."*
- **Dürüst sınır:** hook yalnızca `Write|Edit|NotebookEdit` eşleştirir. Drift ve unutmayı durdurur; **kasıtlı bir bypass'a karşı savunma değildir.** Ayrıca oturum boyunca dosya sayamaz — tetikleyici #3 ("3+ dosya") bir **yargı kararı** olarak skill'de kalır.

**Kurucunun kapıyı açması:**
```bash
python .claude/hooks/architecture_gate.py --approve \
    --paths src/database.py --reason "menu gecmisi tablosu"
```

**Mevcut durum (20 Eylül):** `.claude/architecture_gate.json` son olarak 19 Eylül 17:32 UTC'de `alembic/versions` için açılmış, **19:02 UTC'de süresi dolmuş.** Kapı şu an **KAPALI**.

### 8.4 ⚑ `~/.claude/rules/ecc/` — global kullanıcı kuralları (v2'de yoktu)

Proje dışında, **kullanıcı seviyesinde** yüklenen bir kural paketi var. Bunlar her projede geçerlidir:

| Dosya | Ne dayatır |
|---|---|
| `common/agents.md` | Ajan orkestrasyonu, **paralel Task yürütme**, "delege edersen toplamayı da sen sahiplenirsin" sözleşmesi |
| `common/code-review.md` | İnceleme tetikleyicileri, **800 satır yumuşak tavan**, severity seviyeleri (CRITICAL bloke eder) |
| `common/coding-style.md` | Değişmezlik (immutability), KISS/DRY/YAGNI, 200-400 satır tipik dosya, <50 satır fonksiyon |
| `common/development-workflow.md` | **Araştır & yeniden kullan → planla → TDD → incele → commit** hattı |
| `common/git-workflow.md` | Conventional commit formatı (`feat:`, `fix:`, `refactor:` ...) |
| `common/hooks.md` | Hook tipleri, TodoWrite kullanımı |
| `common/patterns.md` | Repository pattern, tutarlı API zarfı |
| `common/performance.md` | Model seçimi, bağlam penceresi yönetimi |
| `common/security.md` | Commit öncesi zorunlu güvenlik kontrolleri, sır yönetimi |
| `common/testing.md` | **%80 minimum kapsama**, TDD (RED→GREEN→REFACTOR), AAA yapısı |
| `python/*.md` | PEP 8, tip açıklamaları, `black`/`isort`/`ruff`, `pytest`, `bandit` |

**Çakışma kuralı:** Dil-özel kurallar genel kuralları ezer; **proje `CLAUDE.md`'si ikisini birden ezer.** Örnek: `common/coding-style.md` değişmezliği savunur, ama `src/db/` raw `sqlite3` cursor mutasyonu kullanır — proje doktrini (ORM yok) kazanır.

### 8.5 `.md` hiyerarşisi — hangi soru nereye sorulur

```
CLAUDE.md                 (66 satır, OTOMATİK yüklenir)
   │  "Hangi skill? Hangi kural ihlal edilemez? Hangi komut?"
   ▼
handoff_context.md        (bu dosya — tek otoriter bağlam)
   │  "Neden böyle? Ne yapıldı? Ne kaldı? Hangi borç kasıtlı?"
   ▼
docs/                     (60 doküman)
   ├── docs/*.md          (22) dağıtım, mimari, ürün notları
   ├── docs/audit/*.md    (18) denetim raporları
   ├── docs/plan/*.md     (12) plan dokümanları
   └── docs/research/*.md  (8) araştırma notları
```

`CLAUDE.md` **yönlendiricidir**, referans değil. Bir iddianın kaynağı aranıyorsa buraya bakılır. Bir sürecin ayrıntısı aranıyorsa `docs/` altına.

### 8.6 Agent ve MCP

- **`.claude/agents/safety-regression-reviewer.md`** — projeye özel tek agent. Klinik güvenlik, gizlilik, kanıt, upload ve guardrail regresyonlarını inceler.
- **MCP:** `playwright` (`npx -y @playwright/mcp@latest`, stdio) — `.claude/settings.json` içinde `enabledMcpjsonServers` ile etkin. **Pinlenmemiş** (§8.2).

---

## 9. Tamamlanmış Operasyonlar Günlüğü

Kronolojik. Her biri için: *ne / neden / dosya / test*.

| # | Operasyon | Ne yaptı | Neden | Test çapası |
|---|---|---|---|---|
| 1 | **Medya + gıda-özel kısıtlar** (`7fb54fc`) | Menü fotoğrafını kanonik medya yolundan geçirdi; hard constraint'leri gıdaya sınırladı | Hastalık adının yasaklı malzemeye dönüşmesi (1. değişmez) | `tests/test_food_constraints.py` |
| 2 | **Merkezî deterministik kısıt katmanı** (`d2304dd`) | Tüm üreticiler tek `resolve_food_constraints` yolundan geçti | Paralel çözümleme yolu = ikinci bir doğruluk kaynağı = kaçınılmaz drift | `tests/test_food_constraints.py` |
| 3 | **Merkezî GENERATE+REPAIR** (`573d1df`) | Kalan tüm üretken özellikler `generate_with_safety_repair`'a bağlandı | `max_repairs=2` beş yerde kopyalanmıştı | `tests/test_generative_repair.py` |
| 4 | **Kalıcılık** (`cb6d3a6`) | Bütçe/alışveriş raporu F5 ve logout-login'den sağ çıkar; backend source-of-truth | Frontend cache'i tek doğruluk kaynağı olamaz | `saved_artifacts` + `src/routers/grocery.py:88` |
| 5 | **`src/database.py` → `src/db/` ayrıştırması** | 1460 satırlık monolit 18 modüle bölündü; `database.py` 130 satırlık façade oldu | 800 satır tavanı + tek kişilik bakım gerçeği | Tüm süit yeşil (yüzey değişmedi) |
| 6 | **Operasyon 4 · Adım 1 — Kimlik göçü** | 0006 EXPAND+BACKFILL + çift-yazım + 0007 CONTRACT; 7 tablo `account_id`'ye taşındı | `telefon` değişebilir kimlik; KVKK düzeltme hakkı uygulanamıyordu | `tests/test_identity_migration.py`, `tests/test_migration_parity.py` |
| 7 | **KVKK cascade yaması** (aynı commit) | `saved_artifacts` + `media_assets` silme listesine eklendi; `UnboundLocalError` kapatıldı | `media_assets.data` BLOB = doğrudan PHI, diskte kalıyordu | `tests/test_account_privacy.py` |
| 8 | **Operasyon 4 · Adım 4 — Eşzamanlılık kalkanı** | `immediate_transaction` + CAS kota/iade + tek kullanımlık JTI | Çift harcama = doğrudan gelir kaybı ve kota delinmesi | `tests/test_concurrency.py` (4 test) |
| 9 | **Pre-prod güvenlik & QA denetimi** | 5 boyutta sıfır-mutasyon denetim: SQLi, PHI sızıntısı, event loop blokajı, indeks eksikliği, broad exception, ölü kod | Canlıya çıkmadan önce bilinmeyen bırakmamak | Bulgular §10'a taşındı |
| 10 | **B2B: diploma doğrulaması + KVKK rıza kapısı** (`7137a31`) | `src/routers/dietitians.py` (7 uç) + `src/routers/privacy.py`'ye 3 danışan ucu; diploma sıkı `scanner` yolundan geçer, `verified` yalnızca `scripts/dietitian_verify.py` ile bir **insan** tarafından yazılabilir; profil okuyan her yol `danisan_onami_dogrula`'dan geçer | Şema hazırdı, HTTP yüzeyi yoktu; PHI'nin ilk kez hesap dışına çıktığı sınır deterministik bir kapı ister | `tests/test_dietitian_diploma.py`, `tests/test_dietitian_consent_gate.py` — **yeni alembic revizyonu yok** |

---

## 10. Bilinen Borç, Riskler ve Önümüzdeki Problemler

Ayrıntılı dört madde: `docs/plan/known-debt.md`

Her satır: **kanıt + neden ertelendiği + tetikleyici koşul.**

### 10.A Kod borcu

| Borç | Kanıt | Neden ertelendi | Tetikleyici |
|---|---|---|---|
| 4 dosya 800 satır tavanının üstünde | `chat.py` **1645**, `tools.py` **1455**, `curebot_intent.py` **1058**, `nodes.py` **1026** | Bölmek davranış riski taşır; `database.py` ayrıştırması öncelikliydi ve tamamlandı | Bu dosyalardan birine **yeni bir özellik** eklendiğinde |
| ⚠ **`CLAUDE.md` known-debt listesi bayat** | Orada `database.py (1114)` yazıyor — artık 130; diğer dört sayı da düşük | v3 ile birlikte güncellenecek | **Şimdi** |
| `generate_with_safety_repair` ↔ `_sync` drift riski | `food_constraints.py:209` ve `:228` — iki ayrı `while` döngüsü | Klasik graph senkron; `await` edemiyor | Onarım sözleşmesi değiştiğinde **ikisi birden** değişmeli |
| Router'larda satır içi repair kopyası | `CLAUDE.md`'de kayıtlı | Yakınsama büyük ölçüde tamamlandı, kalan noktalar var | O kodlara dokunulduğunda yakınsat, **kalıbı çoğaltma** |
| `tiktok_recipe_harvester.py:441-442` sayaç bug'ı | Atlanan satır hem `skipped` hem `saved` sayıyor | **Raporlama hatası; veri bozulması yok** | Hasat raporu güvenilirliği gerektiğinde |

### 10.B Mimari borç

| Borç | Kanıt | Neden ertelendi | Tetikleyici |
|---|---|---|---|
| **JWT `sub` bir giriş kimliği, `account_id` değil** | `src/routers/auth.py:176` → `login_kimligi_by_account_id` (telefon varsa telefon, yoksa e-posta) | Değiştirmek **sahadaki tüm access token'ları geçersiz kılar** ve `src/rate_limit.py` kovalarını kaydırır | Tetiklendi (`385c636`, `7137a31`) — bilinçli açık bırakıldı. Kapanışı: token geçersizleştirme penceresi göze alındığında veya `rate_limit` anahtarı zaten değişecekken |
| **6 hash namespace'i taşınmadı** | §2.8 tablosu | Girdiyi değiştirmek geçmiş kayıtları yetim bırakır; çift-okuma penceresi gerekir | JWT `sub` göçüyle **birlikte** |
| **Ödeme sağlayıcı entegrasyonu yok** | `users_premium.iyzico_*_ref` alanları boş bekliyor | Kapalı beta ücretsiz tier ile başlayacak | Beta'dan ücretli tier'a geçişte |
| **Eşzamanlılık kalkanı tek-süreç varsayıyor** | §7.7 | Bugünkü ölçekte doğru ve bedava | `CUREMENU_INSTANCE_COUNT > 1` veya Postgres göçü |
| **Postgres göçü eşiği tanımlı değil** | `docs/plan/` altında makro plan | SQLite bugün yetiyor; erken göç bedava değil | WAL yazma çakışmaları ölçülebilir hale geldiğinde |

### 10.C Operasyonel ve tedarik zinciri borcu

| Borç | Kanıt | Risk |
|---|---|---|
| 6 skill'de `computedHash` yok | `skills-lock.json` | Skill içeriği sessizce değişebilir |
| MCP pinlenmemiş | `.mcp.json` → `@playwright/mcp@latest` | Yukarı akıştaki bir değişiklik oturumu bozabilir |
| Mimari kapısının süresi dolmuş | `.claude/architecture_gate.json` (19 Eylül 19:02 UTC) | Sorun değil — **kapalı olması doğru durumdur** |
| 107 girdilik `git status`, 46 dosyalık commit edilmemiş diff | `git diff --stat` | **En yakın operasyonel risk.** Bu iş commit edilmeden prod dağıtımı yapılamaz |

---

## 11. Yol Haritası

### 11.1 Faz 1.5 — ŞİMDİ: commit, kapalı beta, prod dağıtımı

**Mühendislik tuzağından çıkış.** Sistem teknik olarak hazır: 927 test yeşil, klinik güvenlik çekirdeği kapalı, kimlik uzayı değişmez, eşzamanlılık korumalı, KVKK cascade tam. **Bir sonraki değer artık kodda değil, gerçek kullanıcıdadır.**

Sıra:
1. **Commit.** 46 dosyalık diff dağınık halde duruyor; `git-workflow.md`'nin conventional commit formatıyla mantıklı parçalara bölünmeli.
2. **Prod dağıtımı.** `docs/RAILWAY_DEPLOYMENT_CHECKLIST.md` var, **uygulanmadı**.
3. **Kapalı beta.** `beta_admin` router'ı ve takma adlı analitik zaten bunun için var. `scripts/cost_report.py` ile **gerçek birim ekonomi** ölçülür — bu sayı olmadan fiyatlama tahmindir.

### 11.2 Faz 2 — B2B (Diyetisyen Web Paneli)

**React (Next.js) + Tailwind CSS + Shadcn UI** (v0.dev / 21st.dev standartları).
Şema hazır; eksik olan **API yüzeyi**. `mentor-architect` bu iskelet için zorunlu olarak devreye girer.

### 11.3 Faz 2 — B2C (Mobil)

**React Native (Expo) + NativeWind.**
`frontend/` dondurulmuş kalır — bug ve güvenlik düzeltmesi evet, **yeni ekran hayır.**

### 11.4 ⚑ Türkçe kanıt stratejisi — model eğitmek DEĞİL, RAG

Türkçe besin ve ilaç veritabanları (Evren platformu, TİTCK, TÜRKOMP) üzerine **kendi modelimizi eğitmek** değerlendirildi ve **reddedildi.**

| Yol | Neden kaybetti |
|---|---|
| **Fine-tuning / kendi modelimizi eğitmek** | Ağırlıklara gömülen bilgi **provenance taşıyamaz.** 4. değişmez her kısıtın hangi kaynaktan, hangi kuralla türediğini talep ediyor. Bir modelin "diyabette X yeme" demesi bir kanıt değildir; kim demiş, hangi sayfada, hangi sürümde — model bunu veremez. Ayrıca GPU maliyeti bootstrapping doktrinini doğrudan ihlal eder ve her veri güncellemesinde yeniden eğitim gerektirir. |
| **RAG + deterministik kısıt motoru (SEÇİLEN)** | `src/ingest_rag.py` zaten bunu yapıyor: `sha256` doğrulamalı kaynak, sayfa-seviye allowlist, `authority_tier`, `source_url`, `chunk_sha256`. Yeni veri = yeni kayıt satırı + yeniden indeksleme, **model eğitimi değil.** Yasaklama kararı zaten LLM'de değil, `src/rules/food_constraints.json`'da. |

**Uygulama şekli:** Evren/TİTCK/TÜRKOMP verisi iki yere girer —
1. **Yapılandırılmış kısıtlar** → `src/rules/food_constraints.json` ve `src/rules/medication_food.yaml` (deterministik, test edilebilir, provenance'lı).
2. **Serbest metin kanıt** → `data/clinical_evidence_registry.json` üzerinden `src/ingest_rag.py` ile Chroma'ya (atıf doğrulanabilir).

**Hiçbiri modele "öğretilmez".** Bu karar §3 (altı değişmez) ve §5.4 (kanıt kaydı) ile doğrudan bağlıdır ve bu ikisi değişmeden değiştirilemez.

---

## Ek A — Envanter (20 Eylül 2026)

### A.1 Sayılar

| Ölçü | Değer |
|---|---|
| Commit | 149 (`main`, baz `86eb6f3`) |
| Commit edilmemiş diff | **46 dosya, +2786 / −1604** |
| `git status --short` | **107 girdi** |
| Test modülü | **72** (`tests/test_*.py`) + 3 E2E |
| Toplanan test | **927** |
| Alembic revizyonu | **7** (0001 → 0007) |
| DB tablosu | **18** + 16 indeks |
| `src/db/` modülü | **18** (3.276 satır) |
| Router | 10 · **47 endpoint** |
| `docs/**` markdown | **60** |
| `.claude/skills/` | 21 |
| Hook | 2 |

### A.2 Güvenlik açısından kritik testler

```
tests/test_food_constraints.py        6 değişmez
tests/test_generative_repair.py       sınırlı onarım + fail-closed
tests/test_concurrency.py             ⚑ çift harcama / replay savunması (4 test)
tests/test_identity_migration.py      ⚑ 0006/0007 kimlik göçü
tests/test_migration_parity.py        _ensure_db() ↔ Alembic paritesi
tests/test_account_privacy.py         ⚑ KVKK cascade silme (11 tablo)
tests/test_llm_telemetry.py           sıfır-PHI allowlist
tests/test_privacy_redaction.py       PHI redaksiyonu
tests/test_curebot_tools.py           araç katmanı kimlik/güvenlik (18 test)
tests/test_hardcode_elimination.py    P1/P2/P3 ihlal yasağı (14 test)
tests/test_verified_recipes.py        doğrulanmış tarif filtreleme
tests/test_frontend_dependencies.py   CDN allowlist (dondurulmuş frontend)
tests/test_production_readiness.py    prod hazırlık kontrolleri
```

### A.3 Komutlar

```bash
python run.py                                    # yerel çalıştırma
python -m pytest -q tests --ignore=tests/e2e     # tam süit (E2E hariç) — 927 test
python -m pytest -q tests/test_food_constraints.py tests/test_generative_repair.py
python -m pytest -q tests/test_concurrency.py tests/test_identity_migration.py
python -m pytest -q tests/test_migration_parity.py tests/test_account_privacy.py
python -m pytest -q tests/test_llm_telemetry.py tests/test_privacy_redaction.py
python scripts/cost_report.py                    # LLM birim ekonomisi
python src/ingest_rag.py <klasor> --registry data/clinical_evidence_registry.json --dry-run
python .claude/hooks/architecture_gate.py --status
```

### A.4 Untracked / deneysel dizinler

`experiments/drug_discovery` · `tools/skill-audit` · `artifacts/ui-review` · `output/pdf` · `tmp/pgstage` · `curemenu-1812-video` ve `curemenu-project-video` (Remotion tanıtım videoları) · `everything-claude-code/` (vendor ECC klonu) · `config/pricing.json` · `config/tiers.json` · `tiktok_eminolcekci_raw.jsonl` (ham hasat verisi) · `.playwright-mcp/`

---

## Ek B — Devralan İçin Çalışma Kuralları

Bu kuralları ihlal eden bir öneri, kod yazılmadan **hook veya skill tarafından reddedilir.**

### B.1 Asla yapılmayacaklar

1. **Sır veya `.env` yazma.** `secret_env_guard.py` bunu bloklar — **atlatmaya çalışma**, bypass önerme.
2. **`opencv-python` kurma.** Yalnızca `opencv-python-headless`.
3. **Telemetriye PHI ekleme.** Hastalık, ilaç, alerji, lab değeri, prompt metni, ham hesap kimliği — hiçbiri.
4. **Teşhis / tedavi / doz iddiası üretme.** Bu bir karar destek sistemidir.
5. **`src/messages.py`'deki tıbbi sorumluluk reddini kaldırma.**
6. **ORM önerme.** SQLAlchemy `src/` altına giremez.
7. **`frontend/`'e yeni ekran/özellik ekleme.** Dondurulmuş: bug ve güvenlik düzeltmesi evet, yeni özellik Faz 2'ye gider.
8. **Koruma kaldırma, onarım sınırını genişletme, denetlenmemiş taslağı istemciye gönderme.**
9. **`src/database.py`'yi düzenlemeye çalışma.** Kapılı yol. Değişiklik `src/db/` altında yapılır.
10. **`telefon`'dan türeyen hash'lerin girdisini değiştirme.** Geçmiş kayıtları yetim bırakır — §2.8.
11. **Kota/iade/JTI yollarına `SELECT sonra UPDATE` kalıbı ekleme.** CAS bozulur — §7.

### B.2 Mutlaka yapılacaklar

1. **Mimari değişiklikten önce `mentor-architect`:** Mermaid diyagramı çiz → Türkçe gerekçelendir (varsayımlar, yük, **elenen alternatifler**, dezavantajlar) → Kurucu *"Mantığı anladım, kodu yaz"* diyene kadar bekle. Kapıyı **yalnızca Kurucu** gerçek terminalden açabilir.
2. **Yeni tablo → yeni Alembic revizyonu + `_ensure_db()` yansıması, aynı commit'te.** Parite testi bunu zorunlu kılar.
3. **Üretken bir özellik yazıyorsan `generate_with_safety_repair` kullan** (senkron bağlamda `_sync` ikizini). Satır içi onarım döngüsü **yazma**.
4. **Çok yazarlı bir yola dokunuyorsan `immediate_transaction` kullan** ve kararı tek SQL ifadesine sıkıştır.
5. **Kullanıcıya dönük Türkçe metin `src/messages.py`'den geçer.**
6. **Türkçe alan adlarını koru:** `telefon`, `profil`, `kimin_icin`, `hedef`. Türkçe docstring'ler korunur.
7. **Bootstrapping filtresi:** Her öneriyi "bu, aylık maliyeti artırıyor mu?" sorusundan geçir. Artırıyorsa ücretsiz/yerel alternatifi önce değerlendir.
8. **[PLANLANMIŞ] ile canlıyı karıştırma.** B2B için: *şema var, endpoint yok.* Bu ayrım bu dokümanın en önemli kuralıdır.

### B.3 v2 (17 Eylül) sürümünden bu yana değişenler

| # | v2'de yazan | v3'te doğru olan |
|---|---|---|
| 1 | `src/database.py` 1460 satır, tüm veri erişimi | **130 satır façade + `src/db/` 18 modül / 3.276 satır** |
| 2 | 15 tablo / 4 migration | **18 tablo / 7 migration** |
| 3 | Kimlik = `telefon` (mutable PK) | **`account_id` (UUID)**; `telefon` = nullable UNIQUE giriş kimliği |
| 4 | 696 test | **927 test** (72 modül) |
| 5 | Eşzamanlılık konusu hiç yok | **§7 — WAL + `BEGIN IMMEDIATE` + CAS + tek kullanımlık JTI** |
| 6 | KVKK silme 9 tablo | **11 tablo** (`saved_artifacts`, `media_assets` eklendi) |
| 7 | `generate_with_safety_repair` 7 çağrı noktası, yalnız async | **10 çağrı noktası + `_sync` ikizi** |
| 8 | `food_constraints.py` 161 satır | **241 satır** |
| 9 | `chat.py` 1547 · `tools.py` 1368 · `nodes.py` 928 · `curebot_intent.py` 912 | **1645 · 1455 · 1026 · 1058** |
| 10 | `src/ingest_rag.py` belgelenmemiş | **§5.4 — sha256 + sayfa allowlist'li kanıt kaydı** |
| 11 | ECC global kuralları belgelenmemiş | **§8.4** |

---

## Tek Cümlelik Özet

> **CureMenu, deterministik bir klinik güvenlik çekirdeğinin (6 değişmez) etrafına sarılmış, sınırlı-onarımlı ve fail-closed bir üretken katmandır; değişmez `account_id` kimliği, atomik eşzamanlılık kalkanı ve sıfır-PHI telemetrisiyle bootstrapping disiplinini bozmadan B2C mobil aboneliğe ve [PLANLANMIŞ] B2B diyetisyen SaaS'ına çıkmayı hedefler.**

---

*Doküman sonu · v3 · Her iddia 20 Eylül 2026 itibarıyla diskteki kod okunarak doğrulanmıştır.*
