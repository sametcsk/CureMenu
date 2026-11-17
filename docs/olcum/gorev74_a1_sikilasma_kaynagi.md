# Görev 74 A1 — Güvenlik kapısı SIKILASMA kaynağı

Tarih: 16-17 Kas 2026 · Karşılaştırma: main `be9cdfe` · A1 öncesi `d0193f7` · A1 `b24d9d8`.
Komut (üçünde de): `python -m pytest -q -m safety_gate tests/safety_gate -rf --tb=short`.

| Durum | Sonuç | SIKILASMA satırı | GEVŞEME satırı |
|---|---|---|---|
| main `be9cdfe` | `87 passed, 1 skipped, 17 deselected` | 0 | 0 |
| A1 öncesi `d0193f7` | `87 passed, 1 skipped, 17 deselected` | 47 (30 ekranda + 17 devam) | 0 |
| A1 `b24d9d8` (çalışma ağacı) | `149 passed, 1 skipped` (ek testlerle) | 47 | 0 |

`sort` edilmiş SIKILASMA kümeleri `d0193f7` ile A1 arasında **birebir aynı** (`.tmp/reports/sk_onc.txt`, `sk_a1.txt`).
**Sonuç: sıkılaşmanın hiçbiri A1'den (madde 3 alerji çözümü dahil) gelmiyor; hepsi dalın önceki Görev 74 işinde (hibrit katman).**

## Hangi mekanizma (tarif yolu, 4 konfigürasyon, `.tmp/reports/sikilasma_kaynak.txt`)
| Karşılaştırma | Tarif-profil çifti |
|---|---|
| hibrit kapalı − açık (açıkta ELENEN) | 495 (44 profil) |
| hibrit açık − kapalı (açıkta yeni geçen) | 0 |
| tipik içerik kapalı − açık (tipik içerik ELEDİ) | 495 |
| H12 kapalı − açık | 0 |

Yani 495 eleme **tamamen tipik içerik (tohum/önbellek)** katmanından; H12 ve madde 3 katkısı 0.
Kural kimlikleri: süt, laktoz, yumurta, yer fıstığı, çölyak + her yazım varyantı.

## Yanlış pozitif adayları (listelendi, kurucu kararı gerekir)
Fıstık, gluten, süt ve yumurta alerjisi profillerinin **dördünde de aynı 117 tarif** (146 tarifin ~%80'i) tipik içerik nedeniyle
"Emin değilim"e düşüyor; 221 malzeme kartı, hepsi `teyit` (Kaçın değil). Alerjenle ilgisiz görünen malzemelerden örnekler:
- Fit Tavuk Tantuni: zeytinyağı, kimyon, karabiber
- 10 Dakikada Fırında Lahmacun: zeytinyağı, pul biber, karabiber
- Ton Balıklı Quark Salatası: yüksek proteinli quark, hardal
- Banana Bread Balls: yulaf unu · Çıtır Muzlu Yulaf Kasesi: süzme yoğurt · Fit Limon Topları: hindistan cevizi, labne

Dört alerjide aynı küme çıkması, modelin "olabilir" cevabının alerjenden bağımsız geniş verildiğine işaret ediyor (tohum
sorgusunda). Bu fail-closed yönde (Kaçın değil, teyit) ama kullanılabilirlik maliyeti büyük. Nedenini (hangi sorgu cevabı)
ayrıca incelemedim; tohum sorgusunun "olabilir" eşiği bu görevin kapsamında değil.

Not: bu bir **gevşeme değil**; GEVŞEME satırı yok. `update_baseline` bu rapor onaylandıktan ve inceleme düzeltmeleri
(A1 kodu değişirse kapı yeniden ölçülmeli) bittikten sonra çalıştırılacak.
