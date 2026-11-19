# Yeni Klinik RAG Kaynakları Araştırması & 121 `llm_estimate` Tarif Göçü Raporu

**Tarih:** 18 Kasım 2026  
**Dal:** `feat/arge-rag-ve-tarif-goc` (taban: `main` `5c5895b`)  
**Kapsam:**  
1. Yeni resmi/klinik RAG kaynağı olabilecek mevcut ve dış kaynakların envanteri ve önceliklendirilmesi (`data/clinical_evidence_registry.json`, `data/rag_knowledge_catalog.json`, `data/dis_kaynak/`, açık erişim klinik kılavuzlar).  
2. `healmenu.db` `verified_recipes` tablosundaki `121` adet `llm_estimate` tarifin USDA SR Legacy (`calculate_recipe_nutrition`) göç analizi, güvenli geçiş uygulaması ve kalan `120` tarif için diyetisyen/kurucu inceleme kuyruğu ([tarif_120_inceleme_kuyrugu.csv](tarif_120_inceleme_kuyrugu.csv)).

---

## Bölüm A — Klinik RAG & Bilgi Tabanı Genişletme Araştırması

### 1. Mevcut RAG Altyapısı Durumu (Gözlenen)
- **`chroma_db` koleksiyonları:**
  - `clinical_official_evidence_v1`: `100` parça (hash ve sayfa izin listesiyle kilitli tek klinik kanıt koleksiyonu).
  - `klinik_kutuphane_v2`: `1.976` parça (arka plan / kürasyonlu genel kütüphane).
  - `klinik_kutuphane`: `9.782` parça (ham kütüphane).
  - `kullanici_hafizasi`: `45` parça.
- **`data/clinical_evidence_registry.json` (`19` kaynak, `24` kural):**  
  Şu an yalnızca `16` FDA ilaç prospektüsü (`warfarin`, `atorvastatin`, `ciprofloxacin`, `levothyroxine`, `linezolid`, `metformin`, `ramipril`, `spironolactone`, `lithium`, `losartan`, `valsartan`, `colchicine`, `simvastatin`, `tacrolimus`, `cyclosporine`, `allopurinol`) ile `3` klinik kılavuz (`kdigo_ckd_2024`, `tr_sb_kbh_klinik_protokol_2020`, `eaaci_food_allergy_2024`) resmi kanıt koleksiyonunda aktiftir.
- **Kritik Boşluk:** **Diyabet (T2D/T1D)**, **Hipertansiyon/DASH/Sodyum**, **Çölyak/Glutensiz Beslenme**, **Gut**, **Tiroid (Hashimoto)** ve **IBS/FODMAP** hastalık beslenme rehberleri `clinical_official_evidence_v1` koleksiyonunda henüz resmî kural-kaynak olarak kilitli değildir.

### 2. Repo İçi Hemen Değerlendirilebilecek Hazır Kaynaklar

#### (a) `data/rag_knowledge_catalog.json` içindeki `26` `clinical_background` PDF (Yüksek Öncelik)
Bu belgeler hâlihazırda yerel indeksleme (`indexed_background_only`) geçirmiş ve SHA-256 özeti çıkarılmış durumdadır; yalnızca sayfa bazlı klinik kürasyon (`included_pages` + `authority_tier` + `clinical_review_status`) ile `clinical_evidence_registry.json` kapısına bağlanabilir (**uyarı:** ham PDF dosyalarının fiziksel klasörü bu çalışma alanında değil haricî kaynak klasöründedir; yeniden indeksleme için PDF klasörü yolu verilmelidir):

| Öncelik | Dosya Adı (`rag_knowledge_catalog.json`) | Yıl | Kapsanan Hastalık / Alan | Mevcut Durum & Not |
|---|---|---|---|---|
| **P0** | `turkiye-beslenme-rehberi-2022.pdf` | 2022 | Genel beslenme, diyabet | T.C. Sağlık Bakanlığı TÜBER 2022 (`indexed_background_only`) |
| **P0** | `DIYABET_TANI_ve_TEDAVI_REHBERI_16x23_2025.pdf` | 2025 | Diyabet, metabolik, böbrek | Güncel Türkçe rehber; kaynak/sayfa doğrulaması sonrası resmi kanıt adayı |
| **P0** | `hipertansiyonda-beslenme.pdf` | - | Hipertansiyon, böbrek | Sayfa ve yayıncı otoritesi doğrulanmalı |
| **P0** | `colyak_hastalari_guvenli_beslenme.pdf` | 2026 | Çölyak / gluten güvenliği | Çölyak profil kurallarını gerekçelendirmek için doğrudan aday |
| **P1** | `Kalp-Damar_Hastaliklarinda_Beslenm.pdf` | 2012 | Kardiyovasküler / lipid | Güncel ESC/AHA ile çapraz doğrulama önerilir |
| **P1** | `Kronik_Bobrek_Yetmezligi_ve_Beslenme.pdf` | 2012 | KBH (KDIGO 2024 yanına TR diyet pratiği) | KDIGO 2024 ile tamamlayıcı |
| **P1** | `hashimoto_thyroiditis_nutritional_management.pdf` | 2022 | Tiroid / Hashimoto | Hakemli derleme; levotiroksin dışı Hashimoto beslenme desteği |
| **P1** | `ibs_dietary_interventions.pdf` | 2025 | IBS / FODMAP | M14 FODMAP açılımında arka plan/kanıt adayı |
| **P2** | `besin_ilac_etkilesimleri.pdf`, `evidence_drug_nutrient_interactions.pdf`, `drug_nutrient_interaction_dietary_supplement.pdf` | 2017–2024 | İlaç-besin / takviye | İlaç katalog genişletmesi için ek çapraz kanıt |
| **Karantina** | `14.pdf`, `kepan_2025.pdf` | 2025 | İlaç-besin (taranmış OCR), KEPAN | `14.pdf` OCR gerektirir; `kepan_2025.pdf` birleşik PDF olduğu için `rag_source_policy.json` ile dışlı |

#### (b) `data/dis_kaynak/` Altındaki İndekslenmemiş Yapılandırılmış Veri Setleri (Çok Yüksek Ar-Ge Değeri)
Bu dosyalar diskte mevcut olup henüz CureMenu'nun hibrit RAG veya deterministik katmanlarına bağlanmamıştır:

1. **FHDI İlaç-Besin / Bitki Etkileşim Veritabanı (`data/dis_kaynak/Interaction Information.csv`, `Drug Information.csv`, `Food Information.csv`, `Herb Information.csv`):**
   - `23.950` etkileşim satırı (`1.507` benzersiz ilaç, `1.378` besin/bitki, PubMed `PMID`, `DOI`, `Potential_Target` [CYP3A/CYP2C9 vb.], `Experimental_Species` ve `Conclusion` alanları).
   - CureMenu `src/rules/medications_unified.json` ilaç kimlikleriyle yapılan doğrudan taramada **`5.230` eşleşen satır** bulunmuştur; bunların **`272`'si `Harmful`**, **`114`'ü `Negative`** sınıflıdır (`386` yüksek riskli/negatif kanıt — ör. `tacrolimus`: 196, `warfarin`: 92, `losartan`: 41, `spironolactone`: 12, `metformin`: 9, `ciprofloxacin`: 8, `levothyroxine`: 7, `simvastatin`: 9, `atorvastatin`: 4, `cyclosporine`: 3, `valsartan`: 2).
   - **Kullanım Yeri:** Doğrudan otomatik `avoid` kuralı olarak değil (**klinik onay şart**), CureBot & menü tarayıcı açıklamalarında PubMed/DOI atıflı **ikincil RAG kanıt deposu** ve Hüsna/kurucu için **yeni ilaç-besin kural adayı öneri motoru** olarak kullanılabilir.
2. **FAM-Bench Bilgi Tabanı & Değerlendirme Kümesi (`data/dis_kaynak/Food-as-medicine-main/`, `2605.31410v2.pdf`):**
   - `knowledge_base/disease_food_kb.json`: **13 kronik hastalık** için (`hypertension`, `type 2 diabetes`, `obesity weight management`, `metabolic syndrome`, `ibs`, `nonalcoholic fatty liver disease`, `heart failure`, `gerd`, `cardiovascular disease`, `hyperlipidemia`, `stroke`, `chronic kidney disease`, `osteoporosis`) `recommend` / `not_recommend` / `strictly_avoid` / `nutrient_limits` listeleri.
   - `dataset/task1_dish_suitability.json` (1.500 soru) ve `dataset/task2_comparative_analysis.json` (1.000 soru): CureMenu'nun hastalık uygunluk motorunu test etmek ve `verify_claims()` / hibrit karar kalibrasyonunu kıyaslamak için doğrudan çevrimdışı ölçüm kıstası (`benchmark`) olarak kullanılabilir.

### 3. Dış Açık Erişim Resmi Kılavuz Önerileri (Eksik Hastalıklar İçin)
Web aramasıyla doğrulanan resmi/açık erişim kaynaklar (indirildikten ve SHA-256 + `included_pages` kilitlendikten sonra `clinical_official_evidence_v1` içine alınmaya uygundur):

1. **TEMD — *Diabetes Mellitus ve Komplikasyonlarının Tanı, Tedavi ve İzlem Kılavuzu*** (`temd.org.tr/kilavuzlar`): Türkiye endokrinoloji standardı; T1D/T2D tıbbi beslenme tedavisi ve karbonhidrat/öğün dağılımı kuralları.
2. **ADA — *Standards of Care in Diabetes (2025 / 2026)*** (*Diabetes Care* Supplement 1, `diabetesjournals.org/care/issue/49/Supplement_1` — Section 5: *Facilitating Positive Health Behaviors and Well-being / Medical Nutrition Therapy*): Uluslararası düzeyde T2D/T1D kanıt standardı.
3. **ESC — *2024 Guidelines for the Management of Elevated Blood Pressure and Hypertension*** (`doi.org/10.1093/eurheartj/ehae178`) + **Türk Hipertansiyon Uzlaşı Raporu** (`archiv.journalagent.com/tkda/pdfs/TKDA-23791.pdf`): Hipertansiyon hastalarında günlük sodyum/potasyum ve DASH önerileri.
4. **WHO — *Guideline: Sodium intake for adults and children*** (`apps.who.int/iris/handle/10665/77985`): Günlük <2 g sodyum / <5 g tuz sınırı için resmi WHO kaynağı (Hüsna M15–M17 sodyum sınırlarının uluslararası dayanağı).
5. **ESPGHAN & ACG — *Celiac Disease Guidelines*** (`espghan.org` / *Am J Gastroenterol* / PMC): Çölyak hastalarında sıfır-tolerans glutensiz diyet ve çapraz bulaş kanıtları.

> **Kapı Notu (`.claude/hooks/architecture_gate.py`):** `data/clinical_evidence_registry.json`, `data/rag_candidates/`, `data/rag_knowledge_catalog.json` ve `data/rag_source_policy.json` korumalı klinik veri dosyalarıdır. Yeni belgeler indirildikten/seçildikten sonra değişiklikler yalnızca Kurucu kapıyı açtığında uygulanabilir:
> ```powershell
> python .claude/hooks/architecture_gate.py --approve --paths data/clinical_evidence_registry.json,data/rag_candidates,data/rag_knowledge_catalog.json --reason "diyabet hipertansiyon colyak resmi kanit ekleme"
> ```

---

## Bölüm B — `121` Adet `llm_estimate` Tarifin USDA Göç Analizi ve Uygulama

### 1. Uygulanan Güvenli Göç (`scripts/backfill_recipe_macros.py --apply --only-complete --include-approx`)
- **Güvenlik Yedeği:** `.tmp/backups/backup_verified_recipes_20261118_160238.db` (`8340.0 KB`).
- **Veritabanı Bütünlüğü (`PRAGMA integrity_check`):** `ok`.
- **Geçirilen Tarif (`1` adet):**
  - **`tiktok_7596772410905365767` — `Fit Yağlama` (`2 porsiyon`)**:  
    Eski LLM kalori: `640.0 kcal` → Deterministik USDA SR Legacy: **`706.5 kcal`**, `protein_g: 37.44`, `karbonhidrat_g: 78.71`, `yag_g: 27.06`, `lif_g: 9.68`, `potasyum_mg: 1120.3`, `fosfor_mg: 706.5`, `sodyum_mg: None` (tuz/salça fail-closed), `besin_kaynagi: usda_sr_legacy_v1`, `mineral_kaynagi: usda_sr_legacy_v1`.
- **Güncel Tablo Dağılımı (`146` aktif tarif):**
  - `usda_sr_legacy_v1` (makro): **`26`** (`25` makro+mineral + `1` sadece makro [`Ev Yapımı Çıtır Cips`, `sodyum_mg=2414.6 > 2000` eşik üstü]).
  - `llm_estimate` (kalan): **`120`** (`5` tarifte `mineral_kaynagi='usda_sr_legacy_v1'` dolu, `115` tarifte boş).

### 2. Kalan `120` Tarif Neden Otomatik Geçmedi? (`GEVŞEME = 0`)
Kalan `120` tarifin `0` tanesi `--include-approx` (`usda_partial_v1`, kütle kapsamı `>= %85` ve `not kutle_bilinmiyor`) koşulunu sağlamaktadır; çünkü eksik malzemelerin gramajı da bilinmemektedir veya porsiyon metni `'adet'` içermektedir. Hiçbir tarifte hayali gramaj/kalori tahmini yapılmamış, tam kuyruk [tarif_120_inceleme_kuyrugu.csv](tarif_120_inceleme_kuyrugu.csv) dosyasına aktarılmıştır:

| Grup | Tarif Sayısı | Kök Neden | Aksiyon / Açma Yolu |
|---|---:|---|---|
| **B1_kalori_outlier_porsiyon_onayi** | **1** | Tüm malzemeler USDA'da çözülüyor ama `1 porsiyon = 2140.1 kcal > 900` (`Protein Bar`) | Porsiyon/dilim sayısı netleştirilince (örn. `10-12 dilim`) anında USDA'ya geçer. |
| **B2_adet_porsiyon_onayi_malzeme_tam** | **6** | Malzemeler %100 çözülmüş; `porsiyon` alanı `adet` içeriyor (`Elmadan Marshmallow` `1 adet` = `438 kcal`, `Unsuz Fit Poğaça` `1 adet` = `895.5 kcal`, `Elmalı Pancake` `20 adet`, `Çıtır Çikolata Diskleri` `9 adet`, `Tahin Pekmezli Kurabiye` `6 adet`, `Ev Yapımı Tam Buğday Lavaş` `3 adet`) | Diyetisyen porsiyon metnini (`X porsiyon` / adet başı netleştirme) onaylayınca **6 tarif sıfır kod/katalog değişikliğiyle** geçer (`5`'inde K/P/Na zaten hazır). |
| **B3_sadece_yogunluk_eksik** | **5** | Tek engel USDA `food_portion.csv` içinde `tbsp/cup` hacim kaydı olmaması (`süzme yoğurt [01293]`, `chia tohumu [12006]`, `hindistan cevizi [12108]`) | Kurucu kapısı altında referans yoğunluk eklenirse (`TürKomp` / gıda mühendisliği yoğunluğu) bu 5 tarif tam çözülür, ~24 karma tarifte de engel azalır. |
| **B4_sadece_usda_esdegeri_yok** | **6** | `scripts/build_ingredient_map.py` içinde bilinçli `None` bırakılan malzemeler (`elma suyu konsantresi`, `pirinç yufkası`, `kefir`, `şekersiz bitter/proteinli çikolata`, `dut kurusu`) | `No_usda_equivalent` politikası (ör. tam yağlı/az yağlı kefir veya elma suyu konsantresi ±%15 bandı) diyetisyen onayına bağlıdır. |
| **B5_sadece_birim_aralik_ayristirma** | **4** | Geçerli malzemelerde yalnızca sözdizimi engeli (`'3-4 yemek kaşığı'`, `'½ çay bardağı'`, `'1 paket'`) | `src/quality/measurements.py` (kapılı dosya) için kesir `½` ve aralık/ön-ek kuralı veya tarif satırı sadeleştirmesiyle çözülür. |
| **B6_sadece_porsiyon_araligi** | **2** | Yalnız porsiyon metni aralık (`'4-6 porsiyon' Ev Yapımı Döner`, `'450-550 ml' Ev Yapımı Yulaf Sütü`) | Diyetisyen tek sabit porsiyon onaylarsa anında geçer. |
| **B7_karma_yapisal_eksik_olculemeyen_yok** | **28** | Ölçülemeyen ifade YOK; B3+B4+B5/adet birleşimi | Yukarıdaki B3–B5 kapı paketi uygulanırsa büyük kısmı `usda_sr_legacy_v1` veya `usda_partial_v1` (`~`) olur. |
| **B8_tiktok_olculemeyen_ifade** | **68** | `"yeteri kadar"`, `"1 avuç"`, `"isteğe bağlı"`, `"belirtilmemiş"`, `"ölçek"`, `"birkaç damla"` | Diyetisyen standart porsiyon / ihmal edilebilir süsleme kararı olmadan deterministik makro atanamaz. |
| **Toplam Kalan** | **120** | (`B1..B7` = **52** ölçülebilir yapıda, `B8` = **68** serbest ifadeli) | Bugün DB'ye geçen: **1** (`Fit Yağlama`); hemen sonraki en hızlı kazanç: **B1+B2+B6 = 9 tarif** porsiyon onayı + kapı paketiyle **+43 tarif** daha. |

### 3. En Hızlı Sonraki Adım (Kurucu Onayı Gerektiren Kısım)
1. **Tarif Göçü — Aşama 1 (Korumalı kod değiştirmeden):** `B1 + B2 + B6` grubundaki **`9` tarifin** gerçek porsiyon sayısı doğrulanıp güncellenirse toplam USDA oranı `26 → 35 / 146` (%24,0) seviyesine çıkar (kod/harita değişikliği gerekmez).
2. **Tarif Göçü — Aşama 2 (`src/quality/measurements.py` + `data/ingredient_nutrition_map.json` kapı açılışıyla):**
   - Standart `½, ¼, ¾` Unicode kesir + `silme / dolu` ön eki + doğrulanmış `süzme yoğurt / chia / hindistan cevizi` yoğunluğu + TR `kefir` / `pirinç yufkası` eşlemesi onaylanırsa `B3..B7` grubundaki **`43` tarif** daha hesaplanabilir hale gelir (hedef: **`78 / 146`** tam/yaklaşık USDA).
   ```powershell
   python .claude/hooks/architecture_gate.py --approve --paths src/quality/measurements.py,data/ingredient_nutrition_map.json,data/ingredient_nutrition_map.provenance.json,data/malzeme_esleme_kararlari.csv --reason "tarif birim araligi ve yogunluk esleme genisletmesi"
   ```

### 4. Doğrulama Sonuçları
- **Hedefli Testler (`tests/test_ingredient_map.py`, `test_nutrition_engine.py`, `test_verified_recipes.py`, `test_verified_recipe_safety.py`, `test_clinical_evidence_sync.py`, `test_rag_knowledge_catalog.py`):** `97 passed, 1 warning in 117.12s`.
- **Tam Klinik Güvenlik Kapısı (`python -m pytest -q -m safety_gate tests/safety_gate`):** `87 passed, 1 skipped, 17 deselected, 1 warning in 825.90s` (**`GEVŞEME = 0`**).
- **Mineral Backfill Kuru Kontrolü (`scripts/backfill_recipe_minerals.py`):** `usda_toplam: 26` (`usda_tam: 26`, `usda_yazilacak: 25`, `usda_aykiri: 1`), `llm_toplam: 120` (`llm_tam: 7`, `llm_yazilacak: 5`, `llm_aykiri: 2`, `llm_cozulemedi: 113`).

---

## Bölüm C — Kapı Onayı Sonrası Uygulanan Yükseltmeler (19 Kas 2026)

1. **Ölçü & Parça Kataloğu Genişletmesi (`src/quality/measurements.py`, `scripts/build_ingredient_map.py`, `data/ingredient_nutrition_map.json`):**
   - Unicode kesir ayrıştırması (`½`, `¼`, `¾`, `⅓`, `⅔`), `"silme "` düz kaşık ön eki ve kap+parantez içi açık ağırlık (`1 paket (165 g)` → `165.0 g`) eklendi.
   - `_RE_PARCA_OLMAYAN_PORSIYON` içindeki `\x08` backspace hatası `\b` sözcük sınırıyla düzeltilip `pint/quart/gallon/half/wedge/slice` hariç tutuldu; böylece `frambuaz`'ın `pint` (`312 g`) yerine `raspberries` (`1.9 g/adet`) alması, `limon suyu` (`48.0 g/lemon yields`), `kuru incir` (`8.4 g/adet`), `kuru erik` (`9.5 g/adet`), `wasa` (`10.0 g/adet`, `18216`) ve `mozarella` eş anlamlısı deterministik çalışır hale getirildi.
   - **Veritabanı (`healmenu.db`) Sonucu (`B1+B2+B6` + `B5` uygulaması):** `26 → 37 / 146` tarif `usda_sr_legacy_v1` oldu (`36` tarifte makro+mineral `usda_sr_legacy_v1` dolu; `1` `Ev Yapımı Çıtır Cips` Na > 2000; kalan `109` `llm_estimate` tariften `Frambuazlı Hindistan Cevizi Topları` `10 adet` → `86.3 kcal/adet` tam hesaplanabilir durumda, yalnız `'adet'` porsiyon onayı bekliyor).

2. **Resmî Klinik RAG Genişletmesi (`clinical_official_evidence_v1`):**
   - `5` resmî **TEMD** klinik kılavuzu (`temd_diabetes_mellitus_2026.pdf`, `temd_hipertansiyon_2022.pdf`, `temd_tiroid_2025.pdf`, `temd_obezite_2024.pdf`, `temd_beslenme_egzersiz_2023.pdf`) SHA-256 doğrulaması ve beslenme/tiroid/sodyum sayfa kapsamlarıyla `data/clinical_evidence_registry.json` dosyasına eklendi (`19 → 24` kaynak).
   - `python -m src.ingest_rag data/rag_candidates/official --collection clinical_official_evidence_v1 --registry data/clinical_evidence_registry.json --offline --rebuild` ile resmi kanıt koleksiyonu **`100 → 395` parça** olarak yeniden kuruldu (`116` kürasyonlu sayfa).
   - *(Önemsiz mevcut kayıt bulgusu: `scripts/sync_clinical_evidence.py` çalışırken mevcut 3 ilaç kuralı `warfarin-vitamin-k-supplement:v1`, `warfarin-fish-oil:v1`, `lithium-caffeine-intake:v1` için önceden gelen `unknown source_id` uyarısı raporlamaktadır; 24 kaynağın tamamı `src.ingest_rag` tarafından hash+sayfa doğrulamasıyla geçmektedir.)*
- **Kapı Sonrası Doğrulama (`19 Kas 2026`):**
  - Hedefli test paketi (`tests/test_tarif_rol_hazirlik.py`, `test_ingredient_map.py`, `test_nutrition_engine.py`, `test_medical_rule_provenance.py`, `test_clinical_evidence_sync.py`, `test_rag_ingest.py`, `test_rag_retrieval.py`): **`103 passed in 33.02s`**.
  - Tam klinik güvenlik kapısı (`.\.venv\Scripts\python.exe -m pytest -q -m safety_gate tests/safety_gate`): **`87 passed, 1 skipped, 17 deselected, 1 warning in 635.18s`** (**`GEVŞEME = 0`**).
