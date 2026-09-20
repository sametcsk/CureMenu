# CureMenu — Chatbot & RAG Architecture Audit

**Dosya:** `docs/audit/chatbot_rag_audit.md`  
**Kapsam:** CureBot niyet ayrıştırması, prompt mühendisliği, RAG erişimi, kaynak doğrulama, halüsinasyon kontrolleri, token maliyetleri ve gecikme (latency) analizi.

---

## 1. Uçtan Uca Chatbot & RAG Akışı

CureMenu CureBot mimarisi 12 adımlı bir karar ve üretim hattı üzerinden çalışır:

```
[1. Kullanıcı Mesajı] ──> [2. Intent / Niyet Tespiti (Semantic + Fast Intent)]
                                  │
                                  ▼
[4. Güvenlik Süzgeci] <── [3. Aktif Hedef Profil Snapshot Çözümleme (Kendim/Aile)]
        │
        ├──> (Alerjen / Kesin İhlal?) ──> [HIZLI GÜVENLİ RED (Fast Refusal / 0 LLM)]
        │
        ▼
[5. RAG Retrieval (ChromaDB)] ──> [6. Resmi Kaynak Filtresi (rag_source_policy.json)]
        │
        ▼
[7. Prompt İnşası & Context Enjeksiyonu] ──> [8. LLM Çağrısı (Gemini 3.1 Flash Lite)]
                                                      │
                                                      ▼
[10. Deterministik Kural Kontrolü] <── [9. Yapılandırılmış Çıktı / Yanıt Parse]
        │
        ├──> (Kural İhlali Var mı?) ──> [Safety Repair (≤2 Döngü)]
        │
        ▼
[11. Alıntı & Kaynak Doğrulama (CitationValidator)] ──> [12. Yanıt Biçimlendirme & Event Sourcing]
```

---

## 2. Detaylı RAG ve Bilgi Tabanı Denetimi

### 2.1 Vektör Veritabanı ve Embedding Mimarisi
- **Motor:** ChromaDB (`./chroma_db` dizini).
- **Embedding:** `SentenceTransformer` / `HuggingFaceEmbeddings` ile tamamen yerel (on-premise / in-process) üretilmektedir (`src/memory.py:9, 64-81`). Hiçbir kullanıcı sağlık metni embedding için harici API'ye gönderilmez.
- **Koleksiyonlar:**
  - `klinik_kutuphane_v2`: Genel beslenme ve diyetetik kılavuzları.
  - `clinical_official_evidence_v1`: Resmi kılavuzlar (FDA, EAACI, KDIGO).

### 2.2 Kaynak Güvenilirlik Politikası (`data/rag_source_policy.json`)
- Sistemde 16 adet akademik/gayriresmi PDF bilinçli olarak hariç tutulmuştur (`excluded_sources`).
- Yalnızca resmi kurumlarca (FDA, EAACI, KDIGO, TİTCK) onaylanmış veya peer-reviewed klinik kılavuzlar RAG indeksine dahil edilmektedir.

### 2.3 Alıntı ve Doğruluk Denetleyicisi (`src/quality/citation_validator.py`)
- LLM tarafından üretilen yanıtın içindeki alıntılar, RAG tarafından getirilen kaynak metinle anlamsal örtüşme açısından doğrulanır.
- Eğer LLM kaynaksız kesin tıbbi iddiada bulunursa, `CitationValidator` bunu tespit ederek güven skorunu (`confidence_score`) düşürür ve yanıtın dilini yumuşatır (`soften_unsourced_clinical_limits`).

---

## 3. Bulgular ve İyileştirme Alanları

| Alan | Mevcut Durum | Risk / Sorun | Öneri / Düzeltme | Öncelik |
|---|---|---|---|---|
| **Çoklu LLM Çağrısı (Latency/Cost)** | Bir chat turn'ünde niyet tespiti, RAG, prompt yanıtı ve bazen repair için 2-3 LLM çağrısı yapılabiliyor. | Yanıt süresi 3-5 saniyeye çıkabilir; token maliyeti artar. | Niyet tespiti ve güvenlik kontrollerini küçük deterministik modeller / regex ile birleştir (Fast Path). | **P2** |
| **Geçmiş Mesaj Sınırlandırması** | Son 6 mesaj (`src/nodes.py:81`) ham metin olarak gönderiliyor. | Sohbet uzadıkça token tüketimi artar; konu sapması (topic drift) yaşanabilir. | Sliding-window özetleme (ConversationSummaryBufferMemory) kullan. | **P3** |
| **Türkçe TİTCK İlaç Bilgisi Eksikliği** | RAG koleksiyonunda şu anda FDA ağırlıklı yabancı PDF'ler var. | Türk kullanıcılarının kullandığı yerli marka isimleri ve KÜB/KT uyarıları RAG'den gelmeyebilir. | TİTCK KÜB/KT PDF'lerini `ingest_pdfs.py` ile RAG koleksiyonuna dahil et. | **P1** |
| **Evaluation Seti Eksikliği** | `data/eval/golden_dataset_v1.json` mevcut ancak CI/CD'ye bağlı sürekli RAGAS/DeepEval değerlendirmesi yok. | Prompt veya model değişikliklerinde halüsinasyon regresyonu otomatik ölçülemez. | `testing-llm` skill'i ile DeepEval benchmark testlerini CI hattına bağla. | **P2** |
