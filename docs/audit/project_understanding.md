# CureMenu — Project Understanding & Context Verification

**Dosya:** `docs/audit/project_understanding.md`  
**Amaç:** Projenin 3 aylık geliştirme sürecinde planlanan ve hayata geçirilen tüm bileşenlerin kod, git ve dokümantasyon bazında doğrulanması.

---

## 1. Proje Kimliği ve Vizyonu

CureMenu (teknik adıyla HealMenu), özel sağlık kısıtları (ilaç kullanımı, gıda alerjileri, kronik metabolik hastalıklar), laboratuvar tahlil sonuçları, aile bireylerinin farklılaşan beslenme ihtiyaçları ve hane bütçesini bir arada değerlendiren bir **Beslenme ve Sağlık Karar Destek Platformudur.**

### 1.1 Temel Teknoloji Yığını (Tech Stack)
- **Backend:** Python 3.10+, FastAPI, Starlette, Uvicorn, Pydantic v2
- **Orkestrasyon & AI:** LangChain, LangGraph (StateGraph), Google Gemini (Gemini 3.1 Flash Lite / 3.5 Flash)
- **Vektör Veritabanı & RAG:** ChromaDB (yerel persistans), SentenceTransformer / HuggingFace yerel embedding'leri, PyMuPDF (PDF ingest)
- **Veritabanı Katmanı:** SQLite 3 (WAL modu), Alembic (migration yönetimi), ham SQL optimizasyonları
- **Frontend:** Vanilla JavaScript (ES6+ modülleri), TailwindCSS, Marked.js, DOMPurify (XSS koruması), HTML5 QR / Kamera API
- **Test & Güvenlik:** Pytest, Playwright E2E, Typer/Rich (skill-audit), slowapi (rate limit), PBKDF2-HMAC-SHA256

---

## 2. 3 Aylık Geliştirme Sürecinin Detaylı Doğrulaması

### 2.1 Doğrulama Matrisi

```
[TAMAMLANDI / KODDA DOĞRULANDI]
  ├── Kullanıcı Kayıt / Giriş & JWT / Refresh Token Rotasyonu
  ├── Sağlık Profili & Aile Üyesi Yönetimi (Boy, Kilo, Hastalık, Alerji, İlaç)
  ├── Deterministik Gıda Kısıt Çözümleme (6 İnvaryant)
  ├── Çok Aşamalı CureBot Chatbot (LangGraph + Intent Routing)
  ├── 7 Günlük Kişiselleştirilmiş Haftalık Menü & Kalori/Makro Tahmini
  ├── Bounded Generative Safety Repair (≤2 Onarım Turu & Fail-Closed)
  ├── Tahlil PDF Yükleme & Biomarker Zaman Serisi Grafiği
  ├── Menü / Buzdolabı Fotoğrafı ve URL Analizi
  ├── Akıllı Market Sepeti & Bütçe Tahmin Raporu
  ├── Sıfır-PHI Telemetri ve Token/Maliyet Takip Motoru
  └── Kapsamlı Test Altyapısı (675 test toplandı; bu turda tamamı çalıştırılmadı + E2E)

[KISMEN UYGULANMIŞ / PROTOTİP SEVİYESİNDE]
  ├── İlaç-Besin Etkileşimi Motoru (6 Temel Kural devrede; TİTCK eşleme henüz yok)
  ├── Diyetisyen / Yönetici İç Paneli (Beta Admin paneli var, klinik iş akışı yok)
  ├── Resmi RAG Kılavuz Entegrasyonu (FDA/EAACI/KDIGO var; Türkçe KÜB/KT eksik)
  └── Kullanıcı Geri Bildirim ve Hafıza Sistemi (Basit negatif geri bildirim kaydı var)

[SADECE PLANLANMIŞ / DOKÜMANTASYONDA DOĞRULANDI]
  ├── Diyetisyen B2B Çok Kiracılı (Multi-Tenant) Yönetim Modeli
  ├── TİTCK Açık Veri / KÜB/KT Otomatik İndirme ve Parsing Pipeline'ı
  ├── Kurumsal Klinik Veritabanı Entegrasyonu (Lexicomp / DrugBank)
  ├── Premium Abonelik ve Ödeme Entegrasyonu
  └── Klinik Pilot Çalışma ve Etik Kurul Onay Süreci
```

---

## 3. Alan Uzmanı (Melih Hoca) Geri Bildirimlerinin İncelenmesi

Melih Hoca'nın ilaç-besin etkileşimlerine dair sunduğu rehberlik projenin teknik mimarisinde şu gereksinimleri doğurmuştur:

1. **Yapılandırılmış Veri Modeli:**  
   Metin tabanlı arama yerine; `drug_id`, `brand_name`, `active_ingredient`, `atc_code`, `food_or_nutrient`, `interaction_type`, `risk_level`, `clinical_significance`, `source_document` alanlarını içeren canonical bir şema zorunludur.
2. **Klinik Kaynak Hiyerarşisi:**  
   - *Seviye 1 (Resmi/Yasal):* TİTCK KÜB/KT, FDA, EMA (Öncelikli bağlayıcı kaynaklar).
   - *Seviye 2 (Klinik Doğrulanmış):* Lexicomp, Micromedex, DrugBank.
   - *Seviye 3 (Açık Akademik/Çapraz Kontrol):* DDInter 2.0, FooDrugs, DDID.
   - *Seviye 4 (Yapay Zeka / Metin Madenciliği):* Asla doğrudan kural yapılamaz; sadece uzman inceleme kuyruğuna veri sağlar.
3. **Öncelikli Türkiye Senaryoları:**  
   - Warfarin + K Vitamini (Tutarlılık gereksinimi)
   - Statinler + Greyfurt (CYP3A4 inhibisyonu)
   - Levotiroksin + Kahve/Süt/Kalsiyum/Demir (Emilim zamanlaması)
   - Metformin + Alkol / Oruç (Laktik asidoz & hipoglisemi riski)
   - Demir Preparatları + Çay/Kahve (Tannin/polifenol şelasyonu)
   - Ramazan'da ilaç-öğün zamanlaması ve Türk bitkisel çayları.

---

## 4. Akademik ve Girişimcilik Geçmişi (TÜBİTAK BİGG & Medipol)

- **TÜBİTAK BİGG (BİGGRISE 2026-2):** Proje hızlandırma sürecine dahil edilmiş, iş planı (AGY-112), pazar analizi ve ekip geliştirme hedefleri belirlenmiştir (`docs/BIGGRISE_EKIP_DANISMAN_PLANI.md`).
- **Medipol TTO Mentorluğu:** Klinik diyetetik sınırları, tıbbi cihaz / karar destek ayrımı ve KVKK uyum başlıklarında eğitim süreçleri tamamlanmıştır.
- **Konumlandırma İlkesi:** CureMenu hiçbir zaman tanı/tedavi iddiasında bulunmayacak; sağlık profesyonellerine ve kullanıcılara rehberlik eden güvenli bir karar destek asistanı olarak ticarileşecektir.
