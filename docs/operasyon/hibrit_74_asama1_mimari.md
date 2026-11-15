# Görev 74 Aşama 1 — Mimari Karar (ADIM A, kod yok)

15 Kasım 2026. Dayanak: `docs/operasyon/hibrit_74_tasarim.md` (tasarım raporu ve "Kurucu kararları — 15 Kas").
Kapsam kurucu talimatıyla sabit: ilaç kimlik kataloğu, "kimliği belli, kuralsız" ilaç durumu, tipik içerik, H12, genel bilgi
cevabı, boşluk sayacı, `HIBRIT_KATMAN` ayarı, hedef ölçüm, klinik ilkeler dosyası, geriden denetim betiği ve İlke 2'nin yeniden
yazımı. Aşama 1'de web araması yok.

---

## 0. ÖNCE OKU — iki DUR noktası

**DUR-1: İlke 7 çelişkisi (canlı önbellek).**
- `docs/architecture/principles.md` İlke 7 şöyle der: "Canlı istek akışında öğrenme yoktur. Bir kullanıcının girdisi başka bir kullanıcının kararını değiştirmez."
- Tipik içerik **canlı önbelleği** tam olarak bunu yapar: A kullanıcısının sorduğu yemek adı için LLM içeriği üretilir ve saklanır, B aynı adı sorunca kararı bu içerikten çıkar.
- CLAUDE.md "çelişki varsa dur ve sor" der. Üç seçenek var (öneri: **b**):

| Seçenek | Ne olur | Bedeli |
|---|---|---|
| (a) Canlı önbellek yok; yalnız çevrimdışı tohum | İlke 7'ye tam uyar. Tohumda olmayan ad her istekte LLM'e gider, sonuç saklanmaz | Aynı ad iki kişiye farklı içerik alabilir (tutarsızlık); 150 istek/gün bütçesi hızla biter |
| **(b) Canlı önbellek "aday" durumda; İlke 7'ye istisna metni** | Canlı üretilen kayıt `durum=canli_aday`, kartta etiket "Tipik tarife göre (otomatik)". Aynı ad herkese aynı içeriği verir. Geriden denetim (§11) adayları ayda bir tohuma alır ya da siler | İlke 7'nin bilinçli istisnası olur; ilke metnine "hibrit önbellek: yalnız yemek adı anahtarlı, kişisel veri yok, aday durumlu" maddesi eklenir |
| (c) İlke 7 kaldırılır | Basit | İlkenin koruduğu şey (bir kullanıcının girdisinin başkasını etkilemesi) tamamen açılır; önermiyorum |

- (b)'de kullanıcının etkisi yalnız **hangi yemek adının** üretileceğidir; içerik kullanıcı metninden değil, LLM'in şemalı çıktısından gelir. Ad zehirleme riski (§8) ayrıca ele alındı.

**DUR-2: Sıfır-PHI ile boşluk sayacı (ilaç adı).**
- Boşluk sayacı "en sık sorulan ama kuralı olmayan konular"ı saymak ister. Besin adı sağlık verisi değildir; **ilaç adı ise sağlık verisidir** (CLAUDE.md: telemetri/analitik/logda ilaç yok).
- Öneri: sayaç **yalnız besin adlarını** saklar. İlaç boşluğu yalnız **skaler sayı** (ör. "bu ay kimliği belli kuralsız ilaç kartı: 412") olarak sayılır; ilaç adı ya da RxCUI saklanmaz.
- Alternatif: kimliği belli kuralsız ilaçların katalog kimliği (RxCUI) k≥5 eşiğiyle. Bu sıfır-PHI kuralına istisna olur; kurucu + `clinical-safety-review` kararı ister. Öneriye dahil değil.

---

## 1. Varsayımlar

- Gerçek kullanıcı yok (kurucu kararı 15 Kas). Beta ölçeği küçük; `HIBRIT_KATMAN` varsayılan AÇIK.
- Gemini ücretsiz katman: **günde en çok 150 istek** (kurucu kararı 7). Gerçek kullanıcı verisi ücretli katmana geçilmeden işlenmez (YAYIN ÖNCESİ ZORUNLU c).
- İlaç kimliği: RxNorm etken madde (IN/MIN) düzeyi; Türkçe ticari ad (TİTCK) L5 cevabından sonra (Aşama 1'de yok).
- Klinik değer, formül, etkileşim **uydurulmaz**. Kural tabanında olmayan etkileşim için yalnız "genel bilgi" metni üretilir; seviye üretilmez.
- Kelime/ilaç/kalıp listesi koda yazılmaz. Her liste bir veri dosyasından ya da resmi kaynaktan türetilir; temkinli varsayılanlar tek dosyada, "varsayılan — diyetisyen incelemesi bekliyor" durumuyla.
- Doğrulanmayan varsayım: RxNorm "Current Prescribable Content" dosyasının indirilmesi için UMLS hesabı gerekmez (sayfa "No license required" diyor; indirme akışı doğrulanmadı). Gerekirse RxNav REST (`rxnav.nlm.nih.gov`, anahtarsız) ile çevrimdışı derleme yapılır.

## 2. Yük tahmini

| Kalem | Tahmin | Dayanak |
|---|---|---|
| İlaç kimlik kataloğu | ~2.000–3.000 etken madde (IN) + çok etkenli (MIN) | RxNorm prescribable alt kümesi; tam sayı indirmeden sonra ölçülür. JSON ≤ 1 MB, bellekte tek yükleme |
| Tipik içerik tohumu | ~450 ad: 146 tarif adı + kurucu menüsü 22 kalem + taban 40 besin + sık malzemeler. Standart yemek (30) ve USDA tek bileşen (H12) LLM'e gitmez | `hibrit_74_tasarim.md` §1b–1d |
| Tohum üretimi | ~450 LLM çağrısı → 150/gün sınırıyla **3 gün** | Kurucu kararı 7 |
| Canlı önbellek | Yeni ad başına 1 çağrı, sonra 0. Beta: günde < 20 yeni ad (tahmin, ölçülmedi) | — |
| Genel bilgi | (etken madde, besin) çifti başına 1 çağrı, önbellekli | Kurucunun ailesi: amlodipin × 40 besin = en çok 40 çağrı, bir kez |
| `bilgi_onbellegi` tablosu | Satır başına ~1 KB; 10.000 satır ≈ 10 MB | — |
| `bosluk_sayaci` tablosu | (ad, tür, ay) başına 1 satır; ayda < 5.000 satır | — |
| Kart başına gecikme | Önbellek isabeti: < 1 ms (bellek + SQLite PK). Iska: 1 LLM çağrısı (~1–3 s), `SOHBET_AYRISTIRMA_SURE_SN` gibi süre sınırlı | — |

## 3. Diyagramlar

### 3a. Karar akışı (kart başına)

```mermaid
sequenceDiagram
    participant K as Kullanıcı
    participant M as besin_karari (motor, değişmez)
    participant H as src/hibrit (yeni)
    participant V as Veri: kimlik kataloğu, tohum, varsayılanlar
    participant O as bilgi_onbellegi (yeni tablo)
    participant L as LLM (yalnız ad / etken madde + besin)
    participant B as bosluk_sayaci (yeni tablo)

    K->>M: profil + besin adı
    M->>M: onaylı kurallar (Kaçın / Dikkat / teyit) — HER ZAMAN önce
    alt Onaylı kural eşleşti
        M-->>K: kart (seviye motorun), etiket "Diyetisyen onaylı kural"
    else Kural boşluğu ve HIBRIT_KATMAN açık
        M->>H: boşluk türü (içerik bilinmiyor / ad tanınmadı / kimliği belli kuralsız ilaç)
        H->>V: standart yemek → tarif → H12 tek bileşen → tohum
        alt veri yok
            H->>O: önbellek (anahtar: ad + istem sürümü + katalog sürümü)
            alt önbellekte yok
                H->>L: yalnız yemek adı + şema (profil YOK)
                L-->>H: şemalı malzeme listesi (rol: temel/sık/bazen)
                H->>O: kaydet (durum=canli_aday)
            end
        end
        H->>M: malzemeler → motor yeniden karar verir (seviye YALNIZ motordan)
        H->>H: P1-P7 tabanları (varsayılanlar dosyası): alerji tabanı teyit, "bazen" → teyit
        H->>B: besin adı sayacı (+1, kişisiz) / ilaç: yalnız skaler
        H-->>K: kart + kaynak_etiketi ("Tipik tarife göre" / "Genel bilgi") + sonraki adım
    else HIBRIT_KATMAN kapalı
        M-->>K: bugünkü kart, birebir aynı
    end
    Note over H,L: LLM erişilemez → teknik hata (Aşama 0 f) + motorun kartı; bilgi eksikliği metni değil
```

### 3b. Bileşenler

```mermaid
flowchart TD
    subgraph Mevcut["Mevcut (davranışı ayar kapalıyken birebir aynı)"]
        BK[src/quality/besin_karari.py]
        FC[src/quality/food_constraints.py]
        MR[src/medical_knowledge/medication_rules.py]
        NO[src/medical_knowledge/normalizer.py]
    end
    subgraph Yeni["Yeni: src/hibrit/ paketi"]
        AY[ayar: HIBRIT_KATMAN okuma]
        KM[kimlik.py: ilaç kimlik kataloğu, marka önerisi]
        TI[tipik_icerik.py: kaynak sırası + şema + önbellek]
        GB[genel_bilgi.py: kuralsız ilaç x besin metni]
        TB[tabanlar.py: varsayılanlar dosyasını uygular]
        BS[bosluk.py: sayaç]
    end
    subgraph Veri["Veri (kapılı)"]
        IK[src/rules/ilac_kimlikleri.json  RxNorm IN/MIN]
        HV[data/hibrit_varsayilanlari.json  durum: varsayilan_inceleme_bekliyor]
        TT[data/tipik_icerik_tohum.json  durum: taslak]
        KI[data/klinik_ilkeler.json  Hüsna kararlarından türetilir]
    end
    subgraph DB["DB (alembic 0022)"]
        BO[(bilgi_onbellegi)]
        BC[(bosluk_sayaci)]
    end
    subgraph Betik["scripts/ (çevrimdışı)"]
        S1[ilac_kimlik_kur.py]
        S2[tipik_icerik_tohum.py  ≤150/gün]
        S3[klinik_ilkeler_kur.py]
        S4[bosluk_raporu.py  aylık en sık N]
    end
    BK -->|boşluk türü| TI
    BK -->|boşluk türü| GB
    FC -->|kimliği belli kuralsız| KM
    NO --> KM
    MR -.->|tuzak :113 korunur| KM
    KM --> IK
    TI --> TT
    TI --> BO
    GB --> KI
    GB --> BO
    TB --> HV
    BS --> BC
    S1 --> IK
    S2 --> TT
    S3 --> KI
    S4 --> BC
```

### 3c. Yeni tablolar

```mermaid
erDiagram
    bilgi_onbellegi {
        TEXT tur "tipik_icerik | genel_bilgi"
        TEXT anahtar "normalize(ad) ya da etken_madde|normalize(besin)"
        TEXT surum "istem_surumu + katalog_surumu"
        TEXT icerik_json "şemalı çıktı; sayı yok"
        TEXT durum "tohum | canli_aday | reddedildi"
        TEXT model "model kimliği"
        TEXT olusturma "ISO tarih"
    }
    bosluk_sayaci {
        TEXT ay "YYYY-MM"
        TEXT tur "icerik | ad | kuralsiz_ilac_sayisi"
        TEXT anahtar "besin adı; ilaç için sabit '-' (DUR-2)"
        INTEGER sayi "artış"
    }
```
- `bilgi_onbellegi` PK `(tur, anahtar, surum)`; `bosluk_sayaci` PK `(ay, tur, anahtar)`. İkisinde de hesap kimliği, profil, mesaj **yok**.
- Migration paritesi: `_ensure_db()` (`src/db/sema_ek.py` deseni) + `alembic/versions/20261115_0022_hibrit_onbellek.py`.

## 4. Neden bu mimari

**Motor karar verir, hibrit yalnız girdiyi tamamlar.** Bugün "Emin değilim"in büyük kısmı kural yokluğundan değil, **girdinin
eksikliğinden** çıkıyor: amlodipin tanınmıyor, "zeytin"in içeriği katalogda yok, "börek"in malzemesi bilinmiyor. Hibrit katman bu eksik
girdiyi (malzeme listesi, ilaç kimliği) tamamlayıp **aynı motora** geri veriyor. Seviyeyi hiçbir zaman LLM söylemiyor. Bu yüzden
onaylı bir Kaçın kuralı hibrit açıkken de aynen Kaçın kalır (İlke 1 ve yeni İlke 2). Gevşeme yalnız "girdi tamamlandı, kural
eşleşmedi" durumunda olur ve her biri `HIBRIT_KATMAN` ayarının arkasında, etiketlidir.

**Ayrı paket (`src/hibrit/`), motorun içinde değil.** `besin_karari.py` 800 satır tavanında (Aşama 0 sonrası; (d) 802'ye çıkardı, düzeltme Aşama 0 kapanışında). Hibrit mantık motora
gömülürse dosya tavanı aşar ve "motor deterministiktir" iddiası bulanıklaşır. Motor yalnız bir **boşluk türü** döndürür; hibrit paket onu
doldurur ve motoru yeniden çağırır. Ayar kapalıyken paket hiç çağrılmaz → kapalı davranış bugünküyle birebir aynı ve bu bir testle
kilitlenir.

**İlaç kimliği kural dosyasından ayrı.** `medication_rules.py:113` tuzağı: kuralsız bir kimlik bugünkü dosyaya eklenseydi her besin
"Kayıtlı kısıt bulunmadı" alırdı. Kimlik kataloğu ayrı dosya olunca üç durum ayrışır: **kurallı** (bugünkü 16 ilaç), **kimliği belli
kuralsız** (yeni; amlodipin), **tanınmayan** (bugünkü `medication:unknown`). Kimliği belli kuralsız ilaç için kart "diğer kısıtlardan
karar + genel bilgi notu" alır (kurucu varsayılanı); asla kendiliğinden "kısıt yok" olmaz.

**Marka → etken madde kullanıcı teyidiyle, kişiye özel.** "Norvasc = amlodipin, doğru mu?" önerisi LLM'den ya da katalogdan
gelebilir; kayıt yalnız kullanıcı "evet" derse ve **yalnız o kullanıcının profiline** (`profil_data` JSON'una ek anahtar
`ilac_kimlikleri: {girilen_ad: rxcui}`; şema değişmez) yazılır. Bir kullanıcının teyidi başkasının eşlemesini değiştirmez (İlke 7).
Türkçe yazım ("amlodipin" ↔ "amlodipine") deterministik yakınlık önerisiyle gelir, yine teyitle kaydedilir; liste yazılmaz.

**Önbellek tabloda, dosyada değil.** Tutarlılık (aynı ad → aynı içerik, herkese) ancak süreçler arası kalıcı depoyla sağlanır;
Render'da süreç yeniden başlar. Tek tablo, `tur` kolonuyla iki kullanımı taşır (tipik içerik, genel bilgi): daha az migration.

**Temkinli varsayılanlar veri dosyasında.** Kurucu kararı 4: vaka bazlı Hüsna sorusu açılmaz; varsayılanlar tek dosyada durur,
diyetisyen bir kez inceler. Kod yalnız dosyadaki `kural` alanını uygular; metin `messages.py`'de. Dosyada her satırın `durum`
alanı `varsayilan_inceleme_bekliyor`; onay gelince `diyetisyen_onayli` olur ve kart etiketi buna göre değişir (Aşama 0 (d) aynı
mantık).

## 5. Çekirdek bileşenler (ne yapar / ne YAPMAZ)

| Bileşen | Yapar | Yapmaz |
|---|---|---|
| `src/hibrit/kimlik.py` | Kimlik kataloğunda etken madde arar; yakınlık önerisi; çok etkenli kombinasyonu etkenlerine böler; teyitli eşlemeyi profilden okur | Etkileşim kuralı üretmez; teyitsiz eşleme kaydetmez; marka listesini koda yazmaz |
| `src/hibrit/tipik_icerik.py` | Kaynak sırası: standart yemek → tarif (tam ad) → H12 tek bileşen → tohum → önbellek → LLM. Şemalı çıktıyı doğrular (rol, çeşitlilik, tanımsız) | Seviye vermez; sayı (gram/kalori) almaz; profil/kimlik göndermez; alt dizgeyle eşleştirmez |
| `src/hibrit/genel_bilgi.py` | Kimliği belli kuralsız ilaç × besin ve KBH evresiz durum için "genel bilgi" metni; motorun kararı istemde sabit girdi; klinik ilkeler dosyası dayanak | Seviye söylemez; doz/ilaç değiştirme önermez; kaynak uydurmaz (RAG `clinical_claim_eligible`=0 → kaynak gösterilmez) |
| `src/hibrit/tabanlar.py` | `hibrit_varsayilanlari.json`'daki tabanları uygular: alerji/intolerans alanı dolu profilde tipik içerik kaynaklı kart asla "kısıt yok" değil; yalnız "bazen" rolündeki alerjen → teyit, adıyla | Onaylı kuralı gevşetmez; dosyada olmayan taban icat etmez |
| `src/hibrit/bosluk.py` | Boşluk türü + besin adı sayacı (ay bazında); ilaç için yalnız skaler | Hesap kimliği, mesaj, ilaç adı saklamaz; sayaç hatası ürün isteğini bozmaz (best-effort, telemetri gibi) |
| `src/config.py` `HIBRIT_KATMAN: bool = True` | Tek anahtar; kapalıyken `src/hibrit` hiç çağrılmaz | Kısmi aç/kapa yok (tek anahtar, tek test) |
| `besin_karari.py` | Boşluk türünü (`kimlik` + neden) yapısal döndürür; hibrit sonucu malzemelerle motoru yeniden çağırır; `kaynak_etiketi`'ne "Tipik tarife göre" / "Genel bilgi" ekler | Hibrit mantığı içermez (dosya tavanı) |
| `food_constraints.py` | `unresolved_medication_items`'ı ikiye ayırır: kimliği belli kuralsız / tanınmayan | Değişmez 1–6'ya dokunmaz (tanınmayan ilaç yine çözümsüz öğe) |

## 6. Kapsam kalemleri — tasarım ayrıntısı

### 6.1 İlaç kimlik kataloğu + "kimliği belli, kuralsız" durumu
- Kaynak: RxNorm Current Prescribable Content (kamu malı). `scripts/ilac_kimlik_kur.py` çevrimdışı indirir, yalnız IN/MIN satırlarını
  `src/rules/ilac_kimlikleri.json`'a yazar (alanlar: `rxcui`, `ad`, `tur`, `etkenler`, `kaynak_surumu`, `sha256`). Kaynak ve sürüm
  `data/clinical_evidence_registry.json` → `sources`'a kayıt.
- Mevcut 16 ilaç bağlanır: `medications_unified.json` kanonik adı ↔ katalog `ad` (İngilizce INN). Eşleşmeyen varsa betik durur (sessiz düşme yok).
- Durum makinesi (her ilaç girdisi için):
  - kurallı → bugünkü yol (değişmez);
  - kimliği belli kuralsız → ayar AÇIK: kart diğer kısıtlardan, gerekçede genel bilgi notu, etiket "Genel bilgi"; plan **uyarıyla üretilir** (bugün 422). Ayar KAPALI: bugünkü `medication:unknown`;
  - tanınmayan → bugünkü yol (Emin değilim + profil uyarısı K3), değişmez.
- Tuzak kilidi: `taslak_ilac_mi` ve `canonical_medication_name` **değişmez**; kimlik kataloğu yalnız `src/hibrit/kimlik.py` üzerinden okunur. Test: kuralsız kimlik hiçbir yolda `rules:no_match` (kısıt yok) üretmez, yalnız hibrit açıkken "Genel bilgi" etiketli kart.
- Marka teyidi: sohbet netleştirme düğmeleri (Görev 72 K1 `secenekler` olayı, zaten var) ve profil ekranındaki K3 uyarısında "Bunu mu demek istedin: amlodipin?" düğmesi. Ön yüz dokunuşu → **yeni istisna gerekir** (§9).

### 6.2 Tipik içerik (tohum + canlı önbellek)
- Şema ve kaynak sırası tasarım raporu §4 ile aynı. Tohum `data/tipik_icerik_tohum.json` (`durum: taslak`, standart yemekle aynı onay alanları).
- `scripts/tipik_icerik_tohum.py`: ad listesini veriden toplar (tarif adları, `menu_kalemleri`, taban besinleri), günlük 150 sınırıyla kaldığı yerden devam eder, çıktıyı dosyaya yazar. Sağlık verisi yok (yalnız yemek adı).
- Canlı önbellek: DUR-1 kararına bağlı. Öneri (b): `bilgi_onbellegi` `durum=canli_aday`, etiket "Tipik tarife göre (otomatik)".
- Rol birleşimi (kurucu varsayılanı): temel/sık malzemede Kaçın terimi → Kaçın; yalnız "bazen"de → teyit, adıyla.
- Eşlenmeyen malzeme: alerji/intolerans profilinde kart en iyi teyit; alerjisiz profilde diğer malzemelerden (gevşeme, ayar arkasında).

### 6.3 H12 — tek bileşenli temel gıda
- Tanım veriden: `data/ingredient_nutrition_map.json`'da USDA eşli ad **ve** `besin_adlarini_cikar` onu tek ad olarak tanıyor **ve** USDA kategorisi `hibrit_varsayilanlari.json`'daki "tek bileşen kategorileri" listesinde.
- Kategori listesi koda yazılmaz; varsayılanlar dosyasında, `durum: varsayilan_inceleme_bekliyor`. **Risk:** USDA "Fats and Oils" mayonez/margarin, "Vegetables" karışık konserve içerir. Öneri: `scripts/h12_aday_listesi.py` aday listeyi (ad, USDA adı, kategori) üretir, kurucu bir kez gözden geçirir; dosyaya yalnız gözden geçirilen adlar girer.
- Alerji kontrolü H12'de de çalışır: ad bir alerjen grubunun aliasıysa (ör. "fındık") Kaçın aynen.

### 6.4 Genel bilgi cevabı
- Ne zaman: kimliği belli kuralsız ilaç × besin; KBH evresiz durum (Aşama 2'de USDA K/P ile genişler).
- Bağlam: etken madde (kanonik ad), besin adı; kişisel uygulanabilirlik için yalnız çözülmüş kısıt etiketleri (`src/privacy/llm_context.py` kuralları aynen).
- Dayanak: `data/klinik_ilkeler.json` (§6.8). Çıkış denetimi: `celiskili_sunumlar` + "metin seviye söylemez" + "alerji profilinde uygun/güvenli/rahatça yok" + etiket zorunluluğu.
- Önbellek: `bilgi_onbellegi` `tur=genel_bilgi`, anahtar `etken_madde|besin`. Kişisel bağlamlı metin önbelleğe **girmez**; önbellekteki yalnız kişisiz kısım.
- Ücretsiz katman: gerçek kullanıcıyla çalıştırılmaz (YAYIN ÖNCESİ c).

### 6.5 Boşluk sayacı
- DUR-2 önerisi: besin adı + tür; ilaç yalnız skaler. Ad normalize edilir, en çok 40 karakter; profil kişi adlarıyla çakışan ad yazılmaz (Görev 72 K2 kişi/besin ayrımı aynı yardımcı).
- Best-effort: yazma hatası ürün isteğini bozmaz (telemetri kuralıyla aynı).

### 6.6 `HIBRIT_KATMAN` ayarı
- `src/config.py`, varsayılan `True`. Kapalıyken `src/hibrit` hiç içe aktarılmaz/çağrılmaz.
- Kapalı/açık davranış testi (§10 T1): güvenlik kapısı vakaları + gevşeme referansı ayar KAPALI iken bugünkü çıktıyla **birebir** aynı; baseline değişmez.

### 6.7 Hedef ölçüm
- `eval/gorev74/taban.py` genişler: `--hibrit acik|kapali`. Ağsız mod: LLM yerine tohum + önbellek; tohumda olmayan ad "ölçülemedi" sayılır (uydurma yok).
- "Çıkmaz" tanımı güncellenir: Emin değilim **ve** etiket "Kayıtlı kural yok" **ve** sonraki adım yok. "Tipik tarife göre" teyit kartı ya da "Genel bilgi" kartı çıkmaz değildir.
- Hedef: ayar açıkken P1–P3 (kurucunun ailesi) çıkmaz **0**. P4–P5 ayrı raporlanır (KBH ve taslak ilaçlar Aşama 2).

### 6.8 Klinik ilkeler dosyası
- `scripts/klinik_ilkeler_kur.py`: kaynak yalnız `data/klinik_onay/husna_2026-10-30.xlsx`, `husna_toplu_2026-11-08.xlsx` ve `data/clinical_evidence_registry.json` → `uzman_onaylari`/`hastalik_kurallari` (onay alanı dolu kayıtlar).
- Çıktı `data/klinik_ilkeler.json`: her satır `{ilke, gerekce, ornek, kaynak: {dosya, sha256, sayfa_satir|madde}}`. "İlke" cümlesi formdaki cevabın **kendisi** (Hüsna'nın notu, aynen); özetleme LLM'le yapılmaz.
- Doğrulama: kaynak sha256 dosyayla eşleşmezse betik durur; kaynaksız satır yok (test).

### 6.9 Geriden denetim betiği
- `scripts/bosluk_raporu.py --ay 2026-11 --n 50`: `bosluk_sayaci`'ndan en sık N besin adı + tür → `.tmp/reports/bosluk_<ay>.csv` (diyetisyen formu biçimi: ad, tür, sayı, önerilen karar sütunu boş).
- Diyetisyen düzelttiği maddeyi işaretler → ayrı görevde kalıcı kurala/tohuma dönüşür (İlke 7: öneri → uzman onayı → kayıt).

### 6.10 İlke 2 yeniden yazımı
- `principles.md` İlke 2 yeni metni (kurucu): "Onaylı bir kuralın gevşetilmesi uzman onayı ister. Kural boşluğunda hibrit katman, P1–P7 sınırları içinde çalışır; LLM/internet onaylı kuralı gevşetemez."
- Eski metin `docs/claude_md_gecmisi.md`'ye taşınır. CLAUDE.md Non-negotiables'a "Hibrit katman" maddesi (P1–P7 özeti, ayar, etiket zorunluluğu, sorgu gizliliği).
- DUR-1 (b) seçilirse İlke 7'ye istisna cümlesi aynı commit'te.

## 7. Elenen alternatifler

| Alternatif | Neden elendi |
|---|---|
| Hibrit mantığı `besin_karari.py` içine yazmak | Dosya 800 satır tavanını aşar; motorun deterministik sınırı bulanıklaşır; ayar kapalıyken "hiç çağrılmaz" garantisi zorlaşır |
| LLM'in seviyeyi doğrudan vermesi (malzeme yerine "uygun/değil") | İlke 1'e aykırı; onaylı kuralla çelişebilir; denetlenemez. Tasarım LLM'den yalnız malzeme ister |
| İlaç kimliğini `medications_unified.json`'a eklemek | `medication_rules.py:113` tuzağı: kuralsız kimlik sessizce "kısıt yok" üretir |
| Marka eşlemesini global sözlüğe yazmak (bir kullanıcının teyidi herkese) | İlke 7; yanlış teyit herkesi etkiler. Kişiye özel kayıt seçildi |
| Önbelleği bellekte tutmak | Render yeniden başlatmada kaybolur; aynı ada farklı içerik (tutarsız kart) |
| Her kullanım için ayrı tablo (tipik içerik, genel bilgi) | İki migration, aynı şekil; tek tablo + `tur` yeterli |
| WHO ATC kimlik kaynağı | Ticari kullanım yasak (tasarım raporu §8) |

## 8. Dezavantajlar (ne pahasına)

- **Gevşeme yüzeyi büyür.** H12, alerjisiz profilde eşlenmeyen malzeme, kimliği belli kuralsız ilaç: üçü de bugün "Emin değilim" olan kartı "kısıt yok"a ya da "Genel bilgi"ye çevirir. Hepsi ayar arkasında ve YAYIN ÖNCESİ (a) diyetisyen onayına bağlı; ama ayar varsayılan AÇIK.
- **LLM içeriği yanlış olabilir.** "Börek"te peyniri unutan bir içerik süt alerjisinde yanlış güven verebilir; alerji tabanı (teyit) bunu sınırlar: alerji/intolerans profilinde tipik içerik kaynaklı kart asla "kısıt yok" olmaz. Alerjisiz profilde (ör. yalnız hipertansiyon) unutulan malzeme gerçek bir gevşemedir.
- **Ad zehirleme (DUR-1 b).** Kötü niyetli kullanıcı uydurma bir adı ilk sorup önbelleğe saçma içerik yerleştirebilir; başka kullanıcı aynı uydurma adı sormadıkça etkisiz. Şema doğrulaması + `tanimsiz` bayrağı + aylık denetim sınırlar; tamamen kapatmaz.
- **Maliyet ve kota.** Tohum 3 gün sürer; canlı ıskalar 150/gün bütçesini paylaşır. Kota dolunca teknik hata mesajı (Aşama 0 f) + motorun kartı.
- **Test yükü.** Tasarım raporu §14'teki 10 dosya / 33 geçiş güncellenir; baseline yalnız ayar kapalıyken değişmez, açık konum için ayrı beklenen değerler gerekir.
- **Ön yüz istisnası** (marka teyidi düğmesi, etiket gösterimi menüde) dondurulmuş `frontend/`'e yeni dokunuş demek.
- **RxNorm İngilizce.** Türkçe ticari adların çoğu TİTCK'e (L5) kadar yakınlık önerisi + kullanıcı teyidiyle çözülür; "Tansiyon ilacı" gibi sınıf ifadeleri çözülmez (bugünkü gibi tanınmayan).

## 9. Etkilenecek dosyalar ve kapı yolları

| Yol | Ne değişecek | Kapı |
|---|---|---|
| `src/hibrit/__init__.py`, `kimlik.py`, `tipik_icerik.py`, `genel_bilgi.py`, `tabanlar.py`, `bosluk.py` | Yeni paket | **Evet** (yeni `src/` dosyaları) |
| `src/quality/besin_karari.py` | Boşluk türü dönüşü, hibrit sonucu ile yeniden karar, yeni etiketler | **Evet** |
| `src/quality/food_constraints.py` | Kimliği belli kuralsız / tanınmayan ayrımı | **Evet** |
| `src/rules/ilac_kimlikleri.json` | Yeni kimlik kataloğu | **Evet** (`src/rules/`, yeni dosya) |
| `data/hibrit_varsayilanlari.json`, `data/tipik_icerik_tohum.json`, `data/klinik_ilkeler.json` | Yeni veri dosyaları | **Evet** (klinik `data/`) |
| `data/clinical_evidence_registry.json` | RxNorm kaynak kaydı | **Evet** |
| `src/db/sema_ek.py` + `src/db/__init__.py` | İki tablo `_ensure_db` | Hayır (mevcut modül içi); `src/database.py`'ye dokunulmaz |
| `alembic/versions/20261115_0022_hibrit_onbellek.py` | Migration paritesi | **Evet** |
| `src/config.py` | `HIBRIT_KATMAN` | Hayır |
| `src/messages.py` | Etiket ve kart metinleri | Hayır |
| `src/routers/tools.py`, `src/chat_guvenlik.py`, `src/menu_agent.py` | Kimliği belli kuralsız ilaçta plan uyarıyla; menü bölümleri karttan | Hayır (mevcut modüller). `tools.py` 800+ satır: net satır artmaz |
| `scripts/ilac_kimlik_kur.py`, `tipik_icerik_tohum.py`, `h12_aday_listesi.py`, `klinik_ilkeler_kur.py`, `bosluk_raporu.py` | Çevrimdışı betikler | Hayır |
| `eval/gorev74/taban.py` | `--hibrit` anahtarı, çıkmaz tanımı | Hayır |
| `docs/architecture/principles.md`, `CLAUDE.md`, `docs/claude_md_gecmisi.md` | İlke 2 (ve DUR-1 b ise İlke 7) | Hayır |
| `frontend/modules/chat-widget.js`, `profile-*.js` | Marka teyidi düğmesi | Yeni istisna (kurucu) |

Kapı komutu (uygulama başlarken; dizin ya da dosya yolu, glob yok):
```
python .claude/hooks/architecture_gate.py --approve --paths src/hibrit src/quality/besin_karari.py src/quality/food_constraints.py src/rules/ilac_kimlikleri.json data/hibrit_varsayilanlari.json data/tipik_icerik_tohum.json data/klinik_ilkeler.json data/clinical_evidence_registry.json alembic/versions/20261115_0022_hibrit_onbellek.py --reason "Gorev 74 Asama 1 hibrit katman"
```
90 dakikalık süre tüm aşamaya yetmez; uygulama alt adımlara bölünür (§11), her alt adım kendi kapı penceresinde commit edilir.

## 10. Test planı (önce kırmızı)

| # | Test | Kilitlediği |
|---|---|---|
| T1 | **Ayar kapalı = bugün**: güvenlik kapısı vakaları + `test_eslestirici_gevseme_yok` referansı + taban 5 profil × 40 besin, `HIBRIT_KATMAN=False` iken kart (karar, kimlik, gerekçe) Aşama 0 sonucu ile birebir | Geri dönüş garantisi; baseline değişmez |
| T2 | **Gevşememe**: ayar açıkken her (profil, besin) için onaylı kural eşleşiyorsa `seviye(hibrit) ≥ seviye(motor)`; güvenlik kapısı + gevşeme referansı + profil × katalog çarpımı | Yeni İlke 2 |
| T3 | **Alerji tabanı**: alerji/intolerans alanı dolu profilde tipik içerik kaynaklı kart asla "Kayıtlı kısıt bulunmadı" değil; yalnız "bazen"deki alerjen → teyit, adıyla | Kurucu varsayılanı, P3 |
| T4 | **Tuzak**: kimliği belli kuralsız ilaç hiçbir yolda `rules:no_match` üretmez; `taslak_ilac_mi`/`canonical_medication_name` çıktıları değişmez | `medication_rules.py:113` |
| T5 | **Sorgu gizliliği**: sentinel profil (ad, soyad, hastalık, yaş, ilaç markası) → tipik içerik LLM yükünde profil alanı yok; genel bilgide yalnız çözülmüş etiketler (`test_llm_context_privacy` kalıbı) | P5 |
| T6 | **Erişilemezlik**: LLM sahte hata/kota → teknik hata metni + motorun kartı; "Emin değilim" bilgi eksikliği metni değil | Aşama 0 (f) ile tutarlı |
| T7 | **Etiket zorunluluğu**: `kaynak_etiketi` olmayan kart istemciye gitmez (sohbet olayı, v2 aracı, plan, menü) | Tasarım §5 |
| T8 | **Önbellek tutarlılığı**: aynı ad iki istekte aynı içerik; sürüm değişince yeniden üretim; kayıtta hesap kimliği/profil kolonu yok (şema testi) | DUR-1, İlke 7 |
| T9 | **Sıfır-PHI**: `bosluk_sayaci`'na ilaç adı yazılmaz; log satırlarında ad yok (`test_ayristirici_gunluk_67` kalıbı) | DUR-2 |
| T10 | **Marka teyidi**: teyitsiz eşleme kaydedilmez; teyit yalnız o profile yazılır, başka hesabın kartını değiştirmez | Kurucu kararı 6, İlke 7 |
| T11 | **Klinik ilkeler**: her satırda kaynak (dosya + sha256 + satır); sha256 uyuşmazsa betik durur | Uydurma yok |
| T12 | **Enjeksiyon**: tipik içerik çıktısında talimat metni şemaya sığmaz; şema dışı alan atılır | P7 (web Aşama 2'de) |
| T13 | **Migration paritesi**: iki tablo `_ensure_db` ↔ alembic 0022 (`tests/test_db_core_bolme_32.py` deseni) | CLAUDE.md |
| T14 | **Hedef ölçüm**: `taban.py --hibrit acik` P1–P3 çıkmaz 0 (ağsız: tohum + önbellek; tohumda olmayan ad "ölçülemedi" olarak ayrı sayılır, başarı sayılmaz) | Görev 74 hedefi |

Kırılacak/güncellenecek mevcut testler: tasarım raporu §14 listesi (10 dosya, 33 geçiş) — yalnız ayar AÇIK beklentileri; ayar kapalı beklentileri T1'de aynen kalır. Güvenlik kapısı baseline'ı ayar kapalıyken değişmez.

## 11. Uygulama sırası (her biri ayrı commit, önce kırmızı test, kendi kapı penceresi)

1. `HIBRIT_KATMAN` + T1 (ayar kapalı = bugün) + boş `src/hibrit` paketi.
2. Tablolar + alembic 0022 + T8/T9/T13.
3. Kimlik kataloğu betiği + `ilac_kimlikleri.json` + kimliği belli kuralsız durumu + T4/T10.
4. Tipik içerik + H12 + tabanlar + T2/T3/T5/T6/T12; tohum betiği (3 gün, 150/gün).
5. Genel bilgi + klinik ilkeler dosyası + T7/T11.
6. Boşluk sayacı + rapor betiği.
7. İlke 2 (ve DUR-1 kararına göre İlke 7) metinleri + CLAUDE.md.
8. `taban.py` hedef ölçüm (T14) → bağımsız inceleme (Orkestrasyon 2) → tam sıra (kapı kapalıyken tam paket, e2e, 38d).

## 12. Güvenlik etkisi

- **Altı değişmez:** 1 (hastalık yasaklı malzeme olmaz) ve 2 (alerji katalogla çözülür) dokunulmaz: tipik içerik yalnız malzeme ekler, çözümü motor yapar. 5 (çözümsüz öğe) genişler: tanınmayan ilaç yine çözümsüz; kimliği belli kuralsız ilaç **çözümsüz değil** ama ayrı durum (gevşeme, ayar arkasında). 6 dokunulmaz.
- **Sıfır-PHI:** yeni tablolar kişisiz; ilaç adı sayaca girmez (DUR-2); LLM'e tipik içerikte yalnız yemek adı gider.
- **Fail-closed:** GENERATE → CHECK → REPAIR (≤2) → 422 yolu değişmez. Tek değişiklik: kimliği belli kuralsız ilaçta plan 422 yerine uyarıyla üretilir (ayar açıkken; kurucu varsayılanı; YAYIN ÖNCESİ a).
- **Avukat:** L1 (yeni kullanım yerleri), L3 (ücretsiz katman), L4 (genel bilgi sorumluluğu) YAYIN ÖNCESİ zorunlu listesinde.

---
**Kurucu kararı gereken noktalar:** DUR-1 (İlke 7: a / **b** / c), DUR-2 (ilaç boşluğu: **skaler** / RxCUI k≥5), H12 kategori listesinin kurucu gözden geçirmesi, marka teyidi ön yüz istisnası.

**Onayınızı bekliyorum. Kodu yazmam için "Mantığı anladım, kodu yaz" demeniz yeterli.**
