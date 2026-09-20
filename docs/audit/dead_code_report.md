# CureMenu — Dead Code & Legacy Assets Report

**Dosya:** `docs/audit/dead_code_report.md`  
**Kapsam:** Kullanılmayan import'lar, erişilemeyen fonksiyonlar, eski migration kalıntıları, geçici test dosyaları ve legacy kod analizi.

---

## 1. Kesin Ölü Kodlar (Definite Dead Code)

| Dosya / Varlık | Konum / Kanıt | Açıklama / Eylem |
|---|---|---|
| `clean_db.py` (Kök Dizin) | `/c/Users/samet/PycharmProjects/healmenu/clean_db.py` | 215 baytlık eski bir veritabanı temizleme script'i. Hiçbir yerde import edilmiyor. `scripts/` altına taşınmalı veya silinmeli. |
| `temp_collect.txt` (Kök Dizin) | `/c/Users/samet/PycharmProjects/healmenu/temp_collect.txt` | 76 KB'lık eski pytest çıktı dökümü. |
| `healmenu_latest.zip` & `healmenu_safe_release_*.zip` | Kök dizin | 11 MB ve 10 MB'lık eski sürüm paketleme kalıntıları. Git takibinde olmamalı (`.gitignore`'a eklenmeli). |
| `railway_healmenu_readonly.db*` | Kök dizin | 3.3 MB'lık salt okunur veritabanı yedeği. Proje deposunda binary DB tutulmamalı. |
| `.pytest-final-tmp`, `.pytest_cache` | Kök dizin | Geçici test önbellek dizinleri. |

---

## 2. Muhtemel Ölü Kod / Kullanılmayan Fonksiyonlar

| Dosya / Fonksiyon | Durum / Kanıt | Not |
|---|---|---|
| `src/profil_utils.py:tani_ara_icd11_api` | Canlı API çağrısı yapılmıyor; yerel `_ICD11_COMMON_MAP` ve `icd11_cache` kullanılıyor. | Gelecekte WHO ICD-11 canlı entegrasyonu planlandığı için tutulabilir ancak dokümante edilmeli. |
| `src/medical_knowledge/bioportal_client.py` | Aktif flow'lar tarafından doğrudan çağrılmıyor; yerel normalizasyon tercih ediliyor. | Harici terminoloji sağlayıcısı prototipi. |
| `src/grocery/capability.py` | Çok az yerde referans alınıyor. | Smart grocery yetenek bayrakları için tutuluyor. |

---

## 3. Legacy Ama Hâlâ Kullanılan Kodlar

| Kod Parçası | Konum | Neden Tutuluyor? |
|---|---|---|
| `kural_kontrolü = kural_kontrolu` | `src/graph.py:64` | Eski testlerde ve dokümantasyonda Türkçe karakterli `kural_kontrolü` ismiyle çağrıldığı için geriye dönük uyumluluk takma adı (alias) olarak tutuluyor. |
| `GOOGLE_MODEL` override | `src/config.py:54` | Eski `.env` dosyalarıyla uyumluluk için tutuluyor; yeni sistem `GEMINI_TEXT_MODEL` ve rol bazlı modelleri kullanıyor. |
| `_ensure_db()` içindeki `ALTER TABLE ADD COLUMN` | `src/database.py:98` | Alembic öncesi eski SQLite dosyalarını otomatik güncellemek için tutuluyor. |

---

## 4. Tutulmalı Ancak Dokümante Edilmesi Gereken Kodlar

- `data/rag_source_policy.json`: 16 PDF dosyasının neden RAG indeksinden hariç tutulduğunu listeler. Klinik güvenlik için hayati bir kontrol dosyasıdır.
- `docs/drug_food_scenarios.csv`: İlaç-besin etkileşim senaryolarının uzman inceleme iskeletidir. Şu an `pending_review` durumundadır.
- `tools/skill-audit/`: Projeye yeni eklenen AI skill'lerini ve prompt'larını denetleyen yerel güvenlik aracıdır.
