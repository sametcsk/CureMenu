# CureMenu — Risk Register (Konsolide Risk Kütüğü)

**Dosya:** `docs/audit/risk_register.md`
**Kapsam:** Tüm denetim raporlarındaki bulguların tek kütükte birleştirilmesi, kök neden gruplaması, olasılık/etki değerlendirmesi ve sahiplik ataması.
**Yöntem:** Salt-okuma. Her risk için dosya:satır kanıtı verilmiştir; kanıtı doğrulanamayan hiçbir risk "doğrulandı" olarak işaretlenmemiştir.

---

## 0. Okuma Kılavuzu

**Öncelik tanımları (prompt ile aynı):**

| Seviye | Tanım |
|---|---|
| **P0** | Kritik güvenlik, veri kaybı veya ciddi tıbbi yanlış yönlendirme riski |
| **P1** | Üretime çıkışı veya temel güvenilirliği engelleyen sorun |
| **P2** | Önemli kalite, bakım veya performans sorunu |
| **P3** | İyileştirme ve uzun vadeli teknik borç |

**Durum kodları:** `AÇIK` · `AZALTILMIŞ` (kısmi önlem var) · `KABUL EDİLDİ` (bilinçli tasarım kararı) · `DOĞRULANMALI` (kanıt yetersiz)

**Sahip rolleri:** `BE` Backend · `DB` Veri Tabanı · `SEC` Güvenlik · `AI` LLM/RAG · `QA` Test · `CLIN` Klinik Danışman · `LEGAL` Hukuk/KVKK · `PO` Ürün Sahibi

---

## 1. Yönetici Risk Özeti

| Öncelik | Adet | Not |
|---|---|---|
| **P0** | 1 | Sıralama ihlali riski (B2B'nin denetim izinden önce inşası) — henüz gerçekleşmedi, önleyici |
| **P1** | 9 | Üretim çıkışını engelleyen teknik ve klinik riskler |
| **P2** | 9 | Kalite, bakım, maliyet ve performans riskleri |
| **P3** | 4 | Teknik borç |
| **Toplam** | **23** | |

**Üç kök neden, 23 riskin 14'ünü açıklıyor** (bkz. Bölüm 6).

---

## 2. P0 — Kritik Riskler

### RSK-001 · Klinik iş akışının denetim izi ve onam kaydı olmadan inşa edilmesi

| Alan | İçerik |
|---|---|
| **Kategori** | Mimari sıralama / Gizlilik |
| **Kanıt** | `src/routers/beta_admin.py:8` (okumalar hiçbir yere yazılmıyor); `src/admin_auth.py:22-25` (tek paylaşılan token, admin kimliği yok); onam/izin tablosu **Kanıt bulunamadı** (`src/database.py:78-270`, `alembic/versions/*`) |
| **Risk** | Diyetisyen B2B iş akışı (`plan_approvals`, `practitioner_notes`) `data_access_log` ve `consent_records` devreye alınmadan yazılırsa, özel nitelikli sağlık verisi izin kaydı ve erişim izi olmadan üçüncü kişilerle paylaşılmış olur. Geri dönüşü, tüm paylaşım geçmişinin yeniden inşasını gerektirir. |
| **Olasılık** | Orta — yol haritasında B2B MVP 6-12 haftada planlanmış (`docs/audit/executive_summary.md:85`), altyapı ise henüz yok |
| **Etki** | Çok Yüksek |
| **Durum** | **AÇIK (önleyici)** — henüz gerçekleşmemiştir; B2B kodu yazılmadığı için bugün aktif bir ihlal **yoktur** |
| **Azaltma** | `docs/audit/dietitian_b2b_blueprint.md` Bölüm 8: A2 (denetim izi) ve A3 (onam) aşamaları, A5 (klinik iş akışı) öncesinde tamamlanmalı. Bu sıralama CI/kod incelemesi kuralı haline getirilmeli. |
| **Sahip** | `PO` + `SEC` |
| **Doğrulama** | Hukuk müşaviri ve KVKK uzmanı onayı **gerekiyor** |

---

## 3. P1 — Üretim Engelleyici Riskler

### RSK-002 · Alembic migration drift'i — sıfırdan kurulum eksik şema üretiyor

| Alan | İçerik |
|---|---|
| **Kategori** | Veri tabanı / Deployment |
| **Kanıt** | `alembic/versions/` yalnızca 2 dosya: `20260706_0001_manual_sqlite_baseline.py` (5 tablo), `20260715_0002_refresh_token_revocation.py` (1 tablo). `analytics_events` (`src/database.py:172-185`), `llm_usage` (`:202-226`), `saved_artifacts` (`:240-250`), `media_assets` (`:255-266`) yalnızca `_ensure_db()` içinde. Kod bunu kabul ediyor: `src/database.py:78-79` yorumu. |
| **Risk** | Temiz bir staging/production ortamında `alembic upgrade head` çalıştırıldığında 4 tablo oluşmaz; uygulama runtime'da `no such table` hatası verir. `_ensure_db()` bu boşluğu maskelediği için hata ancak farklı bir kurulum yolunda ortaya çıkar. |
| **Olasılık** | Yüksek | **Etki** | Yüksek |
| **Durum** | **AÇIK** |
| **Azaltma** | Eksik 4 tabloyu tek migration zincirine bağla; `_ensure_db()`'yi yalnızca yerel geliştirme fallback'i olarak işaretle; CI'ya "boş DB'den `alembic upgrade head` + smoke test" adımı ekle. |
| **Sahip** | `DB` |

### RSK-003 · `profil_data` JSON blob — ilişkisel bütünlük ve yarış durumu

| Alan | İçerik |
|---|---|
| **Kategori** | Veri tabanı / Veri bütünlüğü |
| **Kanıt** | `src/database.py:91` (`profil_data TEXT`), `src/database.py:353` (`profil.model_dump_json()`); tüm aile üyeleri, hastalık, alerji ve ilaçlar bu tek sütunda (`src/models.py:52-77`) |
| **Risk** | (1) Read-modify-write döngüsünde eşzamanlı güncelleme kaybı (lost update). (2) Belirli bir ilacı kullananları bulmak tam tablo taraması gerektirir. (3) Aile üyesi düzeyinde FK/constraint uygulanamaz. (4) Satır seviyesi güvenlik (RLS) **imkânsız** → B2B engelleyici. |
| **Olasılık** | Orta (tek kullanıcı hesabında eşzamanlı yazma nadir; çoklu sekme/cihazda mümkün) | **Etki** | Yüksek |
| **Durum** | **AÇIK** |
| **Azaltma** | PostgreSQL'e geçişte normalizasyon: `users`, `family_members`, `user_allergies`, `user_diseases`, `user_medications`. Geçiş öncesi kısa vadeli önlem: optimistic locking (`son_guncelleme` sürüm kontrolü). |
| **Sahip** | `DB` |
| **Test boşluğu** | `test_concurrent_profile_updates` (`docs/audit/test_quality_audit.md:38`) — **mevcut değil** |

### RSK-004 · SQLite tek-instance sınırı — yatay ölçeklenemezlik

| Alan | İçerik |
|---|---|
| **Kategori** | Mimari / Ölçeklenebilirlik |
| **Kanıt** | `src/config.py:195` — çoklu instance yapılandırmasında `ValueError` ile başlatma engelleniyor |
| **Risk** | Tek pod sınırı; dikey ölçekleme dışında büyüme yolu yok. Pilot kullanıcı sayısı arttığında yazma kilidi darboğazı. |
| **Olasılık** | Yüksek (büyüme senaryosunda kesin) | **Etki** | Yüksek |
| **Durum** | **AZALTILMIŞ** — WAL modu + `CUREMENU_DB_TIMEOUT=30` + fail-fast kontrol devrede; sınır bilinçli olarak kod düzeyinde zorlanıyor (iyi pratik) |
| **Azaltma** | PostgreSQL + SQLAlchemy 2.0 / asyncpg geçişi (RSK-003 ile aynı iş paketi) |
| **Sahip** | `DB` + `BE` |

### RSK-005 · JWT `role` claim'i üretiliyor ama doğrulanmıyor

| Alan | İçerik |
|---|---|
| **Kategori** | Güvenlik / Yetkilendirme |
| **Kanıt** | Üretim: `src/auth.py:29` (`create_tokens(..., role="user")`), `src/auth.py:40` (payload'a yazılıyor). Doğrulama yok: `src/auth.py:63-96` `verify_token()` yalnızca `type`, `aud`, `iss`, `jti` kontrol ediyor. Repo genelinde `role="admin"` çağrısı **bulunamadı**. |
| **Risk** | Yarı-uygulanmış yetkilendirme yüzeyi. Gelecekte "token'da rol var" varsayımıyla yazılacak bir kontrol sessizce etkisiz kalır. |
| **Olasılık** | Orta (bugün istismar yolu **tespit edilmedi**; risk gelecekteki yanlış varsayıma karşı) | **Etki** | Yüksek |
| **Durum** | **AÇIK** |
| **Azaltma** | Ya claim'i kaldır (dürüst durum), ya `verify_token()` içinde allowlist ile doğrula + `require_role()` bağımlılığı ekle. B2B öncesi ikincisi zorunlu. |
| **Sahip** | `SEC` |
| **Doğrulama** | Bağımsız güvenlik testiyle **doğrulanması gerekiyor** |

### RSK-006 · Admin okumaları denetim izi bırakmıyor, admin kimliği tekil değil

| Alan | İçerik |
|---|---|
| **Kategori** | Güvenlik / Gizlilik |
| **Kanıt** | `src/routers/beta_admin.py:8` ("No insert/update/delete" → log da yazılmıyor); `src/admin_auth.py:22-25` + `src/config.py:90` (tek paylaşılan statik token); `src/routers/analytics.py:70-110` (admin uçlarında kayıt yok) |
| **Risk** | Admin panelinden tüm kullanıcıların etkileşim metinleri okunabiliyor (`src/database.py:501-551`, hesap filtresi yok) ancak "kim, ne zaman, kimin verisini okudu" sorusu **teknik olarak cevaplanamıyor**. |
| **Olasılık** | Yüksek (her admin oturumunda gerçekleşiyor) | **Etki** | Yüksek |
| **Durum** | **AZALTILMIŞ** — psödonimleştirme (`beta_admin.py:101-104`) ve metadata allowlist (`:57-88`) sızıntı yüzeyini daraltıyor; ancak `istek`/`cevap` ham metni dönüyor (`:147-149`) |
| **Azaltma** | Tekil admin kimliği (kişi başına token veya JWT rolü) + `data_access_log` append-only tablosu |
| **Sahip** | `SEC` |

### RSK-007 · TİTCK / Türkçe ilaç kapsamının olmaması

| Alan | İçerik |
|---|---|
| **Kategori** | Klinik ürün / RAG |
| **Kanıt** | Aktif kural seti **6 etken madde**: `src/medical_knowledge/data/high_risk_medications.json` (`version: high_risk_medications:v2`) → warfarin, atorvastatin, metformin, levothyroxine, ciprofloxacin (caution), linezolid (avoid). RAG resmi kaynakları FDA/EAACI/KDIGO ağırlıklı (`data/rag_candidates/official/` — 8 PDF, tamamı yabancı). Türkçe marka eşlemesi yalnızca `src/medical_knowledge/normalizer.py:27-30` seviyesinde (ör. `coumadin`, `kumadin` → `warfarin`). |
| **Risk** | Türk kullanıcı "Glifor", "Euthyrox", "Ferro Sanol" gibi yerel marka adı yazdığında etken madde çözümlenemezse kural tetiklenmez → **sessiz negatif** (uyarı üretilmemesi), yanlış uyarıdan daha tehlikelidir. |
| **Olasılık** | Yüksek | **Etki** | Yüksek (klinik) |
| **Durum** | **AÇIK** |
| **Azaltma** | TİTCK KÜB/KT ve etkin madde listelerinden marka→etken madde eşleme tablosu; normalizer'ın bu tabloyla beslenmesi; eşleşmeyen ilaç adında **belirsizlik dili + profesyonele yönlendirme** (fail-safe). |
| **Sahip** | `CLIN` + `AI` |
| **Test boşluğu** | `test_titck_brand_to_active_ingredient` (`docs/audit/test_quality_audit.md:39`) — **mevcut değil** |

### RSK-008 · İlaç-besin senaryo kütüğü uzman onayı bekliyor

| Alan | İçerik |
|---|---|
| **Kategori** | Klinik içerik / Yönetişim |
| **Kanıt** | `docs/drug_food_scenarios.csv` — başlık dahil **5 satır**: DF-001 (warfarin/K vitamini), DF-002 (greyfurt), DF-003 (MAOI/tiramin) ve bir şablon satırı (DF-004). Tümü `expert_status=pending_review`. |
| **Risk** | Blueprint'teki 11 öncelikli senaryonun (`docs/audit/drug_database_blueprint.md:86-113`) yalnızca 3'ü kütükte, hiçbiri onaylanmamış. Klinik içerik uzman onayı olmadan genişletilirse tıbbi yanlış yönlendirme riski doğar. |
| **Olasılık** | Orta | **Etki** | Yüksek (klinik) |
| **Durum** | **AÇIK** |
| **Not — Düzeltme** | `docs/audit/executive_summary.md` bu dosyayı daha önce "100+ senaryo iskeleti" olarak tanımlamıştı; düzeltildi. Gerçek içerik 3 aktif taslak + 1 şablondur. Bkz. `docs/audit/evidence_index.md` Bölüm 4 (C-09). |
| **Azaltma** | Uzman inceleme kuyruğu + `expert_review_status` alanının kural motoruna bağlanması: `pending_review` kayıtlar **kullanıcıya kesin dil ile sunulmaz**. |
| **Sahip** | `CLIN` + `PO` |

### RSK-009 · Multi-tenancy / RBAC şemada yok (B2B engelleyici)

| Alan | İçerik |
|---|---|
| **Kategori** | Güvenlik / Mimari |
| **Kanıt** | `dietitians`, `consents`, `access_grants`, `tenants`, `audit_log` tabloları **Kanıt bulunamadı** (`src/database.py:78-270` + `alembic/versions/*` tam taraması). `grep -rniE "\brole\b\s*(TEXT|VARCHAR)|is_admin|user_role" src/ alembic/` → NO MATCH. Önceki tespit: `docs/audit/security_privacy_audit.md:37` (SEC-03). |
| **Risk** | Diyetisyen-danışan modeli bugün **inşa edilemez**; inşa edilirse RSK-001'e (P0) dönüşür. |
| **Olasılık** | Yüksek | **Etki** | Yüksek |
| **Durum** | **AÇIK** |
| **Azaltma** | `docs/audit/dietitian_b2b_blueprint.md` Bölüm 4-6 |
| **Sahip** | `SEC` + `DB` |
| **Test boşluğu** | `test_dietitian_client_data_isolation` (`docs/audit/test_quality_audit.md:40`) — **mevcut değil** |

### RSK-010 · JWT secret fallback'i (staging/test ortamı)

| Alan | İçerik |
|---|---|
| **Kategori** | Güvenlik / Konfigürasyon |
| **Kanıt** | `src/config.py:158` — `return "curemenu_local_dev_secret_do_not_use_in_production"` |
| **Risk** | Production için `validate_startup_security()` (`src/config.py:160`) koruma sağlıyor; ancak staging/beta ortamında secret tanımlanmazsa bilinen sabit anahtar kullanılır → token forge riski. |
| **Olasılık** | Düşük-Orta | **Etki** | Yüksek |
| **Durum** | **AZALTILMIŞ** — production fail-fast kontrolü mevcut (`src/config.py:160-195`) |
| **Azaltma** | Fallback'i yalnızca `APP_ENV=local` ile sınırla; staging/test'te de rastgele secret zorunlu kıl. |
| **Sahip** | `SEC` |

---

## 4. P2 — Kalite, Bakım ve Maliyet Riskleri

| ID | Risk | Kanıt | Olasılık / Etki | Durum | Azaltma | Sahip |
|---|---|---|---|---|---|---|
| **RSK-011** | God Router / God Module — `chat.py` 1.519, `tools.py` 1.374, `database.py` 1.114 satır | `src/routers/chat.py`, `src/routers/tools.py`, `src/database.py` (satır sayıları doğrulandı) | Yüksek / Orta | AÇIK | Servis + repository katmanı ayrımı (`docs/audit/architecture_audit.md:65-76`) | `BE` |
| **RSK-012** | `require_admin` `Depends()` olarak tanımlı değil — OpenAPI'de güvenlik görünmüyor, yeni endpoint'te unutulabilir | `src/routers/beta_admin.py:218, 235, 279, 310` | Orta / Yüksek | AÇIK | `APIRouter(dependencies=[Depends(require_admin)])` | `SEC` |
| **RSK-013** | Admin akışında ham `telefon` listesi belleğe alınıyor (yanıta serialize **edilmiyor**) | `src/database.py:492-498`, `src/routers/beta_admin.py:249-253` | Düşük / Yüksek | AZALTILMIŞ | Psödonim→hesap eşlemesini DB tarafında HMAC ile çöz | `SEC` |
| **RSK-014** | Regex tabanlı redaction sınırı — standart dışı Türkçe metinde PII/PHI kaçağı | `src/privacy/redaction.py` | Orta / Yüksek | AZALTILMIŞ | Türkçe NER tabanlı hibrit katman | `SEC` |
| **RSK-015** | Prompt injection — NeMo Guardrails kapalı | `src/routers/chat.py`, `src/curebot_intent.py`; `ENABLE_NEMO_GUARDRAILS=False` | Orta / Orta | AZALTILMIŞ — deterministik gıda kural katmanı LLM'i nihai karar verici olmaktan çıkarıyor (`src/quality/food_constraints.py:145`) | Girdi ayırıcıları (`<user_input>`) + giriş denetleyicisi | `AI` + `SEC` |
| **RSK-016** | Bellek tabanlı rate limiter — dağıtık ortamda paylaşılamaz | `src/config.py:46` (`RATE_LIMIT_STORAGE_URI: Optional[str] = None`) | Orta / Orta | AÇIK | Production'da Redis zorunlu | `BE` |
| **RSK-017** | Chat turn başına 2-3 LLM çağrısı — latency 3-5 sn, token maliyeti | `docs/audit/chatbot_rag_audit.md:60` | Yüksek / Orta | AÇIK | Niyet tespiti için deterministik fast-path | `AI` |
| **RSK-018** | Sürekli halüsinasyon/citation değerlendirmesi CI'da yok | `data/eval/golden_dataset_v1.json` + `data/eval/adversarial_dataset_v1.json` **var**, CI bağlantısı **Kanıt bulunamadı** | Orta / Yüksek | AÇIK | DeepEval/RAGAS benchmark'ını CI gate'ine bağla | `AI` + `QA` |
| **RSK-019** | Senkron kütüphaneler (PyMuPDF, ChromaDB) async endpoint içinde | `src/routers/tools.py:88` (`fitz.open`), `src/memory.py:64-81` | Düşük / Orta | AZALTILMIŞ — `run_in_threadpool` ile devrediliyor | Yoğun yükte thread havuzu izleme | `BE` |

---

## 5. P3 — Teknik Borç

| ID | Risk | Kanıt | Durum | Azaltma | Sahip |
|---|---|---|---|---|---|
| **RSK-020** | Magic number'lar merkezi konfigürasyonda değil | `src/routers/tools.py:59` (`MAX_HEALTH_RECORD_BYTES`), `:63` (`MODEL_CALL_TIMEOUT_SECONDS = 55`), `src/graph.py:12` (`MAX_DENEME = 3`) | AÇIK | `src/config.py` `Settings` nesnesine taşı | `BE` |
| **RSK-021** | Sohbet geçmişi ham metin, son 6 mesaj — token büyümesi ve konu sapması | `src/nodes.py:81` (`son_n: int = 6`) | AÇIK | Sliding-window özetleme | `AI` |
| **RSK-022** | Repo kökünde ölü dosya ve binary kalıntıları | `clean_db.py`, `temp_collect.txt`, `healmenu_latest.zip`, `railway_healmenu_readonly.db*` (`docs/audit/dead_code_report.md:10-16`) | AÇIK | `.gitignore` + `scripts/` altına taşıma. **Silme kararı kullanıcıya aittir** — bu denetim dosya silmez. | `BE` |
| **RSK-023** | `except Exception` ile JSON parse hatalarının genelleştirilmesi | `src/nodes.py:763-765` (`RuntimeError("Plan format validation failed")`), `src/curebot_intent.py:515-520` | KABUL EDİLDİ (kısmen) — `curebot_intent.py:516` `json.JSONDecodeError`'ı **spesifik** yakalıyor (iyi pratik); `nodes.py:763` genel | Hata tipi ayrıştırmasını `nodes.py`'de de spesifikleştir | `BE` |

---

## 6. Kök Neden Analizi

Aynı problem birden fazla yerde göründüğünde kök neden ayrıca kaydedilmiştir.

### KÖK-A · Tek eksenli sahiplik + denormalize profil deposu
**Etkilediği riskler:** RSK-003, RSK-004, RSK-009, RSK-001 (dolaylı)
Her tablo `telefon` üzerinden sahiplenir ve profil tek JSON blob'undadır (`src/database.py:91`). Bu iki karar birlikte; ilişkisel sorgulamayı, satır seviyesi güvenliği ve çok-kiracılı erişimi aynı anda imkânsız kılar. **Tek bir düzeltme (PostgreSQL + normalizasyon) dört riski birden kapatır.**

### KÖK-B · Yetkilendirmenin uygulama gövdesine gömülmesi
**Etkilediği riskler:** RSK-005, RSK-006, RSK-012
Yetki kontrolü ne token'da doğrulanıyor (`role` okunmuyor), ne bağımlılık olarak bildiriliyor (`require_admin` gövdede), ne de kaydediliyor (erişim logu yok). Üç bulgu tek bir eksikliğin görünümüdür: **bildirimsel (declarative) bir yetkilendirme katmanının olmaması.**

### KÖK-C · Şema değişikliğinin iki ayrı yoldan yapılması
**Etkilediği riskler:** RSK-002, ayrıca `src/database.py:98` `ALTER TABLE` fallback'i (`docs/audit/dead_code_report.md:36`)
Tablolar hem Alembic hem `_ensure_db()` tarafından oluşturuluyor. `_ensure_db()` çalıştığı için drift **günlük kullanımda görünmez** — yalnızca temiz kurulumda patlar. Sessiz kalan bir tutarsızlık, gürültülü olandan risklidir.

### KÖK-D · Klinik içeriğin veri değil kod olması
**Etkilediği riskler:** RSK-007, RSK-008
6 kural bir JSON dosyasında (`src/medical_knowledge/data/high_risk_medications.json`), senaryo kütüğü ayrı bir CSV'de (`docs/drug_food_scenarios.csv`), Türkçe marka eşlemesi ise Python sözlüğünde (`src/medical_knowledge/normalizer.py:27-30`). Üç ayrı yerde, versiyonlanmış tek bir klinik içerik deposu yok. Uzman onay durumu (`expert_review_status`) kural motoruna bağlı değil.

---

## 7. Kabul Edilmiş Riskler (Bilinçli Tasarım Kararları)

Aşağıdakiler **hata değil**, gerekçesi kayda geçmiş bilinçli kararlardır:

| Karar | Kanıt | Gerekçe |
|---|---|---|
| Telemetri hatalarının yutulması | `src/llm_telemetry.py:146` (`except Exception as exc: # telemetry is strictly non-critical`) | Telemetri arızası ürün akışını **çökertmemeli**. Doğru öncelik sıralaması. |
| Çoklu instance'ın kod düzeyinde engellenmesi | `src/config.py:195` | Sessizce bozulmak yerine gürültülü şekilde durmak (fail-fast). |
| Admin panelinin salt-okunur olması | `src/routers/beta_admin.py:8` | Yazma yüzeyi olmayan panel, yetki istismarının etkisini sınırlar. |
| Türkçe karakterli fonksiyon alias'ı | `src/graph.py:64` (`kural_kontrolü = kural_kontrolu`) | Geriye dönük uyumluluk; dokümante edilmiş. |
| `pending_review` senaryoların kullanıcıya kesin dille sunulmaması | `docs/drug_food_scenarios.csv` (`source_required=true`, `professional_referral_required=true`) | Fail-safe klinik dil politikası. |

---

## 8. Kütük Bakım Kuralları

1. Her yeni risk **dosya:satır kanıtı** ile eklenir; kanıtsız risk `DOĞRULANMALI` olarak işaretlenir.
2. Bir risk kapatıldığında satır silinmez; `KAPANDI` durumuna alınır ve kapatan commit referansı eklenir.
3. Kök neden grubundaki bir risk kapatılırken grubun diğer üyeleri yeniden değerlendirilir.
4. `CLIN` sahipli riskler yalnızca uzman onayıyla kapatılabilir; teknik ekip tek başına kapatamaz.
5. `LEGAL` doğrulaması gereken maddeler için bu belge **hukuki uyum garantisi vermez**; yalnızca teknik durumu raporlar.
