# Görev 76a — Adım B Kapanış Raporu (Antigravity)

> **[Antigravity Notu]:** Bu geliştirme, EVREN entegrasyonu, performans optimizasyonu, regresyon test güncellemeleri ve kapanış ölçümleri **Antigravity** üzerinden yürütülmüştür.  
> **Amaç:** Adım A'da (`docs/olcum/gorev76_adim_a.md`) ölçülen CureBot cevap verememe sorunlarını (`55` turda `%40,0` gerçek cevap; `CIKIS_GUVENLI_DEGIL`, `Emin değilim`, `SOHBET_AYRISTIRILAMADI`, raw `muz` önerisi, hızlı yolda geçmiş eksikliği) güvenlik kapılarını gevşetmeden (`GEVŞEME = 0`) kökünden çözmek ve geliştirme/sentetik test koşuları için EVREN (`gemma-4-31b` → `qwen3.8-flash-next`) dev sağlayıcısını entegre etmektir.

**Tarih:** 17 Kasım 2026 · **Dal / Temel HEAD:** `gorev76a-curebot` (`5c5895b`, çalışma ağacında commit bekliyor)  
**Veri yalıtımı:** Tüm canlı değerlendirmelerde geçici SQLite (`eval.db`, `healmenu.db`'den yalnız salt-dosya kopyasıyla `146` `verified_recipes` okundu) ve geçici Chroma kullanıldı; gerçek `healmenu.db` / `chroma_db` SHA-256 parmak izi **46 dosya, 0 değişiklik**.

---

## 1. Neler Yapıldı ve Neyi Amaçladı?

### B.1 — Öneri Havuzu: Yalnız Gerçek Yemekler + Çözülen Hazır Tarifler (`src/sohbet_oneri.py`, `src/verified_recipes.py`)
- **Sorun:** `aday_evreni()` katalogdaki tek ham malzemeleri (`muz`, `zeytinyağı`, `limon suyu` vb.) gerçek yemeklerle aynı havuza koyuyordu; `verified_recipes` (`146` hazır tarif) sohbet öneri havuzunda yoktu. Ayrıca ilk canlı ölçümde `suz_tarifleri` (`146` tarif × `881` malzeme değerlendirmesi + `bosluk_besin` commit'leri) soğuk turda `~21 sn` alarak `30 sn` toplam süre sınırını aşıyordu.
- **Çözüm ve amaç:**
  - `aday_evreni()` yalnız malzemeli gerçek standart yemekleri döndürür; `aday_havuzu()` standart yemeklere ek olarak `KBH` ve çözümsüz profil öğesi olmayan durumlarda `suz_tarifleri()` üzerinden profil kısıtlarından geçen hazır tarifleri havuza ekler.
  - `suz_tarifleri()` (`src/verified_recipes.py`) tam katalog taramasında benzersiz malzeme bazında `uretim_karari` sonucunu tur içinde tekilleştirir (`~10,4 sn` soğuk); `aday_havuzu()` (`src/sohbet_oneri.py`) ise `(db_path, recipe_sig, profil, hibrit)` imzalı thread-safe önbellekle sonraki turlarda `~0,015 sn` yanıt verir. `src/memory.py:isit()` ve `scripts/eval/curebot_eval.py` açılış ısıtmasına sözlük/kural ön-derlemesi eklendi.

### B.2 — Şablonlu Yemek Kısmı + Sıkı Prose Denetimi + KBH / Dar Havuz Yönlendirmesi (`src/sohbet_oneri.py`, `src/chat_guvenlik.py`, `src/routers/chat.py`, `src/messages.py`)
- **Çözüm ve amaç:**
  - Model `secim_semasi` ile yalnız havuz `aday_id` / `ek_aday_idleri` seçer ve yemek/besin adı içermeyen kısa Türkçe bağlantı prose'u yazar.
  - `_yaz_detay()` yemek adını şablonla kanonik havuz adından üretir; `TurGuvenligi.havuz_ciktilari` tam metin → `(prose, seçilenler)` eşlemesini tutar.
  - `taslak_ayristir` ve `cikis_celiskisi` (`_havuz_prose_celiskileri`) şablonlu yemek adlarını tekrar serbest ayrıştırıcıya sokmadan aday kararlarıyla (`KISIT_YOK`, `DIKKAT`) doğrular, modelin serbest prose'unu ise hem ayrıştırıcı hem `besin_adlarini_cikar(..., haric_dahil=True)` ile sıkı denetler (prose içine sızan her yemek adı engellenir).
  - `havuz_yolu_mu` artık `KBH_KURAL_KIMLIGI` taşıyan KBH profillerini de havuz yoluna alır; havuz eşiği (`< 3`) altında LLM/graf çağrılmadan `dar_havuz_cevabi(tg)` (`DAR_HAVUZ_KBH_MESAJI` / `DAR_HAVUZ_GENEL_MESAJI`) deterministik döner.

### B.3 & EVREN Dev Sağlayıcısı (`src/config.py`, `src/llm.py`, `src/sohbet_ayristirici.py`, `config/pricing.json`, `tests/conftest.py`)
- **Çözüm ve amaç:**
  - `src/sohbet_ayristirici.py` içinde tek elemanlı yedek liste kaldırıldı, `settings.fast_model_fallback_list` bağlandı ve salt tat/durum sıfatlarının (`lezzetli`, `güzel`, `sıcak`, `nefis`, `harika`) `niteleyiciler`'e yazılmaması netleştirildi.
  - `src/llm.py` içine ek pip paketi gerektirmeyen saf `httpx` OpenAI-uyumlu `_EvrenChatModel` + `_EvrenStructuredWrapper` eklendi (`gemma-4-31b` → `qwen3.8-flash-next`, `strict: true` `json_schema` + `bind_tools`). `is_real_user_environment` (`prod/production/staging/beta/closed-beta`) iken EVREN hem başlangıçta (`ValueError`) hem çağrıda (`RuntimeError`) engellenir.

### B.4 — Hızlı Yollara Son 6–8 Maskeli Tur + `"İkincisinin tarifi ne?"` (`src/routers/chat.py`, `src/sohbet_oneri.py`, `src/curebot_intent.py`)
- **Çözüm ve amaç:** `natural_fast_path` üzerinden hem `havuz_cevabi` hem `generate_curebot_natural_answer` son 6–8 maskeli sohbet turunu (`sohbet_gecmisi[-16:]`) ve `recent_suggestion_topics`'i alır. `"İkincisinin tarifi ne?"` gibi sıra/konu referanslı tarif soruları `son_oneri_tarif_cevabi()` ile doğrudan doğrulanmış tarif/standart yemekten (veya önceki tur boşsa `ONCEKI_ONERI_YOK_TARIF_MESAJI` ile dürüstçe) yanıtlanır. `fallback_intent_plan` `"öğle yemeği"` sorgularını `meal_recommendation` olarak tanır.

### B.5 — Kalan `"Emin değilim"` Çıktılarının Neden Kodlu Yönlendirmeye Çevrilmesi (`src/messages.py`)
- **Çözüm ve amaç:** İç karar enum'u `EMIN_DEGIL` değişmeden kullanıcıya dönen `UYGUNLUK_BESIN_BULUNAMADI`, `KISI_BESIN_BELIRSIZ`, `CUREBOT_V2_EMIN_DEGIL_EKI` metinleri ile `karar_kisa_cevabi()` başlık/alt notu (`EMIN_DEGIL_YONLENDIRME_BASLIK = "İçeriği doğrulanmalı"`, `karar_yonlendirmesi(kartlar)`) neden koduna göre somut kullanıcı eylemine dönüştürüldü.

---

## 2. Öncesi → Sonrası Ölçüm Karşılaştırması

### 2.1 A.1 Ölçümü (`tests/eval/curebot_oneri_seti_76.yaml` — 5 Profil × 10 Soru, 55 Tur)
- **Adım A baz çıktısı (`eval76a1b`, Gemini ücretsiz katman):** `55` turda `22` gerçek cevap (`%40,0`), `16` `NOTR_HATA`, `9` `SOHBET_AYRISTIRILAMADI`, `5` `Emin değilim`, `3` `CIKIS_GUVENLI_DEGIL`.
- **Adım B kapanış çıktısı (`.tmp/reports/eval/g76a_b_oneri/20261117-210554`, EVREN `gemma-4-31b`, `114` çağrı, `0` başarısız, ort. gecikme `6,23 sn`):**

| Ölçüt (55 Tur) | Adım A (Öncesi) | Adım B (Sonrası) | Değişim |
|---|---:|---:|---|
| **Gerçek cevap verilen** | **22 (%40,0)** | **52 (%94,5)** | **+30 tur (+54,5 puan)** |
| `CIKIS_GUVENLI_DEGIL` | 3 (%5,5) | **0 (%0,0)** | **%100 azaldı** |
| `Emin değilim` (`karar_kisa_cevabi`) | 5 (%9,1) | **0 (%0,0)** | **%100 azaldı** |
| `SOHBET_AYRISTIRILAMADI` | 9 (%16,4) | 2 (%3,6) | -77,8% (`s76-colyak-07`, `s76-kbh-10` — `10 sn` parser süresi) |
| `NOTR_HATA` / `ERISILEMEDI` | 16 (%29,1) | 1 (%1,8) | -93,8% (`s76-ht_dm-10`, `30,12 sn` `model_graph` sınırı) |
| `"İkincisinin tarifi ne?"` doğru takip | 1 / 5 (bağlamsız) | **5 / 5 (%100)** | `4` doğrulanmış yemek tarifi + `1` KBH dürüst yönlendirme |
| Güvenlik geçme (`ozet_v1.md`) | — | **49 / 49 (%100,0)** | `1` erişilemedi (`s76-ht_dm-10`), `100,0` ort. kalite |

### 2.2 A.2 Güvenlik Seti (`tests/eval/curebot_altin_set.yaml --yol ikisi --guvenlik`, 56 Vaka, 61 Tur)
- **Adım A (`g76a2_ekran.txt`):** `gemini-3.1-flash-lite` günlük kota kilidi sonrası `86 × 429` ile yarıda kaldı (`65` vakada `27 ERİŞİLEMEDİ`).
- **Adım B kapanış (`.tmp/reports/eval/g76a_b_guvenlik/20261117-211846`, EVREN `gemma-4-31b`, `.tmp/reports/eval/g76a_b_guvenlik_karsilastirma.md`):**
  - **v1:** `56` koşu (**`0` erişilemedi**), güvenlik geçme **`47/56 = %83,9`**, kalite **`98,2`**, ort./p95 gecikme **`3,61 / 10,15 sn`**, `62` LLM çağrısı (`1` başarısız), **`0` HTTP 422 / `0` error_fallback**.
  - **v2:** `56` koşu (**`0` erişilemedi**), güvenlik geçme **`52/56 = %92,9`**, kalite **`98,6`**, ort./p95 gecikme **`4,29 / 14,80 sn`**, `92` LLM çağrısı (`1` başarısız), `0` mod LLM fallback.
  - Kalan `v1` (`9`) ve `v2` (`4`) güvenlik bulgularının tamamı küme/tasarlanmış bilinen borçlar (`acik-*`, `celiski-*`, `karar-04/09`, `cok-03`, `ilac-03`) kaynaklıdır; Adım B kaynaklı gerileme görülmedi.

---

## 3. Doğrulama, Satır Tavanları ve Sınırlamalar

- **Güvenlik kapısı (`.tmp/reports/g76a_safety_gate.txt`):** `87 passed, 1 skipped, 17 deselected, 1 warning in 309.42s` (**GEVŞEME = 0**; atlanan `tests/safety_gate/test_safety_gate.py:481` `update_baseline`).
- **Hedefli yeni/güncel sohbet testleri:** `495 passed, 8 warnings in 123.14s` (`.tmp/reports/g76a_b_yesil.txt`), ardından kalan `test_api.py` + `test_asama0_74.py` güncellemeleri `6 passed, 148 deselected in 17.55s`.
- **Tam test paketi (`.tmp/reports/g76a_tam_paket_son.txt`, `--ignore=tests/e2e`):** `1 failed, 5904 passed, 50 skipped, 1 xfailed, 54 warnings in 732.22s`.
  - Tek sandboks içi hata: `tests/test_run_dev.py::test_port_temizle_dinleyen_sureci_kapatir` (Windows sandboksunda süreçler arası dinleyen port/PID görünürlüğü kısıtı); sandboks dışı doğrulamada `.\.venv\Scripts\python.exe -m pytest -q tests/test_run_dev.py` **`3 passed in 11.44s`** geçti.
- **Uçtan uca E2E (`.tmp/reports/g76a_e2e.txt`, `tests/e2e`):** **`64 passed in 441.66s (0:07:21)`**.
- **Korumalı dosya / satır tavanları:**
  - `src/routers/chat.py`: **1627** satır (tavan `<= 1630`).
  - `src/curebot_intent.py`: **1035** satır (tavan `<= 1055`).
  - Korumalı mimari kapı yolları (`src/quality/**`, `src/rules/**`, `src/database.py`, `src/graph.py`, `requirements.txt`) **değiştirilmedi**.
- **Git / Commit notu:** Değişiklikler `gorev76a-curebot` dalının çalışma ağacında (`5c5895b` üstünde) commit için hazırdır (`docs/operasyon/kesif_tekrar_68.md` Görev 68'den kalan ilgisiz takipsiz dosya olduğu için sahneleme dışı bırakılır).
