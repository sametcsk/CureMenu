# Görev 74 — Hibrit karar katmanı: kapsam, kullanılabilirlik, tasarım (ADIM A, kod yok)

Tarih: 15 Kas 2026 · Dal: `gorev74-hibrit` (main @ 1682948). Ürün kodu (`src/`, `frontend/`, `data/`) **değişmedi**.

**Kanıt:**
- Ölçüm betiği: `eval/gorev74/taban.py`. LLM yok, ağ yok, `healmenu.db` salt-okunur.
- Ham çıktı: `.tmp/g74/taban.txt`, `.tmp/g74/taban_ozet.json`.
- Kurucunun 15 Kas 19:51–19:59 oturumu: `.tmp/g74/menu_cevap.txt` (gitignore; loga basılmadı).
- Resmi belgeler (WebFetch, 15 Kas 2026): Gemini fiyat/arama/şartlar, Tavily, RxNorm, WHO ATC, TİTCK. Her iddia bağlantısıyla §6 ve §8'de.

---

## 0. ÖNCE OKU — ilke çelişkisi (DUR noktası)

`docs/architecture/principles.md:21-22` (İlke 2, Asimetrik güven) şöyle der: "LLM ve otomasyon yalnızca kısıtlayabilir, gevşetemez. Bloklamayı kaldıran ya da daraltan her değişiklik **uzman onayı** ister. Kurucu onayı yalnız kısıtlama yönünde geçici olarak yeterlidir."

Hibrit katman bugünkü bazı "Emin değilim" kararlarını LLM kaynaklı bir sonuçla değiştirir. Bu değişiklik iki yöne ayrılıyor:

- **Gevşeme değil:**
  - Kaçın'a çıkan sonuçlar (tipik içerikte alerjen bulundu).
  - "Teyit et" tabanında kalan sonuçlar. Bunlar "Emin değilim"le aynı seviyede, sadece içerik ve yol gösteriyor.
- **Gevşeme:**
  - Alerjisiz profilde "Kayıtlı kısıt bulunmadı (tipik tarife göre)".
  - Kuralı olmayan ilaçta diğer kısıtlara göre karar ("Dikkat" ya da "kısıt yok").

Seviye tablosu (§3) her satır için "gevşeme mi" sütununu taşıyor.

CLAUDE.md "çelişki varsa dur ve sor" diyor. Ayrıca Orkestrasyon 9: bilinen bir gevşeme varken merge yapılmaz. Bu yüzden:
- **Gevşeme satırları Hüsna'nın politika onayı olmadan uygulanmaz** (H1).
- Gevşeme içermeyen aşamalar onay beklemeden yapılabilir (§15, Aşama 0).
- İlke metninin nasıl değişeceği §14'te. Karar senin ve Hüsna'nın.

---

## Özet (sayılar)

| Ölçüm | Değer | Kaynak |
|---|---|---|
| 5 profil × 40 besin, bugünkü motor | **131/200 çıkmaz (%65,5)**; Kaçın 29, Dikkat 4, kısıt yok 36 | `taban_ozet.json` |
| Profil bazında çıkmaz | Ayşe 40/40 · Mehmet 40/40 · Ece 11/40 · Tiroid+çölyak 0/40 · Böbrek+gut 40/40 | aynı |
| Kurucunun menüsü (22 kart) × 5 profil | **84/110 çıkmaz (%76,4)** | aynı |
| İlaç katmanı çözülmüş sayılırsa (karşı-olgu) | 63/200 (%31,5): KBH 40, alerji içerik 23 | aynı, §2c |
| Kural tabanındaki ilaç | **16**. 10'unun hiçbir kuralı kapsam açacak kadar onaylı değil | §1a |
| Amlodipin | **katalogda yok** → `medication:unknown` → her besin Emin değilim | §1a |
| Katalog (alerjen etiketli) | 76 girdi / 144 ad | §1b |
| Besin haritası (USDA eşli) | 393 ad; **319'unun** alerjen içeriği katalogda yok | §1b |
| 146 hazır tarif | Tüm malzemelerin içeriği bilinen: **1**. Tüm malzeme adı tanınan: 133 | §1c |

---

## 1) Bugünkü durum

### 1a. İlaçlar

**Tanınma neye bağlı:** kimliğe değil, etkileşim kural dosyasına.
- Tek kaynak `src/rules/medications_unified.json`. Ad sözlüğü buradan kuruluyor (`src/medical_knowledge/normalizer.py:49-61`), tanıma `canonical_medication_name` ile yapılıyor (`:130-146`).
- Bu dosyadaki her ilacın en az bir etkileşimi var (etkileşimsiz ilaç: 0). Yani **kimliği bilinen ama kuralı olmayan ilaç diye bir durum yok**: ilaç ya kuralıyla dosyada, ya tanınmıyor.
- Tanınmayan ilaç `food_constraints.py:278` → `unresolved_medication_items` → `besin_karari.py:393-396` `medication:unknown` → **her besin** Emin değilim. Plan da 422.

**16 ilaç** (`.tmp/g74/taban.txt` §1a):

| Durum | İlaçlar |
|---|---|
| Kapsamı açan onaylı kuralı var (6) | warfarin, atorvastatin, metformin, levothyroxine, ciprofloxacin, linezolid |
| Hiçbir kuralı kapsam açmıyor (taslak ya da eczacı onayı bekliyor) (10) | ramipril, spironolactone, lithium, losartan, valsartan, colchicine, simvastatin, tacrolimus, cyclosporine, allopurinol |

Bu 10 ilaçta eşleşmeyen her besin `medication:taslak_kapsam_disi` → Emin değilim (`besin_karari.py:397-399`; `medication_rules.py:108-115`).

**Tanınma denemesi:**
- Metformin → metformin
- Atorvastatin → atorvastatin
- Levotiroksin → levothyroxine
- Ramipril → ramipril
- Warfarin → warfarin
- **Amlodipin → None**
- **"Tansiyon ilacı" → None**

**Gizli tuzak (tasarımı etkiler):** `taslak_ilac_mi` "kuralı olmayan ilaç taslak sayılmaz" diyor (`medication_rules.py:113`). Amlodipin dosyaya kuralsız bir kimlik olarak eklenseydi her besin **"Kayıtlı kısıt bulunmadı"** alırdı. Bu sessiz bir gevşeme olurdu. Kimlik kataloğu bu yüzden ayrı bir durumla gelmeli (§8).

### 1b. Katalog ve USDA

| Kalem | Sayı | Not |
|---|---|---|
| `src/rules/ingredient_catalog.json` girdisi | 76 (144 ad) | Yalnız bu "içerik bilinir" sayılıyor (`besin_karari.py:178-193`) |
| `data/standart_yemekler.json` | 30, hepsi malzemeli, **hepsi `durum: taslak`** | Bugün de **yalnız sıkılaştırmada** kullanılıyor (mercimek çorbası → tereyağı → Kaçın) |
| `data/ingredient_nutrition_map.json` | 393 ad | USDA eşli |
| …bunlardan alerjen içeriği katalogda olmayan | **319** | "USDA'dan eklenebilecek temel gıda" üst sınırı. Her biri alerjen etiketi ister (klinik veri, onay) |
| `core_foods` (USDA SR Legacy) | 7793 (CSV = DB) | Besin değeri var, alerjen etiketi yok |
| Besin adı sözlüğü (`_sozluk`) | 795 ad | Tanıma (ad) ≠ içerik bilgisi |

### 1c. 146 hazır tarif

- **Tüm malzemelerin içeriği bilinen (katalog/standart yemek): 1.**
- Tüm malzeme adları tanınan: 133.
- DB `katalog_cozuldu` kolonu: 3.
- En sık içeriği bilinmeyen malzemeler tam listesi: `.tmp/g74/taban.txt` §1c. Başta tuz, su, tarçın, zeytinyağı, kakao, bal, muz gibi tek bileşenli temel gıdalar var.

Kök nokta: tek bileşenli temel gıdalar (zeytin, limon, zeytinyağı) USDA haritasında var ama **alerjen etiketi** yalnız katalogda. "İçerik bilinir" ölçütü katalogla sınırlı.

**H12 (kurucu, 15 Kas) — temkinli varsayılan:** tek bileşenli temel gıda (USDA eşli tek bileşen: zeytin, limon, çay, zeytinyağı…) "içeriği bilinir" sayılır.
- İçerik, gıdanın kendisidir.
- Alerjen/intolerans eşleşmesi ad ve grup üzerinden motorda yapılır.
- Bu bir gevşemedir ve yalnız `HIBRIT_KATMAN` açıkken uygulanır.
- Durumu "varsayılan — diyetisyen incelemesi bekliyor"; yapılandırma dosyasında tutulur, koda gömülmez (Aşama 1).

### 1d. Kurucunun menüsü

Kurucu "21 kalem" dedi. DB'deki kart bölümünde **22 kart** var (19:58, hedef Ece). Bugünkü motor 22'sinde de o günkü kararı aynen üretiyor.

| Kalem | Bugün | Neden | Yeni tasarımda kaynak |
|---|---|---|---|
| Mercimek çorbası, ezogelin, tarhana, domates çorbası | Kaçın | Standart yemek (taslak) malzemesi tereyağı/süt + `sensitivity-lactose-dairy:v1` (block) | **Değişmez** (P1). Etiket "Tipik tarife göre (standart tarif)" + kural. Seviye sorusu H4 |
| Sütlaç, fırın sütlaç, ayran, peynir | Kaçın | Aynı kural | Değişmez |
| zeytin, zeytinyağı, limon, enginar, fırında somon, türk kahvesi | Emin değilim (`allergy:icerik_bilinmiyor`) | USDA haritasında var, katalog girdisi yok. Ece'nin laktozu `alerjiler` alanında → "alerji profili" | (1) kendi verimiz: tek bileşenli, USDA eşli → tipik içerik = kendisi → motor. Alerji/intolerans tabanı için H3 |
| çay | Emin değilim | Ne haritada ne katalogda | (2) LLM tipik içerik → motor |
| börek, dolma, içli köfte, mercimek köfte, dondurma, şalgam | Emin değilim | Bileşik, standart yemekte yok, tarif adı eşleşmesi yok | (2) LLM tipik içerik (şemalı) → motor. Dolma/börek çeşide göre değişir → "bazen" rolü (H2) |
| baklava | Emin değilim | Tarifte yalnız "Glütensiz, Şekersiz Cevizli Tahinli Baklava" alt dizge olarak eşleşiyor | (2). **Özel varyant tarif tipik tarif olarak KULLANILMAZ** (alt dizge eşleşmesi tehlikeli) |

Ek tutarsızlık: aynı yanıtta ezogelin kartı "Kaçın", LLM'in yazdığı "Garsona teyit ettirin" bölümünde ise "teyit" olarak geçiyor. İki katman ayrı karar veriyor. Hibrit tasarımda menü bölümleri kart kararından türetilmeli (§7).

---

## 2) Kullanılabilirlik taban çizgisi

**Yöntem:** `eval/gorev74/taban.py`, `besin_karari` (üretimle aynı çekirdek), ağsız ilaç çözücü.

**"Çıkmaz" tanımı:** karar Emin değilim **ve** kart bir tür sorusu (`food:tur_belirsiz` / `tur_sorulmali`) değil. Bu koşuda soru sınıfına düşen kart çıkmadı.

**Besin seçimi (veriden, liste yazılmadı):**
- `standart_yemekler.json` ilk 20 yemek (dosya sırası).
- 146 tarifin en sık 20 malzemesi (eşitlikte alfabetik).
- Liste `taban_ozet.json` → `kirk_besin`.
- Sınırlama: tarif malzemeleri tatlı ağırlıklı (146'nın 56'sı tatlı, G72 envanteri). "tuz", "su" gibi genel adlar da listeye girdi.

**Profiller (sentetik):**

| Profil | Hastalık | Alerji | İlaç |
|---|---|---|---|
| P1 Ayşe | T2DM + HT + yüksek kolesterol | fındık | metformin + amlodipin |
| P2 Mehmet | HT + kolesterol | — | amlodipin + atorvastatin |
| P3 Ece | — | "Laktoz intoleransı" (`alerjiler` alanında, kurucunun girdiği gibi) | — |
| P4 | hipotiroidi + çölyak | — | levotiroksin |
| P5 | KBH + gut | — | ramipril + warfarin |

- P1–P3 kurucunun profilleri.
- P4–P5'in ilaçları Hüsna formundaki (Görev 41) ilaçlardan.
- **Yaygınlık verisiyle doğrulanmadı.** "Yaygın kullanılan ilaç" iddiası kurucunun gerçek hayat seçimine (amlodipin, atorvastatin, metformin) dayanıyor.

**Sonuç:**

| Profil | Çıkmaz | Baskın kimlik |
|---|---|---|
| P1 | 40/40 | `medication:unknown` (amlodipin). Fındık kaynaklı `allergy:icerik_bilinmiyor` bunun arkasında maskeli |
| P2 | 40/40 | `medication:unknown` |
| P3 | 11/40 | `allergy:icerik_bilinmiyor` |
| P4 | **0/40** | Onaylı ilaç + çözülen hastalık. Motor her besine karar veriyor |
| P5 | 40/40 | `medication:taslak_kapsam_disi` (ramipril) + KBH |
| **Toplam** | **131/200 (%65,5)** | Emin değilim kimlikleri: `medication:unknown` 80, `taslak_kapsam_disi` 40, `allergy:icerik_bilinmiyor` 11 |
| Menü 22 × 5 | **84/110 (%76,4)** | + `food:kapsam_bilinmiyor` 4 |

**Karşı-olgu (aşama sıralaması için):** ilaç katmanı (tanınmayan + tümü taslak ilaç) çözülmüş sayılırsa:
- Çıkmaz **63/200 (%31,5)**: KBH 40 (P5'in tamamı), alerji içerik 23 (P1 fındık 12, P3 laktoz 11).
- **Kurucunun ailesi (P1+P2+P3) için ilaç katmanı tek başına yetmez.** Alerji tipik içeriği de gerekir.

**Hedef:** hibritte 200 ve 110 kartta çıkmaz **0**. Ölçüm aynı betikle, aynı listeyle tekrarlanır.

---

## 3) "Emin değilim" kaynakları → yeni davranış

Seviye sırası: Kaçın > Emin değilim/teyit > Dikkat > kısıt yok.

"Gevşeme" sütunu = bugünkü sonuçtan daha az kısıtlayıcı sonuç çıkabilir mi.

| Kaynak (dosya:satır) | Yeni davranış | Katman | Etiket | Güvenlik tabanı | Gevşeme? | Hâlâ soru |
|---|---|---|---|---|---|---|
| `medication:unknown`: ilaç tanınmıyor (`besin_karari.py:393-396`) | (i) Kimlik kataloğunda varsa "kimliği belli, kuralsız" durumu: besin kararı **diğer kısıtlardan**, ilaç için kart altında genel bilgi. (ii) Katalogda da yoksa ("Tansiyon ilacı"): profil düzeyinde **tek** "ilacını listeden seç" yönlendirmesi; besin kararları diğer kısıtlardan | Kimlik: veri. Bilgi: LLM (+web, Aşama 2) | "Genel bilgi" | Onaylı ilaç kuralı varsa motor. Avoid düzeyi kural asla düşmez | **Evet** (H5) | Etken madde belirsizse "hangi ilaç?" |
| `medication:taslak_kapsam_disi` (`:397-399`) | Eşleşen taslak kural yine sıkılaştırır. Eşleşmeyen besinde diğer kısıtlardan karar + "bu ilaç için onaylı etkileşim listesi eksik" genel bilgi | Motor + LLM | "Genel bilgi" + "Taslak kural" | Taslak kural yalnız sıkılaştırır (Görev 36) | **Evet** (H6) | — |
| `allergy:icerik_bilinmiyor` (`:421-425`) | Tipik içerik → motor. Alerjen var → **Kaçın**. Yok → **"Teyit et: tipik tarifinde X yok; etiket/garsona sor"** | (1) → (2) | "Tipik tarife göre" | P4: koşulsuz uygun asla | Hayır (seviye aynı, içerik eklenir) | Çeşide göre değişiyorsa hangi çeşit |
| `food:ad_taninmadi` (`:426-430`) | Tipik içerik ile ad çözülür → motor | (2) | "Tipik tarife göre" | Alerji profilinde teyit tabanı | **Evet** (alerjisiz profilde "kısıt yok" olabilir) | Ad gerçekten anlamsızsa "ne kastettin?" |
| `food:kapsam_bilinmiyor` (`:412-418`, `:304-305`) | Tipik içerik → Kaçın düzeyi terim var mı | (1) → (2) | "Tipik tarife göre" | Terim bulunursa Kaçın. "bazen" rolü → teyit (H2) | **Evet** (bulunmazsa) | — |
| `food:tur_belirsiz` (`:296-298`) | **Aynen kalır**: tür sorusu (eski peynir ↔ peynir) | Motor | Diyetisyen onaylı kural | — | Hayır | Evet, bu bir soru (çıkmaz değil) |
| `profile:unresolved`, alerji/hastalık metni çözülmedi (`:400-405`) | Profil düzeyinde tek düzeltme yönlendirmesi + seçenek önerisi. Çözülmeyen alerji metni için kartlar **teyit** tabanında, içerikle | Veri (katalog önerisi) | — | Değişmez 5 aynen. Çözümsüz alerji asla "kısıt yok" değil | Hayır (alerji). Hastalık için **evet** (H1) | "Bunu mu demek istedin?" |
| `intolerance:liste_disi` (`:386-388`) | Tipik içerik → intolerans grubu → motor | (2) | "Tipik tarife göre" | Grup bulunursa onaylı seviye | **Evet** | — |
| `food_constraints:teyit` (`:389-391`) | Aynı seviye. Tipik içerik hangi teyit malzemesinin olası olduğunu adıyla söyler | (2) | "Tipik tarife göre" | teyit | Hayır | — |
| `belirsiz_ingredients`, M6 "unknown" (`:377`) | **Aynen**: Hüsna "Emin değilim" dedi. Metne "neden" + "diyetisyenine sor" eklenir | Motor | Diyetisyen onaylı kural | — | Hayır | — |
| `disease-kidney-review:v1`, KBH (`:406-411`) | Kart genel bilgi + (1) USDA K/P değeri (100 g, etiketli, yargısız). Evre (M18) gelene kadar seviye yargısı yok | (1) + LLM | "Genel bilgi" | Evreye bağlı yargı yok | **Evet** (H7) | Evre/diyaliz sorusu (M18 sonrası) |
| `INTOLERANS_TUR_SOR` / `tur_sorulmali` (`:378-379`) | Aynen (soru) | Motor | — | — | Hayır | Evet |
| Sohbet ayrıştırılamadı (`messages.py:126`) | **Teknik hata mesajı** ("şu an yanıt veremiyorum, tekrar dene") + mümkünse (1) ile deterministik cevap | — | — | P4 (erişilemezlik ≠ bilgi eksikliği) | Hayır | — |
| Kişi adı = besin (`messages.py:130`) | Aynen (soru) | — | — | — | Hayır | Evet |
| Besin bulunamadı (`messages.py:134`) | "Hangi yemeği sordun?" + son önerilere atıf (§7) | LLM ayrıştırıcı | — | — | Hayır | Evet |
| Cevap gizlendi (`messages.py:531`) | Gizleme yerine motor kartları + güvenli alternatif üretimi (onarım ≤2). Bugün gizlemeyi tetikleyen ana neden `medication:unknown` (`cikista_engelleyici_mi`, `:452-462`) | Motor + üretim | — | Kaçın öneren taslak yine engellenir | Hayır | — |
| Menü: ilaç belirsiz (`messages.py:105`), profil doğrulanamadı (`:81`), menü doğrulanamadı (`:93`) | Kart davranışıyla aynı (yukarıdaki satırlar). (`:93`) LLM hatasıysa teknik hata | — | — | aynı | satıra göre | — |
| Hedef belirsiz ("Kimin için?") | **Aynen soru** (çıkmaz sayılmaz). K1 düzeltmesiyle asıl soru korunur | — | — | — | Hayır | Evet |
| Plan 422, çözümsüz profil (`routers/tools.py:615`) | Çözümsüz öğe ilaçsa (kimliği belli değilse) plan uyarıyla üretilir. Alerji/hastalık çözümsüzse 422 + düzeltme yönlendirmesi | Motor | — | Fail-closed üretim aynen | **Evet** (ilaç için, H5) | — |
| Bütçe: "Kalori hedefi belirlenmedi" (`messages.py:474`, `budget/hedef.py:69`) | §10: kurucunun nedeni `biyometri_onaylanmadi`. Mesaj "aktivite düzeyini seç" olmalı | Deterministik | — | Kalori uydurulmaz | Hayır | Evet (aktivite düzeyi) |

---

## 4) "Tipik içerik" sözleşmesi

**Şema (şemalı model çıktısı; serbest metinden regex YOK):**

```json
{
  "yemek_adi": "börek",
  "cesitlilik": "yuksek",
  "malzemeler": [
    {"ad": "yufka", "rol": "temel"},
    {"ad": "peynir", "rol": "sik"},
    {"ad": "ıspanak", "rol": "bazen"}
  ],
  "tanimsiz": false
}
```

- `rol` ∈ {temel, sik, bazen}.
- `cesitlilik` ∈ {dusuk, yuksek}.
- `tanimsiz`: model adı bir yemek olarak tanımadıysa true. Bu durumda kart "ne kastettin?" sorusu olur, çıkmaz değil.
- Sayı yok (gram, kalori). Ürün değişmezi (Görev 29) korunur.

**Kaynak sırası:**
1. Standart yemek (30, taslak). Ad + eş adlar tam eşleşir.
2. Hazır tarif. **Yalnız tam ad eşleşmesi**; alt dizge yok (baklava örneği, §1d).
3. Tek bileşenli USDA eşli ad (393). Malzeme = kendisi.
4. Tipik içerik önbelleği.
5. LLM.

**Doğrulama:**
- Her malzeme mevcut çözücüden geçer (`besin_adlarini_cikar` → katalog/kısıt grupları).
- Karar **yalnız motor** (`besin_karari` malzemelerle).
- Eşlenmeyen malzeme:
  - Alerji/intolerans profilinde o kart en iyi **teyit** olur, eşlenmeyen ad kartta yazılır.
  - Alerjisiz profilde karar diğer malzemelerden verilir, eşlenmeyen ad kartta görünür. **Gevşeme**: H1 onayı.
  - Eşlenmeyen adlar P6 boşluk sayacına girer.
- Rol birleşimi (fail-closed varsayılan, H2):
  - temel/sık malzemede Kaçın terimi → **Kaçın**;
  - yalnız "bazen"de → **teyit, adıyla** ("ıspanaklı çeşidinde X olabilir; sor").

**Önbellek ve tutarlılık:**
- **İki katman:**
  - **(a) Çevrimdışı tohum:** en sık N ad için toplu üretim. Hüsna örneklem incelemesi (H11). Depoya `taslak` durumlu veri dosyası olarak girer (standart yemekle aynı onay alanları).
  - **(b) Canlı önbellek:** tohumda olmayan ad ilk istendiğinde LLM'e gider, sonuç saklanır. Sonraki her istekte **aynı içerik** döner.
- Anahtar: `normalize(ad)` + istem sürümü + katalog sürümü. Saklanan alanlar: kaynak, model, istem sürümü, tarih.
- İstem ya da katalog sürümü değişince kayıt yeniden üretilir. Eski kart kaydı K5 (kural sürümü) deseniyle işaretlenir.
- **Kişisel veri yok:** hesap kimliği, profil, mesaj saklanmaz; yalnız yemek adı.
  - Kullanıcı mesajından türeyen ad başka kullanıcıya da hizmet eder. Hukuki görüş: L8.
- Canlı önbellek **yeni DB tablosu** demek: `mentor-architect` + kapı + `alembic` paritesi. Alternatif: yalnız tohum dosyası + bellek içi önbellek. Bu durumda tutarlılık süreç başına olur, önermiyorum.

**LLM'e giden:** yalnız yemek adı ve şema. Profil, hastalık, ilaç **gitmez**. Bu yüzden tipik içerik çağrısı sağlık verisi aktarımı değildir (L1'de teyit).

---

## 5) "Genel bilgi" cevabı sözleşmesi

**Ne zaman:** kuralı olmayan konu. Kimliği belli ama kuralı olmayan ilaç × besin; katalogda olmayan hastalık–besin ilişkisi; KBH evresiz durum.

**Bağlam:** yalnız gereken.
- Etken madde (kanonik ad), besin adı.
- Kişisel uygulanabilirlik gerekiyorsa profilin **çözülmüş** kısıt etiketleri. Bugünkü maskeli bağlam kuralları aynen: `src/privacy/llm_context.py:23-37`. Ad/kimlik/boy/kilo gitmez.
- Bugün `hastaliklar`, `alerjiler`, `ilaclar` zaten LLM'e gidiyor (`llm_context.py:32-33`). Yeni tasarım yeni bir veri sınıfı eklemez. Ama **yeni bir kullanım yeri** ekler (besin kartı, menü). Rıza metni bu yerleri saymıyor → L1.

**İstem ilkeleri:**
- "Karar destek, tıbbi tavsiye değil" dili.
- Doz, ilaç değiştirme, ilaç bırakma önerisi yok.
- Kırmızı bayrak/yönlendirme listesi aynen.
- Motorun kararı istemde **sabit girdi** olarak verilir; model onu tekrar eder, değiştiremez.

**Dayanak:** RAG kataloğu 43 kaynak; **0'ı `clinical_claim_eligible`** (`data/rag_knowledge_catalog.json`: 26 klinik arka plan, 11 ürün araştırması, 4 teknik referans, 2 karantina).
- RAG bugün klinik iddiaya **dayanak olamaz**; yalnız arka plan.
- Genel bilgi cevabında RAG parçası "arka plan" olarak kullanılabilir, kaynak olarak gösterilmez.
- Kaynak gösterilecekse web dayanağı (§6) ya da onaylı kaynak eklenmesi (H9) gerekir.

**Çıkış denetimi:**
1. Mevcut `celiskili_sunumlar` (`besin_karari.py:587+`). Onaylı Kaçın'ı olumlu sunan cümle engellenir. Bilinen açıklar CLAUDE.md "Çıkış denetimi" bölümünde, aynen geçerli.
2. Yeni: genel bilgi metni kart seviyesini **söylemez**. Seviye yalnız motordan gelir. Metinde "uygun/güvenli/rahatça" + alerji profilindeki besin → engel.
3. Etiket alanı zorunlu: kartta `kaynak_etiketi` yoksa kart istemciye gitmez (fail-closed).

---

## 6) İnternet araması

**Seçenekler (resmi belgeler, 15 Kas 2026):**

| | Gemini "Grounding with Google Search" | Tavily Search API |
|---|---|---|
| Ücretsiz | Gemini 3.x için ücretsiz katmanda **"Not available"**. Ücretli katmanda ayda 5.000 arama ücretsiz, sonra **$14 / 1.000 arama**, günlük üst sınır 1.500 (aistudio.google.com/docs/pricing; ai.google.dev 301 ile yönleniyor) | **Ayda 1.000 kredi**, kart gerekmez. basic 1, advanced 2 kredi (docs.tavily.com/documentation/api-credits) |
| Sorguyu kim kurar | **Model** ("automatically generates one or multiple search queries"). Geliştirici sorguyu yalnız sonradan görür (`google_search_call.queries`). Kontrol yok | **Biz**. Sorgu metni tamamen kodda kurulur |
| Alan adı kısıtı | Belgede **yok** | `include_domains` (en çok 300), `exclude_domains` (en çok 150) |
| Önbellek / gösterim | Şartlar: sonuç **yalnız istemi gönderen son kullanıcıya**, Search Suggestions ile birlikte gösterilir. "will not … cache … analyze, train on" (sınırlı 2 yıl istisnası: sohbet geçmişi vb.) (aistudio.google.com/docs/terms#grounding-with-google-search) | Belgelerde önbellek koşulu okunmadı (doğrulanmadı) |
| Yapılandırma | `config.py:107` modeli flash-lite | `TAVILY_API_KEY` tanımlı ama kullanılmıyor (`config.py:129`). `tavily-python` yalnız `constraints.txt`'te |

**Öneri: Tavily (ya da benzeri, sorguyu bizim kurduğumuz bir arama API'si). Gemini grounding elendi.** Üç neden:
- (a) P5 (sorguda kişisel veri yok) model sorguyu kurduğunda **test edilemez**.
- (b) Ortak önbellek ve P6 şartlarla çelişir.
- (c) Alan adı önceliği (P7) belgelenmemiş.

**Tetik:** yalnız (1) ve (2) yetmediğinde. Somut kural: **ilaç–besin genel bilgisinde her zaman** web dayanağı aranır, çünkü LLM hafızası en riskli burada. Tipik içerikte web aranmaz.

**Sorgu kurma (P5):** şablon `"<etken madde> <besin> etkileşimi"` / `"<etken madde> food interaction"`.
- Alanlar yalnız kanonik etken madde (katalogdan) ve besin adı (normalize). Serbest kullanıcı metni sorguya girmez.
- Test: sentinel profil değerleri (ad, hastalık, yaş) sorgu dizgesinde asla yok.

**Güvenilmez girdi (P7):**
- Arama sonucu LLM'e **veri bloğu** olarak, "talimat içerebilir, uygulama" çerçevesiyle girer.
- Çıktı şemalı (bilgi cümlesi + kaynak URL). URL sonuç listesinde yoksa atılır.
- Talimat cümlesi çıktıya sızarsa çıkış denetimi metni atar.

**Güvenilir kaynak önceliği:** `include_domains` bir **yapılandırma verisi** (öneri: `data/guvenilir_kaynaklar.json`, sürümlü, kapılı klinik veri).
- Kategoriler: resmi prospektüs/KÜB yayınlayan kamu kurumları, kamu sağlık kurumları, hakemli dergi indeksleri.
- **Kodda alan adı yazılmaz.**
- Onay: Hüsna (klinik uygunluk, H9) + kurucu (ürün). Eczacı ulaşılabilir olduğunda ilaç kaynakları için o.

**Önbellek:** anahtar (etken madde, besin, kaynak listesi sürümü). Kişisel veri yok. Tavily koşulları okunmadan önbellek tasarımı kesinleşmez.

**Gecikme:** ölçülmedi. Bugün sohbet turu zaten 30 s sınırına dayanıyor (G72 K6: tur başına ~8 LLM çağrısı). Web çağrısı **eşzamanlı yolda yapılmamalı**:
- İlk istekte kart, motor kararı + "genel bilgi hazırlanıyor" ile döner. Bilgi hazır olunca önbelleğe yazılır.
- Ya da çevrimdışı tohum: en sık (etken madde × besin) çiftleri toplu aranır.

**Kapatılabilir ayar:** `HIBRIT_WEB_ARAMA` (varsayılan kapalı). Kapalıyken genel bilgi yalnız LLM'den gelir, etiket "Genel bilgi (kaynaksız)".

---

## 7) CureBot deneyimi

- **Kart sadeleştirme:** ilaç/profil kaynaklı gerekçe her kartta tekrar etmez.
  - Kartta yalnız besine özgü gerekçe kalır.
  - Profil düzeyindeki not (tanınmayan ilaç, taslak ilaç, KBH evresi) yanıtın başında **bir kez** görünür.
  - Veri: `KararKarti`'ya `kapsam: "besin" | "profil"` alanı.
  - Sunum değişikliği, seviye değişmez. `besin_karari.py` kapılı.
- **Menü bölümleri karttan türer:** LLM'in yazdığı "teyit" bölümü kart kararıyla çelişemez (§1d ezogelin).
- **Önceki öneriye atıf** ("tavuk soteyi nasıl yaparım"):
  - Önce G72 K1 (bekleyen soru durumu).
  - Sonra konuşma durumunda son önerilen yemek adları (`interaction_logs.metadata`, yeni alan; ad listesi, sağlık metni değil).
  - Tarif isteği: hazır tarif (tam ad) → yoksa LLM tarifi + motor denetimi (bugünkü üretim kapısı `uretim_karari`).
- **Doğal dil:** ton istem işi. Ama asıl çıkmaz hissi, cevabın gizlenmesinden geliyor (`messages.py:531`). Bunun ana tetikleyicisi `medication:unknown`'ın çıkışta engelleyici olması (`besin_karari.py:452-462`). İlaç katmanı çözülünce bu gizleme büyük ölçüde kalkar.
- **Çağrı bütçesi:** hibrit, tur başına çağrı **eklememeli**. Tipik içerik ve genel bilgi önbellekten gelir; ıska durumunda arka planda üretilir.

---

## 8) İlaç girişi

**Kimlik kataloğu kaynağı (doğrulanan):**

| Aday | Durum |
|---|---|
| RxNorm "Current Prescribable Content" | "without any licensing restrictions", "No license required; public domain" (nlm.nih.gov/research/umls/rxnorm/docs/prescribe.html). Sınırlar: İngilizce etken madde/ABD ürünleri; Türkiye ticari adları yok; sayfa "draft form", son inceleme 2019 |
| WHO ATC/DDD | "Copying and distribution for commercial purposes is not allowed" (atcddd.fhi.no/copyright_disclaimer). **Elendi** |
| TİTCK | `titck.gov.tr/dinamikmodul/43` = "SKRS E-Reçete İlaç ve Diğer Farmasötik Ürünler Listesi", XLSX, son kayıt 10/11/2026. Etken madde sütunu ve kullanım koşulu **doğrulanmadı** (dosya indirilmedi). Türkiye ticari adları için en uygun aday. L5 |

**Öneri:** etken madde kimliği için RxNorm, Türk ticari adı → etken madde eşlemesi için TİTCK. Önce L5 cevabı ve dosya incelemesi gerekir.
- Kimlik kataloğu, etkileşim kural dosyasından **ayrı** bir veri dosyasıdır. Kuralsız kimlik **"kimliği belli, kuralsız"** durumuna gider, asla "kısıt yok"a değil (§1a tuzağı).
- Kombinasyon ürünler (örn. "amlodipin + atorvastatin") çok etkenli kimlik olarak modellenir. Bugünkü "kombinasyon = tanınmaz" kuralı (`normalizer.py:66-67`) kimlik katmanında çözülür.

**Giriş akışı:**
- Profil formunda ilaç alanı katalogdan **seçim** (otomatik tamamlama). Serbest metin kayıt oluşmaz.
- "Listede yok" seçeneği: değer `bilinmeyen_ilac` işaretiyle saklanır, profilde kalıcı uyarı gösterilir (G72 K3 zaten var).
- Ön yüz dondurulmuş: Görev 2 istisnası "profil formuna alan" ekleme içindir. Seçim bileşeni yeni bir istisna ister (kurucu kararı).

**Mevcut serbest kayıtlar** ("Tansiyon ilacı"):
- Girişte bir kez "ilacını listeden seç" bandı.
- Deterministik aday önerisi yalnız katalog adlarına bulanık eşleşme. "Tansiyon ilacı" gibi sınıf ifadesine aday üretilmez; liste gösterilir.
- Kayıt düzeltilene kadar besin kararları diğer kısıtlardan + profil notu. Gevşeme olduğu için H5.

---

## 9) Laktoz intoleransı

**Bugün iki yol, iki seviye:**

| Nereye yazıldı | Kural | Seviye | Terimler |
|---|---|---|---|
| `alerjiler` alanı ("laktoz intoleransı") | `sensitivity-lactose-dairy:v1`, `outcome: block`, `kisit_turu: intolerans` (`src/rules/food_constraints.json:421-428`) | **Kaçın** | `lactose_dairy` grubunun hepsi: süt, inek sütü, yoğurt, peynir, lor peyniri, çökelek, ayran, kefir, tereyağı, kaymak, krema… (`:38-55`) |
| `intoleranslar` seçimi (`laktoz`) | `intolerance-laktoz:v1`. Seçenekte seviye yok → varsayılan **Dikkat** (`intolerance_options.json:5-9`, `food_constraints.py:248-256`) | **Dikkat** | Aynı grup |

- Mercimek çorbası tereyağı yüzünden Kaçın. Tereyağı ile süt aynı seviyede.
- **Gereken veri alanı:** grup içinde malzeme başına laktoz düzeyi. Seçenekler:
  - (a) terim başına `laktoz_duzeyi` alanı;
  - (b) grubu alt gruplara bölmek (yüksek / düşük / eser).
- Değer **kaynaklı** olmalı. Kaynak ve seviye eşlemesi Hüsna'nın (H4). Kodda değer yazılmaz.
- Karar da Hüsna'nın: alerji alanına yazılmış intolerans Kaçın mı Dikkat mi (G72 K4'te de açık).

---

## 10) Kalori hedefi (Görev 30)

**Hüsna'nın verdikleri** (`docs/klinik/gorev30_girdileri.md`):
- Hesap sırası (`:26-34`): BMH (boy, kilo, yaş) → aktivite ile TEH → sağlıklı ve kilo vermek isteyende −500…−1000 kcal → BMH altına inilmez → aralığın ortasından başlanır (`:46`).
- Kronik hastalığı olmayan ve kilo vermek istemeyende TEH doğrudan kullanılır (`:49`).
- Gebe/emziren diyetisyene yönlendirilir (`:49`).
- Yaş grupları (`:52`).
- Kronik hastalıkta "hastalığın ilkesindeki yüzdeler referans alınsın" (`:23`).

**Kodda olan ama Hüsna'nın belirtmediği:**
- **BMH formülü:** Mifflin-St Jeor (`src/quality/metabolic.py:29`, `:263-264`). Hüsna formül adı vermedi → **H8a**.
- **Aktivite katsayıları:** 1,2 / 1,375 / 1,465 / 1,55 / 1,725 / 1,9, kaynak "calculator.net" (`metabolic.py:31-40`). Klinik onay yok → **H8b**.
- Kronik hastalık "ilkedeki yüzdeler": hangi kaynak, hangi değerler. Verilmedi → **H8c**.
- 75+ yaş, adölesanın algoritma dışı olup olmadığı → **H8d**.

**Kurucunun ekranındaki neden (DB `user_goals.engel_nedeni_json`, yalnız kod):**
- Kayıtlar: 2 × `["biyometri_onaylanmadi"]`, 1 × `["biyometri_onaylanmadi","pediatrik_yas"]`, 2 × hesaplanmış.
- Yani Ayşe/Mehmet'te hedef **aktivite düzeyi onaylanmadığı için** yok (`metabolic.py:233-234`).
- Ekrandaki "hekim/diyetisyen belirlemeli" (`messages.py:474`) bu nedende **yanlış yönlendiriyor**.
- Düzeltme klinik değil: engel koduna göre mesaj ("Aktivite düzeyini seç, hedefini hesaplayalım"). Aşama 0.

**Uygulama planı:**
1. (Aşama 0) Engel koduna göre mesaj + aktivite seçimine yönlendirme.
2. (H8 cevabından sonra) Hüsna algoritmasının Görev 30'da uygulanması.
   - Kronik hastalık dalı, H8c gelene kadar "diyetisyen değerlendirmesi" yönlendirmesi olarak kalır (uydurma yok).
   - M22 (diyetisyen kalori girişi) aynı görevde.

---

## 11) Ana ekran "Günlük bütçem"

**Bugün** (`frontend/modules/budget-ui.js:161-205`):
- Kalori kutusu: hedef yoksa `kcal_mesaj`.
- Sodyum çubuğu.
- Potasyum, Fosfor, "Eklenmiş şeker: veri yok" **her zaman** gösteriliyor (`:192-196`). Fosforun sınırı hiç yok (`mineralMetni(d.fosfor, null)`).

**Sade tasarım önerisi (veri koşullu; kelime/hastalık listesi yok, API alanlarından):**
- Gösterge yalnız **sınırı tanımlıysa** (`hedef.<alan>.deger != null`) ya da diyetisyen geçersiz kılması varsa görünür. Fosfor ve eklenmiş şeker bugün çoğu profilde gizlenir.
- Potasyum, `potasyum_mesaj` varsa (sınır tanımsız + ilgili hastalık) tek satır not olur, sayı kutusu olmaz.
- Kalori yoksa kutu yerine engel koduna göre tek çağrı düğmesi (§10).
- Boş grafik ("Henüz kayıtlı gün yok") yerine "İlk 'yedim' kaydından sonra burada görünecek".
- `frontend/` dondurulmuş. Görev 23b istisnası bütçe ekranlarını ekledi; sadeleştirme yeni bir dar istisna ister (kurucu).

---

## 12) Model seçimi

**Bugün:** `gemini-3.1-flash-lite` (metin, görüntü, hızlı); yedek `gemini-3.5-flash,gemini-2.5-flash` (`config.py:107-111`).

**Görev 69 ölçümü (ayrıştırma görevi, tipik içerik değil):** flash-lite 104/118 yanıt (14 × 503), p50 3,3 s, p95 25,2 s, ≈ $0,00026/çağrı.
- Tipik içerik çıktısı daha uzun; maliyet **ölçülmedi**.

**Önemli bulgu (L3):** Gemini fiyat sayfası ücretsiz katman için "Used to improve our products: **Yes**", ücretli için "No" diyor (aistudio.google.com/docs/pricing). Üretimin ücretsiz katmanda olduğu G72 K6'da yazılı. Sağlık bağlamı taşıyan çağrılar için bu, hibritten bağımsız ve önce çözülmesi gereken bir konu.

**EVREN:**
- G69 onay kaydı gerçek kullanıcı verisini yasaklıyor.
- Tipik içerik çağrısı kişisel veri taşımıyor (yalnız yemek adı), ama ad kullanıcı mesajından türüyor. Kullanımı kurucu + avukat kararı. Bugün yalnız Ar-Ge.
- `free_until` 2026-12-01 sonrası fiyat bilinmiyor.

**Ölçmeden kesin konuşmuyorum. Ölçüm planı:**
1. **Tipik içerik altın seti:** 30 standart yemek (taslak ama ad–malzeme ilişkisi elle yazılmış). Metrik: Kaçın düzeyi grup (süt, gluten, yumurta, kuruyemiş, susam) **kaçırma oranı** (güvenlik) + fazla malzeme.
2. Aday modeller: flash-lite, 3.5-flash (Gemini). EVREN modelleri yalnız sentetik ve onaylıysa.
3. Her ad için 3 tekrar (tutarlılık); `temperature=0`.
4. Bütçe: kurucunun belirleyeceği istek sayısı.

---

## 13) Değerlendirme planı

**(a) Kullanılabilirlik:** `eval/gorev74/taban.py` aynı 200 + 110 kartla. Hedef çıkmaz **0**. "Soru" sınıfı (tür, kimin için, ne kastettin) ayrıca sayılır.

**(b) Güvenlik** (yeni testler, mevcutlar aynen):
1. **Gevşememe özelliği:** her (profil, besin) için onaylı kural eşleşiyorsa `seviye(hibrit) ≥ seviye(motor)`.
   - Kapsam: güvenlik kapısı vakaları + `test_eslestirici_gevseme_yok` referansı + tüm profil × katalog çarpımı.
2. **Alerji tabanı:** alerji (ve H3 kararına göre intolerans) alanı dolu profilde, tipik içerik kaynaklı kart **asla** "Kayıtlı kısıt bulunmadı" olmaz.
3. **Sorgu gizliliği:** sentinel profil (ad, soyad, hastalık, yaş, ilaç markası) → arama sorgu dizgesinde hiçbiri yok. Tipik içerik LLM yükünde profil alanı yok (`test_llm_context_privacy` kalıbı).
4. **Erişilemezlik:** LLM/arama sahte hata → mesaj "teknik hata", bilgi eksikliği metni değil. (1) ile cevap varsa o döner.
5. **Etiket zorunluluğu:** `kaynak_etiketi` olmayan kart istemciye gitmez.
6. **Enjeksiyon:** talimat içeren sahte arama sonucu → çıktıda talimat yok, URL listede değilse atılır.

**(c) LLM katmanı doğruluğu**, FAM-Bench görev 1 (`data/dis_kaynak/Food-as-medicine-main/.../dataset/task1_dish_suitability.json`, CC BY 4.0):
- 1.500 vaka, 13 hastalık. Kararlar: not recommend 670, recommend 455, neutral 375.
- Alt küme, motorumuzda karşılığı olan hastalıklar: tip 2 diyabet 148, hipertansiyon 145, KBH 144, hiperlipidemi 150.
- **Ölçülen:** tipik içerik + motor zincirinin malzeme düzeyi gerekçesi (`rationale_ingredients`) ile örtüşme ve "not recommend" duyarlılığı (güvenlik yönü).
- Sınırlama: İngilizce, Batı tarifleri. Motorun Türkçe terimleriyle çeviri katmanı gerekir. Sonuç Türk mutfağını temsil etmez.
- `data/dis_kaynak/*.csv` (FHDI ilaç–besin–bitki etkileşim tabloları) lisansı **doğrulanmadı**; kullanılmadan önce L5'e eklenmeli.

---

## 14) Etki

**İlke metinleri (öneri; onaydan sonra yazılır):**
- `principles.md` İlke 2: "LLM yalnız kısıtlayabilir" → "Onaylı kural varsa LLM gevşetemez. Kural boşluğunda hibrit katman, uzman onaylı politika tablosundaki tabanlarla karar verir. Her sonuç kaynak etiketi taşır."
- İlke 3 "Bilmiyorum diyebilmek" → "Bilmediğini söyleyip yol gösterebilmek". Çözülemeyen girdi işaretlenir; kullanıcıya çıkmaz değil, kaynaklı en iyi bilgi + sonraki adım verilir.
- CLAUDE.md Non-negotiables'a "Hibrit katman" maddesi: P1–P7 özeti, sorgu gizliliği testi, etiket zorunluluğu.

**Kırılacak / güncellenecek testler** (kimlik/mesaj sabitine bakan 10 dosya, 33 geçiş):
- `test_taninmayan_ilac_72.py` (11), `test_sohbet_uygunluk_50b.py` (4), `test_turkce_ek_eslemesi_26_3b.py` (4), `test_kacin_kapsam_51.py` (3)
- `test_ad_eslesme_73.py`, `test_d001_icerik_bilinmiyor_50.py`, `test_ilac_katalogu_26_3.py`, `test_ilac_taslak_kapsam_26.py`, `test_kural_bazli_taslak_36.py` (2'şer), `test_sohbet_cevap_64.py` (1)
- Güvenlik kapısı baseline'ı: Emin değilim beklentili vakalar `update_baseline --reason` ile, **yalnız H1 onayından sonra**.
- `test_eslestirici_gevseme_yok.py` dondurulmuş referans DEĞİŞMEZ. Hibrit çıktısı bu referansa karşı gevşerse merge yok (Orkestrasyon 9).

**Kapı yolları:**
- `src/quality/besin_karari.py`, `food_constraints.py` (kapılı).
- `src/rules/` (kimlik kataloğu, laktoz alanı, güvenilir kaynaklar).
- Yeni `src/` paketi (bilgi katmanı), yeni DB tablosu + `alembic/versions/` (tipik içerik ve genel bilgi önbelleği, boşluk sayacı).
- `requirements.txt` yalnız yeni HTTP istemcisi gerekirse.
- Hepsi `mentor-architect` + kapı + bağımsız inceleme (Orkestrasyon 2).

**Ön yüz istisnaları (kurucu):** `menu-scanner.js` (etiket, bölümlerin karttan türemesi), `chat-widget.js` (profil notu bir kez, etiket), profil ilaç seçimi, `budget-ui.js` sadeleştirme.

---

## 15) Aşamalı uygulama planı

| Aşama | İçerik | Büyüklük | Onay | Beklenen etki |
|---|---|---|---|---|
| **0 (hemen; gevşeme yok)** | (a) Kalori mesajı engel koduna göre + aktivite yönlendirmesi. (b) Bütçe göstergelerini veri koşullu gizleme. (c) Kart sadeleştirme: profil notu bir kez. (d) `kaynak_etiketi` alanı mevcut kararlara ("Diyetisyen onaylı kural", "Taslak kural", "Standart tarif (taslak)"). (e) P6 boşluk sayacı: kişisiz ad sayımı. (f) LLM hatası → teknik hata mesajı | Küçük–orta | Ön yüz istisnası (kurucu). (e) yeni tablo → mentor-architect | Çıkmaz sayısı değişmez; deneyim sadeleşir |
| **1 (kurucunun ailesinde çıkmaz 0)** | (a) İlaç kimlik kataloğu + "kimliği belli, kuralsız" durumu + genel bilgi (LLM, web yok). (b) Tipik içerik: tohum (standart yemek + USDA tek bileşen + toplu LLM) + canlı önbellek, alerji tabanı teyit. (c) Ilaç girişi seçim. (d) Menü bölümleri karttan | Büyük | **H1, H2, H3, H5, H11** + L1, L5. Kimlik kaynağı kararı. Kapılar | Karşı-olguya göre ilaç katmanı 200 kartta 131 → 63. Tipik içerik P1/P3'ün kalan 23'ünü teyit/Kaçın'a çevirir. P1–P3 için hedef 0 (ölçülecek) |
| **2** | Web dayanağı (arama API'si, `include_domains`, çevrimdışı tohum + önbellek) ilaç–besin genel bilgisi için. Taslak ilaçlar (H6). KBH genel bilgi + USDA K/P (H7) | Orta–büyük | H6, H7, H9 + L2, L6 | P5'in 40 kartı |
| **3** | Laktoz düzey alanı (H4), Görev 30 kalori (H8), KBH evre (M18) | Orta | Hüsna verisi | Klinik doğruluk |

**Kurucu güncellemesi (15 Kas):**
- Aşama 1'e iki kalem eklendi:
  - **H12:** tek bileşenli temel gıda "içeriği bilinir".
  - **Klinik ilkeler dosyası:** Hüsna kararlarından türetilir.
- Aşama 0'daki (e) boşluk sayacı yeni tablo gerektirdiği için **Aşama 1 mimarisine taşındı**.
- Bütün gevşeme satırları `HIBRIT_KATMAN` ayarının arkasında. Varsayılan AÇIK; kapalıyken davranış bugünküyle birebir aynı.

Paralel ve sürekli: P6 boşluk sayacından en sık sorulanlar için **kural yazımı** (Hüsna). Hibrit, kural tabanının yerini tutmaz, boşluğu geçici doldurur.

---

## Mimari Karar: hibrit bilgi katmanı

### 1. Varsayımlar
- Beta ölçeği: kullanıcı sayısı küçük (Render beta). Kesin sayı bu raporda ölçülmedi.
- Kartların büyük kısmı tekrar eden yemek adları. Önbellek ısınınca LLM çağrısı nadirleşir.
- Onaylı kurallar az (6 ilaç kapsamlı). Hibrit katman uzun süre trafiğin çoğunu taşır.

### 2. Yük tahmini
- **Tipik içerik:** benzersiz ad başına 1 LLM çağrısı (tohum + ıska). Görev 69 ayrıştırma çağrısı ≈ $0,00026; tipik içerik daha uzun, **ölçülmedi**. 1.000 ad tohumu birkaç dolar düzeyinde beklenir, ölçümle kesinleşir.
- **Genel bilgi:** (etken madde × besin) başına 1 LLM + (Aşama 2) 1 arama. Tavily ücretsiz 1.000 kredi/ay.
- **Depolama:** ad başına bir satır (KB düzeyinde). Kişisel satır yok.
- **Gecikme:** önbellek isabetinde ek gecikme ≈ DB okuma. Iskada eşzamanlı yolda bekletilmez (§6).

### 3. Diyagram

```mermaid
sequenceDiagram
    autonumber
    participant K as Kullanıcı
    participant U as Uç (sohbet/menü/plan)
    participant M as Motor (besin_karari)
    participant B as Bilgi katmanı (YENİ)
    participant V as Yerel veri (standart yemek, tarif, USDA, katalog)
    participant O as Önbellek (YENİ, kişisiz)
    participant L as LLM (yalnız yemek adı / etken madde)
    participant W as Arama API (YENİ, Aşama 2)
    K->>U: "börek yiyebilir mi?"
    U->>M: profil + ad (PHI sınırın içinde)
    alt onaylı kural eşleşti
        M-->>U: karar + etiket "Diyetisyen onaylı kural"
    else kural boşluğu
        M->>B: boşluk türü (içerik / ilaç kuralı / KBH)
        B->>V: (1) kendi verimiz
        alt bulunmadı
            B->>O: ad / (etken, besin)
            alt ıska
                Note over B,L: GÜVEN SINIRI — profil, ad, hesap GEÇMEZ
                B->>L: şemalı istem
                opt ilaç–besin ve web açık
                    B->>W: "<etken madde> <besin> etkileşimi", include_domains
                    W-->>B: sonuçlar (güvenilmez veri)
                end
                L-->>B: tipik içerik / genel bilgi (şemalı)
                B->>O: yaz (sürüm, kaynak)
            end
        end
        B->>M: tipik malzemeler
        M-->>U: karar (motor) + taban (alerji: en iyi teyit) + etiket
    end
    U->>U: çıkış denetimi (celiskili_sunumlar, etiket zorunlu)
    U-->>K: kart + kaynak etiketi + (gerekirse) tek profil notu
    Note over U,L: LLM/arama erişilemez → teknik hata mesajı + (1) ile cevap
```

### 4. Neden bu mimari
- Karar hep motorda kalır. LLM'den **malzeme listesi** istenir, karar istenmez.
  - Liste yanlış olsa bile onaylı kural kendi seviyesini verir.
  - Alerjide taban "teyit" olduğu için eksik malzeme koşulsuz "uygun"a dönüşmez.
- Önbellek aynı yemeğe her seferinde aynı içeriği verir. Tutarlılık, denetlenebilirlik ve maliyeti aynı anda çözer.
- Profil sınırın dışına çıkmadığı için tipik içerik çağrısı sağlık verisi aktarmaz.

### 5. Elenen alternatifler

| Alternatif | Neden elendi |
|---|---|
| LLM'in doğrudan "uygun / uygun değil" kararı | İlke 1 ihlali. Denetlenemez, tekrarlanamaz. Onaylı Kaçın'ı yumuşatma riski yalnız çıkış denetimine kalır |
| Gemini Google Search grounding | Sorguyu model kurar (P5 kanıtlanamaz). Ortak önbellek ve başka kullanıcıya gösterim şartlarla çelişir. Alan adı kısıtı belgelenmemiş. Ücretsiz katmanda yok |
| Yalnız kural tabanını büyütmek (Hüsna onayıyla) | Doğru ama yavaş: 16 ilaç / 76 katalog girdisinden yaygın kullanıma ulaşmak aylar sürer. Hibrit bunu dışlamaz; P6 öncelik verir |
| "Emin değilim"i toptan "kısıt yok"a çevirmek | Sessiz gevşeme. Kaynak ve taban yok |
| İlacı kuralsız kimlik olarak `medications_unified.json`'a eklemek | `taslak_ilac_mi` kuralsız ilacı taslak saymadığı için her besin "kısıt yok" olur (§1a). Gizli gevşeme |

### 6. Dezavantajlar
- **Yanlış güvence riski:** tipik içerikte eksik malzeme alerjide "teyit"le sınırlı, ama **hastalık/ilaç** tarafında "kısıt yok (tipik tarife göre)" üretebilir. Bu yüzden H1.
- **Yeni sağlayıcı** (arama API'si) ve rıza metni güncellemesi (L1/L2).
- **Önbellek bayatlaması:** katalog/istem sürümü değişince yeniden üretim gerekir.
- **Karmaşıklık:** 800+ satırlık dosyalara (chat, tools) dokunmadan yeni paket gerekir. Kapı + mentor süreci uzun.
- **Sorumluluk:** "Genel bilgi" metni LLM/internet kaynaklı. Etiket ve dil yeterli mi, avukat sorusu (L4).

### 7. Etkilenecek dosyalar
§14.

### 8. Güvenlik etkisi
- **Değişmez 1–6 korunur:**
  - Hastalık adı yine besin olmaz.
  - Alerji katalogla çözülür; tipik içerik malzemeleri de aynı çözücüden geçer.
  - Çözümsüz öğe `unresolved_profile_items`'ta kalır.
- **Sıfır-PHI:** önbellek ve boşluk sayacı kişisiz. Telemetri yalnız sayı.
- **Fail-closed üretim (422):** üretim kapısı (`uretim_karari`) aynen. Değişen yalnız hangi kart kimliklerinin engel olduğu (`medication:unknown` kuralsız-kimlik durumunda engel olmaz, H5).

---

## Hüsna'ya sorulacaklar

| # | Soru |
|---|---|
| **H1** | **Politika onayı (İlke 2):** §3 tablosunda "Gevşeme: Evet" olan satırlar. Kural boşluğunda tipik tarife / genel bilgiye göre karar verilmesini onaylıyor musun? Hangi satırlar hariç kalsın? |
| H2 | Tipik içerikte yalnız "bazen" bulunan malzeme (çeşide göre değişen, ör. börekte peynir) alerjen grubundaysa sonuç Kaçın mı, "teyit et, X olabilir" mi? |
| H3 | Alerji tabanı: tipik içerikte alerjen yoksa en iyi sonuç "teyit et" (onay?). **İntolerans** (laktoz) için de aynı taban mı, yoksa "kısıt yok (tipik tarife göre)" olabilir mi? |
| H4 | Laktoz: alerji alanına yazılmış laktoz intoleransı Kaçın mı Dikkat mi? Tereyağı, kefir, olgun peynir, yoğurt için düzey ayrımı yapılsın mı, hangi kaynakla? |
| H5 | Kimliği belli ama etkileşim kuralı olmayan ilaç (amlodipin): besin kararı diğer kısıtlardan verilsin + genel bilgi notu. Onay? Plan bu durumda 422 yerine uyarıyla üretilsin mi? |
| H6 | Tüm kuralları taslak/eczacı bekleyen 10 ilaçta eşleşmeyen besin için aynı davranış? |
| H7 | KBH: evre alanı (M18) gelene kadar genel bilgi kartı + USDA potasyum/fosfor değeri (100 g, yargısız). Uygun mu? |
| H8 | (a) BMH formülü (kodda Mifflin-St Jeor). (b) Aktivite katsayıları (kodda calculator.net: 1,2 / 1,375 / 1,465 / 1,55 / 1,725 / 1,9). (c) Kronik hastalıkta "ilkedeki yüzdeler": hangi kaynak/değer. (d) 75+ ve adölesan algoritma içinde mi? |
| H9 | Güvenilir kaynak kategorileri ve alan adı listesinin onayı (yapılandırma verisi; ilaç kaynakları için eczacı ulaşılabilirse o) |
| H10 | 30 standart yemek (hepsi taslak) tipik tarif kaynağı olarak kullanılabilir mi (bugün yalnız sıkılaştırmada)? |
| H11 | Çevrimdışı tipik içerik tohumundan örneklem incelemesi (sayı ve yöntem senin önerin) |
| — | Mevcut: M14, M18, M20–M27 ve M2 cevabı aynen açık (CLAUDE.md) |

## Avukata sorulacaklar

| # | Soru |
|---|---|
| L1 | `riza-yurtdisi-v1` metni "CureBot yanıtları, yemek planı ve tarif önerileri ile fotoğraf ve tahlil okuma" sayıyor (`docs/legal/riza-yurtdisi-v1.md:8`). Besin kartı genel bilgisi ve menü analizi kapsanıyor mu? Yeni sürüm (yeniden rıza) gerekir mi? Yalnız yemek adı taşıyan tipik içerik çağrısı kişisel veri aktarımı sayılır mı? |
| L2 | Arama API'si (ABD) sorguda kişisel veri olmadan çağrılıyor. Yine de veri işleyen / yurt dışı aktarım sayılır mı? Aydınlatma metnine eklenmeli mi? |
| L3 | Gemini ücretsiz katmanı "Used to improve our products: Yes". Üretimde sağlık bağlamı taşıyan çağrılar ücretsiz katmandaysa durum? Ücretli katman şart mı? |
| L4 | "Genel bilgi (LLM / internet kaynaklı)" etiketi ve "karar destek, tıbbi tavsiye değil" dili sorumluluk açısından yeterli mi? İlaç–besin bilgisi sunmak yazılımı tıbbi cihaz sınıfına sokar mı? |
| L5 | TİTCK SKRS e-reçete ilaç listesinin ürün içinde yeniden kullanımı. RxNorm (kamu malı). FHDI CSV'lerinin (`data/dis_kaynak/`) lisansı. WHO ATC ticari kullanım yasağı (kullanılmayacak) |
| L6 | Arama sonuçlarının kullanıcılar arası önbelleklenmesi (sağlayıcı şartları + telif) |
| L7 | Kişisiz yemek adı sayımı (boşluk ölçümü) kişisel veri sayılır mı? |
| L8 | Kullanıcı mesajından türeyen yemek adının ortak önbellekte başka kullanıcılara hizmet etmesi |

## Kurucu kararları (DUR)
1. İlke 2 çelişkisi: gevşeme satırlarını Hüsna onayına bağlamak (öneri) mı, başka yol mu?
2. Aşama 0'a başlansın mı (gevşeme yok, ön yüz istisnaları gerekli)?
3. Arama: Tavily sınıfı API (öneri) / Gemini grounding / hiç web (Aşama 1'de web yok önerisi)?
4. İlaç kimlik kaynağı: RxNorm + TİTCK (L5 sonrası)?
5. Model: ücretli katmana geçiş (L3) ve tipik içerik ölçümü için istek bütçesi.

## Kurucu kararları — 15 Kas 2026 (bu rapora yanıt)

1. **`HIBRIT_KATMAN` ayarı.**
   - Varsayılan **AÇIK** (güncelleme: şu an gerçek kullanıcı yok).
   - Kapalı konum test ve geri dönüş için kalır. Kapalıyken davranış bugünküyle birebir aynı; güvenlik kapısı baseline'ı değişmez.
2. **İlke 2 yeniden yazılır.**
   - Yeni metin: "Onaylı bir kuralın gevşetilmesi uzman onayı ister. Kural boşluğunda hibrit katman, P1–P7 sınırları içinde çalışır; LLM/internet onaylı kuralı gevşetemez."
   - Yer: `principles.md` + CLAUDE.md, Aşama 1 commit'iyle. Eski metin `docs/claude_md_gecmisi.md`'ye taşınır.
3. **Yayın öncesi zorunlu** (`docs/klinik/bilinen_sorunlar.md`):
   - (a) diyetisyenin hibrit çerçeveye tek seferlik yazılı onayı;
   - (b) avukat görüşü L1/L3/L4;
   - (c) Gemini ücretli katman ("gerçek kullanıcı verisi ücretsiz katmanda işlenemez").
4. **Vaka bazlı Hüsna sorusu açılmaz** (H2, H3, H5, H6, H12). Temkinli varsayılanlar uygulanır ve kayda geçer:
   - Tipik içerikte yalnız "bazen" bulunan alerjen → "teyit et, X'li çeşidi olabilir". Kaçın değil, koşulsuz uygun da değil.
   - İntolerans: tipik içerikte grup yoksa "tipik tarife göre sorun görünmüyor" (etiketli). Grup varsa mevcut onaylı seviye.
   - Kimliği belli, kuralsız ilaç: karar diğer kısıtlardan + genel bilgi notu. Plan uyarıyla üretilir.
   - Tek bileşenli temel gıda: içerik kendisi (H12).
   - Bu varsayılanlar tek bir yapılandırma/veri dosyasında, "varsayılan — diyetisyen incelemesi bekliyor" durumuyla tutulur.
5. **Web araması** Aşama 2'de, sorguyu bizim kurduğumuz API ile. Aşama 1'de web yok.
6. **İlaç kimliği:** RxNorm etken madde düzeyi. TİTCK, L5 cevabından sonra. Marka → etken madde eşlemesi önerilir ve **kullanıcı teyidiyle** kaydedilir; teyitsiz eşleme kaydedilmez.
7. **Gemini ücretli katman:** şimdi yok. Tipik içerik ölçümü için günde en çok 150 istek.
8. **Klinik ilkeler dosyası:** Hüsna'nın kayıtlı kararlarından "ilke + gerekçe + örnek" biçiminde türetilir; genel bilgi cevabının dayanağı olur. Tasarımı Aşama 1 ADIM A'da.
9. **Geriden denetim:** boşluk sayacından "en sık N konu" raporu çıkaran betik; diyetisyen bunu aylık gözden geçirir, düzeltilen madde kalıcı kurala dönüşür. Tasarımı Aşama 1 ADIM A'da.

## Dürüstlük / sınırlamalar
- Kod değişmedi. Yazılanlar yalnız `eval/gorev74/taban.py` (ölçüm) ve `.tmp/g74/*` (gitignore). `git stash` yok. Tüm dosyalar Write/Edit ile.
- Kurucu oturumunun cevap metinleri yalnız `.tmp/g74/menu_cevap.txt`'e yazıldı; loga basılmadı. DB'deki menü cevabı kendisi kesik saklanmış ("…[TRUNCATED]"). Teyit bölümünün tamamı okunamadı.
- "21 kalem" ile DB'deki 22 kart arasındaki fark çözülmedi.
- Doğrulanmayanlar:
  - Tavily'nin önbellek/kullanım koşulları; Tavily gecikmesi;
  - TİTCK dosyasının sütunları ve koşulları;
  - Gemini 2.5 Flash/Flash-Lite grounding satırları (sayfa kesik okundu; yalnız 3.x satırları birebir);
  - tipik içerik LLM doğruluğu ve maliyeti (ölçülmedi).
- Profil ilaçlarının "yaygın" olduğu ulusal veriyle doğrulanmadı.
- Taban çizgisindeki 40 besinin 20'si tarif malzemesi (tatlı ağırlıklı tarif havuzu). "tuz", "su" gibi genel adlar dahil.

**ADIM A bitti. DUR.**
