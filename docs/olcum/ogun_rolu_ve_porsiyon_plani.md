# Öğün Rolüne Göre Tarif Porsiyon & Kategori Planı (B1 + B2 + B6)

**Tarih:** 18 Kasım 2026  
**Amaç:** Paketli / zararlı abur cubur yerine önerilebilecek sağlıklı atıştırmalıkları (`Çıtır Çikolata Diskleri`, `Elmadan Marshmallow`, `Protein Bar`, `Tahin Pekmezli Kurabiye`) sabah/öğle/akşam ana öğünlerinden ayrı tutmak; tek başına öğün olmayan yardımcı tarifleri (`Ev Yapımı Tam Buğday Lavaş`) `ana yemek` kategorisinden çıkarmak ve `9` tarifin USDA SR Legacy geçişini (`26 → 35 / 146`) hazırlamak.

---

## 1. Mimari Koruma (Sabah/Akşam Öğünü ile Atıştırmalık Ayrımı)
- `src/budget/baglam.py`: `breakfast → "kahvaltı"`, `lunch/dinner → "ana yemek"`, `snacks → "ara öğün"` eşlemesini kullanır (`"tatlı"` ve `"içecek"` günlük ana öğüne girmez).
- `src/curebot_v2/araclar/tarif_ara.py`: `kategori: Literal["kahvaltı", "ana yemek", "ara öğün"]` kullanır; `"tatlı"` kategorisini ana arama dışına iter.
- `fix/mvp-p0-plan-butce` (`guvenli_atistirmalik_sec_ve_yaz`): Kullanıcı `"canım atıştırmalık/tatlı çekti"` (`action_type="snack"`) dediğinde özellikle `("ara öğün", "tatlı", "içecek")` havuzundan seçim yapar.
- **Bu sayede:** `Çıtır Çikolata Diskleri` (`tatlı`) gibi tarifler `"tatlı"` kaldığında **asla** sabah/akşam öğünü olarak gelmez; yalnızca *"zararlı paketli ürün yerine bunu ye"* senaryosunda önerilir. Tersine `Ev Yapımı Tam Buğday Lavaş` şu an `ana yemek` içinde durduğu için `"yardımcı"` kategorisine taşınmalıdır.

---

## 2. Hazırlanan `9` Tarif (`scripts/tarif_rol_ve_porsiyon_hazirla.py`)

### (a) Gerçek Ana Öğünler (`kahvaltı` / `ana yemek`)
| Tarif | Eski Kat. → Yeni Kat. | Eski Por. → Yeni Por. | Yeni USDA (kcal) | Kullanım Notu |
|---|---|---|---:|---|
| `Ev Yapımı Döner` | `ana yemek` → `ana yemek` | `4-6 porsiyon` → `5 porsiyon` | `307.1` | Sabit ana öğün porsiyonu (`1535.6 / 5`). |
| `Unsuz Fit Poğaça` | `kahvaltı` → `kahvaltı` | `1 adet` → `4 porsiyon` | `223.9` | 895.5 kcal toplam hamur (~2'şer poğaça = 1 porsiyon kahvaltı/tuzlu ara öğün). |
| `Elmalı Pancake` | `kahvaltı` → `kahvaltı` | `20 adet` → `4 porsiyon` | `205.4` | 5 mini elmalı pankek dilimi = 1 hafif kahvaltı porsiyonu (`821.8 / 4`). |

### (b) Zararlı Abur Cubur Alternatifi / Atıştırmalık & İçecek (`tatlı` / `ara öğün` / `içecek` — Ana Öğün Değil)
| Tarif | Kategori (Sabit) | Eski Por. → Yeni Por. | Yeni USDA (kcal) | Ne Zaman Önerilir? |
|---|---|---|---:|---|
| `Çıtır Çikolata Diskleri` | `tatlı` | `9 adet` → `9 porsiyon` | `191.7` | **Tatlı/çikolata krizi alternatifi** (1 kinoa+bitter disk). Sabah/akşam önerilmez. |
| `Elmadan Marshmallow` | `tatlı` | `1 adet` → `4 porsiyon` | `109.5` | **Hafif tatlı isteği alternatifi** (438 kcal tüm kap; eski 17 kcal hatalıydı). |
| `Tahin Pekmezli Kurabiye` | `tatlı` | `6 adet` → `6 porsiyon` | `88.4` | **Çay yanı / tatlı atıştırmalık** (1 kurabiye; istenirse 2 adet = 176.7 kcal). |
| `Protein Bar` | `ara öğün` | `1 porsiyon` → `10 porsiyon` | `214.0` | **Açlık/spor arası paketli bar alternatifi** (`2140.1 kcal` tüm kalıp -> 10 dilim). |
| `Ev Yapımı Yulaf Sütü` | `içecek` | `450-550 ml` → `2 porsiyon` | `186.1` | **İçecek/kahve/smoothie tabanı** (~250 ml porsiyon). |

### (c) Tek Başına Ana Öğün Olmayan Temel Bileşen
| Tarif | Eski Kat. → Yeni Kat. | Eski Por. → Yeni Por. | Yeni USDA (kcal) | Neden Değişti? |
|---|---|---|---:|---|
| `Ev Yapımı Tam Buğday Lavaş` | `ana yemek` → **`yardımcı`** | `3 adet` → `3 porsiyon` | `108.9` | Sade lavaş ekmeği tek başına akşam/öğle yemeği olamaz; `ana yemek` havuzunu kirletmemeli. |

---

## 3. Tespit Edilen Ek Katalog Tekrarları (`verified_recipes`)
İleride `aktif=0` veya tekilleştirme için kurucu kararına sunulan özdeş tarif çiftleri:
- `fit limon topları` (`tiktok_7686154993098968328` / `tiktok_7593790492081458439`)
- `banana bread balls (muzlu yulaf topları)` (`tiktok_7685799764574620946` / `tiktok_7634623094761524487`)
- `ton balıklı quark salatası` (`tiktok_7685427646313827592` [`salata`] / `tiktok_7630895198893083911` [`ana yemek`])
- `10 dakikada fırında lahmacun` (`tiktok_7685047703444770066` / `tiktok_7617562213888314642`)
- `kuru kayısılı sütlü karışım` (`tiktok_7684677186271317255` / `tiktok_7600841304943168776`)

---

## 4. Çalıştırma Komutları (Sizin Onayınızdan Sonra)
1. **Önce kuru çalıştırma (DB'ye dokunmaz):**
   ```powershell
   .\.venv\Scripts\python.exe scripts/tarif_rol_ve_porsiyon_hazirla.py
   ```
2. **Bu 9 tarifin kategori + porsiyon + USDA göçünü uygulamak için (`26 → 35 / 146`):**
   ```powershell
   .\.venv\Scripts\python.exe scripts/tarif_rol_ve_porsiyon_hazirla.py --apply
   ```
3. **Kalan `43` tarif (`B3..B7`) ve yeni RAG kaynakları için mimari kapıyı açmak isterseniz:**
   ```powershell
   .\.venv\Scripts\python.exe .claude\hooks\architecture_gate.py --approve --paths src/quality/measurements.py,data/ingredient_nutrition_map.json,data/ingredient_nutrition_map.provenance.json,data/malzeme_esleme_kararlari.csv,data/clinical_evidence_registry.json,data/rag_candidates,data/rag_knowledge_catalog.json --reason "43 tarif birim-yogunluk gocu ve yeni klinik RAG kaynaklari"
   ```
