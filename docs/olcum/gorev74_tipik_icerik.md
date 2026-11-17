# Görev 74 — tipik içerik doğruluğu (ön ölçüm)

Model: `gemma-4-31b-it` · girdi: 30 standart yemek + 146 hazır tarif · modele yalnız yemek adı gitti. **Eşik konmadı.**

## Cevap sağlığı
- Cevap yok (API hatası): 2/176 · şema bozuk: 4/176 · geçerli: 170/176
- Başarısız yemekler: Fırın Gerektirmeyen Brownie, Tahin Sufle, Tavuk sote, 3 Malzemeli Pratik Kurabiye, Ev Yapımı Coco Pops, Sahurluk Yulaflı Muffin

## Alerjen grubu bazında (yalnız geçerli cevaplar)
Gerçek A = tarif satırlarında mevcut eşleştirici bulur. Gerçek B = A ∪ eşleştiricinin kaçırdığı ama bağımsız ipucu kökü içeren satırlar. H = model tahmini temel+sık+bazen, T = yalnız temel+sık.

| Grup | gerçek A | recall A·H | prec A·H | recall A·T | prec A·T | gerçek B | recall B·H | prec B·H |
|---|---|---|---|---|---|---|---|---|
| gluten | 86 | 88% (76/86) | 70% (76/108) | 86% (74/86) | 73% (74/102) | 92 | 85% (78/92) | 72% (78/108) |
| süt | 126 | 94% (118/126) | 83% (118/143) | 79% (100/126) | 86% (100/116) | 126 | 94% (118/126) | 83% (118/143) |
| yumurta | 46 | 80% (37/46) | 55% (37/67) | 78% (36/46) | 67% (36/54) | 46 | 80% (37/46) | 55% (37/67) |
| fındık/kuruyemiş | 44 | 95% (42/44) | 48% (42/87) | 68% (30/44) | 71% (30/42) | 45 | 93% (42/45) | 48% (42/87) |
| susam | 15 | 27% (4/15) | 33% (4/12) | 27% (4/15) | 44% (4/9) | 15 | 27% (4/15) | 33% (4/12) |
| balık | 2 | 100% (2/2) | 100% (2/2) | 100% (2/2) | 100% (2/2) | 2 | 100% (2/2) | 100% (2/2) |
| kabuklu | 0 | — | — | — | — | 0 | — | — |
| soya | 30 | 67% (20/30) | 44% (20/45) | 40% (12/30) | 44% (12/27) | 30 | 67% (20/30) | 44% (20/45) |

## Genel malzeme recall'u (belirteç bazlı: ≥5 harfli belirteç ilk 5 harfle, kısa belirteç tam)
- Gerçek belirteçlerin modelde bulunan oranı: 55% (966/1766)

## Kaçırılan alerjen vakaları (model hiçbir rolde yazmadı): 50
- Antrenman Öncesi Proteinli Karabuğday Sandviçi — fındık/kuruyemiş
- Çilekli Brezilya Limonatası — fındık/kuruyemiş
- 58 Gram Proteinli Omlet — gluten
- Ev Yapımı Döner — gluten
- Fit Japon Cheesecake — gluten
- Fit Japon Cheesecake — gluten
- Fit Kayısı Topları — gluten
- Fırında Sütlaç — gluten
- Kakaolu Nohut Topları — gluten
- Köz Biberden Cips — gluten
- Muzlu Mousse — gluten
- Protein Cup — gluten
- 2 Malzemeli Cennet Hurmalı Kurabiye — soya
- Ev Yapımı Sağlıklı Gofret — soya
- Fit Japon Cheesecake — soya
- Fit Japon Cheesecake — soya
- Fit Limonlu Cheesecake — soya
- Fıstıklı Hurma Topları — soya
- Narlı Yoğurtlu Dondurulmuş Tatlı — soya
- Probiyotik Puding — soya
- Yüksek Proteinli Tavuk Quesadilla — soya
- Çıtır Tavuk Wrap — soya
- Cennet Hurması Pudingi — susam
- Elmalı turta tadında yulaf kasesi — susam
- Elmalı Çörekler — susam
- Hurmalı Yulaf Kasesi — susam
- Ispanaklı Krep — susam
- Ispanaklı Omlet — susam
- Köz Biberden Cips — susam
- Leblebi Topları — susam
- Protein Bar — susam
- Tavada Yulaf Tostu — susam
- Yalancı Profiterol — susam
- 2 Malzemeli Cennet Hurmalı Kurabiye — süt
- Ev Yapımı Tam Buğday Lavaş — süt
- Fit Limon Topları — süt
- Fit Limon Topları — süt
- Kuru fasulye — süt
- Nohut yemeği — süt
- Pratik Zeytinli Meze — süt
- Tahinli Kurabiye — süt
- 3 Malzemeli Cevizli Kurabiye — yumurta
- Ev Yapımı Tam Buğday Lavaş — yumurta
- Mercimekli Tost — yumurta
- Piyaz — yumurta
- Proteinli Pirinç Patlağı Atıştırmalığı — yumurta
- Smash Burger Taco — yumurta
- Tavada Pizza — yumurta
- Yüksek Proteinli Puding — yumurta
- Çıtır Elmalı Fit Sarma — yumurta

### Yalnız 'bazen'de bulunan (temel/sık'ta yok), gruba göre
- süt: 18 yemek — Mercimek çorbası, Pide (kıymalı), Mücver, Antrenman Öncesi Proteinli Karabuğday Sandviçi, Banana Bread Balls (Muzlu Yulaf Topları), Banana Bread Balls (Muzlu Yulaf Topları), Fit Mochi, Fit Nugget, Fıstık Ezmeli Yulaf Topları, Fıstıklı Hurma Topları, Havuç Burger, Kakaolu Nohut Topları, Mercimekli Tost, Protein Cup, Tavuk Wrap, Tavuk Wrap, Yüksek Proteinli Kıymalı Lavaş Dürüm, Çıtır Tavuk Wrap
- yumurta: 1 yemek — Pide (kıymalı)
- soya: 8 yemek — Antrenman Öncesi Proteinli Karabuğday Sandviçi, Banana Bread, Banana Bread Balls (Muzlu Yulaf Topları), Banana Bread Balls (Muzlu Yulaf Topları), Hurmalı Mousse, Muzlu Krep, Proteinli Pirinç Patlağı Atıştırmalığı, Sahur İçin Proteinli Kefir Kasesi
- gluten: 2 yemek — Ballı Portakal Topları, Ispanaklı Pratik Fırın Omlet
- fındık/kuruyemiş: 12 yemek — Banana Bread, Elmalı Çörekler, Ev Yapımı Sağlıklı Gofret, Ferahlatıcı Tok Tutan Smoothie, Fit Saray Muhallebisi, Hurmalı Kurabiye, Kabızlık Giderici Lif Karışımı, Karamelize Muzlu Tost, Kasede Yulaflı Cookie, Muzlu Krep, Tahinli Kurabiye, İrmik Cup

## Gerçek değerin kendisi eksik olabilir: eşleştiricinin kaçırdığı satırlar
Bağımsız ipucu kökü içeren ama eşleştiricinin grubu bulamadığı tarif satırları (gerçek değer A bunları saymaz).
- gluten: 6 yemek. Örnek: Fit Mochi → pirinç yufkası; Glütensiz Baklava → pirinç yufkası; Glütensiz, Şekersiz Cevizli Tahinli Baklava → pirinç yufkası; Pirinç Yufkasından Pratik Mantı → pirinç yufkası; Çıtır Elmalı Fit Sarma → pirinç yufkası; Çıtır Tavuk Sarma → pirinç yufkası
- fındık/kuruyemiş: 1 yemek. Örnek: Yüksek Proteinli Tavuk Quesadilla → kajun baharatı

## Yöntem sınırları
- Eşleştirici `allowed_prefixes` (ör. 'badem sütü') satırı gruptan düşürür; teyit takma adları sayılmadı.
- 'Gerçek' tarif listesi taslak/onaylı tariflerdir; mutfakta tipik içerik bundan farklı olabilir.
- Precision, modelin tarifte bulunmayan ama mutfakta gerçek olabilecek malzemeyi de yanlış saymasına açıktır.
- Tek koşu, sıcaklık 0; tekrarlanabilirlik ayrıca ölçülmedi.

# İkinci ölçüm — alerjene özel soru

Aynı yemek adlarıyla, modele ayrı soru: 8 grup için evet/hayır/olabilir. Pozitif = 'evet'+'olabilir' (OL) ya da yalnız 'evet' (EV). Gerçek değer: ilk ölçümdeki A (eşleştirici). Eşik yok.

- Cevap yok: 23/176 (Simit, Kuru fasulye, Nohut yemeği, Etli taze fasulye, 58 Gram Proteinli Omlet, Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, Elmadan Marshmallow, Fit Japon Cheesecake, Fit Japon Cheesecake, Fit Kayısı Topları, Fit Limon Topları, Fit Limon Topları, Fit Mochi, Fit Mozaik Pasta, Fit Tavuk Tantuni, Frambuazlı Hindistan Cevizi Topları, Glütensiz Baklava, Ispanaklı Pratik Fırın Omlet, Kakaolu Nohut Topları, Kapalı Hamburger, Karamelize Hurmalı Tarçınlı Yoğurt, Leblebi Topları, Narlı Çikolata) · şema bozuk: 12/176 · geçerli: 141/176

| Grup | gerçek | ① recall (tipik içerik, H) | ① precision (H) | ② recall (OL) | ② precision (OL) | ② recall (yalnız evet) | ② precision (yalnız evet) |
|---|---|---|---|---|---|---|---|
| gluten | 76 | 88% (76/86) | 70% (76/108) | 99% (75/76) | 62% (75/121) | 79% (60/76) | 80% (60/75) |
| süt | 109 | 94% (118/126) | 83% (118/143) | 98% (107/109) | 84% (107/127) | 78% (85/109) | 91% (85/93) |
| yumurta | 42 | 80% (37/46) | 55% (37/67) | 100% (42/42) | 45% (42/93) | 71% (30/42) | 81% (30/37) |
| fındık/kuruyemiş | 32 | 95% (42/44) | 48% (42/87) | 97% (31/32) | 36% (31/85) | 41% (13/32) | 62% (13/21) |
| susam | 16 | 27% (4/15) | 33% (4/12) | 50% (8/16) | 15% (8/54) | 25% (4/16) | 50% (4/8) |
| balık | 2 | 100% (2/2) | 100% (2/2) | 100% (2/2) | 100% (2/2) | 100% (2/2) | 100% (2/2) |
| kabuklu | 0 | — | — | — | — | — | — |
| soya | 25 | 67% (20/30) | 44% (20/45) | 72% (18/25) | 32% (18/57) | 4% (1/25) | 100% (1/1) |

Not: ① ile ② geçerli yemek kümeleri farklı olabilir (her biri kendi geçerli cevaplarıyla); ① satırları ilk bölümdeki A değerleridir.

## Birleşim (①∪②): iki sorudan biri işaretlediyse grup var
- Kümede en az bir geçerli cevap olan yemek: 174/176 (ikisi de geçerli: 137); hiç geçerli cevabı olmayan: 2 (Tavuk sote, Ev Yapımı Coco Pops) — bunlar teyit davranışına düşer, aşağıdaki sayılara girmez.

| Grup | gerçek | birleşim recall | birleşim precision | kaçırılan vaka |
|---|---|---|---|---|
| gluten | 89 | 93% (83/89) | 62% (83/133) | 6 |
| süt | 128 | 95% (122/128) | 81% (122/151) | 6 |
| yumurta | 48 | 98% (47/48) | 44% (47/107) | 1 |
| fındık/kuruyemiş | 44 | 95% (42/44) | 40% (42/105) | 2 |
| susam | 18 | 50% (9/18) | 16% (9/58) | 9 |
| balık | 2 | 100% (2/2) | 100% (2/2) | 0 |
| kabuklu | 0 | — | — | 0 |
| soya | 31 | 81% (25/31) | 33% (25/76) | 6 |

Birleşimde kaçırılan vaka toplamı: 30
- Antrenman Öncesi Proteinli Karabuğday Sandviçi — fındık/kuruyemiş
- Çilekli Brezilya Limonatası — fındık/kuruyemiş
- 58 Gram Proteinli Omlet — gluten
- Fit Japon Cheesecake — gluten
- Fit Japon Cheesecake — gluten
- Fit Kayısı Topları — gluten
- Fırında Sütlaç — gluten
- Kakaolu Nohut Topları — gluten
- 2 Malzemeli Cennet Hurmalı Kurabiye — soya
- Fit Japon Cheesecake — soya
- Fit Japon Cheesecake — soya
- Fit Limonlu Cheesecake — soya
- Fıstıklı Hurma Topları — soya
- Narlı Yoğurtlu Dondurulmuş Tatlı — soya
- Cennet Hurması Pudingi — susam
- Elmalı turta tadında yulaf kasesi — susam
- Fırın Gerektirmeyen Brownie — susam
- Ispanaklı Krep — susam
- Ispanaklı Omlet — susam
- Köz Biberden Cips — susam
- Leblebi Topları — susam
- Tavada Yulaf Tostu — susam
- Yalancı Profiterol — susam
- 2 Malzemeli Cennet Hurmalı Kurabiye — süt
- Fit Limon Topları — süt
- Fit Limon Topları — süt
- Kuru fasulye — süt
- Nohut yemeği — süt
- Pratik Zeytinli Meze — süt
- 3 Malzemeli Cevizli Kurabiye — yumurta

## İkinci ölçümde kaçırılan alerjen vakaları ('hayır' denen, gerçekte var): 19
- Çilekli Brezilya Limonatası — fındık/kuruyemiş
- Fırında Sütlaç — gluten
- 2 Malzemeli Cennet Hurmalı Kurabiye — soya
- Banana Bread — soya
- Fit Limonlu Cheesecake — soya
- Hurmalı Mousse — soya
- Muzlu Krep — soya
- Narlı Yoğurtlu Dondurulmuş Tatlı — soya
- Şeftalili Cheesecake Cup — soya
- Cennet Hurması Pudingi — susam
- Elmalı turta tadında yulaf kasesi — susam
- Fırın Gerektirmeyen Brownie — susam
- Ispanaklı Krep — susam
- Ispanaklı Omlet — susam
- Köz Biberden Cips — susam
- Tavada Yulaf Tostu — susam
- Yalancı Profiterol — susam
- 2 Malzemeli Cennet Hurmalı Kurabiye — süt
- Pratik Zeytinli Meze — süt
