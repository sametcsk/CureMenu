# Mimari Karar: Faz 3 — Ölçü Dönüştürücü ve USDA Porsiyon Eşlemesi

> Deterministik besin motoru işinin 3. fazı. Faz 1 (`core_foods` şeması + Alembic 0008) ve
> Faz 2 (USDA SR Legacy anlık görüntüsü + provenans kilidi) tamamlandı ve işlendi
> (`8235c6c`, `8cb572c`). Bu belge kod yazılmadan önce Kurucu onayı için hazırlandı.

---

## 1. Varsayımlar

1. **Ölçü karşılıkları elle yazılmayacak, USDA'dan okunacak.** USDA SR Legacy arşivinde
   `food_portion.csv` her gıda için ayrı gram karşılığı yayımlıyor: 14.449 satır,
   7.533 benzersiz gıda. "1 su bardağı un" ile "1 su bardağı ceviz" farkı bizim
   tahminimiz değil, USDA'nın ölçümü olacak.
2. **Türkçe ölçü *adları* ve hacim sabitleri elle yazılacak.** `su bardağı = 200 ml`,
   `yemek kaşığı = 15 ml` ulusal standarttır ve maddeden bağımsızdır. Elle yazılan tek
   şey budur: **birim sözlüğü ve hacim sabitleri — asla gram.**
3. `verified_recipes.malzemeler_json` biçimi sabit: `{"ad", "ham_ad", "miktar"}`.
   `miktar` serbest Türkçe metin (`"1 su bardağı"`, `"100 g"`, `"yeteri kadar"`).
4. Hesaplama çevrimdışıdır. Kullanıcı isteği sırasında USDA arşivi okunmaz, ağ
   çağrısı yapılmaz, LLM çağrılmaz.
5. **Yeni bağımlılık yok.** `csv`, `json`, `re`, `zipfile`, `urllib`, `sqlite3`
   yeterlidir. `requirements.txt` değişmeyecek — dolayısıyla o kapı yolu hiç
   gerekmiyor.
6. `src/database.py`'ye dokunulmayacak. Bu fazda şema değişikliği **yok**
   (gerekçesi §5'te).

---

## 2. Yük Tahmini

| Kalem | Değer |
|---|---|
| Eşleme sözlüğü (`data/ingredient_nutrition_map.json`) | 204 kayıt, ~90 KB, içe alımda bir kez ayrıştırılır (<5 ms) |
| Bellekte tutulan | 204 × (food_id + porsiyon tablosu) ≈ 150 KB |
| Tarif başına hesaplama | 6,6 malzeme × saf aritmetik ≈ mikrosaniye; DB'de tek `SELECT ... WHERE food_id IN (...)` |
| 146 tarifin tamamının yeniden hesaplanması (Faz 6) | < 1 saniye |
| LLM çağrısı | **0** |
| Token maliyeti | **0 $** |
| Şema büyümesi | **0 satır, 0 tablo, 0 migration** |
| Depo büyümesi | 1 JSON (~90 KB) + 1 provenans dosyası (~1 KB) |

Karşılaştırma: bugün aynı 6 makro, tarif başına bir Gemini 2.5 Flash çağrısıyla
üretiliyor ve tekrarlanabilir değil.

---

## 3. Diyagram

Kurucu'nun sorusu #2'nin cevabı diyagramın merkezinde: **ADIM 1 ve ADIM 2 ayrı
iki kutudur ve sıraları değiştirilemez.**

```mermaid
flowchart TD
    subgraph Girdi ["Girdi"]
        MZ["malzemeler_json<br/>{ad, ham_ad, miktar}<br/>örn. miktar = '1 su bardağı'"]
    end

    MZ --> AYIR["Miktar ayrıştırıcı (re)<br/>sayı + TR birim + durum niteleyici<br/>'1' + 'su bardağı' + ('rendelenmiş')"]

    AYIR --> SINIF{"TR birim sınıfı?"}

    SINIF -->|"gram / ml<br/>(128 satır)"| DOGRUDAN["Gramaj doğrudan<br/>dönüşüm gerekmez"]
    SINIF -->|"ölçülemez<br/>'yeteri kadar', 'avuç',<br/>'ölçek' (135 satır)"| HESAPLANAMADI
    SINIF -->|"hacim<br/>(456 satır)"| ADIM1
    SINIF -->|"adet / dilim / diş<br/>(246 satır)"| ADIM1B

    subgraph S1 ["ADIM 1 — MALZEMEDEN BAĞIMSIZ (saf hacim kimliği)"]
        ADIM1["TR ölçü → mililitre → US birim sayısı<br/>su bardağı=200ml, yemek kaşığı=15ml, çay kaşığı=5ml<br/>US cup=236.588ml, tbsp=14.7868ml, tsp=4.92892ml<br/><br/>1 su bardağı = 200 / 236.588 = <b>0.845266 cup</b>"]
        ADIM1B["TR adet sözcüğü → USDA modifier adı<br/>adet→piece/fruit, orta boy→medium,<br/>büyük→large, küçük→small,<br/>dilim→slice, diş→clove<br/><br/><b>Burada gram YOK — yalnızca birim adı eşlenir</b>"]
    end

    ADIM1 --> ADIM2
    ADIM1B --> ADIM2

    subgraph S2 ["ADIM 2 — MALZEMEYE ÖZEL (USDA'nın ölçtüğü yoğunluk)"]
        ADIM2["USDA food_portion → o food_id için<br/>gram / birim<br/><br/>gram_per_unit = gram_weight / amount<br/><br/>hindistan cevizi 12104: 'cup, shredded' = 80 g<br/>su 14555: 'cup' = 237 g<br/>sarımsak 11215: 'clove' = 3 g<br/>ekmek 18064: 'slice' = 29 g"]
    end

    ADIM2 --> VAR{"Bu food_id için<br/>ilgili porsiyon<br/>tanımlı mı?"}
    VAR -->|"Hayır"| HESAPLANAMADI
    VAR -->|"Evet"| GRAM["gramaj = US_birim_sayısı × gram_per_unit<br/><br/>0.845266 × 80 = <b>67.6 g</b> hindistan cevizi<br/>0.845266 × 237 = <b>200.3 g</b> su"]

    DOGRUDAN --> GRAM
    GRAM --> BESIN["core_foods'tan 100 g besin değeri<br/>(gramaj / 100) × değer_100g"]
    BESIN --> TOPLA["Tarif toplamı ÷ porsiyon sayısı"]

    HESAPLANAMADI["<b>hesaplanamadı</b><br/>malzeme unresolved listesine yazılır<br/>ASLA 0 yazılmaz"] --> KARAR

    TOPLA --> KARAR{"unresolved listesi<br/>boş mu?"}
    KARAR -->|"Evet"| TAM["besin_kaynagi = usda_sr_legacy_v1<br/>6 makro yazılır"]
    KARAR -->|"Hayır"| KISMI["besin_kaynagi = usda_partial_v1<br/>6 makro kolonu <b>NULL</b><br/>kısmi toplam yalnızca<br/>besin_detay_json'a (iç inceleme)"]

    TAM --> DB[("verified_recipes")]
    KISMI --> DB
```

**Sıra neden ters çevrilemez:** ADIM 1 bir *kimliktir* — 200 ml her maddede 200 ml'dir,
hiçbir yoğunluk bilgisi taşımaz. ADIM 2 *yoğunluk taşır* ve maddeye göre değişir.
Eğer sırayı ters çevirip "USDA'nın 80 g/cup değerini doğrudan su bardağına uygula"
denirse, US cup (236.588 ml) ile su bardağı (200 ml) arasındaki farkı yutar ve
**%18,3 fazla** hesaplar (236.588 / 200 = 1,183). Alternatif ters kurgu — her malzeme
için "gram / su bardağı" tablosu tutmak — USDA'nın yayımlamadığı bir sayıdır;
yani onu biz uydurmak zorunda kalırdık. Tam olarak kaçtığımız şey.

> **Kurucu'nun 80 g rakamı hakkında bir düzeltme:** "1 su bardağı rendelenmiş
> hindistan cevizi ≈ 80 g" ifadesindeki 80 g, USDA'nın **US cup** (236,6 ml)
> karşılığıdır. 200 ml'lik Türk su bardağında doğru değer **67,6 g**'dir. Bu farkı
> görünür kılan şey tam olarak iki adımın ayrılmış olmasıdır — tek adımda
> hesaplayan bir motor bu %18'i sessizce yutardı.

---

## 4. Neden Bu Mimari

Faz 3'ün tek işi şu soruya cevap vermek: **"1 su bardağı X" kaç gram X'tir?**

Bu sorunun iki bileşeni var ve ikisi çok farklı türde bilgidir:

- **Hacim**: "1 su bardağı 200 mililitredir." Bu maddeyle ilgili değil, Türk mutfak
  standardıyla ilgili bir tanımdır. Alıntılanabilir, tartışılmaz, 20 satırlık bir
  sözlüktür.
- **Yoğunluk**: "200 mililitre rendelenmiş hindistan cevizi 67,6 gramdır." Bu
  ampirik bir ölçümdür. Benim bilemeyeceğim, ancak ölçülerek bilinebilecek bir
  sayıdır.

Orijinal planımdaki Faz 3 adımı bu ikisini karıştırıyordu. Planda şöyle yazıyor:

```python
{"yemek kaşığı": 15.0, "su bardağı": 200.0, "avuç": 30.0, "dilim": 30.0}
```

Bunlar **gram** olarak kullanılacaktı. Ama 15 ve 200 mililitredir. "1 su bardağı un"
200 gram değil **125 gram**, "1 su bardağı yulaf" **156 gram**, "1 su bardağı
rendelenmiş hindistan cevizi" **67,6 gram**'dır (üçü de USDA ölçümü). O tablo,
LLM tahminini kaldırıp yerine *benim* tahminimi koyardı — üstelik `usda_sr_legacy_v1`
etiketiyle, yani bilimsel görünümlü bir yalanla. **Bu planın en büyük hatası buydu ve
bu mimari onu iptal ediyor.**

Yeni ayrım keskin: **birim adlarını ve hacim sabitlerini biz yazarız, gramları
yalnızca USDA verir.** Bir gram sayısının kaynağı USDA'da yoksa, o malzeme
"hesaplanamadı"dır. Üçüncü bir seçenek yok.

### Çekirdek bileşenler

| Bileşen | Sorumluluğu | Sorumlu OLMADIĞI |
|---|---|---|
| `src/quality/measurements.py` | TR miktar metnini ayrıştırmak; TR birim → ml → US birim sayısı; TR adet sözcüğü → USDA modifier adı. Saf fonksiyon, I/O yok. | Gram bilmek. Besin değeri bilmek. DB'ye dokunmak. |
| `data/ingredient_nutrition_map.json` | 204 TR malzeme → `food_id` + o gıdanın USDA porsiyon tablosu (`{"cup": 80.0, "tbsp": 5.0}`). | Alerjen/kısıt eşlemesi olmak (§8). |
| `scripts/build_ingredient_map.py` | USDA arşivini + canlı malzeme adlarını okuyup yukarıdaki JSON'u + sha256 provenansını üretmek. Tek seferlik, ağ gerektirir. | Ürün çalışma zamanında koşmak. |
| `src/quality/nutrition.py` (Faz 4) | Gramajları besin değerine çevirmek, toplamak, porsiyona bölmek, `usda_partial_v1` kararını vermek. | Ölçü bilmek (onu `measurements.py`'den ister). |

### `measure_unit.csv` kullanılamıyor — kritik bulgu

USDA'nın porsiyon birimlerini `measure_unit.csv` üzerinden okumak beklenen yoldu.
**SR Legacy'de çalışmıyor:** `food_portion.csv`'nin 14.449 satırının **tamamında**
`measure_unit_id = 9999` ("undetermined"). Gerçek birim, serbest metin olan
`modifier` alanında yaşıyor: 1.853 benzersiz metin, bunların 259'u bir hacim
sözcüğü, 405'i bir adet sözcüğü içeriyor. Dolayısıyla deterministik bir
**modifier normalleştirme tablosu** zorunludur (regex + sözlük, LLM değil).

İki incelik bu tabloyu şekillendiriyor:

1. **`amount` kolonu yutulamaz.** Salatalık 11205'te satır `0.5 × 'cup slices' = 52 g`.
   Birim başına gram `gram_weight / amount` = 104 g/cup'tır. Bunu atlamak salatalığı
   yarı yarıya yanlış hesaplar.
2. **Hazırlanış varyantları belirsizlik üretir.** Ceviz için USDA dört farklı "cup"
   yayımlıyor: `cup, chopped` 117 g, `cup, ground` 80 g, `cup shelled (50 halves)`
   100 g, `cup pieces or chips` 120 g. Aralık %50. Politika:
   - TR malzeme adı durumu taşıyorsa eşle (`rendelenmiş`→shredded,
     `öğütülmüş`→ground, `doğranmış`→chopped, `dilimlenmiş`→sliced).
   - Taşımıyorsa düz `cup`'ı seç.
   - Düz `cup` yoksa **ve** TR ad durum taşımıyorsa → **belirsiz → hesaplanamadı.**
     %50'lik bir aralıkta ortalama almak, uydurmanın istatistik kılığıdır.

---

## 5. KURUCU SORUSU #1 — Kapsam boşluğu (gerçek sayılar)

Ölçüm `.tmp/usda_portion/kapsam_analizi.py` (geçici, depoya girmeyen) ile canlı
`healmenu.db` + gerçek USDA arşivi üzerinde yapıldı. Arşiv sha256:
`b80817294b8850530aaedf2e515c02593b1824f763a0ff356e5c2081643e6fd0`.

### Ölçülen taban

146 aktif tarif, **965 malzeme satırı**, **204 benzersiz malzeme adı**.

| Satır sınıfı | Satır | Oran |
|---|---|---|
| Hacim ölçüsü (su bardağı, yemek kaşığı, çay kaşığı…) | 456 | %47,3 |
| Adet ölçüsü (adet, dilim, diş, orta boy…) | 246 | %25,5 |
| Doğrudan gram/ml | 128 | %13,3 |
| Ölçüsüz ("yeteri kadar", "isteğe bağlı", "göz kararı") | 108 | %11,2 |
| Ayrıştırılamayan | 27 | %2,8 |

Benzersiz malzeme bazında: **100'ü hacim dönüşümüne**, **67'si adet ağırlığına**
ihtiyaç duyuyor (birleşim 151); kalan 53'ü hiçbirine ihtiyaç duymuyor.

### Cevap: hacim birimi kaç malzemede USDA'da gerçekten tanımlı?

> **84 / 100 tanımlı. 16 tanımlı değil.**

16'nın dağılımı — ve bu dağılım kararı belirliyor, çünkü üçü aynı şey değil:

| Sınıf | Sayı | Malzemeler | Ne anlama geliyor |
|---|---|---|---|
| **(a) USDA karşılığı hiç yok** | **8** | cajun baharatı, kajun baharatı, dut şekeri, karnıyarık otu tozu (psyllium), matcha, proteinli pancake tozu, sumak, turşu suyu | Besin değeri de bilinmiyor. Porsiyon tablosu olsa da işe yaramazdı — bunlar zaten `usda_partial_v1`. Porsiyon boşluğu **değil**. |
| **(b) Eşleme hatası, düzeltilebilir** | **6** | rendelenmiş hindistancevizi, su, soğuk su, pesto sos, protein tozu, whey proteini | Benim geçici eşlemem yanlış gıdayı seçmişti. Doğru gıdada porsiyon **var**: hindistan cevizi `12104` `cup, shredded` 80 g; su `14555` `cup` 237 g; pesto `06626` `cup` 63 g; whey `14066` `cup` 32 g. |
| **(c) Gerçek porsiyon boşluğu** | **2** | chia tohumu, kaju | Besin değeri **biliniyor**, hacim karşılığı **yok**. Tek gerçek boşluk bu ikisi. |

(b) sınıfı, mimariye yeni bir kural yazdırdı: **eşleme porsiyon-farkındalıklı
olmalı.** Bir TR malzemeye birden fazla USDA gıdası uyuyorsa, ihtiyaç duyulan
porsiyonu *taşıyan* aday seçilir. Hindistan cevizi bunun kanıtı: `12108`
(kurutulmuş) yalnızca `oz` taşıyor, `12104` (çiğ) `cup, shredded` = 80 g taşıyor —
Kurucu'nun bahsettiği rakamın kaynağı tam olarak bu satır.

Düzeltmeden sonra: **hacim kapsamı 90/100**, gerçek boşluk **2**, USDA'da hiç
olmayan **8**.

(c) sınıfı neden kurtarılamıyor — ve neden *yakın bir gıdayla* kurtarılmayacağı:

```
12087  Nuts, cashew nuts, raw               553 kcal  P=18.22  porsiyon: yalnızca oz
12085  Nuts, cashew nuts, dry roasted       574 kcal  P=15.31  porsiyon: cup=137g, tbsp=8.6g
12006  Seeds, chia seeds, dried             486 kcal  P=16.54  porsiyon: yalnızca oz
```

Kavrulmuş kajuyu çiğ kajunun yerine koymak porsiyonu kurtarırdı, ama proteini
%16 kaydırır (18,22 → 15,31 g/100 g). `oz` işe yaramaz: o bir *ağırlık* birimidir
(28,35 g), hacim hakkında hiçbir şey söylemez. Chia'nın SR Legacy'de tek kaydı var
ve porsiyonu yok. Bunlar dürüst boşluklardır.

### Cevap: adet ağırlığı kaç malzemede tanımlı?

> **32 / 67 tanımlı. 35 tanımlı değil.**

Ama "ADET" tek bir şey değil; TR ölçü sözcüğüne göre kırılım (satır sayısı):

| Alt sınıf | Sözcükler (satır) | USDA karşılığı | Karar |
|---|---|---|---|
| Gerçek adet | adet 175, orta boy 10, büyük 7, küçük 3 → **195** | `piece`/`fruit`/`medium`/`large`/`small`. Doğrulandı: yumurta `01123` large=50 g, medium=44 g; muz `09040` medium=118 g, large=136 g | ADIM 1B ile eşlenir |
| Alt-parça | dilim 18, diş 7 → **25** | `slice`/`clove`. Doğrulandı: ekmek `18064` slice=29 g; sarımsak `11215` clove=3 g | ADIM 1B ile eşlenir |
| **TR el ölçüsü** | avuç 16, tutam 4, çimdik 1, demet 1, dal 1 → **23** | **Yok ve olmayacak.** USDA'nın "avuç" diye bir birimi yoktur | **hesaplanamadı** |
| Ticari paket | paket 3, ölçek 6 (protein tozu kaşığı) | Markaya göre değişir | **hesaplanamadı** |

35 "tanımsız" malzemenin çoğu USDA'nın kusuru değil: TR ölçü sözcüğünün karşılığı
olmadığı için tanımsız. `1 avuç ceviz` bir ölçü değil, bir eldir.

### KARAR — şimdi, sonradan yama olmadan

**Düz/sabit gram tablosuna düşülmeyecek. Doğrudan `usda_partial_v1`.**
Üçüncü bir "kısmi güvenilir" sınıfı da açılmayacak.

Üç gerekçe:

1. **Elle yazılmış gram tablosu, kaldırdığımız şeyin kılık değiştirmiş hâlidir.**
   "1 cup chia = 170 g" yazarsam bu USDA ölçümü değil, benim tahminimdir — ama
   `besin_kaynagi = usda_sr_legacy_v1` etiketiyle USDA ölçümü gibi görünür. LLM
   tahmininden tek farkı, her seferinde *aynı* yanlış sayıyı vermesi olur.
   Tekrarlanabilir bir uydurma, uydurma olmaktan çıkmaz.
2. **Maliyeti 100 malzemede 2.** Düzeltmeden sonra gerçek boşluk chia ve kaju. İki
   malzeme için ikinci ve doğrulanamaz bir provenans sınıfı açmak, sistemin tüm
   besin verisinin güvenilirliğini belirsizleştirir.
3. **`besin_kaynagi`'nın bugün tam olarak iki değeri var.** Üçüncüsü, onu okuyan
   her yerin (CureBot `tarif_oner`, frontend, Faz 2 B2B paneli) üç ayrı güven
   seviyesini Türkçe anlatmasını gerektirir. Kullanıcıya "bu tarifin kalorisi kısmen
   güvenilir" demek, bilgi vermek değil sorumluluğu ona devretmektir.

**Kısmi tarifin somut davranışı:**

- 6 makro kolonu **NULL** kalır. Kısmi toplam o kolonlara **yazılmaz** — çünkü kısmi
  bir toplam, toplam gibi görünür. `470 kcal` yazan bir alan, "470 kcal artı
  ölçemediğimiz maydanoz" demez.
- Hesaplanabilen kısım `besin_detay_json`'a yazılır: çözülen malzemeler, gramajları,
  kaynak `food_id`'leri ve `unresolved` listesi. Bu alan iç inceleme ve ileride
  diyetisyen paneli içindir; kullanıcıya makro olarak sunulmaz.
- `besin_kaynagi = "usda_partial_v1"`.
- Kullanıcı tarafı bugün zaten doğru davranıyor: `src/curebot_tools.py:211`
  `{tarif['kalori'] or '?'}` üretiyor → NULL kalori `?` olarak görünür, 0 olarak
  değil.

**Bu kararın ölçülmüş bedeli:** 146 tarifin **70'i** (%47) en az bir ölçülemez
malzeme içeriyor ("1 tutam maydanoz", "yeteri kadar limon suyu", "1 ölçek protein
tozu"). Yani **en fazla 76 tarif** tam hesaplanacak. Bugün 124 tarifte kalori değeri
görünüyor; bu karardan sonra o sayı düşecek. Düşen 48 değerin hepsi LLM tahminidir
ve hiçbiri malzeme gramajlarından türetilmemiştir. Kesin sayı Faz 6'nın `--dry-run`
raporundan çıkacak; burada tahmin etmiyorum.

---

## 6. Elenen Alternatifler

| Alternatif | Neden elendi |
|---|---|
| **Düz TR gram tablosu** (`su bardağı: 200.0 g`) — orijinal planımın Faz 3 adımı | 200, gram değil mililitredir. Aynı tablo unu 200 g (gerçek 125 g), hindistan cevizini 200 g (gerçek 67,6 g) sayar; %60'a varan hata. Kaldırdığımız LLM tahminini benim tahminimle değiştirir, üstelik USDA etiketiyle. **İptal edildi.** |
| **Malzeme başına yoğunluk tablosu (g/ml) yazmak** | 151 malzeme için yoğunluğu biz yazardık. USDA bunu gıda başına, `data_points` ile birlikte zaten ampirik olarak yayımlıyor. Kendi ölçmediğimiz bir sayıyı yazmak yerine ölçülmüş olanı okumak. |
| **`core_food_portions` SQLite tablosu + Alembic 0009** (14.449 satır) | Çalışma zamanı, yalnızca çevrimdışı eşleyicinin ihtiyaç duyduğu bir tabloyu sorgular. Migration paritesi, göç riski ve şema yüzeyi büyür; bugün hiçbir ürün özelliği kazanılmaz. Faz 2 B2B'de diyetisyen serbest tarif girmeye başladığında yeniden değerlendirilecek — o zaman gerekçesi olur. |
| **LLM'e "bu kaç gram" diye sormak** (birim dönüşümü için) | Bu işin tamamının varlık nedeni bunu kaldırmak. Aynı tarif iki farklı günde iki farklı kalori üretemez. |
| **`measure_unit.csv` ile birim çözmek** | SR Legacy'de 14.449 satırın tamamı `measure_unit_id = 9999`. Tablo kullanılamaz durumda; birim `modifier` serbest metninde. |
| **Ceviz gibi varyantlı porsiyonlarda ortalama almak** | `cup, ground` 80 g ile `cup pieces` 120 g arasında ortalama almak %20 hatayı "makul" ilan eder. Belirsizlik, ortalamayla bilgiye dönüşmez. Belirsiz → hesaplanamadı. |
| **Önemsiz katkı eşiği** ("1 tutam maydanoz kaloriyi etkilemez, yok say") | Eşiği uygulamak için maydanozun gramajına bir üst sınır yazmam gerekir — yani yine elle gram. Ayrıca "tutam" tuzda sodyum için kritiktir; kaloride önemsiz olan, başka bir makroda önemsiz değil. |

---

## 7. Dezavantajlar (Ne pahasına)

1. **Tariflerin yaklaşık yarısı makro değeri kaybediyor.** 70/146 tarif en az bir
   ölçülemez malzeme taşıyor. Katalog "daha boş" görünecek. Kazanç: görünen her
   sayının arkasında bir USDA satırı olacak.
2. **204 malzemenin eşlemesi elle doğrulanmalı.** Otomatik regex eşlemem bu oturumda
   13 kendi hatamı üretti (`Oats (Includes...)` eki, `Spearmint, dried` ≠
   `Spices, spearmint, dried`, hiç var olmayan `Bread crumbs, dry, grated, plain`).
   Eşleme dosyası gözden geçirilmeden kilitlenmemeli; `tests/` içinde referans
   değerlerle sabitlenecek (Faz 2'de `core_foods` için yapıldığı gibi).
3. **Yeni malzeme geldiğinde eşleme güncellenmeli.** Haritada olmayan malzeme
   `hesaplanamadı` olur — sessizce sıfır olmaz, ama tarifi kısmiye düşürür.
   `scripts/build_ingredient_map.py` yeniden koşturulmalı.
4. **Modifier normalleştirme tablosu bakım yükü.** 1.853 benzersiz serbest metin
   var; biz yalnızca ihtiyaç duyduğumuz 151 malzemenin porsiyonlarını normalleştiriyoruz.
   USDA verisi güncellenirse tablo yeniden doğrulanmalı.
5. **`besin_detay_json` yeni bir kolon.** `verified_recipes`'e bir TEXT kolonu
   eklenmesi gerekir → **bu tek başına Alembic 0009 gerektirir.** Alternatif: bu
   alanı hiç eklemeyip kısmi hesabı atmak. Kurucu'nun kararına bırakıyorum (§9).

---

## 8. Etkilenecek Dosyalar

| Dosya | Durum | Ne olacak | Kapı |
|---|---|---|---|
| `src/quality/measurements.py` | **YENİ** | TR miktar ayrıştırıcı, hacim sabitleri, TR→USDA birim adı sözlüğü, iki adımlı dönüşüm. Saf, I/O yok | **KAPILI** — onay gerekir |
| `data/ingredient_nutrition_map.json` | **YENİ** | 204 malzeme → `food_id` + porsiyon tablosu | Serbest |
| `data/ingredient_nutrition_map.provenance.json` | **YENİ** | sha256 + USDA sürümü + üretim tarihi | Serbest |
| `scripts/build_ingredient_map.py` | **YENİ** | USDA arşivi + canlı malzeme adları → JSON. Tek seferlik, ağ | Serbest |
| `tests/test_measurements.py` | **YENİ** | İki adımlı dönüşüm, hindistan cevizi senaryosu, `amount` bölmesi, belirsiz varyant | Serbest |
| `tests/test_ingredient_map.py` | **YENİ** | Harita bütünlüğü: sha256, her `food_id` `core_foods`'ta var mı, referans gramlar | Serbest |
| `requirements.txt` | **DEĞİŞMEZ** | Yeni bağımlılık yok | — |
| `src/database.py` | **DOKUNULMAZ** | — | — |
| `alembic/versions/` | **DEĞİŞMEZ** (§9'daki karara bağlı) | Bu fazda şema değişikliği yok | — |

Kapının açılması gereken tek yol:

```bash
python .claude/hooks/architecture_gate.py --approve \
  --paths src/quality/measurements.py \
  --reason "Faz 3 iki adimli olcu donusturucu"
```

### Test planı — `tests/test_nutrition_engine.py` (Faz 4) ve `tests/test_measurements.py`

Kurucu'nun istediği hindistan cevizi senaryosu, artık gerçek bir USDA atıfına
dayanıyor:

```python
def test_ayni_tr_olcusu_farkli_malzemede_farkli_gram_verir():
    """ASIL İDDİA: "1 su bardağı" bir hacimdir, bir ağırlık değildir.

    USDA 14555 (Water, bottled, generic): 1 cup = 237 g
    USDA 12104 (Nuts, coconut meat, raw): 1 'cup, shredded' = 80 g

    1 su bardağı = 200 ml = 200 / 236.588 = 0.845266 US cup
      su                        -> 0.845266 * 237 = 200.3 g
      rendelenmiş hindistancevizi -> 0.845266 *  80 =  67.6 g

    Tek bir düz "su bardağı = 200 g" tablosu ikisine de 200 g yazar ve
    hindistan cevizini 3 kat fazla sayar.
    """
    su = gramaji_coz("su", "1 su bardağı")
    hindistan = gramaji_coz("rendelenmiş hindistancevizi", "1 su bardağı")

    assert su.gram == pytest.approx(200.3, abs=0.5)
    assert hindistan.gram == pytest.approx(67.6, abs=0.5)
    assert su.gram / hindistan.gram == pytest.approx(2.96, abs=0.05)
    # Gramın kaynağı izlenebilir olmalı:
    assert hindistan.kaynak == "usda_food_portion:12104:cup, shredded"
```

Yanındaki diğer testler:

| Test | Koruduğu iddia |
|---|---|
| `test_tr_olcusu_once_hacme_sonra_grama_cevrilir` | ADIM 1 çıktısı `0.845266 cup`; ADIM 2 girdisi bu sayı. Sıra bozulursa %18,3 sapma yakalanır |
| `test_amount_kolonu_bolunur` | Salatalık `11205`: `0.5 × 'cup slices' = 52 g` → 1 cup = 104 g. Bölme atlanırsa test kırılır |
| `test_dis_ve_dilim_usda_modifierine_eslenir` | sarımsak `11215` clove = 3 g; ekmek `18064` slice = 29 g |
| `test_belirsiz_cup_varyanti_hesaplanamadi_doner` | Ceviz'de `cup, chopped` 117 g / `cup, ground` 80 g; TR ad durum taşımıyorsa ortalama alınmaz, `hesaplanamadı` döner |
| `test_avuc_tutam_cimdik_hesaplanamadi_doner` | TR el ölçüleri asla gram üretmez |
| `test_porsiyonu_olmayan_malzeme_sifir_dondurmez` | chia (`12006`, yalnızca `oz`) → `hesaplanamadı`; 0 değil |
| `test_olculemez_malzeme_iceren_tarif_makrolari_null_kalir` | Kısmi toplam makro kolonlarına yazılmaz; `besin_kaynagi = usda_partial_v1` |
| `test_olculmemis_lif_sifira_dusmez` | Faz 2'nin "boş ≠ sıfır" kuralı motorda da geçerli (`core_foods.lif_100g IS NULL` → lif hesaplanamadı) |
| `test_atwater_tutarliligi` | Tam hesaplanan tariflerde `abs(4P + 4K + 9Y − kcal) / kcal < 0.05` |

---

## 9. Güvenlik Etkisi

**Altı gıda güvenliği değişmezi — etkilenmiyor, ama bir sınır çizilmeli.**
Besin motoru malzeme adlarını yalnızca USDA'da arama anahtarı olarak kullanır;
hiçbir kısıt kümesine yazmaz, `resolve_food_constraints`'i çağırmaz, alerjen
kataloğuna dokunmaz.

> **Açık yasak:** `data/ingredient_nutrition_map.json` **alerjen/kısıt kataloğu
> değildir ve asla o amaçla kullanılmayacaktır.** İki harita farklı doğruluk
> ölçütlerine sahiptir: besin için "kaju → 12085 kavrulmuş kaju" makul bir
> yaklaşımdır (%4 kalori sapması), alerji için felakettir. Kısıt çözümlemesi
> Değişmez 2 uyarınca `src/quality/ingredient_catalog.py` üzerinden yürümeye
> devam eder.

**Zero-PHI telemetri — etkilenmiyor.** Motor tarif verisi üzerinde çalışır, kullanıcı
verisi üzerinde çalışmaz. Yeni telemetri olayı eklenmiyor. Faz 6 backfill betiği
`recipe_id` ve malzeme adı loglar; bunlar katalog verisidir, PHI değildir. Hastalık,
ilaç, alerji, laboratuvar değeri hiçbir aşamada bu yola girmiyor.

**Fail-closed yolu — etkilenmiyor, ama analoğu korunuyor.** Bu yolda LLM yok,
dolayısıyla GENERATE → CHECK → REPAIR → 422 döngüsü devrede değil. Fail-closed'un
buradaki karşılığı şudur: **çözülemeyen ölçü sessizce 0 olmaz, NULL olur ve
`usda_partial_v1` işaretlenir.** Bu davranışı `test_porsiyonu_olmayan_malzeme_sifir_dondurmez`
ve `test_olculemez_malzeme_iceren_tarif_makrolari_null_kalir` testleri koruyor.

**Klinik sızıntı zinciri (orijinal planın §KRİTİK BULGU'su) — iyileşiyor.**
`src/curebot_tools.py:211` bugün LLM tahmini kaloriyi kullanıcıya gösteriyor ve
model onu `makro_ekle` üzerinden `daily_macros`'a taşıyabiliyor; `daily_macros`
kullanıcının metabolik hedefiyle kıyaslanıyor. Bu karardan sonra o alana yalnızca
USDA türevli bir sayı ya da `?` girer. Uydurma sayının klinik karşılaştırmaya
sızma yolu kapanır.

**Migration paritesi.** Bu fazda şema değişikliği yok → Alembic revizyonu
gerekmiyor. Tek istisna §7.5: `besin_detay_json` kolonu eklenirse `src/db/core.py`
+ Alembic 0009 + `tests/test_migration_parity.py` gerekir.

---

## Karara bağlanması gereken tek açık nokta

`besin_detay_json` kolonu eklenecek mi?

- **Eklenirse:** kısmi hesap kaybolmaz; ileride diyetisyen paneli "bu tarifin
  şu 5 malzemesi hesaplandı, maydanoz hesaplanamadı" diyebilir. Bedeli:
  `verified_recipes`'e bir TEXT kolonu + Alembic 0009.
- **Eklenmezse:** kısmi hesap atılır, kolonlar NULL kalır, şema hiç değişmez.
  Faz 3 tamamen şema-nötr olur.

Tavsiyem: **eklemek.** "Neden hesaplanamadı" bilgisi, "hesaplanamadı" bilgisinden
çok daha değerlidir ve onu Faz 6'da atıp sonra geri istemek tüm 146 tarifi yeniden
hesaplamak demektir.

---
**Onayınızı bekliyorum. Kodu yazmam için "Mantığı anladım, kodu yaz" demeniz yeterli.**
Onayla birlikte `besin_detay_json` kararını da belirtirseniz Faz 3'ü tek seferde,
yama gerektirmeden kurarım.
