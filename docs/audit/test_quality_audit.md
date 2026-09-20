# CureMenu — Test & Quality Assurance Audit

**Dosya:** `docs/audit/test_quality_audit.md`  
**Kapsam:** Birim testler, entegrasyon testleri, Playwright E2E senaryoları, mock kalitesi, adversarial testler, test hızı ve eksik test boşlukları.

---

## 1. Test Kapsamı ve İstatistikleri

CureMenu test altyapısı Pytest ve Playwright üzerine kurulmuştur:
- **Toplam Birim ve Entegrasyon Testi Sayısı:** **675 test öğesi toplandı** — repo kökünde `pytest --collect-only -q`, **58 test dosyası**, **620 `def test_` tanımı** (fark parametrizasyondan). CI kapsamı (`--ignore=tests/e2e`) **645 öğe**; `tests/e2e` **30 öğe**. Yalnızca collect-only ölçümüdür; testler çalıştırılmamıştır. Kanonik envanter: `docs/plan/load_testing_plan.md` §1.1
- **Geçiş Oranı & Durum:** **675 test toplandı; bu turda tamamı çalıştırılmadı** (Geçiş oranı ve süre yeniden ölçülmelidir).
- **Test Çalışma Süresi:** Bu denetim turunda testlerin tamamı çalıştırılmadığı için çalışma süresi ve geçiş durumu yeniden ölçülmelidir.
- **E2E Test Dosyaları:** `tests/e2e/test_critical_user_flows.py`, `tests/e2e/test_xss_regression.py` (40+ kullanıcı yolculuğu)

---

## 2. Test Kategorileri ve Güvence Alanları

| Test Dosyası | Kapsanan Güvence Alanı | Test Sayısı & Tip |
|---|---|---|
| `test_food_constraints.py` & `test_food_constraint_resolution.py` | 6 Gıda kısıt invaryantı, hastalık/alerji ayrımı, alerjen türetme kuralları. | Unit / Regresyon |
| `test_generative_repair.py` | Bounded repair loop (≤2 tur), tehlikeli taslağın onarılması veya fail-closed 422 dönmesi. | Integration |
| `test_target_resolution.py` & `test_target_multi_resolution.py` | "Kendim", "Eşim", "Annem", "Çocuklarım" niyet çözümlemesi, profil izolasyonu. | Unit / Algoritmik |
| `test_auth_security.py` & `test_account_privacy.py` | Şifre hashleme, JWT token ömrü, JTI iptali, hesap silme ve şifre rehash. | Security Integration |
| `test_frontend_xss.py` & `test_static_integrity.py` | DOMPurify sanitization, markdown enjeksiyonları, script tag izolasyonu. | Security / Static |
| `test_drug_food_scenarios.py` & `test_ilac_etkilesim.py` | Warfarin, Statin, Levotiroksin, Metformin, Siprofloksasin, Linezolid kuralları. | İlaç-Besin Güvenliği |
| `test_llm_telemetry.py` & `test_runtime_log_privacy.py` | Telemetriye PHI sızmaması, anonim kullanıcı hash'i, token/maliyet hesaplama. | Privacy / Compliance |
| `test_backup_verification.py` & `test_persistence.py` | SQLite yedek doğrulama, WAL bütünlüğü, F5 sonrası state restorasyonu. | Database / Storage |
| `test_critical_user_flows.py` (E2E) | Kayıt, giriş, profil kaydetme, CureBot sohbeti, menü analizi, PDF yükleme. | E2E Browser |

---

## 3. Test Boşlukları ve Yeni Eklenecek Test Senaryoları (Test Gap Analysis)

| Test Adı | Beklenen Davranış | Risk Seviyesi | Önerilen Mock / Fixture |
|---|---|---|---|
| `test_concurrent_profile_updates` | İki farklı isteğin aynı kullanıcının aile üyelerini eşzamanlı güncellemesi durumunda veri ezilmesinin (lost update) önlenmesi. | **P1** | ThreadPool / asyncio concurrent requests fixture |
| `test_titck_brand_to_active_ingredient` | Yerli marka ilaç isimlerinin (ör. "Glifor 1000mg", "Euthyrox 50mcg", "Coumadin 5mg") etken maddeye doğru çözümlenmesi. | **P1** | TİTCK mock registry |
| `test_dietitian_client_data_isolation` | Diyetisyen A'nın Diyetisyen B'nin danışan verilerine veya notlarına erişememesinin doğrulanması (Multi-Tenant BOLA/IDOR). | **P1** | Two-dietitian auth token fixtures |
| `test_deepeval_hallucination_metric` | LLM yanıtlarının RAG bağlamına sadakatinin (faithfulness score > 0.85) otomatik ölçülmesi. | **P2** | DeepEval / Ragas mock pipeline |
| `test_rate_limit_redis_distributed` | Çoklu worker altında rate limit sınırlarının aşılmadığının doğrulanması. | **P2** | Fakeredis / Redis container fixture |
