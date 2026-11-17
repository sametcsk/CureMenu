# Görev 74 kapanış ölçümü: 5 profil × 40 besin = 200 kart

**Künye.** Ölçüm 17 Kas 2026'da, `main` üzerinde `9a226ab` (Merge gorev74-h12-menu-tavan; hibrit katman + H12 + menü alerji tavanı) commit'iyle yapıldı. Betik `eval/gorev74/son_taban.py` (taban.py'nin profil ve besin seçimini aynen kullanır; ürün kodu değişmedi). 5 sentetik profil (Ayşe, Mehmet, Ece, Tiroid/çölyak, Böbrek/gut; `taban.PROFILLER`) × 40 besin (20 standart yemek + 20 en sık tarif malzemesi, veriden türetilir) üç durumda koşuldu: **a)** `HIBRIT_KATMAN` kapalı, **b)** açık, ilaçlar teyitsiz, **c)** açık, ilaçlar teyitli (Ayşe ve Mehmet'te "Amlodipin" → "amlodipine", yani "Evet, Amlodipin = amlodipine" düğmesinin sonucu; diğer ilaçlar zaten tanınıyor) ve ilaç-besin taslağı **gerçek `llm.py` kapısından** (`ilac_besin.uret_ve_yaz("amlodipine")`, modele yalnız etken madde adı gider; `gemini-3.1-flash-lite`, HTTP 200) üretildi. Gerçek `healmenu.db`'ye yazılmadı: veritabanı `.tmp/olcum/olcum.db` kopyasına yönlendirildi (sqlite backup, kaynak salt-okunur açıldı; kopyada önceden `ilac_besin_taslak` kaydı yoktu). Ham kartlar: `.tmp/reports/son_taban_ham.txt` (600 kart satırı + 1 LLM satırı); özet: `.tmp/reports/son_taban_ozet.json`; tablolar: `.tmp/reports/son_taban_tablolar.txt`; ekran çıktısı: `.tmp/reports/son_taban_ekran.txt`. Bu belgedeki her sayı bu dosyalardan gelir.

**Sınıf tanımı.** Kaçın / Dikkat / Kısıt yok = kartın kararı. **Teyit** = "Emin değilim" olup "Tipik tarife göre" etiketli (`tipik:teyit` ya da `tipik:icerik`) kart: kullanıcıya yol gösterir. **Soru** = netleştirme sorusu (bu ölçümde hep 0). **Çıkmaz** = "Emin değilim" olup teyit/soru taşımayan kart. Çıkmaz oranı = çıkmaz / 200.

## 1. Profil × durum

| Durum | Profil | Kaçın | Dikkat | Teyit | Kısıt yok | Çıkmaz | Çıkmaz % |
|---|---|---|---|---|---|---|---|
| a) kapalı | Ayşe | 0 | 0 | 0 | 0 | 40 | 100,0 |
| a) kapalı | Mehmet | 0 | 0 | 0 | 0 | 40 | 100,0 |
| a) kapalı | Ece | 15 | 0 | 0 | 14 | 11 | 27,5 |
| a) kapalı | Tiroid/çölyak | 14 | 4 | 0 | 0 | 22 | 55,0 |
| a) kapalı | Böbrek/gut | 0 | 0 | 0 | 0 | 40 | 100,0 |
| **a) toplam** | | 29 | 4 | 0 | 14 | **153** | **76,5** |
| b) açık, teyitsiz | Ayşe | 0 | 0 | 5 | 0 | 35 | 87,5 |
| b) açık, teyitsiz | Mehmet | 0 | 0 | 5 | 0 | 35 | 87,5 |
| b) açık, teyitsiz | Ece | 16 | 0 | 4 | 19 | 1 | 2,5 |
| b) açık, teyitsiz | Tiroid/çölyak | 15 | 24 | 1 | 0 | 0 | 0,0 |
| b) açık, teyitsiz | Böbrek/gut | 0 | 0 | 5 | 0 | 35 | 87,5 |
| **b) toplam** | | 31 | 24 | 20 | 19 | **106** | **53,0** |
| c) açık, teyitli | Ayşe | 0 | 1 | 5 | 33 | 1 | 2,5 |
| c) açık, teyitli | Mehmet | 0 | 0 | 0 | 40 | 0 | 0,0 |
| c) açık, teyitli | Ece | 16 | 0 | 4 | 19 | 1 | 2,5 |
| c) açık, teyitli | Tiroid/çölyak | 15 | 24 | 1 | 0 | 0 | 0,0 |
| c) açık, teyitli | Böbrek/gut | 0 | 0 | 5 | 0 | 35 | 87,5 |
| **c) toplam** | | 31 | 25 | 15 | 92 | **37** | **18,5** |

Resmi referans sayı: **çıkmaz oranı 76,5 % (kapalı) → 53,0 % (açık, teyitsiz) → 18,5 % (açık, teyitli)**. Böbrek/gut profili hariç tutulursa c) durumunda 160 karttan 2 çıkmaz (1,25 %); bu hesap `son_taban_tablolar.txt` satırlarından türetilmiştir.

## 2. Kalan çıkmazların nedenleri

Bir kart birden çok neden kodu taşıyabilir; her kod için kart sayısı verilir (toplam kart sayısını aşabilir).

**c) açık, teyitli (200 kartın 37 çıkmazı)**

| Neden kodu | Kart | Örnek (profil \| besin) |
|---|---|---|
| `disease-kidney-review:v1` | 35 | Böbrek/gut \| Simit; Böbrek/gut \| Poğaça (peynirli); Böbrek/gut \| Açma |
| `medication:taslak_genel` | 35 | Böbrek/gut \| Simit; Böbrek/gut \| Poğaça (peynirli); Böbrek/gut \| Açma |
| `disease-kidney-phosphate-additive:v1` | 3 | Böbrek/gut \| Poğaça (peynirli); Böbrek/gut \| Açma; Böbrek/gut \| Yayla çorbası |
| `warfarin-vitamin-k-consistency:v2` | 3 | Böbrek/gut \| Poğaça (peynirli); Böbrek/gut \| İmam bayıldı; Böbrek/gut \| Izgara köfte |
| `allergy:icerik_bilinmiyor` | 2 | Ayşe \| tuz; Ece \| tuz |
| `medication:kuralsiz_liste_disi` | 1 | Ayşe \| tuz |

Okuma: 35 çıkmaz Böbrek/gut profilindedir (KBH'de evre-bağımlı kural yok, kural tabanı Görev 33 borcu; Ramipril/Warfarin taslak ilaç kapsamı). Bunlar hibrit katmanın değil, KBH evre alanı ve taslak ilaç onayının konusudur. Kalan 2 çıkmaz: iki profilde "tuz" (H12 listesinde değil, alerjili profilde içeriği bilinmeyen besin).

**b) açık, teyitsiz (106 çıkmaz)**

| Neden kodu | Kart | Örnek |
|---|---|---|
| `medication:unknown` | 70 | Ayşe \| Simit; Ayşe \| Poğaça (peynirli); Ayşe \| Açma |
| `disease-kidney-review:v1` | 35 | Böbrek/gut \| Simit; Böbrek/gut \| Poğaça (peynirli); Böbrek/gut \| Açma |
| `medication:taslak_genel` | 35 | Böbrek/gut \| Simit; Böbrek/gut \| Poğaça (peynirli); Böbrek/gut \| Açma |
| `disease-kidney-phosphate-additive:v1` | 3 | Böbrek/gut \| Poğaça (peynirli); Böbrek/gut \| Açma; Böbrek/gut \| Yayla çorbası |
| `warfarin-vitamin-k-consistency:v2` | 3 | Böbrek/gut \| Poğaça (peynirli); Böbrek/gut \| İmam bayıldı; Böbrek/gut \| Izgara köfte |
| `allergy-nut-cross-contact:v1` | 1 | Ayşe \| fıstık ezmesi |
| `allergy:icerik_bilinmiyor` | 1 | Ece \| tuz |

Okuma: b) durumunda 70 kartın nedeni `medication:unknown`'dur (Ayşe ve Mehmet'te tanınmayan "Amlodipin"); c) bunu ilaç teyidiyle kapatır.

**a) kapalı (153 çıkmaz)**

| Neden kodu | Kart | Örnek |
|---|---|---|
| `medication:unknown` | 80 | Ayşe \| Simit; Ayşe \| Poğaça (peynirli); Ayşe \| Açma |
| `medication:taslak_kapsam_disi` | 62 | Tiroid/çölyak \| Menemen; Tiroid/çölyak \| Mercimek çorbası; Tiroid/çölyak \| Kuru fasulye |
| `allergy:icerik_bilinmiyor` | 11 | Ece \| tuz; Ece \| bal; Ece \| zeytinyağı |
| `disease-kidney-phosphate-additive:v1` | 3 | Böbrek/gut \| Poğaça (peynirli); Böbrek/gut \| Açma; Böbrek/gut \| Yayla çorbası |
| `warfarin-vitamin-k-consistency:v2` | 3 | Böbrek/gut \| Poğaça (peynirli); Böbrek/gut \| İmam bayıldı; Böbrek/gut \| Izgara köfte |
| `allergy-nut-cross-contact:v1` | 1 | Ayşe \| fıstık ezmesi |

## 3. Ayşe ayrıca (Tip 2 diyabet, hipertansiyon, yüksek kolesterol; fındık alerjisi; Metformin, Amlodipin)

| Durum | Çıkmaz | Nedenler (kart sayısı) |
|---|---|---|
| a) kapalı | 40 / 40 | `medication:unknown` 40, `allergy-nut-cross-contact:v1` 1 |
| b) açık, teyitsiz | 35 / 40 | `medication:unknown` 35, `allergy-nut-cross-contact:v1` 1 (5 kart teyit) |
| c) açık, teyitli | **1 / 40** | `allergy:icerik_bilinmiyor` 1, `medication:kuralsiz_liste_disi` 1 (kart: **tuz**) |

c) durumunda Ayşe: 33 kısıt yok, 5 teyit, 1 Dikkat (fıstık ezmesi, fındık çapraz bulaşı), 1 çıkmaz (tuz). Önceki ölçümdeki "11 çıkmaz" sayısını `.tmp/reports/` altında bir çıktıya bağlayamadım; bu rapor onu doğrulamaz ya da çürütmez. İstenen adlar (`son_taban_ham.txt`, c durumu): **bal** ve **tarçın** kısıt yok (H12; kartta `medication:kuralsiz_liste_disi` ilaç notu var); **su** Emin değilim ama "Tipik tarife göre" teyit etiketli (çıkmaz sayılmaz); **tuz** çıkmaz (H12 listesinde yok).

İlaç-besin taslağı (gerçek model kapısı, tek koşu): amlodipine → greyfurt `kacin`, alkol `dikkat`. Model çıktısı koşuya göre değişebilir; bu iki satır bu koşunun sonucudur.

## 4. Sınırlar

- Profiller sentetiktir; yaygınlık verisi doğrulanmadı. 40 besin 20 standart yemek + 20 tarif malzemesidir, gerçek kullanım dağılımı değildir.
- c) durumunda "Kısıt yok" kartları ilaç-besin notu taşır ("bu ilaç için kayıtlı besin etkileşimi yok" türü; onay değildir). Kısıt yok sayısı güvenli olduğunun kanıtı değildir.
- LLM taslağı bu ölçümde tek koşudur; aylık denetimde tohuma alınmadan önce `canli_aday` durumundadır.
- Çıkmaz tanımı `eval/gorev74/cikmaz_tablosu.py` ile aynıdır (teyit ve soru çıkmaz sayılmaz).
