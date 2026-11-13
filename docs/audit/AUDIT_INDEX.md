Not: LangSmith Görev 59'da kaldırıldı
# CureMenu — Denetim İndeksi (Audit Index)

**Dosya:** `docs/audit/AUDIT_INDEX.md`
**Amaç:** `docs/audit/` altındaki 14 denetim raporunun tek giriş noktası. Her rapor için amaç, durum, kritik bulgular ve diğer raporlarla bağlantı.
**Yöntem:** Bu belge yeni denetim yapmaz, kod okumaz ve mevcut raporları değiştirmez. Yalnızca var olan raporları özetler ve birbirine bağlar.

> **Okuma sırası önerisi:** `executive_summary` → `project_understanding` → alan raporları (mimari/kod/DB/güvenlik/test/RAG) → `evidence_index` (doğruluk kontrolü) → `risk_register` → `prioritized_roadmap` → blueprint'ler.
> **Uyarı:** `evidence_index.md` önceki raporlarda **6 hatalı atıf + 3 sayısal düzeltme** tespit etmiştir. Herhangi bir rapordan alıntı yapmadan önce `evidence_index.md` Bölüm 4 kontrol edilmelidir.

---

## 0. Rapor Haritası

```
[KATMAN 1 — BAĞLAM]
  executive_summary.md ──────── project_understanding.md
        │                              │
[KATMAN 2 — ALAN DENETİMLERİ]          │
        ├── architecture_audit.md      │
        ├── code_quality_audit.md      │
        ├── database_audit.md          │
        ├── security_privacy_audit.md  │
        ├── test_quality_audit.md      │
        ├── chatbot_rag_audit.md       │
        └── dead_code_report.md        │
        │                              │
[KATMAN 3 — DOĞRULAMA]                 │
        └── evidence_index.md ◄────────┘   (tüm katman 1-2 atıflarını sınar)
        │
[KATMAN 4 — KONSOLİDASYON]
        └── risk_register.md (23 risk, 4 kök neden)
                │
                └── prioritized_roadmap.md (4 faz, 20 iş paketi)
        │
[KATMAN 5 — TASARIM ÖNERİLERİ (henüz kod yok)]
        ├── drug_database_blueprint.md
        └── dietitian_b2b_blueprint.md
        │
[KATMAN 6 — BU SERİ]
        ├── AUDIT_INDEX.md (bu dosya)
        ├── CONSOLIDATED_ACTION_PLAN.md
        └── OPEN_QUESTIONS.md
```

---

## 1. Katman 1 — Bağlam Raporları

### 1.1 `executive_summary.md` (86 satır)

| Alan | İçerik |
|---|---|
| **Amaç** | Yönetici düzeyinde olgunluk değerlendirmesi (7 boyutlu maturity matrix), 3 aylık geliştirmenin kanıta dayalı durum tablosu, güçlü yönler, en büyük riskler ve 4 ufuklu yol haritası özeti. |
| **Durum** | **Tamamlanmış — düzeltmeler işlendi.** `evidence_index.md` Bölüm 4'teki C-01, C-08, C-09, C-10 düzeltmeleri metne işlenmiştir. |
| **Kritik bulgular** | (1) Test olgunluğu 5/5, güvenlik ve AI/RAG 4/5, veri tabanı **2.5/5**. (2) Üretim engelleyici iki kalem: `profil_data` JSON blob'u ve Alembic migration drift'i. (3) Klinik güvenilirlik "Karar Destek MVP" seviyesinde — klinik iddia yok. |
| **Bilinen hatalar** | Düzeltmeler kaynak rapora işlendi: `data/high_risk_medications.json` yolu `src/medical_knowledge/data/...` olarak güncellendi; "100+ senaryo iskeleti" ifadesi "3 aktif taslak + 1 şablon" olarak düzeltildi; geliştirme dönemi "22 Haziran–25 Ağustos 2026, ayrıca Eylül 2026 uncommitted çalışma kopyası" (149 commit) olarak netleştirildi; test durumu "675 test toplandı; bu turda tamamı çalıştırılmadı" olarak güncellendi. |
| **Bağlantılar** | Detay için → `project_understanding.md`; risk detayı → `risk_register.md`; düzeltmeler → `evidence_index.md` §4; eylem → `CONSOLIDATED_ACTION_PLAN.md` A-15 |

### 1.2 `project_understanding.md` (81 satır)

| Alan | İçerik |
|---|---|
| **Amaç** | Projenin kimliği, teknoloji yığını ve 3 aylık geliştirmenin üç kategoriye ayrılmış doğrulama matrisi: *Tamamlandı / Kısmen uygulanmış / Sadece planlanmış*. Melih Hoca geri bildirimlerinin teknik gereksinime dönüşümü. |
| **Durum** | **Tamamlanmış.** Sınıflandırması diğer raporlarca ve `evidence_index.md` §7'deki yokluk kanıtlarıyla desteklenmektedir. |
| **Kritik bulgular** | (1) Tamamlanan 11 yetenek kodda doğrulanmıştır. (2) Kısmen uygulanmış 4 kalem: ilaç-besin motoru (6 kural), beta admin paneli, resmi RAG entegrasyonu (Türkçe yok), geri bildirim sistemi. (3) Sadece planlanmış 5 kalem: B2B multi-tenant, TİTCK pipeline, Lexicomp/DrugBank, premium abonelik, klinik pilot. (4) Klinik kaynak hiyerarşisi 4 seviyeli tanımlanmış; **Seviye 4 (AI/metin madenciliği) asla doğrudan kural üretemez.** |
| **Neden önemli** | `prioritized_roadmap.md` H-05'e göre bu sınıflandırma **sunum ve yatırımcı materyalleri için bağlayıcıdır** — kodda karşılığı olmayan özellik "var" gösterilemez. |
| **Bağlantılar** | Yokluk kanıtı → `evidence_index.md` §7; B2B planı → `dietitian_b2b_blueprint.md` §1.4; ilaç modeli → `drug_database_blueprint.md` |

---

## 2. Katman 2 — Alan Denetimleri

### 2.1 `architecture_audit.md` (76 satır)

| Alan | İçerik |
|---|---|
| **Amaç** | 6 mantıksal katmanın (governance/quality/medical_knowledge/rules/grocery/privacy) değerlendirilmesi, katman ihlalleri, LangGraph orkestrasyonu, async/sync yönetimi ve başlatma güvenliği. |
| **Durum** | **Tamamlanmış.** Öneriler uygulanmadı. |
| **Kritik bulgular** | (1) **5 katman ihlali**, tamamı P2: router içinde domain mantığı (`src/routers/chat.py:420-890`), router'dan doğrudan DB erişimi (`src/routers/tools.py:800-920`), 3 God Object (`chat.py` 1.519 / `tools.py` 1.374 / `database.py` 1.114 satır). (2) LangGraph döngü freni `MAX_DENEME = 3` (`src/graph.py:12`) ve bounded repair (`src/quality/food_constraints.py:145`) **doğru kurulmuş**. (3) Senkron kütüphaneler (`fitz`, ChromaDB) `run_in_threadpool` ile devrediliyor — doğru pratik, yük altında izlenmeli. (4) `validate_startup_security()` (`src/config.py:160`) fail-fast çalışıyor. |
| **Önerisi** | `src/services/` katmanı + domain bazlı repository ayrımı + `schemas/` ile `models/` ayrımı. |
| **Bağlantılar** | Dosya büyüklüğü doğrulaması → `evidence_index.md` §6.1; fonksiyon düzeyi detay → `code_quality_audit.md`; risk kaydı → `risk_register.md` RSK-011, RSK-019; eylem → `CONSOLIDATED_ACTION_PLAN.md` A-23 |

### 2.2 `code_quality_audit.md` (54 satır)

| Alan | İçerik |
|---|---|
| **Amaç** | Fonksiyon uzunlukları, karmaşıklık, broad exception kalıpları, sessizce yutulan hatalar, magic number'lar ve kopyala-yapıştır mantık. |
| **Durum** | **Tamamlanmış — 1 atıf düzeltmesi uygulandı** (C-05: `src/llm_telemetry.py:146`). |
| **Kritik bulgular** | (1) En karmaşık 5 fonksiyon: `chat_endpoint` (~380 satır), `haftalik_plan_olustur_endpoint` (~160), `haftalik_plan_olustur` (~105), `plan_curebot_semantically` (~120), `resolve_target_from_message` (~95). (2) 18 dosyada `except Exception`; çoğu `log_failure` ile doğru işlenmiş, `src/nodes.py:763` genelleştirme yapıyor. (3) Telemetri hatalarının yutulması **bilinçli ve doğru** bir karardır. (4) Magic number'lar merkezi `Settings`'te değil. (5) 3 tarama endpoint'i (menü/buzdolabı/menü görseli) neredeyse aynı akışı tekrarlıyor. |
| **Bağlantılar** | God Object → `architecture_audit.md` §1.1; düzeltme → `evidence_index.md` C-05; risk → `risk_register.md` RSK-011, RSK-020, RSK-023 |

### 2.3 `database_audit.md` (65 satır)

| Alan | İçerik |
|---|---|
| **Amaç** | 8 tablonun şema envanteri, migration drift'i, denormalizasyon, SQLite sınırı ve **sağlık verisi sınıflandırma / gizlilik matrisi** (hassasiyet, saklama yeri, koruma, erişim rolü, retention, log sınırı). |
| **Durum** | **Tamamlanmış — 1 atıf düzeltmesi uygulandı** (C-04: kolon tanımı `src/database.py:91`, serileştirme `:353`). |
| **Kritik bulgular** | (1) **P1 — Alembic drift:** `analytics_events`, `llm_usage`, `saved_artifacts`, `media_assets` yalnızca `_ensure_db()` ham SQL'i ile oluşuyor; temiz kurulumda `alembic upgrade head` eksik şema üretir. (2) **P1 — `profil_data` JSON blob:** hastalık/alerji/ilaç/aile üyeleri tek TEXT sütununda → lost update, full table scan, FK uygulanamaz, **RLS imkânsız**. (3) **P2 — SQLite tek-instance sınırı**; WAL + timeout + fail-fast kontrolüyle azaltılmış. (4) Gizlilik matrisi retention sürelerini tanımlar: telemetri 90 gün, etkileşim logları 365 gün, klinik kararlar 3-5 yıl. |
| **Neden merkezi** | Bu rapordaki iki P1 bulgusu, `risk_register.md` KÖK-A ve KÖK-C kök nedenlerinin kaynağıdır; toplam 5 riski besler. |
| **Bağlantılar** | Kök neden → `risk_register.md` §6 KÖK-A/KÖK-C; B2B ön koşulu → `dietitian_b2b_blueprint.md` §3, §6; eylem → `CONSOLIDATED_ACTION_PLAN.md` A-01, A-06 |

### 2.4 `security_privacy_audit.md` (50 satır)

| Alan | İçerik |
|---|---|
| **Amaç** | Kimlik doğrulama, token yönetimi, secret yönetimi, KVKK durumu, prompt injection, XSS/CORS/CSRF ve IDOR riskleri. |
| **Durum** | **Tamamlanmış — 3 atıf düzeltmesi uygulandı** (C-02, C-03, C-07). |
| **Kritik bulgular** | Mevcut kontroller: PBKDF2 600k iterasyon (`src/routers/auth.py:17`), tek kullanımlık refresh rotation, sıfır-PHI telemetri, LangSmith prod izolasyonu, DOMPurify, güvenlik başlıkları. **5 açık risk:** SEC-01 JWT secret fallback (P1), SEC-02 regex tabanlı redaction sınırı (P2), SEC-03 multi-tenancy/RBAC yokluğu (P1), SEC-04 prompt injection / NeMo kapalı (P2), SEC-05 bellek tabanlı rate limiter (P2). |
| **KVKK durumu** | Açık rıza gösteriliyor ancak **versiyonlu onam günlüğü yok**; unutulma hakkı çalışıyor; **eksik kontroller:** paylaşılan verinin geri çekilmesi (revocation) ve üçüncü taraf LLM DPA'sı. |
| **Bilinen hatalar** | Hesap silme `src/routers/profile.py:120` değil **`src/routers/privacy.py:74-114`**; 600k sabiti `auth.py:21` değil `:17`; refresh token `database.py:289` değil `:163-168` + `:277-306`. |
| **Bağlantılar** | Yeni bulgular (B2B-SEC-01..04) → `dietitian_b2b_blueprint.md` §2; risk → `risk_register.md` RSK-005/006/010/012/014/015/016; eylem → `CONSOLIDATED_ACTION_PLAN.md` A-02, A-03, A-16 |

### 2.5 `test_quality_audit.md` (42 satır)

| Alan | İçerik |
|---|---|
| **Amaç** | Test envanteri, güvence alanları haritası ve **test boşluğu analizi** (eksik 5 test senaryosu). |
| **Durum** | **Tamamlanmış — sayısal düzeltme uygulandı** (C-08: 675 test toplandı; bu turda tamamı çalıştırılmadı). |
| **Kritik bulgular** | (1) 9 test ailesi kritik invaryantları koruyor: gıda kısıtları, bounded repair, hedef izolasyonu, auth güvenliği, XSS, ilaç kuralları, telemetri gizliliği, kalıcılık, E2E akışlar. (2) **5 eksik test**, 3'ü P1: `test_concurrent_profile_updates`, `test_titck_brand_to_active_ingredient`, `test_dietitian_client_data_isolation`. |
| **Bilinen hatalar** | "645 test / %100 geçiş / 2 dk 14 sn" iddiası yerine `pytest --collect-only -q` ile toplanan **675 test öğesi** (58 dosya, 620 `def test_`) ve "bu turda tamamı çalıştırılmadı" durumu işlenmiştir. **Düzeltmenin kapsamı:** hatalı olan 645 sayısı değil, ona iliştirilen **%100 geçiş ve süre iddiasıdır**; 645 bugün de CI kapsamının (`--ignore=tests/e2e`) doğru sayımıdır. Kanonik envanter: `docs/plan/load_testing_plan.md` §1.1. |
| **Bağlantılar** | Doğrulama → `evidence_index.md` C-08, U-01; B2B test seti → `dietitian_b2b_blueprint.md` §9; risk → `risk_register.md` RSK-003, RSK-007, RSK-009, RSK-018 |

### 2.6 `chatbot_rag_audit.md` (63 satır)

| Alan | İçerik |
|---|---|
| **Amaç** | 12 adımlı CureBot karar hattı, ChromaDB/embedding mimarisi, kaynak güvenilirlik politikası, alıntı doğrulayıcı, latency ve maliyet analizi. |
| **Durum** | **Tamamlanmış — 1 atıf düzeltmesi uygulandı** (C-06: `src/memory.py:40` → `:9, 64-81`). |
| **Kritik bulgular** | (1) Embedding tamamen **yerel** — hiçbir kullanıcı sağlık metni harici embedding API'sine gitmiyor. (2) 2 koleksiyon: `klinik_kutuphane_v2`, `clinical_official_evidence_v1`. (3) 16 gayriresmi PDF bilinçli olarak hariç tutulmuş (`data/rag_source_policy.json`). (4) `CitationValidator` kaynaksız kesin tıbbi iddiayı yumuşatıyor. (5) **4 iyileştirme alanı:** P1 Türkçe/TİTCK kaynağı yok (resmi PDF'lerin tamamı yabancı), P2 turn başına 2-3 LLM çağrısı (3-5 sn latency), P2 eval seti CI'ya bağlı değil, P3 sohbet geçmişi ham metin. |
| **Bağlantılar** | Klinik veri modeli → `drug_database_blueprint.md`; risk → `risk_register.md` RSK-007, RSK-015, RSK-017, RSK-018, RSK-021; eylem → `CONSOLIDATED_ACTION_PLAN.md` A-08, A-17, A-18 |

### 2.7 `dead_code_report.md` (44 satır)

| Alan | İçerik |
|---|---|
| **Amaç** | Ölü kod, legacy kalıntı, geçici dosya ve "tutulmalı ama dokümante edilmeli" varlıkların envanteri. |
| **Durum** | **Tamamlanmış — hiçbir dosya silinmemiştir.** Silme kararı kullanıcıya aittir. |
| **Kritik bulgular** | (1) Kesin ölü: `clean_db.py`, `temp_collect.txt` (76 KB), `healmenu_latest.zip` (11 MB), `healmenu_safe_release_*.zip` (10 MB), `railway_healmenu_readonly.db*` (3.3 MB), pytest önbellek dizinleri. (2) Muhtemel ölü (karar gerekiyor): `tani_ara_icd11_api`, `bioportal_client.py`, `grocery/capability.py`. (3) Legacy ama kullanılan: `kural_kontrolü` alias'ı, `GOOGLE_MODEL` override, `ALTER TABLE` fallback'i. (4) Kritik ama dokümante edilmemiş: `data/rag_source_policy.json`, `docs/drug_food_scenarios.csv`, `tools/skill-audit/`. |
| **Uyarı** | `railway_healmenu_readonly.db` bir **veri yedeği olabilir**; silinmeden önce içeriği doğrulanmalıdır. |
| **Bağlantılar** | Risk → `risk_register.md` RSK-022; eylem → `CONSOLIDATED_ACTION_PLAN.md` A-27; karar → `OPEN_QUESTIONS.md` §2 |

---

## 3. Katman 3 — Doğrulama

### 3.1 `evidence_index.md` (206 satır)

| Alan | İçerik |
|---|---|
| **Amaç** | **Serinin kalite kontrol katmanı.** Önceki 10 raporun her atıfını bağımsız olarak sınar (±3 satırlık pencerede desen araması + hedefli grep + dosya varlık kontrolü) ve doğrulanamayan iddiaları açıkça işaretler. |
| **Durum** | **Tamamlanmış ve bağlayıcı.** Bir rapor ile bu indeks çeliştiğinde **bu indeks esas alınır.** |
| **Kritik bulgular** | (1) **51 iddia kodda doğrulandı** (E-01..E-51). (2) **6 hatalı/eskimiş atıf düzeltildi** (C-01..C-07) — düzeltmeler kaynak raporlara **işlenmiştir**. (3) **3 sayısal düzeltme** (C-08 test sayısı 675 test toplandı; bu turda tamamı çalıştırılmadı, C-09 "100+ senaryo"→3 aktif taslak + 1 şablon, C-10 geliştirme dönemi 22 Haziran–25 Ağustos 2026, ayrıca Eylül 2026 uncommitted çalışma kopyası). (4) **3 doğrulanamayan iddia** (U-01 test geçiş oranı, U-02 kısmi, U-03 `role` istismar yolu). (5) **Yokluk kanıtı (§7):** `tenant_id`, `role` kolonu, onam kaydı, erişim izni, denetim izi tablosu ve diyetisyen ekranı — hiçbiri mevcut değil; kullanılan grep komutları kayıtlı. (6) Dosya büyüklükleri doğrulandı: `chat.py` 1.519, `tools.py` 1.374, `database.py` 1.114, `nodes.py` 928. |
| **Bakım kuralı** | "Kanıtsız iddia denetim raporunda kalamaz." Düzeltmeler kaynak raporlara işlendiğinde ilgili C-xx satırı `UYGULANDI` işaretlenir, **silinmez**. |
| **Bağlantılar** | Tüm katman 1-2 raporlarını doğrular; açık iddialar → `OPEN_QUESTIONS.md` §1; düzeltme görevi → `CONSOLIDATED_ACTION_PLAN.md` A-15 |

---

## 4. Katman 4 — Konsolidasyon

### 4.1 `risk_register.md` (244 satır)

| Alan | İçerik |
|---|---|
| **Amaç** | Tüm raporların bulgularının tek kütükte birleştirilmesi; her risk için dosya:satır kanıtı, olasılık/etki, durum kodu, azaltma ve sahip. **Kök neden gruplaması.** |
| **Durum** | **Tamamlanmış — 23 riskin tamamı açık/azaltılmış; hiçbiri kapanmamış.** |
| **Kritik bulgular** | (1) Dağılım: **P0×1, P1×9, P2×9, P3×4.** (2) **RSK-001 (P0, önleyici):** klinik iş akışının denetim izi ve onam kaydı **olmadan** inşa edilmesi — bugün aktif ihlal **yoktur**, sıralama kuralı ihlal edilirse doğar. (3) **Dört kök neden 14 riski açıklıyor:** KÖK-A tek eksenli sahiplik + JSON blob (4 risk, tek müdahaleyle kapanır), KÖK-B yetkilendirmenin gövdeye gömülmesi (3 risk), KÖK-C şemanın iki yoldan değiştirilmesi (2 risk), KÖK-D klinik içeriğin üç ayrı yerde olması (2 risk). (4) **§7 Kabul edilmiş riskler:** telemetri hata yutma, çoklu instance engeli, salt-okunur admin, Türkçe alias, `pending_review` fail-safe dili — bunlar **hata değil**, gerekçeli kararlardır. |
| **Bakım kuralı** | Kapatılan risk silinmez, `KAPANDI` + commit referansı alır. `CLIN` sahipli riskler teknik ekipçe tek başına kapatılamaz. |
| **Bağlantılar** | Girdi: tüm katman 2 raporları; çıktı → `prioritized_roadmap.md` (her görev bir RSK-xxx'e dayanır) ve `CONSOLIDATED_ACTION_PLAN.md` |

### 4.2 `prioritized_roadmap.md` (394 satır)

| Alan | İçerik |
|---|---|
| **Amaç** | 4 faz (0-2 hafta, 2-6 hafta, 6-12 hafta, 3-6 ay) ve 20 iş paketi; her görev için amaç, gerekçe, öncelik, bağımlılık, efor (AG = kişi-gün), başarı ölçütü, risk, çıktı ve sorumlu rol. |
| **Durum** | **Tamamlanmış — hiçbir görev başlatılmamıştır.** |
| **Kritik bulgular** | (1) **Sıralama mantığı:** sessiz bozulmalar önce → kök neden semptomdan önce → klinik güvenlik özellikten önce. (2) **Kapı kuralı:** D-01 (denetim izi) ve D-02 (onam) tamamlanmadan B-01 (diyetisyen iş akışı) **başlatılamaz** — RSK-001. (3) **Kritik yol:** `G-01 → V-01 → D-01 → D-02 → D-03 → B-01 → H-01` ≈ **40-55 AG**. (4) **Paralel klinik hat:** `V-02 → V-03 → H-02` ≈ **15-22 AG**; tek geliştirici varsayımında klinik hattın önceliklendirilmesi önerilir (RSK-007 sessiz negatif riski). (5) **İlk 10 öncelik** §6'da sıralanmıştır. |
| **Kabul kriteri** | Bir faz "tamamlandı" sayılmak için P1 görevlerin başarı ölçütleri **testle** kanıtlanmalı (iddia yetmez) ve ilgili riskler `KAPANDI` işaretlenmelidir. |
| **Bağlantılar** | Girdi → `risk_register.md`; genişletilmiş ve tek tabloya indirgenmiş hali → `CONSOLIDATED_ACTION_PLAN.md`; açık kararlar → `OPEN_QUESTIONS.md` |

---

## 5. Katman 5 — Tasarım Blueprint'leri (Henüz Kod Yok)

### 5.1 `drug_database_blueprint.md` (112 satır)

| Alan | İçerik |
|---|---|
| **Amaç** | İlaç-besin etkileşimlerinin serbest metin/tekil JSON yerine **ilişkisel ve versiyonlu canonical modelde** yönetilmesi için hedef şema, kaynak stratejisi, çelişki çözüm protokolü ve öncelikli 11 MVP senaryosu. |
| **Durum** | **Sadece tasarım önerisi.** Bugün aktif olan: `src/medical_knowledge/data/high_risk_medications.json` içinde **6 etken madde kuralı** (v2). Blueprint'teki hiçbir tablo mevcut değildir. |
| **Kritik bulgular** | (1) Canonical model 5 varlık: `drugs`, `active_ingredients`, `turkish_drug_brands`, `drug_food_interactions`, `interaction_sources` — `expert_review_status`, `evidence_level`, `version_id` ve `reviewer_id` alanları **şemanın parçasıdır**. (2) **4 seviyeli kaynak hiyerarşisi:** Tier 1 TİTCK/FDA/EMA (ücretsiz), Tier 2 Lexicomp/DrugBank (ticari lisans), Tier 3 DDInter/FooDrugs (akademik), **Tier 4 NLP/PubMed — asla otomatik kullanıcıya sunulmaz.** (3) **Çelişki protokolü:** yerel yargı önceliği (TİTCK bağlayıcı) → fail-safe (çelişkide "Avoid" uygulanır) → zorunlu uzman yönlendirmesi → değişiklik izi. (4) 11 öncelikli senaryo, 3'ü Türkiye'ye özgü (Ramazan orucu, geleneksel bitkisel çaylar, H. pylori tedavisi). |
| **Bağlantılar** | Mevcut durum kanıtı → `evidence_index.md` E-48, E-49, C-09; risk → `risk_register.md` RSK-007, RSK-008, KÖK-D; uygulama → `prioritized_roadmap.md` V-02/V-03/V-04; lisans kararları → `OPEN_QUESTIONS.md` §4 |

### 5.2 `dietitian_b2b_blueprint.md` (326 satır)

| Alan | İçerik |
|---|---|
| **Amaç** | Diyetisyen B2B / multi-tenant modelin hedef şeması, rol matrisi, tenant izolasyon stratejisi, denetim izi gereksinimleri, aşamalı geçiş planı ve zorunlu test senaryoları. |
| **Durum** | **Sadece tasarım önerisi.** Bölüm 1-2 kanıta dayalı mevcut durumu; Bölüm 4+ henüz **yazılmamış** hedef modeli tanımlar. **Hiçbir B2B özelliği bugün üretimde değildir.** |
| **Kritik bulgular** | (1) **4 yeni güvenlik bulgusu** (diğer raporlarda yoktu): B2B-SEC-01 `role` claim'i üretiliyor ama doğrulanmıyor (P1), B2B-SEC-02 admin okumaları denetim izi bırakmıyor + admin kimliği tekil değil (P1), B2B-SEC-03 admin akışında ham `telefon` listesi belleğe alınıyor (P2, yanıta serialize **edilmiyor**), B2B-SEC-04 `require_admin` `Depends()` değil (P2). (2) **Köprü değeri yüksek mevcut yapı taşları:** `target_key` scope soyutlaması, `saved_artifacts`/`media_assets` UNIQUE kısıtı, `clinical_decisions` append-only zinciri. **Engelleyici:** `profil_data` blob'u ve `telefon` tek-eksen sahipliği. (3) **6 tasarım invaryantı**, en kritiği: grant yoksa **varsayılan deny**; grant `scope` **allowlist**, blacklist değil. (4) **Kritik rol invaryantı:** `platform_admin` bile ham sağlık profiline erişmez. (5) **A0-A6 aşamalı plan;** A5'in A2/A3'ten önce yapılması **P0 sıralama ihlalidir**. (6) **7 zorunlu test**, tamamı P1. |
| **Açık kararlar** | §10'da kullanıcıdan beklenen 7 karar listelenmiştir (B2B'ye geçilecek mi, tenant birimi, mesleki doğrulama yöntemi, not şifreleme, danışan şeffaflığı, saklama süresi, onam metni onayı). |
| **Bağlantılar** | Yokluk kanıtı → `evidence_index.md` §7; ön koşul → `database_audit.md` §2.2; risk → `risk_register.md` RSK-001, RSK-005, RSK-006, RSK-009, RSK-012, RSK-013; uygulama → `prioritized_roadmap.md` Faz 3; kararlar → `OPEN_QUESTIONS.md` §2 |

---

## 6. Katman 6 — Bu Konsolidasyon Serisi

| Dosya | Amaç | Durum |
|---|---|---|
| `AUDIT_INDEX.md` | Bu dosya — 14 raporun tek giriş noktası, amaç/durum/kritik bulgu/bağlantı haritası | Aktif |
| `CONSOLIDATED_ACTION_PLAN.md` | 31 görevin (A-00..A-30) tek tabloda P0/P1/P2/P3 sıralaması; her görev için dosya:satır kanıtı, bağımlılık, efor, başarı ölçütü, sorumlu rol | Aktif |
| `OPEN_QUESTIONS.md` | Koddan doğrulanamayan iddialar, kullanıcı kararı bekleyen konular, uzman doğrulaması gereken klinik başlıklar, lisans/veri kaynağı kararları | Aktif |

---

## 7. Rapor Durumu Özet Tablosu

| Rapor | Satır | Durum | Bekleyen düzeltme | Sonraki adım |
|---|---|---|---|---|
| `executive_summary.md` | 86 | Tamamlanmış | C-01, C-09, C-10 | A-15 |
| `project_understanding.md` | 81 | Tamamlanmış | C-01 | A-15 |
| `architecture_audit.md` | 76 | Tamamlanmış | — | A-23 |
| `code_quality_audit.md` | 54 | Tamamlanmış | C-05 | A-15, A-23 |
| `database_audit.md` | 65 | Tamamlanmış | C-04 (nüans) | A-01, A-06 |
| `security_privacy_audit.md` | 50 | Tamamlanmış | C-02, C-03, C-07 | A-02, A-03, A-15 |
| `dead_code_report.md` | 44 | Tamamlanmış | — | A-27 (kullanıcı kararı) |
| `test_quality_audit.md` | 42 | Tamamlanmış | C-08, U-01 | A-15, testlerin yeniden ölçülmesi |
| `chatbot_rag_audit.md` | 63 | Tamamlanmış | C-06 | A-08, A-17, A-18 |
| `evidence_index.md` | 206 | Tamamlanmış — **bağlayıcı** | — | Düzeltmeler işlendikçe `UYGULANDI` işaretle |
| `risk_register.md` | 244 | Tamamlanmış — 23 risk açık | — | Riskler kapandıkça `KAPANDI` + commit ref |
| `prioritized_roadmap.md` | 394 | Tamamlanmış — 0 görev başlatıldı | — | `CONSOLIDATED_ACTION_PLAN.md` sırasıyla yürüt |
| `drug_database_blueprint.md` | 112 | Tasarım önerisi — kod yok | — | V-02/V-03 + uzman onayı |
| `dietitian_b2b_blueprint.md` | 326 | Tasarım önerisi — kod yok | — | Önce §10 kararları (`OPEN_QUESTIONS.md` §2) |

---

## 8. İndeks Bakım Kuralları

1. `docs/audit/` altına yeni rapor eklendiğinde bu indekse **amaç / durum / kritik bulgular / bağlantılar** dört başlığıyla kaydedilir.
2. Bir rapor güncellendiğinde §7'deki "Bekleyen düzeltme" sütunu güncellenir; düzeltme uygulandığında `evidence_index.md`'deki ilgili C-xx satırı `UYGULANDI` işaretlenir — **silinmez**.
3. Rapor durumu üç değer alır: **Tamamlanmış** · **Tasarım önerisi (kod yok)** · **Güncellenmeli**.
4. Bu indeks kendi başına bir kanıt kaynağı **değildir**; her iddia için asıl kaynak ilgili rapor, doğruluk denetimi için `evidence_index.md` esastır.
