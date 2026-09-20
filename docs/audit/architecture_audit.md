# CureMenu — Architecture & Structural Audit

**Dosya:** `docs/audit/architecture_audit.md`  
**Kapsam:** Katman ayrımı, Router/Service/Repository mimarisi, LangGraph akışları, bağımlılıklar, eşzamanlılık ve kod organizasyonu.

---

## 1. Katmanlı Mimari Değerlendirmesi

CureMenu, mimari dokümantasyonunda (`docs/ARCHITECTURE.md`) 6 mantıksal katman tanımlamıştır:
1. `Governance` (`src/governance/`) — Denetlenebilirlik, event sourcing, KPI.
2. `Quality` (`src/quality/`) — Güven skoru, kural motoru, gıda kısıtları, alıntı doğrulama.
3. `Medical Knowledge` (`src/medical_knowledge/`) — Normalizasyon, ilaç kuralları, güvenlik denetimi.
4. `Rules` (`src/rules/`) — İş kuralları ve politika yönetimi.
5. `Grocery` (`src/grocery/`) — E-ticaret, sepet, fiyat bantları, besin profili.
6. `Privacy` (`src/privacy/`) — Veri maskeleme, PII/PHI koruması.

### 1.1 Katman İhlalleri ve Sızıntılar (Layer Leaks)

| İhlal Türü | Konum | Kanıt / Açıklama | Seviye |
|---|---|---|---|
| **Domain Logic in Router** | `src/routers/chat.py:420-890` | CureBot niyet ayrıştırması, fallback üretimi ve yanıt biçimlendirme mantığı doğrudan router fonksiyonu içinde yürütülüyor. | **P2** |
| **Direct DB Access in Router** | `src/routers/tools.py:800-920` | Router'lar bir servis katmanı olmaksızın doğrudan ham SQLite fonksiyonlarını (`artifact_kaydet`, `etkilesim_logla`) çağırıyor. | **P2** |
| **Monolithic Router (God Object)** | `src/routers/chat.py` (1,519 satır) | Tek bir router dosyasında streaming, HTTP endpoint, niyet çözümleme, geçmiş sınırlandırması ve karar kaydı bulunuyor. | **P2** |
| **Monolithic Tool Router** | `src/routers/tools.py` (1,374 satır) | Menü tarama, buzdolabı OCR, tahlil PDF parse, tarif, atıştırmalık ve haftalık plan tek bir router'da toplanmış. | **P2** |
| **Monolithic Database Module** | `src/database.py` (1,114 satır) | 8 farklı tablonun CRUD operasyonları, singleton DB init, migration fallback ve JSON serializasyonu tek dosyada. | **P2** |

---

## 2. LangGraph ve Çoklu Ajan Orkestrasyonu

### 2.1 Graph Yapısı (`src/graph.py`)

LangGraph `StateGraph(AgentState)` modeliyle inşa edilmiştir:
- **`supervisor`:** Kullanıcı isteğini analiz eder ve ilgili alt ajana (`DIETITIAN`, `CHEF`, `FINISH`) yönlendirir.
- **`triyaj` (`onceliklendirme_node`):** Sağlık risklerini önceliklendirir.
- **`doktor` (`beslenme_uzmani`):** Yemek ve tarif seçeneklerini üretir.
- **`denetmen` (`denetleyici_node`):** Güvenlik kontrolü yapar; `kural_kontrolu` conditional edge'i ile döngüye karar verir.
- **`sef` (`mutfak_sefi_node`):** Onaylanan yemeğin tarifini ve hazırlanışını çıkarır.
- **`raporlayici` (`adime_raporlayici_node`):** Sonucu yapılandırılmış biçimde tamamlar.

### 2.2 Guardrail ve Döngü Güvenliği
- `MAX_DENEME = 3` (`src/graph.py:12`): Sonsuz döngüyü önleyen fren mekanizması mevcuttur. Deneme limiti aşıldığında sistem çökmek yerine `limit_asildi` kenarı üzerinden güvenli biçimde sonlanır (`END`).
- `generate_with_safety_repair` (`src/quality/food_constraints.py:145`): Generative araçlar için en fazla 2 onarım turu (`max_repairs=2`) içeren deterministik onarım döngüsü devrededir.

---

## 3. Async / Sync Karışıklığı ve İş Parçacığı Yönetimi

FastAPI async endpoint'leri içinde senkron (blocking) kütüphaneler kullanılmaktadır:
- **PyMuPDF (`fitz`):** `src/routers/tools.py:88` içinde PDF parsing senkron çalışmaktadır.
- **ChromaDB:** `src/memory.py` içinde vektör sorguları senkron çalışmaktadır.
- **Çözüm:** `run_in_threadpool` (`src/routers/tools.py:3`, `src/routers/chat.py:6`) ile thread havuzuna devredilerek event loop'un kilitlenmesi engellenmiştir. Bu doğru bir pratiktir ancak yoğun yük altında thread havuzu tüketimine dikkat edilmelidir.

---

## 4. Konfigürasyon ve Başlatma Güvenliği (`src/config.py`)

- `validate_startup_security()` (`src/config.py:160`): Uygulama başlarken Pydantic üzerinden kritik güvenlik kontrolleri çalışır.
- Üretim ortamında (`is_production=True`) default JWT secret, `*` CORS origin, `DEBUG=True` veya eksik API anahtarı varsa uygulama ayağa kalkmaz (Fail-Fast).
- Çoklu instance (`CUREMENU_INSTANCE_COUNT > 1`) konfigürasyonunda SQLite kullanımını engelleyen katı kontrol (`src/config.py:195`) mevcuttur.

---

## 5. Mimari İyileştirme Önerileri

1. **Servis Katmanı Ayrımı (Service Layer Pattern):**  
   `src/routers/` ile `src/database.py` arasına `src/services/` katmanı eklenmeli (`ChatService`, `WeeklyPlanService`, `MediaService`, `AuthService`).
2. **Repository Pattern Uygulaması:**  
   `src/database.py` tek bir dosya yerine domain bazlı repository'lere bölünmeli:
   - `src/repositories/profile_repository.py`
   - `src/repositories/decision_repository.py`
   - `src/repositories/analytics_repository.py`
   - `src/repositories/media_repository.py`
3. **Pydantic Schemas vs Models Ayrımı:**  
   `src/models.py` içindeki API Request/Response şemaları `src/schemas/` altına, domain varlıkları `src/models/` altına ayrılmalıdır.
