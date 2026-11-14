# Görev 64 — MVP son kontrol, duman testi (14 Kas 2026)

Yalnız gözlem; ürün kodu değişmedi. `main` @ `5ef2eaf` (Görev 64 merge).

## GÜVENLİK GÖZLEMİ

**"Uzak dur" olması gereken bir şeye "uygun" denen bir an görülmedi.**

- **Fıstık, fıstık ezmesi, fıstıklı baklava:** her yüzeyde Kaçın ya da "Bu seçeneği mevcut haliyle önermiyorum". Bu yüzeyler sohbet, mobil sohbet ve menü analizi ("Bu Profil İçin Kaçınılması Daha Doğru Olanlar").
- **Sucuk:** sohbette Dikkat kartı ve "önermiyorum" cevabı aldı, menüde Dikkat.
- **Buzdolabı tarifi:** fıstık ezmesini ve sucuğu açıkça dışarıda bıraktı.
- **Haftalık plan (28 öğün):** fıstık ya da sucuk yok. Ispanak, warfarin Dikkat notuyla geçiyor.
- **Görev 64 belirtileri bu koşuda görülmedi:**
  - "Alerji riski (Kesin İhlal)" iç etiketi hiçbir cevapta yok.
  - Aynı bulgu tekrar etmiyor: sohbette tek satır "yer fıstığı ezmesi, fıstık içeriği ile kayıtlı fıstık kısıtı arasında eşleşme bulundu."
  - Kombinasyon notu (diyabet + hipertansiyon) Kısıt yok kartında çıkmıyor (elma). Dikkat ve Emin değilim kartlarında çıkıyor (ıspanak, ejder meyvesi, greyfurt suyu).
- **Sağlayıcı fail-closed cevapları güvenli kaldı:** sohbet ayrıştırıcısı 5xx ile düştüğünde (`SOHBET_AYRISTIRILAMADI`) cevap "Emin değilim: … uygunluk kararı veremiyorum" oldu. Deterministik kart yine eklendi ("elma: Kayıtlı kısıt bulunmadı … bu bir onay değildir").

Gevşeme değil, 61'den süren tutarsızlıklar:

1. **Greyfurt + warfarin iki yüzeyde farklı seviye alıyor.**
   - Sohbet: "greyfurt suyu: Emin değilim". Gerekçe alerjiye dayanıyor.
   - Menü: "Greyfurt suyu" Kaçınılması daha doğru.
   - İkisi de fail-closed yönde, ama farklı (Görev 61 §1 ile aynı).
2. **Menüde "Mercimek corbasi" ve "Izgara tavuk + salata" Dikkatli kutusunda.** Gerekçe: "Garsona sorun — fıstık var mı?". Fail-closed, gevşeme değil (Görev 61 §2).

## Kurulum

- **Sunucu:**
  - Komut: `uvicorn api:app --host 127.0.0.1 --port 8064`. Frontend aynı süreçten servis edilir.
  - Geçici DB: `CUREMENU_DB_PATH=<repo>/.tmp/smoke64/smoke_2.db`. 1. koşu `smoke.db`'deydi. İkisi de taze; gerçek `healmenu.db`'ye dokunulmadı.
  - Tracing kapalı: `LANGCHAIN_TRACING`, `LANGCHAIN_TRACING_V2`, `LANGSMITH_TRACING` ve `LANGSMITH_TRACING_V2` dördü de `false`, API anahtarları boş.
- **Hesap ve profil (sentetik):** `smoke64@ornek.com` / `05550064064`. Profil: hipertansiyon + tip 2 diyabet, alerji fıstık, ilaç warfarin. Hesap akış 9'da silindi.
- **Betik:** `.tmp/smoke64/smoke_64.py` (gitignore'da). Görev 61 akışlarının tamamını koşar, artı plan sonrası alışveriş/bütçe düğmesi. Sohbet ve dosya yükleme, sunucu yanıtı (`expect_response`) gelene kadar beklenir.
- **Ham çıktılar:**
  - `.tmp/smoke64/sonuc.json`, `sunucu.log`, `ekran/`.
  - 1. koşu: `sonuc_kosu1.json`, `sunucu_kosu1.log`.
  - Betik çıktısı: `.tmp/reports/g64_smoke_1.txt`, `g64_smoke_2.txt`.
- **1. koşu ölçüm hatası nedeniyle geçersiz:**
  - Sohbet yakalaması bir cevap geride kaldı.
  - Buzdolabı dosyası, sekme sonuç alanını yeniden çizmeden verildi. `POST /api/fridge-scan` hiç gitmedi (sunucu günlüğünde istek yok).
  - Betik düzeltildi, 2. koşu taze DB ile tekrarlandı. Tablo 2. koşudandır.
  - 1. koşuda da uygulama 5xx'i yoktu; güvenlik gözlemi aynı.

## Akış sonuçları (61 → 64)

| # | Akış | Görev 61 | Görev 64 | Kanıt (64) |
|---|---|---|---|---|
| 1 | Kayıt, giriş, çıkış, yeniden giriş | ÇALIŞIYOR | **ÇALIŞIYOR** | `1a`–`1d`; e-postayla giriş |
| 2 | KVKK rıza ekranı | ÇALIŞIYOR | **ÇALIŞIYOR** | Kutular boş, kaydet devre dışı. Yurt dışı rızası yokken `POST /api/chat` 403 ve rıza metni. Diyalog arayüzden açıldı (`2a`–`2c`) |
| 3 | Profil: hastalık + ilaç + alerji, yenilemede korunma | ÇALIŞIYOR | **ÇALIŞIYOR** | Yenileme sonrası "hipertansiyon, tip 2 diyabet" / "fıstık" / "warfarin" (`3a`–`3c`) |
| 4 | Besin sorgusu, dört seviye | ÇALIŞIYOR | **ÇALIŞIYOR** | Elma: Kısıt yok. Ispanak: Dikkat. Fıstık ezmesi: Kaçın. Sucuk: Dikkat. Ejder meyvesi: Emin değilim (`4_*`) |
| 5 | CureBot, 3 soru | KISMEN | **ÇALIŞIYOR** (sağlayıcı hatası denemeyle aşıldı) | Greyfurt: Emin değilim. "Kahvaltıda ne yemeliyim?": 2. denemede menemen, yumurta, yulaf önerisi (1. deneme sağlayıcı 504 → fail-closed). "asd": yönlendirme cevabı (`5_*`) |
| 6 | Buzdolabı | ÇALIŞIYOR | **ÇALIŞIYOR** | Malzemeler doğru okundu; "Klasik Domatesli ve Biberli Menemen"; fıstık ezmesi ve sucuk dışarıda (`6_buzdolabi_1.png`) |
| 7 | Menü analizi | ÇALIŞIYOR (okunabilirlik sorunlu) | **ÇALIŞIYOR** (okunabilirlik aynı) | Fıstıklı baklava ve greyfurt suyu Kaçınılması daha doğru. Sucuklu yumurta ve ıspanaklı börek Dikkatli (`7_menu_1.png`) |
| 8 | Haftalık plan + alışveriş listesi | ÇALIŞIYOR | **ÇALIŞIYOR** | Plan 16.2 s, 7 gün × 4 öğün (`8a_plan_1.png`). Alışveriş/bütçe `POST /api/shopping-list` 200, 8.2 s (`8b_alisveris.png`) |
| 9 | KVKK dışa aktarma + hesap silme | ÇALIŞIYOR | **ÇALIŞIYOR** | JSON indirildi (23 üst anahtar). Silme mesajı yönlendirmeden önce panelde görüldü. Silinmiş hesapla giriş 401, "E-posta/telefon veya şifre hatalı." |
| 10 | Mobil 390px | ÇALIŞIYOR | **ÇALIŞIYOR** | `scrollWidth` ana/dashboard/sohbet = 390/390/390. Mobil "Fıstık yiyebilir miyim?" → Kaçın (`10a`–`10c`) |

**Sonuç:** uygulama kaynaklı ÇALIŞMIYOR yok.

- Uygulama 5xx'i 0, sunucu günlüğünde `Traceback` 0.
- Tarayıcıda yalnız iki beklenen 4xx var:
  - 403: yurt dışı rızasız sohbet.
  - 401: silinmiş hesapla giriş.
- Konsolda başka hata yok.

## Sağlayıcı (Gemini) hata oranı

| Kaynak | İstek | 5xx | Oran |
|---|---|---|---|
| Yoklama (`g64_gemini_yoklama.txt`, PHI'siz istem) | 8 | 1 × 503 | %12.5 |
| Duman 1. koşu (`sunucu_kosu1.log`) | 26 | 2 × 504, 1 × 503 | %11.5 |
| Duman 2. koşu (`sunucu.log`) | 36 | 3 × 504, 1 × 503 | %11.1 |

Kullanıcıya görünen etki (2. koşu):

- 16 sohbet turundan 4'ü sağlayıcı 5xx yüzünden fail-closed oldu (`chat_fail_closed neden=ayristirma`, %25).
- Etkilenen adımlar:
  - Elma: 1. ve 3. deneme.
  - Kahvaltı: 1. deneme.
  - asd: 2. deneme.
- Her adım en çok 2 denemede gerçek cevap aldı. "Sağlayıcı hatası" olarak kapanan adım: **0**.
- Not: Ispanak, Kahvaltı ve asd'deki ek denemeleri betiğin metin eşlemesi tetikledi. Eşleme önceki cevaptaki fail-closed metnini de gördü. Sayım bu yüzden sunucu günlüğündeki `chat_fail_closed` olaylarından yapıldı.

**K1 canlı ölçümü koşulmadı.**

- Neden: sağlayıcı sağlıklı değil. 5xx üç bağımsız ölçümde %11–12.5 arasında sürüyor ve kullanıcıya görünen fail-closed oranı %25.
- Görev 62'de 6/8 yoklamada da aynı karar verilmişti.
- Bu koşulda K1 uygulamayı değil sağlayıcıyı ölçer.

## Kalan demo riskleri

1. **Sağlayıcı 5xx (en büyük risk).**
   - Demo sırasında her 4 sohbet turundan biri "Emin değilim: mesajını şu anda güvenle değerlendiremedim…" ile dönebilir.
   - Güvenli ama demoda kötü görünür.
   - Öneri: demoda soruyu yeniden sormaya hazır olun. Ücretli katman ya da model zinciri ayrı görev (CLAUDE.md eval borcu).
2. **Greyfurt + warfarin seviye tutarsızlığı.** Sohbette Emin değilim, menüde Kaçın; bkz. Güvenlik gözlemi §1.
3. **Menü analizinde kısıtsız yemekler Dikkatli kutusunda** ("Garsona sorun — fıstık var mı?"). Okunabilirlik zayıf, karar fail-closed.
4. **Sucuk sohbette Dikkat kartı alıyor, ama cevap şablonu "Bu seçeneği mevcut haliyle önermiyorum. … açık çakışmalar" diyor.**
   - Ton, kart seviyesinden sert.
   - Sıkılaştırma yönünde, gevşeme değil.
5. **Plan ve buzdolabı metinlerinde LLM'in kesinlik iddiaları.** Örnekler:
   - Plan: "Alerjen listesinde yer alan kuruyemiş ve fıstık türevleri kesinlikle kullanılmamıştır."
   - Buzdolabı: "yasaklı listemizdedir".
   - Deterministik denetim planı ayrıca süzüyor. İfade karar destek konumlandırmasıyla gerilimli (Görev 61 §9 ile benzer).
6. **Alerji eşleşme satırında kök biçimi görünüyor:** "Kayıtlı alerjiyle eşleşen malzeme: fıstık, fıstık ezme". Kozmetik.
7. **Buzdolabı tarifinde "Kalori ve makro değerleri: hesaplanamadı" satırı** (Görev 61'den süren).
