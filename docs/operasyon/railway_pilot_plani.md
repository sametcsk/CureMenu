# Railway diyetisyen pilotu: kurulum planı (Görev 79, Adım A)

Durum: yalnız inceleme ve plan (19 Kas 2026, `main` 4c8c439). Kod değişmedi, Railway'e hiçbir şey gönderilmedi.
Kapsam: Aralık'ta 2-3 diyetisyen, kurgu hasta profilleri, internete açık sunucu.
Kaynaklar: `src/config.py`, `src/llm.py`, `scripts/start_railway.py`, `scripts/bootstrap_staging.py`, `railway.json`, `render.yaml`, `docs/operasyon/sunucu_tarif_goc_kurulumu.md`, `docs/RAM_AND_SAFETY_AUDIT.md`. Koşulmadı, ölçülmedi; "doğrulanmadı" yazan yerler gerçekten doğrulanmadı.

## Önce bilinmesi gerekenler (özet)

1. **Mevcut modların hiçbiri pilot için uymuyor.** Gerçek kullanıcı modlarında (`staging`/`production`/`beta`) EVREN kod seviyesinde yasak; `development`'ta EVREN açık ama güvenlik doğrulaması kapalı. Öneri: yeni `pilot` modu (madde 1).
2. **Sunucuda tarif yok ve getirecek bir yol yok.** 146 tarif yalnız yerel `healmenu.db`'de (gitignore'da). Alembic şemayı kurar, tarif yüklemez; tarif içe aktaran betik repoda yok. Bu, kurulumun açık engelidir (madde 3).
3. **Tariflerin hepsi TikTok'tan (`@dyt.eminolcekci`).** Sunucuya götürmek bir telif/izin sorusudur; kurucu kararı gerekir (madde 4).
4. **Yerel `healmenu.db` ve `chroma_db` sunucuya KOPYALANMAZ.** Yerel DB'de 45 gerçek beta profili var; `chroma_db/kullanici_hafizasi`'nda 45 kullanıcı hafızası kaydı var. Pilot "gerçek veri girilmez" sözüyle açılıyor; bu iki dizin o sözü bozar.
5. **Açık sorun:** `BETA_DAVETLI_EPOSTALAR` boşsa kayıt herkese açıktır (`src/routers/auth.py:134-136`). Pilotta bu fail-open'dır; modda startup reddi olmalı.

## 1. Mod: APP_ENV

### Bugünkü durum (koddan)

| `APP_ENV` | `is_production` (`config.py:224`) | `is_real_user_environment` (`config.py:228`) |
|---|---|---|
| `development` (varsayılan), başka her değer | hayır | hayır |
| `prod`, `production`, `staging` | **evet** | evet |
| `beta`, `closed-beta`, `closed_beta` | **hayır** | evet |

| Davranış | development | staging / production | beta* |
|---|---|---|---|
| `validate_startup_security` JWT/CORS/hosts/cookie/DEBUG/DB yolu kontrolleri (`config.py:285-309`) | atlanır | **zorunlu** | atlanır |
| `/docs`, `/redoc`, `/openapi.json` (`api.py:76-78`) | açık | kapalı | **açık** |
| HSTS başlığı (`api.py:122`) | yok | var | yok |
| JWT sırrı yoksa | geliştirme sırrı | başlatma hatası | geliştirme sırrı |
| CORS `*` | izinli | reddedilir | izinli |
| Hukuki 8 alan yer tutucuysa (`config.py:314-321`) | açılır | **açılmaz** | **açılmaz** |
| EVREN | `auto` + anahtar varsa açık | **yasak** (`config.py:315,331`, `llm.py:169,293`) | **yasak** |
| `/ready` göç denetimi (`readiness.py:60`) | hayır | evet | hayır |
| Rıza yokken hesapsız LLM çağrısı (`consent.py:81`) | geçer | `RizaGerekli` | `RizaGerekli` |
| Rate limit (slowapi, `src/rate_limit.py`) | aynı | aynı | aynı |
| Kayıt açıklığı | `BETA_DAVETLI_EPOSTALAR` boşsa açık | aynı | aynı |
| `DEBUG` | serbest | `false` zorunlu | serbest |

\* Not: `beta` modları gerçek kullanıcı kapılarını alıyor ama güvenlik doğrulamasını ALMIYOR (docs açık, CORS `*` geçer). Bu tutarsızlık pilot için `beta` seçmemenin ayrı bir gerekçesi. Bu görevde düzeltilmedi.
Rate limit sayaçları bellekte (tek süreç); `RATE_LIMIT_STORAGE_URI` yalnız çok örnekte zorunlu. Tek worker için sorun değil.

### Öneri: yeni `pilot` modu (mevcut mod değil)

Neden mevcut mod olmaz:
- `staging` EVREN'i yasaklıyor; 1 Aralık'tan önce EVREN ile koşmak istiyorsan açılmaz.
- `development` güvenlik doğrulamasını kapatıyor; internete açık sunucu için kabul edilemez.

Tasarım (**kod değil, öneri; `mentor-architect` diyagramı ve kurucu onayı sonrası yazılır**):
- `pilot`, `_REAL_USER_ENVIRONMENTS` ve `is_production` kümelerine girer → production ile **aynı** doğrulama, docs kapalı, HSTS, hukuki alan kapısı, rıza kapısı.
- EVREN yasağı yalnız `pilot`'ta kalkar: `config.py:315`, `config.py:331`, `llm.py:169`, `llm.py:293` dört yerdeki "gerçek kullanıcı ortamı" koşulu "gerçek kullanıcı ortamı **ve** `pilot` değil" olur (tek yardımcı özellik, ör. `evren_yasak`). Başka hiçbir kapı gevşemez.
- Yeni startup reddi (yalnız `pilot`): `BETA_DAVETLI_EPOSTALAR` boşsa açılmaz (fail-closed kayıt).
- Yeni sabit uyarı: dashboard ve kayıt ekranında "Bu bir test ortamıdır; gerçek hasta bilgisi girmeyin." Mevcut bir şerit var (`frontend/dashboard.html:149`, "Erken sürüm…"). `frontend/` dondurulmuş: bu **kurucu onaylı yeni istisna** ister (önceki istisnalar gibi, yalnız bu metin).
- `QUOTA_BYPASS` pilotta kapalı kalır; `GUNLUK_LLM_TAVAN_USD` açık (madde 5).
- Testler: `tests/` altında "pilot: EVREN izinli, diğer her kapı production ile aynı" + "pilot: davet listesi boşsa açılmaz". `tests/safety_gate` etkilenmez; `clinical-safety-review` yine de uygulanır (gizlilik/rıza yüzeyine dokunuyor).

Risk (bilerek not): pilot EVREN ile koşarken hukuki alan `AI_TRANSFER_*` Gemini'yi anlatıyorsa metin gerçeği tam yansıtmaz. EVREN yalnız metin modellerinde devrede; **görüntü çağrıları** (`scanner.py:311,342`, `GEMINI_VISION_MODEL`) model adı `gemini-` ile başladığı için EVREN modunda da Google'a gider. Yani pilotta `GOOGLE_API_KEY` her durumda gerçek ve ücretli olmalı. Kurgu görsel dışında tahlil/menü fotoğrafı yüklenmemeli (pilot talimatına yaz).

### EVREN sonrası Gemini'ye geçiş: tek ayar

Doğrulandı (`config.py:107,328-335`): `LLM_PROVIDER=gemini` (ya da `EVREN_API_KEY` değişkenini silmek; `auto`'da anahtar yoksa EVREN kapanır) `evren_aktif`'i `False` yapar; tüm model adları (`text_model_name`, `fast_model_name`, `model_fallback_list`) Gemini zincirine döner. Kod değişikliği yok, yalnız değişken + yeniden dağıtım. Dikkat: `GOOGLE_API_KEY` zaten zorunlu (`config.py:263`). Geçişten sonra `GUNLUK_LLM_TAVAN_USD` gerçek harcamayı sınırlar; geçiş öncesi tavanı bilinçli belirle.
EVREN'in 1 Aralık 2026 sonrası durumu belirsiz: `LLM_PROVIDER=gemini`'yi **varsayılan başlangıç** yapıp EVREN'i yalnız çalıştığı sürece açmak daha güvenli (EVREN düşerse sunucu kırılmaz, ama istek hatası alırsın).

## 2. Kalıcı veri

- **Volume:** tek volume, tek servis. `start_railway.py:54-67`, Railway'in verdiği `RAILWAY_VOLUME_MOUNT_PATH`'i okur; DB `<mount>/healmenu.db`, Chroma `<mount>/chroma_db`, embedding önbelleği `<mount>/model_cache/...`, resmî PDF'ler `<mount>/official_evidence`. Volume yoksa servis **açılmaz** (RuntimeError). Çelişki: `docs/RAILWAY_DEPLOYMENT_CHECKLIST.md` `/data` yazıyor; betik mount yolunu otomatik alıyor, `/data` seçmek yeterli.
- **Boyut:** 1 GB (Render'daki) sıkışık. Hesap: embedding modeli ~0,5 GB (tahmin, ölçülmedi), PDF'ler 55 MB, resmî Chroma birkaç MB, DB ~10 MB, yedekler 7×DB. **Öneri 3 GB+** (Railway Hobby volume tavanı doğrulanmadı; üçüncü taraf kaynaklar plana göre değişiyor, panelde kontrol et).
- **Tek worker:** `start_railway.py` `--workers 1` zorluyor; `CUREMENU_INSTANCE_COUNT=1` (varsayılan). Railway panelinde replika sayısı 1 kalmalı. SQLite çok örnekte desteklenmiyor (`config.py:305-309`). Yeniden dağıtımda eski/yeni sürümün kısa süre üst üste binmesi SQLite için risk; Railway'in "deployment overlap" ayarını (değişken adı doğrulanmadı) sıfırla ya da dağıtımı sessiz saatte yap.
- **Yedek:** `CUREMENU_DB_BACKUP_SCHEDULER=true` günlük kopya alır (`src/retention.py:109`, `<db dizini>/backups`, son 7 gün). **Aynı volume'da**, volume kaybında beraber gider. `start_railway.py` bu bayrağı VARSAYILAN yapmıyor; elle değişken olarak girilmeli (Render'da `render.yaml` giriyordu). Pilot verisi kurgu olduğu için kayıp tolerans yüksek; yine de haftada bir elle indirme (`scripts/sqlite_yedek.py`, `docs/BACKUP_RESTORE_RUNBOOK.md`) öner. Railway'in kendi volume yedeği özelliği plana bağlı, doğrulanmadı.
- **Saklama işi:** `CUREMENU_RETENTION_SCHEDULER=true` (varsayılan kapalı; `start_railway.py` açmıyor).

## 3. İlk kurulum sırası

Her dağıtımda `start_railway.py` → `bootstrap_staging.py` çalışır.

**Otomatik (her dağıtımda, elle bir şey yapma):**
- `alembic upgrade head` (şema, 23 revizyon).
- Resmî kanıt Chroma'sı (`clinical_official_evidence_v1`): yalnız koleksiyon BOŞSA kurulur; PDF'leri kayıttaki URL'lerden indirir, sha256 doğrular, hash farkında fail-closed. İlk açılış bu yüzden uzun sürer. Bu koleksiyon yeni kurulduğu için HNSW eşik düzeltmesini (`hnsw:sync_threshold=2`) zaten taşır.
- Hibrit tohum (`bilgi_onbellegi` durum `tohum`): çalışma anında `data/hibrit_tohum.json`'dan okunur (`src/hibrit/tipik_icerik.py:123`); elle adım yok.
- `kullanici_hafizasi` koleksiyonu: ilk kullanımda `src/memory.py` eşikle açar; **yeni volume'da `chroma_hnsw_kalici_yap.py` GEREKMEZ** (o betik yalnız kopyalanmış/eski bir Chroma dizini için).

**Bir kez elle (sunucu kabuğunda; sıra önemli):**

| # | Komut | Not |
|---|---|---|
| 1 | `python scripts/seed_core_foods.py` | USDA 100 g tablosu (7793 satır) `data/core_foods_usda_sr_legacy.csv`'den. Repoda, ağ gerekmez. **Alembic bunu yapmaz.** Tarif adımlarından ÖNCE. |
| 2 | **TARİF YÜKLEME: boşluk** | 146 tarif sunucuya girmiyor. Seçenekler: (a) yerel DB'den yalnız `verified_recipes` tablosunu (kullanıcı verisi içermez) dışa aktarıp sunucuda içe aktaran **yeni bir betik** (yeni dosya, `mentor-architect`/kurucu onayı; telif kararı madde 4'e bağlı); (b) pilotu tarifsiz aç (haftalık plan ve tarif araçları boş kalır; diyetisyenin göreceği ana şey bu, önerilmez). `data/migration_backups/pre0012_verified_recipes.json` (146 kayıt) eski bir anlık görüntü; içe aktarıcısı da yok. |
| 3 | `python scripts/kopya_tarif_pasifle.py --db-path <db>` sonra `--apply` | 5 kopya çifti. Yalnız adım 2 yapıldıysa. |
| 4 | `python scripts/tarif_rol_ve_porsiyon_hazirla.py --db-path <db>` (kuru), sonra `--apply` | Kategori/porsiyon + **makro göçü dahil** (`run_backfill`); `backfill_recipe_macros` ayrıca KOŞULMAZ. |
| 5 | `python scripts/backfill_recipe_minerals.py --db <db> --apply` | K/P/Na. Önce kuru, `--db` zorunlu. |
| — | `sync_clinical_evidence.py --rebuild` | **Gereksiz**: bootstrap yapıyor. Yalnız resmî kanıt kaynağı sonradan değişirse. |
| — | `ingest_rag --rebuild` | **Gereksiz** (üstteki içinde). |
| — | `chroma_hnsw_kalici_yap.py` | **Gereksiz** (yeni volume). |

`<db>` = `$RAILWAY_VOLUME_MOUNT_PATH/healmenu.db`. Adım 4 `--apply` kendi yedeğini alır; 5 için önce elle yedek al. Adım 4-5 sonrası `gevşeme=0` doğrulaması yerelde, aynı tarif seti ile `tests/test_eslestirici_gevseme_yok.py` ve güvenlik kapısıyla zaten yapılmış olmalı (sunucuda koşulmaz).

**Gözlenen ikinci boşluk:** `klinik_kutuphane_v2` (1976 parça, 26 yerel PDF, "klinik arka plan") sunucuda hiç kurulmuyor; bootstrap yalnız resmî koleksiyonu kurar. `klinik_bilgi_getir` bu koleksiyonu boş bulursa yalnız resmî kanıtla çalışır (`memory.py:279-299`, kod hata vermez, ama sonuç yerelden farklı olur). Kaynak PDF'ler repoda yok ve karma (TEMD Diyabet Rehberi, MDPI makaleleri vb.). Bilinçli karar: **pilotta yalnız resmî kanıtla koş** (önerim) ya da koleksiyonu taşı (madde 4 lisans sorusu). Yerelle sunucu cevapları farklı olacağı için pilot testlerinde bunu diyetisyenlere söyleme/kaydetme kararı gerekir.

Eski beta sunucusundaki (Render) 146 tarifin kaynağı hâlâ doğrulanmadı (`sunucu_tarif_goc_kurulumu.md:66`); Railway'de bu soru bir "elle taşı" sorusuna dönüşüyor.

## 4. Repoda olmayan dosyalar ve lisanslar

| Kalem | Repoda mı | Sunucuya nasıl | Lisans durumu |
|---|---|---|---|
| FDA/DailyMed ilaç etiketleri (17) | 10'u git'te, 7'si değil | Bootstrap kayıttaki URL'den indirir, sha256 doğrular; elle taşıma yok | ABD resmî yayını, genel kullanıma açık (kayıtta lisans alanı yok; bu cümle benim bilgim, kayıt doğrulamıyor) |
| KDIGO 2024 KBH, EAACI 2024 | hayır (`data/rag_candidates/` gitignore) | Aynı: URL'den | **Doğrulanamadı.** Kayıtta lisans alanı yok; KDIGO ve EAACI yayıncı telifli, metin parçaları Chroma'ya yazılıyor. |
| TEMD (5 PDF: beslenme-egzersiz, DM, HT, obezite, tiroid) | hayır | Aynı: kayıttaki TEMD URL'si | **Doğrulanamadı** (`sunucu_tarif_goc_kurulumu.md:65`: kurucu kararı, yazılı izin var mı?). Pilot dış kullanıcıya (diyetisyen) açıldığı için "dahili" savunması zayıflar. |
| T.C. Sağlık Bakanlığı KBH protokolü | hayır | URL'den | Doğrulanamadı |
| USDA SR Legacy | **evet** (`data/core_foods_usda_sr_legacy.csv`, 993 KB) | Repo ile gelir, `seed_core_foods.py` | USDA verisi ABD kamu malı (bilgi, repoda onay kaydı aranmadı); CSV zaten repoda. |
| Embedding modeli (`paraphrase-multilingual-MiniLM-L12-v2`) | hayır | İlk açılışta HuggingFace'ten volume'a iner (`start_railway.py` `EMBEDDINGS_LOCAL_ONLY=false` varsayar, `HF_HOME` volume'da) | Bilgime göre Apache-2.0; repoda doğrulanmadı. İndirme için çıkış ağı gerekir. |
| Tarifler (146) | hayır (DB) | Boşluk (madde 3, adım 2) | **Kaynak: TikTok `@dyt.eminolcekci`** (`icerik_kaynagi` alanı). Yayıncı izni/telif **doğrulanamadı**. |
| `klinik_kutuphane_v2` PDF'leri (26) | hayır | Taşıma yolu yok | Karma; doğrulanamadı |
| Hüsna formları (`data/klinik_onay/*.xlsx`) | evet | Repo ile | Uzman onay kaydı (iç) |

**Sonuç:** lisans konusunda bu belge hiçbir şeyi "izinli" ilan etmez. Pilotun açılması için kurucunun kararı gereken iki soru: (1) TEMD/KDIGO/EAACI/SB parçalarının dış kullanıcıya açık sunucuda Chroma'da tutulması; (2) TikTok kaynaklı 146 tarifin diyetisyenlere gösterilmesi.

## 5. Sırlar (yalnız adlar)

Zorunlu (eksikse servis açılmaz):
- `GOOGLE_API_KEY` (EVREN modunda bile: görüntü çağrıları Gemini'ye gider)
- `JWT_SECRET_KEY` (≥ 32 karakter; sabit kalmalı, her açılışta üretilmez)
- `APP_ENV` (öneri: `pilot`, kod onayından sonra; o zamana dek `staging` ve EVREN'siz Gemini)
- Hukuki 8 alan: `LEGAL_CONTROLLER_NAME`, `LEGAL_CONTROLLER_ADDRESS`, `LEGAL_CONTACT_EMAIL`, `DESTEK_ILETISIM`, `HOSTING_PROVIDER`, `HOSTING_COUNTRY`, `AI_TRANSFER_REGION`, `AI_TRANSFER_BASIS` (köşeli parantez içeren ya da boş değer açılışı durdurur). Bu değerleri sen yazmalısın (avukat onayı ayrı iş).
- `BETA_DAVETLI_EPOSTALAR` (kodda zorunlu değil; pilotta fiilen zorunlu, aksi halde kayıt herkese açık)
- Railway volume (`RAILWAY_VOLUME_MOUNT_PATH` Railway verir)

Pilotta ayrıca ayarla:
- `LLM_PROVIDER` (`gemini` ya da `evren`), `EVREN_API_KEY` (yalnız EVREN istiyorsan)
- `GUNLUK_LLM_TAVAN_USD`, `CUREMENU_VARSAYILAN_TIER` (`beta`)
- `CUREMENU_DB_BACKUP_SCHEDULER`, `CUREMENU_RETENTION_SCHEDULER` (ikisi `true`)
- `APP_TZ` (`Europe/Istanbul`), `MALLOC_ARENA_MAX` (RAM belgesi önerisi)
- `ALLOWED_HOSTS`, `CORS_ORIGINS`: `start_railway.py` `RAILWAY_PUBLIC_DOMAIN`'den türetir; özel alan adı kullanırsan ikisini de elle yaz. Genel alan adı panelden üretilmeden ilk açılışta CORS `https://curemenu.invalid` olur (kasıtlı kapalı); alan adı sonra tanımlanınca yeniden dağıt.
- `CUREMENU_COOKIE_SECURE`, `TRUST_PROXY_HEADERS`, `DEBUG`, LangSmith bayrakları: betik güvenli varsayılanı koyar, dokunma. LangSmith anahtarı tanımlanırsa servis açılmaz.
- Açma: `CUREMENU_ANALYTICS_ENABLED` kapalı kalsın (açarsan `CUREMENU_ANALYTICS_HASH_KEY` zorunlu).

`.claude/hooks/secret_env_guard.py` değer yazmayı engeller; sırları yalnız Railway paneline gir, repoya/dosyaya yazma.

## 6. Bellek ve açılış süresi

`docs/RAM_AND_SAFETY_AUDIT.md` (yerel Windows ölçümü, Linux'a birebir değil):
- `import api` sonrası ~390 MB; ilk klinik RAG sorgusu (+MiniLM +torch +Chroma) ~1,0 GB. Zamanla 1,8-2,4 GB görülmüş; 4-4,5 GB sıçramaları KESİNLEŞMEDİ (sızıntı mı, allocator mı bilinmiyor).
- Yerel torch `2.12.1+cpu`; `constraints.txt` yalnız `torch==2.12.1` yazıyor. Linux'ta pip varsayılanı CUDA tekerleği (çok daha büyük imaj) çekebilir; ilk derlemede imaj boyutuna ve süreye bak. Doğrulanmadı.
- **Öneri:** en az 2 GB, rahat 4 GB RAM tavanı. Pilot yükü 2-3 kişi; RAM kullanım başına faturalanır, yüksek tavan tek başına maliyet değildir. Hobby/Pro bellek tavanları ve fiyat doğrulanmadı (arama sonuçları üçüncü taraf, tutarsız); panelde plan sayfasındaki RAM limitine bak. 2 GB altında bir plan yetmez.
- **Açılış süresi (tahmin, ölçülmedi):** ilk açılış model indirme (~0,5 GB) + PDF indirme + 395 parça gömme + alembic: 5-10 dk; sonraki açılışlar 1-2 dk. `railway.json` sağlık denetimi bekleme süresi 900 sn (15 dk), buna yeter. `/live` hemen döner; `/ready` göç ve kanıt denetimini yapar.
- Kısa kesinti: `restartPolicyMaxRetries: 3`; dördüncü hatada servis durur, panelden elle başlat.

## 7. Diyetisyen hesapları ve demo profiller

- **Hesap açma:** `BETA_DAVETLI_EPOSTALAR`'a üç diyetisyenin e-postasını ekle; her biri `/kayit` ekranından kendi şifresiyle kaydolur (e-posta zorunlu). Şifre unutursa: ekranda `DESTEK_ILETISIM` gösterilir; sıfırlama `scripts/admin_sifre_sifirla.py` ile sunucu kabuğundan.
- **"Diyetisyen" rolü gerekmiyor.** B2B uçları (`/api/dietitians/...`) var ama arayüzü yok (Faz 2); doğrulama diploma yükleme + `scripts/dietitian_verify.py` ile sunucu kabuğunda elle. Pilotta diyetisyenler B2C arayüzünü normal kullanıcı olarak kullanır. B2B uçlarını test etmek istenirse ayrı karar.
- **Demo profiller hazır gelmiyor.** Tohumlayıcı yok. Yerel `healmenu.db`'deki 45 profil gerçek beta kullanıcılarına ait, kullanılmaz. Önerilen yol: her diyetisyen kendi hesabında **aile üyesi olarak kurgu hastalar** ekler (arayüzde profil + aile üyesi akışı mevcut), ben de bir "kurgu hasta kartı" belgesi hazırlarım (ör. tip 2 diyabet + metformin; KBH; fıstık alerjisi; statin + greyfurt; levotiroksin; gut). Kod gerektirmez. Seçenek: `scripts/pilot_demo_hazirla.py` ile hesap+rıza+profil tohumlama; rıza kaydını betikle yazmak sağlık/yurt dışı rızası ürün akışını atlar, `clinical-safety-review` ve kurucu onayı gerekir, önermiyorum.
- Hesap açıldıktan sonra her diyetisyen sağlık ve yurt dışı aktarım rızasını arayüzde kendisi verir (model geliştirme kutusu boş kalır; pilot verisi eğitim tablosuna yazılmasın diye talimata ekle).

## 8. Samet'in Railway panelinde elle adımları (sade)

Ön koşul (kod tarafı, benim işim, senin onayınla): yeni `pilot` modu + banner + davet kapısı + tarif içe aktarma yolu. Bunlar bitmeden 1-7'yi YAPMA; yalnız 1-3 hazırlık olarak yapılabilir.

1. Railway'de yeni proje oluştur, GitHub deposunu bağla, `main` dalını seç. Otomatik dağıtımı kapat (Render'daki gibi elle dağıtım).
2. Servise bir **Volume** ekle, mount yolunu not et (öneri 3 GB+). Replika sayısı **1** kalsın.
3. Servis ayarlarında bölgeyi AB'de seç; hukuki `HOSTING_COUNTRY` alanına buna uygun yaz. (Bölge listesi doğrulanmadı.)
4. Variables bölümüne madde 5'teki zorunlu adları gir (`JWT_SECRET_KEY` için 48+ karakter rastgele üret, bir parola yöneticisine kaydet; `GOOGLE_API_KEY` Gemini anahtarın). Değerleri bana yazma.
5. `GUNLUK_LLM_TAVAN_USD` küçük başla; Railway'de kullanım limitini ("hard limit") de ayarla.
6. Plan sayfasında RAM tavanını 4 GB'a çek (ya da yeter plana geç). Sunucu domain'i üret (Settings → Networking); domain oluşunca `ALLOWED_HOSTS`/`CORS_ORIGINS` otomatik ya da elle gir ve yeniden dağıt.
7. **Dağıt** (Deploy). Günlükte sırayla "alembic", resmî kanıt kurulumu, "Uvicorn running" satırlarını bekle (ilk seferde ~10 dk). `/live` ve `/ready` adreslerini tarayıcıda aç: ikisi de "ok" demeli.
8. Railway CLI ile (`railway login`, `railway link`, `railway ssh`) sunucu kabuğuna gir ve madde 3'teki "bir kez elle" komutlarını sırayla koş (önce `seed_core_foods.py`; tarif adımları ancak tarif yükleme yolu hazırsa). Bu adımları birlikte, ben komutları yazarak yaparız; CLI yolunun güncel olduğunu kurulum günü doğrula.
9. Diyetisyenlerin e-postalarını `BETA_DAVETLI_EPOSTALAR`'a ekle, yeniden dağıt, kendi e-postanla bir deneme hesabı aç, kurgu bir profille plan oluştur.
10. Diyetisyenlere: hesap linki, "gerçek hasta bilgisi girmeyin", "tahlil/menü fotoğrafı yüklemeyin", geri bildirim kanalı.
11. Her hafta: yedeği indir (madde 2), günlüğü gözden geçir, harcamaya bak.

## Karar bekleyenler (kurucuya)

1. `pilot` modu tasarımı + frontend banner istisnası onayı (madde 1).
2. TEMD/KDIGO/EAACI/SB metinlerinin pilot sunucusunda tutulması, TikTok tarifleri (madde 4).
3. Tarif yükleme yolu: yeni içe aktarma betiği mi, tarifsiz mi (madde 3).
4. `klinik_kutuphane_v2` pilotta olmayacak (yalnız resmî kanıt) kabulü (madde 3).
5. EVREN ile mi, Gemini ile mi başlanacak; hukuki `AI_TRANSFER_*` metni buna göre (madde 1).
6. Kurgu hasta kartlarının klinik içeriği Hüsna'ya mı gidecek (madde 7).
7. Bölge, plan, RAM tavanı, harcama tavanı (madde 5-6).

DUR: bu belge dışında hiçbir dosya değişmedi.
