# CureMenu — Canonical Drug-Food Interaction Database Blueprint

**Dosya:** `docs/audit/drug_database_blueprint.md`  
**Referans:** Melih Hoca Geri Bildirimi, TİTCK Standartları, WHO ICD-11, RxNorm & Lexicomp İncelemesi.

---

## 1. Veri Modeli Mimarisi (Canonical Entity Schema)

İlaç-besin etkileşimlerinin serbest metin veya tekil JSON kuralları yerine ilişkisel ve versiyonlu bir veri tabanı modelinde yönetilmesi gerekmektedir.

```
[CANONICAL İLAÇ-BESİN VERİ MODELİ]

  ┌─────────────────────────┐       ┌─────────────────────────────┐
  │     drugs (Canonical)   │       │   active_ingredients        │
  ├─────────────────────────┤       ├─────────────────────────────┤
  │ id (UUID / PK)          │◄─────►│ id (UUID / PK)              │
  │ generic_name            │       │ name                        │
  │ atc_code (INDEX)        │       │ inn_name (Uluslararası)     │
  │ rxnorm_cui              │       │ cas_number                  │
  │ description             │       │ mechanism_of_action         │
  └───────────┬─────────────┘       └──────────────┬──────────────┘
              │ 1:N                                │ 1:N
              ▼                                    ▼
  ┌─────────────────────────┐       ┌─────────────────────────────┐
  │   turkish_drug_brands   │       │   drug_food_interactions    │
  ├─────────────────────────┤       ├─────────────────────────────┤
  │ id (UUID / PK)          │       │ id (UUID / PK)              │
  │ drug_id (FK)            │       │ active_ingredient_id (FK)   │
  │ brand_name (INDEX)      │       │ food_or_nutrient_id (FK)    │
  │ titck_barkod (Unique)   │       │ interaction_type            │
  │ dosage_form (tablet/vb) │       │ risk_level (HIGH/MED/LOW)   │
  │ strength (mg/mcg)       │       │ clinical_significance       │
  │ kub_document_url        │       │ recommendation              │
  │ kt_document_url         │       │ timing_rule (saat/öğün)     │
  │ titck_last_sync_date    │       │ evidence_level (A/B/C/D)    │
  └─────────────────────────┘       │ expert_review_status        │
                                    │ reviewer_id (FK)            │
                                    │ last_reviewed_at            │
                                    │ version_id (INDEX)          │
                                    └──────────────┬──────────────┘
                                                   │ 1:N
                                                   ▼
                                    ┌─────────────────────────────┐
                                    │     interaction_sources     │
                                    ├─────────────────────────────┤
                                    │ id (UUID / PK)              │
                                    │ interaction_id (FK)         │
                                    │ source_name (TİTCK/FDA/vb)  │
                                    │ document_title              │
                                    │ document_version            │
                                    │ citation_text               │
                                    │ source_url                  │
                                    │ published_date              │
                                    └─────────────────────────────┘
```

---

## 2. Kaynak Stratejisi ve Doğrulama Katmanları

| Kaynak Seviyesi | Kaynak Adı | Rolü ve Kullanım Amacı | Lisans / Maliyet Durumu | Entegrasyon Yöntemi |
|---|---|---|---|---|
| **Tier 1 (Resmi / Yasal)** | **TİTCK (KÜB / KT)** | Türkiye'deki ticari marka, etken madde ve resmi kullanım kılavuzları. | Kamu Açık Verisi / Ücretsiz | Düzenli Excel/PDF scraping & normalizasyon |
| **Tier 1 (Resmi / Yasal)** | **FDA / EMA Labels** | Küresel prospektüs ve regülasyon uyarıları. | Açık Kamu Verisi | OpenFDA API / DailyMed |
| **Tier 2 (Klinik Doğrulanmış)**| **Lexicomp / Micromedex** | Altın standart klinik etkileşim mekanizmaları ve dozaj/zamanlama. | Kurumsal Lisanslı (Pahalı) | B2B büyüme aşamasında API entegrasyonu |
| **Tier 2 (API-First)** | **DrugBank API** | Yapılandırılmış etken madde ve biyokimyasal etkileşim grafiği. | Ticari Lisanslı / API | B2B pilot aşamasında lisans görüşmesi |
| **Tier 3 (Açık Akademik)** | **DDInter 2.0 / FooDrugs / DDID** | MVP aşamasında çapraz kontrol ve kural zenginleştirme. | Akademik / Ücretsiz | Veri seti entegrasyonu (İnsan uzman onayı şart) |
| **Tier 4 (Metin Madenciliği)** | **NLP / PubMed / BioPortal** | Yeni aday etkileşimlerin tespiti. | Açık / API | **Asla otomatik kullanıcıya sunulmaz; uzman kuyruğuna aktarılır.** |

---

## 3. Kaynak Çelişkisi ve Uyuşmazlık Çözüm Protokolü (Conflict Resolution)

Farklı kaynaklar arasında risk düzeyi veya tüketim önerisi çeliştiğinde sistem şu hiyerarşik algoritmayı işletir:

1. **Yerel Öncelik (Jurisdiction Priority):** Türkiye'de satılan ruhsatlı bir ürün için **TİTCK KÜB/KT** resmi talimatı bağlayıcıdır.
2. **Konservatif / Güvenli Tarafta Kalma İlkesi (Fail-Safe Principle):** Bir kaynak "Kesin Kaçın (Avoid)", diğeri "Dikkatli Tüket (Caution)" diyorsa, sistem güvenlik amacıyla **"Avoid / Kesin Kaçın"** seviyesini uygular.
3. **Zorunlu Uzman Yönlendirmesi:** Çelişkili veya belirsiz kayıtlarda CureBot kesin tıbbi dilden kaçınır:  
   *"Bu etkileşim için kaynaklar arasında farklı kılavuz bilgileri bulunmaktadır. İlacınızın dozu ve tahlil değerlerinize göre en doğru planlama için lütfen doktorunuza veya eczacınıza danışın."*
4. **Değişiklik İzi (Audit Log):** Her kural güncellemesi `version_id`, inceleyen uzman ve kaynak belgesi ile kaydedilir.

---

## 4. İlk İlaç-Besin MVP Kapsamı (Öncelikli 11 Senaryo)

### 4.1 Yüksek Öncelik (Yüksek Prevalans & Ciddi Klinik Risk)
1. **Varfarin (Coumadin) ↔ K Vitamini (Ispanak, Brokoli, Karalahana, Maydanoz):**  
   *Mekanizma:* K vitamini pıhtılaşma faktörlerinin sentezini artırarak varfarinin antikoagülan etkisini azaltır (INR düşüşü).  
   *Mesaj:* "K vitamini içeren besinleri tamamen kesmek yerine tüketim miktarını haftalık olarak tutarlı tutmanız gerekir."
2. **Statinler (Atorvastatin, Simvastatin) ↔ Greyfurt / Greyfurt Suyu:**  
   *Mekanizma:* Furanokumarinler bağırsak CYP3A4 enzimini inhibe eder; ilaç kan düzeyini ve rabdomiyoliz (kas yıkımı) riskini katlar.
3. **Levotiroksin (Euthyrox, Tefor) ↔ Kahve, Süt, Kalsiyum, Demir:**  
   *Mekanizma:* Şelasyon ve emilim yüzeyini bloke etme. İlaç aç karnına alınmalı, süt/kahve/takviyelerle arasında en az 30-60 dakika bırakılmalıdır.
4. **Metformin (Glifor, Glucophage) ↔ Alkol & Uzun Süreli Açlık (Oruç):**  
   *Mekanizma:* Alkol laktat klirensini bozar, laktik asidoz ve hipoglisemi riskini artırır.
5. **Demir Preparatları (Ferro Sanol vb.) ↔ Siyah Çay, Kahve, Süt Ürünleri:**  
   *Mekanizma:* Çaydaki tanenler ve sütteki kalsiyum demir emilimini %50-70 oranında düşürür.

### 4.2 Orta Öncelik (Yaygın Kullanım)
6. **Florokinolon / Tetrasiklin Antibiyotikler (Cipro vb.) ↔ Süt Ürünleri:**  
   *Mekanizma:* Çift değerlikli katyonlar (kalsiyum) ilacı bağlar; emilim düşer.
7. **Bifosfonatlar (Alendronat vb.) ↔ Tüm Besinler & İçecekler:**  
   *Mekanizma:* Çok düşük biyoyararlanım; sabah ilk iş bir bardak su ile alınmalı, 30 dakika hiçbir şey yenmemelidir.
8. **ACE İnhibitörleri / ARB (Lisinopril, Losartan) ↔ Potasyum Tuz İkameleri & Meyan Kökü:**  
   *Mekanizma:* Hiperkalemi riski ve meyan kökünün psödoaldosteronizm etkisiyle tansiyon yükselmesi.

### 4.3 Türkiye'ye Özgü Senaryolar
9. **Ramazan Orucu & İlaç/Öğün Zamanlaması:** İlaç dozlarının sahur-iftar arasına sıkışması ve sıvı kaybı yönetimi.
10. **Geleneksel Bitkisel Çaylar (Adaçayı, Sarı Kantaron, Yeşil Çay) ↔ Kronik İlaçlar:** CYP enzim indüksiyonu ve sedatif etkileşimler.
11. **Helicobacter Pylori Tedavisi (Üçlü/Dörtlü Terapi) ↔ Besin Toleransı:** Mide koruyucu, antibiyotik ve probiyotik zamanlaması.
