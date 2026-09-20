# CureMenu — Multi-Tenant & Diyetisyen B2B Plan (Geçiş 2)

**Durum:** Taslak · Uygulanmadı · Kod değişikliği içermez
**Kapsam:** **Yalnızca** tek kullanıcı/B2C yapıdan tenant'lı B2B diyetisyen yapısına geçiş.
**Kapsam dışı:** Veritabanı motoru değişimi → [postgres_migration_plan.md](postgres_migration_plan.md).

> **Sıralama kuralı:** Bu geçiş, PostgreSQL geçişinden **sonra** başlar. Gerekçe: tenant izolasyonu, FK'ları uygulanmayan ve tüm sağlık verisini tek JSON blob'unda tutan bir şemada garanti edilemez. SQLite üzerinde inşa edilen bir yetkilendirme katmanı, sonradan motor değiştiğinde yeniden yazılır ve bu sırada sağlık verisinde çapraz-kiracı sızıntısı riski doğar.

---

## 1. Mevcut Durum

### 1.1 Kimlik ve yetki modeli

| Katman | Bugünkü hali | Kanıt |
|---|---|---|
| Kimlik | **Telefon numarası** birincil anahtar; her yerde taşınır | `profiles.telefon` PK; `src/models.py` telefon regex `^(05\d{9}\|5\d{9}\|\+905\d{9})$` — yalnız Türkiye |
| Oturum | HttpOnly cookie'de JWT; refresh rotasyonu + jti iptali | `src/routers/auth.py:79-98`, `:171-187` |
| Rol | `create_tokens(user_id, role="user")` bir `role` claim'i üretir — **hiçbir çağıran bunu set etmez, hiçbir dependency okumaz** | `src/auth.py:29-46` |
| Yetkilendirme | Yok. Tek kontrol: "istek sahibinin telefonu = kaydın telefonu" | tüm router'lar |
| Ayrıcalıklı erişim | **Tek statik paylaşımlı bearer token** | `src/admin_auth.py:22-26` |
| Denetim izi | `clinical_decisions` + `decision_events` (klinik kararlar için) | — |
| **Erişim denetimi izi** | **Yok** — kimin hangi hastanın verisini okuduğu kaydedilmiyor | — |

`require_admin`, `hmac.compare_digest` ile tek bir ortam değişkenini karşılaştırır ve değişken tanımsızsa 403 ile kapanır. Bu, doğru bir fail-closed davranıştır ama **kişi bazlı kimlik, yetki kapsamı ve erişim kaydı içermez**. Bir diyetisyenin bu mekanizmayla hasta verisine erişmesi, tüm hastaların verisine erişmesi anlamına gelir.

### 1.2 Veri modeli — B2B neden bugün *ifade edilemez*

Tüm aile sağlık grafiği tek bir Pydantic nesnesinin JSON serileştirmesidir:

```python
# src/models.py
class KullaniciProfili(BaseModel):
    ana_kullanici: Optional[AileUyesi] = None
    aile_uyeleri: list[AileUyesi] = Field(default_factory=list)
```

Veritabanında `users`, `family_members`, `dietitians`, `organizations`, `memberships`, `consents` **hiçbiri yoktur**. Sonuç:

- Bir diyetisyene "yalnızca şu 12 hastayı görebilir" demek için **bağlanacak bir varlık yok**.
- Bir aile üyesine satır düzeyinde erişim verilemez — üye bir satır değil, blob içindeki bir dizi elemanı.
- Rıza (consent), kapsamı ve süresi kaydedilemez.
- `profil_kaydet_db` blob'un tamamını ezdiği için, diyetisyen ve hasta aynı anda yazarsa biri diğerinin değişikliğini **sessizce siler**.

### 1.3 Belgelenmiş vaat ile kod arasındaki fark

`docs/audit/database_audit.md` §3 gizlilik matrisi, erişim rolü sütununda şunları **zaten** listeliyor:

| Veri | Belgelenen erişim rolü | Koddaki karşılığı |
|---|---|---|
| Sağlık profili | Kullanıcı, **Yetkili Diyetisyen** | yok |
| Tahlil değerleri | Kullanıcı, **Yetkili Diyetisyen** | yok |
| Klinik kararlar | **Diyetisyen, Klinik Denetçi** | yok |
| Telemetri | **Admin, Mühendislik** | tek paylaşımlı token |

Bu, planın en önemli tek bulgusudur: **belge, uygulanmamış bir yetkilendirme modelini varsaymış durumda.** B2B satışında bu matris müşteriye gösterilirse, teknik gerçeklikle uyuşmayan bir taahhüt verilmiş olur. Matris ya kod ile hizalanmalı ya da "planlanan" olarak işaretlenmelidir.

---

## 2. Risk

| # | Risk | Şiddet | Not |
|---|---|:--:|---|
| T1 | **Çapraz-kiracı sağlık verisi sızıntısı** — tenant kolonu unutulan tek bir sorgu, başka bir diyetisyenin hastasını gösterir | KRİTİK | Özel nitelikli veri; KVKK md. 6. İzolasyon uygulama katmanına bırakılırsa "unutmak" kaçınılmazdır |
| T2 | **Rızasız erişim** — diyetisyen hastanın onayı olmadan veriye ulaşır | KRİTİK | Onay modeli yok; hukuken erişim dayanağı oluşmaz |
| T3 | **Erişim izi yokluğu** — "kim, ne zaman, hangi hastayı gördü" sorusu cevaplanamaz | KRİTİK | Veri ihlali bildiriminde ve denetimde zorunlu |
| T4 | **Blob'da kayıp güncelleme** — hasta ve diyetisyen eşzamanlı yazarsa biri silinir | KRİTİK | `src/database.py` tam blob overwrite |
| T5 | **Yetki yükselmesi** — `role` claim'i var ama doğrulanmıyor; ileride okunmaya başlanırsa istemci etkisi olmaz (imzalı) ama sunucu tarafı atama kaynağı belirsiz | YÜKSEK | Rol **yalnızca** DB'den okunmalı, token'dan değil |
| T6 | **Telefon = kimlik varsayımı** — diyetisyen ve hasta aynı ad alanını paylaşır; bir diyetisyen "hasta" gibi kayıt olabilir | YÜKSEK | Ayrı hesap türü ve doğrulama gerekir |
| T7 | **Mesleki doğrulama yok** — diyetisyenlik belgesi doğrulanmadan hasta verisine erişim verilemez | YÜKSEK | Kayıt akışına manuel/otomatik doğrulama adımı |
| T8 | **Rıza geri çekilmesi işlenemez** — hasta onayı geri çekince erişim ve türetilmiş veriler ne olacak? | YÜKSEK | Geri çekme akışı ve etkisi tanımlanmalı |
| T9 | **Tenant başına veri saklama farkı** — kurum sözleşmeleri farklı retention isteyebilir | ORTA | Retention scripti bugün global çalışıyor |
| T10 | **Kurum silinmesi** — kurum ayrılınca hasta verisi kime ait? | ORTA | Sahiplik: veri hastaya aittir, kuruma değil — sözleşmede netleşmeli |
| T11 | **Rate limit tenant-agnostik** — bir kurum tüm kotayı tüketebilir | ORTA | Tenant bazlı kota (bkz. async_jobs_and_scaling_plan) |

---

## 3. Hedef Durum

### 3.1 Kavramsal model

```
organizations (kurum / klinik)
   └── memberships (kişi ↔ kurum ↔ rol)
          ├── role: owner | dietitian | auditor | support
          └── status: active | suspended
users (hesap — hasta veya profesyonel)
   └── subjects (sağlık verisinin öznesi: kendisi veya aile üyesi)
          └── health kayıtları (satır bazlı)
care_relationships (diyetisyen ↔ subject)
   ├── consent_id  → consents
   ├── scope: profile | labs | plans | chat_history
   └── valid_from / valid_until
consents (rıza kaydı)
   ├── granted_by (subject sahibi)
   ├── scope, purpose, version
   └── granted_at / revoked_at
access_logs (erişim denetim izi — append-only)
   └── actor, subject, action, scope, at, result
```

**Sahiplik ilkesi:** Sağlık verisi **subject'e** aittir; organizasyona değil. Organizasyon yalnızca **rıza aracılığıyla** erişim kazanır. Kurum ayrıldığında erişim düşer, veri kalır.

### 3.2 Şema normalizasyonu (bu geçişin ön adımı)

`profil_data` blob'u satırlara açılır:

| Yeni tablo | İçerik |
|---|---|
| `subjects` | ana kullanıcı + aile üyeleri (her biri bir satır) |
| `subject_conditions` | hastalıklar |
| `subject_allergies` | alerjiler |
| `subject_medications` | ilaçlar |
| `subject_measurements` | boy, kilo, tahlil değerleri |

Bu, `database_audit.md` §2.2'nin önerdiği yapının doğrudan karşılığıdır. Blob, geçiş süresince `JSONB` olarak **paralel tutulur** ve satırlar gerçek kaynak olduğunda kaldırılır (aşağıda §7).

### 3.3 İzolasyon stratejisi — üç katman

| Katman | Mekanizma | Rolü |
|---|---|---|
| 1 | **PostgreSQL RLS** (Row-Level Security), oturum değişkeniyle tenant bağlamı | Son savunma hattı — uygulama hata yapsa bile sızıntı engellenir |
| 2 | **Repository katmanında zorunlu tenant filtresi** | Normal yol; tenant'sız sorgu derlenemez/çalışamaz |
| 3 | **Endpoint dependency'si** (`require_care_access(subject_id, scope)`) | Rıza ve kapsam kontrolü |

Yalnızca 2. veya 3. katmana güvenmek yetersizdir; T1 riskinin şiddeti üç katmanı gerektirir.

### 3.4 Rol matrisi (hedef)

| Rol | Kendi verisi | Hasta profili | Tahlil | Klinik karar | Telemetri | Kullanıcı yönetimi |
|---|:--:|:--:|:--:|:--:|:--:|:--:|
| `patient` | RW | — | — | kendi | — | — |
| `dietitian` | RW | R (rızalı) | R (rızalı) | R (rızalı) | — | — |
| `org_owner` | RW | — | — | — | kurum özeti | kurum içi |
| `auditor` | — | — | — | R (kurum içi) | — | — |
| `platform_admin` | — | — | — | — | R | tüm |

**Kural:** Rol **daima** DB'den okunur; JWT `role` claim'i yetki kaynağı değildir (en fazla ipucu). Erişim her istekte `care_relationships` + `consents` üzerinden doğrulanır.

---

## 4. Bağımlılıklar

**Zorunlu ön koşullar**

| # | Ön koşul | Kaynak |
|:--:|---|---|
| Ö1 | PostgreSQL geçişi tamamlanmış | postgres_migration_plan |
| Ö2 | FK'lar uygulanıyor, yetim satır 0 | " |
| Ö3 | Repository soyutlaması (F1) tamam | production_architecture_plan §4 |
| Ö4 | `profil_data` normalizasyonu tamam | §3.2 |
| Ö5 | Rıza metni ve saklama politikası hukuken onaylı | hukuk |
| Ö6 | Diyetisyen mesleki doğrulama süreci tanımlı | operasyon |

**Hukuki bağımlılıklar (kod yazımından önce)**
- KVKK açık rıza metni: kapsam, süre, geri çekme yöntemi.
- Veri sorumlusu / veri işleyen ayrımı — B2B'de kurum ile CureMenu arasındaki rol netleşmeli.
- Kurumlar arası veri paylaşım sözleşmesi şablonu.
- Aydınlatma metninin diyetisyen erişimini kapsayacak şekilde güncellenmesi.

**Ürün bağımlılıkları**
- Diyetisyen arayüzü (hasta listesi, hasta detayı, plan atama) — mevcut frontend'de yok.
- Rıza verme/geri çekme akışının hasta arayüzünde tasarlanması.
- Faturalama / abonelik modeli (kapsam dışı ama kurum modeline bağlanır).

---

## 5. Tahmini Efor

| Adım | İçerik | Efor (AG) |
|:--:|---|:--:|
| G2.0 | Rıza/rol/veri sahipliği tasarımı + hukuk gözden geçirmesi | 3-4 |
| G2.1 | `profil_data` normalizasyonu (şema + çift-yazma + geri doldurma + doğrulama) | 5-7 |
| G2.2 | Kimlik ayrışması: hesap türü, profesyonel kayıt, mesleki doğrulama | 3-4 |
| G2.3 | `organizations` / `memberships` / rol modeli | 3-4 |
| G2.4 | `consents` + `care_relationships` + rıza akışları (verme, geri çekme, süre) | 4-5 |
| G2.5 | Yetkilendirme katmanı: dependency + repository zorunlu filtre | 3-4 |
| G2.6 | PostgreSQL RLS politikaları ve oturum bağlamı | 2-3 |
| G2.7 | `access_logs` denetim izi (append-only) + raporlama | 2-3 |
| G2.8 | Diyetisyen arayüzü (asgari: hasta listesi + hasta detayı, salt-okunur) | 5-7 |
| G2.9 | Admin token'ının kişi bazlı yönetici hesabına dönüştürülmesi | 2 |
| G2.10 | İzolasyon test paketi (çapraz-kiracı negatif testleri) | 3-4 |
| **Toplam** | | **35-47 AG** |

> Bu, çatı plandaki F4 kaleminden (15-20 AG) belirgin biçimde büyüktür. Fark, F4'ün yalnızca **çekirdek tenant modelini** kapsaması, buradaki tablonun ise normalizasyon (G2.1), diyetisyen arayüzü (G2.8) ve denetim izini (G2.7) de içermesidir. Kapsam kararı ürün tarafında verilmelidir: **çekirdek izolasyon (G2.0-G2.7, 25-34 AG) ile arayüz (G2.8, 5-7 AG) ayrı sürümler olabilir.**

---

## 6. Başarı Kriteri

| # | Kriter | Doğrulama |
|---|---|---|
| M1 | **Çapraz-kiracı erişim imkânsız** | Negatif test paketi: A kurumundaki diyetisyen, B kurumundaki hastanın her endpoint'inde 403/404 alır |
| M2 | **RLS son savunma olarak çalışır** | Tenant filtresi kasten kaldırılmış sorgu bile boş döner |
| M3 | **Rızasız erişim yok** | Rıza yokken/geri çekilmişken erişim reddedilir; test edilir |
| M4 | **Her erişim kaydedilir** | `access_logs`'ta actor + subject + scope + sonuç; kayıt yazılamazsa erişim reddedilir (fail-closed) |
| M5 | **Rol DB'den okunur** | JWT `role` claim'i değiştirilse dahi yetki değişmez (test) |
| M6 | **Eşzamanlı yazma kayıpsız** | Hasta ve diyetisyen paralel yazar; iki değişiklik de kalır |
| M7 | **Sağlık verisi sorgulanabilir** | "Bu diyetisyenin Warfarin kullanan hastaları" index üzerinden çalışır |
| M8 | **Rıza geri çekilebilir ve etkisi anında** | Geri çekme sonrası ilk istekte erişim düşer |
| M9 | **Gizlilik matrisi kod ile hizalı** | `database_audit.md` §3'teki her rol koda karşılık gelir |
| M10 | **Admin kişiselleştirilmiş** | Paylaşımlı statik token kaldırılmış; her yönetici işlemi kime ait belli |

---

## 7. Geri Dönüş Planı

Bu geçiş, PostgreSQL geçişinden **farklı olarak geri alınabilir tasarlanmalıdır**, çünkü tek bir cutover anı yoktur.

### 7.1 Özellik bayrağı ilkesi
Tüm tenant/diyetisyen yolu `CUREMENU_B2B_ENABLED` benzeri bir bayrak arkasında açılır. Bayrak kapalıyken:
- Yeni tablolar mevcut ama boş/etkisiz.
- Tüm istekler bugünkü B2C yolundan geçer.
- Geri dönüş = bayrağı kapat. **Veri kaybı yok, deploy gerekmez.**

### 7.2 Normalizasyonda çift-yazma (G2.1)
Üç aşamalı, her aşama geri alınabilir:

| Aşama | Durum | Gerçek kaynak | Geri dönüş |
|:--:|---|---|---|
| N1 | Satırlar yazılır, blob da yazılır | **blob** | Satır yazımını durdur — etkisiz |
| N2 | Her ikisi yazılır, okuma satırlardan | **satırlar** | Okumayı blob'a çevir — bayrakla, anında |
| N3 | Blob kaldırılır | satırlar | **Geri dönüş yok** |

N2'de en az bir tam retention döngüsü ve fark raporunun **sıfır fark** vermesi beklenmeden N3'e geçilmez.

### 7.3 Geri alınamaz noktalar
- N3 (blob kaldırma).
- Gerçek diyetisyen hesaplarının canlıda hasta verisine erişmiş olması — erişim geri alınamaz, yalnızca kaydedilebilir. Bu nedenle M4 (erişim izi) **ilk sürümde** olmalıdır, sonradan değil.

---

## 8. İlk Uygulanacak Görevler

**Aşama 0 — Karar (kod yok, PostgreSQL geçişine paralel yürütülebilir)**

| # | Görev | Çıktı |
|:--:|---|---|
| 1 | **Veri sahipliği kararı**: sağlık verisi subject'e mi kuruma mı ait? Kurum ayrılınca ne olur? | Yazılı ilke |
| 2 | **Rol matrisi onayı** — §3.4 tablosunun ürün + hukuk tarafından kabulü | Onaylı matris |
| 3 | **Rıza kapsam modeli**: hangi kapsamlar (profil/tahlil/plan/geçmiş), süre, geri çekme etkisi | Rıza şeması taslağı |
| 4 | **Mesleki doğrulama süreci**: diyetisyen belgesi nasıl doğrulanacak, kim onaylayacak | Operasyon prosedürü |
| 5 | **`database_audit.md` §3 hizalama**: uygulanmamış roller "planlanan" olarak işaretlenir | Güncel matris |
| 6 | **Denetim izi gereksinimi**: hangi olaylar, ne kadar saklanır, kim görür | `access_logs` şeması taslağı |

**Aşama 1 — Ön koşullar (PostgreSQL geçişi tamamlandıktan sonra, ayrı onayla)**

| # | Görev |
|:--:|---|
| 7 | `profil_data` normalizasyon şeması yazılır (N1 aşaması, çift-yazma) |
| 8 | Fark raporu aracı: blob ↔ satır tutarlılığı sürekli ölçülür |
| 9 | Hesap türü ayrışması (`patient` / `professional`) |
| 10 | `organizations` + `memberships` + rol modeli |
| 11 | `consents` + `care_relationships` |
| 12 | Yetkilendirme dependency'si + repository zorunlu tenant filtresi |
| 13 | RLS politikaları |
| 14 | `access_logs` (fail-closed) |
| 15 | Çapraz-kiracı negatif test paketi |

> **Bu doküman uygulama içermez.** Aşama 1'deki hiçbir görev, PostgreSQL geçişi kabul edilmeden ve Aşama 0 kararları yazıya dökülmeden başlatılmamalıdır. Özellikle: **canlı ortamda gerçek bir diyetisyene gerçek bir hastanın verisi, erişim denetim izi (M4) çalışmadan açılmamalıdır.**
