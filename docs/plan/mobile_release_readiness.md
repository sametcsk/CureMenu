# CureMenu — Mobile Release Readiness

**Durum:** Taslak · Uygulanmadı · Kod değişikliği içermez
**Kapsam:** Google Play ve App Store yayını için teknik, API ve uyumluluk hazırlığı.

---

## 1. Mevcut Durum

### 1.1 İstemci mimarisi

Bugünkü istemci **tarayıcı içinde çalışan, paketleyicisiz (bundler-less) statik bir web arayüzüdür**:

- `api.py` `frontend/` dizinini `StaticFiles` ile sunar; sayfalar `FileResponse` ile döner.
- `frontend/modules/api-client.js` modül sistemi kullanmaz; her şey `window.*` üzerine yazılır.
- Üretilmiş bir API istemcisi (OpenAPI client) yoktur.

### 1.2 Mobil için doğrudan engel: oturum akışı

| Bileşen | Davranış | Mobil etkisi |
|---|---|---|
| `src/auth.py` `get_current_user` | Önce `access_token` cookie'sini okur, **sonra `Authorization: Bearer`'a düşer** — kodda "Gelecekte mobil uygulama için" yorumu ile | ✅ Bearer destekli |
| `src/routers/auth.py` `/api/refresh` | **Yalnızca** `request.cookies.get("refresh_token")` okur | ❌ **Bearer/gövde alternatifi yok** |
| `_set_auth_cookies` | access 15 dk (path yok), refresh 7 gün (`path="/api"`), HttpOnly + SameSite=Lax | Native istemcide cookie yönetimi kırılgan |
| `frontend/modules/api-client.js` | `const API = ''` — **aynı köken sabit kodlu** | ❌ Native uygulamadan kullanılamaz |
| Tüm istekler | `credentials: 'include'` zorunlu | Cookie'siz istemci senaryosu desteklenmiyor |

**Net sonuç:** Erişim token'ı Bearer ile çalışır ama **yenilenemez**. 15 dakika sonra native istemci oturumu düşer ve yeniden giriş gerekir. Bu, mobil yayının **tek en kritik teknik engelidir** ve düzeltmesi küçüktür.

### 1.3 Kimlik kısıtı

`src/models.py` telefon doğrulaması: `^(05\d{9}|5\d{9}|\+905\d{9})$` — **yalnızca Türkiye numaraları.** Mağazalar küresel dağıtım yapar; Türkiye dışından indiren bir kullanıcı **kayıt olamaz**. Ayrıca telefon numarası doğrulanmıyor (SMS OTP yok) — mağaza incelemesinde hesap kurtarma ve kimlik doğrulama sorusu doğurabilir.

### 1.4 Yük ve gövde boyutu

`ScanMenuImageRequest.image_base64` ve `FridgeScanRequest.image_base64` için `max_length=8_000_100` — istek başına **8 MB base64 JSON gövdesi**. Mobil şebekede bu:
- yüksek yükleme süresi ve zaman aşımı riski,
- veri kullanımı şikâyeti,
- tek worker'da bellek baskısı

anlamına gelir. Sunucuda depolanan hali ise `MAX_MEDIA_BYTES = 700_000`'a düşürülüyor (`src/routers/media.py`) — yani **büyük kısmı boşuna taşınıyor.**

Ayrıca medya `GET` uç noktasında **rate limit yok** ve BLOB tam base64 data URI olarak dönüyor.

### 1.5 Uygulama sürüm yönetimi

- Zorunlu güncelleme (force update) mekanizması yok.
- API sürümleme yok (`/api/...` düz).
- İstemci sürümü sunucuya bildirilmiyor (yalnızca `analytics_events.app_version` alanı var).
- **Bu, mobilde kritik farktır:** web'de eski istemci bir sonraki yenilemede kaybolur; mobilde eski sürüm **aylarca** kullanımda kalır. Bu nedenle her API değişikliği geriye dönük uyumlu olmak zorundadır.

### 1.6 Uyumluluk yüzeyi

| Konu | Durum |
|---|---|
| Gizlilik politikası / aydınlatma metni | Repo'da gizlilik dokümanları var; **mağaza formatında beyan hazırlanmamış** |
| Hesap silme (mağaza zorunluluğu) | `scripts/enforce_data_retention.py` var ama **elle**; uygulama içi self-servis hesap silme akışı yok |
| Sağlık verisi beyanı | Play Data Safety / App Store Privacy Nutrition Label hazırlanmamış |
| Tıbbi cihaz sınıflandırması | Değerlendirme yapılmamış — **hukuki risk** |
| Yaş sınırı / ebeveyn onayı | Aile üyeleri (çocuklar dahil) veri girilebiliyor; COPPA/KVKK çocuk verisi değerlendirmesi yok |
| İzinler | `Permissions-Policy: camera=(self), microphone=(), geolocation=()` — kamera kullanımı beyan edilmeli |

---

## 2. Risk

| # | Risk | Şiddet |
|---|---|:--:|
| B1 | **Oturum 15 dakikada düşer** — refresh Bearer desteklemiyor; kullanılamaz mobil deneyim | KRİTİK |
| B2 | **Tıbbi cihaz / sağlık iddiası sınıflandırması yapılmamış** — mağaza reddi veya regülasyon yaptırımı | KRİTİK |
| B3 | **Uygulama içi hesap silme yok** — hem Play hem App Store zorunlu tutuyor; **red sebebi** | KRİTİK |
| B4 | **Türkiye dışı kullanıcı kayıt olamaz** — küresel mağazada indirilir, kullanılamaz; kötü değerlendirme + red riski | YÜKSEK |
| B5 | **Zorunlu güncelleme yok** — kırıcı API değişikliği eski istemcileri bozar, geri alınamaz | YÜKSEK |
| B6 | **API sürümleme yok** — mobil ile web aynı sözleşmeyi paylaşıyor, biri diğerini kırar | YÜKSEK |
| B7 | **8 MB gövde** — mobil şebekede zaman aşımı ve veri şikâyeti | ORTA |
| B8 | **Medya GET limitsiz** — mobilde yeniden deneme döngüleri maliyeti artırır | ORTA |
| B9 | **Telefon doğrulaması yok** — hesap devralma ve kurtarma zayıflığı | ORTA |
| B10 | **Çocuk verisi** aile üyesi olarak giriliyor; ebeveyn onayı akışı yok | YÜKSEK |
| B11 | **Sertifika sabitleme / güvenli depolama** kararı verilmemiş (token nerede saklanacak) | ORTA |
| B12 | **Tek instance** — mağaza lansman zirvesini karşılayamaz | KRİTİK (bkz. async_jobs_and_scaling_plan) |

---

## 3. Hedef Durum

### 3.1 İstemci stratejisi kararı (öncelikli)

Üç seçenek; **bu karar planın geri kalanını belirler**:

| Seçenek | Efor | Avantaj | Dezavantaj |
|---|:--:|---|---|
| **A. WebView sarmalayıcı** (Capacitor) | Düşük (**çıplak sarmalayıcı 5-8 AG**; native yeteneklerle **8-14 AG** — §5.2) | Mevcut frontend yeniden kullanılır; hızlı yayın | Mağaza "yalnızca web sitesi" reddi riski; native his zayıf; offline yok |
| **B. Native/çapraz platform** (React Native / Flutter) | Yüksek (40-60 AG) | Tam mağaza uyumu, offline, push, native deneyim | Yeni kod tabanı, ayrı bakım |
| **C. PWA** | Çok düşük | Mağaza gerekmez | **Hedef "Play + App Store yayını" karşılanmaz** |

**Öneri: A ile başlayıp B'ye evrilmek** — ancak A'nın kabul edilebilmesi için uygulamanın *web sitesinden fazlası* olması gerekir: kamera entegrasyonu, push bildirim, offline profil görüntüleme, native paylaşım. Bu dört yetenek olmadan Apple'ın 4.2 "Minimum Functionality" kuralı gerçek bir red riskidir.

Hangi seçenek seçilirse seçilsin, **API tarafındaki hazırlık aynıdır** ve aşağıdaki maddeler ortaktır.

### 3.2 API hedef durumu

1. **Token tabanlı oturum tam çalışır**: login → access + refresh (gövdede), refresh Bearer/gövde ile yenilenir, çıkış revoke eder. Web cookie yolunu korur; iki yol paralel yaşar.
2. **Yapılandırılabilir taban URL** — istemci `API` değerini derleme zamanında alır.
3. **API sürümleme** — `/api/v1/...`; kırıcı değişiklik yeni sürümde.
4. **İstemci sürümü başlığı** (`X-Client-Version`) ve sunucu tarafında **asgari desteklenen sürüm** kontrolü → zorunlu güncelleme yanıtı.
5. **Küresel telefon desteği** veya e-posta tabanlı alternatif kimlik.
6. **Uygulama içi hesap silme** — self-servis, doğrulamalı, geri alınamaz, retention politikasına bağlı.
7. **Yükleme optimizasyonu** — multipart yükleme, istemci tarafında yeniden boyutlandırma, gövde sınırının gerçekçi seviyeye çekilmesi.
8. **Üretilmiş OpenAPI istemcisi** — sözleşme kayması engellenir.

---

## 4. Bağımlılıklar

| Bağımlılık | Neden | Kaynak |
|---|---|---|
| **PostgreSQL geçişi** | Lansman trafiği tek instance'ta karşılanamaz | postgres_migration_plan |
| **Çoklu worker / ölçek** | Aynı gerekçe | async_jobs_and_scaling_plan |
| **Yük testi** | Lansman kapasitesi kanıtı | load_testing_plan |
| **Hukuki değerlendirme** | Tıbbi cihaz sınıflandırması, sağlık iddiası dili | hukuk — **kod öncesi** |
| **Gizlilik beyanları** | Play Data Safety, App Store Privacy Label | hukuk + ürün |
| **Mağaza hesapları** | Apple Developer, Google Play Console, kuruluş doğrulaması | operasyon (süre alır) |
| **Push altyapısı** (seçilirse) | FCM / APNs | altyapı |
| İstemci stratejisi kararı (§3.1) | Tüm efor tahminini belirler | ürün |

---

## 5. Tahmini Efor

### 5.1 API hazırlığı (istemci seçeneğinden bağımsız)

| # | Adım | Efor (AG) |
|:--:|---|:--:|
| N1 | Refresh akışının Bearer/gövde desteği + token yanıt modeli | 1-2 |
| N2 | Yapılandırılabilir taban URL + CORS'un mobil kökenler için gözden geçirilmesi | 0,5-1 |
| N3 | API sürümleme (`/api/v1`) ve geriye dönük uyumluluk politikası | 2-3 |
| N4 | İstemci sürüm başlığı + zorunlu güncelleme yanıtı | 1-2 |
| N5 | Uygulama içi hesap silme akışı (self-servis, doğrulamalı) | 2-3 |
| N6 | Küresel telefon / e-posta kimlik desteği | 2-3 |
| N7 | Yükleme optimizasyonu (multipart, boyut sınırı, medya GET limiti) | 2-3 |
| N8 | OpenAPI istemci üretimi + sözleşme testi | 1-2 |
| **Ara toplam** | | **11,5-19 AG** |

### 5.2 İstemci

| Seçenek | Efor (AG) |
|---|:--:|
| A. Capacitor sarmalayıcı + native yetenekler (kamera, push, offline profil) | 8-14 |
| B. React Native / Flutter | 40-60 |

> **§3.1'deki 5-8 AG ile buradaki 8-14 AG farkı:** §3.1 tablosu yalnızca **çıplak WebView sarmalayıcısını** (proje iskeleti, derleme hattı, imzalama) 5-8 AG olarak verir. Buradaki 8-14 AG, Apple 4.2 "Minimum Functionality" reddini önlemek için **zorunlu olan native yetenekleri** (kamera entegrasyonu, push bildirim, offline profil görüntüleme, native paylaşım) de içerir. §5.3 toplamı **8-14 AG'yi** kullanır; 5-8 AG tek başına yayınlanabilir bir uygulama üretmez.

### 5.3 Uyumluluk ve yayın

| # | Adım | Efor (AG) |
|:--:|---|:--:|
| U1 | Tıbbi cihaz / sağlık iddiası hukuki değerlendirmesi | dış — takvim riski |
| U2 | Gizlilik beyanları (Play Data Safety + App Store Privacy Label) | 2-3 |
| U3 | Mağaza varlıkları (ikon, ekran görüntüleri, açıklama, yaş derecesi) | 2-3 |
| U4 | Mağaza inceleme yanıt döngüsü (tipik 2-3 tur) | 3-5 |
| **Ara toplam** | | **7-11 AG + hukuk süresi** |

**Toplam (Seçenek A ile): 26,5-44 AG** + hukuki değerlendirme süresi.

| Bileşen | Efor (AG) |
|---|:--:|
| §5.1 API hazırlığı | 11,5-19 |
| §5.2 İstemci — Seçenek A | 8-14 |
| §5.3 Uyumluluk ve yayın | 7-11 |
| **Toplam** | **26,5-44** |

Seçenek B ile istemci kalemi 40-60 AG olur → **58,5-90 AG**. U1 (hukuki değerlendirme) bir dış bağımlılıktır ve AG toplamına dahil değildir; takvim riski olarak ayrı izlenir.

---

## 6. Başarı Kriteri

| # | Kriter | Doğrulama |
|---|---|---|
| MB1 | **Cookie'siz tam oturum döngüsü** çalışır | Otomatik test: login → korumalı istek → refresh → korumalı istek → logout, hiç cookie kullanmadan |
| MB2 | **Access token süresi dolduğunda sessiz yenileme** çalışır | 15 dk sonrası istek kesintisiz devam eder |
| MB3 | **Zorunlu güncelleme** çalışır | Eski `X-Client-Version` ile istek → yönlendirici yanıt |
| MB4 | **Uygulama içi hesap silme** uçtan uca çalışır | Silme sonrası veri retention politikasına uygun; giriş yapılamaz |
| MB5 | **Küresel kayıt** mümkün | TR dışı bir kimlikle kayıt + giriş |
| MB6 | **API sürümü sabit** | `/api/v1` sözleşmesi test ile kilitli; kırıcı değişiklik CI'da yakalanır |
| MB7 | **Yükleme mobil şebekede kabul edilebilir** | 3G benzeri koşulda görsel yükleme < 15 sn, timeout yok |
| MB8 | **Mağaza gizlilik beyanları veri gerçeğiyle uyumlu** | Beyan ↔ `database_audit.md` §3 matrisi çapraz kontrol |
| MB9 | **Lansman kapasitesi kanıtlı** | Yük testi raporu hedef eşzamanlılığı karşılıyor |
| MB10 | **Her iki mağazada inceleme geçilmiş** | Yayın |

---

## 7. Geri Dönüş Planı

Mobil yayının en önemli farkı: **mağazada yayınlanan sürüm geri alınamaz.** Kullanıcı cihazındaki eski sürüm silinemez. Bu nedenle geri dönüş **sunucu tarafında** kurgulanmalıdır.

| Katman | Geri dönüş mekanizması |
|---|---|
| **API değişikliği** | Sürümleme sayesinde `/api/v1` dokunulmadan kalır; yeni davranış `/api/v2`'de. Eski istemciler etkilenmez. |
| **Sunucu tarafı özellik** | Özellik bayrağı — mobil istemci güncellenmeden kapatılabilir |
| **Bozuk mobil sürüm** | Zorunlu güncelleme mekanizması (N4) ile kullanıcı yeni sürüme itilir. **Bu mekanizma ilk sürümde olmalıdır** — sonradan eklenemez, çünkü onu ekleyecek sürümü zorunlu kılacak mekanizma yoktur. |
| **Mağaza yayını** | Aşamalı dağıtım (Play staged rollout %1→%10→%50→%100; App Store phased release). Sorun görülürse dağıtım durdurulur. |
| **Kritik hata** | Play'de yayın durdurulup önceki APK'ye geri dönülebilir; App Store'da önceki sürüme dönüş sınırlıdır → düzeltme sürümü tek yol |

**Vurgulanması gereken:** Zorunlu güncelleme (N4) ve API sürümleme (N3), **ilk mobil sürümden önce** hazır olmalıdır. İkisi de sonradan eklendiğinde işe yaramaz.

---

## 8. İlk Uygulanacak Görevler

**Aşama 0 — Kararlar (kod yok)**

| # | Görev | Neden kritik |
|:--:|---|---|
| 1 | **İstemci stratejisi kararı** (§3.1: Capacitor / Native) | Tüm efor tahminini belirler; Apple 4.2 riski değerlendirilmeli |
| 2 | **Tıbbi cihaz / sağlık iddiası hukuki değerlendirmesi başlatılır** | En uzun takvim kalemi; erken başlamazsa yayını geciktirir |
| 3 | **Hesap silme politikası**: neyi siler, neyi anonimleştirir, klinik denetim izi ne olur (3-5 yıl saklama ile çelişki) | Mağaza zorunluluğu ile regülasyon saklama süresi çatışıyor — çözülmeli |
| 4 | **Kimlik stratejisi**: telefon küreselleşsin mi, e-posta mı eklensin, SMS OTP olacak mı | B4 ve B9'u birlikte çözer |
| 5 | **Çocuk verisi değerlendirmesi**: aile üyesi olarak çocuk verisi girilmesi için onay modeli | B10 |
| 6 | **API sürümleme ve destek politikası**: kaç sürüm desteklenecek, ne kadar süreyle | N3'ün ön koşulu |

**Aşama 1 — En yüksek kazanç/maliyetli teknik düzeltmeler (ayrı onayla)**

| # | Görev | Efor |
|:--:|---|:--:|
| 7 | **`/api/refresh`'e Bearer/gövde token desteği** — B1'i kapatır, tek dosyada küçük değişiklik | 1-2 AG |
| 8 | **İstemci sürüm başlığı + asgari sürüm kontrolü** — sonradan eklenemez | 1-2 AG |
| 9 | **Medya GET'e rate limit** | 0,25 AG |
| 10 | **Görsel gövde sınırının gerçekçi seviyeye çekilmesi** (8 MB → sunucudaki 700 KB hedefiyle uyumlu) | 0,5 AG |

> **Bu doküman uygulama içermez.** 7-10 arası görevler kod değişikliği gerektirir ve ayrı onaya tabidir. Hiçbir mağaza yayını, PostgreSQL geçişi ve yük testi tamamlanmadan planlanmamalıdır (B12).
