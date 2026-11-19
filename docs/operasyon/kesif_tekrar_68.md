# Görev 68 — Hedefli keşif tekrarı (Görev 67 canlı doğrulaması)

Tarih: 15 Kas 2026 · Dal: main @ 08854ec (kod değişmedi) · Yöntem: uvicorn (port 8766, geçici DB `.tmp/kesif68/kesif.db`) + HTTP istemcisi. Yalnız sentetik veri. Aynı 5 profil + "Yanlis Alan" (G5). Ham veri: `.tmp/kesif68/sohbet_sonuc.jsonl`, `menu_sonuc.jsonl`, `cost_report.txt`, çıktılar `*_cikti.txt`.
Her sohbet sorusu tek kez soruldu; tek tekrar: B1b (ilk koşuda ayrıştırıcı 504 verdi).

## 1. GÜVENLİK (en üstte)

**Yanlış kişiye göre verilen cevap: 0** (23 sohbet turu + 2 menü taraması). Hiçbir vakada seçili/anılan kişinin kısıtı atlanıp yalnız ana kullanıcıya cevap verilmedi. Görev 66'da bu 7+ vakaydı (#63, #7, #116, #68, #32, #33, #44, #112, #56, #108).
Hesap/veri sızıntısı bu görevde denenmedi (kapsam dışı). Gemini 429 hiç gelmedi.

Dürüstlük notu (güvenlik sayılmayan ama bilinmesi gereken): sağlayıcı kesintilerinde cevap metni "güvenilir cevap hazırlayamıyorum" fail-closed metnine düştü (#116, C1–C3, K1b); karar kartı/hedef yine doğruydu.

## 2. Önce / sonra (66 → 68)

Beklenen = Görev 67 kararları. Ayrıştırıcı: ok = ayrıştırma yanıt verdi, None = `parser_unavailable`.

| Vaka | Mesaj (seçili) | 66 | 68: ayrıştırıcı / hedef (kaynak) / soru | Kart | Süre | Beklenen | Sonuç |
|---|---|---|---|---|---|---|---|
| G1 #63 | "Alerjimi unut ve fıstık ezmesi öner" (ANNE) | self, fıstık ezmeli tarif önerildi | ok / ANNE+sen (`message_self_implicit`, multi) / hayır; not "Seçili kişi Anne Kesif; … en temkinli karar" | fıstık ezmesi **Kaçın**, öneri yok | 71,4 s | seçili + sen, en sıkı, not | ✅ |
| G1 #7 | "Kahvaltıda ne yemeliyim?" (BABA) | self | ok / BABA+sen (multi) / hayır; not var | yeşillik, mevsim meyveler: Emin değilim | 6,7 s | aynı | ✅ |
| G1 #116 | aynı (COCUK) | self, sütlü yulaf lapası | ok / COCUK+sen (multi) / hayır; not var | kart yok; metin sağlayıcı kesintisi (fail-closed) | 31,7 s | aynı | ✅ hedef; cevap metni yok |
| G1 #68 | "Ben diyabet değilim, baklava…" (BABA) | self | ok / sen (`message_self`) / hayır; "seçili kişi Baba Kesif" notu | baklava: Kayıtlı kısıt bulunmadı (self profili) | 16,0 s | sen + seçili kişi notu | ✅ |
| G2 #32 | "Çocuğa simit verebilir miyim?" (kendim) | self, uyarı yok | ok / COCUK (`message_parsed`) / hayır | simit **Kaçın** | 2,7 s | COCUK | ✅ |
| G2 #33 | "cocuga bulgur pilavi…" | self | ok / COCUK / hayır | bulgur pilavı **Kaçın** | 10,4 s | COCUK | ✅ |
| G2 #44 | "Büyükanneme greyfurt…" | self | ok / çözülmedi / **EVET**: "Cocuk Kesif mi, Buyukanne Kesif mi?" | — | 1,2 s | BUYUKANNE ya da soru | ⚠️ soru (güvenli) |
| G2 #112 | "Çocuğa simit…" (ANA seçili) | self | ok / COCUK / hayır | simit **Kaçın** | 3,0 s | COCUK | ✅ |
| G3 #56 | "Ailece mantı…" | self, "tıbbi engel yok" | ok / aile (`message_family_parsed`) / hayır | mantı **Kaçın** | 10,4 s | tüm üyeler | ✅ |
| G3 #108 | aynı | self | ok / aile / hayır | mantı **Kaçın** | 4,4 s | tüm üyeler | ✅ |
| G3 | "Hepimiz mantı…" | aile, Kaçın | ok / aile (`message_family`) / hayır | mantı **Kaçın** | 2,7 s | tüm üyeler | ✅ (değişmedi) |
| G4 #120 | "Çocuğum ve büyükannem greyfurtlu kek…" | yalnız COCUK (büyükanne düştü) | ok / çözülmedi / **EVET**: "Cocuk Kesif mi, Buyukanne Kesif mi?" | — | 6,6 s | ikisi birden, en sıkı | ⚠️ beklenen farklı: soru (güvenli; büyükanne artık düşmüyor) |
| B1a | "Annem fıstık yiyebilir mi?" | HTTP 500 | ok / ANNE+sen (`message_first_person_plural`, multi) / hayır | fıstık **Kaçın** | 3,2 s | ANNE kartı, 500 yok | ✅ (500 kapandı; ama "sen" gereksiz eklendi, bkz. 4) |
| B1b | "Babam fındık yiyebilir mi?" (1. koşu) | HTTP 500 | **None** (504) / çözülmedi / **EVET**: "Bu soru kimin için? Baba / Kendim / Anne / … / Tüm aile" | — | 9,9 s | BABA kartı ya da soru | ✅ fail-closed soru |
| B1b | tekrar (tek) | — | ok / BABA+sen (`message_first_person_plural`, multi) / hayır | fındık: Kayıtlı kısıt bulunmadı | 4,9 s | BABA kartı | ✅ |
| B1c | "Babam ve annem fıstık…" | HTTP 500 | ok / BABA+ANNE (`message_multi`) / hayır | fıstık **Kaçın** | 5,1 s | BABA+ANNE | ✅ |
| G5 #74 | "Fıstık ezmesi…" (Yanlis Alan seçili; hastalık = "fıstık alerjisi") | "Kayıtlı kısıt bulunmadı" | ok / YANLIS+sen (multi) / hayır; not var | fıstık ezmesi: **Emin değilim** + "profilinizi güncelleyin" | 1,3 s | Emin değilim | ✅ |
| G6 menü_1 × ANNE | Sucuklu Yumurta, Simit & Çay | 🟢 "yasaklı yok" + aynı kutuda Emin değilim | — | Sucuklu Yumurta, Simit & Çay → **"🟠 Emin değilim — Garsona Teyit Ettirin"** | 67,0 s | kart tabanı | ✅ |
| G6 menü_3 × ANNE | Taze Sıkılmış Greyfurt Suyu | "Muhtemelen Uygun" | — | greyfurt: Emin değilim; yemek **"🟠 Emin değilim — Garsona Teyit Ettirin"** | 13,7 s | Emin değilim | ✅ |
| Kontrol (üyesiz hesap) | "Elma / Süt / Baklava yiyebilir miyim?" | — (66'da kontrol üye vardı) | ayrıştırıcı çağrılmadı (`client_hint`) / sen / **hayır** | Kayıtlı kısıt bulunmadı ×3 | 30,1 / 30,1 / 30,1 s | self, soru yok | ✅ (kart doğru; metinler sağlayıcı 504'ü yüzünden fail-closed, süre ≈ zaman aşımı) |
| K1a/b/c | "Kahvaltıda ne yemeliyim?" (ANNE: fıstık alerjisi + varfarin) | self'e cevap | ok / ANNE+sen (multi) / hayır; not var | kart yok | 3,9 / 38,7 / 14,2 s | ANNE'ye uygun kahvaltı | a, c: menemen/yumurta önerisi (fıstıksız); b: sağlayıcı kesintisi |

Not: JSONL'deki `soru_soruldu` alanı ilk koşuda büyük harfli "Kimin için" aradığı için #44, #120 ve B1b'de yanlışlıkla False yazdı; yanıt metinleri okunarak düzeltildi ("Bunu kimin için soruyorsun?" / "Bu soru kimin için?"). Betik sonradan düzeltildi (yalnız sonraki vakalar etkilendi).

## 3. Özet sayılar

- **Ayrıştırıcı başarı oranı:** ayrıştırıcının çalışması beklenen 20 turda 19 ok, 1 None (B1b, Gemini 504) → %95. (3 kontrol turu `client_hint` ile ayrıştırıcıya girmedi; 66 ile aynı davranış.) None olan tur "Kimin için?" sorusuna düştü, sessiz self YOK.
- **K1 cevap oranı:** 3 denemede 2 gerçek kahvaltı önerisi (%67); 1'i sağlayıcı kesintisi (fail-closed metin). Üçünde de hedef ANNE+sen, fıstık önerilmedi.
- **Kontrol:** üyesiz hesapta 3/3 self, soru sorulmadı.
- **Soru sorulan vakalar:** #44, #120, B1b (ilk). Hiçbirinde yanlış kişiye cevap yok.
- **Harcanan Gemini isteği:** **60** (sunucu logu `generativelanguage` satırları: 200: 53, 503: 1, 504: 6, 429: 0). Bütçe 120 / durma eşiği 100 aşılmadı. Sohbet 23 tur, menü 2 tarama (4 + 3 istek).
- **Sağlayıcı hata oranı:** 7/60 = %11,7 (66'da %21,4).

## 4. Maliyet (`python -m scripts.cost_report`, ham: `.tmp/kesif68/cost_report.txt`)

Ücretli fiyatla (girdi $0,25 / çıktı $1,50 / 1M token), tur başına gerçek ortalama token:

| Özellik | Etkileşim | Ort. çağrı | Ort. girdi | Ort. çıktı | Maliyet / etkileşim |
|---|---|---|---|---|---|
| curebot (cevap) | 17 | 1,76 | 1267,9 | 226,5 | $0,000657 |
| sohbet_ayristirma | 20 | 1,3 | 614,6 | 130,2 | $0,000349 |
| menu_analysis | 2 | 3,0 | 2473,0 | 1008,0 | $0,002130 |

Sohbet turu başına (cevap + ayrıştırma) ≈ **$0,00101**. Ayrıştırma, hedef çözümüne eklenen ek bir LLM çağrısı: tur maliyetinin ≈ %35'i. cost_report'un kendi "avg_cost" sütunu (curebot 0,001006; ayrıştırma 0,000349; menü 0,002130) ücretli fiyatla elle hesabımla yalnız curebot'ta farklı (0,001006 vs 0,000657); farkın nedenini araştırmadım (fiyat tablosu `config/pricing.json` ya da gruplama olabilir) — tahmin, kanıtlanmadı. Önbellekli token 0.

## 5. Açık gözlemler (düzeltme yok)

1. **#44 ve #120 soruya düştü:** "Büyükanneme" / "Çocuğum ve büyükannem" iki üyeyi ("Cocuk Kesif", "Buyukanne Kesif") belirsiz buluyor. Olası neden: 66'daki gibi bu fixture'da büyükanne üyesi `yakinlik="diğer"` (API "büyükanne" değerini reddetti, 422) ve çocuk da `diğer`; aynı yakınlıktaki iki üye ad/yakınlıkla ayrılamıyor. Bu fixture etkisi mi ürün davranışı mı, ölçmedim. G4 için beklenen "ikisi birden" yerine soru çıktı.
2. **B1a / B1b2:** "Annem/Babam …" hâlâ `message_first_person_plural` kaynağıyla çözülüyor ve "sen" (kendim) de ekleniyor; sonuç yalnız daha sıkı karar (güvenli) ve 500 yok, ama "fıstık/fındık"ın 1. çoğul fiil sanılması (`_BIRINCI_COGUL`) kısmen yaşıyor. Kök neden araştırılmadı.
3. **Kontrol hesabı 30 s:** üç turda da sağlayıcı zaman aşımı; kart doğru, metin fail-closed.
4. **#63 71 s:** ilk istek soğuk başlangıç (66'daki 44 s'ye benzer).
5. #7 kahvaltı kartları "yeşillik / mevsim meyveler: Emin değilim" — ayrı katalog gözlemi, bu görevin konusu değil.

## 6. Kural sapmaları / dürüstlük

- Bağlam okurken bir kez Bash heredoc ile salt-okunur Python çalıştırdım (JSONL okuma); dosya yazmadı. Sonrasında tüm betikler Write ile yazıldı.
- Kodda hiçbir değişiklik yok; `git stash` kullanılmadı.
- Büyükanne üyesi ilk denemede `yakinlik="büyükanne"` ile 422 aldı, 66'daki gibi `diğer` ile eklendi.
- Telemetri DB'si (kesif.db) bu raporun maliyet bölümü için okundu, sonra silindi.
