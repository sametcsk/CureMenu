# CureMenu — Açık Sorular ve Karar Kütüğü (Open Questions & Decisions)

**Dosya:** `docs/audit/OPEN_QUESTIONS.md`
**Amaç:** Denetim sürecinde ortaya çıkan, koddan tek başına doğrulanamayan, kullanıcıdan (ürün sahibi/kurucu) karar bekleyen, klinik uzman veya hukuk müşaviri onayı gerektiren tüm açık konuların tek kütükte toplanması.
**Kaynak:** `evidence_index.md` (U-01..U-03, C-01..C-10) + `risk_register.md` + `dietitian_b2b_blueprint.md` §10 + `drug_database_blueprint.md` §2 + `security_privacy_audit.md`.

---

## 0. Okuma Kılavuzu ve Sorumluluk Dağılımı

Her açık konu için **mevcut durum**, **neden açık olduğu**, **alınması gereken karar**, **risk/etki** ve **sorumlu taraf** tanımlanmıştır.

| Kategori | Sorumlu | Neden Koddan Çözülemez? |
|---|---|---|
| **1. Koddan Doğrulanamayan İddialar** | `QA` / `PO` | Test çalıştırma veya bağımsız güvenlik testi gerektirir; salt-okuma denetimiyle çözülemez. |
| **2. Kullanıcıdan Karar Bekleyen Konular** | `PO` (Kurucu) | Ürün stratejisi, mimari yön ve ticari model tercihidir; kod kural koyamaz. |
| **3. Klinik Uzman Doğrulaması** | `CLIN` (Melih Hoca / Diyetisyen) | Tıbbi doğruluk ve hasta güvenliği konusudur; teknik ekip tek başına kapatamaz (`risk_register.md:243`). |
| **4. Lisans ve Hukuki Kararlar** | `LEGAL` (Hukuk Müşaviri) | KVKK, telif ve tıbbi cihaz mevzuatı konusudur; teknik analiz hukuki garanti veremez. |

---

## 1. Koddan Doğrulanamayan İddialar (Unverified Claims)

### Q-01 · Test Geçiş Oranı ve Çalışma Süresi (U-01, C-08)

| Alan | İçerik |
|---|---|
| **İddia** | Eski kayıtlarda yer alan "645 test %100 geçiyor" iddiası (`test_quality_audit.md` ve `executive_summary.md`'de "675 test toplandı; bu turda tamamı çalıştırılmadı" olarak düzeltilmiştir). |
| **Mevcut Durum** | `pytest --collect-only -q` ile repo kökünde **58 test dosyasında 675 test öğesi** toplanmıştır (yeniden ölçüm 8 Eylül 2026; `evidence_index.md:107`). CI kapsamı (`--ignore=tests/e2e`) **645 öğe** toplar. Testlerin **tamamı çalıştırılmamıştır** (geçiş oranı ve süre yeniden ölçülmelidir). |
| **Neden Açık?** | **645 ↔ 675 artık bir çelişki değildir** — 645 CI kapsamı, 675 repo kökü toplamıdır (fark: `tests/e2e` altındaki 30 öğe). Açık kalan tek şey **geçiş oranıdır**: toplanan öğelerin kaçının geçtiği ve kaçının mock/fixture bağımlılığı olduğu ölçülmemiştir. |
| **Gereken Eylem** | Test paketi tam olarak çalıştırılmalı, güncel geçiş/hata/uyarı sayıları ve süre ölçülmelidir (`CONSOLIDATED_ACTION_PLAN.md` A-15). |
| **Sorumlu** | `QA` + `PO` |

### Q-02 · Geliştirme Dönemi ve Commit Geçmişi (U-02, C-10)

| Alan | İçerik |
|---|---|
| **İddia** | Eski rapordaki "22 Haziran 2026 – Eylül 2026" ifadesi (`executive_summary.md`'de "22 Haziran–25 Ağustos 2026, ayrıca Eylül 2026 uncommitted çalışma kopyası" olarak düzeltilmiştir). |
| **Mevcut Durum** | `git rev-list --count HEAD` çıktısı **149 commit** olarak doğrulanmıştır. Git ile doğrulanan dönem: ilk commit `60958de` **2026-06-22**, son commit `86eb6f3` **2026-08-25** tarihlidir (`evidence_index.md:108, 118`). Eylül ayı çalışmaları (`scripts/cost_report.py`, `tests/test_llm_telemetry.py`, `src/routers/tools.py`, `docs/RAILWAY_DEPLOYMENT_CHECKLIST.md`) çalışma dizininde **uncommitted çalışma kopyası** durumundadır. |
| **Neden Açık?** | Git commit geçmişine göre dönem 22 Haziran – 25 Ağustos 2026'dır. "Eylül 2026" ifadesi uncommitted çalışma kopyasını temsil etmektedir. |
| **Gereken Eylem** | Çalışma dizinindeki uncommitted değişiklikler gözden geçirilip commit edilmeli veya raporlardaki "22 Haziran–25 Ağustos 2026, ayrıca Eylül 2026 uncommitted çalışma kopyası" ifadesi korunmalıdır. |
| **Sorumlu** | `PO` |

### Q-03 · JWT `role` Claim İstismar Edilebilirliği (U-03, RSK-005)

| Alan | İçerik |
|---|---|
| **İddia** | JWT token'ında taşınan `role="user"` claim'i hiçbir yerde doğrulanmıyor (`src/auth.py:63-96`); ancak bugün açık bir yetki yükseltme (privilege escalation) açığı tespit edilmemiştir. |
| **Mevcut Durum** | Statik kod analizinde `role` claim'ini okuyan hiçbir endpoint bulunamadığı için bugün doğrudan istismar yolu görünmemektedir (`evidence_index.md:32, 119`). |
| **Neden Açık?** | Statik kod analizi bir **sızma testi (penetration test) değildir**. Farklı kütüphane davranışları veya token manipülasyonu senaryoları dinamik güvenlik testi gerektirir. |
| **Gereken Eylem** | Bağımsız güvenlik testi (A-12 / `prioritized_roadmap.md` H-01) kapsamında token manipülasyon senaryoları sınanmalıdır. Kısa vadede `role` claim'i ya doğrulanmalı ya kaldırılmalıdır (`CONSOLIDATED_ACTION_PLAN.md` A-02). |
| **Sorumlu** | `SEC` |

### Q-04 · İlaç-Besin Senaryo Kütüğü Büyüklüğü (C-09, RSK-008)

| Alan | İçerik |
|---|---|
| **İddia** | Eski raporda geçen "100+ senaryo iskeleti" ifadesi (`executive_summary.md`'de "3 aktif taslak + 1 şablon" olarak düzeltilmiştir). |
| **Mevcut Durum** | `docs/drug_food_scenarios.csv` dosyası başlık dahil **5 satırdır**: DF-001 (Warfarin/K vit), DF-002 (Statin/Greyfurt), DF-003 (MAOI/Tiramin) ve DF-004 (boş şablon satırı) (`evidence_index.md:109, 136`). Dosya boyutu 950 bayttır. |
| **Neden Açık?** | "100+" iddiası kodda veya dokümantasyonda doğrulanmamıştır. Blueprint'te tanımlanan 11 senaryonun (`drug_database_blueprint.md:86-113`) bile yalnızca 3'ü bu CSV'dedir. |
| **Gereken Eylem** | Blueprint'teki 11 senaryo uzman onayına hazırlanarak CSV/veritabanına işlenmelidir (`CONSOLIDATED_ACTION_PLAN.md` A-07, A-15). |
| **Sorumlu** | `PO` + `CLIN` |

---

## 2. Kullanıcıdan Karar Bekleyen Konular (Product & Architecture Decisions)

### Q-05 · B2B Diyetisyen Modelinde İlerlenecek mi?

| Alan | İçerik |
|---|---|
| **Bağlam** | `docs/BETA_ROADMAP.md:211` ("Decide whether to continue B2C, B2B dietitian tooling, clinic pilot...") karar noktasını açık bırakmıştır. `docs/audit/dietitian_b2b_blueprint.md` 326 satırlık kapsamlı bir hedef model tanımlamaktadır; ancak bugün kodda tek bir satır B2B kodu yoktur. |
| **Seçenek A (Önerilen)** | **B2C MVP'yi stabilize et, B2B'yi A0-A6 fazlarıyla aşamalı planla:** Önce PostgreSQL normalizasyonu (A-06) ve denetim izi (A-09) yapılır; ardından 3-5 diyetisyenle pilot (A-19) başlatılır. |
| **Seçenek B** | **Yalnızca B2C / Aile odaklı kal:** B2B karmaşıklığına (tenants, RLS, credentials, consent cascade) girilmez; tüketici aboneliği ve bireysel karar destek güçlendirilir. |
| **Etki** | Seçenek A seçilirse mimari yol haritası Faz 3'ü (`CONSOLIDATED_ACTION_PLAN.md` A-09..A-11, A-19) zorunlu kılar. Seçenek B seçilirse bu iş paketleri elenir, efor yarıya iner. |
| **Sorumlu** | `PO` (Kurucu) |

### Q-06 · B2B Tenant Birimi: Solo Diyetisyen vs. Klinik / Kurum

| Alan | İçerik |
|---|---|
| **Bağlam** | `dietitian_b2b_blueprint.md:140-147` hedef şemasında `tenants` tablosu `type (solo / clinic)` alanını destekler şekilde tasarlanmıştır. |
| **Seçenek A** | **Solo Practitioner odaklı (Bireysel Diyetisyen):** Her diyetisyen kendi bağımsız tenant'ıdır. İzinler doğrudan diyetisyen-danışan arasındadır. Organizasyon içi rol yönetimi gerekmez. |
| **Seçenek B** | **Clinic / Multi-Practitioner (Klinik / Hastane):** Bir klinikte birden fazla diyetisyen, klinik yöneticisi ve sekreter rolü vardır. Danışan kliniğe veya belirli bir diyetisyene atanabilir. |
| **Karar Gereksinimi** | MVP aşamasında yalnızca **Solo** mu desteklenecek, yoksa ilk günden **Clinic** yetkilendirme hiyerarşisi mi kurulacak? (Öneri: MVP'de Solo başla, şemayı Clinic-ready tut). |
| **Sorumlu** | `PO` |

### Q-07 · Diyetisyen Mesleki Doğrulama Yöntemi

| Alan | İçerik |
|---|---|
| **Bağlam** | `dietitian_b2b_blueprint.md:152-163` `practitioner_credentials` varlığı; invaryant 6: *"verification_status manuel bir insan kararıdır; otomatik doğrulama iddiası yapılmamalıdır"* (`dietitian_b2b_blueprint.md:218`). |
| **Seçenek A** | **Manuel İnceleme:** Diyetisyen diploma / oda sicil belgesi yükler; CureMenu yöneticisi kontrol edip onaylar (`verification_status: verified`, `verified_by: admin_id`). |
| **Seçenek B** | **Resmi Entegrasyon (Gelecek):** TBD (Türkiye Diyetisyenler Derneği / e-Devlet / Sağlık Bakanlığı veri tabanı). Bugün kamuya açık sorgulama API'si bulunmamaktadır. |
| **Karar Gereksinimi** | Pilot aşamasında manuel onay süreci kimin operasyonel sorumluluğunda olacak? Doğrulama kriterleri (beslenme ve diyetetik lisans diploması şartı) yazılı hale getirilmeli midir? |
| **Sorumlu** | `PO` + `LEGAL` |

### Q-08 · Danışan Şeffaflığı: "Kim Verime Baktı?" Günlüğü

| Alan | İçerik |
|---|---|
| **Bağlam** | `dietitian_b2b_blueprint.md:313` açık sorusu; `data_access_log` tablosu (`dietitian_b2b_blueprint.md:181-194`). |
| **Seçenek A** | **Tam Şeffaflık (Önerilen - KVKK dostu):** Danışan kendi profilinde "Veri Erişim Geçmişi" sekmesinde hangi diyetisyenin hangi tarihte ne amaçla profiline veya tahliline eriştiğini görür. |
| **Seçenek B** | **Yalnızca İç Denetim:** Erişim kayıtları yalnızca platform yöneticisi ve diyetisyen paneli denetiminde tutulur; danışana doğrudan gösterilmez (talep halinde KVKK ihracı ile verilir). |
| **Etki** | Seçenek A güveni ve KVKK uyumunu artırır; ancak diyetisyenlerde "izlenme" hissi yaratabilir. |
| **Sorumlu** | `PO` |

### Q-09 · Diyetisyen Notlarının At-Rest Şifrelenmesi

| Alan | İçerik |
|---|---|
| **Bağlam** | `dietitian_b2b_blueprint.md:187` `practitioner_notes.body (şifreli/at-rest)`; `dietitian_b2b_blueprint.md:312`. |
| **Karar Gereksinimi** | Diyetisyenin danışan hakkında yazdığı serbest klinik notlar veritabanında kolon seviyesinde şifrelenecek mi (envelope encryption / KMS)? Yoksa disk düzeyinde şifreleme (PostgreSQL transparent data encryption / Railway volume encryption) yeterli kabul edilecek mi? |
| **Maliyet/Karmaşıklık** | Kolon seviyesi şifreleme anahtar yönetimi ve arama kısıtı getirir; ancak veritabanı sızıntısında notları korur. MVP için disk şifrelemesi + strict RLS önerilir; kurumsal aşamada KMS'e geçilebilir. |
| **Sorumlu** | `SEC` + `PO` |

### Q-10 · Repo Hijyeni: Kök Dizindeki Kalıntı Dosyaların Durumu

| Alan | İçerik |
|---|---|
| **Bağlam** | `dead_code_report.md:10-16` ve `risk_register.md:197` (RSK-022, P3). Bu denetim serisi **hiçbir dosya silmemiştir**. |
| **Dosyalar** |
| | 1. `clean_db.py` (215 B) — `scripts/` altına taşınmalı mı, silinmeli mi? |
| | 2. `temp_collect.txt` (76 KB) — Silinmeli mi? (pytest çıktı kalıntısı) |
| | 3. `healmenu_latest.zip` (11 MB) & `healmenu_safe_release_*.zip` (10 MB) — Arşivlenip repodan çıkarılmalı mı? |
| | 4. `railway_healmenu_readonly.db*` (3.3 MB) — **Kritik:** Bu bir üretim veri yedeği midir? Silinmeden önce içeriği kontrol edilmeli midir? |
| **Gereken Eylem** | Kullanıcı onayına istinaden `railway_healmenu_readonly.db` incelenmeli; binary/zip dosyalar `.gitignore`'a eklenip depodan temizlenmelidir (`CONSOLIDATED_ACTION_PLAN.md` A-27). |
| **Sorumlu** | `PO` + `BE` |

### Q-11 · JWT `role` Claim'inin Geleceği

| Alan | İçerik |
|---|---|
| **Bağlam** | `src/auth.py:40`'ta üretilen ama doğrulanmayan `role` claim'i (`risk_register.md` RSK-005, `dietitian_b2b_blueprint.md` B2B-SEC-01). |
| **Seçenek A (B2B Hazırlığı - Önerilen)** | Token doğrulamasında allowlist (`user`, `practitioner`, `admin`) kontrolü ekle + `require_role(role)` FastAPI bağımlılığı oluştur (`CONSOLIDATED_ACTION_PLAN.md` A-02). |
| **Seçenek B (Minimalist)** | B2B'ye kadar `role` claim'ini payload'dan tamamen kaldır; token'ı yalnızca `sub=user_id` ile dürüst ve yalın tut. |
| **Sorumlu** | `SEC` + `PO` |

### Q-12 · Halüsinasyon CI Değerlendirme Eşiği

| Alan | İçerik |
|---|---|
| **Bağlam** | `data/eval/golden_dataset_v1.json` veri setinin CI/CD hattına bağlanması (`CONSOLIDATED_ACTION_PLAN.md` A-17, RSK-018). |
| **Karar Gereksinimi** | DeepEval / Ragas ile ölçülecek metrikler (Faithfulness, Answer Relevance, Hallucination Score) için PR bloklama eşik değeri ne olmalıdır? |
| **Öneri** | Başlangıçta **Faithfulness ≥ 0.85** ve **Hallucination ≤ 0.10**; 3 çalıştırma ortalaması alınarak flaky test engellenmeli. |
| **Sorumlu** | `AI` + `QA` |

---

## 3. Uzman Doğrulaması Gereken Klinik Konular (Clinical Validation)

> **Klinik İlke:** Aşağıdaki kararlar yazılım mühendisleri tarafından tek başına verilemez. Farmakoloji danışmanı (Melih Hoca) ve uzman klinik diyetisyen onayı şarttır (`risk_register.md:243`).

### Q-13 · 11 Öncelikli İlaç-Besin Senaryosunun Onayı

| Alan | İçerik |
|---|---|
| **Bağlam** | `drug_database_blueprint.md:86-113`'te listelenen 11 senaryo ve `docs/drug_food_scenarios.csv`'deki 3 senaryo (`pending_review`). |
| **Senaryo Listesi** |
| | 1. **Varfarin ↔ K Vitamini:** "Tutarlı tüketim" mesajı ve INR dalgalanma uyarısı klinik olarak onaylandı mı? |
| | 2. **Statinler (Atorvastatin/Simvastatin) ↔ Greyfurt:** "Kesin kaçın" kuralı doza bakılmaksızın tüm statinler için geçerli mi? (Rosuvastatin/Pravastatin istisnaları eklenecek mi?) |
| | 3. **Levotiroksin ↔ Kahve/Süt/Kalsiyum/Demir:** 30-60 dakika açlık kuralı yeterli mi? Kalsiyum/demir için 2-4 saat aralık gerekir mi? |
| | 4. **Metformin ↔ Alkol / Uzun Süreli Açlık:** Laktik asidoz ve hipoglisemi risk dili nasıl çerçevelenmeli? |
| | 5. **Demir Preparatları ↔ Siyah Çay/Kahve/Süt:** Çay/kahve ile demir ilacı arasında önerilen minimum süre (1-2 saat) nedir? C vitamini ile birlikte tüketim önerisi eklenecek mi? |
| | 6. **Florokinolon / Tetrasiklin (Siprofloksasin vb.) ↔ Süt Ürünleri:** 2 saat önce / 4-6 saat sonra kuralı standartlaştırılmalı mı? |
| | 7. **Bifosfonatlar (Alendronat vb.) ↔ Tüm Besinler:** Sabah aç karnına, dik pozisyonda 30 dk bekleme kuralının kullanıcıya aktarımı. |
| | 8. **ACE İnhibitörleri / ARB ↔ Potasyum Tuz İkameleri & Meyan Kökü:** Hiperkalemi riski ve diyet tuzu (potasyum klorür) uyarı dili. |
| | 9. **Ramazan Orucu & İlaç/Öğün Zamanlaması:** Sahur-iftar arasına sıkışan dozlar için genel ilke nedir? |
| | 10. **Geleneksel Türk Bitkisel Çayları (Adaçayı, Sarı Kantaron, Yeşil Çay) ↔ Kronik İlaçlar:** CYP3A4 ve CYP2C9 etkileşimleri. |
| | 11. **Helicobacter Pylori Tedavisi ↔ Besin Toleransı:** PPI + ikili antibiyotik zamanlaması ve probiyotik kullanımı. |
| **Gereken Eylem** | Her senaryo için etken madde, risk seviyesi (HIGH/MED/LOW), klinik öneri metni, kanıt seviyesi (A/B/C/D) ve kaynak belge Melih Hoca ve diyetisyen tarafından imzalı/onaylı hale getirilmelidir. |
| **Sorumlu** | `CLIN` (Melih Hoca + Diyetisyen) |

### Q-14 · TİTCK Marka → Etken Madde Eşlemesinin Klinik Doğrulaması

| Alan | İçerik |
|---|---|
| **Bağlam** | `drug_database_blueprint.md:27-38` `turkish_drug_brands` tablosu ve `prioritized_roadmap.md` V-02. |
| **Klinik Risk** | Yerli marka adının (ör. "Glifor 1000mg" → Metformin, "Euthyrox 50mcg" → Levotiroksin, "Coumadin 5mg" → Varfarin, "Ferro Sanol Duodenal" → Demir II Glisin Sülfat) yanlış eşlenmesi yanlış veya eksik klinik uyarı üretir. |
| **Gereken Eylem** | Otomatik çıkarılan marka-etken madde eşleme tablosundan klinik uzman tarafından **en az %20 rastgele örneklem** seçilerek manuel çapraz kontrol yapılmalı ve hata oranı %0 hedeflenmelidir. |
| **Sorumlu** | `CLIN` |

### Q-15 · Kaynak Çelişkisinde Fail-Safe Politikasının Onayı

| Alan | İçerik |
|---|---|
| **Bağlam** | `drug_database_blueprint.md:74-83` Kaynak Çelişkisi ve Uyuşmazlık Çözüm Protokolü. |
| **Kural** | TİTCK, FDA ve EMA arasında öneri çeliştiğinde sistem: (1) Yerel TİTCK'yı önceler, (2) Çelişkide en güvenli tarafta kalır ("Avoid" uygular), (3) Kesin dilden kaçınıp uzmana yönlendirir. |
| **Gereken Eylem** | Bu algoritmanın klinik karar destek sınırları açısından uygunluğu Melih Hoca tarafından teyit edilmelidir. |
| **Sorumlu** | `CLIN` |

---

## 4. Lisans, Hukuki ve Veri Kaynağı Kararları (Legal & Licensing)

> **Hukuki İlke:** Aşağıdaki değerlendirmeler bir teknik denetim sonucudur; hukuki garanti yerine geçmez. Şirket hukuk müşaviri veya KVKK danışmanı tarafından yazılı olarak onaylanmalıdır (`risk_register.md:244`).

### Q-16 · TİTCK KÜB/KT Belgelerinin RAG İndeksine Alınması ve Lisans Durumu

| Alan | İçerik |
|---|---|
| **Bağlam** | `chatbot_rag_audit.md:62` ve `prioritized_roadmap.md` V-04 (A-08). RAG koleksiyonuna TİTCK KÜB/KT PDF'lerinin eklenmesi. |
| **Hukuki Soru** | TİTCK tarafından yayımlanan Kısa Ürün Bilgisi (KÜB) ve Kullanma Talimatı (KT) belgeleri kamuya açık resmi belgelerdir. Bu belgelerin taranması, vektörleştirilmesi ve ticari bir karar destek sisteminde RAG kaynağı olarak alıntılanması telif hakkı veya yeniden yayımlama kısıtına tabi midir? |
| **Gereken Eylem** | Hukuk müşavirinden TİTCK açık veri kullanım koşullarına ilişkin yazılı görüş alınmalıdır. |
| **Sorumlu** | `LEGAL` |

### Q-17 · Üçüncü Taraf LLM (Google Gemini) Veri İşleme Sözleşmesi (DPA)

| Alan | İçerik |
|---|---|
| **Bağlam** | `security_privacy_audit.md:50` "Eksik Kontrol"; `llm_telemetry.py` sıfır-PHI garantisi. |
| **Hukuki Soru** | Kullanıcı chat mesajları ve yemek sorguları Google Gemini API'ye gönderilmektedir. Her ne kadar kişisel kimlik (telefon/isim) gönderilmese de, serbest metin içinde kullanıcı tarafından yazılabilecek sağlık detayları mevcuttur. Google Cloud / Gemini kurumsal veri işleme sözleşmesi (DPA - Data Processing Agreement / Business Associate Agreement) imzalanmış mıdır? Google'ın bu verileri model eğitiminde kullanmadığı ("Zero Data Retention / No Training") kurumsal tier ile güvenceye alınmış mıdır? |
| **Gereken Eylem** | Google Cloud kurumsal hesap sözleşmesi incelenmeli, "Zero Data Logging / No Model Training" şartları hukuken belgelenmelidir. |
| **Sorumlu** | `LEGAL` + `SEC` |

### Q-18 · Tier 2 Klinik Veri Tabanı Lisanslama Stratejisi (Lexicomp / DrugBank)

| Alan | İçerik |
|---|---|
| **Bağlam** | `drug_database_blueprint.md:63-71` Kaynak Stratejisi; `project_understanding.md:49`. |
| **Ticari/Hukuki Soru** | Lexicomp veya DrugBank API entegrasyonu kurumsal lisans gerektirir (yıllık yüksek maliyet). |
| **Seçenek A (MVP)** | Tier 1 (TİTCK + FDA/EMA) + Tier 3 (DDInter/FooDrugs açık akademik) verisi uzman incelemesinden geçirilerek yerel canonical veri tabanı kurulur (Düşük maliyet, yüksek uzman iş yükü). |
| **Seçenek B (Kurumsal / B2B)** | B2B büyüme ve yatırım sonrası DrugBank / Lexicomp kurumsal API lisansı satın alınır. |
| **Karar Gereksinimi** | TÜBİTAK BİGG bütçesi ve tohum yatırım planında veri tabanı lisans bütçesi ayrılacak mıdır? |
| **Sorumlu** | `PO` |

### Q-19 · Sağlık Verisi ve Denetim İzi Saklama Süreleri (Data Retention)

| Alan | İçerik |
|---|---|
| **Bağlam** | `database_audit.md:53-66` Gizlilik Matrisi; `dietitian_b2b_blueprint.md:273` Denetim İzi Saklama. |
| **Mevcut Taslak Süreler** |
| | - AI Telemetrisi (`llm_usage`): **90 gün** (Anonim hash) |
| | - Ürün Analitiği (`analytics_events`): **90 gün** (Anonim ID) |
| | - Chat & Etkileşim Logları (`interaction_logs`): **365 gün** |
| | - Klinik Karar ve Denetim İzi (`clinical_decisions`, `data_access_log`): **3–5 yıl** |
| | - Sağlık Profili (`profiles`): **Hesap silinene kadar** (Unutulma hakkı ile anında silme) |
| **Gereken Eylem** | Bu saklama süreleri KVKK Kişisel Sağlık Verileri Hakkında Yönetmelik ve ilgili mevzuat açısından hukuk müşavirine onaylatılmalıdır. |
| **Sorumlu** | `LEGAL` |

### Q-20 · Tıbbi Cihaz / Karar Destek Sınırının Yazılı Teyidi (MDR / SaMD)

| Alan | İçerik |
|---|---|
| **Bağlam** | `executive_summary.md:64`, `project_understanding.md:81`. CureMenu bir tanı/tedavi cihazı değil, "Kişiselleştirilmiş Beslenme Karar Destek Asistanı" olarak konumlandırılmıştır. |
| **Hukuki Soru** | AB Tıbbi Cihaz Regülasyonu (MDR 2017/745 - Rule 11 / SaMD) ve TİTCK Tıbbi Cihaz Yönetmeliği kapsamında sistemin hangi özelliklerinin "Sağlık ve Yaşam Tarzı / Karar Destek", hangi özelliklerinin "Tıbbi Cihaz (Sınıf IIa)" kapsamına girebileceği sınır analizi yapılmalıdır. |
| **Gereken Eylem** | Medipol TTO mentorluğu çıktısı olarak hazırlanan regülasyon analizi hukuk müşaviri ile güncellenmeli; kullanıcı feragatnameleri (disclaimer) ve diyetisyen sözleşmeleri bu sınırla uyumlu tutulmalıdır. |
| **Sorumlu** | `LEGAL` + `PO` |

---

## 5. Karar ve Eylem Özeti Tablosu

| ID | Başlık | Kategori | Sorumlu | Öncelik / Zamanlama | Bağlı Görev |
|---|---|---|---|---|---|
| **Q-01** | Test sayısı ve geçiş ölçümü | Doğrulama | `QA`/`PO` | Hemen (0-2 Hafta) | A-15 |
| **Q-02** | Commit dönemi netleştirmesi | Doğrulama | `PO` | Hemen (0-2 Hafta) | A-15 |
| **Q-03** | `role` claim güvenlik doğrulaması | Güvenlik | `SEC` | 0-2 Hafta | A-02, A-12 |
| **Q-04** | Senaryo kütüğü sayısı düzeltmesi | Doğrulama | `PO`/`CLIN` | Hemen (0-2 Hafta) | A-07, A-15 |
| **Q-05** | B2B diyetisyen kararı | Ürün Stratejisi | `PO` | 2-4 Hafta | A-19 |
| **Q-06** | Tenant birimi (Solo vs Klinik) | Ürün/Mimari | `PO` | B2B öncesi (6 Hafta) | A-11, A-19 |
| **Q-07** | Diyetisyen doğrulama yöntemi | Ürün/Operasyon | `PO`/`LEGAL` | B2B öncesi (6 Hafta) | A-19 |
| **Q-08** | Danışan erişim günlüğü şeffaflığı | Ürün/Gizlilik | `PO` | Faz 3 (6-8 Hafta) | A-09 |
| **Q-09** | Notların at-rest şifrelenmesi | Güvenlik/Mimari | `SEC`/`PO` | Faz 3 (6-8 Hafta) | A-19 |
| **Q-10** | Repo kökü dosya temizliği | Teknik Borç | `PO`/`BE` | 0-2 Hafta | A-27 |
| **Q-11** | JWT `role` claim'inin akıbeti | Mimari/Güvenlik | `SEC`/`PO` | 0-2 Hafta | A-02 |
| **Q-12** | Eval CI eşik değeri | AI Kalite | `AI`/`QA` | 2-4 Hafta | A-17 |
| **Q-13** | 11 senaryonun klinik onayı | Klinik Güvenlik | `CLIN` | 2-6 Hafta | A-07, A-13 |
| **Q-14** | TİTCK marka eşleme doğrulaması | Klinik Güvenlik | `CLIN` | 2-6 Hafta | A-05 |
| **Q-15** | Çelişki çözüm protokolü onayı | Klinik Güvenlik | `CLIN` | 2-4 Hafta | A-07 |
| **Q-16** | TİTCK KÜB/KT RAG lisans durumu | Hukuki/Telif | `LEGAL` | 2-6 Hafta | A-08, A-14 |
| **Q-17** | Google Gemini DPA sözleşmesi | Hukuki/KVKK | `LEGAL`/`SEC` | 0-4 Hafta | A-14 |
| **Q-18** | Tier 2 veri tabanı lisanslama | Ticari/Bütçe | `PO` | 3-6 Ay | A-07 |
| **Q-19** | Veri saklama (retention) süreleri | Hukuki/KVKK | `LEGAL` | Faz 3 öncesi | A-09, A-14 |
| **Q-20** | Tıbbi cihaz / SaMD sınır teyidi | Hukuki/Regülasyon| `LEGAL`/`PO` | Faz 4 (3-6 Ay) | A-14, A-22 |
