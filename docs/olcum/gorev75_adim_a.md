# Görev 75 — Adım A Ölçüm ve Kök Neden Teşhisi

> **[Antigravity Notu]:** Bu salt-okunur teşhis ve kapasite ölçümü **Antigravity** üzerinden `gorev75-plan-tarif` dalında (`main` / `5c5895b` temelinde) yapılmıştır.  
> **Amaç:** Adım B çözümlerine geçmeden önce haftalık planın neden `10–88 sn` sürdüğünü, neden `verified_recipes` (`146` tarif) ile `0/28` eşleştiğini ve her profil için kaç hazır tarifin güvenli havuzdan geçtiğini somut veriyle kayıt altına almaktır.

---

## 1. Kök Nedenler (`dosya:satır`)

1. **`0/28` hazır tarif eşleşmesinin kökü (`src/routers/tools.py:649-659`, `src/nodes.py:702-786`, `src/routers/profile.py:655`):**
   - `haftalik_plan_olustur()` LLM'e `verified_recipes` tablosundan hiçbir aday listesi vermez; model serbest metin yemek adları üretir (*"Lor Peynirli Omlet"* vb.).
   - `/api/weekly-plan/meal-detail` (`src/routers/profile.py:655`) ve günlük bütçe motoru (`src/budget/durum.py`, `src/verified_recipes.py:204-208`) ise yalnızca tam normalize edilmiş ad eşleşmesi (`_normalize(recipe["ad"]) == _normalize(yuva["ad"])`) kabul ettiği için üretilen 28 öğünün neredeyse hiçbiri doğrulanmış tarifle eşleşmez; kalori ve mineraller hesaplanamaz.
2. **`10–88 sn` gecikme kökü (`src/nodes.py:750-783`, `src/routers/tools.py:668-672`):**
   - `haftalik_plan_olustur` tüm 7 günün öğün adlarını, `meal_details`, `snack_details` ve her öğünün tüm malzeme dizilerini serbest metin JSON olarak (`~2.000+` çıktı token'ı, `response_schema` olmadan) tek çağrıda üretir.
   - 28+ öğünden tek bir tanesi bile profil kısıtına veya belirsiz malzemeye takılırsa `generate_with_safety_repair` tüm 7 günlük planı en fazla 3 kez yeniden ürettirir (`3 × ~25 sn ≈ 75–88 sn`).

---

## 2. Profil Bazında `verified_recipes` (`146` Aktif Tarif) Güvenlik Geçiş Ölçümü

Temp SQLite kopyası üzerinde (`healmenu.db` dokunulmadan) tüm `146` aktif tarif önce `suz_tarifleri(snapshot, limit=None)`, ardından `_check_tool_output_safety(snapshot, RecipeRecommendation(...))` ile süzülmüştür:

| Profil | `suz_tarifleri` Kalan (Süre) | `_check_tool_output_safety` Geçen (Süre) | Kategori Dağılımı (Güvenli Havuz) |
|---|---:|---:|---|
| **`saglikli`** | `146` (`1,66 sn`) | **`146`** (`2,41 sn`) | ana yemek 29, tatlı 56, kahvaltı 27, ara öğün 24, içecek 6, salata 3, çorba 1 |
| **`ht_dm`** *(HT + T2DM + Metformin)* | `146` (`3,44 sn`) | **`146`** (`7,23 sn`) | ana yemek 29, tatlı 56, kahvaltı 27, ara öğün 24, içecek 6, salata 3, çorba 1 |
| **`colyak`** | `56` (`3,01 sn`) | **`44`** (`3,49 sn`) | ana yemek 6, tatlı 18, kahvaltı 2, ara öğün 10, içecek 5, salata 2, çorba 1 |
| **`gut`** | `119` (`1,84 sn`) | **`119`** (`4,32 sn`) | ana yemek 24, tatlı 42, kahvaltı 23, ara öğün 20, içecek 6, salata 3, çorba 1 |
| **`sut_yumurta`** *(Süt + Yumurta)* | `24` (`4,90 sn`) | **`17`** (`3,56 sn`) | ana yemek 4, tatlı 5, kahvaltı 1, ara öğün 4, içecek 3 |
| **`kbh`** *(KBH + Ramipril)* | `146` (`2,02 sn`) | `146` (`5,90 sn`, *uyarılı*) | Tüm tarifler KBH/uyarı taşır; plan onayı gerektirir (`review_required`) |

**Sonuç:** `146` aktif tarif içinde tüm standart profiller (`sağlıklı`, `ht_dm`, `gut`, `colyak`, `sut_yumurta`) için yeterli ön-doğrulanmış aday (`17–146` tarif) vardır. Modelden 2.000 token serbest tarif ve malzeme yazdırmak yerine yalnız aday kimliği seçimi (`~250` çıktı token'ı) + deterministik şablon açılımı hem süreyi düşürür hem de `meal-detail` / bütçe eşleşmesini yapısal olarak `%100` (`28/28`) garanti eder.
