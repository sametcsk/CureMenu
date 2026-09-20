# CureMenu — Konsolide Eylem Planı (Consolidated Action Plan)

**Dosya:** `docs/audit/CONSOLIDATED_ACTION_PLAN.md`
**Amaç:** 14 denetim raporundaki tüm bulguların **tek bir uygulanabilir görev listesine** indirgenmesi. Her görev için dosya:satır kanıtı, bağımlılık, tahmini efor, başarı kriteri ve sorumlu rol.
**Kaynak:** `risk_register.md` (23 risk) + `prioritized_roadmap.md` (20 iş paketi) + `evidence_index.md` (düzeltmeler) + alan raporları.
**Yöntem:** Bu belge yeni denetim yapmaz, kod değiştirmez. Kanıtlar mevcut raporlardan alınmıştır; her kanıt `evidence_index.md` ile çapraz kontrol edilmiştir.

---

## 0. Okuma Kılavuzu

**Öncelik tanımları:**

| Seviye | Tanım |
|---|---|
| **P0** | Kritik güvenlik, veri kaybı veya ciddi tıbbi yanlış yönlendirme riski |
| **P1** | Üretime çıkışı veya temel güvenilirliği engelleyen sorun |
| **P2** | Önemli kalite, bakım veya performans sorunu |
| **P3** | İyileştirme ve uzun vadeli teknik borç |

**Sorumlu roller:** `BE` Backend · `DB` Veri Tabanı · `SEC` Güvenlik · `AI` LLM/RAG · `QA` Test · `CLIN` Klinik Danışman · `LEGAL` Hukuk/KVKK · `PO` Ürün Sahibi

**Efor birimi:** 1 AG = 1 kişi-gün (tek kurucu-geliştirici varsayımı). Tahminler **kaba büyüklük sırasıdır, taahhüt değildir.**

**Görev kimliği:** `A-xx`. Yol haritası karşılığı (`G-01`, `V-02`, ...) ve risk kimliği (`RSK-xxx`) her satırda verilmiştir. Yol haritasında karşılığı olmayan görevler **"Yeni"** olarak işaretlenmiştir.

---

## 1. Yönetici Özeti

| Öncelik | Görev sayısı | Toplam efor | Not |
|---|---|---|---|
| **P0** | 1 | 0,5 AG | Önleyici sıralama kuralı — henüz ihlal edilmedi |
| **P1** | 15 | ~48-72 AG (+dış kaynak) | Üretim ve B2B engelleyiciler |
| **P2** | 11 | ~37-56 AG | Kalite, maliyet, ticarileşme |
| **P3** | 4 | ~4-6 AG | Teknik borç |
| **Toplam** | **31** | **~90-135 AG** | |

**Kritik yol:** `A-01 → A-06 → A-09 → A-10 → A-11 → A-19 → A-12` ≈ 40-55 AG
**Paralel klinik hat:** `A-05 → A-07 → A-13` ≈ 15-22 AG — tek geliştirici varsayımında **klinik hattın önceliklendirilmesi önerilir** (RSK-007 sessiz negatif riski, `risk_register.md:128`).

---

## 2. P0 — Kritik

### A-00 · B2B sıralama kapısını yazılı kurala dönüştür

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-001 (`risk_register.md:42-54`) · `dietitian_b2b_blueprint.md:289` · Yeni (kuralın yazılı hale getirilmesi) |
| **Sorun** | Klinik iş akışı (`practitioner_notes`, `plan_approvals`) denetim izi ve onam kaydı devreye alınmadan yazılırsa, özel nitelikli sağlık verisi izin kaydı ve erişim izi olmadan üçüncü kişilerle paylaşılmış olur. Geri dönüşü tüm paylaşım geçmişinin yeniden inşasını gerektirir. |
| **Kanıt** | `src/routers/beta_admin.py:8` (okumalar hiçbir yere yazılmıyor) · `src/admin_auth.py:22-25` (tek paylaşılan token, admin kimliği yok) · onam/izin tablosu **Kanıt bulunamadı**: `evidence_index.md:161-181` grep sonuçları |
| **Bugünkü durum** | **Aktif ihlal YOKTUR** — B2B kodu yazılmamıştır. Risk önleyicidir. |
| **Bağımlılıklar** | Yok — hemen yapılabilir |
| **Efor** | 0,5 AG |
| **Başarı kriteri** | `CONTRIBUTING`/CI kuralı olarak yazılı: A-19 (B-01) başlatılamaz — A-09 ve A-10 `KAPANDI` işaretlenmeden. Kod incelemesi kontrol listesine eklenmiş. |
| **Sorumlu** | `PO` + `SEC` |
| **Doğrulama** | Hukuk müşaviri ve KVKK uzmanı onayı **gerekiyor** (`OPEN_QUESTIONS.md` §4) |

---

## 3. P1 — Üretim Engelleyiciler

### A-01 · Alembic migration zincirini tamamla

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-002 · `prioritized_roadmap.md` G-01 · KÖK-C |
| **Sorun** | Temiz bir staging/production ortamında `alembic upgrade head` çalıştırıldığında 4 tablo oluşmaz; uygulama runtime'da `no such table` verir. `_ensure_db()` bu boşluğu maskelediği için hata **en kötü anda** (yeni ortam) ortaya çıkar. |
| **Kanıt** | `alembic/versions/` yalnızca 2 dosya (`evidence_index.md:139`) · `analytics_events` `src/database.py:172-185` · `llm_usage` `src/database.py:202-226` · `saved_artifacts` `src/database.py:240-250` · `media_assets` `src/database.py:255-266` · kod bunu kabul ediyor: `src/database.py:78-79` |
| **Bağımlılıklar** | Yok — **hemen başlanabilir** |
| **Efor** | 1-2 AG |
| **Başarı kriteri** | Boş veritabanında `alembic upgrade head` + tam test paketi yeşil; CI'da "temiz kurulum" adımı mevcut; `_ensure_db()` yalnızca yerel geliştirme fallback'i olarak işaretlenmiş |
| **Risk** | Mevcut production DB ile migration state uyuşmazlığı → `alembic stamp` ile mevcut ortam işaretlenmelidir |
| **Sorumlu** | `DB` |

### A-02 · `role` claim'i kararını ver ve uygula

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-005 · B2B-SEC-01 · `prioritized_roadmap.md` G-02 · KÖK-B |
| **Sorun** | Üretilen ama hiç okunmayan claim, gelecekte "rol var" varsayımıyla yazılacak kontrolü **sessizce etkisiz kılar**. Yarı-uygulanmış yetkilendirme yüzeyi. |
| **Kanıt** | Üretim: `src/auth.py:29` (`create_tokens(user_id, role="user")`), `src/auth.py:40` (`"role": role`) · Doğrulama yok: `src/auth.py:63-96` yalnızca `type`, `aud`, `iss`, `jti` kontrol ediyor (`evidence_index.md` E-04, E-05) · repo genelinde `role="admin"` çağrısı **bulunamadı** |
| **Bağımlılıklar** | Yok |
| **Efor** | 0,5-1 AG |
| **Başarı kriteri** | `test_role_claim_enforced` geçiyor: el ile düzenlenmiş `role: admin` token 401 alıyor **veya** claim hiç taşınmıyor |
| **Risk** | Doğrulama eklenirken mevcut token'ların geçersizleşmesi → geçiş penceresi planlanmalı |
| **Sorumlu** | `SEC` |
| **Not** | Bugün istismar edilebilir yükseltme yolu **tespit edilmemiştir** (U-03); bağımsız doğrulama A-12'de |

### A-03 · Ortam secret'larını sıkılaştır

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-010 · SEC-01 · `prioritized_roadmap.md` G-04 |
| **Sorun** | Production için `validate_startup_security()` koruma sağlıyor; ancak staging/beta ortamında secret tanımlanmazsa **bilinen sabit anahtar** kullanılır → token forge riski. |
| **Kanıt** | `src/config.py:158` → `return "curemenu_local_dev_secret_do_not_use_in_production"` (`evidence_index.md` E-12) · koruma: `src/config.py:160` (E-10) |
| **Bağımlılıklar** | Yok |
| **Efor** | 0,5 AG |
| **Başarı kriteri** | `APP_ENV != local` ve secret yoksa başlatma `ValueError` ile duruyor; `docs/RAILWAY_DEPLOYMENT_CHECKLIST.md` güncel |
| **Risk** | Mevcut staging ortamının çalışmaz hale gelmesi → secret önceden tanımlanmalı |
| **Sorumlu** | `SEC` |

### A-04 · Eşzamanlı profil güncelleme testi ve köprü kilit

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-003 (köprü önlem) · `prioritized_roadmap.md` G-05 · `test_quality_audit.md:38` |
| **Sorun** | Tüm profil tek JSON blob'unda read-modify-write ile güncelleniyor → eşzamanlı iki güncellemede **kayıp güncelleme (lost update)**. Normalizasyon (A-06) uzun iştir; bu köprü önlemdir. |
| **Kanıt** | `src/database.py:91` (`profil_data TEXT`) · `src/database.py:353` (`profil.model_dump_json()`) (`evidence_index.md` E-27, E-28) · `test_concurrent_profile_updates` **mevcut değil** |
| **Bağımlılıklar** | Yok |
| **Efor** | 1-2 AG |
| **Başarı kriteri** | `test_concurrent_profile_updates` kırmızıdan yeşile geçiyor; eşzamanlı iki güncellemede ikinci istek ya birleşiyor ya 409 dönüyor |
| **Risk** | Aşırı katı kilit → gereksiz 409. **Merge stratejisi tercih edilmeli.** |
| **Sorumlu** | `DB` + `QA` |

### A-05 · TİTCK marka → etken madde eşlemesi

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-007 · `prioritized_roadmap.md` V-02 · KÖK-D · `test_quality_audit.md:39` |
| **Sorun** | Türk kullanıcı "Glifor", "Euthyrox", "Ferro Sanol" gibi yerel marka adı yazdığında etken madde çözümlenemezse kural **tetiklenmez** → **sessiz negatif** (uyarı üretilmemesi), yanlış uyarıdan daha tehlikelidir. |
| **Kanıt** | Aktif kural seti 6 etken madde: `src/medical_knowledge/data/high_risk_medications.json` (`evidence_index.md` E-48) · Türkçe eşleme yalnızca `src/medical_knowledge/normalizer.py:27-30` (`coumadin`/`kumadin`/`jantoven` → `warfarin`, E-49) |
| **Bağımlılıklar** | Yok — A-06'dan **bağımsız başlatılabilir** |
| **Efor** | 5-8 AG (TİTCK verisi PDF/Excel formatında; efor parsing ve normalizasyondadır) |
| **Başarı kriteri** | `test_titck_brand_to_active_ingredient` yeşil; ilk 6 etken maddenin Türkiye'deki yaygın markalarının **tamamı** çözümleniyor; eşleşmeyen ilaç adında sistem **belirsizlik dili + profesyonele yönlendirme** üretiyor |
| **Risk** | TİTCK verisi API değil dosya → güncelleme manuel kalabilir. **Eşleme hatası yanlış klinik uyarı üretir; uzman örneklem doğrulaması zorunludur** (`OPEN_QUESTIONS.md` §3). |
| **Sorumlu** | `CLIN` + `AI` |
| **Neden erken** | En yüksek klinik etki; `prioritized_roadmap.md:18` sıralama kuralı: "klinik güvenlik, özellikten önce" |

### A-06 · PostgreSQL geçişi + profil normalizasyonu

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-003, RSK-004, RSK-009 (+RSK-001 dolaylı) · `prioritized_roadmap.md` V-01 · **KÖK-A** |
| **Sorun** | Tek müdahale **dört riski birden** kapatır: lost update, tam tablo taraması, FK/constraint uygulanamaması ve satır seviyesi güvenliğin (RLS) imkânsızlığı. |
| **Kanıt** | `src/database.py:91` (JSON blob) · `src/models.py:52-66` (`AileUyesi` ayrı tablo değil, E-40) · `src/config.py:195` (çoklu instance engeli, E-11) · B2B engeli: `dietitian_b2b_blueprint.md:126-128` |
| **Bağımlılıklar** | **A-01** (temiz migration zinciri) |
| **Efor** | 8-12 AG |
| **Başarı kriteri** | `users`, `family_members`, `user_allergies`, `user_diseases`, `user_medications` canlı; "warfarin kullanan kullanıcılar" sorgusu tam tablo taraması olmadan çalışıyor; tüm testler yeşil; `src/config.py:195` çoklu instance kısıtı kalkabiliyor |
| **Risk** | **En büyük tek risk kalemi.** Veri göçünde profil kaybı. Geri alma planı ve göç öncesi **doğrulanmış** yedek zorunlu. Aşamalı (dual-write) geçiş önerilir. |
| **Sorumlu** | `DB` |

### A-07 · Klinik içerik deposunu tek yere topla

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-008 · `prioritized_roadmap.md` V-03 · **KÖK-D** |
| **Sorun** | Klinik içerik **üç ayrı yerde**: 6 kural JSON'da, senaryo kütüğü CSV'de, marka eşlemesi Python sözlüğünde. `expert_review_status` kural motoruna **bağlı değil** → onaylanmamış içerik sessizce yayına çıkabilir. |
| **Kanıt** | `src/medical_knowledge/data/high_risk_medications.json` · `docs/drug_food_scenarios.csv` (3 senaryo + 1 şablon, tümü `pending_review` — `evidence_index.md` C-09) · `src/medical_knowledge/normalizer.py:27-30` · hedef şema: `drug_database_blueprint.md:12-57` |
| **Bağımlılıklar** | **A-05** (eşleme tablosu aynı depoya girer) |
| **Efor** | 4-6 AG |
| **Başarı kriteri** | `expert_review_status != approved` olan hiçbir kayıt kullanıcıya **kesin dille** sunulmuyor (testle kanıtlanır); `drug_database_blueprint.md`'deki canonical alanlar (`evidence_level`, `version_id`, `reviewer_id`, `source_document`) şemada mevcut |
| **Risk** | Onay iş akışı olmadan depo kurulursa onaylanmamış içerik yayına çıkar → **fail-closed varsayılan zorunlu** |
| **Sorumlu** | `CLIN` + `BE` |

### A-08 · TİTCK KÜB/KT belgelerini RAG'e dahil et

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-007 · `prioritized_roadmap.md` V-04 · `chatbot_rag_audit.md:62` |
| **Sorun** | RAG resmi kaynakları bugün **tamamen yabancı**; Türk kullanıcının kullandığı yerli marka isimleri ve KÜB/KT uyarıları RAG'den gelmiyor. |
| **Kanıt** | `data/rag_candidates/official/` — 8 PDF: FDA (6), EAACI (1), KDIGO (1); **Türkçe/TİTCK kaynağı yok** (`evidence_index.md:134`) · koleksiyonlar: `src/memory.py:189-197` (E-26) |
| **Bağımlılıklar** | **A-05** (hangi ilaçların önceliklendirileceği) |
| **Efor** | 3-5 AG |
| **Başarı kriteri** | Türkçe marka adıyla sorulan ilaç-besin sorusunda **Türkçe resmi kaynak citation'ı** dönüyor; `data/rag_source_policy.json` güncel |
| **Risk** | **KÜB/KT belgelerinin lisans ve yeniden yayımlama koşulları doğrulanmalı** (`OPEN_QUESTIONS.md` §4.1) |
| **Sorumlu** | `AI` + `LEGAL` |

### A-09 · `data_access_log` — append-only erişim izi

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-006 · B2B-SEC-02 · `prioritized_roadmap.md` D-01 · **KÖK-B** |
| **Sorun** | Admin panelinden tüm kullanıcıların etkileşim metinleri okunabiliyor, ancak **"kim, ne zaman, kimin verisini okudu" teknik olarak cevaplanamıyor.** Admin kimliği tekil değil (tek paylaşılan statik token). |
| **Kanıt** | `src/routers/beta_admin.py:8` ("Read-only… No insert/update/delete" → log da yazılmıyor, E-43) · `src/admin_auth.py:22-25` + `src/config.py:90` (E-16, E-17) · `src/routers/analytics.py:70-110` (admin uçlarında kayıt yok) · hesap filtresi yok: `src/database.py:501-551` (E-46) · ham metin dönüyor: `src/routers/beta_admin.py:147-149` · alan listesi: `dietitian_b2b_blueprint.md:258-269` |
| **Bağımlılıklar** | **A-06, A-02** |
| **Efor** | 4-6 AG |
| **Başarı kriteri** | `test_access_log_written_on_every_read` yeşil; `result=denied` kayıtları **da** yazılıyor; log yazımı başarısız olursa istek **fail-closed** |
| **Risk** | Log yazımı kritik yola latency ekler; ancak telemetriden farklı olarak burada **"best-effort" kabul edilemez** — denetim izi kaybı sessiz olmamalıdır |
| **Sorumlu** | `SEC` + `DB` |

### A-10 · Onam ve erişim izni modeli

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-009 · `prioritized_roadmap.md` D-02 · `security_privacy_audit.md:47,50` |
| **Sorun** | Versiyonlu onam günlüğü **yok**; paylaşılan verinin geri çekilmesi (revocation) **eksik kontrol** olarak işaretlenmiştir. B2B'nin ön koşuludur. |
| **Kanıt** | `consents`/`access_grants` tabloları **Kanıt bulunamadı** (`evidence_index.md:161-181` grep) · hedef şema: `dietitian_b2b_blueprint.md:165-177` · invaryantlar: `dietitian_b2b_blueprint.md:213-219` |
| **Bağımlılıklar** | **A-06, A-09** |
| **Efor** | 6-8 AG |
| **Başarı kriteri** | `test_grant_revocation_immediate` ve `test_grant_scope_is_allowlist` yeşil; onam geri çekilince bağlı grant'lar **aynı transaction'da** kapanıyor |
| **Risk** | Scope'un **blacklist** olarak tasarlanması → yeni veri tipi otomatik paylaşıma açılır. **Allowlist zorunlu.** |
| **Sorumlu** | `SEC` + `DB` + `LEGAL` |

### A-11 · Tenant izolasyonu ve Row-Level Security

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-009 · `prioritized_roadmap.md` D-03 · `dietitian_b2b_blueprint.md:240-250` |
| **Sorun** | Uygulama katmanı hatasında kiracı sızıntısını **veritabanının** engellemesi gerekir (ikinci savunma hattı). |
| **Kanıt** | `tenant_id` kolonu **Kanıt bulunamadı** (`evidence_index.md:163-164` grep → NO MATCH) · ön koşul: SQLite'ta RLS **yoktur** (`dietitian_b2b_blueprint.md:250`) |
| **Bağımlılıklar** | **A-06 (PostgreSQL şart), A-10** |
| **Efor** | 4-6 AG |
| **Başarı kriteri** | `test_tenant_rls_enforced_at_db`: `tenant_id` filtresi olmayan **ham SQL bile** 0 satır döndürüyor |
| **Risk** | Bağlantı havuzunda `SET LOCAL` sızıntısı → **transaction-scoped** ayar zorunlu, testle kanıtlanmalı |
| **Sorumlu** | `DB` + `SEC` |

### A-12 · Bağımsız güvenlik denetimi / sızma testi

| Alan | İçerik |
|---|---|
| **Kaynak** | U-03 · RSK-005, RSK-009 doğrulaması · `prioritized_roadmap.md` H-01 |
| **Sorun** | **Bu denetim serisi bir kod incelemesidir, sızma testi değildir.** `role` claim'i ve tenant izolasyonu için bağımsız doğrulama gereklidir. |
| **Kanıt** | `evidence_index.md:119` (U-03: "Kod incelemesinde istismar yolu bulunamamıştır; ancak bu bir sızma testi değildir") |
| **Bağımlılıklar** | **A-11, A-19** |
| **Efor** | Dış kaynak — 5-10 AG koordinasyon |
| **Başarı kriteri** | Kritik ve yüksek bulgu kalmamış; rapor arşivlenmiş; kapatma kayıtları `risk_register.md`'ye işlenmiş |
| **Risk** | Pilot **sonrası** yapılırsa bulgular canlı veriyle karşılaşmış olur → **pilot öncesi** planlanmalı |
| **Sorumlu** | `SEC` + `PO` |

### A-13 · Uzman doğrulama sürecini kurumsallaştır

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-008 · `prioritized_roadmap.md` H-02 · **KÖK-D** |
| **Sorun** | Bugün 6 kural ve 3 senaryo `pending_review` durumunda; onay süreci **kişiye bağlı**, versiyonlanmamış ve geri alınamaz. |
| **Kanıt** | `docs/drug_food_scenarios.csv` — tümü `expert_status=pending_review` (`risk_register.md:140`) · blueprint'teki 11 senaryonun yalnızca 3'ü kütükte (`drug_database_blueprint.md:86-113`) |
| **Bağımlılıklar** | **A-07** |
| **Efor** | 5-8 AG (+ uzman zamanı) |
| **Başarı kriteri** | Her yayınlanan klinik kural için **onaylayan uzman, tarih, kaynak belge ve versiyon** kayıtlı; onaysız kural yayına çıkamıyor |
| **Risk** | **Tek uzmana bağımlılık** → en az iki bağımsız gözden geçiren hedeflenmeli |
| **Sorumlu** | `CLIN` + `PO` |
| **Kural** | `CLIN` sahipli görevler teknik ekip tarafından **tek başına kapatılamaz** (`risk_register.md:243`) |

### A-14 · Hukuki ve regülasyon çerçevesi

| Alan | İçerik |
|---|---|
| **Kaynak** | `prioritized_roadmap.md` H-04 · `security_privacy_audit.md:47,50` |
| **Sorun** | Versiyonlu açık rıza onay günlüğü ayrı tabloda tutulmuyor; üçüncü taraf LLM (Google Gemini) veri işleme sözleşmesi (DPA) **belgelenmemiş**. |
| **Kanıt** | `security_privacy_audit.md:47` (consent log yok) · `security_privacy_audit.md:50` (DPA eksik) · saklama sınıfları: `database_audit.md:55-65` |
| **Bağımlılıklar** | **A-10** |
| **Efor** | Dış kaynak — 3-5 AG koordinasyon |
| **Başarı kriteri** | Hukuk müşaviri onaylı belgeler mevcut (onam metinleri, DPA, saklama politikası, tıbbi cihaz sınırının yazılı teyidi); ürün metinleri bu çerçeveyle tutarlı |
| **Risk** | **Bu denetim hukuki uyum garantisi vermez.** Karar hukuk müşavirinindir. |
| **Sorumlu** | `LEGAL` + `PO` |

### A-15 · Denetim raporlarındaki hatalı atıf ve sayıları düzelt

| Alan | İçerik |
|---|---|
| **Kaynak** | `evidence_index.md` §4 (C-01..C-10) · Yeni görev |
| **Sorun** | 6 hatalı/eskimiş atıf ve 3 sayısal hata tespit edilmişti; kaynak raporlara düzeltmeler uygulandı. |
| **Kanıt** | C-01 `data/high_risk_medications.json` → `src/medical_knowledge/data/...` · C-02 `auth.py:21`→`:17` · C-03 `database.py:289`→`:163-168`,`:277-306` · C-04 `database.py:353`→`:91` · C-05 `llm_telemetry.py:13`→`:146` · C-06 `memory.py:40`→`:9,64-81` · C-07 `profile.py:120`→`privacy.py:74-114` · **C-08** 645 test → 675 toplandı (bu turda tamamı çalıştırılmadı) · **C-09** "100+ senaryo" → 3 aktif taslak + 1 şablon · **C-10** "Haziran–Eylül" → 22 Haziran–25 Ağustos 2026, ayrıca Eylül 2026 uncommitted çalışma kopyası |
| **Bağımlılıklar** | Yok |
| **Efor** | 0,5 AG |
| **Başarı kriteri** | 7 kaynak raporda düzeltmeler uygulandı; `evidence_index.md`'deki her C-xx satırı `UYGULANDI` işaretlendi (**silinmedi**); "%100 geçiş" iddiası yerine "675 test toplandı; bu turda tamamı çalıştırılmadı" durumu işlendi |
| **Risk** | Düşük — ancak düzeltilmezse en yüksek itibar riskini taşır (TÜBİTAK 2. aşama / yatırımcı sunumu) |
| **Sorumlu** | `PO` |

---

## 4. P2 — Kalite, Maliyet ve Ticarileşme

### A-16 · `require_admin`'i bildirimsel bağımlılığa taşı

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-012 · B2B-SEC-04 · `prioritized_roadmap.md` G-03 · KÖK-B |
| **Sorun** | Gövde içi imperatif çağrı OpenAPI şemasında **görünmez**; yeni endpoint eklenirken unutulması **fail-open** boşluk yaratır. |
| **Kanıt** | `src/routers/beta_admin.py:218, 235, 279, 310` — `Depends(...)` değil, gövde içi çağrı |
| **Bağımlılıklar** | Yok — A-02 ile **aynı dosya ailesi**, birlikte yapılması ucuz |
| **Efor** | 0,5 AG |
| **Başarı kriteri** | `APIRouter(dependencies=[Depends(require_admin)])`; token'sız istek **4 endpoint'in tamamında** 403; OpenAPI şemasında güvenlik görünüyor |
| **Sorumlu** | `SEC` |

### A-17 · Halüsinasyon/citation benchmark'ını CI'ya bağla

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-018 · `prioritized_roadmap.md` V-05 · `chatbot_rag_audit.md:63` |
| **Sorun** | Değerlendirme veri setleri **var**, CI bağlantısı **yok**; prompt/model değişiminde halüsinasyon regresyonu ölçülemiyor. |
| **Kanıt** | `data/eval/golden_dataset_v1.json` (2.838 B) ve `data/eval/adversarial_dataset_v1.json` (2.176 B) **VAR** (`evidence_index.md:130-131`); CI bağlantısı **Kanıt bulunamadı** (`risk_register.md:186`) |
| **Bağımlılıklar** | Yok |
| **Efor** | 3-4 AG |
| **Başarı kriteri** | PR'da faithfulness skoru eşiğin altına düşerse CI kırmızı; **taban skor kayıt altında** |
| **Risk** | LLM tabanlı değerlendirme gürültülüdür → eşik çok katı olursa flaky CI. **Birden fazla çalıştırma ortalaması önerilir** (eşik kararı: `OPEN_QUESTIONS.md` §2). |
| **Sorumlu** | `AI` + `QA` |
| **Neden değerli** | Sonraki **tüm** AI değişikliklerini korur — erken yapılması bileşik fayda sağlar |

### A-18 · Maliyet ve latency optimizasyonu (fast-path)

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-017 · `prioritized_roadmap.md` V-06 · `chatbot_rag_audit.md:60` |
| **Sorun** | Chat turn başına 2-3 LLM çağrısı → **3-5 sn latency** ve artan token maliyeti. |
| **Kanıt** | `chatbot_rag_audit.md:60` · `scripts/cost_report.py` üzerinde **commit edilmemiş çalışma mevcuttur** (gerçek fiyatlandırma, p95, 350/700/1000 kullanıcı senaryoları — `prioritized_roadmap.md:189`) · `config/pricing.json` git'e henüz eklenmemiş (`evidence_index.md:137`) |
| **Bağımlılıklar** | Yok |
| **Efor** | 3-5 AG |
| **Başarı kriteri** | p95 latency ölçülüyor ve raporlanıyor; niyet deterministik çözülebildiğinde LLM çağrısı **yapılmıyor**; kullanıcı başına aylık maliyet 3 senaryo için raporlanıyor |
| **Risk** | Fast-path yanlış niyet çözerse UX bozulur → **yalnızca yüksek güvenli eşleşmelerde** devreye girmeli |
| **Sorumlu** | `AI` + `BE` |

### A-19 · Diyetisyen kimliği ve klinik iş akışı MVP

| Alan | İçerik |
|---|---|
| **Kaynak** | `prioritized_roadmap.md` B-01 · `dietitian_b2b_blueprint.md` §4 (A4-A5) |
| **Amaç** | `tenants`, `practitioners`, `practitioner_credentials`, `practitioner_notes`, `plan_approvals` |
| **Kanıt (yokluk)** | Hiçbiri mevcut değil: `evidence_index.md:161-181` · `dietitian_b2b_blueprint.md:32-44` |
| **Bağımlılıklar** | **A-09, A-10, A-11 ZORUNLU** — A-00 kapı kuralı. Ayrıca `OPEN_QUESTIONS.md` §2.1 (B2B'ye geçilecek mi?) kararı **önce** verilmelidir. |
| **Efor** | 10-15 AG |
| **Başarı kriteri** | `test_dietitian_client_data_isolation` yeşil; iki diyetisyen birbirinin danışanını **hiçbir yoldan** göremiyor; her erişim loglanıyor; `platform_admin` bile ham sağlık profiline erişemiyor (`dietitian_b2b_blueprint.md:236`) |
| **Risk** | **Kapı kuralının atlanması → P0.** Mesleki doğrulama **manuel** olmalı; otomatik doğrulama iddiası yapılmamalı (`dietitian_b2b_blueprint.md:218`). |
| **Sorumlu** | `BE` + `SEC` + `PO` |
| **Öncelik notu** | Ticari olarak yüksek, teknik olarak bağımlı — bu nedenle P2 |

### A-20 · Pilot ölçüm altyapısı ve gözlemlenebilirlik

| Alan | İçerik |
|---|---|
| **Kaynak** | `prioritized_roadmap.md` B-02 |
| **Amaç** | Aktif kullanıcı, tamamlanan plan, güvenlik bloklaması sayısı, maliyet/kullanıcı, p95 latency panosu |
| **Kanıt** | Mevcut telemetri temeli: `src/llm_telemetry.py:48` (HMAC anonimleştirme, E-23), `analytics_events` `src/database.py:172-185` |
| **Bağımlılıklar** | **A-18, A-09** |
| **Efor** | 4-6 AG |
| **Başarı kriteri** | Haftalık otomatik rapor üretiliyor; her rakam kaynağına bağlanabiliyor |
| **Risk** | Ürün analitiğine sağlık verisi sızması → mevcut **sıfır-PHI invaryantı korunmalı ve testle kanıtlanmalı** |
| **Sorumlu** | `BE` + `PO` |

### A-21 · Production sertleştirme (Redis rate limit + NER redaction + yedek tatbikatı)

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-016, RSK-014 · SEC-02, SEC-05 · `prioritized_roadmap.md` H-03 |
| **Sorun** | (1) Bellek tabanlı rate limiter dağıtık ortamda paylaşılamaz. (2) Regex tabanlı redaction standart dışı Türkçe metinde PII/PHI kaçırabilir. (3) "Yedeğimiz var" iddiası **tatbikatla** kanıtlanmamıştır. |
| **Kanıt** | `src/config.py:46` (`RATE_LIMIT_STORAGE_URI: Optional[str] = None`, E-18) · `src/privacy/redaction.py` (regex tabanlı) · `tests/test_backup_verification.py` mevcut ancak geri yükleme tatbikatı belgelenmemiş |
| **Bağımlılıklar** | **A-06** |
| **Efor** | 6-10 AG |
| **Başarı kriteri** | `test_rate_limit_redis_distributed` yeşil (çoklu worker altında sınır aşılmıyor); **yedekten geri yükleme tatbikatı belgelenmiş**; olay müdahale prosedürü yazılı |
| **Risk** | Tatbikat yapılmadan "yedeğimiz var" denmesi — **tatbikat zorunlu** |
| **Sorumlu** | `BE` + `SEC` |

### A-22 · Ticari doğrulama ve sunum materyalleri

| Alan | İçerik |
|---|---|
| **Kaynak** | `prioritized_roadmap.md` H-05 |
| **Amaç** | Pilot sonuçlarına dayalı **ölçülebilir** ticari kanıt (aktif kullanım, elde tutma, diyetisyen memnuniyeti, birim maliyet) |
| **Kanıt** | TÜBİTAK BİGG kaydı: `docs/BIGGRISE_EKIP_DANISMAN_PLANI.md` · sınıflandırma bağlayıcılığı: `project_understanding.md` |
| **Bağımlılıklar** | **A-20, A-13, A-15** |
| **Efor** | 5-8 AG |
| **Başarı kriteri** | Sunum **iddia değil ölçüm** içeriyor; her rakam kaynağına bağlanabiliyor |
| **Risk** | **Kodda karşılığı olmayan özelliğin sunumda "var" gösterilmesi.** `project_understanding.md` sınıflandırması sunum için bağlayıcı kabul edilmelidir. A-15 yapılmadan sunum hazırlanırsa "100+ senaryo" ve "645 test %100 geçti" gibi doğrulanmamış rakamlar taşınır. |
| **Sorumlu** | `PO` |

### A-23 · God Router / God Module ayrıştırması

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-011 · `architecture_audit.md` §1.1, §5 · `code_quality_audit.md` §4 · **Yol haritasında ayrı görev yoktu** |
| **Sorun** | Üç dosya 800 satırlık yumuşak bakım tavanını aşıyor; router içinde domain mantığı ve doğrudan DB erişimi var. |
| **Kanıt** | `src/routers/chat.py` **1.519 satır** (tavanın ~1,9 katı) · `src/routers/tools.py` **1.374** (~1,7 kat) · `src/database.py` **1.114** (~1,4 kat) · `src/nodes.py` **928** (`evidence_index.md:144-153`) · katman ihlalleri: `src/routers/chat.py:420-890`, `src/routers/tools.py:800-920` |
| **Bağımlılıklar** | **A-06 ile koordine edilmeli** (repository ayrımı normalizasyonla birlikte yapılırsa iki kez yazılmaz) |
| **Efor** | 6-10 AG |
| **Başarı kriteri** | `src/services/` katmanı mevcut (`ChatService`, `WeeklyPlanService`, `MediaService`); domain repository'leri ayrılmış; hiçbir router doğrudan ham SQL fonksiyonu çağırmıyor; **tüm testler yeşil** (davranış değişmemeli) |
| **Risk** | Büyük refactor regresyon riski taşır → A-17 (eval CI) ve mevcut test paketi **önce** yeşil olmalı |
| **Sorumlu** | `BE` |

### A-24 · Prompt injection girdi ayırıcıları

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-015 · SEC-04 · `security_privacy_audit.md:38` |
| **Sorun** | Kullanıcı girdileri prompt şablonlarına doğrudan yerleştiriliyor; NeMo-Guardrails kapalı (`ENABLE_NEMO_GUARDRAILS=False`). |
| **Kanıt** | `src/routers/chat.py`, `src/curebot_intent.py` · **azaltıcı:** deterministik gıda kural katmanı LLM'i nihai karar verici olmaktan çıkarıyor (`src/quality/food_constraints.py:145`, E-21) |
| **Bağımlılıklar** | Yok |
| **Efor** | 1-2 AG |
| **Başarı kriteri** | Kullanıcı girdisi `<user_input>` benzeri ayırıcılarla sarmalanmış; adversarial veri setiyle (`data/eval/adversarial_dataset_v1.json`) jailbreak denemeleri test ediliyor |
| **Risk** | Düşük — mevcut deterministik katman gıda güvenliğini zaten koruyor |
| **Sorumlu** | `AI` + `SEC` |

### A-25 · Psödonim → hesap eşlemesini DB tarafına al

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-013 · B2B-SEC-03 |
| **Sorun** | Psödonim filtresini geri çözmek için **ham `telefon` listesi belleğe alınıyor**. Bugün yanıta serialize **edilmiyor** — sızıntı değil, sızıntıya yakın bir iç yüzeydir. |
| **Kanıt** | `src/database.py:492-498` (`beta_distinct_telefonlar()`) · `src/routers/beta_admin.py:249-253` · allowlist koruması: `src/routers/beta_admin.py:137-155` (E-47) |
| **Bağımlılıklar** | Yok |
| **Efor** | 1-2 AG |
| **Başarı kriteri** | Ham telefon listesi uygulama belleğine hiç alınmıyor; eşleme DB tarafında HMAC ile çözülüyor; hata/trace loglarına düşme yolu kapatılmış |
| **Risk** | İleride bu fonksiyonun çıktısı bir yanıt gövdesine eklenirse **doğrudan PII sızıntısı** olur |
| **Sorumlu** | `SEC` |

### A-26 · Thread havuzu tüketimini izle

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-019 · `architecture_audit.md` §3 |
| **Sorun** | Senkron kütüphaneler (PyMuPDF, ChromaDB) async endpoint içinde; `run_in_threadpool` ile devrediliyor (**doğru pratik**) ancak yoğun yükte havuz tükenebilir. |
| **Kanıt** | `src/routers/tools.py:88` (`fitz.open`, E-30) · `src/memory.py:64-81` (E-25) · devretme: `src/routers/tools.py:3`, `src/routers/chat.py:6` |
| **Bağımlılıklar** | **A-20** (gözlemlenebilirlik altyapısı) |
| **Efor** | 1 AG |
| **Başarı kriteri** | Thread havuzu doluluk metriği panoda; eşik aşımında uyarı |
| **Sorumlu** | `BE` |

---

## 5. P3 — Teknik Borç

### A-27 · Repo hijyeni (silme değil, karar dosyası)

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-022 · `dead_code_report.md` §1 · `prioritized_roadmap.md` G-06 |
| **Kanıt** | `clean_db.py` (215 B) · `temp_collect.txt` (76 KB) · `healmenu_latest.zip` (11 MB) · `healmenu_safe_release_*.zip` (10 MB) · `railway_healmenu_readonly.db*` (3.3 MB) · `.pytest_cache`, `.pytest-final-tmp` |
| **Bağımlılıklar** | **`OPEN_QUESTIONS.md` §2.6 kullanıcı kararı** |
| **Efor** | 0,5 AG |
| **Başarı kriteri** | Kullanıcı onayından sonra `git status` temiz; repo boyutu küçülmüş; `.gitignore` güncel |
| **Risk** | **Bu denetim serisi hiçbir dosya silmemiştir.** Silme kararı kullanıcıya aittir; `railway_healmenu_readonly.db` bir **veri yedeği olabilir** — silinmeden önce içeriği doğrulanmalıdır. |
| **Sorumlu** | `BE` + `PO` |

### A-28 · Magic number'ları merkezi `Settings`'e taşı

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-020 · `code_quality_audit.md` §3.1 |
| **Kanıt** | `src/routers/tools.py:59` (`MAX_HEALTH_RECORD_BYTES = 10 * 1024 * 1024`, E-31) · `src/routers/tools.py:63` (`MODEL_CALL_TIMEOUT_SECONDS = 55`, E-32) · `src/graph.py:12` (`MAX_DENEME = 3`, E-19) |
| **Bağımlılıklar** | Yok |
| **Efor** | 0,5-1 AG |
| **Başarı kriteri** | Bu üç değer `src/config.py` `Settings` üzerinden okunuyor; ortam değişkeniyle override edilebiliyor; testler yeşil |
| **Sorumlu** | `BE` |

### A-29 · Sohbet geçmişi için sliding-window özetleme

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-021 · `chatbot_rag_audit.md:61` |
| **Sorun** | Son 6 mesaj **ham metin** olarak gönderiliyor → sohbet uzadıkça token tüketimi artar, konu sapması (topic drift) yaşanabilir. |
| **Kanıt** | `src/nodes.py:81` (`def _sohbet_gecmisi_metni(state, son_n: int = 6)`, E-34) |
| **Bağımlılıklar** | **A-18** ile birlikte yapılması verimli (aynı maliyet hattı) |
| **Efor** | 2-3 AG |
| **Başarı kriteri** | Uzun sohbette token tüketimi ölçülebilir şekilde düşüyor; hedef izolasyonu testleri (`test_target_multi_resolution.py`) **hâlâ yeşil** |
| **Risk** | Özetleme profil/hedef bağlamını kaybederse **çoklu hedef izolasyonu bozulabilir** — mevcut testler koruma sağlar |
| **Sorumlu** | `AI` |

### A-30 · `nodes.py` exception tiplerini spesifikleştir

| Alan | İçerik |
|---|---|
| **Kaynak** | RSK-023 · `code_quality_audit.md` §2.1 |
| **Sorun** | JSON parse hataları genel `RuntimeError`'a dönüştürülüyor; alt hata tipi (`json.JSONDecodeError`, `pydantic.ValidationError`) ayrıştırılmıyor. |
| **Kanıt** | `src/nodes.py:763-765` (`except Exception as e: ... raise RuntimeError("Plan format validation failed")`, E-36) · **karşı örnek (iyi pratik):** `src/curebot_intent.py:515-520` `json.JSONDecodeError`'ı spesifik yakalıyor (E-37) |
| **Bağımlılıklar** | Yok |
| **Efor** | 0,5 AG |
| **Başarı kriteri** | Parse hatası ile doğrulama hatası ayrı log kategorilerine düşüyor; `curebot_intent.py:516` deseni `nodes.py`'de de uygulanmış |
| **Sorumlu** | `BE` |

---

## 6. Bağımlılık Zinciri

```
A-00 (kapı kuralı) ─────────────────────────────────────► A-19'u kapatır

A-01 ─┬─► A-06 ─┬─► A-09 ─► A-10 ─► A-11 ─► A-19 ─► A-12
      │         │                                    │
A-02 ─┘         ├─► A-21                             └─► A-20 ─► A-22
                ├─► A-23 (koordineli)                      ▲
                └─► ...                                    │
                                              A-18 ────────┘
A-03, A-04, A-16, A-24, A-25, A-28, A-30  (paralel, bağımsız)

A-05 ─┬─► A-07 ─► A-13 ─────────────────────────────► A-22
      └─► A-08                                          ▲
                                                        │
A-15 ───────────────────────────────────────────────────┘
A-17 (bağımsız — A-23 öncesi yapılması önerilir)
A-10 ─► A-14
A-20 ─► A-26
A-18 ─► A-29 (birlikte)
A-27 ◄── kullanıcı kararı (OPEN_QUESTIONS §2.6)
```

---

## 7. Önerilen Uygulama Sırası (İlk 12)

| # | Görev | Öncelik | Efor | Neden bu sırada? |
|---|---|---|---|---|
| 1 | **A-00** B2B kapı kuralı | P0 | 0,5 AG | Ücretsiz sigorta; yanlış sıralamayı baştan engeller |
| 2 | **A-01** Alembic zinciri | P1 | 1-2 AG | Sessiz bozulma; her yeni ortamda patlar |
| 3 | **A-15** Rapor düzeltmeleri | P1 | 0,5 AG | Sunum öncesi zorunlu; en ucuz itibar koruması |
| 4 | **A-02** `role` claim kararı | P1 | 0,5-1 AG | Ucuz; yetkilendirme yüzeyini dürüstleştirir |
| 5 | **A-03** Secret sıkılaştırma | P1 | 0,5 AG | Ucuz; staging'de bilinen anahtar riski |
| 6 | **A-16** `require_admin` → `Depends` | P2 | 0,5 AG | A-02 ile aynı dosya ailesi; birlikte ucuz |
| 7 | **A-04** Eşzamanlılık testi + kilit | P1 | 1-2 AG | Veri kaybı riski; A-06'yı beklemeden köprü |
| 8 | **A-05** TİTCK marka eşlemesi | P1 | 5-8 AG | **En yüksek klinik etki** — sessiz negatifi kapatır |
| 9 | **A-17** Eval CI gate | P2 | 3-4 AG | Sonraki tüm AI ve refactor değişikliklerini korur |
| 10 | **A-06** PostgreSQL + normalizasyon | P1 | 8-12 AG | Dört riski kapatan kök müdahale (KÖK-A) |
| 11 | **A-07** Klinik içerik deposu | P1 | 4-6 AG | Uzman onayını kural motoruna bağlar |
| 12 | **A-08** TİTCK KÜB/KT RAG ingest | P1 | 3-5 AG | Türkçe resmi kaynak boşluğu |

**Sıralama gerekçesi** (`prioritized_roadmap.md:14-18` ile aynı): sessiz bozulmalar önce → kök neden semptomdan önce → klinik güvenlik özellikten önce.
**Tek sapma:** A-15 (rapor düzeltmeleri) 3. sıraya alınmıştır — 0,5 AG maliyetle en yüksek itibar riskini kapatır ve TÜBİTAK/yatırımcı sunumu her an gündeme gelebilir.

---

## 8. Görev Kabul Kuralları

1. Bir görev "tamamlandı" sayılmak için başarı kriteri **testle** kanıtlanmalıdır — iddia yeterli değildir (`prioritized_roadmap.md:391`).
2. Görev kapandığında `risk_register.md`'deki ilgili RSK-xxx `KAPANDI` durumuna alınır ve **kapatan commit referansı** eklenir; satır **silinmez**.
3. Bir kök neden grubundaki (KÖK-A/B/C/D) risk kapatılırken grubun **diğer üyeleri yeniden değerlendirilir**.
4. `CLIN` sahipli görevler (A-05, A-07, A-13) teknik ekip tarafından **tek başına kapatılamaz**; uzman onayı zorunludur.
5. `LEGAL` sahipli görevlerde (A-14, kısmen A-08, A-10) bu belge **hukuki uyum garantisi vermez**; yalnızca teknik hazırlığı raporlar.
6. A-19 (B2B klinik iş akışı) A-09 ve A-10 `KAPANDI` olmadan **başlatılamaz** — A-00 kapı kuralı, ihlali P0'dır.
7. Yeni görev eklenirken **dosya:satır kanıtı** zorunludur; kanıtsız görev plana giremez.
