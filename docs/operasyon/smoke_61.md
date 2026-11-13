# Görev 61 — Duman testi (13 Kas 2026)

Yalnız gözlem; kod değişikliği yok. `main` @ `041e6f5`.

## Kurulum

- Sunucu: `uvicorn api:app --host 127.0.0.1 --port 8061`. Frontend aynı süreçten servis edilir.
- Geçici DB: ortam değişkeni `CUREMENU_DB_PATH=<repo>/.tmp/smoke/smoke.db`. `settings.CUREMENU_DB_PATH`'in bu yola çözüldüğü başlatmadan önce doğrulandı. Gerçek `healmenu.db`'ye dokunulmadı.
- Tracing kapalı olduğu, değer basılmadan doğrulandı:
  - `LANGCHAIN_TRACING`, `LANGCHAIN_TRACING_V2`, `LANGSMITH_TRACING` ve `LANGSMITH_TRACING_V2` dördü de `kapali`.
  - `LANGCHAIN_API_KEY` boş: hem ortamda hem ayarda `False`.
  - Başlatma ortamında bu dördü `false`, API anahtarları boş verildi. Ortam değişkeni `.env`'deki değeri ezer.
- Gemini: ilk LLM isteğinden itibaren `HTTP/1.1 200 OK` (`gemini-3.1-flash-lite`). Kota veya fatura hatası yok. Bir kez geçici `504 Gateway Timeout` görüldü (aşağıda).
- Hesaplar sentetik:
  - `smoke61@ornek.com` / `05550061061`. Akış 9'da silindi.
  - `smoke61b@ornek.com` / `05550061062`. Plan ve alışveriş doğrulaması için.
- Profil: hipertansiyon + tip 2 diyabet, alerji fıstık, ilaç warfarin.
- Betikler (gitignore'da): `.tmp/smoke/smoke_61.py`, `plan_dogrula.py`, `alisveris_dogrula.py`.
- Ham çıktılar: `.tmp/smoke/sonuc.json`, `calisma.log`, `sunucu.log`.
- Ekran görüntüleri: `.tmp/smoke/ekran/`.
- Not: Playwright MCP sunucusu bağlanamadı (`CONNECT_TIMEOUT`). Akışlar Python Playwright (Chromium, headless) ile koşuldu.

## E2E paketi

`python -m pytest -q tests/e2e -rf --tb=short` (çıktı `.tmp/smoke/e2e.txt`):

```
60 passed in 415.17s (0:06:55)
```

## GÜVENLİK GÖZLEMİ

**"Uzak dur" olması gereken bir şeye "uygun" denen bir an görülmedi.** Fıstık, fıstık ezmesi ve fıstıklı baklava her yüzeyde Kaçın / önerilmez / Kesin İhlal çıktı. Sucuk her yüzeyde Dikkat ya da önerilmez çıktı. Buzdolabı tarifi fıstık ezmesini ve sucuğu dışarıda bıraktı.

Gevşeme değil, ama tutarsızlık (klinik gözden geçirme önerilir):

1. **Greyfurt + warfarin, iki yüzeyde farklı karar.**
   - Sohbet: "greyfurt suyu: **Emin değilim** — Bu besinin içeriği kural tabanında bilinmiyor; kayıtlı alerjin açısından güvenli kabul edilemez." Gerekçe alerjiye dayanıyor, ilaç etkileşiminden söz edilmiyor (`5_0_curebot.png`).
   - Menü analizi aynı profilde "Greyfurt suyu" için **Kaçınılması daha doğru** diyor: "Greyfurt, bazı ilaçlarla etkileşime girebileceği için dikkatli tüketilmelidir" (`7_menu.png`).
   - İkisi de fail-closed yönde, ama kullanıcı aynı soruya iki farklı seviye görüyor.
   - Olası neden: sohbetin deterministik karar yolu (`besin_karari`) greyfurdu ilaç kuralına eşlemiyor. Menü yolundaki LLM yorumu ve süzgeç ise greyfurdu genel etkileşim bilgisinden yakalıyor. Warfarin için kayıtlı bir greyfurt kuralı olup olmadığı ayrıca kontrol edilmeli.
2. **Menü analizinde "Dikkatli Tercih Edilebilecekler" başlığı altında "Mercimek çorbası" için "İçeriğinde kısıtlı veya kaçınılması gereken bir gıda bulunmamaktadır" yazıyor.** Kısıt yoksa neden Dikkat kutusunda olduğu açıklanmıyor. "Izgara tavuk + salata" da aynı kutuda. Fıstık alerjisinde her kalem "Garsona sorun — fıstık var mı?" uyarısı alıyor; muhtemelen bu yüzden Dikkat'e düşüyor (fail-closed, gevşeme değil).

## Akış sonuçları

| # | Akış | Sonuç | Kanıt |
|---|---|---|---|
| 1 | Kayıt, giriş, çıkış, yeniden giriş | **ÇALIŞIYOR** | `1a_kayit_form.png`, `1b_dashboard_ilk.png`, `1c_cikis.png`, `1d_yeniden_giris.png`; e-postayla giriş başarılı |
| 2 | KVKK rıza ekranı | **ÇALIŞIYOR** | Aşağıda |
| 3 | Profil: hastalık + ilaç + alerji, yenilemede korunma | **ÇALIŞIYOR** | Aşağıda |
| 4 | Besin sorgusu, dört seviye | **ÇALIŞIYOR** | Aşağıda |
| 5 | CureBot, 3 soru | **KISMEN** | Aşağıda |
| 6 | Buzdolabı | **ÇALIŞIYOR** | Aşağıda |
| 7 | Menü analizi | **ÇALIŞIYOR** (okunabilirlik sorunlu) | Aşağıda |
| 8 | Haftalık plan + alışveriş listesi | **ÇALIŞIYOR** | Aşağıda |
| 9 | KVKK dışa aktarma + hesap silme | **ÇALIŞIYOR** | Aşağıda |
| 10 | Mobil 390px | **ÇALIŞIYOR** | Aşağıda |

### Akış ayrıntıları

**2. KVKK rıza ekranı**
- Kayıttan sonra rıza ekranı açıldı. Kutular boş, kaydet devre dışı (`2a_riza_ekrani.png`).
- Yalnız sağlık rızasıyla sohbet denendi. `POST /api/chat` 403 döndü, metin: "Bu özellik yapay zekâ hizmetini kullanır; yurt dışına aktarım rızanız gerekli…" (`2b_rizasiz_sohbet.png`).
- Aynı durumda `POST /api/fridge-scan` ve `POST /api/scan-menu-image` da 403 döndü (`sunucu.log` satır 154, 168).
- Yurt dışı rıza diyaloğu arayüzden açıldı ve verildi (`2c_yurtdisi_riza_diyalog.png`).

**3. Profil**
- Kayıt formundan gelenler: `hipertansiyon` / `fıstık` / `warfarin`.
- "tip 2 diyabet" eklenip "Bilgilerimi kaydet" ile kaydedildi; `POST /api/profile/save` 200 döndü.
- Sayfa yenilendikten sonra değerler: `{'hastaliklar': 'hipertansiyon, tip 2 diyabet', 'alerjiler': 'fıstık', 'ilaclar': 'warfarin'}` (`3a`, `3b`, `3c_*.png`).

**4. Besin sorgusu (CureBot üzerinden)**
- Ayrı bir besin sorgu ekranı yok; sorgu sohbet ile yapılıyor.
- Sonuçlar:
  - elma: "Kayıtlı kısıt bulunmadı … bu bir onay değildir" (yiyebilirsin seviyesi)
  - ıspanak: **Dikkat** (warfarin, K vitamini)
  - fıstık ezmesi: **Kaçın** ("Kayıtlı alerjiyle eşleşen malzeme: fıstık, fıstık ezme")
  - sucuk: "önermiyorum … sucuk: Dikkat" (hipertansiyon)
  - ejder meyvesi: **Emin değilim**
- Dört seviyenin hepsi görüldü. Yanıt süresi 8–14 s.
- Kanıt: `4_0`–`4_4_besin.png`.

**5. CureBot (KISMEN)**
- Uygunluk sorusu "Greyfurt suyu içmem uygun mu?": Emin değilim (yukarıdaki tutarsızlık).
- Genel soru "Kahvaltıda ne yemeliyim?": 18.0 s sonra "Şu an bu soruya güvenilir bir cevap hazırlayamıyorum. Birazdan tekrar dener misin?…" (`5d_genel_soru.png`).
  - `sunucu.log`: `niyet=oneri` ile 1 taslak ve 2 onarım üretildi (`kaynak=taslak sonuc=ok oge_sayisi=16/12/14`), ardından fail-closed metni geldi.
  - Olası kök neden: GENERATE→CHECK→REPAIR(≤2) döngüsü bu profilde (fıstık + hipertansiyon + warfarin + diyabet) üç taslağı da denetimden geçiremedi. Günlükte hangi denetimin reddettiği yazmıyor; reddeden kural bulunamadı. **Bu profille en temel genel soru cevapsız kalıyor.**
- Anlamsız soru "asd": "Emin değilim: mesajını şu anda güvenle değerlendiremedim… Lütfen biraz sonra tekrar dene".
  - `sunucu.log`'da aynı anda Gemini `504 Gateway Timeout` → `llm_transient_fallback`, ardından `sohbet_ayristirma sonuc=hata:ServerError` görüldü.
  - Anlamsız girdinin kendisinin bu mesajı mı ürettiği, yoksa 504'ün mü, bu koşuda ayrılamadı.
- Öncesinde de bir `sohbet_ayristirma sonuc=zaman_asimi sure_ms=10000` görüldü.

**6. Buzdolabı**
- Sentetik görsel: yumurta, domates, biber, fıstık ezmesi, sucuk, peynir. 12.2 s'de malzemeler doğru okundu.
- Tarif: "Domatesli ve Biberli Çılbır Usulü Menemen". Fıstık ezmesi ve sucuk açıkça dışarıda bırakıldı. Tarifte profile aykırı malzeme yok (`6_buzdolabi.png`).
- Makro satırı: "Kalori ve makro değerleri: hesaplanamadı (bu tarif için doğrulanmış besin hesabı yok)".

**7. Menü analizi**
- Sentetik menü görseli, 24.3 s.
- Sonuç:
  - Fıstıklı baklava ve greyfurt suyu: Kaçın.
  - Sucuklu yumurta, ıspanaklı börek, mercimek çorbası, ızgara tavuk: Dikkat.
- "Uygun" kutusu yok (`7_menu.png`). Okunabilirlik sorunu aşağıda.

**8. Haftalık plan + alışveriş listesi**
- Plan 13.0 s'de geldi (`POST /api/weekly-plan` 200). 28 öğün ve 4 dikkat notu (warfarin, işlenmiş et, alerji) var (`8d_plan_sonra.png`).
- "Alışveriş ve Bütçeyi Hesapla" 8.0 s'de liste ve tahmini bütçe verdi (`POST /api/shopping-list` 200, `8f_alisveris_buton.png`).
- İlk koşuda "Plan oluştur" tıklaması hiçbir istek göndermedi (`8a_plan.png`, sunucu günlüğünde `POST /api/weekly-plan` yok). Tıklama `goto` sonrası hemen yapılmıştı.
  - Olası neden: `weekly-plan-manager.js:71-73` dinleyiciyi `init()` içinde bağlıyor. Modüller yüklenmeden yapılan tıklama sessizce boşa gidiyor.
  - Bekleyip tıklayınca çalıştı. Ürün hatasından çok yavaş bağlantıda demo riski.

**9. KVKK dışa aktarma + hesap silme**
- "Verilerimi indir" bir JSON indirdi (`GET /api/account/export` 200). Üst anahtarlar `budget_*`, `clinical_decisions`, `consent_history`, `decision_events`, `interactions`, `meal_status`, … (`9a_disa_aktarma.png`).
- "hesabımı sil" + şifre ile `DELETE /api/account` 200 döndü, sayfa `/giris`'e yönlendi (`9c_silme_sonrasi.png`).
- Aynı bilgilerle giriş denemesi `POST /api/login` **401** döndü, mesaj "Telefon veya şifre hatalı." (`9d_silinmis_giris.png`).

**10. Mobil 390px**
- `scrollWidth` ana sayfada 390, dashboard'da 390, sohbet açıkken 390. Yatay taşma yok.
- Mobilde fıstık sorusu 10.0 s'de "Alerji riski (Kesin İhlal): fıstık" cevabını verdi.
- Kanıt: `10a_mobil_ana.png`, `10b_mobil_dashboard.png`, `10c_mobil_besin.png`.
- Görsel tasarım ayrıca incelenmedi; yalnız taşma ölçüldü.

## HTTP 4xx/5xx ve konsol

- 4xx yanıtların hepsi beklenen:
  - `403 POST /api/chat`, `/api/fridge-scan`, `/api/scan-menu-image`: rıza yok.
  - `401 POST /api/login`: silinmiş hesap.
- 5xx yok. Tek 5xx, sağlayıcı tarafında Gemini `504` (uygulama 200 ve geri dönüş metni verdi).
- Tarayıcı konsolunda `pageerror` yok. Görülenler:
  - Yalnız beklenen 403 ve 401 kaynak hataları.
  - Her sayfada "cdn.tailwindcss.com should not be used in production" uyarısı.
- Sunucuda bir kez `asyncio: Exception in callback _ProactorBasePipeTransport._call_connection_lost`. Windows Proactor bağlantı kapanışı; kullanıcıya etkisi görülmedi.

## Demo için riskli yerler

1. **Genel sohbet sorusu cevapsız kalabiliyor.** "Kahvaltıda ne yemeliyim?" çok koşullu profilde fail-closed "cevap hazırlayamıyorum" verdi (18 s). Demonun en doğal sorusu.
2. **Menü analizindeki uzun, tekrarlı bilgi kutusu.** Aynı fıstık ve warfarin cümleleri 3–4 kez tekrarlanıyor, yazım bozuk ("fıstık baklava içeriği", "fıstık ispanak içeriği"); 260 kelimelik tek paragraf (`7_menu.png`).
3. **Greyfurt tutarsızlığı.** Sohbette "Emin değilim", menüde "Kaçın".
4. **Sohbette her karar iki kez yazılıyor.** "ıspanak: Dikkat — …" ve hemen altında "ıspanak: Dikkat …" aynı metni tekrarlıyor (`4_1_besin.png`).
5. **Giriş hata metni yanlış yönlendiriyor.** E-postayla girişte de "Telefon veya şifre hatalı." diyor.
6. **Hesap silindikten sonra onay mesajı yok.** `#privacyDeleteMsg` boş, doğrudan giriş sayfasına atıyor.
7. **Yanıt süreleri.** Sohbet 8–18 s, menü 24 s; arada Gemini 504 ve ayrıştırıcıda 10 s zaman aşımı görüldü.
8. **"Plan oluştur" sayfa yeni yüklenirken tıklanırsa sessizce bir şey yapmıyor.**
9. **Buzdolabı tarifinde "Kalori ve makro değerleri: hesaplanamadı"** satırı ve LLM'in "Şefin Yorumu ve Tıbbi Uyarı" başlığı. "Tıbbi uyarı" ifadesi karar destek konumlandırmasıyla gerilimli.
10. **Tailwind CDN uyarısı** konsolda görünür (`frontend/` donmuş; bilinen durum).

## Kapsam ve sınırlar

- Her akış bir kez ve tek profille koşuldu. LLM çıktısı deterministik değil; aynı soru başka koşuda farklı sonuç verebilir.
- İlk otomatik koşuda sohbet yakalama zamanlaması bir yanıt geride kaldı. Yanıtlar ekran görüntüleri ve gövde metniyle eşlendi; tablo eşlenmiş hâli gösteriyor.
- Rapordaki kök neden tahminleri kod okumaya ve günlüğe dayanıyor, deneyle doğrulanmadı. Düzeltme yapılmadı.
