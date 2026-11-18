# MVP P0 Düzeltmeleri (18 Kas 2026) — [Antigravity Notu]

- **Hazırlayan / Devir Notu (`[Antigravity Notu]`):** Canlı MVP tarayıcı + API denetiminde tespit edilen üç P0 darboğazı/regresyonu, önceki çalışmaların Claude Code üzerinden ayrı ayrı incelenip geri alınabilmesi için **iki yalıtılmış dalda** çözüldü.
- **Dal haritası:**
  1. `fix/mvp-p0-plan-butce` (`caf3347`, temel `gorev75-plan-tarif` `26b9f5a`)
  2. `fix/mvp-p0-curebot` (`e28eeb2`, temel `gorev76a-curebot` `0bb9415`)

---

## 1. Dal `fix/mvp-p0-plan-butce` (`caf3347`)

### Kök Nedenler (Canlı Denetim Bulguları)
1. **P0-1A (`Atıştırmalık Öner` — `POST /api/plan-action`):** `snack` aksiyonu her seferinde dış LLM çağrısı açıyor ve canlı EVREN/Gemini yükü altında `503 Service Unavailable (ReadTimeout)` ile düşebiliyordu.
2. **P0-1B (`Alışveriş ve Bütçeyi Hesapla` — `POST /api/shopping-list`):** `alisveris_ve_butce_hesapla` önce haftalık plandan malzeme çıkarmak için 1. LLM çağrısını (`prompt_extract`), ardından fiyat tablosu için 2. LLM çağrısını (`prompt_report`) yaparak çift zaman aşımı riski doğuruyordu.
3. **P0-2 (`guvenli_tarif_cozucu` N+1 Tarama):** `/api/budget/today`, `/api/budget/week` ve `PUT /api/weekly-plan/meal-status` yollarında `guvenli_tarif_cozucu(snapshot)` yalnızca istek-içi bellek kullanıyordu; farklı öğünlerde/çağrılarda seri `tarif_havuzu kalan=1` çözümlemesi N+1 gecikmesine (~7–9 sn) yol açıyordu.

### Yapılan Değişiklikler
- **`src/verified_recipes.py`:**
  - `guvenli_dogrulanmis_tarif()` içine `_TEKIL_TARIF_ONBELLEK` (kapasite 512, `_havuz_anahtari` ile profil/tarif imzası değişince otomatik geçersizlenir) eklendi.
  - `guvenli_atistirmalik_sec_ve_yaz(snapshot, plan_metni="", conn=None)` eklendi: `plan_tarif_havuzu` içindeki ön-doğrulanmış `{"ara öğün", "tatlı", "içecek"}` kategorilerinde `>= 2` tarif varsa LLM çağırmadan en fazla 3 çeşitli seçenek döndürür ve `klinik_sayilari_temizle()` ile temizler.
- **`src/economist_agent.py`:**
  - `plandan_malzeme_ozeti()` ve `plandan_malzeme_cikar()` eklendi: kayıtlı `weekly_plan` artifact'indeki `meal_details` + `snack_details` malzemelerini tekilleştirir.
  - `alisveris_ve_butce_hesapla(..., *, hazir_malzemeler=None)` hazır malzemeler varsa Adım 1 `prompt_extract` LLM çağrısını atlayıp tek LLM çağrısıyla rapor üretir.
- **`src/routers/tools.py` (`1481 <= 1482` satır):**
  - `snack` dalında `guvenli_atistirmalik_sec_ve_yaz` (yalnız yetersiz havuzda mevcut LLM yoluna düşer); `POST /api/shopping-list` dalında `plandan_malzeme_cikar` bağlandı.
- **`tests/test_mvp_p0_plan_butce.py`:** 3 sözleşme testi eklendi.

### Doğrulama Kanıtı (`fix/mvp-p0-plan-butce` `caf3347`)
- `pytest -q tests/test_mvp_p0_plan_butce.py`: `3 passed, 1 warning in 24.60s`.
- `pytest -q -m safety_gate tests/safety_gate`: `87 passed, 1 skipped, 17 deselected in 489.06s` (`GEVŞEME = 0`; atlanan test `test_llm_payload_dokum` yalnızca `SAFETY_GATE_LLM_DOKUM` ile çalışır).

---

## 2. Dal `fix/mvp-p0-curebot` (`e28eeb2`)

### Kök Nedenler (Canlı Denetim Bulguları)
1. **P0-3A (Başarısız Tur Sonrası Bağlam Sızıntısı):** Tur 2 ayrıştırma hatası (`sohbet_ayristirma` zaman aşımı → `notr_cevap` / `SOHBET_AYRISTIRILAMADI`) sonrasında Tur 1'deki reddedilen nesne (`"Fıstıklı baklava"`) bir sonraki tura taşınıyor; Tur 3'teki `"İkincisinin tarifi ne?"` sorusu `son_oneri_tarif_cevabi()` yerine `_explicit_input_safety_answer()` dalına girerek eski `"baklava"` reddini tekrarlıyordu.
2. **P0-3B (`natural_fast_path` 30 sn Zaman Aşımı):** 154 `Literal` adaylı şema ve büyük istem canlı EVREN çağrısında `CHAT_TOPLAM_SURE_SN` (30 sn) sınırına takılabiliyordu.

### Yapılan Değişiklikler
- **`src/routers/chat.py` (`1611 <= 1630` satır):**
  - `karar_cevabi and tg.mesaj_ayristirma is None` durumunda `object_label = ""` temizlenerek başarısız ayrıştırma turunun önceki nesneyi (`last_object`) koruyup sonraki tura sızdırması engellendi.
  - `son_oneri_tarif_cevabi()` çağrısı `_explicit_input_safety_answer()` öncesine alındı (`"İkincisinin tarifi ne?"` her zaman önceki öneri listesi veya `ONCEKI_ONERI_YOK_TARIF_MESAJI` ile deterministik yanıtlanır).
  - `natural_fast_path` `except Exception as e:` bloğunda **yalnız `isinstance(e, TimeoutError)`** olduğunda ve havuz eşiği (`len(havuz) >= HAVUZ_ESIGI`) sağlandığında `havuz_yedek_cevabi()` devreye alınır; `RuntimeError` / `llm_yok` / onarım ihlali durumları önceki `NOTR_HATA_CEVABI` / `CIKIS_GUVENLI_DEGIL` fail-closed sözleşmesini aynen korur.
- **`src/sohbet_oneri.py`:**
  - `_istenen_kategoriler()` ve `_aday_kisalt(..., sinir=36)` eklendi: tüm standart yemekleri + kategori çeşitliliği korunmuş ve son önerilenlerden farklı tarifleri seçerek LLM şema/istem boyutunu `<= 36` adaya indirir.
  - `havuz_yedek_cevabi()` eklendi: zaman aşımında motor onaylı havuzdan (`KISIT_YOK` öncelikli) sabit güvenli prose ile 3 seçenek sunar ve `tg.havuz_ciktilari` + `tg.taslak_ayristirma` kayıtlarını doldurur.
  - `havuz_cevabi()` içindeki `TimeoutError` / zaman aşımı hataları yutulmadan `TimeoutError` olarak yukarı iletilir.
- **`tests/test_mvp_p0_curebot.py`:** 3 regresyon testi eklendi.

### Doğrulama Kanıtı (`fix/mvp-p0-curebot` `e28eeb2`)
- CureBot hedefli paket (9 dosya: `test_mvp_p0_curebot.py`, `test_gorev76a_adim_b.py`, `test_evren_ve_yedek_ayristirici_76a.py`, `test_sohbet_havuz_yolu_62.py`, `test_sohbet_uygunluk_50b.py`, `test_sohbet_ayristirma_50b.py`, `test_sohbet_cevap_64.py`, `test_curebot_context_isolation.py`, `test_curebot_guvenlik_25c.py`): **`527 passed, 1 warning in 216.45s (0:03:36)`** (`.tmp/reports/mvp_p0_curebot.txt`).
- `pytest -q -m safety_gate tests/safety_gate`: **`87 passed, 1 skipped, 17 deselected, 1 warning in 506.65s (0:08:26)`** (`GEVŞEME = 0`, `.tmp/reports/mvp_p0_curebot_safety.txt`; atlanan test `test_llm_payload_dokum`).

---

## 3. Geçici Entegre Canlı Doğrulama (3 Dal Birleşimi + `healmenu.db` Kopyası, İşlem Sonunda Silindi)

- **Kurulum:** `main` (`5c5895b`) üzerine `fix/auth-kapali-betam` (`3a64558`), `fix/mvp-p0-plan-butce` (`caf3347`) ve `fix/mvp-p0-curebot` (`e28eeb2`) geçici worktree'de birleştirildi (`src/verified_recipes.py` satır 119 tek yorum farkı çözülerek); `uvicorn api:app` + headless Chromium (`Playwright`) ile canlı EVREN API üzerinden gözlem yapıldı. Doğrulama bitiminde geçici worktree ve kopya DB silindi.
- **Gözlenen sonuçlar:**
  - `POST /api/plan-action` (`snack`): **3/3 koşuda `200 OK`**, canlı süre **`0,07 sn`**, `kaynak="dogrulanmis"` (1528 karakter).
  - `POST /api/shopping-list`: **2/2 koşuda `200 OK`** (`13,8 sn` ve `25,52 sn`; önce çift çağrı + zaman aşımı riski vardı). Not: İlk 60 sn istemci zaman aşımı denemesinde EVREN'in tek çağrısı 45 sn `ReadTimeout` verip 2. denemeye düştü.
  - `GET /api/budget/today` & `GET /api/budget/week`: **`200 OK` (`0,02–0,03 sn`)**. (Not: Haftalık plan EVREN çağrısı 1. koşuda `200 OK` verdiyse de sonraki iki koşuda dış EVREN servisindeki `45 sn` `ReadTimeout` nedeniyle `503` döndü.)
  - `POST /api/chat` (3 tur — `"Fıstıklı baklava yiyebilir miyim?"` → `"Akşam için ne önerirsin?"` → `"İkincisinin tarifi ne?"`):
    - Koşu 1 (`23,45 sn`): Tur 2 canlı EVREN ile **`200 OK`** (`Tavuk sote`, `Zeytinyağlı taze fasulye`); DB `interaction_logs` satırında `recent_suggestion_topics` kaydedildi, Tur 3'te **`baklava` sızıntısı 0** (`has_baklava=false`). Not: Tur 2 `bg_tasks` SQLite yazımını Tur 3 sıfır gecikmeyle yakaladığı 0,2 ms'lik yarışta Tur 3 `ONCEKI_ONERI_YOK_TARIF_MESAJI` döndü (`baklava` yine sızmadı).
    - Koşu 2 (`18,61 sn`): Dış EVREN `taslak` ayrıştırma çağrısı `10 sn` zaman aşımına uğrayınca Tur 2 fail-closed (`CIKIS_GUVENLI_DEGIL`) döndü, Tur 3'te **`baklava` sızıntısı yine 0** (`ONCEKI_ONERI_YOK_TARIF_MESAJI`, `has_baklava=false`).

---

## 4. Ek Dayanıklılık Düzeltmeleri ve Son Canlı Doğrulama (`2daf097` & `76f4064`, 18 Kas 2026)

1. **`fix/mvp-p0-plan-butce` (`2daf097`):**
   - `src/economist_agent.py`: `prompt_report` en fazla 12 temel kaleme daraltıldı; EVREN geçici `TimeoutError`/503/429 verirse `RizaGerekli` ve `KotaAsildi` kapılarını atlamadan **`_deterministik_alisveris_raporu()`** ile haftalık plan malzemelerinden sahte TL fiyatı uydurmadan (`— (market kontrolü)`) kategorili alışveriş listesi üretir.
   - `tests/test_mvp_p0_plan_butce.py`, `test_economist_agent.py`, `test_gorev75_plan_tarif.py`, `test_consent_gate.py`: **`25 passed, 1 warning in 23.21s`**.
   - `safety_gate`: **`87 passed, 1 skipped, 17 deselected, 1 warning in 486.08s` (`GEVŞEME = 0`)**.
2. **`fix/mvp-p0-curebot` (`76f4064`):**
   - `src/chat_guvenlik.py` (`uygunluk_cevabi`): `tg.mesaj_ayristirma is AYRISTIRILMADI` durumunda ayrıştırma sonucu (`tg.mesaj_ayristirma = ayristirma`) tura kaydedilir.
   - `src/routers/chat.py` (`1620 <= 1630` satır): `plan_curebot_semantically` boş-besinli `"oneri"` mesajını (`needs_safety_gate=True`) işaretlese bile `_ogun_havuzu` doğrudan kural motoru + doğrulanmış tarif havuzu (`havuz_hazirla`) yolundan yanıt üretir.
   - 10 CureBot test dosyası: **`532 passed, 1 warning in 187.71s`** (`.tmp/reports/mvp_p0_curebot_v2.txt`); `safety_gate`: **`87 passed, 1 skipped, 17 deselected, 1 warning in 278.74s`** (`.tmp/reports/mvp_p0_curebot_v2_safety.txt`, `GEVŞEME = 0`).
3. **Son Canlı Entegre Doğrulama (Chromium + `healmenu.db` kopyası; test sonrası silindi):**
   - `/giris`, `/sifre-sifirla`, `/kayit`, `/dashboard` (`0px` mobil taşma, `0` konsol/sayfa hatası): **`200 OK`**.
   - `POST /api/weekly-plan`: **`200 OK` (`73,82 sn`, `7` gün)**.
   - `POST /api/plan-action` (`snack`): **`200 OK` (`0,08 sn`, `kaynak="dogrulanmis"`)**.
   - `POST /api/shopping-list`: **`200 OK` (`27,78 sn`, `1485` karakter, canlı EVREN ile tamamlandı)**.
   - `PUT /api/weekly-plan/meal-status`: **`200 OK` (`1,14 sn`)**; `GET /api/budget/today`: **`200 OK` (`1,18 sn`)**; `GET /api/budget/week`: soğuk **`6,17 sn`** → sıcak önbellek **`0,4 sn`**; `GET /api/account/export`: **`200 OK` (`55924` bayt)**.
   - `POST /api/chat` (3 tur): Tur 1 `baklava` reddi (`11,44 sn`); Tur 2 & Tur 3 sırasında uzak EVREN `ConnectTimeout`/`ReadTimeout` nedeniyle `sohbet_ayristirici` `10 sn` zaman aşımına düşünce güvenli fail-closed (`SOHBET_AYRISTIRILAMADI`) döndü, **`baklava` sızıntısı `0`**.
