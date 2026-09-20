# CureMenu — Önceliklendirilmiş Yol Haritası

**Dosya:** `docs/audit/prioritized_roadmap.md`
**Kapsam:** 0-2 hafta, 2-6 hafta, 6-12 hafta ve 3-6 ay ufuklarında teknik, ürün, veri, uzman doğrulama ve ticari iş paketleri.
**Bağlantı:** Her görev `docs/audit/risk_register.md` içindeki bir risk kimliğine (RSK-xxx) dayanır.

> **Efor birimi:** 1 AG = 1 kişi-gün (tek kurucu-geliştirici varsayımı). Tahminler kaba büyüklük sırasıdır, taahhüt değildir.
> **Sorumlu roller:** `BE` Backend · `DB` Veri Tabanı · `SEC` Güvenlik · `AI` LLM/RAG · `QA` Test · `CLIN` Klinik Danışman · `LEGAL` Hukuk/KVKK · `PO` Ürün Sahibi

---

## 0. Sıralama Mantığı

Yol haritası üç kuralla sıralanmıştır:

1. **Sessiz bozulmalar önce.** Günlük kullanımda görünmeyip temiz kurulumda patlayan sorunlar (RSK-002) en öne alınmıştır; çünkü bunlar en kötü anda ortaya çıkar.
2. **Kök neden, semptomdan önce.** `docs/audit/risk_register.md` Bölüm 6'daki KÖK-A/B/C/D grupları tek iş paketi olarak ele alınır; 14 riskin 4 müdahaleyle kapanması hedeflenir.
3. **Klinik güvenlik, özellikten önce.** Türkçe ilaç kapsamı (RSK-007) B2B'den önce gelir: yanlış negatif bir ilaç uyarısı, olmayan bir B2B panelinden daha büyük zarar üretir.

**Kritik sıralama kısıtı:** `docs/audit/risk_register.md` RSK-001 (P0) gereği, diyetisyen klinik iş akışı (onay/not) — denetim izi ve onam kaydı **devreye alınmadan** başlatılamaz.

---

## 1. Faz 1 — 0-2 Hafta: Güvenlik ve Deployment Bütünlüğü

### G-01 · Alembic migration zincirini tamamla

| Alan | İçerik |
|---|---|
| **Amaç** | `analytics_events`, `llm_usage`, `saved_artifacts`, `media_assets` tablolarını Alembic zincirine bağlamak |
| **Gerekçe** | Temiz kurulumda `alembic upgrade head` eksik şema üretiyor; `_ensure_db()` bunu maskelediği için hata en kötü anda (yeni ortam) ortaya çıkıyor — RSK-002 (P1) |
| **Öncelik** | **P1** |
| **Bağımlılıklar** | Yok — hemen başlanabilir |
| **Efor** | 1-2 AG |
| **Başarı ölçütü** | Boş bir veritabanında `alembic upgrade head` + tam test paketi yeşil; CI'da "temiz kurulum" adımı mevcut |
| **Risk** | Mevcut production DB ile migration state uyuşmazlığı → `alembic stamp` ile mevcut ortamın işaretlenmesi gerekir |
| **Çıktı** | Yeni migration dosyası + CI adımı |
| **Sorumlu** | `DB` |

### G-02 · `role` claim'i kararını ver ve uygula

| Alan | İçerik |
|---|---|
| **Amaç** | `src/auth.py:40`'ta üretilen `role` claim'ini ya doğrulanır hale getirmek ya da kaldırmak |
| **Gerekçe** | Üretilen ama hiç okunmayan claim, gelecekte "rol var" varsayımıyla yazılacak kontrolü sessizce etkisiz kılar — RSK-005 (P1) |
| **Öncelik** | **P1** |
| **Bağımlılıklar** | Yok |
| **Efor** | 0,5-1 AG |
| **Başarı ölçütü** | `test_role_claim_enforced` geçiyor: el ile düzenlenmiş `role: admin` token 401 alıyor **veya** claim hiç taşınmıyor |
| **Risk** | Doğrulama eklenirken mevcut token'ların geçersizleşmesi → geçiş penceresi planlanmalı |
| **Çıktı** | `verify_token()` güncellemesi (veya claim kaldırma) + test |
| **Sorumlu** | `SEC` |

### G-03 · Admin yetkilendirmesini bildirimsel hale getir

| Alan | İçerik |
|---|---|
| **Amaç** | `require_admin`'i handler gövdesinden router bağımlılığına taşımak |
| **Gerekçe** | Gövde içi çağrı OpenAPI'de görünmez; yeni endpoint eklerken unutulması fail-open boşluk yaratır — RSK-012 (P2), KÖK-B |
| **Öncelik** | **P2** (ancak G-02 ile aynı dosya ailesinde olduğu için birlikte yapılması ucuz) |
| **Bağımlılıklar** | Yok |
| **Efor** | 0,5 AG |
| **Başarı ölçütü** | `APIRouter(dependencies=[Depends(require_admin)])`; token'sız istek her 4 endpoint'te 403; OpenAPI şemasında güvenlik görünüyor |
| **Risk** | Düşük |
| **Çıktı** | `src/routers/beta_admin.py` refactor + regresyon testi |
| **Sorumlu** | `SEC` |

### G-04 · Ortam secret'larını sıkılaştır

| Alan | İçerik |
|---|---|
| **Amaç** | JWT secret fallback'ini yalnızca `APP_ENV=local` ile sınırlamak; staging/beta/test'te rastgele secret zorunlu kılmak |
| **Gerekçe** | `src/config.py:158` sabit fallback; production korunuyor ama staging unutulabilir — RSK-010 (P1) |
| **Öncelik** | **P1** |
| **Bağımlılıklar** | Yok |
| **Efor** | 0,5 AG |
| **Başarı ölçütü** | `APP_ENV != local` ve secret yoksa başlatma `ValueError` ile duruyor; deployment checklist güncel |
| **Risk** | Mevcut staging ortamının çalışmaz hale gelmesi → secret önceden tanımlanmalı |
| **Çıktı** | `src/config.py` kontrolü + `docs/RAILWAY_DEPLOYMENT_CHECKLIST.md` güncellemesi |
| **Sorumlu** | `SEC` |

### G-05 · Eşzamanlı profil güncelleme testi ve geçici kilit

| Alan | İçerik |
|---|---|
| **Amaç** | Kayıp güncelleme (lost update) senaryosunu test etmek ve optimistic locking eklemek |
| **Gerekçe** | Tüm profil tek JSON blob'unda read-modify-write ile güncelleniyor — RSK-003 (P1). Normalizasyon uzun iş; bu köprü önlemdir. |
| **Öncelik** | **P1** |
| **Bağımlılıklar** | Yok |
| **Efor** | 1-2 AG |
| **Başarı ölçütü** | `test_concurrent_profile_updates` kırmızıdan yeşile geçiyor; eşzamanlı iki güncellemede ikinci istek ya birleşiyor ya 409 dönüyor |
| **Risk** | Aşırı katı kilit → kullanıcıya gereksiz 409. Merge stratejisi tercih edilmeli. |
| **Çıktı** | Test + `son_guncelleme` sürüm kontrolü |
| **Sorumlu** | `DB` + `QA` |

### G-06 · Repo hijyeni (silme değil, karar dosyası)

| Alan | İçerik |
|---|---|
| **Amaç** | Kök dizindeki binary/geçici kalıntıların `.gitignore` kapsamına alınması ve taşınma önerisinin kullanıcı onayına sunulması |
| **Gerekçe** | `clean_db.py`, `temp_collect.txt`, `*.zip`, `railway_healmenu_readonly.db*` — RSK-022 (P3) |
| **Öncelik** | **P3** |
| **Bağımlılıklar** | Yok |
| **Efor** | 0,5 AG |
| **Başarı ölçütü** | Kullanıcı onayından sonra `git status` temiz; repo boyutu küçülmüş |
| **Risk** | **Bu denetim hiçbir dosya silmemiştir.** Silme kararı kullanıcıya aittir; `railway_healmenu_readonly.db` bir veri yedeği olabilir — silinmeden önce içeriği doğrulanmalıdır. |
| **Çıktı** | `.gitignore` güncellemesi + taşıma önerisi |
| **Sorumlu** | `BE` + `PO` |

---

## 2. Faz 2 — 2-6 Hafta: Veri Temeli, Klinik Kapsam ve RAG

### V-01 · PostgreSQL geçişi + profil normalizasyonu

| Alan | İçerik |
|---|---|
| **Amaç** | `profiles.profil_data` JSON blob'unu ilişkisel şemaya çevirmek ve SQLite'tan PostgreSQL'e geçmek |
| **Gerekçe** | Tek müdahale dört riski birden kapatır: RSK-003, RSK-004, RSK-009 ve dolaylı olarak RSK-001 — bkz. KÖK-A |
| **Öncelik** | **P1** |
| **Bağımlılıklar** | G-01 (temiz migration zinciri) |
| **Efor** | 8-12 AG |
| **Başarı ölçütü** | `users`, `family_members`, `user_allergies`, `user_diseases`, `user_medications` tabloları canlı; "warfarin kullanan kullanıcılar" sorgusu tam tablo taraması olmadan çalışıyor; tüm testler yeşil; çoklu instance kısıtı (`src/config.py:195`) kalkabiliyor |
| **Risk** | **En büyük tek risk kalemi.** Veri göçü sırasında profil kaybı. Geri alma planı ve göç öncesi doğrulanmış yedek zorunlu. Aşamalı (dual-write) geçiş önerilir. |
| **Çıktı** | Yeni şema + migration + veri göç script'i + geri alma prosedürü |
| **Sorumlu** | `DB` |

### V-02 · TİTCK marka → etken madde eşlemesi

| Alan | İçerik |
|---|---|
| **Amaç** | Türk pazarındaki marka adlarını (Glifor, Euthyrox, Ferro Sanol, Coumadin vb.) etken maddeye çözümlemek |
| **Gerekçe** | Bugün eşleme yalnızca `src/medical_knowledge/normalizer.py:27-30` seviyesinde birkaç sabit; eşleşmeyen marka adında kural **tetiklenmiyor** (sessiz negatif) — RSK-007 (P1) |
| **Öncelik** | **P1** |
| **Bağımlılıklar** | Yok (V-01'den bağımsız başlatılabilir) |
| **Efor** | 5-8 AG (TİTCK verisi PDF/Excel formatında; parsing ve normalizasyon eforu buradadır) |
| **Başarı ölçütü** | `test_titck_brand_to_active_ingredient` yeşil; ilk 6 etken maddenin Türkiye'deki yaygın markalarının **tamamı** çözümleniyor; eşleşmeyen ilaç adında sistem belirsizlik dili + profesyonele yönlendirme üretiyor |
| **Risk** | TİTCK verisi API değil dosya olarak sunuluyor → güncelleme süreci manuel kalabilir. Eşleme hatası **yanlış klinik uyarı** üretir; uzman örneklem doğrulaması zorunludur. |
| **Çıktı** | Marka-etken madde eşleme tablosu + normalizer entegrasyonu + test |
| **Sorumlu** | `CLIN` + `AI` |

### V-03 · Klinik içerik deposunu tek yere topla

| Alan | İçerik |
|---|---|
| **Amaç** | 6 kural (`src/medical_knowledge/data/high_risk_medications.json`), senaryo kütüğü (`docs/drug_food_scenarios.csv`) ve marka eşlemesini tek versiyonlu depoda birleştirmek; `expert_review_status`'ü kural motoruna bağlamak |
| **Gerekçe** | Klinik içerik üç ayrı yerde ve uzman onay durumu motora bağlı değil — RSK-008 (P1), KÖK-D |
| **Öncelik** | **P1** |
| **Bağımlılıklar** | V-02 (eşleme tablosu aynı depoya girer) |
| **Efor** | 4-6 AG |
| **Başarı ölçütü** | `expert_review_status != approved` olan hiçbir kayıt kullanıcıya kesin dille sunulmuyor (test ile kanıtlanır); `docs/audit/drug_database_blueprint.md`'deki canonical alanlar şemada mevcut |
| **Risk** | Onay iş akışı olmadan depo kurulursa, "onaylanmamış" içerik sessizce yayına çıkabilir → fail-closed varsayılan zorunlu |
| **Çıktı** | Canonical içerik şeması + kural motoru entegrasyonu + uzman inceleme kuyruğu |
| **Sorumlu** | `CLIN` + `BE` |

### V-04 · TİTCK KÜB/KT belgelerini RAG'e dahil et

| Alan | İçerik |
|---|---|
| **Amaç** | Resmi Türkçe prospektüs/KÜB belgelerini `clinical_official_evidence_v1` koleksiyonuna eklemek |
| **Gerekçe** | RAG resmi kaynakları bugün tamamen yabancı (`data/rag_candidates/official/` — 8 PDF: FDA/EAACI/KDIGO) — RSK-007 |
| **Öncelik** | **P1** |
| **Bağımlılıklar** | V-02 (hangi ilaçların önceliklendirileceği) |
| **Efor** | 3-5 AG |
| **Başarı ölçütü** | Türkçe marka adıyla sorulan ilaç-besin sorusunda Türkçe resmi kaynak citation'ı dönüyor; `data/rag_source_policy.json` güncel |
| **Risk** | KÜB/KT belgelerinin lisans ve yeniden yayımlama koşulları **doğrulanmalı** (`LEGAL`) |
| **Çıktı** | Genişletilmiş RAG koleksiyonu + kaynak politikası güncellemesi |
| **Sorumlu** | `AI` + `LEGAL` |

### V-05 · Halüsinasyon/citation benchmark'ını CI'ya bağla

| Alan | İçerik |
|---|---|
| **Amaç** | `data/eval/golden_dataset_v1.json` ve `data/eval/adversarial_dataset_v1.json` üzerinden otomatik değerlendirmeyi CI gate'i yapmak |
| **Gerekçe** | Veri setleri **var**, CI bağlantısı yok; prompt/model değişiminde regresyon ölçülemiyor — RSK-018 (P2) |
| **Öncelik** | **P2** |
| **Bağımlılıklar** | Yok |
| **Efor** | 3-4 AG |
| **Başarı ölçütü** | PR'da faithfulness skoru eşiğin altına düşerse CI kırmızı; taban skor kayıt altında |
| **Risk** | LLM tabanlı değerlendirme kendi içinde gürültülüdür → eşik çok katı olursa flaky CI. Birden fazla çalıştırma ortalaması önerilir. |
| **Çıktı** | CI iş akışı + taban ölçüm raporu |
| **Sorumlu** | `AI` + `QA` |

### V-06 · Maliyet ve latency optimizasyonu

| Alan | İçerik |
|---|---|
| **Amaç** | Chat turn başına LLM çağrı sayısını azaltmak (deterministik fast-path) ve maliyet raporunu senaryo bazlı hale getirmek |
| **Gerekçe** | Turn başına 2-3 çağrı → 3-5 sn latency — RSK-017 (P2). `scripts/cost_report.py` üzerinde bu yönde **commit edilmemiş çalışma mevcuttur** (gerçek fiyatlandırma, p95, 350/700/1000 kullanıcı senaryoları). |
| **Öncelik** | **P2** |
| **Bağımlılıklar** | Yok |
| **Efor** | 3-5 AG |
| **Başarı ölçütü** | p95 latency ölçülüyor ve raporlanıyor; niyet tespitinin deterministik çözülebildiği durumlarda LLM çağrısı yapılmıyor; kullanıcı başına aylık maliyet 3 senaryo için raporlanıyor |
| **Risk** | Fast-path yanlış niyet çözerse kullanıcı deneyimi bozulur → yalnızca yüksek güvenli eşleşmelerde devreye girmeli |
| **Çıktı** | Fast-path yönlendirici + tamamlanmış maliyet raporu |
| **Sorumlu** | `AI` + `BE` |

---

## 3. Faz 3 — 6-12 Hafta: Denetim İzi, Onam ve B2B Temeli

> **Kapı kuralı:** Bu fazın D-01 ve D-02 maddeleri tamamlanmadan B-01 (diyetisyen klinik iş akışı) **başlatılamaz** — RSK-001 (P0).

### D-01 · `data_access_log` — append-only erişim izi

| Alan | İçerik |
|---|---|
| **Amaç** | Her çapraz-hesap okuma/dışa aktarma için değiştirilemez erişim kaydı; admin kimliğinin tekilleştirilmesi |
| **Gerekçe** | Bugün "kim kimin verisine baktı" sorusu teknik olarak cevaplanamıyor — RSK-006 (P1) |
| **Öncelik** | **P1** |
| **Bağımlılıklar** | V-01, G-02 |
| **Efor** | 4-6 AG |
| **Başarı ölçütü** | `test_access_log_written_on_every_read` yeşil; `result=denied` kayıtları da yazılıyor; log yazımı başarısız olursa istek **fail-closed** |
| **Risk** | Log yazımının kritik yola eklenmesi latency ekler; ancak telemetriden farklı olarak burada "best-effort" **kabul edilemez** — denetim izi kaybı sessiz olmamalı |
| **Çıktı** | Tablo + yazma katmanı + tekil admin kimliği |
| **Sorumlu** | `SEC` + `DB` |

### D-02 · Onam ve erişim izni modeli

| Alan | İçerik |
|---|---|
| **Amaç** | `consent_records` + `access_grants` + geri çekme (revocation) cascade |
| **Gerekçe** | Paylaşılan verinin geri çekilmesi mevcut eksik kontrol (`docs/audit/security_privacy_audit.md:50`); B2B ön koşulu — RSK-009 (P1) |
| **Öncelik** | **P1** |
| **Bağımlılıklar** | V-01, D-01 |
| **Efor** | 6-8 AG |
| **Başarı ölçütü** | `test_grant_revocation_immediate` ve `test_grant_scope_is_allowlist` yeşil; onam geri çekilince bağlı grant'lar aynı transaction'da kapanıyor |
| **Risk** | Scope'un blacklist olarak tasarlanması → yeni veri tipi otomatik paylaşıma açılır. Allowlist zorunlu. |
| **Çıktı** | Şema + izin bağımlılığı (`require_grant`) + testler |
| **Sorumlu** | `SEC` + `DB` + `LEGAL` |

### D-03 · Tenant izolasyonu ve Row-Level Security

| Alan | İçerik |
|---|---|
| **Amaç** | `tenant_id` + PostgreSQL RLS politikaları ile ikinci savunma hattı |
| **Gerekçe** | Uygulama katmanı hatasında kiracı sızıntısını DB'nin engellemesi — RSK-009 |
| **Öncelik** | **P1** |
| **Bağımlılıklar** | V-01 (PostgreSQL şart — SQLite'ta RLS yoktur), D-02 |
| **Efor** | 4-6 AG |
| **Başarı ölçütü** | `test_tenant_rls_enforced_at_db`: `tenant_id` filtresi olmayan ham SQL bile 0 satır döndürüyor |
| **Risk** | Bağlantı havuzunda `SET LOCAL` sızıntısı → transaction-scoped ayar zorunlu, test ile kanıtlanmalı |
| **Çıktı** | RLS politikaları + bağlantı katmanı + test |
| **Sorumlu** | `DB` + `SEC` |

### B-01 · Diyetisyen kimliği ve klinik iş akışı MVP

| Alan | İçerik |
|---|---|
| **Amaç** | `tenants`, `practitioners`, `practitioner_credentials`, `practitioner_notes`, `plan_approvals` |
| **Gerekçe** | B2B pilotunun ürün çekirdeği — `docs/audit/dietitian_b2b_blueprint.md` Bölüm 4 |
| **Öncelik** | **P2** (ticari olarak yüksek, teknik olarak D-01/D-02/D-03'e bağımlı) |
| **Bağımlılıklar** | **D-01, D-02, D-03 zorunlu** (RSK-001 kapı kuralı) |
| **Efor** | 10-15 AG |
| **Başarı ölçütü** | `test_dietitian_client_data_isolation` yeşil; iki diyetisyen birbirinin danışanını hiçbir yoldan göremiyor; her erişim loglanıyor |
| **Risk** | Kapı kuralının atlanması → P0. Ayrıca mesleki doğrulama **manuel** olmalı; otomatik doğrulama iddiası yapılmamalı. |
| **Çıktı** | B2B şeması + diyetisyen ekranları + izolasyon testleri |
| **Sorumlu** | `BE` + `SEC` + `PO` |

### B-02 · Pilot ölçüm altyapısı ve gözlemlenebilirlik

| Alan | İçerik |
|---|---|
| **Amaç** | Pilot kullanıcı metrikleri, hata oranı, p95 latency, maliyet/kullanıcı panosu |
| **Gerekçe** | Pilot sonuçlarının ölçülebilir olması; TÜBİTAK 2. aşama ve yatırımcı sunumu için kanıt üretimi |
| **Öncelik** | **P2** |
| **Bağımlılıklar** | V-06, D-01 |
| **Efor** | 4-6 AG |
| **Başarı ölçütü** | Haftalık otomatik rapor: aktif kullanıcı, tamamlanan plan, güvenlik bloklaması sayısı, maliyet/kullanıcı, p95 latency |
| **Risk** | Ürün analitiğine sağlık verisi sızması → mevcut sıfır-PHI invaryantı (`src/llm_telemetry.py`) korunmalı, testle kanıtlanmalı |
| **Çıktı** | Pano + haftalık rapor script'i |
| **Sorumlu** | `BE` + `PO` |

---

## 4. Faz 4 — 3-6 Ay: Sertleştirme, Doğrulama ve Ticarileşme

### H-01 · Bağımsız güvenlik denetimi / sızma testi

| Alan | İçerik |
|---|---|
| **Amaç** | Üçüncü taraf tarafından yetkilendirme, IDOR/BOLA, prompt injection ve tenant izolasyonu testi |
| **Gerekçe** | Bu denetim **kod incelemesidir**, sızma testi değildir. RSK-005 ve RSK-009 için bağımsız doğrulama gereklidir. |
| **Öncelik** | **P1** (B2B pilotu öncesi) |
| **Bağımlılıklar** | D-03, B-01 |
| **Efor** | Dış kaynak — 5-10 AG koordinasyon |
| **Başarı ölçütü** | Kritik ve yüksek bulgu kalmamış; rapor arşivlenmiş |
| **Risk** | Pilot sonrası yapılırsa bulgular canlı veriyle karşılaşmış olur → **pilot öncesi** planlanmalı |
| **Çıktı** | Bağımsız denetim raporu + kapatma kayıtları |
| **Sorumlu** | `SEC` + `PO` |

### H-02 · Uzman doğrulama sürecinin kurumsallaştırılması

| Alan | İçerik |
|---|---|
| **Amaç** | Klinik içerik değişikliklerinin uzman onayından geçtiği, versiyonlanmış ve geri alınabilir bir süreç |
| **Gerekçe** | Bugün 6 kural ve 3 senaryo `pending_review` durumunda; onay süreci kişiye bağlı — RSK-008, KÖK-D |
| **Öncelik** | **P1** |
| **Bağımlılıklar** | V-03 |
| **Efor** | 5-8 AG (+ uzman zamanı) |
| **Başarı ölçütü** | Her yayınlanan klinik kural için onaylayan uzman, tarih, kaynak belge ve versiyon kayıtlı; onaysız kural yayına çıkamıyor |
| **Risk** | Tek uzmana bağımlılık → en az iki bağımsız gözden geçiren hedeflenmeli |
| **Çıktı** | Onay iş akışı + uzman panosu |
| **Sorumlu** | `CLIN` + `PO` |

### H-03 · Production sertleştirme

| Alan | İçerik |
|---|---|
| **Amaç** | Redis tabanlı dağıtık rate limit, NER destekli redaction, yedekleme/geri yükleme tatbikatı, olay müdahale prosedürü |
| **Gerekçe** | RSK-016 (P2), RSK-014 (P2) ve operasyonel dayanıklılık |
| **Öncelik** | **P2** |
| **Bağımlılıklar** | V-01 |
| **Efor** | 6-10 AG |
| **Başarı ölçütü** | Çoklu worker altında rate limit aşılmıyor (`test_rate_limit_redis_distributed`); yedekten geri yükleme tatbikatı belgelenmiş |
| **Risk** | Yedek geri yükleme tatbikatı yapılmadan "yedeğimiz var" denmesi — tatbikat zorunlu |
| **Çıktı** | Altyapı yapılandırması + tatbikat raporu |
| **Sorumlu** | `BE` + `SEC` |

### H-04 · Hukuki ve regülasyon çerçevesi

| Alan | İçerik |
|---|---|
| **Amaç** | KVKK aydınlatma/açık rıza versiyonlaması, üçüncü taraf LLM veri işleme sözleşmesi (DPA), saklama süreleri, tıbbi cihaz sınırının yazılı teyidi |
| **Gerekçe** | `docs/audit/security_privacy_audit.md:47, 50` — versiyonlu onam günlüğü ve DPA eksik |
| **Öncelik** | **P1** (B2B öncesi) |
| **Bağımlılıklar** | D-02 |
| **Efor** | Dış kaynak — 3-5 AG koordinasyon |
| **Başarı ölçütü** | Hukuk müşaviri onaylı belgeler mevcut; ürün metinleri bu çerçeveyle tutarlı |
| **Risk** | **Bu denetim hukuki uyum garantisi vermez.** Karar hukuk müşavirinindir. |
| **Çıktı** | Onam metinleri, DPA, saklama politikası |
| **Sorumlu** | `LEGAL` + `PO` |

### H-05 · Ticari doğrulama ve sunum materyalleri

| Alan | İçerik |
|---|---|
| **Amaç** | Pilot sonuçlarına dayalı ölçülebilir ticari kanıt (aktif kullanım, elde tutma, diyetisyen memnuniyeti, birim maliyet) |
| **Gerekçe** | TÜBİTAK 2. aşama ve yatırımcı görüşmeleri için kanıt tabanı |
| **Öncelik** | **P2** |
| **Bağımlılıklar** | B-02, H-02 |
| **Efor** | 5-8 AG |
| **Başarı ölçütü** | Sunum, iddia değil **ölçüm** içeriyor; her rakam kaynağına bağlanabiliyor |
| **Risk** | Kodda karşılığı olmayan özelliğin sunumda "var" gösterilmesi — `docs/audit/project_understanding.md` sınıflandırması sunum için bağlayıcı kabul edilmeli |
| **Çıktı** | Ölçüm tabanlı sunum seti |
| **Sorumlu** | `PO` |

---

## 5. Bağımlılık Zinciri (Özet)

```
G-01 ─┬─> V-01 ─┬─> D-01 ─┬─> D-02 ─┬─> D-03 ─> B-01 ─> H-01
      │         │         │         │                    │
G-02 ─┴─────────┘         │         └─> H-04             └─> B-02 ─> H-05
                          │
G-03, G-04, G-05 (paralel)│
                          └─> H-03

V-02 ─> V-03 ─> H-02        (klinik hat, V-01'den bağımsız ilerleyebilir)
V-02 ─> V-04
V-05, V-06 (paralel, bağımsız)
```

**Kritik yol:** `G-01 → V-01 → D-01 → D-02 → D-03 → B-01 → H-01` — yaklaşık 40-55 AG.
**Paralel klinik hat:** `V-02 → V-03 → H-02` — yaklaşık 15-22 AG. Tek geliştirici varsayımında bu iki hat sıralı ilerler; klinik hattın önceliklendirilmesi RSK-007'nin etkisi nedeniyle önerilir.

---

## 6. İlk 10 Öncelik (Uygulama Sırası)

| # | Görev | Öncelik | Efor | Neden bu sırada? |
|---|---|---|---|---|
| 1 | **G-01** Alembic zinciri | P1 | 1-2 AG | Sessiz bozulma; her yeni ortamda patlar |
| 2 | **G-02** `role` claim kararı | P1 | 0,5-1 AG | Ucuz; yetkilendirme yüzeyini dürüstleştirir |
| 3 | **G-04** Secret sıkılaştırma | P1 | 0,5 AG | Ucuz; staging'de bilinen anahtar riski |
| 4 | **G-03** `require_admin` → `Depends` | P2 | 0,5 AG | G-02 ile aynı dosya ailesi; birlikte ucuz |
| 5 | **G-05** Eşzamanlılık testi + kilit | P1 | 1-2 AG | Veri kaybı riski; V-01 beklemeden köprü önlem |
| 6 | **V-02** TİTCK marka eşlemesi | P1 | 5-8 AG | En yüksek klinik etki; sessiz negatif uyarıyı kapatır |
| 7 | **V-01** PostgreSQL + normalizasyon | P1 | 8-12 AG | Dört riski birden kapatan kök müdahale |
| 8 | **V-03** Klinik içerik deposu | P1 | 4-6 AG | Uzman onayını motora bağlar |
| 9 | **V-04** TİTCK KÜB/KT RAG ingest | P1 | 3-5 AG | Türkçe resmi kaynak boşluğu |
| 10 | **V-05** Eval CI gate | P2 | 3-4 AG | Sonraki tüm AI değişikliklerini korur |

---

## 7. Yol Haritası Kabul Kriterleri

Bir faz "tamamlandı" sayılmak için:

1. Faza ait tüm P1 görevlerin başarı ölçütleri **testle** kanıtlanmış olmalıdır (iddia yeterli değildir).
2. `docs/audit/risk_register.md` içindeki ilgili riskler `KAPANDI` durumuna alınmış ve kapatan commit referansı eklenmiş olmalıdır.
3. `CLIN` sahipli hiçbir görev teknik ekip tarafından tek başına kapatılamaz.
4. `LEGAL` doğrulaması gereken maddelerde bu belge **uyum garantisi vermez**; yalnızca teknik hazırlığı raporlar.
