# CureMenu — Production Cutover Runbook

**Durum:** Taslak · Uygulanmadı · Kod / migration / veri taşıma içermez
**Kapsam:** SQLite → PostgreSQL geçişinin (Geçiş 1) canlı ortamda yürütülmesi için adım adım prosedür.
**Kapsam dışı:** Tenant/B2B geçişi (Geçiş 2) tek bir cutover anı içermez; bayrak tabanlı aşamalı açılışla ilerler → [multi_tenant_dietitian_plan.md](multi_tenant_dietitian_plan.md) §7.

> Bu runbook **taslaktır**. Gerçek cutover'dan önce staging'de **en az bir kez** uçtan uca prova edilmeli ve prova sırasında ölçülen gerçek süreler bu belgeye yazılmalıdır. Prova edilmemiş bir runbook, runbook değildir.

---

## 1. Mevcut Durum

### 1.1 Bugünkü deploy mekaniği

| Bileşen | Durum | Kanıt |
|---|---|---|
| Başlatma | `python -m scripts.start_railway` → `os.execv` uvicorn `--workers 1` | `railway.json`, `scripts/start_railway.py:116-129` |
| Migration | **Konteyner açılışında** `scripts.bootstrap_staging` alt süreç olarak, `check=True` | `scripts/start_railway.py` |
| Sağlık kontrolü | `healthcheckPath: "/live"` — **her zaman 200 döner**, bağımlılığa bakmaz | `railway.json`, `api.py` |
| Gerçek hazırlık ucu | `/ready` → `collect_readiness()` (DB, registry, Chroma) — **deploy tarafından kullanılmıyor** | `src/readiness.py` |
| Yeniden başlatma | ON_FAILURE × 3 | `railway.json` |
| Sağlık zaman aşımı | 900 sn | `railway.json` |

**İki yapısal sorun:**
1. Migration'ın konteyner açılışında çalışması, **tek düğüm varsayımıdır**. Birden fazla instance aynı anda açılırsa migration yarışı oluşur.
2. Deploy `/live`'a baktığı için, veritabanı bozuk bir sürüm bile **yeşil görünür** ve yayına alınır.

### 1.2 Yedekleme durumu

`docs/BACKUP_RESTORE_RUNBOOK.md` eksiksiz bir prosedür tanımlar:
- yazmaları durdur → SQLite backup API ile tutarlı kopya
- SHA-256 + `PRAGMA integrity_check`
- `scripts/verify_sqlite_backup.py --source --backup` ile doğrulama
- Chroma'nın çevrimdışı anlık görüntüsü, DB ile aynı sürüm etiketiyle eşlenir
- şifreli, host dışı depolama
- geri yükleme provası

Ancak belge kendi sınırını açıkça belirtir: prosedür tanımlıdır, **otomasyon barındırma seçimine bağlı olarak beklemededir** — yani bugün çalışan bir yedekleme garantisi yoktur.

### 1.3 Bilinen yapılandırma tuzağı

`render.yaml`: `JWT_SECRET_KEY: generateValue: true`.

Bu secret aynı zamanda **hafıza ad alanı HMAC anahtarıdır** (`src/memory.py`). Yeniden üretilmesi:
- tüm oturumları geçersiz kılar,
- **tüm kullanıcı hafızası ad alanlarını erişilemez hale getirir.**

`scripts/start_railway.py:88-94` bunu açıkça yasaklar. Cutover öncesinde bu çelişki giderilmelidir; aksi halde bir platform değişikliği sessiz veri kaybı üretir.

---

## 2. Risk

| # | Risk | Şiddet | Önlem |
|---|---|:--:|---|
| RB1 | **Doğrulanmamış yedekle cutover** | KRİTİK | Yedek + `verify_sqlite_backup.py` **zorunlu geçit**; doğrulama başarısızsa cutover başlamaz |
| RB2 | **FK ihlali taşımayı yarıda keser** — kısmi veri | KRİTİK | Ön koşul kontrolü (`foreign_key_check` = 0) cutover'dan **önce**; taşıma tek transaction veya tablo bazlı doğrulama |
| RB3 | **Zaman damgası kayması** sessizce girer | KRİTİK | Taşıma sonrası min/max/örneklem karşılaştırma raporu; tolerans 0 |
| RB4 | **Geri dönüş penceresinde yazılan veri kaybı** | YÜKSEK | Pencere süresi ve karar sahibi önceden yazılı; SQLite salt-okunur korunur |
| RB5 | **Deploy `/live`'a baktığı için bozuk sürüm yayına çıkar** | YÜKSEK | Cutover öncesi `healthcheckPath` → `/ready` |
| RB6 | **Migration yarışı** (çoklu instance açılışı) | YÜKSEK | Cutover sırasında instance sayısı 1'de tutulur; migration deploy adımına ayrılır |
| RB7 | **Chroma ile DB'nin sürüm eşleşmemesi** | ORTA | İkisi aynı sürüm etiketiyle anlık görüntülenir ve birlikte geri yüklenir |
| RB8 | **JWT secret'ının değişmesi** hafızayı yok eder | YÜKSEK | Cutover öncesi secret'ın sabit olduğu doğrulanır |
| RB9 | **Kesinti süresinin aşılması** | ORTA | Prova ile ölçülmüş süre + %100 tampon; abort eşiği önceden belirlenir |
| RB10 | **İletişim boşluğu** — kim karar verecek belirsiz | ORTA | Roller cutover öncesi atanır |

---

## 3. Hedef Durum

**Cutover'ın karşılaması gereken özellikler:**

1. **Geri alınabilir** — en azından Aşama B'ye kadar sıfır kayıpla.
2. **Doğrulanabilir** — her adımın makine tarafından kontrol edilen bir çıkış koşulu vardır.
3. **Sınırlı** — önceden ilan edilmiş, ölçülmüş bir bakım penceresi içinde tamamlanır.
4. **Provalı** — staging'de en az bir kez baştan sona yürütülmüştür.
5. **Kayıtlı** — her adımın zamanı, sonucu ve kararı yazılır.

### 3.1 Roller

| Rol | Sorumluluk |
|---|---|
| **Cutover lideri** | Adımları yürütür, kararı verir, abort çağrısını yapar |
| **Doğrulayıcı** | Bağımsız olarak doğrulama sorgularını çalıştırır ve onaylar |
| **İletişim** | Kullanıcı bilgilendirmesi, bakım duyurusu, durum güncellemeleri |

Tek kişilik ekipte bile **doğrulama adımları yürütmeden ayrı** yapılmalıdır (kontrol listesi imzalanarak).

---

## 4. Bağımlılıklar

**Cutover başlayamaz, eğer:**

| # | Ön koşul | Doğrulama |
|:--:|---|---|
| Ö1 | A-01 parite migration'ı uygulanmış | `alembic upgrade head` boş DB'de tam şema kurar |
| Ö2 | `PRAGMA foreign_key_check` = 0 | Canlı DB'de çalıştırılmış çıktı |
| Ö3 | Zaman damgaları UTC'ye sabitlenmiş | Kod sürümü canlıda + doğrulama sorgusu |
| Ö4 | Repository soyutlaması ve PG kod yolu staging'de yeşil | CI kapsamındaki **645 test öğesinin** (`--ignore=tests/e2e`; repo kökü toplamı 675) tamamı PG üzerinde geçer. **Hedeftir, ölçülmüş değildir** — bugüne kadar yalnızca collect-only yapılmıştır |
| Ö5 | Staging'de tam cutover provası yapılmış | Prova raporu + ölçülmüş süreler |
| Ö6 | Yedekleme ve geri yükleme provası yapılmış | RPO/RTO ölçümü |
| Ö7 | `healthcheckPath` = `/ready` | `railway.json` |
| Ö8 | JWT secret sabit ve `generateValue` kaldırılmış | Yapılandırma incelemesi |
| Ö9 | Bakım penceresi ilan edilmiş | Kullanıcı duyurusu |
| Ö10 | Geri dönüş penceresi süresi ve karar sahibi yazılı | Bu runbook'un başında |

**Ö1-Ö10'dan herhangi biri karşılanmıyorsa cutover ertelenir.** Bu bir öneri değil, geçittir.

---

## 5. Cutover Prosedürü

> Süreler **tahminidir**; staging provasından sonra gerçek ölçümlerle değiştirilecektir.

### Aşama A — Hazırlık (T-7 gün → T-1 saat) · **kesinti yok**

| # | Adım | Çıkış koşulu |
|:--:|---|---|
| A1 | Ö1-Ö10 kontrol listesi tek tek işaretlenir | Hepsi ✅ |
| A2 | PostgreSQL örneği oluşturulur, ağ erişimi ve bağlantı limiti doğrulanır | Bağlantı testi başarılı |
| A3 | `alembic upgrade head` **boş PG'de** çalıştırılır | Şema tam, hata yok |
| A4 | Taşıma scripti staging verisiyle son kez çalıştırılır | Doğrulama raporu temiz |
| A5 | Kullanıcı bilgilendirmesi yapılır | Duyuru gönderilmiş |
| A6 | Geri dönüş planı gözden geçirilir; karar sahibi teyit edilir | Yazılı teyit |
| A7 | Önceki sürüm etiketlenir ve deploy edilebilirliği doğrulanır | Tag mevcut |

### Aşama B — Bakım penceresi (T+0 → T+~45 dk) · **kesinti var**

| # | Adım | Tahmini süre | Çıkış koşulu | Başarısızsa |
|:--:|---|:--:|---|---|
| B1 | Bakım modu / yazma durdurma | 2 dk | Yazma trafiği 0 | — |
| B2 | **SQLite yedeği alınır** (backup API) | 2 dk | Dosya oluştu | ABORT |
| B3 | **Yedek doğrulanır** (SHA-256 + `integrity_check` + `verify_sqlite_backup.py`) | 3 dk | Doğrulama ✅ | **ABORT — geri dönüş: bakım modundan çık** |
| B4 | Chroma anlık görüntüsü alınır, aynı sürüm etiketiyle eşlenir | 5 dk | Snapshot ✅ | ABORT |
| B5 | `PRAGMA foreign_key_check` son kez çalıştırılır | 1 dk | Sonuç = 0 satır | **ABORT** |
| B6 | Veri taşıma scripti çalıştırılır | 10-20 dk | Hatasız tamamlandı | ABORT + PG'yi boşalt |
| B7 | **Doğrulama:** tablo bazlı `COUNT(*)` karşılaştırması | 3 dk | Tüm sayılar eşit | **ABORT** |
| B8 | **Doğrulama:** kritik alan checksum + örneklem karşılaştırması | 5 dk | Fark yok | **ABORT** |
| B9 | **Doğrulama:** zaman damgası min/max/örneklem | 3 dk | Kayma 0 | **ABORT** |
| B10 | Uygulama yeni sürüme (PG kod yolu) deploy edilir | 5 dk | Deploy tamam | ABORT + eski tag'e dön |
| B11 | `/ready` kontrol edilir | 1 dk | 200 | ABORT |
| B12 | **Duman testi**: kayıt, giriş, profil okuma/yazma, sohbet, medya | 5 dk | Hepsi ✅ | **ABORT** |
| B13 | Bakım modundan çıkılır | 1 dk | Trafik açık | — |

**ABORT prosedürü (B1-B9 arasında):** PG'ye yazılan veri atılır, uygulama önceki sürümde bırakılır, bakım modundan çıkılır. **Kayıp: 0.**
**ABORT prosedürü (B10-B12'de):** Önceki kod sürümüne dönülür (SQLite hâlâ gerçek kaynak, B1'den beri yazma yok). **Kayıp: 0.**

> **Kritik nokta:** B13'e kadar SQLite gerçek kaynaktır ve hiçbir yazma almamıştır. Bu, cutover'ın **sıfır kayıplı geri dönüş sınırıdır.**

### Aşama C — Gözetim ve geri dönüş penceresi (T+45 dk → T+24 saat)

| # | Adım |
|:--:|---|
| C1 | SQLite dosyası **salt-okunur** olarak korunur; silinmez, taşınmaz |
| C2 | Hata oranı, p95 gecikme, DB bağlantı sayısı, kuyruk derinliği izlenir |
| C3 | İlk saat 15 dakikada bir, sonrasında saatlik kontrol |
| C4 | Kullanıcı geri bildirimi kanalı izlenir |
| C5 | **T+24 saatte açık "kalıcı" kararı verilir ve kaydedilir** |

**Bu penceredeki geri dönüş veri kaybı taşır**: PG'de yazılan satırlar elle geri taşınmalı veya yazılı onayla feda edilmelidir. Karar sahibi bu kararı vermek üzere önceden atanmıştır (Ö10).

### Aşama D — Kapanış (T+24 saat sonrası)

| # | Adım |
|:--:|---|
| D1 | "Kalıcı" kararı sonrası SQLite dosyası arşive alınır (silinmez, şifreli saklamaya taşınır) |
| D2 | Runbook gerçek sürelerle güncellenir |
| D3 | Öğrenilen dersler kaydedilir |
| D4 | Yedekleme otomasyonu PG üzerinde doğrulanır (ilk geri yükleme provası planlanır) |

---

## 6. Tahmini Efor

| Kalem | Efor |
|---|---|
| Runbook'un provaya hazır hale getirilmesi (script'ler, doğrulama sorguları, kontrol listeleri) | 2-3 AG |
| **Staging'de tam prova** (en az 1, tercihen 2 kez) | 1-2 AG |
| Gerçek cutover yürütmesi | **~45 dk kesinti** + 24 saat gözetim |
| Cutover sonrası kapanış ve dokümantasyon | 0,5 AG |
| **Toplam hazırlık** | **3,5-5,5 AG** |

> **Kapsam:** Bu 3,5-5,5 AG, çatı planın (`production_architecture_plan` §6) **59-83 AG toplamına dahil değildir** — ayrı bir kalemdir. Çatı planın F2 kalemi (10-14 AG) PostgreSQL geçişinin kod ve şema çalışmasını kapsar; kesinti gününün operasyonel hazırlığı buraya aittir. Kapsam dahil gerçekçi toplam **62,5-88,5 AG**'dir; bkz. çatı plan §6.1.

**Kesinti bütçesi:** hedef ≤ 45 dk, abort eşiği 90 dk. 90 dakikayı aşan bir cutover, tamamlanmamış olsa bile durdurulur ve geri alınır.

---

## 7. Başarı Kriteri

| # | Kriter |
|---|---|
| R1 | Kesinti ilan edilen pencere içinde kalmış |
| R2 | Tüm tablo satır sayıları birebir eşleşmiş |
| R3 | Zaman damgalarında kayma 0 |
| R4 | Duman testinin tamamı geçmiş |
| R5 | `/ready` 200; tüm bağımlılıklar sağlıklı |
| R6 | T+24 saatte hata oranı cutover öncesi seviyede veya altında |
| R7 | p95 gecikme regresyonu yok |
| R8 | Veri kaybı **0** |
| R9 | Yedek her adımda mevcut ve doğrulanmış |
| R10 | Runbook gerçek sürelerle güncellenmiş |

---

## 8. Geri Dönüş Planı

Özet tablo — detaylar §5'te adım adım verilmiştir:

| Nerede | Geri dönüş | Veri kaybı | Süre |
|---|---|:--:|---|
| Aşama A (cutover öncesi) | Cutover'ı erteleme | **0** | anında |
| B1-B9 (taşıma ve doğrulama) | PG'yi boşalt, bakım modundan çık | **0** | ~5 dk |
| B10-B12 (deploy ve duman testi) | Önceki kod sürümüne dön | **0** | ~10 dk |
| Aşama C (0-24 saat) | Önceki sürüm + SQLite; PG'deki yeni yazmalar elle taşınır veya feda edilir | **Risk var** | ~30 dk + elle taşıma |
| Aşama D (24 saat sonrası) | **Geri dönüş yok** — ileriye doğru düzeltme | — | — |

**Geri dönüşü mümkün kılan üç koşul — hepsi sağlanmalıdır:**
1. Doğrulanmış SQLite yedeği erişilebilir.
2. Önceki kod sürümü etiketli ve deploy edilebilir.
3. Karar sahibi ulaşılabilir ve karar verme yetkisi net.

---

## 9. İlk Uygulanacak Görevler

| # | Görev | Çıktı |
|:--:|---|---|
| 1 | **Bakım penceresi kararı** — hangi gün/saat, kabul edilebilir kesinti, abort eşiği | Takvim + eşik |
| 2 | **Rol ataması** — cutover lideri, doğrulayıcı, iletişim; tek kişilik ekipte kontrol listesi imza yöntemi | Rol tablosu |
| 3 | **Geri dönüş penceresi kararı** (öneri: 24 saat) ve karar sahibi | Yazılı karar |
| 4 | **Doğrulama sorguları setinin yazılması** (satır sayısı, checksum, zaman damgası, örneklem) | Sorgu dosyası |
| 5 | **Duman testi kontrol listesi** — B12 için tam adım listesi | Kontrol listesi |
| 6 | **`healthcheckPath` → `/ready` değişikliği** | Ö7 karşılanır |
| 7 | **`render.yaml` JWT `generateValue` düzeltmesi** | Ö8 karşılanır |
| 8 | **Yedekleme otomasyonu kararı** — sağlayıcı yedeği mi, script mi, hangi sıklıkta, nereye | Ö6'nın ön koşulu |
| 9 | **Staging'de ilk tam prova** | Ölçülmüş süreler + güncellenmiş runbook |

> **Bu doküman uygulama içermez.** Hiçbir cutover, staging'de en az bir kez prova edilmeden ve Ö1-Ö10 kontrol listesi tamamlanmadan başlatılmamalıdır. 6 ve 7 numaralı görevler yapılandırma değişikliğidir ve ayrı onaya tabidir.
