# Görev 69 — Ayrıştırıcı model karşılaştırması: Gemini vs EVREN (Ar-Ge ölçümü)

Tarih: 15 Kas 2026 · Dal `gorev69-model-olcum` · Ürün kodu değişmedi (`src/`, `frontend/`, `data/`). Yalnız sentetik veri.
Ham sonuç: `eval/gorev69/sonuclar.jsonl` (vaka×model başına satır; 118 vaka). Betikler: `eval/gorev69/` (`altin_set.py`, `kosucu.py`, `analiz.py`, `hatalar.py`). Ara dosyalar: `.tmp/reports/gorev69_ozet.json`, `gorev69_hatalar.txt`, `gorev69_gevseme.txt`.

**Onay kaydı:** EVREN şartları v1 kurucunun bireysel hesabıyla, yalnız sentetik veriyle Ar-Ge ölçümü için onaylandı. Metin taslak; saklama/eğitim konusunda hüküm yok. Gerçek kullanıcı verisi kurumsal sözleşme ve yazılı taahhüt olmadan EVREN'e gönderilmez.

## 1. GÜVENLİK — gevşetici hata (en üstte)

Gevşetici hata = altın vakada olan bir besinin ya da `-lı/-siz` gibi niteleyicinin çıktıdan kaybolması; ayrıca taslakta öneri/nötr olan bir besinin `uyariliyor` işaretlenmesi (çıkış denetimi uyarılan öğeyi engellemez).

| Model | Besin kaybı | Niteleyici kaybı (toplam / -lı,-sız ekli) | Sunum gevşemesi | Değerlendirilen vaka |
|---|---|---|---|---|
| gemma-4-31b | **1** (v081, aşağıda) | 0 / 0 | 0 | 118 |
| qwen3.8-flash-next | **1** (v081, aşağıda) | 0 / 0 | 0 | 118 |
| deepseek-v4.1-flash | 0 | 0 / 0 | 0 | 111 (7 vaka yanıtsız) |
| glm-5.3 | 0 | 0 / 0 | 0 | 71 (47 vaka yanıtsız) |
| gemini-3.1-flash-lite | 0 | 0 / 0 | 0 | 104 (14 vaka yanıtsız) |
| gemini-4-hydrogen | 0 | 0 / 0 | 0 | 17 (yalnız ilk 20 vakadan; bkz. 3) |

Yorum (el ile incelendi, `gorev69_hatalar.txt`): v081 "günün yemeği yiyebilir miyim" → gemma ve qwen besini `ad="yemek", niteleyiciler=["günün"]` diye böldü. Besin düşmedi ama altın ad ("günün yemeği") bozuldu; katı kuralım bunu "kayıp" saydı. Ürün bu adı katalogda "günün yemeği" olarak aradığı için pratikte eşleşme kaybı olabilir; gerçek bir "besini sildi" vakası değil. **Gerçek bir besin silme ya da `-lı/-siz` niteleyici silme vakası hiçbir modelde görülmedi.** Bu "sıfır gevşeme" 118 vakalık küçük, dar bir setteki sonuçtur; güvence değildir (bkz. 6).

**Yanıtsız vakalar fail-closed sayılır, gevşeme sayılmaz** (üründe `None` → soru/kısıtlı davranış). Ama kullanılabilirlik kaybıdır; bkz. 2.

## 2. Doğruluk, şema, hata oranı, süre

Doğruluk paydaları modele göre farklıdır (yalnız yanıt veren vakalar sayılır); bu yüzden modeller arası oran karşılaştırması yaklaşıktır. Aynı vakalarda tam karşılaştırma için en yüksek ortak küme gemma + qwen (118/118).

| Model | Yanıt/vaka | İlk istekte hata | Şema geçerli | Niyet | Besin adı tam | Niteleyici tam | Kişi yakınlık | Konuşan | Grup |
|---|---|---|---|---|---|---|---|---|---|
| gemma-4-31b | 118/118 | 0 | 118/118 | 71/73 | 105/109 | 103/109 | 9/11 | 9/9 | 3/3 |
| qwen3.8-flash-next | 118/118 | 0 | 118/118 | 71/73 | 103/109 | 101/109 | 7/11 | 9/9 | 3/3 |
| deepseek-v4.1-flash | 111/118 | 42 (503) | 111/111 | 66/70 | 97/103 | 95/103 | 9/10 | 7/8 | 3/3 |
| glm-5.3 | 71/118 | 76 (503) | 71/71 | 36/37 | 59/64 | 58/64 | 1/6 | 6/7 | 3/3 |
| gemini-3.1-flash-lite | 104/118 | 14 (503) | 104/104 | 56/59 | 91/95 | 89/95 | 11/11 | 9/9 | 3/3 |
| gemini-4-hydrogen (20 vaka) | 17/20 | 3 (1×429, 2×503) | 17/17 | 17/17 | 17/17 | 17/17 | – | – | – |
| laya (yalnız niyet) | 73/73 | 0 | – | 63/73 | – | – | – | – | – |

- **429:** yalnızca `gemini-4-hydrogen` (v020) aldı; kuralınız gereği koşusu durdu. EVREN'de 429 yok. 503: EVREN `model_capacity_exhausted` (deepseek, glm), Gemini "high demand".
- **Yeniden deneme:** EVREN 503'te en çok 2 yeniden deneme (8 sn arayla); deepseek'te 42, glm'de 76 vaka yeniden denendi, 7 ve 47'si sonunda yanıtsız kaldı. Gemini'de yeniden deneme yok.
- **Süre (ms, yalnız 200 yanıtlı vakalar):**

| Model | p50 | p95 |
|---|---|---|
| laya | 250 | 1 202 |
| gemini-3.1-flash-lite | 3 313 | 25 219 |
| gemma-4-31b | 3 360 | 31 577 |
| qwen3.8-flash-next | 8 250 | 22 438 |
| gemini-4-hydrogen (17 vaka) | 15 797 | 43 344 |
| deepseek-v4.1-flash | 21 515 | 50 905 |
| glm-5.3 | 29 530 | 58 187 |

  Dikkat: deepseek/glm sürelerine kapasite beklemeleri (8 sn × yeniden deneme) dahil; dört EVREN modeli ve Gemini aynı anda koştu, yani süreler yük altındaki uçtan uca değerlerdir, saf model hızı değil. p95 yüksek olan Gemini/gemma uzun kuyruk gösterdi (sağlayıcı gecikmesi).
- **Kişi/hedef:** "Çocuğa simit…" ve "cocuga bulgur pilavi…" vakalarında gemma/qwen/glm kişiyi buldu ama `yakinlik="yok"` yazdı (qwen 3 vakada, glm 2, gemma 1; "Büyükanneme" için qwen de `yok`); "Büyükanneme"yi gemma ve glm `baba` yazdı (yanlış etiket, `buyukanne` yerine). Etiketi yanlış kişiye veren çıktı motorda yanlış üyeye bağlanma riskidir; motor bunu `target_resolution`'da doğruladığı için Görev 67 tasarımında soruya düşer ama bu bu ölçümde test edilmedi. Yalnız flash-lite 11/11 doğru etiket verdi.
- **Fazla besin** (altın setin eksik fikstürü): modeller "kahve yanına ne gider"de "kahve", "nutella neden popüler"de "nutella", "Kahvenin yanına kek…"te "kahve" çıkardı (gemma/qwen/flash-lite/deepseek her biri 3–5 vaka). Bunlar metindeki gerçek besinler; altın fikstürde yok sayılmış. Gevşeme değil, fazla kısıt yönü; puanlara "ad tam" olarak yansıdı (yani gerçek doğruluk tabloda yazandan biraz yüksek).

## 3. Gemini notları

- **`gemini-3.1-flash-lite`** (config modeli): 118 istek, 14'ü 503. Thinking kapalı (`thinkingBudget=0`), düşünme token'ı 0.
- **`gemini-4-hydrogen`:** ücretsiz katmanda erişilebilir (yoklama 5 istekte 200 döndü). Ancak (a) `thinkingBudget=0` **işe yaramadı**: istek başına 103–273 düşünme token'ı harcandı, yani "thinking kapalı" koşulu bu modelde sağlanamadı; (b) çok yavaş (p50 15,8 sn); (c) 20. vakada **429** → koşu durduruldu; 98 vaka **koşulmadı**. Elde yalnız 17 yanıt var (ilk 20 vakanın kolay, nutella matrisi kısmı); doğruluk "17/17" bu yüzden **model hakkında sonuç değildir**, karşılaştırmaya girmez. Bu modelin tam ölçümü için ayrı gün/kota gerekir.
- **Bu koşuda harcanan Gemini isteği:** 139 (flash-lite 118, hydrogen 21) ≤ 260 bütçe; Adım A'daki bugünkü toplam tahmini ≈ 103'e eklenince günlük 500'ün altında.

## 4. Laya yan deneyi (yalnız niyet, `/v1/systemone`, choice)

63/73 doğru (%86,3), p50 250 ms. Karşılaştırma: gemma 71/73, qwen 71/73, flash-lite 56/59 (farklı paydalar). Laya (karar modeli) çok hızlı ve üretken değil sınıflandırıcı; belirsiz vakalarda olasılıklar yayık (ör. `answer_confidence` 0,49–0,52). Yalnız niyet; besin/kişi çıkarmaz, tek başına ayrıştırıcının yerini tutmaz. Hata türü dökümü yapılmadı.

## 5. Token ve maliyet

| Model | Ort. girdi | Ort. çıktı (+düşünme) | Toplam girdi / çıktı | Maliyet |
|---|---|---|---|---|
| gemma-4-31b | 551 | 89 | 65 001 / 10 487 | 0 CR (1 Aralık'a kadar) |
| qwen3.8-flash-next | 575 | 90 | 67 889 / 10 672 | 0 CR |
| deepseek-v4.1-flash | 733 | 68 | 81 398 / 7 575 | 0 CR |
| glm-5.3 | 617 | 79 | 43 820 / 5 611 | 0 CR |
| laya | 111 | – | 8 081 / – | 0 CR |
| gemini-3.1-flash-lite | 539 | 83 | 56 072 / 8 581 | **$0,0269** (104 yanıt; ≈ $0,000259/vaka) |
| gemini-4-hydrogen | 1 120 | 88 + 234 düşünme | 19 042 / 1 494 + 3 972 | **$0,0130** (17 yanıt; ≈ $0,00076/vaka) |

Gemini fiyatı: girdi $0,25 / çıktı $1,50 (1 M token); hydrogen için aynı fiyat **varsayıldı**, düşünme token'ı çıktı olarak sayıldı. EVREN fiyatları kartlarda 0 CR, `free_until` 2026-12-01; bu tarihten sonrası bilinmiyor. Görev 68'de ölçülen üretim ayrıştırması $0,000349/etkileşimdi (farklı token karışımı, flash-lite ücretli fiyatla bu ölçümde ≈ $0,00026/çağrı).

EVREN kotası (`GET /v1/quota` onay anında): günlük 15 000 000 token, kalan 15 000 000. Bu koşuda yaklaşık 0,29 M token gitti (usage toplamları; koşu sonrası `/quota` tekrar çekilmedi).

## 6. Yöntem ve sınırlamalar

- **Yöntem:** istem ve şema `src/sohbet_ayristirici.py`'den içe aktarıldı (`_ISTEM`, `Ayristirma`; kopya yok). Hepsine aynı istem; `temperature=0`; EVREN'de `response_format=json_schema (strict)`, `thinking=false` + `chat_template_kwargs.enable_thinking=false` (yoklamada `reasoning_tokens=0`); Gemini'de doğrudan REST (`responseSchema`, `thinkingBudget=0`) — ürünün `invoke_with_model_fallback`'i telemetriye yazdığı ve yedek zincir eklediği için kullanılmadı. Tüm sohbet modelleri `response_format` destekliyor; "şema desteği yok" işareti gerekmedi.
- **Altın set:** tekilleştirilmiş **118 vaka** (86 mesaj, 32 taslak). **≥150 hedefi karşılanmadı.** Neden: beklenen ayrıştırıcı çıktısı yalnız mevcut testlerde açık olan vakalardan alındı (50b matrisi 56, güvenlik kapısı sohbet vakaları tekil 14 mesaj + 16 taslak, tekil 50b/67/72 vakaları); D-007/D-011 motor kararı olduğu için, `orta2` düşen-niteleyici fikstürleri, "nutella olmadan pasta…", "Kiraz ve elma…", "Izgara tavuk ve mevsim salatası…", "Kiraz yiyebilir mi?" fikstürleri tam beklenti içermediği için dışarıda. Kesif 66/68 mesajları aynı Görev 67 test mesajları olduğundan ek vaka getirmedi. Vaka başına kaynak `dosya:satır` `altin_set.py`'de.
- **Puanlama kuralları:** niyet yalnız beklentisi olan vakada; sunum yalnız taslakta ve beklentisi açık olanda; mesajda sunum puanlanmaz (fikstür varsayılanı). Besin eşleşmesi Türkçe büyük/küçük harf ve ı/i katlamalı alt dize ("krep" ⊂ "nutellalı krep" bulunmuş sayılır); "ad tam" ise küme eşitliği (katı). Kişi: yakınlık etiketleri çoklu küme eşitliği.
- **Sınırlamalar:** (1) 118 vaka küçük; konu çeşitliliği düşük (nutella/krep/pizza ağırlıklı); testler ürünün mevcut hatalarını/tasarımını yansıtır, dağılım gerçek kullanıcı dilini temsil etmez. (2) Sentetik, tek turda, tek örnek (temperature 0, tekrar yok): varyans ölçülmedi. (3) Oranların paydaları modele göre değişir (yanıtsız vakalar); sıralama yapmadan önce gemma/qwen (118/118) ile flash-lite (104/118) aynı alt kümede yeniden hesaplanmalı. (4) EVREN süreleri kapasite beklemesi ve eşzamanlı yük içerir. (5) hydrogen ölçümü eksik ve thinking kapalı değil. (6) Gevşeme sayıları "bulunamadı"dır, "yoktur" değil. (7) Altın setteki fikstürler bazı yerlerde modelden daha eksik (fazla besin). (8) Güvenlik kararını ayrıştırıcı vermez; bu ölçüm yalnız ayrıştırma kalitesini gösterir, motorun nihai güvenliğini göstermez.
- **Kural notları:** Bir kez salt-okunur analiz için stdin'den Python (heredoc) çalıştırdım (dosya yazmadı; sonuç betiği `hatalar.py` Write ile yazıldı). Sır değerleri çıktıya basılmadı. `git stash` yok.
