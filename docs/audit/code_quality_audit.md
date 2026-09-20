# CureMenu — Code Quality & Complexity Audit

**Dosya:** `docs/audit/code_quality_audit.md`  
**Kapsam:** Fonksiyon uzunlukları, karmaşıklık, iç içe koşullar, hata yönetimi, broad exception kullanımı ve kopyala-yapıştır kodlar.

---

## 1. Kod Boyutu ve Karmaşıklık Analizi

### 1.1 En Uzun ve Karmaşık Fonksiyonlar

| Modül & Fonksiyon | Satır Sayısı | Karmaşıklık Nedeni | Risk Seviyesi |
|---|---|---|---|
| `src/routers/chat.py:chat_endpoint` | ~380 satır | Niyet tespiti, hedef çözümleme, profil doğrulama, LangGraph çağırma, streaming ve event mapping aynı fonksiyonda. | **P2** |
| `src/routers/tools.py:haftalik_plan_olustur_endpoint` | ~160 satır | Profil snapshot alma, kısıt çözümleme, generative prompt, JSON parse, güvenlik onarımı ve DB kaydı. | **P2** |
| `src/nodes.py:haftalik_plan_olustur` | ~105 satır | Çok büyük tek parça sistem prompt'u ve regex ile JSON çıkarma/parse etme. | **P2** |
| `src/curebot_intent.py:plan_curebot_semantically` | ~120 satır | Karmaşık kural tabloları ve LLM yönlendirme prompt'u inşası. | **P3** |
| `src/target_resolution.py:resolve_target_from_message` | ~95 satır | Türkçe akrabalık ve iyelik eklerinin (`annem`, `kızım`, `oğlum`) karmaşık regex eşleştirmesi. | **P3** |

---

## 2. Hata Yönetimi ve Exception Kalıpları

### 2.1 Broad Exception (`except Exception`) Taraması

Kod tabanında 18 farklı dosyada `except Exception` kullanılmaktadır:
- **İyi Uygulama:** Çoğu noktada `log_failure(logger, "component_action", e)` kullanılarak hata loglanmakta ve istemciye güvenli kullanıcı hatası (`kullanici_hatasi(e)`) dönülmektedir (`api.py:73`, `src/routers/tools.py:855`).
- **Riskli Nokta:** `src/nodes.py:763` ve `src/curebot_intent.py:350` gibi noktalarda JSON parse hataları genel bir `RuntimeError` veya fallback string'e dönüştürülürken alt hata tipi (ör. `json.JSONDecodeError`, `pydantic.ValidationError`) spesifik olarak ayrıştırılmamaktadır.

### 2.2 Sessizce Yutulan Hatalar (Swallowed Errors)
- `src/llm_telemetry.py:146`: Telemetri kayıt hataları bilinçli olarak yutulmaktadır (`try ... except Exception: pass`). Bu, ana ürün akışının telemetri veritabanı hatası yüzünden çökmesini engeller (doğru tasarım kararı).
- `src/database.py:98-120`: Migration için `ALTER TABLE ADD COLUMN` hataları `OperationalError` ile yutulmaktadır. Bu geçici SQLite çözümü yerine Alembic migrations kullanılmalıdır.

---

## 3. Kod Kokuları (Code Smells) ve Tekrarlar

1. **Magic Numbers ve Sabitler:**
   - `MODEL_CALL_TIMEOUT_SECONDS = 55` (`src/routers/tools.py:63`)
   - `MAX_HEALTH_RECORD_BYTES = 10 * 1024 * 1024` (`src/routers/tools.py:59`)
   - `MAX_DENEME = 3` (`src/graph.py:12`)
   - Bu değerler `src/config.py` içinde merkezi `Settings` nesnesine taşınmalıdır.
2. **Kopyala-Yapıştır / Paralel Mantık:**
   - Menü tarama (`/api/scan-menu`), buzdolabı tarama (`/api/scan-fridge`) ve menü görseli tarama (`/api/scan-menu-image`) endpoint'leri (`src/routers/tools.py`) neredeyse aynı güvenlik denetimi, metadata oluşturma ve karar kaydetme akışını tekrarlamaktadır.
3. **Pydantic Model Validasyon Başarısı:**
   - `src/models.py` içinde `_YAKINLIK_ALIASES`, `Yakinlik` validator'ü, `Cinsiyet` enum'ı ve `pattern` regex doğrulamaları oldukça temiz ve deklaratif yazılmıştır.

---

## 4. İyileştirme ve Refactoring Tavsiyeleri

- [ ] `src/routers/chat.py` dosyasını 3 alt modüle böl: `chat_turn_resolver.py`, `chat_response_composer.py`, `chat_routes.py`.
- [ ] `src/routers/tools.py` içindeki görsel/PDF tarama mantıklarını `src/services/multimodal_service.py` içine al.
- [ ] Ortak güvenlik uyarı ekleme mantığını (`_prepend_menu_safety_alerts`, `_compatibility_status_from_safety`) tek bir `ToolSafetyPresenter` sınıfında birleştir.
