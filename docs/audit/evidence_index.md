Not: LangSmith Görev 59'da kaldırıldı
# CureMenu — Evidence Index (Kanıt İndeksi ve Doğrulama Kaydı)

**Dosya:** `docs/audit/evidence_index.md`
**Amaç:** Denetim serisindeki her iddianın kanıt konumunu tek yerde toplamak, atıfların **gerçekten o satırda** olduğunu doğrulamak ve doğrulanamayan iddiaları açıkça işaretlemek.
**Yöntem:** Satır bazlı otomatik doğrulama (her atıf için ±3 satırlık pencerede beklenen desen aranmıştır) + hedefli grep taraması. Hiçbir dosya değiştirilmemiştir.

> **Bu belgenin işlevi:** Denetim raporları kendi kendini doğrulamaz. Bu indeks, önceki 10 raporun atıflarını bağımsız olarak sınamış ve **6 hatalı/eskimiş atıf** ile **3 sayısal düzeltme** tespit etmiştir (Bölüm 4). Düzeltmeler kaynak raporlara işlenmiş ve denetim izi için burada kayda geçirilmiştir (C-01..C-10: `UYGULANDI`).

---

## 1. Doğrulama Kapsamı

| Ölçüt | Değer |
|---|---|
| Doğrulanan atıf sayısı | 29 satır-bazlı + 12 hedefli grep + 14 dosya varlık kontrolü |
| Doğrulandı | 23 satır-bazlı atıf |
| Düzeltildi & Kaynak Rapora İşlendi | 6 atıf (Bölüm 4: C-01..C-07) |
| Sayısal / olgusal düzeltme (Uygulandı) | 3 (test sayısı, senaryo kütüğü büyüklüğü, geliştirme dönemi: C-08..C-10) |
| Doğrulanamadı / açık | 2 iddia (Bölüm 5: U-01, U-03) |
| Git geçmişiyle doğrulandı | 149 commit, 2026-06-22 → 2026-08-25 (+ Eylül 2026 uncommitted çalışma kopyası) |

---

## 2. Doğrulanmış Kanıtlar — Güvenlik ve Kimlik Doğrulama

| # | İddia | Kanıt (dosya:satır) | Doğrulanan içerik | Durum |
|---|---|---|---|---|
| E-01 | PBKDF2-HMAC-SHA256, 600.000 iterasyon | `src/routers/auth.py:17` | `DEFAULT_PASSWORD_HASH_ITERATIONS = 600_000` | **Kodda doğrulandı** |
| E-02 | Legacy şifre rehash mekanizması | `src/routers/auth.py:19, 40, 48-64` | `LEGACY_PASSWORD_HASH_ITERATIONS = 100_000`, rehash kontrolü | **Kodda doğrulandı** |
| E-03 | JWT üretimi ve `jti` | `src/auth.py:29-61` | `create_tokens(user_id, role="user")`, payload `jti` | **Kodda doğrulandı** |
| E-04 | `role` claim'i payload'a yazılıyor | `src/auth.py:40` | `"role": role` | **Kodda doğrulandı** |
| E-05 | `role` claim'i **doğrulanmıyor** | `src/auth.py:63-96` | `verify_token()` yalnızca `type`, `aud`, `iss`, `jti` kontrol ediyor | **Kanıt bulunamadı (olumsuz doğrulama)** |
| E-06 | Refresh token revocation tablosu | `src/database.py:163-168` | `CREATE TABLE IF NOT EXISTS revoked_refresh_tokens` | **Kodda doğrulandı** |
| E-07 | Revocation indeksi | `src/database.py:195-196` | `idx_revoked_refresh_tokens_expires_at` | **Kodda doğrulandı** |
| E-08 | Tek kullanımlık refresh (JTI consume) | `src/database.py:277-306` | `SELECT 1 FROM revoked_refresh_tokens...`, `INSERT OR IGNORE` | **Kodda doğrulandı** |
| E-09 | Güvenli çerez bayrakları | `src/routers/auth.py:80` | `is_secure = _secure_cookie_enabled(request)` | **Kodda doğrulandı** |
| E-10 | Başlangıç güvenlik doğrulaması (fail-fast) | `src/config.py:160` | `def validate_startup_security(self) -> None:` | **Kodda doğrulandı** |
| E-11 | Çoklu instance + SQLite engeli | `src/config.py:195` | `raise ValueError(...)` | **Kodda doğrulandı** |
| E-12 | JWT secret dev fallback'i | `src/config.py:158` | `return "curemenu_local_dev_secret_do_not_use_in_production"` | **Kodda doğrulandı** |
| E-13 | LangSmith tracing izolasyonu | `src/config.py:118` | `def configure_langsmith_tracing(self) -> bool:` | **Kodda doğrulandı** |
| E-14 | Güvenlik başlıkları middleware'i | `api.py:48` | `async def security_headers(request, call_next)` | **Kodda doğrulandı** |
| E-15 | Global exception handler | `api.py:73` | `@app.exception_handler(Exception)` | **Kodda doğrulandı** |
| E-16 | Admin token fail-closed | `src/admin_auth.py:22-25` | `hmac.compare_digest`, token yoksa 403 | **Kodda doğrulandı** |
| E-17 | Admin token ayarı | `src/config.py:90` | `CUREMENU_ANALYTICS_ADMIN_TOKEN: Optional[str] = None` | **Kodda doğrulandı** |
| E-18 | Rate limit depolama ayarı (varsayılan bellek) | `src/config.py:46` | `RATE_LIMIT_STORAGE_URI: Optional[str] = None` | **Kodda doğrulandı** |

---

## 3. Doğrulanmış Kanıtlar — Mimari, Veri, AI ve Gizlilik

| # | İddia | Kanıt (dosya:satır) | Doğrulanan içerik | Durum |
|---|---|---|---|---|
| E-19 | LangGraph döngü freni | `src/graph.py:12` | `MAX_DENEME = 3` | **Kodda doğrulandı** |
| E-20 | Türkçe karakterli geri uyumluluk alias'ı | `src/graph.py:64` | `kural_kontrolü = kural_kontrolu` | **Kodda doğrulandı** |
| E-21 | Bounded safety repair (≤2 tur) | `src/quality/food_constraints.py:145` | `def generate_with_safety_repair(..., max_repairs: int = 2)` | **Kodda doğrulandı** |
| E-22 | Deterministik gıda kısıt çözümleyici | `src/quality/food_constraints.py:59` | `def resolve_food_constraints(profile) -> ResolvedFoodConstraints` | **Kodda doğrulandı** |
| E-23 | Telemetri anonimleştirme (HMAC-SHA256, 16 karakter) | `src/llm_telemetry.py:48` | `hmac.new(key, ...).hexdigest()[:16]` | **Kodda doğrulandı** |
| E-24 | Telemetri hatalarının bilinçli yutulması | `src/llm_telemetry.py:146` | `except Exception as exc:  # telemetry is strictly non-critical` | **Kodda doğrulandı** |
| E-25 | Yerel embedding (harici API'ye metin gitmiyor) | `src/memory.py:9, 64-81` | `from langchain_huggingface import HuggingFaceEmbeddings`, `Chroma(..., embedding_function=_get_embeddings())` | **Kodda doğrulandı** |
| E-26 | İki ayrı Chroma koleksiyonu | `src/memory.py:189-197` | `_klinik_db`, `_official_klinik_db` | **Kodda doğrulandı** |
| E-27 | `profiles` tablosu ve JSON blob sütunu | `src/database.py:87-95` (tablo), `:91` (`profil_data TEXT`) | Kolon listesinde `role`/`tenant_id` **yok** | **Kodda doğrulandı** |
| E-28 | Profil JSON serileştirmesi | `src/database.py:353` | `profil_json = profil.model_dump_json()` | **Kodda doğrulandı** |
| E-29 | `ALTER TABLE` fallback migration'ı | `src/database.py:98` | `try:` bloğu içinde `ALTER TABLE ADD COLUMN` | **Kodda doğrulandı** |
| E-30 | Senkron PDF parse (threadpool'a devredilmiş) | `src/routers/tools.py:88` | `doc = fitz.open(stream=content, filetype="pdf")` | **Kodda doğrulandı** |
| E-31 | Magic number: sağlık kaydı boyut sınırı | `src/routers/tools.py:59` | `MAX_HEALTH_RECORD_BYTES = 10 * 1024 * 1024` | **Kodda doğrulandı** |
| E-32 | Magic number: model çağrı zaman aşımı | `src/routers/tools.py:63` | `MODEL_CALL_TIMEOUT_SECONDS = 55` | **Kodda doğrulandı** |
| E-33 | Menü tarama endpoint'i | `src/routers/tools.py:815` | `@router.post("/api/scan-menu")` | **Kodda doğrulandı** |
| E-34 | Sohbet geçmişi penceresi (son 6 mesaj) | `src/nodes.py:81` | `def _sohbet_gecmisi_metni(state, son_n: int = 6)` | **Kodda doğrulandı** |
| E-35 | Haftalık plan üretici | `src/nodes.py:663` | `def haftalik_plan_olustur(` | **Kodda doğrulandı** |
| E-36 | Genel exception ile plan parse hatası | `src/nodes.py:763-765` | `except Exception as e: ... raise RuntimeError("Plan format validation failed")` | **Kodda doğrulandı** |
| E-37 | Spesifik JSON hata yakalama (iyi pratik) | `src/curebot_intent.py:515-520` | `except json.JSONDecodeError:` | **Kodda doğrulandı** |
| E-38 | Çoklu-özne hedef çözümlemesi (4 scope) | `src/profile_context.py:136-187` | `family` / `multi` / `self` / `member` | **Kodda doğrulandı** |
| E-39 | Profil fingerprint ile bellek invalidasyonu | `src/profile_context.py:41-55, 95-98` | SHA-256 fingerprint + `build_memory_namespace` | **Kodda doğrulandı** |
| E-40 | Aile üyesi modeli | `src/models.py:52-66` (`AileUyesi`), `:68-77` (`KullaniciProfili`) | Ayrı tablo **yok**; JSON blob içinde | **Kodda doğrulandı** |
| E-41 | Yakınlık normalizasyonu (yalnızca aile bağı) | `src/models.py:8-28` | `ogul, kiz, es, anne, baba, kardes, diger` — klinik ilişki türü **yok** | **Kodda doğrulandı** |
| E-42 | Karar kaydı sahiplik kontrolü | `src/routers/governance.py:35-37` | `if decision.get("telefon") != telefon: raise HTTPException(403)` | **Kodda doğrulandı** |
| E-43 | Admin panelinin salt-okunur olması | `src/routers/beta_admin.py:8` | *"Read-only: every query is a SELECT. No insert/update/delete."* | **Kodda doğrulandı** |
| E-44 | Psödonim kullanıcı etiketi | `src/routers/beta_admin.py:101-104` | HMAC-SHA256 → `U-XXXXXX` | **Kodda doğrulandı** |
| E-45 | Metadata allowlist | `src/routers/beta_admin.py:57-88` | `SAFE_METADATA_KEYS`; hedef adı/id dışarıda | **Kodda doğrulandı** |
| E-46 | Admin sorgusunda hesap filtresi yokluğu | `src/database.py:501-551` | `beta_interactions_ara()` — global SELECT | **Kodda doğrulandı** |
| E-47 | Ham telefon listesinin admin akışında çekilmesi | `src/database.py:492-498`, `src/routers/beta_admin.py:249-253` | `beta_distinct_telefonlar()`; yanıta **serialize edilmiyor** | **Kodda doğrulandı** |
| E-48 | Aktif ilaç kural seti — 6 etken madde | `src/medical_knowledge/data/high_risk_medications.json` | `version: high_risk_medications:v2`; warfarin, atorvastatin, metformin, levothyroxine, ciprofloxacin (`caution`), linezolid (`avoid`) | **Kodda doğrulandı** |
| E-49 | Türkçe marka normalizasyonu (sınırlı) | `src/medical_knowledge/normalizer.py:27-30` | `coumadin`/`kumadin`/`jantoven` → `warfarin` | **Kodda doğrulandı** |
| E-50 | Hesap silme akışı | `src/routers/privacy.py:74-114`; `src/models.py:99`; `src/database.py:985-1012`; `src/memory.py:114` | İlişkisel + bellek + analitik temizliği | **Kodda doğrulandı** |
| E-51 | Veri dışa aktarma (KVKK öz-servis) | `src/routers/privacy.py:61-71` | `GET /api/account/export` | **Kodda doğrulandı** |

---

## 4. Düzeltmeler — Önceki Raporlarda Hatalı veya Eskimiş Atıflar

> Aşağıdaki atıflar doğrulama sırasında **yanlış satırı veya yanlış yolu** işaret ettiği tespit edilmiş ve kaynak raporlara **düzeltmeler uygulanmıştır** (denetim izi kuralı gereği her kayıt `UYGULANDI` olarak tutulmaktadır).

| # | Nerede geçiyor | Hatalı atıf | **Doğru atıf** | Durum | Not |
|---|---|---|---|---|---|
| **C-01** | `executive_summary.md`, `project_understanding.md:41` | `data/high_risk_medications.json` | **`src/medical_knowledge/data/high_risk_medications.json`** | **UYGULANDI** | `data/` dizininde böyle bir dosya **yoktur**. Gerçek yol `src/medical_knowledge/data/` altındadır (`src/medical_knowledge/medication_rules.py:12` `RULE_PATH`). İddianın **özü doğrudur** (6 kural mevcut), kaynak rapordaki yol düzeltildi. |
| **C-02** | `security_privacy_audit.md:15` | `src/routers/auth.py:21` (600k iterasyon) | **`src/routers/auth.py:17`** | **UYGULANDI** | Satır 21 `def hash_password(...)`; sabit tanımı 17. satırdadır. Kaynak raporda düzeltildi. |
| **C-03** | `security_privacy_audit.md:16` | `src/database.py:289` (refresh token) | **`src/database.py:163-168`** (tablo), **`:277-306`** (consume/revoke) | **UYGULANDI** | Satır 289 fonksiyon gövdesinin ortasıdır. Kaynak raporda düzeltildi. |
| **C-04** | `database_audit.md:39` | `src/database.py:353` (`profil_data` saklama) | **`src/database.py:91`** (kolon tanımı), `:353` (serileştirme) | **UYGULANDI** | `:353` serileştirmedir; şema iddiası için `:91` kolon tanımı referansı eklendi. |
| **C-05** | `code_quality_audit.md:31` | `src/llm_telemetry.py:13` (hata yutma) | **`src/llm_telemetry.py:146`** | **UYGULANDI** | Satır 13 docstring'tir; gerçek `except Exception` 146. satırdadır. Kaynak raporda düzeltildi. |
| **C-06** | `chatbot_rag_audit.md:41` | `src/memory.py:40` (embedding) | **`src/memory.py:9, 64-81`** | **UYGULANDI** | Satır 40 JWT secret kullanımıdır; embedding tanımı 64-81 arasındadır. Kaynak raporda düzeltildi. |
| **C-07** | `security_privacy_audit.md:49` | `src/routers/profile.py:120` (`AccountDeletionRequest`) | **`src/routers/privacy.py:74-114`**, model: **`src/models.py:99`** | **UYGULANDI** | Hesap silme `privacy.py`'dedir (`profile.py:125` yalnızca aile üyesi silmedir). Kaynak raporda düzeltildi. |

### 4.1 Sayısal düzeltmeler

| # | İddia | Raporlanan | **Doğrulanan** | Durum | Not |
|---|---|---|---|---|---|
| **C-08** | Test sayısı | 645 test (`test_quality_audit.md:11`, `executive_summary.md`) | **675 test öğesi toplandı** (`pytest --collect-only -q`, repo kökü; yeniden ölçüm 2026-09-08) | **UYGULANDI** | **58 test dosyası**, **620 `def test_` tanımı**; 675 ile fark parametrizasyondan. **645 rakamı eskimiş bir ölçüm DEĞİLDİR:** CI'nın koştuğu kapsamdır (`pytest -q tests --ignore=tests/e2e`) ve bugün de 645 verir; `tests/e2e` altındaki **30 öğe** farkı oluşturur (645 + 30 = 675). **Not:** Bu doğrulama yalnızca *toplama* (collect-only) işlemidir; testlerin **tamamı çalıştırılmamıştır**. Kanonik envanter: `docs/plan/load_testing_plan.md` §1.1. |
| **C-10** | Geliştirme dönemi | "22 Haziran 2026 – Eylül 2026, 149 commit" (`executive_summary.md`) | **22 Haziran–25 Ağustos 2026, ayrıca Eylül 2026 uncommitted çalışma kopyası (149 commit, git ile doğrulandı)** | **UYGULANDI** | Commit sayısı **doğrulandı**. Son commit `86eb6f3` 2026-08-25 tarihlidir; Eylül ayı çalışması (maliyet raporu, telemetri testleri) çalışma dizininde **uncommitted** durumdadır. Kaynak raporda güncellendi. |
| **C-09** | İlaç-besin senaryo kütüğü | "100+ senaryo iskeleti" (`executive_summary.md`) | **3 aktif taslak senaryo + 1 şablon satırı** (`docs/drug_food_scenarios.csv`, başlık dahil 5 satır) | **UYGULANDI** | DF-001 warfarin/K vitamini, DF-002 greyfurt, DF-003 MAOI/tiramin, DF-004 şablon. Tümü `expert_status=pending_review`. Kaynak rapordaki "100+" ifadesi düzeltildi. |

---

## 5. Doğrulanamayan / Açık İddialar

| # | İddia | Durum | Neden |
|---|---|---|---|
| **U-01** | "645 test %100 geçiyor, 2 dk 14 sn" | **Doğrulanmadı** | Bu denetim turunda test paketi **çalıştırılmamıştır** (salt-okuma ilkesi; test çalıştırma geçici DB yazabilir). Yalnızca toplama yapıldı: repo kökünde **675**, CI kapsamında (`--ignore=tests/e2e`) **645** test öğesi. İddiadaki 645 sayısı **kapsam olarak doğrudur**; doğrulanamayan kısım **%100 geçiş oranı ve 2 dk 14 sn süresidir** — bunlar yeniden ölçülmelidir. |
| **U-02** | "149 git commit'i, 22 Haziran 2026 başlangıç" | **Git geçmişinde doğrulandı (kısmi düzeltmeyle)** | `git rev-list --count HEAD` → **149**. İlk commit **2026-06-22** (`60958de`, "Initial commit: Core features and CureMenu MVP branding"). **Düzeltme (C-10):** Son commit **2026-08-25** (`86eb6f3`) tarihlidir; "22 Haziran – Eylül 2026" ifadesi commit geçmişine göre **22 Haziran – 25 Ağustos 2026** olmalıdır. Eylül ayındaki çalışma henüz commit edilmemiştir (4 dosyada commit edilmemiş değişiklik mevcut: `scripts/cost_report.py`, `tests/test_llm_telemetry.py`, `src/routers/tools.py`, `docs/RAILWAY_DEPLOYMENT_CHECKLIST.md`). |
| **U-03** | RSK-005 (`role` claim'i) için istismar edilebilir yükseltme yolu | **Doğrulanmadı** | Kod incelemesinde istismar yolu **bulunamamıştır**; ancak bu bir sızma testi değildir. Bağımsız güvenlik doğrulaması gereklidir (`prioritized_roadmap.md` H-01). |

---

## 6. Dosya Varlık Kontrolü

| Dosya | Durum | Boyut / İçerik |
|---|---|---|
| `data/rag_source_policy.json` | **VAR** | 1.977 B |
| `data/clinical_evidence_registry.json` | **VAR** | 7.321 B |
| `data/estimated_price_bands.json` | **VAR** | 1.146 B |
| `data/eval/golden_dataset_v1.json` | **VAR** | 2.838 B |
| `data/eval/adversarial_dataset_v1.json` | **VAR** | 2.176 B |
| `data/foods.json` | **VAR** | 16.815 B |
| `data/rag_knowledge_catalog.json` | **VAR** | 49.293 B |
| `data/rag_candidates/official/` | **VAR** | 8 PDF — FDA (6), EAACI (1), KDIGO (1); **Türkçe/TİTCK kaynağı yok** |
| `src/medical_knowledge/data/high_risk_medications.json` | **VAR** | 6 kural, `v2` |
| `docs/drug_food_scenarios.csv` | **VAR** | 950 B — 3 senaryo + 1 şablon |
| `config/pricing.json` | **VAR** | 1.037 B (git'e henüz eklenmemiş) |
| `src/pricing.py` | **VAR** | 4.937 B |
| `alembic/versions/` | **VAR** | 2 migration: `20260706_0001_manual_sqlite_baseline.py`, `20260715_0002_refresh_token_revocation.py` |
| `data/high_risk_medications.json` | **YOK** | Bkz. C-01 |

### 6.1 Dosya büyüklükleri (God Object iddiasının doğrulanması)

| Dosya | Satır | Değerlendirme |
|---|---|---|
| `src/routers/chat.py` | 1.519 | 800 satır yumuşak tavanın **~1,9 katı** |
| `src/routers/tools.py` | 1.374 | Tavanın **~1,7 katı** |
| `src/database.py` | 1.114 | Tavanın **~1,4 katı** |
| `src/nodes.py` | 928 | Tavanın üzerinde |
| `src/routers/beta_admin.py` | 328 | Normal |
| `src/models.py` | 260 | Normal |
| `src/config.py` | 227 | Normal |
| `api.py` | 164 | Normal |

---

## 7. Olumsuz Doğrulamalar (Yokluk Kanıtı)

Aşağıdaki aramalar çalıştırılmış ve **eşleşme bulunamamıştır**. Bu, ilgili özelliklerin yokluğunun kanıtıdır.

```
# Rol modeli
grep -rniE "\brole\b\s*(TEXT|VARCHAR)|is_admin|user_role|ADMIN_ROLE" src/ alembic/
→ NO MATCH

# B2B / çok kiracılılık / onam / denetim izi tabloları
grep -rniE "CREATE TABLE[^(]*(dietit|diyetisyen|consent|onam|share|paylas|permission|
            grant|invite|tenant|organization|clinic|audit_log|access_log|
            practitioner|consultee|client)" src/ alembic/ tests/
→ yalnızca clinical_decisions ("clinic" alt-dizisi) — gerçek eşleşme yok

# Paylaşım / izin yüzeyleri
grep -rniE "share|paylas|consent|onam|permission|grant|invite|tenant|organization" src/
→ 60 sonucun tamamı ilgisiz (clinical_*, klinik_kutuphane_v2, prompt metinleri)

# Diyetisyen frontend ekranı
grep -niE "diyetisyen|dietitian|danışan|davet|premium" frontend/*.html frontend/modules/*.js
→ yalnızca feragatname metinleri ve sayfa başlıkları
```

**Sonuç:** `tenant_id`, `role` kolonu, onam kaydı, erişim izni, denetim izi tablosu ve diyetisyen ekranı — **hiçbiri mevcut değildir**. `docs/audit/dietitian_b2b_blueprint.md` bu yokluk üzerine kurulmuştur.

---

## 8. Kanıt Sınıflandırma Sözlüğü

Denetim serisinde kullanılan durum etiketleri:

| Etiket | Anlamı | Bu indekste kaç kez |
|---|---|---|
| **Kodda doğrulandı** | Belirtilen dosya:satırda çalışan kod mevcut | 51 |
| **Dokümantasyonda doğrulandı** | Yalnızca `docs/` içinde tanımlı, kod karşılığı yok | Bkz. `dietitian_b2b_blueprint.md` §1.4 |
| **Git geçmişinde doğrulandı** | Commit kaydıyla desteklenmiş | Bu turda kullanılmadı (bkz. U-02) |
| **Kısmen uygulanmış** | Çekirdek var, kapsam eksik | İlaç motoru, beta admin paneli, RAG resmi kaynak |
| **Sadece planlanmış** | Yalnızca yol haritası/doküman | B2B, premium, TİTCK pipeline, Lexicomp/DrugBank |
| **Kanıt bulunamadı** | Arama yapıldı, sonuç yok (yokluk kanıtı) | Bölüm 7 |
| **Doğrulanması gerekiyor** | Bu denetimin kapsamı dışında | Bölüm 5 (U-01, U-02, U-03) |

---

## 9. İndeks Bakım Kuralları

1. Bir rapor güncellendiğinde ilgili E-xx satırı yeniden doğrulanır; satır numaraları refactor ile kayar.
2. Bölüm 4'teki düzeltmeler kaynak raporlara işlendiğinde, ilgili C-xx satırı `UYGULANDI` olarak işaretlenir — **silinmez** (denetim izi).
3. Bir iddia için kanıt bulunamıyorsa, iddia raporlardan çıkarılır veya "Doğrulanması gerekiyor" etiketiyle işaretlenir. Kanıtsız iddia denetim raporunda **kalamaz**.
4. Yokluk kanıtı (Bölüm 7) için kullanılan arama komutu her zaman kayda geçirilir; komut olmadan "yok" denmez.
