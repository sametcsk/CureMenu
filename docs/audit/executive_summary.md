Not: LangSmith Görev 59'da kaldırıldı
# CureMenu — Executive Summary & Maturity Assessment

**Proje Adı:** CureMenu (HealMenu)  
**Denetim Tarihi:** 7 Eylül 2026  
**Denetim Kapsamı:** Tüm Repository (Backend, Frontend, RAG, Veritabanı, Güvenlik, Testler, Dokümantasyon, Git Geçmişi)  
**Denetçi Rolü:** Senior Software Architect, Python/FastAPI Uzmanı, Veri Tabanı Mühendisi, AI/LLM Sistemleri Denetçisi, Sağlık Teknolojileri Ürün Danışmanı  

---

## 1. Yönetici Özeti (Executive Overview)

CureMenu, yaklaşık 3 aylık bir geliştirme sürecinde (git geçmişiyle doğrulanan: 22 Haziran–25 Ağustos 2026, 149 git commit'i, ayrıca Eylül 2026 uncommitted çalışma kopyası) tek kurucu tarafından geliştirilmiş, **bireysel sağlık kısıtları (alerjiler, hastalıklar, ilaçlar), aile dinamikleri ve bütçe/market gerçekliklerini birleştiren yapay zeka destekli bir kişiselleştirilmiş beslenme karar destek sistemidir.**

Proje; TÜBİTAK BİGG (BİGGRISE / 2026-2) hızlandırma sürecine kabul edilmiş, Medipol TTO bünyesindeki eğitim ve mentorluk süreçlerinden geçmiş, klinik diyetisyen ve farmakoloji uzmanı (Melih Hoca) geri bildirimleriyle şekillendirilmiştir.

### 1.1 Temel Olgunluk Seviyeleri (Maturity Matrix)

| Boyut | Olgunluk Seviyesi | Mevcut Durum Özeti | Üretime Hazırlık |
|---|---|---|---|
| **Mimari Olgunluk** | ⭐⭐⭐☆☆ (3/5) | Modüler FastAPI router'ları, LangGraph orkestrasyonu ve deterministik kural katmanı mevcut; ancak God Router ve God Repository birikimi var. | Orta (Refactoring Önerilir) |
| **Kod Kalitesi** | ⭐⭐⭐⭐☆ (4/5) | Tip doğrulamaları (Pydantic), merkezi hata yakalama, Türkçe/İngilizce mesaj standartları ve katı import kuralları mevcut. | Yüksek |
| **Veri Tabanı Olgunluğu** | ⭐⭐☆☆☆ (2.5/5) | SQLite WAL modunda çalışıyor; profil verileri tek bir JSON blob'unda saklanıyor; Alembic migration drift'i mevcut. | Düşük (PostgreSQL & Normalizasyon Şart) |
| **AI / RAG Olgunluğu** | ⭐⭐⭐⭐☆ (4/5) | Çok aşamalı LangGraph hattı, deterministik güvenlik freni (`generate_with_safety_repair`), yerel Chroma embedding ve sıfır-PHI telemetri mevcut. | Yüksek |
| **Güvenlik & Gizlilik** | ⭐⭐⭐⭐☆ (4/5) | PBKDF2 (600k iterasyon), JTI tabanlı refresh token rotation, zero-PHI telemetri, fail-closed admin auth ve DOMPurify mevcut. | Yüksek (Staging hardening gerekli) |
| **Test Seviyesi** | ⭐⭐⭐⭐⭐ (5/5) | 675 test toplandı; bu turda tamamı çalıştırılmadı, 40+ Playwright E2E senaryosu, sentetik/adversarial test setleri mevcut. | Çok Yüksek |
| **Klinik Güvenilirlik Sınırı**| ⭐⭐⭐☆☆ (3/5) | Deterministik 6 ilaç kuralı ve 14 gıda kısıtı devrede; genişletilmiş klinik veri tabanı ve resmi onay süreci henüz başlangıç aşamasında. | Karar Destek MVP (Klinik İddia Yok) |

---

## 2. Kanıta Dayalı Durum Tablosu (3 Aylık Geliştirme Doğrulaması)

| Özellik / Çalışma Başlığı | Doğrulama Durumu | Kanıt / Konum | Notlar |
|---|---|---|---|
| **Kişiselleştirilmiş Beslenme Karar Desteği** | **Kodda Doğrulandı** | `src/nodes.py:663`, `src/quality/food_constraints.py:59` | Profil kısıtlarına göre haftalık menü, alternatif ve tarif üretimi aktif. |
| **Kullanıcı Profili, Alerji, Hastalık, İlaç** | **Kodda Doğrulandı** | `src/models.py:52-117`, `src/routers/profile.py` | Ana kullanıcı + aile üyeleri Pydantic ile doğrulanıyor. |
| **AI Destekli Chatbot (CureBot)** | **Kodda Doğrulandı** | `src/routers/chat.py`, `src/curebot_intent.py` | Çoklu hedef seçimi, niyet ayrıştırma ve güvenlik süzgeci devrede. |
| **RAG Tabanlı Bilgi Erişimi** | **Kodda Doğrulandı** | `src/memory.py`, `src/ingest_rag.py`, `chroma_db/` | Yerel SentenceTransformer embedding'leri ile PDF kaynak taraması. |
| **Kaynak İzlenebilirliği & Güvenilir Kaynak Politikası** | **Kodda & Dokümanda Doğrulandı** | `data/rag_source_policy.json`, `data/clinical_evidence_registry.json` | 16 gayriresmi kaynak hariç tutuldu; FDA/EAACI/KDIGO resmi kılavuzları alındı. |
| **Haftalık Menü ve Alışveriş Planları** | **Kodda Doğrulandı** | `src/routers/tools.py:815`, `src/grocery/basket.py` | 7 günlük menü + makro/kalori tahminleri + market sepeti oluşturma. |
| **Akıllı Market / Bütçe Özellikleri** | **Kodda Doğrulandı** | `src/grocery/`, `data/estimated_price_bands.json` | Kategori bazlı tahmini fiyat bantları ile bütçe raporlaması. |
| **Diyetisyen İç Paneli (Beta Admin)** | **Kısmen Uygulanmış (Prototip)** | `src/routers/beta_admin.py`, `frontend/beta-admin.html` | Yönetici metrikleri ve kullanıcı inceleme ekranı var; klinik iş akışı yok. |
| **Diyetisyen B2B Yapısı (Gelecek Planı)** | **Sadece Planlanmış** | `docs/BIGGRISE_EKIP_DANISMAN_PLANI.md`, `docs/BETA_ROADMAP.md` | Çoklu diyetisyen-danışan ilişkisi ve klinik onay iş akışı henüz kodlanmadı. |
| **İlaç-Besin Etkileşimi Altyapısı** | **Kısmen Uygulanmış** | `src/ilac_etkilesim.py`, `src/medical_knowledge/data/high_risk_medications.json` | 6 yüksek riskli kural deterministik çalışıyor; 3 aktif taslak + 1 şablon (`docs/drug_food_scenarios.csv`) onay bekliyor. |
| **SQL Veritabanı & Migration'lar** | **Kodda Doğrulandı** | `src/database.py`, `alembic/versions/` | SQLite WAL modunda aktif. Alembic migration drift tespit edildi (P1). |
| **FastAPI Backend & Modüler Router'lar** | **Kodda Doğrulandı** | `api.py`, `src/routers/*` (9 router) | 30+ endpoint ile tam REST API mimarisi. |
| **Frontend Dashboard & Kullanıcı Ekranları** | **Kodda Doğrulandı** | `frontend/*.html`, `frontend/modules/*.js` | Responsive vanilla JS mimarisi; DOMPurify sanitization. |
| **Maliyet Raporlama & Token Telemetrisi** | **Kodda Doğrulandı** | `src/llm_telemetry.py`, `scripts/cost_report.py` | Model bazlı token/maliyet ölçümü, anonim kullanıcı hash'i. |
| **TÜBİTAK BİGG 1. Aşama Kabulü** | **Dokümanda & Git'te Doğrulandı** | `docs/BIGGRISE_EKIP_DANISMAN_PLANI.md:1`, git `5c37661` | BİGGRISE hızlandırma programı dokümante edilmiş. |
| **Medipol TTO Eğitimleri** | **Dokümanda Doğrulandı** | `docs/BIGGRISE_EKIP_DANISMAN_PLANI.md:78` | Girişimcilik ve ticarileşme eğitim süreçleri kayıtlı. |
| **Melih Hoca & Diyetisyen Geri Bildirimleri** | **Dokümanda Doğrulandı** | `docs/DRUG_FOOD_SCENARIOS.md`, `docs/research/` | İlaç-besin kaynak öncelikleri ve Türk pazarı gereksinimleri işlenmiş. |
| **Kullanıcı, Aile, Premium, B2B Senaryoları** | **Kısmen Uygulanmış** | `src/profile_context.py:15` (Aile), Docs (B2B/Premium) | Bireysel ve Aile profilleri kodda aktif; B2B ve Premium faturalandırma planlandı. |

---

## 3. En Güçlü Yönler (Core Strengths)

1. **Deterministik Güvenlik Katmanı (`src/quality/food_constraints.py` & `src/quality/rule_engine.py`):**  
   Yapay zekanın halüsinasyon riskine karşı 6 katı gıda invariantı ve kural motoru devrededir. LLM asla nihai karar verici değildir; çıktılar kural motoru tarafından filtrelenir ve ihlal varsa en fazla 2 onarım turu (`generate_with_safety_repair`) çalıştırılır, aksi halde `422 PLAN_SAFETY_BLOCKED` ile güvenli kapanır (fail-closed).
2. **Sıfır-PHI Telemetri ve Gizlilik Mimarisi (`src/llm_telemetry.py` & `src/privacy/redaction.py`):**  
   Kullanıcı telefon numaraları ve sağlık verileri telemetri/maliyet tablolarına asla yazılmaz; HMAC-SHA256 ile anonimleştirilmiş hash'ler kullanılır. LangSmith tracing prod/staging ortamlarında kod seviyesinde engellenir.
3. **Kapsamlı Test Ağı ve Regresyon Koruması:**  
   58 test dosyasında 675 test öğesi toplanmıştır (CI kapsamı `--ignore=tests/e2e` ile 645); bu turda tamamı çalıştırılmamıştır. Güvenlik, XSS, hedef izolasyonu ve geri bildirim döngüleri otomatik testlerle korunmaktadır.
4. **Şeffaf ve Sorumlu Konumlandırma:**  
   Sistem hiçbir dokümanda veya kod parçasında "teşhis/tedavi" iddiasında bulunmamakta; doktor ve diyetisyen yerine geçmeyen bir "Kişiselleştirilmiş Karar Destek Sistemi" olarak konumlandırılmaktadır.

---

## 4. En Büyük Riskler ve Zayıf Yönler (Key Risks)

1. **Veritabanı Şeması ve SQLite Bağımlılığı (P1 - Mimari/Veri):**  
   Kullanıcı sağlık profilleri, aile üyeleri, alerjiler ve hastalıklar tek bir JSON string'i olarak `profiles.profil_data` sütununda saklanmaktadır. Bu durum ilişkisel sorgulamayı imkansız kılmakta, eşzamanlı güncellemelerde yarış durumuna (race condition) yol açabilmektedir. Çoklu sunucuya (horizontal scaling) çıkılamamaktadır.
2. **Alembic Migration Drift (P1 - Veri Tabanı):**  
   Son migration `20260715_0002_refresh_token_revocation.py` olup; `analytics_events`, `llm_usage`, `saved_artifacts` ve `media_assets` tabloları sadece `_ensure_db()` içindeki ham SQL ile oluşturulmaktadır. Alembic ile sıfırdan kurulan bir veritabanı eksik kalacaktır.
3. **Monolitik Router ve Dosya Büyüklüğü (P2 - Kod Kalitesi):**  
   `src/routers/chat.py` (1,519 satır), `src/routers/tools.py` (1,374 satır) ve `src/database.py` (1,114 satır) dosyaları çok fazla sorumluluk taşımaktadır (God Object anti-pattern).
4. **İlaç-Besin Veri Tabanı Kapsam Sınırı (P2 - Klinik Ürün):**  
   Şu anda sadece 6 adet yüksek riskli ilaç kuralı aktiftir (`src/medical_knowledge/data/high_risk_medications.json`). Türkiye'deki yaygın reçeteli ilaçlar ve TİTCK eşlemesi henüz tamamlanmamıştır.

---

## 5. Kritik Karar ve Yol Haritası Özeti

- **0–2 Hafta:** Alembic migration drift'ini düzelt, SQLite'tan PostgreSQL'e geçiş şemasını hazırla, God Router'ları servis katmanına ayır.
- **2–6 Hafta:** Melih Hoca'nın önerdiği 5 öncelikli ilaç-besin çiftini TİTCK KÜB/KT ve ATC kodlarıyla canonical modele bağla, LangChain/LangGraph akışlarını optimize et.
- **6–12 Hafta:** Diyetisyen B2B MVP'sini başlat, danışan paylaşım izinleri ve §164.312(b) denetim izini (audit trail) devreye al.
- **3–6 Ay:** Klinik pilot çalışma, TÜBİTAK 2. aşama panel hazırlığı, CE/MDR regülasyon uyum analizi.
