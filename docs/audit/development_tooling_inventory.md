# CureMenu Geliştirme Altyapısı, Yetenekler ve Kalite Kontrol Envanteri
**Doküman Sürümü:** 1.0.0  
**Tarih:** 2026-09-08  
**Durum:** Onaylandı / Aktif  
**Erişim & Gizlilik Standardı:** Zero-PHI & Zero-Secret Uyumlu (Salt-Okunur Denetim Raporu)  
**Hedef Kapsam:** `.claude/`, `.agents/`, Global ECC Kuralları, CI/CD İş Akışları, Test / Tip / Güvenlik Araçları ve Faz B4 Veri Taşıma Araç Seti

---

## 1. Yönetici Özeti ve Denetim Kapsamı

Bu doküman, **CureMenu (HealMenu)** projesinde kurulu ve kullanılabilir durumda olan tüm geliştirme araçlarını, özel ajan yeteneklerini (skills), hook mekanizmalarını, Claude/Codex yönergelerini, test/lint/tip-denetim komutlarını ve CI/CD otomasyonlarını salt-okunur (read-only) olarak envanterler.

### Temel Amaçlar:
1. **Bütünsel Ekosistem Haritalaması:** Proje kökündeki `.agents/skills/`, `.claude/skills/`, `.claude/rules/ecc/` (Everything Claude Code küresel kuralları) ve `.github/workflows/` altındaki araç ve otomasyon katmanlarını eksiksiz listelemek.
2. **Tetiklenme ve Yaşam Döngüsü Analizi:** Hook ve otomasyonların hangi olaylarda (commit öncesi, dosya değişimi, test icrası, deployment, güvenlik kontrolü) çalıştığını ve hangi komutları tetiklediğini belirlemek.
3. **Rol ve Görev Eşleştirmesi:** Yetenek ve araçları fonksiyonel alanlara (Veritabanı/Migration, Sağlık Güvenliği/HIPAA, API Tasarımı, LLM/RAG Kalitesi, Entegrasyon/Birim Testleri, Kod Kalitesi, Arayüz/Tasarım) göre kategorize etmek.
4. **Faz B4 Veri Taşıma Stratejisi:** SQLite'tan PostgreSQL 16 staging ortamına yapılacak veri taşıma (Data Migration) sürecinde kullanılacak en güvenli, deterministik ve PHI sızdırmaz araç/hook profilini belirlemek.

---

## 2. Dizinler ve Konfigürasyon Dosyaları Envanteri

| Dizin / Dosya Yolu | Tür / Format | Temel Amacı | Aktiflik Durumu | Potansiyel Risk / Çakışma Notu |
| :--- | :--- | :--- | :--- | :--- |
| `.agents/skills/` | Skill Paketleri | Projeye özel ve modüler AI ajan yetenekleri (HIPAA, klinik denetim, slop dedektörü, LLM testi vb.) | **Aktif** | `.claude/skills/` ile mükerrer isimler olabilir; yerel çözünürlük önceliğine dikkat edilmelidir. |
| `.claude/skills/` | Skill Tanımları | Claude Code yerel skill entegrasyonları (UI/UX Pro Max, Design System, Brand, Güvenlik İnceleme vb.) | **Aktif** | Gelişmiş arayüz ve klinik güvenlik inceleme scriptleri içerir. |
| `.claude/rules/ecc/` | Yönerge Seti (Markdown) | Everything Claude Code (ECC) kuralları: `common/` (evrensel) ve `python/` (dile özel) yönergeler. | **Aktif** | İmmutability, PEP 8, %80 test kapsamı ve sıfır-secret kurallarını zorunlu kılar. |
| `.claude/projects/.../memory/` | Bellek Dosyaları | Kalıcı bellek (`MEMORY.md` ve ilgili mimari/güvenlik invariant markdown dosyaları). | **Aktif** | Oturumlar arası klinik ve mimari kuralları kalıcı tutar. |
| `.github/workflows/ci.yml` | GitHub Actions CI/CD | Push/PR tetiklemeli otomatik test, lint, güvenlik taraması ve migration doğrulaması. | **Aktif** | GitHub Secrets (`CUREMENU_PG_PASSWORD`, API anahtarları) eksikse PostgreSQL adımları koşullu atlanır. |
| `pyproject.toml` | Python Konfigürasyonu | Black, Ruff, pytest, coverage ve mypy/pyright araç ayarları. | **Aktif** | Test eşikleri ve Python 3.11/3.12 uyumluluk sınırlarını belirler. |
| `requirements.txt` / `constraints.txt` | Bağımlılık Yönetimi | Üretim ve geliştirme Python paketlerinin sürümlerini kilitler. | **Aktif** | `psycopg` (v3) ve `SQLAlchemy` (>=2.0) sürümlerinin dialect uyumluluğunu sağlar. |
| `alembic.ini` & `alembic/` | DB Migration | Veritabanı şema versiyonlama motoru (SQLite ve PostgreSQL çift-diyalekt desteği). | **Aktif** | `env.py` ortam değişkeni `CUREMENU_DATABASE_URL`'e duyarlıdır. |

---

## 3. Yetenek (Skill) Ekosistemi ve Görev Alanı Eşleştirmesi

Projede yer alan yetenekler, görev türlerine göre 8 temel kategori altında sınıflandırılmıştır:

```
[CUREMENU YETENEK VE AJAN MATRİSİ]
  ├── 1. Sağlık Verisi Güvenliği & HIPAA (hipaa-guardian, healthcare-audit-logger, clinical-safety-review)
  ├── 2. Veritabanı, Şema & Migration (database-reviewer, alembic-runner, postgres-architect)
  ├── 3. LLM, RAG & Telemetri Güvenilirliği (testing-llm, slop-detector, rag-pipeline-reviewer, telemetry)
  ├── 4. Test, Kalite & TDD (testing-integration, tdd-guide, pr-test-analyzer, e2e-runner)
  ├── 5. API & Backend Mimarisi (api-design, fastapi-reviewer, python-reviewer, architect)
  ├── 6. Kod Kalitesi & Güvenlik Denetimi (code-reviewer, security-reviewer, silent-failure-hunter)
  ├── 7. UI/UX, Tasarım & Erişilebilirlik (ui-ux-pro-max, design-system, brand, a11y-architect)
  └── 8. Sunum, Dokümantasyon & Ekosistem (curemenu-ppt, curemenu-human-pitch-v1, pptx, find-skills)
```

### 3.1. Sağlık Verisi Güvenliği, Klinik Denetim ve HIPAA
Bu gruptaki yetenekler, CureMenu'nün medikal/klinik bağlamını, deterministik besin kısıtlamalarını ve hasta gizliliğini (PHI) denetler.

1. **`hipaa-guardian`**
   - **Konum:** `.agents/skills/hipaa-guardian/SKILL.md` (ve `.claude/skills/hipaa-guardian/`)
   - **Amacı:** Sağlık ve hasta verisi (PHI/PII) işleyen kodlarda HIPAA Uyumluluk Kuralı, Güvenlik Kuralı ve İhlal Bildirim standartlarını denetlemek.
   - **Tetiklenme / Kullanım Anı:** Profil yönetimi, medikal loglama, veri tabanı sorguları veya dış API entegrasyonları yazılırken/değiştirilirken.
   - **Tetiklediği Kontroller:** `verify_phi_sanitization()`, `audit_crypto_at_rest()`, `verify_deidentification()`.
   - **Durumu:** Aktif.
   - **Risk / Önlem:** Kod içinde açık hasta verisi veya mock telefon/ad kullanımını engeller; testlerde sentetik anonim kimlik kullanımını zorunlu tutar.

2. **`healthcare-audit-logger`**
   - **Konum:** `.agents/skills/healthcare-audit-logger/SKILL.md` (ve `.claude/skills/healthcare-audit-logger/`)
   - **Amacı:** HIPAA §164.312(b) standardına tam uyumlu, değiştirilemez (append-only), sıfır-PHI içeren yapılandırılmış denetim izi (audit trail) oluşturmak ve doğrulamak.
   - **Tetiklenme / Kullanım Anı:** Klinik karar mekanizmaları (`clinical_decisions`), kullanıcı etkileşimleri (`interaction_logs`) ve yetkilendirme olayları kodlanırken.
   - **Tetiklediği Kontroller:** ISO 8601 UTC doğrulaması, SHA-256 hash kontrolleri, PII sızdırmazlık analizi.
   - **Durumu:** Aktif.

3. **`clinical-safety-review`**
   - **Konum:** `.claude/skills/clinical-safety-review/SKILL.md`
   - **Amacı:** Besin-ilaç etkileşimleri, hastalık kısıtlamaları (diyabet, hipertansiyon, Çölyak vb.) ve deterministik gıda güvenlik kurallarının (6 Temel Invariant) bozulmadığını doğrulamak.
   - **Tetiklenme / Kullanım Anı:** Menü analizi, tarif üretimi veya beslenme öneri motoru üzerinde yapılan her değişiklikte.
   - **Durumu:** Aktif.

---

### 3.2. Veritabanı, Şema & Migration Araçları
Veritabanı yapısını, çift-diyalekt (SQLite/PostgreSQL) paritesini ve veri bütünlüğünü koruyan araçlar.

1. **`database-reviewer` (Özel Ajan)**
   - **Konum:** `~/.claude/agents/database-reviewer.md`
   - **Amacı:** PostgreSQL ve SQLite şema tasarımı, migration scriptleri, indeks optimizasyonu, foreign key hiyerarşisi ve sorgu güvenliğini denetlemek.
   - **Tetiklenme / Kullanım Anı:** Yeni Alembic migration yazıldığında, tablo yapıları değiştiğinde veya veri taşıma scriptleri tasarlandığında.
   - **Kontroller:** DDL uyumluluğu (`GENERATED ALWAYS AS IDENTITY`, `BYTEA` vs `BLOB`), indeks seçimi, N+1 sorgu tespiti.
   - **Durumu:** Aktif.

2. **Alembic Çift-Diyalekt Motoru**
   - **Konum:** `alembic/env.py`, `alembic/versions/`
   - **Amacı:** 10 uygulama tablosu + `alembic_version` tablosunun her iki veritabanı motorunda da sıfır hata ile inşa edilmesini ve geri alınabilmesini sağlamak.
   - **Desteklenen Sürümler:**
     - `20260706_0001`: Temel tablolar (`profiles`, `interaction_logs`, `icd11_cache`).
     - `20260715_0002`: Klinik ve güvenlik tabloları (`clinical_decisions`, `decision_events`, `revoked_refresh_tokens`).
     - `20260908_0003`: Analitik, maliyet, artifact ve medya tabloları (`analytics_events`, `llm_usage`, `saved_artifacts`, `media_assets`).
   - **Durumu:** Aktif (Hem SQLite hem PostgreSQL 16 üzerinde doğrulanmış).

---

### 3.3. LLM, RAG & Telemetri Güvenilirliği

1. **`testing-llm`**
   - **Konum:** `.agents/skills/testing-llm/SKILL.md` (ve `.claude/skills/testing-llm/`)
   - **Amacı:** LLM tabanlı bileşenlerin, bilgi çıkarımının, halüsinasyon riskinin ve JSON şema uyumluluğunun deterministik olarak test edilmesi.
   - **Tetiklenme / Kullanım Anı:** Prompt değişiklikleri, RAG retrieval zincirleri ve generative repair döngüleri test edilirken.
   - **Tetiklediği Komutlar:** `pytest tests/test_llm_*.py`, deterministik mocklama harness kontrolleri.
   - **Durumu:** Aktif.

2. **`slop-detector`**
   - **Konum:** `.agents/skills/slop-detector/SKILL.md` (ve `.claude/skills/slop-detector/`)
   - **Amacı:** Kod tabanında, promptlarda ve dokümantasyonda gereksiz yapay zeka dolgusu (AI slop), basmakalıp ifadeler, aşırı karmaşık soyutlamalar ve şişirilmiş yorumları tespit edip temizlemek.
   - **Tetiklenme / Kullanım Anı:** Kod incelemelerinde ve metin üretim süreçlerinde.
   - **Durumu:** Aktif.

3. **`rag-pipeline-reviewer` (Özel Ajan)**
   - **Konum:** `~/.claude/agents/rag-pipeline-reviewer.md`
   - **Amacı:** Vektör veritabanı (ChromaDB), chunking stratejisi, embedding seçimi ve RAG arama doğruluğunu denetlemek.
   - **Durumu:** Aktif.

---

### 3.4. Test, Entegrasyon & TDD Metodolojisi

1. **`testing-integration`**
   - **Konum:** `.agents/skills/testing-integration/SKILL.md` (ve `.claude/skills/testing-integration/`)
   - **Amacı:** FastAPI endpoint'leri, veritabanı oturumları ve dış servis mock'larının uçtan uca entegrasyon doğrulaması.
   - **Tetiklenme / Kullanım Anı:** Router değişiklikleri ve veritabanı servis güncellemelerinde.
   - **Komut:** `pytest -m integration` / `pytest tests/test_api_*.py`.
   - **Durumu:** Aktif.

2. **`tdd-guide` & `pr-test-analyzer` (Özel Ajanlar)**
   - **Amacı:** RED-GREEN-IMPROVE döngüsünü zorunlu kılmak, en az %80 test kapsamı sağlamak ve davranışsal test kalitesini denetlemek.
   - **Durumu:** Aktif.

---

### 3.5. API & Backend Mimarisi

1. **`api-design`**
   - **Konum:** `.agents/skills/api-design/SKILL.md` (ve `.claude/skills/api-design/`)
   - **Amacı:** RESTful API tasarım standartları, Pydantic v2 validasyonları, tutarlı hata yanıtları (`status`, `data`, `error`) ve HTTP durum kodlarının denetimi.
   - **Durumu:** Aktif.

2. **`fastapi-reviewer` & `python-reviewer`**
   - **Amacı:** Async/await doğruluğu, bağımlılık enjeksiyonu (`Depends`), tip güvenliği, PEP 8 uyumu ve bellek sızıntılarının engellenmesi.
   - **Durumu:** Aktif.

---

### 3.6. UI/UX, Tasarım & Erişilebilirlik

1. **`ui-ux-pro-max`**
   - **Konum:** `.claude/skills/ui-ux-pro-max/SKILL.md`
   - **Amacı:** 79 aranabilir stil, 192 ürün paleti, WCAG 2.2 AA/AAA erişilebilirlik, 44x44pt dokunma hedefleri, DOMPurify XSS savunması ve token bazlı tema mimarisi.
   - **Tetiklediği Komutlar:** `python .claude/skills/ui-ux-pro-max/scripts/search.py "<sorgu>"`.
   - **Durumu:** Aktif.

2. **`curemenu-ppt` & `curemenu-human-pitch-v1`**
   - **Konum:** `.agents/skills/curemenu-ppt/SKILL.md`, `.agents/skills/curemenu-human-pitch-v1/SKILL.md`
   - **Amacı:** CureMenu'ye özgü yatırımcı ve sağlık teknolojisi sunumlarının (PowerPoint/PPTX) kurumsal kimlik, gerçek kanıt disiplini ve sıfır yapay zeka jenerikliği ile oluşturulması/doğrulanması.
   - **Tetiklediği Komutlar:** `python scripts/assert_financials.py`, `python scripts/office/validate.py`.
   - **Durumu:** Aktif.

---

## 4. Hook Sistemleri ve Yaşam Döngüsü Olayları

Projeye etki eden hook kuralları `.claude/rules/ecc/common/hooks.md` ve `.claude/rules/ecc/python/hooks.md` içinde tanımlanmıştır. Olay bazında çalışma mantığı aşağıda özetlenmiştir:

```
[YAŞAM DÖNGÜSÜ HOOK TETİKLEYİCİLERİ]
  ├── 1. PreToolUse (Komut Öncesi Kontrol)
  │     └── Parametre Doğrulama, Destructive Komut Koruması, Secret Engelleme
  ├── 2. PostToolUse (Komut/Düzenleme Sonrası Otomasyon)
  │     ├── Kod Formatlama (Black / Ruff)
  │     ├── Tip Kontrolü (Mypy / Pyright tetikleme uyarısı)
  │     └── Konsol / Print Uyarısı (logging modülü zorunluluğu)
  ├── 3. Pre-Commit / Pre-Push (Git Seviyesi Kontrol)
  │     ├── Zorunlu Güvenlik Kontrolü (Hardcoded secret, API key, SQL injection)
  │     ├── %80 Test Kapsamı ve CI Yeşil Durumu
  │     └── Sıfır-PHI Doğrulaması
  └── 4. Stop / Session End (Oturum Kapanış Doğrulaması)
        └── Askıda kalan agent/task olmaması, bellek tutarlılık kontrolü
```

### Olay Bazında Hook Detayları:

1. **Commit Öncesi (Pre-Commit / Pre-Push):**
   - **Tetiklenen Kural:** `.claude/rules/ecc/common/security.md` ve `code-review.md`.
   - **Kontrol Listesi:**
     - Kaynak kodda şifrelenmemiş secret / token olmaması (`CUREMENU_PG_PASSWORD`, API key vb.).
     - SQL Injection riski taşıyan string birleştirmelerinin engellenmesi (yalnızca parametreli sorgular).
     - Açıkta loglanan veya traceback'e düşen PHI (kişisel sağlık verisi) bulunmaması.
     - İlgili birim/entegrasyon testlerinin başarılı olması.

2. **Dosya Değişimi Sonrası (PostToolUse):**
   - **Tetiklenen Kural:** `.claude/rules/ecc/python/hooks.md`.
   - **Eylemler:**
     - Python dosyalarında `print()` yerine standart `logging` kullanımının denetlenmesi.
     - İmmutability (nesne mutasyonundan kaçınma) ilkesinin gözetilmesi.
     - Soft limit olan 800 satır sınırının aşılmaması.

3. **Güvenlik ve Test Tetikleme Olayları:**
   - **Tetiklenen Kural:** `.claude/rules/ecc/common/testing.md`.
   - **Eylemler:** Kod yazımı bittiğinde `code-reviewer` ve ilgili güvenlik ajanlarının otomatik çağrılması.

---

## 5. Aktif Test, Lint, Tip-Denetim ve Migration Komutları Kataloğu

| Fonksiyonel Alan | CLI / Terminal Komutu | Açıklama & Amaç | İlgili Konfigürasyon |
| :--- | :--- | :--- | :--- |
| **Birim & Entegrasyon Testi** | `pytest` | Tüm test süitini (644+ test) çalıştırır. | `pyproject.toml` |
| **Hızlı Test Koşumu** | `pytest -m "not slow"` | Yavaş çalışan dış servis/LLM testlerini atlayarak hızlı regresyon yapar. | `pyproject.toml` |
| **Test Kapsamı Ölçümü** | `pytest --cov=src --cov-report=term-missing` | Kod kapsamının en az %80 olduğunu satır bazında denetler. | `pyproject.toml` |
| **Güvenlik ve İlaç/Besin Testi**| `pytest tests/test_safety_constraints.py` | 54 deterministik klinik kısıtlama senaryosunu doğrular. | `tests/` |
| **Telemetri & LLM Testi** | `pytest tests/test_llm_telemetry.py` | Sıfır-PHI telemetri ve token maliyet hesaplamasını doğrular. | `tests/` |
| **Kod Formatlama (Format)** | `black src tests` | PEP 8 standartlarında otomatik kod formatlama. | `pyproject.toml` |
| **Statik Kod Analizi (Lint)** | `ruff check src tests` | Hızlı Python linter kontrolü. | `pyproject.toml` |
| **Tip Denetimi (Type Check)** | `mypy src` / `pyright` | Statik tip doğrulaması ve `Optional`/`Union` denetimi. | `pyproject.toml` |
| **Güvenlik Statik Analizi** | `bandit -r src/` | OWASP ve Python güvenlik açıklarını (AST bazlı) tarar. | `rules/ecc/python/security.md` |
| **Alembic Head Yükseltme** | `alembic upgrade head` | Aktif veritabanını en son migration revizyonuna yükseltir. | `alembic.ini`, `alembic/env.py` |
| **Alembic Base Geri Alma** | `alembic downgrade base` | Veritabanını başlangıç durumuna temizler. | `alembic.ini`, `alembic/env.py` |
| **SQLite Migration Yaşam Döngüsü**| `python tmp/test_migration_sqlite.py` | SQLite üzerinde temiz upgrade -> downgrade -> upgrade doğrulaması. | `tmp/` |
| **PostgreSQL Migration Yaşam Döngüsü**| `ALLOW_DESTRUCTIVE_TEST_DB=1 python tmp/test_migration_postgres.py` | `curemenu_test_clean` izole PostgreSQL test DB'sinde tam döngü doğrulaması. | `tmp/` |

---

## 6. Olası Riskler, Çakışmalar ve Önleyici Tedbirler

1. **Secret & Parola Sızıntısı Riski:**
   - *Risk:* Yerel test scriptlerinin veya migration yardımcılarının veritabanı parolasını diske (`tmp/.pg_secret`) veya loglara yazması.
   - *Önleyici Tedbir:* Parola **kesinlikle** yalnızca oturum içi bellek ortam değişkeni olan `CUREMENU_PG_PASSWORD` üzerinden okunur. Tüm log/traceback çıktıları `str(e).replace(pwd, "********")` ile maskelenir. Diske dosya yazılmaz.

2. **Foreign Key ve Yetim (Orphan) Kayıt Çakışması:**
   - *Risk:* Eski yerel SQLite veritabanlarında `PRAGMA foreign_keys = OFF` nedeniyle oluşmuş 312 yetim kaydın (36 log, 36 decision, 240 event) PostgreSQL'in katı foreign key kontrollerine takılarak migration'ı durdurması.
   - *Önleyici Tedbir:* Faz B3'te tasarlanan 4 katmanlı topolojik sıralama ve yetim kayıt filtreleme mekanizması işletilir. Production/Railway veritabanında yetim kayıt 0'dır.

3. **Dialect Tipi Uyuşmazlığı:**
   - *Risk:* SQLite'taki dinamik tiplerin (örn. `INTEGER` auto-increment, `BLOB`) PostgreSQL'de `BIGINT IDENTITY` veya `BYTEA` olarak aktarılırken veri kaybına yol açması.
   - *Önleyici Tedbir:* B1 ve B2 migration'larında standartlaştırılan tip eşleme katmanı kullanılır; JSON ve ISO timestamp alanları her iki motorda da `TEXT` olarak korunur.

---

## 7. B4 Veri Taşıma İçin Kullanılacak Önerilen Skill/Hook Seti

SQLite veritabanından (`healmenu.db` / `railway_healmenu_readonly.db`) yerel PostgreSQL 16 staging veritabanına (`127.0.0.1:5433 / curemenu_staging` veya `curemenu_test_clean`) gerçekleştirilecek **Faz B4 Veri Taşıma (Data Migration)** operasyonunda devreye alınacak uzmanlaşmış araç, skill ve hook profili aşağıda tanımlanmıştır:

```
[FAZ B4 VERİ TAŞIMA (DATA MIGRATION) ARAÇ VE GÜVENLİK PROFİLİ]
  ├── BİRİNCİL GÜVENLİK & GİZLİLİK
  │     ├── 1. `hipaa-guardian` (Sıfır-PHI ve Veri Maskeleme Denetimi)
  │     ├── 2. `healthcare-audit-logger` (Taşıma İşlemi Denetim İzi Kaydı)
  │     └── 3. Pre-Commit / Pre-Execution Secret Filter (`CUREMENU_PG_PASSWORD` İzolasyonu)
  ├── MİMARİ & VERİTABANI KONTROLÜ
  │     ├── 4. `database-reviewer` (Topolojik İnsert Sırası ve İndeks Paritesi)
  │     ├── 5. `safety-regression-reviewer` (Veri Bütünlüğü ve FK Doğrulaması)
  │     └── 6. Dialect-Aware Type Converter (`BLOB` -> `BYTEA`, `REAL` -> `DOUBLE PRECISION`)
  └── KALİTE KONTROL & DOĞRULAMA
        ├── 7. `testing-integration` (Taşıma Sonrası API & ORM Okuma/Yazma Testleri)
        ├── 8. Zero-Loss Row Count & Checksum Doğrulayıcı
        └── 9. Rollback & Fail-Safe İzolasyon Harness'ı
```

### Önerilen Araç ve Görev Dağılımı:

| Araç / Skill / Hook Adı | B4 Taşıma Aşamasındaki Rolü ve Sorumluluğu | Güvenlik / Bütünlük Çıktısı |
| :--- | :--- | :--- |
| **`hipaa-guardian`** | Kaynak SQLite okunurken ve hedef PostgreSQL'e yazılırken hiçbir medikal metnin (şikayet, log, tahlil) terminale/loglara sızmamasını denetler. | **Zero-PHI Garantisi:** Yalnızca anonim sayaçlar ve hash doğrulamaları görüntülenir. |
| **`database-reviewer`** | 4 Katmanlı topolojik aktarım sırasını yönetir: <br>1. Katman: `profiles`, `icd11_cache`, `revoked_refresh_tokens`<br>2. Katman: `interaction_logs`, `clinical_decisions`, `saved_artifacts`, `media_assets`<br>3. Katman: `decision_events`<br>4. Katman: `analytics_events`, `llm_usage` | **Foreign Key Bütünlüğü:** Yetim kayıt hatası olmadan deterministik aktarım. |
| **`healthcare-audit-logger`** | Veri taşıma başlangıç, ara doğrulama ve bitiş aşamalarını ISO 8601 UTC zaman damgası ve transfer edilen toplam satır sayısı ile loglar. | **Tam Denetlenebilirlik:** Değiştirilemez göç raporu üretimi. |
| **`safety-regression-reviewer`** | Aktarım tamamlandıktan sonra CureMenu'nün 6 Temel Besin Güvenliği kuralını yeni PostgreSQL üzerinde test eder. | **Klinik Güvenlik Regresyon Koruması:** Sıfır klinik davranış sapması. |
| **`testing-integration`** | PostgreSQL bağlantısıyla FastAPI backend'ini ayağa kaldırıp login, profil sorgulama, artifact okuma ve menü analizi uç noktalarını test eder. | **Uygulama Paritesi:** Kodun PostgreSQL ile %100 sorunsuz çalıştığının kanıtı. |
| **Pre-Execution In-Memory Hook** | `CUREMENU_PG_PASSWORD` değişkeninin varlığını doğrular; asla diske yazılmasına izin vermez; hedef veritabanı adını (`curemenu_staging` / `curemenu_test_clean`) kontrol eder. | **Sıfır-Secret & İzolasyon Garantisi:** Production veya yabancı ortamlara yanlışlıkla yazımı engeller. |

---
*Bu envanter, CureMenu mimarisinin ve veri güvenliği standartlarının en yüksek seviyede korunmasını garanti etmek üzere hazırlanmıştır.*
