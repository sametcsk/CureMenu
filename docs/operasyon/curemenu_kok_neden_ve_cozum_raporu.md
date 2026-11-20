# CureMenu Kök Neden Analizi, Çözüm Tasarımı ve Yeni Hal Raporu

> [!NOTE]
> Bu rapor tamamen **salt-okunur** kod incelemesi ve canlı uçtan uca test bulgularına dayanır; henüz hiçbir kaynak dosya değiştirilmemiştir. Onayından sonra kararlaştırdığımız fazlar sırayla uygulanacaktır.

---

## 1. CureBot Arayüzü ve Klinik Akış Sorunları

### 1.1. Kırmızı Tekrarlı "Kaçın / Kaçın" Kartları Neden Çıkıyor?
- **Kök neden:**
  - `POST /api/chat` ([chat.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/routers/chat.py#L1379-L1410)) bazı yollarda (özellikle `input_safety_stream` ve deterministik akışlarda) hem `event: message` metnini hem de ayrı olarak `event: karar_karti` olayını yayınlıyor.
  - Frontend'de [chat-widget.js](file:///c:/Users/samet/PycharmProjects/healmenu/frontend/modules/chat-widget.js#L530-L567) içindeki `showDecisionCards()`, gelen her kartı ayrı bir `.cm-karar-karti` kutusu olarak basıyor; CSS'te ([chat-widget.js](file:///c:/Users/samet/PycharmProjects/healmenu/frontend/modules/chat-widget.js#L827-L831)) `data-karar="Kaçın"` için kırmızı çerçeve/arka plan (`#b3261e` / `#fdf3f2`) uygulanıyor.
  - Üstelik backend `KararKarti.sozluk()` içinde gönderdiği `ilac_dipnotlari` ve `kombinasyon_notlari` alanlarını frontend'deki `showDecisionCards()` **hiç ekrana basmıyor**.

### 1.2. Levotiroksin + Kahve Uyarısı Neden Çıkmadı?
- **Kök neden (hardcode gerekmiyor!):**
  - Diyetisyen (Hüsna Gökçel) onaylı Levotiroksin dipnotu **zaten** [ilac_dipnotlari.json](file:///c:/Users/samet/PycharmProjects/healmenu/data/ilac_dipnotlari.json#L7-L16) içinde kayıtlı: *"Sabah aç karnına, kahvaltı ve kahve tüketiminden 30–60 dakika önce alınmalıdır. Demir ve kalsiyum takviyeleriyle en az 4 saat ara bırakılmalıdır."*
  - Backend bunu [besin_karari.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/quality/besin_karari.py#L86) üzerinden SSE yüküne ekliyor; ancak [chat-widget.js](file:///c:/Users/samet/PycharmProjects/healmenu/frontend/modules/chat-widget.js#L530-L567) bu alanı tamamen yok saydığı için kullanıcı kahve zamanlamasını hiç göremiyor.

### 1.3. Mükerrer Karar Kartları (`Kuzu ciğer` + `kuzu ciğeri`, `tam buğday ekmek` + `tam buğday ekmeği`)
- **Kök neden:**
  - [chat_guvenlik.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/chat_guvenlik.py#L245-L262) iki kaynağı birleştiriyor: LLM ayrıştırıcı yalın kökü (`kuzu ciğer`, `tam buğday ekmek`), sözlük çıkarıcı ise katalogtaki çekimli biçimi (`kuzu ciğeri`, `tam buğday ekmeği`) döndürüyor.
  - Tekilleştirme yalnız birebir eşitlik veya boşluklu alt-dize kontrolü yaptığı için Türkçe iyelik eki (`-i`) ve ünsüz yumuşaması (`k -> ğ`) eşleşmiyor ve aynı yemek iki kez basılıyor.
- **Kök çözüm:** İki listenin birleştirilmesinde mevcut Türkçe morfoloji motorunu (`turkce_eslestirici.eslesir`) kullanarak çift yönlü kök eşleştirmesi yapmak; aynı besinde daha sıkı kararı ve temiz başlığı tekilleştirmek (sıfır hardcode).

### 1.4. Sohbette `Zeynep` Butonuna Tıklayınca 29 sn Süren Guardrail Döngüsü ve Fail-Closed
- **Kök neden:**
  1. `Zeynep` butonuna tıklandığında çıplak `"Zeynep"` mesajı gidiyor. Önceki netleştirme kaydı `BackgroundTasks` ile arka planda yazıldığı için tıklama anında DB'ye henüz düşmemiş olabiliyor ([chat.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/routers/chat.py#L964-L980)).
  2. Mesaj `niyet="sohbet", oge_sayisi=0, kisi_sayisi=1` olarak çözülüyor ama çıplak hedef değişimi için hızlı yol olmadığı için tüm kontrollerden düşüp `langgraph_app` (5 EVREN çağrısı, ~28.9 sn) döngüsüne giriyor.
  3. Toplam 30 saniyelik istek süresinden geriye ~1.1 sn kaldığı için çıkış denetimi (`sohbet_ayristirici(kaynak="taslak")`) zaman aşımına uğruyor (`ayristirilamadi=1`) ve fail-closed dönüyor.
- **Kök çözüm:**
  1. Netleştirme (`secenekler`) kaydını stream kapanmadan önce senkron kaydetmek (yarış durumunu kökten kapatır).
  2. Salt kişi değiştirme mesajlarında (`oge_sayisi == 0`, `niyet == "sohbet"`, hedef çözüldü) LLM/graf çağırmadan anında deterministik onay vermek: *"Tamam, bundan sonra **Zeynep** için değerlendireceğim. Ne sormak istersin?"*
  3. `model_graph` çalışırken çıkış denetimi için süre rezervi ayırmak (çıkış denetiminin 1 saniyeye sıkışıp timeout olmasını önler).

### 1.5. Dashboard Hedef Seçici ↔ CureBot Senkronizasyonu
- **Kök neden:** Dashboard'daki `#planTarget`, `#menuTarget`, `#fridgeTarget` gibi seçiciler kendi `localStorage` anahtarlarını tutuyor; [chat-widget.js](file:///c:/Users/samet/PycharmProjects/healmenu/frontend/modules/chat-widget.js#L11) içindeki `activeTarget` ise yalnızca bellek içi yaşıyor ve başka seçicileri dinlemiyor ([profile-family-manager.js](file:///c:/Users/samet/PycharmProjects/healmenu/frontend/modules/profile-family-manager.js#L445) hâlâ DOM'da olmayan `#chatTarget` ID'sine bakıyor).
- **Ek not (`multi` yapışması):** `Zeynep` seçiliyken *"Menemen yiyebilir miyim?"* (1. tekil şahıs) sorulduğunda sistem güvenlik gereği `Zeynep + Kendim` (`multi`) birleştiriyor ([target_resolution.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/target_resolution.py#L904-L916)); ancak bu `multi` durumu sonraki tura da yapışıyor.

### 1.6. CureBot'un Yeni Hali Nasıl Olacak?
- **Üst bar:** Aynen sevdiğin gibi aktif kişi rozeti (`Zeynep için`, `Deneme Kullanici için`) kalır; üstelik tıklanabilir küçük bir kişi değiştirici veya dashboard seçicisiyle senkron çalışır.
- **Sohbet baloncuğu (kırmızı kart bombardımanı yerine):**
  - Tüm değerlendirme **tek, temiz bir sohbet baloncuğu** içinde, insanla konuşur gibi sade Türkçe ile sunulur.
  - Sert kırmızı üst üste yığılmış kutular yerine sakin, okunaklı tipografi:
    - Kısa bir giriş cümlesi,
    - Her besin/nokta için temiz **madde işaretleri** ve önemli yerlerde **kalın vurgular** (ör. • **Buğday ekmeği:** Çölyak nedeniyle gluten içerdiği için tüketilmemeli.),
    - Varsa en altta hafif ayrılmış tek bir **İlaç / Zamanlama Notu** satırı (ör. Levotiroksin: *sabah aç karnına, kahvaltı ve kahveden 30–60 dk önce...* — onaylı `ilac_dipnotlari.json` otomatik görünür).
  - Klinik anlamda hiçbir uyarı yumuşatılmaz; yalnızca sunum dili ve görsel gürültü doğal sohbet formuna kavuşur.

---

## 2. `Zeynep İçin` Haftalık Plan `HTTP 503` (`JSONDecodeError`) Hatası

### Kök Neden
1. `Zeynep` (Çölyak + Süt + Yumurta + Ceviz) için 141 aktif tarif filtrelendiğinde yalnız **7 tarif** kalıyor (`0 kahvaltı`, `1 ana yemek`).
2. [verified_recipes.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/verified_recipes.py#L339-L345) eşiği (`toplam >= 6`, `kahvaltı >= 1`, `ana >= 2`) sağlanmadığı için [tools.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/routers/tools.py#L636-L637) serbest LLM plan yoluna ([nodes.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/nodes.py#L734-L777)) düşüyor.
3. Bu eski serbest yolda **4 ayrı kırılganlık** birleşiyor:
   - `invoke_with_model_fallback` çağrısı **`response_schema` olmadan** yapılıyor ([nodes.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/nodes.py#L768)), bu yüzden EVREN `response_format` almadan düz metin/markdown dönebiliyor.
   - `_EvrenChatModel._istek_govdesi` ([llm.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/llm.py#L108-L120)) `max_tokens` belirtmiyor; 7 günlük tam JSON (28 öğün + detay) yarıda kesilebiliyor.
   - Çıktı ayıklama ([nodes.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/nodes.py#L771-L773)) yalnızca metin ```` ``` ```` ile *başlıyorsa* temizliyor; başta açıklama cümlesi veya `<think>...</think>` varsa `json.loads` doğrudan `JSONDecodeError` fırlatıyor.
   - Format hatasında yeniden deneme yok; doğrudan `503` dönüyor ve **kota [tools.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/routers/tools.py#L634) satırında LLM'den önce düşüldüğü için kullanıcının hakkı boşa gidiyor**.

### Çözüm ve Yeni Hali
- `haftalik_plan_olustur` serbest/hibrit yoluna **yapısal JSON şeması (`response_schema`)**, yeterli **`max_tokens`**, dayanıklı JSON çıkarıcı (`<think>` temizliği + dengeli `{...}` yakalama) ve **en fazla 1 kez format onarım denemesi** eklenir.
- Kota düşümü yalnız plan başarıyla üretilip doğrulandıktan sonra yapılır.
- Ayrıca mevcut 30 diyetisyen onaylı [standart_yemekler.json](file:///c:/Users/samet/PycharmProjects/healmenu/data/standart_yemekler.json) yemekleri de plan havuzuna katılarak kısıtlı profillerde havuz daralması azaltılır.

---

## 3. KBH + Tip 2 Diyabet + Hipertansiyon Plan & Atıştırmalık Klinik Tutarsızlığı

### Kök Neden (`CureBot` Durdururken Plan Neden 110 Tarifi Geçirdi?)
Canlı DB incelemesinde çarpıcı bir tablo çıktı:
- `Kendim`'e önerilen `Ev Yapımı Çıtır Cips`'in DB'deki sodyum değeri **`2414.6 mg`** (Hipertansiyon günlük `1500 mg` sınırının %161'i — tek bir atıştırmalıkta!).
- `58 Gram Proteinli Omlet`: **`1296.4 mg` potasyum**, `710.5 mg` fosfor, `41.6 g` protein.
- `Kuru Kayısılı Sütlü Karışım`: **`836.3 mg` potasyum**; `Gün Kurusu/İncirli`: **`669.0 mg` potasyum**; `Dondurulmuş Muz Lokmaları`: **`517.8 mg` potasyum**.
- 141 aktif tarifin **106'sı `llm_estimate`**; sadece **23'ünde sodyum**, **35'inde potasyum/fosfor** ölçülmüş.

Bunun 5 teknik kök nedeni var:
1. **`otomatik_uretim_engeli` ([food_constraints.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/quality/food_constraints.py#L374-L384))** yalnız fruktoz için planı durduruyor, KBH'yi durdurmuyor (oysa `sohbet_oneri.py` ve `Hedefim` KBH'yi durduruyor).
2. **`besin_karari` sıralama hatası ([besin_karari.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/quality/besin_karari.py#L475-L487)):** KBH `EMIN_DEGIL` kolu `_kapsam_karari` kolundan önce çalıştığı için tarif kapısı (`uretim_karari`) hiç `engel` üretmiyor (`kart_elenen=0`).
3. **Nicel besin sütunları filtrelenmiyor ([verified_recipes.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/verified_recipes.py#L142-L165)):** DB'de kayıtlı `sodyum_mg`, `potasyum_mg`, `fosfor_mg`, `protein_g` değerleri tarif seçiminde ve atıştırmalıkta hiç kontrol edilmiyor.
4. **Yanıltıcı sabit yeşil rozet ([verified_recipes.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/verified_recipes.py#L442)):** `guvenli_atistirmalik_sec_ve_yaz` 10 uyarı olsa veya mineraller `None` olsa bile koşulsuz *"Profil ve ilaç-besin güvenlik kapısından geçti (Doğrulanmış tarif)"* yazıyor.
5. **LLM körlüğü ([llm_constraints.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/quality/llm_constraints.py#L10)):** `llm_etiketi` mekanizması kodda hazır ama kurallarda boş; ayrıca plan seçiciye yalnız tarif adı gidiyor, besin değerleri gitmiyor.

### Çözüm (Sıfır Hardcode, Veri Odaklı)
- **Nicel Öğün Eşik Kapısı:** `daily_limits.json` kurallarından gelen günlük limitlerin (ör. HTN `sodyum_mg <= 1500`) öğün/atıştırmalık paylarına göre (ör. tek atıştırmalık `sodyum_mg` üst sınırı, ana öğün üst sınırı) tüm tarifleri deterministik elemek.
- **Eksik Ölçüm Şeffaflığı (Fail-Closed Rozet):** `sodyum_mg` veya `potasyum_mg` değeri `None` (ölçülmemiş) olan bir tarif, bu minerallerde kısıtı olan kullanıcıya **asla** *"güvenlik kapısından geçti"* rozetiyle verilmez; ya ölçülü havuzdan seçilir ya da diyetisyen değerlendirmesi uyarısı taşır.
- **KBH Politikası:** `CureBot` ve `Hedefim` ile tutarlı olacak şekilde iki seçenekten birini netleştireceğiz (bkz. Bölüm 8 Karar 1).

---

## 4. Tarif İsimlendirme Temizliği

### Mevcut Durum (141 Aktif Tarif Taraması)
Tarif havuzunda sosyal medya/TikTok kaynaklı spesifik ve tutarsız başlıklar birikmiş:
- Gram/sayı/süre ön ekleri: `58 Gram Proteinli Omlet` *(gerçek hesap `41.6 g` — başlık hem clickbait hem yanlış!)*, `50 g Proteinli Soğan Burger`, `20 g Proteinli San Sebastian`, `2 Malzemeli Cennet Hurmalı Kurabiye`, `3 Malzemeli Brownie`, `3 Malzemeli Cevizli Kurabiye`, `3 Malzemeli Pratik Kurabiye`, `10 Dakikada Fırında Lahmacun`.
- Sosyal medya/diyet jargonu ve yazım tutarsızlıkları: `Viral Big Mac Salatası`, `Diyete Uygun Tavuk Shawarma Dürüm`, `Elmalı parfe tadında yulaf kasesi`, `Elmalı turta tadında yulaf kasesi`, `Fırın Gerektirmeyen Brownie`, `Yüksek Proteinli ...`, `Fit ...` (birçok yemekte), ayrıca 2 çift aynı isimli kayıt (`Tavuk Wrap` ×2, `Protein Bar` ×2, `Fit Japon Cheesecake` ×2).

### Çözüm ve Yeni Hali
- DB'de yedek alarak çalışan tek seferlik bir **başlık normalizasyon betiği** (`--dry-run` / `--apply`) ile tüm 141 başlığı doğal, iştah açıcı ve dürüst yemek adlarına çeviririz:
  - `58 Gram Proteinli Omlet` → `Proteinli Omlet`
  - `2 Malzemeli Cennet Hurmalı Kurabiye` → `Cennet Hurmalı Kurabiye`
  - `10 Dakikada Fırında Lahmacun` → `Fırında Lahmacun`
  - `Viral Big Mac Salatası` → `Kıymalı Soslu Salata` (veya `Burger Salatası`)
  - `Diyete Uygun Tavuk Shawarma Dürüm` → `Tavuklu Shawarma Dürüm`
  - `Ev Yapımı Yulaf Sütü`, `Ev Yapımı Çıtır Cips` gibi doğal isimler aynen kalır (istersen `Çıtır Cips` de yapılabilir).
  - Aynı adlı tarifler ayırt edici malzeme ile ayrıştırılır (ör. `Fıstıklı Protein Bar` / `Yulaflı Protein Bar`).
- Yeni tarif içe aktarma/üretim akışına da bu başlık kuralı (gramaj, malzeme sayısı, süre, "viral/diyete uygun" tıklama ifadeleri olmadan sade ad) standart olarak eklenir.

---

## 5. 141 Tarifin Dışına Çıkma — Güvenli Hibrit Plan Mimarisi

### Mevcut Darboğaz
141 aktif tarifin kategori dağılımı çok dengesiz: **55 tatlı**, 27 kahvaltı, 26 ana yemek, 22 ara öğün, 6 içecek, yalnız **3 salata** ve **1 çorba**. Aynı tariflerin dönüp durması kullanıcıyı hızlıca sıkar; ayrıca çok kısıtlı profillerde (ör. Zeynep) havuz 7 tarife kadar çöküyor.

### "LLM'den de Yeni Tarif İsteyebilir miyiz?" — Güvenli Hibrit Tasarım
Evet — ancak **kontrolsüz serbest metin** yerine, mevcut deterministik motorlarımızla birleşen **3 Katmanlı Hibrit Mimari** ile:

```mermaid
flowchart LR
    P["Kullanıcı Profili & Kısıtlar"] --> K1["Katman 1: Doğrulanmış Havuz<br/>(141 Tarif + 30 Standart Türk Yemeği)"]
    P --> K2["Katman 2: Denetimli LLM Üretimi<br/>(Strict JSON + Kapalı Malzeme Sözlüğü)"]
    K1 --> G["Tek Ortak Klinik & Nicel Kapı<br/>(Alerjen + İlaç + USDA Sodyum/K/P/Makro)"]
    K2 --> U["USDA Malzeme Çözücü<br/>(394 Malzeme + 76 Alerjen Kataloğu)"]
    U -->|"Çözülmeyen malzeme = Red / Onarım (max 2)"| G
    G --> O["7 Günlük Hibrit Plan<br/>(Doğrulanmış + Yapay Zekâ Denetimli rozetiyle)"]
```

1. **Katman 1 (Anında Çeşitlilik, Doğrulanmış Havuz):** Mevcut 30 diyetisyen onaylı Türk yemeği (`data/standart_yemekler.json`: mercimek çorbası, zeytinyağlılar, ızgaralar, salatalar) `plan_tarif_havuzu`'na eklenir.
2. **Katman 2 (141 Dışından Yeni Tarifler):** Plan üreticisi, her günün öğünlerinin bir kısmını (ör. %50–70'ini) doğrulanmış havuzdan, kalan yuvaları (veya havuzu daralan Zeynep gibi profillerde eksik öğünleri) **LLM'in ürettiği taze yemeklerden** doldurur.
   - LLM'in ürettiği her yemekte `malzemeler: [{ham_ad, miktar_g}]` zorunlu şema ile gelir.
   - Her malzeme mevcut `ingredient_nutrition_map.json` (394 USDA-eşli malzeme) ve `ingredient_catalog.json` üzerinden deterministik çözülür; `src/quality/nutrition.py` ile kalorisi ve mineralleri **hesaplanır** (uydurulmaz!).
   - Alerjen / ilaç / nicel limit kapısına takılan veya tanınmayan malzemesi olan yemek reddedilip en fazla 2 kez onarılır (fail-closed).
3. **Katman 3 (Dürüst Kaynak Etiketi & Havuzu Büyütme):**
   - Ekranda doğrulanmış tarifler *"Doğrulanmış Tarif"*, LLM'in önerip kapıdan geçen tarifler *"Yapay Zekâ Önerisi (Güvenlik Denetimli)"* etiketiyle görünür.
   - Zamanla en sık üretilen güvenli LLM yemekleri PHI'den arındırılmış taslak havuzuna düşürülüp diyetisyen onayıyla kalıcı doğrulanmış tariflere terfi ettirilebilir.

---

## 6. Arayüz (UI/UX), Performans ve Canlı Öncesi Pürüzler

| # | Bulgu | Tam Kök Neden | Kök Çözüm |
|---|---|---|---|
| **U1** | CureBot yüzen butonu modal `Kapat` ve `Rızayı geri al` butonlarını kapatıyor | `.cm-assistant-root` `z-index: 160` > modallar (`100–120`); gizleme CSS'i yalnız `@media (max-width: 768px)` içine yazılmış ([chat-widget.js](file:///c:/Users/samet/PycharmProjects/healmenu/frontend/modules/chat-widget.js#L898-L905)); `<main>` masaüstünde `md:pb-0`. | Modal açıkken FAB gizleme kuralını tüm ekran boyutlarına taşımak + modallara `z-[170]` / `<main>` altına `md:pb-24` eklemek. Bonus: `#addModal` / `#onboardingModal` açılışında eksik `flex` sınıfını düzeltmek. |
| **U2** | `/kayit` kırık `Güven & Hakkında` linki | [kayit.html](file:///c:/Users/samet/PycharmProjects/healmenu/frontend/kayit.html#L107) `href="/giris"` yazıyor. | `href="/guven"` olarak düzeltmek. |
| **U3** | Aile üyesinde hareket düzeyi eksikliği | `#addModal` ([dashboard.html](file:///c:/Users/samet/PycharmProjects/healmenu/frontend/dashboard.html#L352-L376)) ve [profile-family-manager.js](file:///c:/Users/samet/PycharmProjects/healmenu/frontend/modules/profile-family-manager.js#L455-L614) `aktivite_duzeyi` alanı göndermiyor — **backend zaten hazır!** | `#addModal` ekleme/düzenleme formuna `Hareket düzeyi` (ve opsiyonel kalori hedefi/hızı) alanını eklemek. |
| **U4** | `<select>` çift açılır ok (`▼ ⌄`) ve `/kayit`'te oksuz select | `@tailwindcss/forms` kendi SVG okunu ekliyor ama `-moz-appearance: none` ve açık `appearance-none` eksik; `kayit.html`'de `.input-field { background: white; }` SVG okunu siliyor. | Ortak CSS'te `select { -webkit-appearance: none; -moz-appearance: none; appearance: none; padding-right: 2.5rem; }`, `kayit.html`'de `background-color: white;`. |
| **U5** | Haftalık Plan tablosu `1280×800`'de `Pazartesi` sütununu kırpıyor | Kullanılabilir alan `853px`, tablo minimum genişliği `865–910px+` (`3 × min-w-[200px] + 160px + Gün`) ve `Gün` sütununda `sticky left-0` yok ([weekly-plan-manager.js](file:///c:/Users/samet/PycharmProjects/healmenu/frontend/modules/weekly-plan-manager.js#L220-L259)). | Masaüstünde sütun minimumlarını sıvılaştırmak (`min-w-[165px]` + `Ara öğün` `min-w-[140px]`) ve `Gün` sütununa `sticky left-0 bg-white` vermek; `1280×800`'de yatay taşma sıfırlanır. |
| **U6** | `GET /api/budget/week` N+1 darboğazı (`24× tarif_havuzu`, ~3.5 sn) | [servis.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/budget/servis.py#L59-L140) 7 gün için kullanılmayan `planlanan_kalan` öğünlerini tek tek çözüyor; [verified_recipes.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/verified_recipes.py#L231-L277) her çağrıda 141 satırlık DB'yi 2 kez tarıyor (`48×` tablo taraması!). | `hafta()` içinde `hedef`'i 1 kez hesaplayıp kullanılmayan plan çözümlemesini atlamak (`planlanan_gerekli=False`), `guvenli_tarif_cozucu` içinde havuz anahtarını 1 kez hesaplayıp sıcak havuzdan O(1) çekmek (~3.5 sn → `<50 ms`). |
| **U7** | `/favicon.ico` 404 | `frontend/` içinde favicon ve `api.py`'de `/favicon.ico` rotası yok. | Yerel küçük bir CureMenu SVG/ICO ikonu ekleyip `<link rel="icon">` ve `api.py` rotası tanımlamak. |
| **U8** | Yasal yer tutucular (`[VERİ SORUMLUSU ADI]`, `TASLAK:`) | Yerel `APP_ENV=development` ortamında `.env` boşsa [config.py](file:///c:/Users/samet/PycharmProjects/healmenu/src/config.py#L186-L194) köşeli parantezli varsayılan dönüyor (`staging`/`pilot`/`production` açılışta zaten engelliyor). `docs/legal/*-v1.md` dosyaları SHA-256 test kilidi altında. | Koda dokunmaya gerek yok: canlı/pilot `.env` değişkenleri doldurulunca köşeli parantezler otomatik kalkar; `TASLAK:` etiketi avukat incelemesinden sonra `-v2.md` ile kalkacak. |

---

## 7. Mimari Kapı (Architecture Gate) ve Önerilen Uygulama Fazları

Repoda `.claude/hooks/architecture_gate.py` mimari kapısı **şu an KAPALI** olduğu için hangi işin hangi dosyaya dokunduğu netleştirildi:

| Faz | Kapsam | Dokunulan Dosyalar | Mimari Kapı Durumu |
|---|---|---|---|
| **Faz A — Hızlı UI/UX + Performans + 503 Düzeltmesi** | CureBot sohbet baloncuğu + dipnot gösterimi, FAB çakışması, `/kayit` linki, aile hareket düzeyi, çift ok, tablo kırpılması, favicon, `budget/week` N+1, `Zeynep` 503 (`nodes.py` + `llm.py` + `tools.py`), CureBot `Zeynep` 29 sn döngüsü + mükerrer kart tekilleştirme + hedef senkronizasyonu | `frontend/*`, `api.py`, `src/routers/chat.py`, `src/chat_guvenlik.py`, `src/nodes.py`, `src/llm.py`, `src/routers/tools.py`, `src/budget/*`, `src/verified_recipes.py` | **TAMAMI SERBEST** (korumalı kapı dosyasına dokunmaz) |
| **Faz B — Tarif İsimlendirme Temizliği** | 141 aktif tarifin sosyal medya/clickbait başlıklarını yedekli betikle doğal adlara çevirme + yinelenen adları ayrıştırma | `scripts/` + yerel `healmenu.db` (yedekli) | **SERBEST** |
| **Faz C — Klinik Güvenlik Kapısı (KBH/HTN/Diyabet) + Hibrit Yeni Tarifler** | Nicel sodyum/potasyum/fosfor/protein filtresi, `standart_yemekler` entegrasyonu, kapalı-sözlüklü hibrit LLM tarifleri, yanlış yeşil rozet kaldırma. *(Not: `besin_karari.py` sıralama düzeltmesi veya `food_constraints.py` KBH engeli istenirse bu 2 dosya kapı korumalıdır.)* | Büyük bölümü `src/verified_recipes.py`, `src/nodes.py`, `src/routers/tools.py` (**SERBEST**); yalnız `src/quality/besin_karari.py` / `src/quality/food_constraints.py` **KAPIDA** | Hibrit + nicel filtre **SERBEST**; `src/quality/*` değişikliği için kapı izni gerekir |

---

## 8. Başlamadan Önce Kararlaştıracağımız 4 Nokta

1. **KBH (Kronik Böbrek Hastalığı) olan bir kullanıcıda Haftalık Plan ve Atıştırmalık nasıl davransın?**
   - *Seçenek A (En sıkı — CureBot ve Hedefim ile %100 tutarlı):* KBH evresi/hekim onayı girilmediyse otomatik haftalık plan ve atıştırmalık da üretilmesin, kullanıcıyı diyetisyene yönlendirsin.
   - *Seçenek B (Kontrollü üretim):* Yalnızca sodyum, potasyum, fosfor ve protein değerleri **gerçekten ölçülmüş** ve güvenli alt sınırlar içinde kalan öğünlerle sınırlı plan üretsin (ölçülmemiş veya yüksek K/Na/proteinli tarifleri kesin elesin) ve üstte belirgin hekim/diyetisyen notu göstersin.
2. **Hibrit tarif çeşitliliği oranı nasıl olsun?**
   - *Önerilen:* Mevcut 141 tarif + 30 `standart_yemekler.json` birincil havuz olsun; haftalık planın ~%30–50'si (ve Zeynep gibi dar havuzlarda tüm eksik öğünler) kapalı-malzeme sözleşmeli, USDA + alerjen + ilaç kapısından geçmiş **taze LLM yemekleriyle** doldurulsun ve kaynak etiketiyle ayrılsın.
3. **CureBot'ta kişi seçiliyken (`Zeynep için`) kullanıcı alışkanlıkla *"yiyebilir miyim?"* (1. tekil şahıs) yazdığında:**
   - Mevcut güvenli `Zeynep + Kendim` (`multi`) birleştirmesini koruyalım ama **yalnız o tek mesajda** geçerli olup sonraki turda tekrar `Zeynep`'e dönmesini mi sağlayalım (yapışmayı kaldırarak), yoksa üstte `Zeynep için` seçiliyken açıkça `"ben/kendim"` demedikçe doğrudan `Zeynep` için mi baksın?
4. **Hangi fazlarla başlayalım?**
   - Önce **Faz A + Faz B** (tüm CureBot yeni sohbet baloncuğu, kök hatalar, Zeynep 503, tüm UI/UX + N+1 hızlandırma + tarif isim temizliği), ardından kararın doğrultusunda **Faz C** (nicel klinik kapı + 141 dışı güvenli hibrit tarif üretimi) şeklinde ilerleyelim mi?
