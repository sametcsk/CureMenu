# Görev 75 — Adım B Uygulama ve Doğrulama Raporu

> **[Antigravity Notu]:** Bu implementasyon, test yazımı ve doğrulama çalışması **Antigravity** üzerinden, `main` (`5c5895b`) temelinden açılan yalıtılmış **`gorev75-plan-tarif`** dalında yapılmıştır (`gorev76a-curebot` dalından ayrıdır; Claude limit yenilenmesi sonrası bağımsız incelenip geri alınabilmesi için ayrı daldadır).  
> **Amaç:** Haftalık plandaki `10–88 sn` gecikmeyi ve `verified_recipes` (`146` aktif tarif) ile yaşanan `0/28` eşleşme kopukluğunu gidermektir; bunu yaparken 6 gıda güvenliği değişmezinden hiçbirine dokunulmamış, kısıtlı/boş havuz profilleri için mevcut serbest metin geri dönüşü korunmuştur.

---

## 1. Uygulanan Değişiklikler

1. **Ön-Doğrulanmış Plan Tarif Havuzu ve `Literal` Şablonlama (`src/verified_recipes.py`):**
   - `suz_tarifleri(...)` içinde tam katalog taramalarında benzersiz malzeme kararını tekilleştiren `malz_onbellegi` eklendi (`not ad_anahtari` iken).
   - `plan_tarif_havuzu(snapshot, conn=None)`: profil için `suz_tarifleri(snapshot, limit=None)` ve `_check_tool_output_safety(snapshot, RecipeRecommendation(...))` kapılarının ikisinden birden geçen güvenli tarif havuzunu çıkarır; aktif tarif satırlarının (`recipe_id, ad, kategori, malzemeler_json`) özeti, profil klinik kısıt parmak izi ve fonksiyon/test izolasyon anahtarıyla korunan iş parçacığı güvenli süreç içi önbellek (`_PLAN_HAVUZ_ONBELLEK`, `maxsize=32`, temizleme `_plan_havuzu_onbellek_temizle()`) kullanır.
   - `plan_havuzu_yeterli_mi(havuz)`: en az `6` güvenli tarif, `>= 1` kahvaltı ve `>= 2` ana yemek/salata/çorba koşulunu denetler.
   - `plan_secim_semasi(havuz)`: yalnızca havuzdaki geçerli kimlikleri (`Literal` enum) kabul eden dinamik Pydantic şeması (`HaftalikPlanSecimi`: 7 günlük `gun, kahvalti, ogle, aksam, ara_ogun, notlar` + `summary` + `warnings`) üretir; `gemini_semasi(...)` ile `$defs/$ref` içermeyen `1.971` bayt düz JSON şemasına iner.
   - `plan_sablonla(secim, havuz)`: seçilen kimlikleri kanonik `verified_recipes` adlarına ve gerçek `malzemeler` listelerine deterministik olarak açar (`WeeklyPlan` ile birebir uyumlu).
2. **Şablonlu Plan Çağrısı (`src/nodes.py`):**
   - `haftalik_plan_olustur(..., *, aday_tarifler=None)`: ilk 6 konumsal parametre sözleşmesi korunarak, `aday_tarifler` verildiğinde `invoke_with_model_fallback(..., response_schema=plan_secim_semasi(aday_tarifler))` ile yalnız kimlik seçimi yapar ve `plan_sablonla(...)` üzerinden tam `WeeklyPlan` döndürür (`aday_tarifler` yoksa mevcut serbest JSON akışı aynen çalışır).
   - Geri dönüş prompt boşlukları sadeleştirilerek `src/nodes.py` satır sayısı **`1.212`** satırda (`<= 1.223` tavanı altında) tutuldu.
3. **Router Entegrasyonu (`src/routers/tools.py`):**
   - `/api/weekly-plan` içinde `aday_tarifler = await run_in_threadpool(plan_tarif_havuzu, snapshot, db)` hesaplanır; yalnızca `plan_havuzu_yeterli_mi(aday_tarifler)` doğruysa `aday_tarifler=aday_tarifler` kwarg olarak iletilir. Böylece boş/sahte DB kullanan mevcut sözleşme testleri geriye dönük tam uyumlu kalır. `src/routers/tools.py` **`1.479`** satırdır (`<= 1.482`).
4. **Sözleşme Testleri (`tests/test_gorev75_plan_tarif.py`):**
   - `test_b1`: Linezolid ilaç-besin engelinin ("Eski Kaşarlı Tost") havuzdan elenmesi, güvenli tariflerin kalması.
   - `test_b2`: Bilinmeyen kimliğin `ValidationError` ile reddi, şablon açılımında kalorisiz ve malzeme sözleşmeli 7 gün üretimi.
   - `test_b3`: `POST /api/weekly-plan` ardından 28 öğün yuvasının tamamında (`7 × 4`) `GET /api/weekly-plan/meal-detail` üzerinden `28/28` `dogrulanmis_tarif` eşleşmesi ve tek LLM çağrısı.
   - `test_b4`: `gemini_semasi(plan_secim_semasi(havuz))` düz şema doğrulaması ve `17` tariflik `süt+yumurta` kısıtlı dağılım için `plan_havuzu_yeterli_mi` sınırları.
   - `test_b5`: `plan_tarif_havuzu` önbellek isabeti, yeni tarif eklenince önbellek geçersizleşmesi ve `is_regeneration=True` (`temperature=0.8` + yenileme talimatı) aktarımı.

---

## 2. Gözlemlenen Ölçüm ve Doğrulama Sonuçları

### A) Geçici DB Üzerinde Havuz ve Önbellek Ölçümü (`healmenu.db` kopyası; gerçek DB değiştirilmedi)
| Ölçüm | Soğuk Çağrı | Sıcak Önbellek | Havuz Boyutu | Yeterli mi | Şema / Çıktı |
|---|---:|---:|---:|:---:|---|
| **`saglikli`** | `11,36 sn` | **`0,00448 sn`** | `146` | `True` | `gemini_semasi`: **`1.971` bayt** (`kahvalti: 27`, `ogle/aksam: 33`, `ara_ogun: 89`) |
| **`sut_yumurta`** *(Süt + Yumurta)* | `13,127 sn` | **`0,02079 sn`** | `17` | `True` | `plan_havuzu_yeterli_mi == True` |

*(Not: İlk soğuk çağrıda 146 tarifin tamamı için `suz_tarifleri` ~2,74 sn + `_check_tool_output_safety` ~6,44 sn deterministik güvenlik süzgecinden geçer; aynı profil kısıtı + değişmemiş DB sürümünde sonraki tüm plan ve yeniden üretim çağrılarında havuz süresi milisaniye düzeyine iner ve LLM çıktısı ~2.000+ serbest malzeme token'ı yerine yalnız 7 günlük kimlik seçimine daraltılır.)*

### B) Test Paketi Sonuçları
- **Görev 75 yeni testleri (`tests/test_gorev75_plan_tarif.py`):** `5 passed in 35.75s` (`.tmp/reports/g75_birim.txt`).
- **Hedefli ilgili paket (13 dosya, önbellek eklentisi öncesi):** `296 passed in 308.91s` (`.tmp/reports/g75_hedef.txt`).
- **Güvenlik Kapısı (`-m safety_gate tests/safety_gate`):** **`87 passed, 1 skipped, 17 deselected`** (`in 436.22s`, `.tmp/reports/g75_safety_gate.txt`).
- **Tam Paket (`tests --ignore=tests/e2e -n 12 --dist loadfile`):** `1 failed, 5897 passed, 50 skipped, 1 xfailed, 54 warnings in 887.40s` (`.tmp/reports/g75_tam_paket.txt`).
  - Tek sandboks hatası: `tests/test_run_dev.py::test_port_temizle_dinleyen_sureci_kapatir` (sandboks soket/port görünürlüğü kısıtı); sandboks dışında tekil doğrulamada `tests/test_run_dev.py` **`3 passed in 16.35s`**.
- **Satır Tavanları:** `src/nodes.py` = `1.212` (`<= 1.223`), `src/routers/tools.py` = `1.479` (`<= 1.482`).
