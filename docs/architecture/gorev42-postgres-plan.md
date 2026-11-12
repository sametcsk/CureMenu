# Görev 42-1 — PostgreSQL + şifreleme + eğitim verisi: PLAN (kod yok)

Dal: `gorev42-postgres-plan` · Tarih: 30 Eki 2026 · Durum: **42-2 uygulandı (dialect.py, havuz, docker-compose.test.yml); 42-3 diyagramı bu belgenin en altında, onay bekliyor (12 Kas 2026)**. Eski durum: KARARLAR İŞLENDİ (Samet, 30 Eki 2026) (mentor-architect kapısı; `src/db/*`, `requirements.txt`, yeni `src/` dosyaları, alembic revizyonları kapı kapsamında).
Ölçümler bu oturumda `grep` ile alındı; "(doğrulanacak)" yazanlar 42-2'nin ilk adımıdır.

---

## A. PostgreSQL geçişi

### A1. Envanter (ölçülen)

| Konu | Ölçüm |
|---|---|
| `sqlite3.` geçen satır (`src/`) | 277 satır; ~50 dosya (`src/db/*` 24 modül, `routers/*` ~20, `auth.py`, `budget/*`, `curebot_v2/baglam.py`, `quota_gate.py`, `readiness.py`, `retention.py`, `food_search.py`, `profile_context.py`, `privacy/consent.py`, `quality/nutrition.py`) |
| Bağlantı tek noktası | `src/db/baglanti.py` (`_connect`, `get_db`, `get_connection`, `immediate_transaction`) — iyi haber: tek kapı |
| `PRAGMA` | 16 satır / 11 dosya (WAL, busy_timeout, foreign_keys, `table_info` şema sorguları) |
| `BEGIN IMMEDIATE` | 7 satır / 5 dosya (kota/çift harcama atomikliği) → PG'de `SELECT … FOR UPDATE` / `pg_advisory_xact_lock` ya da koşullu `UPDATE … RETURNING` |
| `AUTOINCREMENT` | 20 satır / 13 dosya → `GENERATED ALWAYS AS IDENTITY` |
| `ON CONFLICT` | 32 / 27 dosya — PG ile uyumlu (`excluded.` aynı) |
| `INSERT OR IGNORE/REPLACE` | 6 / 6 dosya → `ON CONFLICT DO NOTHING/UPDATE` |
| `lastrowid` | 4 → `RETURNING id` |
| `cursor.rowcount` | 59 / 30 dosya — PG'de de çalışır (psycopg), kontrol yeter |
| `?` placeholder | tüm sorgular → `%s` (psycopg) ya da adaptör çevirisi |
| Tarih fonksiyonları (`datetime(`, `strftime`, `julianday`) | 5 / 5 dosya; tarihler zaten `TEXT` ISO → davranış korunsun diye TEXT kalsın (zaman damgası tipine geçiş AYRI iş) |
| `sqlite_master` / `COLLATE NOCASE` / `GLOB` | 3 / 3 dosya (şema/göç yardımcıları) |
| `rowid` | 1 kullanım; `CREATE TRIGGER` 1 (`consent_records_no_update`, `RAISE(ABORT)`) → PG `plpgsql` tetikleyicisi ya da `REVOKE UPDATE` |
| `json_extract/json_each`, `executescript`, `row_factory` | 0 — JSON zaten `TEXT` sütunlarda, Python'da çözülüyor (kolaylık) |
| Tablolar | 31: analytics_events, budget_*(4), clinical_decisions, consent_records, core_foods, daily_macros, decision_events, dietitians, dietitian_clients, expert_rules, icd, interaction_logs, llm_usage, meal_status, media_assets, mesaj_geri_bildirim, profiles, revoked_refresh_tokens, saved_artifacts, sifre_sifirlama, user_goals, user_quotas, users_premium, verified_recipes … |
| Boolean | `INTEGER 0/1` + `CHECK (x IN (0,1))` — PG'de aynen çalışır; `BOOLEAN`'a geçilmez (diff küçük kalsın) |
| Şema paritesi | `_ensure_db()` (`core.py` + `sema_*.py`, `CREATE TABLE IF NOT EXISTS`) ↔ `alembic/versions` 21 revizyon (0001 "manual_sqlite_baseline"). `alembic/env.py` zaten `CUREMENU_DATABASE_URL` kabul ediyor. |
| Barındırma bağımlılığı | `render.yaml`: disk `curemenu-beta-data`, `CUREMENU_DB_PATH=/var/data/healmenu.db`, kimi proxy yorumları |
| Test yüzeyi | `tests/` 208 dosya; ≥166'sı SQLite/`CUREMENU_DB_PATH` kullanıyor (geçici dosya DB) |

**Kritik tespit:** hiçbir yerde ORM yok, SQL parametreli `?` ile yazılı, tek bağlantı kapısı var → geçiş "mekanik ama geniş" (≈277 satır), mimari olarak riskli değil.

### A2. Yaklaşım — öneri: **psycopg 3 + ince uyum katmanı** (ORM yok, SQLAlchemy Core değil)

Seçenekler:
1. **SQLAlchemy Core** — reddedildi: CLAUDE.md "No ORM"; Core da `src/` içine SQLAlchemy sokmaz kuralını bozar, 277 satırlık sorguyu yeniden yazdırır.
2. **psycopg3 + ince adaptör (öneri)** — `baglanti.py` aynı arayüzü korur (`get_db`, `get_connection`, `immediate_transaction`); adaptör: (a) `?` → `%s` çevirisi (stringleri/yorumları bozmayan basit tokenizer; ya da sorguları tek seferde `%s`'ye çevirip SQLite modunu bırakmak), (b) `dict_row` ile `sqlite3.Row` benzeri erişim, (c) `lastrowid` yerine `RETURNING`, (d) `immediate_transaction` → `FOR UPDATE`/advisory lock. Bağımlılık: `psycopg[binary]` + `psycopg_pool` (kapı: `requirements.txt` gated).
3. **Çift lehçe (SQLite+PG) sonsuza dek** — reddedildi: her `INSERT OR`/PRAGMA/trigger iki kez yazılır, test yüzeyi ikiye katlanır.

**Öneri:** geçiş döneminde tek bir `DB_URL` ile iki süren: `sqlite:` (yalnız yerel geliştirme/hızlı testler) ve `postgresql:`; **üretim ve CI yalnız PG**. Uyum katmanı bir `src/db/dialect.py` (yeni dosya, kapı gerekir) içinde toplanır; sorgular tek yazım (`%s`+`ON CONFLICT`+`RETURNING`) — SQLite ≥3.35 bu üçünü destekliyor (yerel 3.53.1), yani **aynı SQL iki motorda çalışır**; fark yalnız bağlantı/PRAGMA/trigger/lock/DDL'de. Bu, "çift lehçe" riskini küçük tutar.

**Şema kaynağı:** PG'de `_ensure_db()` DDL'i ÇALIŞTIRILMAZ; tek kaynak Alembic (PG baseline revizyonu `0022_postgres_baseline`: tüm tabloların PG DDL'i, `IDENTITY`, tetikleyici). SQLite modunda `_ensure_db` kalır; parite testi (`tests/` mevcut parite kapısı) iki yolun şema farkını denetler. (Migration parity kuralı korunur.)

Alternatif ve eleme gerekçesi tablosu mentor-architect aşamasında diyagramla sunulacak.

### A3. Testler
- Yerel: Docker `postgres:16` (ya da `testcontainers`); xdist ile `-n 12` ⇒ **worker başına ayrı şema/veritabanı** (`CREATE DATABASE test_gw3` ya da `search_path`), şablon DB'den `CREATE DATABASE … TEMPLATE` (≈50-100 ms) → hız etkisi beklenen: tam paket 11 dk → ~13-16 dk (tahmin, **ölçülecek**; DB her test için sıfırlama maliyeti PG'de dosya DB'den yüksek; çözüm: transaction rollback fixture'ı + `TRUNCATE`).
- **KARAR 3:** SQLite test modu geçiş boyunca kalır; geçiş kararlı hale gelince (**42-x son adım, 42-6'da**) SQLite modu, `_ensure_db` DDL yolu ve parite testinin SQLite tarafı SİLİNİR; CI = yalnız PostgreSQL.
- `safety_gate` baseline'ı DB'ye dokunmuyorsa değişmez (doğrulanacak); DB'ye dokunan kısım için önce/sonra aynı çıktı kanıtı.
- Eşzamanlılık: `BEGIN IMMEDIATE` testleri (kota çift harcama) PG'de gerçek paralel iş parçacığıyla yeniden yazılmalı; PG'de bunlar SQLite'tan farklı davranır (satır kilidi vs yazıcı kilidi).

### A4. Veri taşıma
- **GÜNCEL (Samet, 12 Kas 2026): PostgreSQL'e SIFIRDAN başlanır; Render beta verisi TAŞINMAZ (Samet Render servisini/diskini silecek). "Render sayımı" ön şartı KALDIRILDI; SQLite→PG veri kopyası ve karşılaştırma betiği yazılmaz. Bu başlığın geri kalanı (sayım, taşıma, checksum) TARİHSELDİR.**
- (Tarihsel) ~~canlı DB sayımı, 42-2'den ÖNCE ve DURDURUCU.~~ Salt-okunur komut `docs/operasyon/render_kullanici_sayimi.md` içinde (yalnız tablo başına `count(*)`, hiçbir değer/ad/id basmaz; bağlantı `mode=ro` URI). Samet Render Shell'de çalıştırır. **Herhangi bir kullanıcı tablosu 0'dan büyükse plan DURUR** (veri taşıma + rıza sürümü yeniden tasarlanır).
- Doğrulama (eski not): beta/Render diskindeki DB'de gerçek kullanıcı var mı? Kurucu "gerçek kullanıcı verisi yok" dedi; ben görmedim → `SELECT count(*)` raporu (profiles, interaction_logs, consent_records) Samet'in çalıştıracağı salt-okunur betikle; **sayı 0 değilse plan değişir** (veri taşıma + rıza sürümü).
- Veri yoksa: taşıma = boş PG + katalog/kural seed'i. Katalog (`core_foods`, `verified_recipes`, `expert_rules`, `icd`, vb.) mevcut ingest/seed betiklerinden (`scripts/`, `src/ingest_rag.py` Chroma'ya gider, SQLite'a değil) yüklenir; satır sayısı + checksum karşılaştırma betiği (SQLite → PG, tablo bazında `count` + içerik hash'i).
- Chroma (yerel RAG) PG'ye taşınmaz; ayrı konu.
- Beta için bir kesinti penceresi + SQLite dosyasını salt-okunur arşive alma (silme YOK).

### A5. Yedekleme
- Yönetilen PG (TT/Bulutistan) ise: günlük otomatik yedek + PITR varlığı sözleşmeden doğrulanır (Soru: sağlayıcı teklifi; DB ve uygulama aynı sağlayıcıda — karar 5).
- Yönetilen değilse (VPS): `scripts/yedek_pg.sh` (cron): `pg_dump -Fc` → **istemci tarafında şifreli** (age/GPG; anahtar sunucuda DEĞİL) → ayrı depolama (farklı sağlayıcı/bölge — **Türkiye içinde**, aksi halde yeni yurt dışı aktarım sorunu) → 14 günlük + 6 aylık saklama.
- `scripts/yedek_geri_yukle_testi.py`: haftalık, yedeği boş bir DB'ye yükler, tablo sayıları + `consent_records` bütünlüğü + bir örnek şifre çözme kontrolü yapar; başarısızsa alarm. **Geri yükleme test edilmemiş yedek yedek sayılmaz.**
- Anahtar yedeği ayrı (B2'ye bakın): şifreleme anahtarı kaybı = veri kaybı; DB yedeği anahtarsız işe yaramaz.

### A6. Sağlayıcıdan bağımsızlık
- Tüm bağlantı `CUREMENU_DATABASE_URL` (+ `CUREMENU_DB_POOL_MIN/MAX`, `CUREMENU_DB_SSLMODE=verify-full`, `CUREMENU_DB_SSLROOTCERT`) ortam değişkenlerinden; `config.py` üretimde SQLite yolunu reddeder (bugünkü `CUREMENU_DB_PATH explicit` doğrulamasının eşleniği).
- `render.yaml` kalır **yalnız beta için eski/atıl** dosya olarak işaretlenir; PG sağlayıcı bilgisi içermez; üretim için sağlayıcıdan bağımsız `docs/operasyon/dagitim.md` (env listesi, `alembic upgrade head`, healthcheck). `readiness.py` PG bağlantısını denetler.
- Dil: bağlantı dizesi **log'a düşmez** (zero-PHI + sır koruma hook'u).

---

## B. Uygulama düzeyinde şifreleme

### B1. Şifrelenecek alanlar (ölçülen şemadan) — **KARAR 1 ve 2 işlendi**
**Kesinleşen kapsam:** (1) hastalık, (2) ilaç, (3) alerji, (4) intolerans, (5) tahlil + notlar — hepsi `profiles.profil_data` içindeki alanlar (alan düzeyinde şifreleme; yaş/boy/kilo gibi sayısal profil alanları kapsam dışı, `KullaniciProfili` alan listesi 42-4'te doğrulanır) + **ham sohbet geçmişi** (`interaction_logs.istek/cevap/metadata`, şifreli, **90 gün** saklama; `src/retention.py` + `src/db/retention.py`'ye eklenir, `INTERACTION_LOG_SAKLAMA_GUN = 90`).
**Kapsam DIŞI (karar):** e-posta, telefon, kullanıcı adı, öğün kayıtları (`daily_macros`, `meal_status`, `budget_*`) → şifrelenmez, kör indeks yok.
**Açık kalan yorum (Samet'e soru, aşağıda S8):** `clinical_decisions` (istek/final_answer), `saved_artifacts` (plan/tarif), `user_goals` kararda adı geçmedi → **şifrelenmez** varsayıldı; sağlık verisi sızdırabilirler, onay/ret gerekir. "Notlar"ın hangi alanda tutulduğu 42-4'te doğrulanacak.

Önceki taslak tablo (referans; kapsam yukarıdaki karardır):
| Tablo.sütun | İçerik | Karar |
|---|---|---|
| `profiles.profil_data` (JSON) | hastalık, ilaç, alerji, intolerans, yaş/boy/kilo, tahlil değerleri (varsa) | **ŞİFRELE** (tüm blob; `KullaniciProfili` modeli, `src/models.py:178`) |
| `interaction_logs.istek / cevap / metadata` | kullanıcı mesajı + model cevabı (PHI içerir) | **ŞİFRELE** (ya da saklama kısalt; Soru 2: sohbet geçmişi gerekli mi?) |
| `clinical_decisions.istek / final_answer / citations / confidence_data` | karar metni | **ŞİFRELE** `istek`, `final_answer`; sayısal skorlar açık |
| `saved_artifacts.data_json` | kayıtlı plan/tarif (kişisel plan = sağlık verisi) | **ŞİFRELE** |
| `daily_macros.*`, `meal_status`, `budget_*` | yenen öğün/plan kaydı | Orta: kimlikle bağlanınca sağlık verisi; **v1'de açık bırak, ama `account_id` zaten opak**; Soru 1 |
| `user_goals`, `dietitian_clients.riza_kapsami_json` | hedef / kapsam | `user_goals` ŞİFRELE (hedef kalori/kilo = sağlık) |
| `media_assets` | yüklenen görsel/dosya | Dosya düzeyinde ayrı şifre (ayrı karar, 42-4) |
| `profiles.email/telefon/kullanici_adi` | kimlik | Şifrelenmez ama **HMAC kör indeks** (B3) — giriş araması için |
| `consent_records`, `analytics_events`, `llm_usage`, `mesaj_geri_bildirim` | zaten sıfır-PHI / kimliksiz | Şifrelenmez |

### B2. Yöntem — öneri: **uygulama tarafı AES-256-GCM, zarf (envelope) şifreleme**
- pgcrypto reddedildi: anahtar SQL'e girer → sağlayıcı/DB sunucusu görür; hedefle çelişir.
- Fernet (AES-128-CBC+HMAC) yerine **AES-GCM** (kimlik doğrulamalı, 256-bit): `cryptography` paketi (yeni bağımlılık, kapı); alan başına rastgele 96-bit nonce, **AAD = `tablo:sütun:account_id`** (satır başka hesaba taşınırsa çözülmez).
- Zarf: **KEK** (ana anahtar) ortam değişkeni/gizli yönetici (`CUREMENU_KEK_V1`, üretimde DB sunucusundan **ayrı** makinede/sır deposunda) → hesap başına **DEK** (rastgele) KEK ile sarılıp `profiles.dek_wrapped`'te. Faydası: (a) anahtar döndürme = yalnız DEK'leri yeniden sar (milyonlarca satırı değil), (b) **kriptografik silme**: hesap silinince DEK silinir → yedeklerdeki veri de okunamaz (KVKK silme + yedek sorunu çözülür).
- Format: `v1:<kek_id>:<b64(nonce‖ct‖tag)>` (sürüm öneki → döndürmede karışık veri okunur).
- **İDDİA SINIRI (KARAR 5 — DB ve uygulama AYNI sağlayıcıda):** şifreleme iddiası YALNIZ şudur: **"DB ya da yedek sızarsa hassas alanlar okunamaz."** **"Sağlayıcı okuyamaz" İDDİASI YAPILMAZ** — ne bu planda, ne kod yorumunda, ne KVKK metni taslağında, ne arayüz metninde. KEK uygulama tarafındaki sırda durur; DB ile aynı sağlayıcıda olduğundan sağlayıcı (ya da erişimi ele geçiren biri) uygulama ortamından KEK'i de okuyabilir. Bu cümle `docs/architecture/principles.md`'ye ve `riza-saglik-v2` taslağına aynen taşınır; test: depoda "sağlayıcı okuyamaz" ifadesini arayan statik koruma testi.
- Eski sınır notu (yukarıdaki iddia sınırının ayrıntısı): uygulama sunucusu ile anahtar aynı yerdeyse DB sağlayıcısı okuyamaz ama uygulama sunucusunu işleten okuyabilir. Hedef "DB barındırıcısı okuyamasın" ise bu yeterli **yalnız DB ve uygulama farklı sağlayıcı/hesapta** ise. Bunu sağlayıcı teklifinde netleştir (Soru 5). Ayrıca LLM'e (Gemini) giden prompt zaten şifresiz gider — şifreleme bunu çözmez (avukat: yurt dışı aktarım).
- Anahtar yönetimi: KEK sürümlü (`CUREMENU_KEK_V1`, `V2`…), döndürme betiği `scripts/kek_dondur.py` (DEK'leri yeni KEK ile sar, `kek_id` güncelle, idempotent, kuru koşu). KEK **kaybı kurtarılamaz** → ayrı yedek (kağıt/ikinci kasa), kurucu prosedürü.
- Anahtar log'a/hata mesajına/telemetriye girmez (mevcut sır-koruma hook'u + test).

### B3. Etki — şifreli alanda arama/filtre
Şifreli alanda `LIKE`/`WHERE` yok. Etkilenenler (ölçülen):
- `beta_admin.py:157` `l.metadata LIKE ?` (CureBot kullanım sorgusu) → `metadata` şifrelenirse bozulur. Çözüm: yönetici sayacı için **ayrı, sıfır-PHI sayaç sütunları** (`araç`, `mod` açık; PHI içeren kısım şifreli) — zaten `mesaj_geri_bildirim`/`llm_usage` bu modelde.
- `profiles` arama: giriş `telefon`/`email` ile → bunlar şifrelenmez; ayrıca **HMAC-SHA256 kör indeks** (`email_bidx`, `telefon_bidx`, ayrı anahtar) kullanılırsa e-posta/telefon da şifrelenebilir (v2; kapsam kararı: Soru 1).
- Kural/hastalık bazlı **toplu sorgular** (ör. "diyabetli kullanıcı sayısı") şifreli blobdan yapılamaz → çözüm: **eğitim/analitik tablosundaki kategorik, kimliksiz sütunlar** (C2) bu işi görür; üretim tablosundan analitik yapılmaz.
- Diyetisyen paneli: hesap DEK'i ile çözme yalnız rıza + yetki kapısından sonra (`dietitian_clients.riza_durumu`).
- Performans: GCM çözme mikrosaniye; profil başına bir blob → ihmal edilebilir. Test: round-trip, yanlış AAD, bozuk tag, sürüm karışımı, anahtar yokken fail-closed (500 değil `503` + log yok).
- Migrasyon: veri yoksa yeni tablolar baştan şifreli yazılır (geri doldurma yok); varsa idempotent `sifrele_geriye_doldur` betiği.

---

## C. Eğitim verisi altyapısı

### C1. Mevcut envanter (ölçülen)
`decision_events` (id, decision_id, sequence_no, event_type, component, status, `metadata` TEXT) · `clinical_decisions` (istek/final_answer metin, risk/confidence skorları) · `interaction_logs` (ham sohbet — **eğitime GİRMEZ**) · `mesaj_geri_bildirim` (anon_hesap HMAC, yol, mod, araçlar, deger ±1, neden enum; metin YOK; 365 gün) · `analytics_events` (anonymous_user_id, event_name, metadata_json) · `llm_usage` (sayısal) · `dietitian_clients` · `consent_records` (append-only, trigger'lı). Diyetisyen **düzeltme** kaydı bugün YOK (doğrulanacak: `src/routers/dietitians.py`; değilse yeni tablo).

### C2. Şema (yeni; her biri mentor-architect'e tabi, Alembic revizyonu şart)
Ortak kurallar: `anon_hesap` = mevcut HMAC (`anonymize_account`, ayrı "egitim" anahtar bağlamı — telemetri anahtarıyla aynı olmasın ki bağlanamasın), **ham metin sütunu YOK**, serbest metin YOK, sayısal klinik değer YOK (yaş **aralığı**, hastalık/ilaç **kategori kodu**), `rıza_surumu` her satırda.

```
egitim_karar_olayi (id, anon_hesap, olusturma, mod, arac_listesi[enum], kural_kimlikleri[], seviye{kacin,dikkat,emin_degilim,uygun},
                    profil_ozeti{yas_araligi, hastalik_kategorileri[], ilac_kategorileri[], alerji_kategorileri[]}, riza_surumu)
egitim_kullanici_geri_bildirimi (id, karar_olayi_id→, deger ±1, neden{enum}, olusturma)         -- mesaj_geri_bildirim'in rızalı kopyası/bağı
egitim_diyetisyen_duzeltmesi (id, karar_olayi_id→, diyetisyen_hmac, duzeltme_turu{seviye_degisti, kural_eklendi, kural_kaldirildi},
                              onceki_seviye, yeni_seviye, gerekce_kodu{enum}, olusturma)         -- EN DEĞERLİ ETİKET
```
`kural_kimlikleri` = deterministik kural/provenans kimlikleri (Değişmez 4: her kısıt provenans taşıyor → bu zaten mevcut). Diyetisyen gerekçesi **serbest metin değil enum** (serbest metin PHI sızdırır); gerekirse ayrı onaylı kod listesi.
Karar Sorusu: `egitim_karar_olayi.profil_ozeti` küçük n'de yeniden kimliklenebilir (nadir hastalık+yaş aralığı) → **k-anonimlik eşiği** (**KARAR 4:** dışa aktarmada **k≥10**, yaş **10'luk aralık**; k<10 hücreler bastırılır/genelleştirilir).

### C3. Rıza
- `consent_records.consent_type` CHECK listesine **`model_gelistirme`** eklenir (PG baseline'a ve SQLite `_ensure_db`'ye; trigger/append-only aynen). `source` aynı.
- **UI:** mevcut sağlık rıza metninin (`docs/legal/riza-saglik-v1.md` → yeni **`riza-saglik-v2.md`**, v1 DEĞİŞMEZ; `tests/test_legal_texts.py` sha256 sabitlemesi v2 için de eklenir) **içinde, aynı ekranda**, **ayrı**, **varsayılanı BOŞ** onay kutusu. Taslak metin (**avukat onayı bekler**): "Kimliksizleştirilmiş verilerimin CureMenu'nün karar destek modellerinin geliştirilmesinde kullanılmasına açık rıza veriyorum."
- **Hizmet kutuya bağlı DEĞİL:** `saglik` rızası `model_gelistirme` olmadan geçerli (`consent.py::saglik_rizasi_sart` değişmez). Kutu **ayrı** `consent_records` satırı (`granted=1/0`).
- **Sürüm tuzağı (önemli):** v2 yayımlanınca "en yüksek sürüm güncel; eski sürümle verilen rıza geçersizleşir" (`legal.py`/`consent.py`) → mevcut tüm kullanıcılar `saglik` rızasını yeniden vermek zorunda kalır. Gerçek kullanıcı yokken kabul edilebilir; **varsa** v2 yerine yalnız `model_gelistirme` için ayrı belge türü (`riza-model-gelistirme-v1`) daha az yıkıcı. **KARAR 6: `riza-saglik-v2`** (aynı ekran, ayrı boş kutu; v2 metnine şifreleme iddia sınırı cümlesi — B2 — aynen girer, "sağlayıcı okuyamaz" YOK). ~~Ön koşul: Render sayım sonucu 0 olmalı~~ (KALDIRILDI, 12 Kas 2026: PG sıfırdan başlar, taşınan kullanıcı/rıza yok; v2 yeni DB'de ilk sürümdür); teknik olarak ayrı satır olduğundan her iki yol aynı tabloyu kullanır → karar sonradan geri alınabilir.
- **Kapı:** her eğitim yazımı tek işlevden geçer `egitim_kaydi_yaz()` → önce `riza_guncel_durum(account, 'model_gelistirme') == granted AND surum_gecerli` değilse **hiçbir şey yazmaz** (fail-closed, sessiz; ürün isteğini asla bozmaz — telemetri ile aynı "best-effort" sözleşmesi). Rıza kontrolü işlev içinde (çağıran unutamaz); test: rıza yok / geri alınmış / eski sürüm / üye (aile) hedefi.
- **Geri alma:** `granted=0` yazılınca aynı transaction'da o `anon_hesap`'ın üç eğitim tablosundaki satırları silinir (`tests`: silme + dışa aktarmada yok). Yedeklerdeki kopya: kriptografik silme değil (kimliksiz tablo şifresiz) → yedek saklama süresi (14 gün/6 ay) rıza metninde açıkça yazılmalı **ya da** eğitim tabloları yedekten hariç + ayrı kısa saklamalı yedek (Soru avukata).
- **Aile/üye hedefi (`kimin_icin`):** rıza hesap sahibine ait; üye (çocuk/yakın) verisi için ayrı rıza aranır (`aile_beyan` ilişkisi) → **v1'de üye hedefli karar olayları eğitim tablosuna yazılmaz** (güvenli taraf; avukata sorulur).
- **Sıfır-PHI (CLAUDE.md) çatışması YOK:** zero-PHI telemetri kuralı telemetri/analitik/log içindir; eğitim tabloları rızaya dayalı, kimliksiz ve ayrı **amaç** altında. Yine de bu **yeni bir istisna sınıfı** → `clinical-safety-review` + `docs/architecture/principles.md` güncellemesi + Samet onayı gerekir (CLAUDE.md'ye satır önerisi: "eğitim tabloları yalnız `egitim_kaydi_yaz` üzerinden, açık rızayla").
- Ürün değişmezi (kullanıcı sayı girmez) korunur: eğitim şemasında **kullanıcıdan gelen sayı yok**.

### C4. Saklama, KVKK m.11, dışa aktarma
- Saklama: öneri **24 ay** (ham karar olayı), sonra yalnız toplulaştırılmış; `src/retention.py` mevcut düzenek genişletilir (`mesaj_geri_bildirim` 365 gün örneği); süre avukatla.
- KVKK m.11: `src/db/privacy.py` kullanıcı dışa aktarma/silme akışına eğitim satırları eklenir (kimliksiz olsa da HMAC ile kullanıcıya bağlanabilir → "kendi eğitim kayıtlarım" dahil; silme = rıza geri alma ile aynı fonksiyon).
- Veri seti dışa aktarma: `scripts/egitim_verisi_disa_aktar.py` — yalnız **admin**, çıktı `.tmp/`/şifreli arşiv, `anon_hesap` **dışa aktarmada ikinci kez karıştırılır** (dönem tuzu), k-anonimlik bastırma, rıza **dışa aktarma anında** yeniden denetlenir, `manifest.json` (satır sayısı, sürüm, tarih, sha256), her dışa aktarma bir denetim kaydına yazılır (ne zaman/kim/kaç satır — içerik yok). Çıktı repoya/CI'ya girmez (`.gitignore` + hook).

---

## D. Ek (Görev 43)
README'ye "her klonda `git config core.hooksPath .githooks` çalıştır (aksi halde pre-commit/pre-push kapısı çalışmaz)" notu — 42-6'da tek satırlık doküman değişikliği (kapı dışı).

---

## E. Riskler, iş bölümü, süre, Samet'ten gerekenler

### Riskler
1. **Sessiz davranış farkı:** SQLite'ın tür gevşekliği (TEXT'e sayı yazmak, NULL PK) PG'de hata verir → ilk tam koşuda çok sayıda kırmızı beklenir; kök neden/düzeltme tek tek, "tek başına geçiyor" gerekçesi yok (Görev 31/40 kuralı).
2. **Kota/çift harcama** (`BEGIN IMMEDIATE`) → yanlış çevrilirse sessiz para/kota hatası. Ayrı gerçek-paralellik testi.
3. **Anahtar kaybı** = geri dönülmez veri kaybı; **anahtar sızması** = şifrelemenin sıfırlanması. Prosedür + ayrı depolama.
4. **Eğitim verisi küçük n yeniden kimlikleme**; **rıza geçerliliği** (avukat) — taslak metin yayına çıkmaz.
5. Test süresi uzaması (A3); xdist + PG kaynak tüketimi.
6. Mimari kapı: `src/db/dialect.py`, yeni `src/crypto/*`, `src/egitim/*` (yeni dosya), `requirements.txt` (psycopg, cryptography), `alembic/versions` → her biri için `--approve` (dizin/dosya yolu ver, glob değil).
7. Bağımsız inceleme: `clinical-safety-review` + (kural/klinik koduna dokunulmasa da gizlilik/rıza) tek odaklı inceleme alt ajanı yalnız 42-4/42-5 için önerilir.
8. `render.yaml` beta sürerken çalışan beta'yı bozma: geçiş **yeni dağıtım**, eski beta salt-okunur arşiv.

### İş bölümü (her biri ayrı dal `gorev42-N-ad`, sıralı, her yeşil adım commit, tam paket görev başına bir kez)
| Alt görev | İçerik | Tahmini |
|---|---|---|
| 42-2 | mentor-architect diyagramı onayı → bağlantı katmanı (`dialect`, psycopg, pool, env ayarları) + `immediate_transaction` PG karşılığı + Docker PG test altyapısı (SQLite hâlâ) | 2–3 gün |
| 42-3 | Tüm `src/db/*` + router sorgu uyumu (`INSERT OR`, `lastrowid`, `PRAGMA table_info`, trigger), PG baseline Alembic + parite testi, tam paket PG'de yeşil; **`lock_timeout` (Görev 55 notu):** `dialect.yazici_kilidi` PG'de `pg_advisory_xact_lock` ile sınırsız bekler; SQLite yolu artık süre dolunca `VeritabaniMesgul` (503) verir. PG için `SET lock_timeout` + aynı `VeritabaniMesgul` eşlemesi (`psycopg.errors.LockNotAvailable`) eklenmeli, PG testi `-m postgres` | 3–4 gün |
| 42-4 | Şifreleme: `cryptography`, zarf şifreleme, `profiles/interaction_logs/clinical_decisions/saved_artifacts/user_goals`, KEK döndürme betiği, anahtar prosedürü dokümanı, fail-closed testleri | 3–4 gün |
| 42-5 | Eğitim verisi: 3 tablo + rıza türü `model_gelistirme` + `riza-saglik-v2` taslak + UI kutusu (`frontend/` istisnası: yalnız rıza ekranına kutu — **CLAUDE.md istisna maddesi Samet onayı**) + `egitim_kaydi_yaz` kapısı + silme/dışa aktarma | 3–4 gün |
| 42-6 | Yedekleme + geri yükleme testi betiği, dağıtım dokümanı, `render.yaml` ayrıştırma, README notu (D), `readiness`, SQLite test modu kararı | 2 gün |
Toplam ≈ **13–17 iş günü** (tek oturum, sıralı; avukat/sağlayıcı beklemesi hariç). 42-2/42-3, sağlayıcı seçilmeden başlayabilir (yerel Docker PG); 42-5 yayını avukat onayını bekler (kod hazır, metin yayına kapalı).

### Samet'ten gerekenler
1. **Sağlayıcı teklifi** (TT/Bulutistan): yönetilen PG sürümü (≥15), TLS, günlük yedek+PITR, yedek lokasyonu (TR), DB ve uygulamanın **ayrı hesap/ağda** olup olmadığı, uygulama barındırma ayrı mı.
2. **Avukat soruları:** (a) model geliştirme rıza metni ve "ayrı kutu"nun özgür iradeye yeterliliği; kimliksizleştirme KVKK'da "anonim" mi yoksa "kişisel veri" mi (HMAC takma-adlama anonimleştirme değildir → rıza gerekir, m.11 hakları sürer); (b) sağlık verisinin Türkiye'de tutulması ve **özel nitelikli veri** için m.6 teknik önlemleri/VERBİS; (c) **Gemini'ye aktarım dayanağı** (m.9, açık rıza `yurtdisi` mevcut; şifreleme LLM'e gidene yetmez; Vertex/AB-TR bölgesi alternatifi); (d) eğitim verisi saklama süresi ve yedekteki kopya; (e) üye (çocuk/yakın) verisi için rıza; (f) diyetisyen düzeltmesinin veri sorumlusu rolü.
3. Hüsna/diyetisyen: düzeltme `gerekce_kodu` enum listesi (klinik onay).

---

## Kararlar (Samet, 30 Eki 2026) ve kalan sorular

| # | Karar |
|---|---|
| 1 | Şifreleme: hastalık, ilaç, alerji, intolerans, tahlil+notlar. E-posta/telefon/öğün kapsam dışı |
| 2 | Ham sohbet: şifreli, 90 gün saklama (retention'a eklenecek) |
| 3 | SQLite test modu: geçiş kararlı olunca (son 42-x adımı) silinir |
| 4 | Dışa aktarma k≥10, yaş 10'luk aralık |
| 5 | DB ve uygulama AYNI sağlayıcı → iddia: "DB ya da yedek sızarsa okunamaz"; "sağlayıcı okuyamaz" YASAK |
| 6 | `riza-saglik-v2` |
| 7 | CLAUDE.md'ye iki satır: eğitim tabloları istisnası + rıza ekranı `frontend/` istisnası (yapıldı) |
| + | ~~Render sayımı 0 değilse plan DURUR~~ → **12 Kas 2026: kaldırıldı.** PG sıfırdan, Render verisi taşınmaz, Render silinecek |
| 8 | S8 ONAYLI (42-4 kapsamı: hastalık beyanları, `clinical_decisions.istek/final_answer`, `saved_artifacts.data_json`, `decision_events.metadata`, `interaction_logs`) |
| 9 | Barındırma Türkiye'de (DB + yedek) |
| 10 | 42-3 K1–K4 onaylı (12 Kas 2026): ayrı PG Alembic ağacı, kaynak başı kilit, `decision_events.metadata` bölünmesi (karar 1a'nın daraltılmış yorumu), baseline=parite. Ek: 42-3a ilk adım = SQLite'ta FK=ON. K5 (Docker) bekliyor |

**Kalan soru S8:** `clinical_decisions`, `saved_artifacts`, `user_goals` şifrelensin mi? (varsayım: hayır; önerim: `clinical_decisions.istek/final_answer` ve `saved_artifacts.data_json` ikinci aşamada şifrelensin). Diğerleri kapandı.

### S8 incelemesi (Görev 42-2, 30 Eki 2026; kod/şema okuması, uygulama 42-4)

| Tablo.alan | İçerik (ölçülen) | 42-4 kararı |
|---|---|---|
| `user_goals.engel_nedeni_json` | Engel kodları: `bobrek_yetmezligi_beyani`, `gebelik_emzirme_beyani`, `pediatrik_yas`, `bmi_valide_aralik_disi`, `biyometri_onaylanmadi` (`src/quality/metabolic.py:77`) → **doğrudan hastalık/durum beyanı** | **KAPSAMA GİRER** (karar 1: hastalık). Yalnız bu sütun; satırın geri kalanı açık |
| `user_goals.bmr_kcal/tdee_kcal/hedef_kcal/protein_g/karbonhidrat_g/yag_g`, `hedef_kodu`, `aktivite_duzeyi`, `makro_profili` | Hesaplanmış sayılar/kategoriler. `hedef_onayla_db` `WHERE hedef_kcal = ?` ile eşitlik sorgular (`goals.py:143`) | Kapsam DIŞI (yaş/boy/kilo gibi sayısal; karar 1) ve sorgu yüzeyi var; şifrelenirse onay akışı bozulur |
| `clinical_decisions.istek`, `final_answer` | Kullanıcı isteği + model cevabı; `redact_text` yalnız doğrudan kimliği siler (`clinical.py:21-23`), sağlık içeriği kalır | **KAPSAMA GİRER** (ham sohbetle aynı gerekçe) |
| `clinical_decisions.confidence_data`, `citations`, `component_versions`, skorlar | Güven verisi, kanıt kimlikleri, sürümler | Açık kalır (sağlık verisi değil; `confidence_data` içeriği 42-4'te bir kez daha taranır) |
| `saved_artifacts.data_json` | Kişiye özel haftalık plan, alışveriş listesi, tarif, öğün alt türü (`meal_status.py:213`, `profile.py:539`, `grocery.py:77`, `tools.py:729/798`); ilaç/alerji/hastalığa göre süzülmüş olduğundan sağlık çıkarımı taşır | **KAPSAMA GİRER**. Arama yüzeyi: `(account_id, target_key, artifact_type)` açık kalır, yalnız `data_json` şifrelenir |
| `decision_events.metadata` | Olay üst verisi. Görev 48 sonrası yalnız sayaç/enum + `matched_rule_ids` (kural kimliği ilaç adını ima eder, ör. `warfarin-…:v2`) | **KAPSAMA GİRER (Görev 48 kurucu kararı 1a, 11 Kas 2026)**. Sorgu yüzeyi: `kpi.py` yalnız `status`/`event_type` + sayaç okur; şifrelemede bunlar açık sütuna taşınmalı ya da KPI çözülmüş veri üzerinden hesaplanmalı |

**Görev 48 notu (11 Kas 2026, Samet onaylı, karar 1a):** `decision_events.metadata` ve `interaction_logs` (istek/cevap/metadata; zaten B'de kapsamda) 42-4 şifreleme kapsamına (S8) EKLENDİ. Gerekçe: Görev 48 adları olaydan çıkardı ama kural kimliği (`matched_rule_ids`) kalır ve ilacı ima eder.

Sonuç: S8'in "varsayım: hayır" tarafı **kısmen çürüdü** — `engel_nedeni_json` (hastalık beyanı) şifrelenmeli; `clinical_decisions.istek/final_answer` ve `saved_artifacts.data_json` önerim doğrultusunda şifrelenmeli. Kalan `user_goals` sayıları kapsam dışı. **ONAYLANDI (Samet, 30 Ekim + 11 Kasım 2026):** 42-4 kapsamında — `engel_nedeni_json` (ve diğer hastalık beyanı alanları), `clinical_decisions.istek/final_answer`, `saved_artifacts.data_json` (30 Ekim); `decision_events.metadata` ve `interaction_logs` (11 Kasım, Görev 48 karar 1a).

---

## 42-3 — Mimari Karar: sorgu uyumu, PG baseline, test paketi (12 Kas 2026)

Dal: `gorev42-3-pg-diyagram` · **PLAN AŞAMASI: kod, bağımlılık, şema değişikliği YOK.** Bu bölüm A1'in (42-1 tarihli, eskimiş sayılar) yerine geçen **ölçülmüş** envanteri içerir; A1'deki satır sayıları yeniden sayılmadı, aşağıdaki tablo dosya:satır verir.
**Ölçüm sınırı:** bu makinede Docker Desktop kapalı (`docker version` → bağlantı hatası); bu yüzden hiçbir şey gerçek PG'de **koşturulmadı**. Aşağıdaki "PG karşılığı" sütunu ve süre tahminleri okumadan çıkarılmış **hipotezdir**; her biri 42-3a'nın ilk adımında bir PG testiyle doğrulanır (kanıt = komut + ham çıktı).

### 1. Varsayımlar
- PG **sıfırdan** başlar; Render verisi taşınmaz (karar). Katalog tabloları (`core_foods`, `verified_recipes`, `expert_rules`, `icd`) `scripts/seed_*` ile yüklenir; SQLite→PG kopya yolu yazılmaz.
- Barındırma Türkiye'de, DB ve uygulama aynı sağlayıcıda (karar 5/9). Sağlayıcının PG sürümü bilinmiyor → baseline yalnız **PG ≥ 13** özelliklerini kullanır (`IDENTITY`, `ON CONFLICT`, `RETURNING`, plpgsql tetikleyici); `MERGE` (PG 15) ve `UNIQUE NULLS NOT DISTINCT` (PG 15) kullanılmaz. Test imajı `postgres:16`; sağlayıcı sürümü belli olunca imaj eşlenir.
- Beta ölçeği: onlarca-yüzlerce hesap; yazma yükü düşük, asıl risk **doğruluk** (kota çift harcama, rıza kaydı), hız değil.
- Süre/hız rakamları ölçülmedi; "~" ile başlayanlar tahmindir.

### 2. Yük tahmini
- Şema: 31 tablo, 21 SQLite revizyonu, `src/` içinde 16 satır `ON CONFLICT` (ölçüldü), 5 yerde işlem kilidi. Tek bağlantı kapısı (`src/db/baglanti.py::_connect`) 42-2'de PG'ye bağlandı; kalan iş **sorgu uyumu + şema + test paketi**.
- Test: `tests/` 208 dosya; 63'ü DB yoluna ya da `sqlite3`'e dokunuyor (`CUREMENU_DB_PATH|tmp_path…\.db|sqlite3` araması), 46'sı doğrudan `sqlite3.` kullanıyor. Tam paket SQLite'ta paralel ~11 dk; PG'de tahmin ~13–16 dk (**ölçülecek**).
- Havuz: istek başına 1 bağlantı; FastAPI eşzamanlı (`def`) uç noktaları anyio iş parçacığı havuzunda koşar (varsayılan 40) → aynı anda 40 istek, `max_size=10` havuzda 30'u bekler.

### 3. Diyagramlar

**3a. Katmanlar — yeni olan ve dokunulan**
```mermaid
flowchart TD
    R["routers/*, auth, budget, quota_gate ... ~50 dosya, tek yazım SQL: ? ve ON CONFLICT ve RETURNING"] --> BG["db/baglanti.py: get_db, get_connection, immediate_transaction"]
    BG -->|"CUREMENU_DATABASE_URL yok"| SQ["SQLite dosyası WAL, test ve yerel, 42-6 sonunda SİLİNİR"]
    BG -->|"postgresql:// var"| DL["db/dialect.py: cevir, PgBaglanti, yazici_kilidi, hata kümeleri YENİ"]
    DL --> POOL["psycopg_pool: min 2, max 10, lock_timeout, statement_timeout, idle_in_tx_timeout YENİ"]
    POOL --> PG[("PostgreSQL TR: şema = alembic/versions/pg/ tek kaynak")]
    AL["alembic/env.py: dialect seçer, URL postgresql+psycopg YENİ"] --> PG
    SQ -.->|"_ensure_db DDL: yalnız SQLite"| SQ
    PG -.->|"_ensure_db PG'de NO-OP, readiness head denetler"| BG
    T["tests: -m postgres, şablon DB + TRUNCATE"] --> PG
    classDef yeni fill:#e8f5e9,stroke:#2e7d32;
    class DL,POOL,AL,T yeni;
```

**3b. Kritik bölüm (kota/token/şifre sıfırlama) — fail-closed yazıcı kilidi**
```mermaid
sequenceDiagram
    participant C as Çağıran: billing, tokens, sifirlama
    participant D as dialect.yazici_kilidi
    participant P as PG
    C->>D: with yazici_kilidi(conn, kaynak="kota:HESAP", siki=True/False)
    D->>P: SET LOCAL lock_timeout = timeout_ms
    D->>P: SELECT pg_advisory_xact_lock(anahtar kaynak)
    alt kilit alındı
        P-->>D: tamam
        D-->>C: yield, iş, commit, kilit COMMIT ile düşer
    else süre doldu SQLSTATE 55P03
        P-->>D: LockNotAvailable
        D-->>C: VeritabaniMesgul sabit metin, 503 + Retry-After
        Note over C: siki=True olan şifre sıfırlama: istisna yerine False döner, kod yanmaz
    end
```

**3c. Test mimarisi**
```mermaid
flowchart LR
    S["oturum başı: curemenu_sablon DB, alembic upgrade head BİR kez"] --> W["worker başı: CREATE DATABASE gwN TEMPLATE sablon"]
    W --> TT["her test: TRUNCATE tüm tablolar RESTART IDENTITY CASCADE, sonra katalog seed fixture"]
    TT --> A["A: yalnız uygulama API'si, iki motorda koşar"]
    TT --> B["B: doğrudan sqlite3 kullanan testler, yardımcı db_baglan'a taşınır"]
    TT --> Cc["C: SQLite'a özgü, sqlite_only işaretli, PG'de atlanır, 42-6'da silinir"]
```

### 4. Sekiz maddenin cevabı

#### 4.1 Sorgu uyumu envanteri (dosya:satır → PG karşılığı → çözüm yeri)

| # | SQLite'a özgü | Yer | PG karşılığı | Çözüm |
|---|---|---|---|---|
| 1 | `INSERT OR REPLACE` | `src/db/clinical.py:38` | `ON CONFLICT (decision_id) DO UPDATE SET <tüm sütun>=excluded.*` | Sorgu tek yazım olur (SQLite ≥3.24 de çalıştırır); dialect gerekmez. REPLACE sil+ekle idi, upsert yerinde günceller; FK'ler PG'de uygulandığı için (madde 15) bu fark lehine |
| 2 | `INSERT OR IGNORE` | `src/db/tokens.py:46` | `ON CONFLICT (jti_hash) DO NOTHING`; `rowcount == 1` anlamı korunur (çakışmada 0) | Tek yazım |
| 3 | `lastrowid` | `src/db/budget.py:37`, `src/db/consent.py:47` | `RETURNING id` | `dialect.eklenen_id` (42-2'de hazır) |
| 4 | `AUTOINCREMENT` (13 DDL) | `core.py:97,121,144,172`; `profiles.py:405`; `sema_ek.py:63,115`; `sema_kimlik.py:59`; `sema_tablolar.py:135,180,204,222`; `telemetry.py:109` | `GENERATED ALWAYS AS IDENTITY` | PG'de `_ensure_db` DDL'i çalışmaz; PG baseline yazar. Açık `id` ile INSERT eden test/seed `ALWAYS`'te hata verir → o test düzeltilir (BY DEFAULT seçilmez: dizi kayması sessiz hata üretir) |
| 5 | `CREATE TRIGGER … BEFORE UPDATE … RAISE(ABORT)` | `core.py:137-139` (yalnız UPDATE yasak; DELETE serbest: hesap silme `privacy.py:444` buna dayanır) | plpgsql fonksiyon + `BEFORE UPDATE` tetikleyici, `RAISE EXCEPTION` | Baseline; test: UPDATE reddedilir, DELETE geçer, INSERT geçer. `REVOKE` seçilmez (uygulama rolü tablo sahibi olabilir, tetikleyici rolden bağımsız) |
| 6 | `BEGIN IMMEDIATE` | `dialect.py:203` (**yapıldı**); **`profiles.py:435` `_siki_islem` YAPILMADI** | `BEGIN IMMEDIATE` PG'de sözdizimi hatası → şifre sıfırlama 500 verir | `yazici_kilidi(..., siki=True)` kipi: kilit alınamazsa istisna (bugünkü sözleşme), `_siki_islem` buna taşınır |
| 7 | `sqlite3` istisna yakalama | `profiles.py:369` (IntegrityError), `:509` (OperationalError); `routers/auth.py:149` (IntegrityError); `routers/tools.py:1008` (`sqlite3.Error`) | `psycopg.errors.UniqueViolation`, `LockNotAvailable`, `psycopg.Error` — **PG'de SQLite istisnası hiç yakalanmaz** → yarış kaydı 500, şifre sıfırlama fail-closed `False` yerine 500 | `dialect.BUTUNLUK_HATALARI`, `KILIT_HATALARI`, `VERITABANI_HATALARI` demetleri (iki motorun istisnalarını birlikte içerir); 4 yakalama noktası bunları kullanır |
| 8 | `PRAGMA` | `baglanti.py:33,35,41` (SQLite dalı kalır); `dialect.py:222` (yapıldı); `retention.py:106` `integrity_check`; `sema_kimlik.py:231,246,252`; `sema_ek.py:30`; `sema_tablolar.py:11,331` | Gerekmez / `information_schema` | Son beşi yalnız `_ensure_db` göç yolu → PG'de **ölü yol**; statik test izin listesine alınır. `integrity_check` PG'de çağrılmaz |
| 9 | `sqlite_master`, dosya denetimi | `readiness.py:44` (`Path.is_file`), `:48` (`sqlite3.connect`), `:51` | `to_regclass('alembic_version')`, bağlantı `dialect` üzerinden | `readiness._check_database` PG dalı; üretimde head ≠ DB revizyonu → hazır değil (bugünkü sözleşme) |
| 10 | SQLite yedeği | `retention.py:109-160` (`sqlite_yedek_al`, günlük görev) | PG'de anlamsız | PG kipinde görev **başlamaz**; yerine 42-6 `pg_dump` + geri yükleme testi |
| 11 | Tarih | `beta_admin.py:40,104,107` `substr(tarih,1,10)` (PG'de aynı); `DEFAULT CURRENT_TIMESTAMP` TEXT sütunda `core.py:113`, `sema_tablolar.py:110,111,142` | PG `timestamptz→text` biçimi farklı (`2026-11-12 10:00:00.1+00`) → ISO `T` biçimli Python değerleriyle karışık sıralama | Baseline `DEFAULT to_char(now() AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI:SS')` (SQLite biçimi). Sütunlar TEXT kalır (zaman damgası tipine geçiş AYRI iş) |
| 12 | `LIKE` | `src/db/beta_admin.py:157` `metadata LIKE ?`; `src/db/retention.py:19` `NOT LIKE 'dietitian:%'` | PG `LIKE` büyük/küçük harfe duyarlı (SQLite ASCII'de duyarsız) | `src/db/retention.py:19` aynı; `beta_admin.py:157` zaten 42-4'te açık `conversation_id` sütununa taşınacak (metadata şifrelenecek) |
| 13 | `GROUP BY` katılığı | `beta_admin.py:19,42`; `consent.py:61`; `telemetry.py:52` | PG, GROUP BY dışı çıplak sütunu reddeder | `consent.py:61` okundu: uygun (alt sorguda `MAX(id)`). **Diğer üçü okunmadı** → 42-3a ilk adımı |
| 14 | Tür gevşekliği | tüm yazmalar | `psycopg` Python `bool`'u `boolean` gönderir; `INTEGER` sütuna atama hatası. TEXT'e sayı, `''` ↔ NULL farkları | `PgBaglanti` parametre çevirisi: `bool → int` (tek satır, dialect). Geri kalanı ilk tam PG koşusunun kırmızıları; her biri kök nedenle (Görev 31/40 kuralı) |
| 15 | **FK hiç uygulanmıyordu** | `PRAGMA foreign_keys` kodda **yok** (grep sıfır). FK'ler: `core.py:105` (`decision_events→clinical_decisions`), `sema_tablolar.py:143` (`interaction_logs→profiles`), `:168` (`clinical_decisions→profiles`) | PG FK'yi uygular | Yazma sırası (profil → karar → olay) ve **silme sırası** (`src/db/privacy.py:372,444`, `src/db/retention.py:54`: olay → karar → log → profil) denetlenir; yetim satır kuran testler düzeltilir. FK'ler PG'de **kalır** (güvence kazanımı) |
| 16 | Havuz kendi kendini kilitleme | `_connect()` iç içe: `get_connection(None)` çağıran bir işlev, kendi bağlantısı açıkken | SQLite'ta sınırsız bağlantı; PG'de havuz dolunca **kilitlenme** (10 istek 1'er bağlantı tutup 2.sini bekler) | Bkz. 4.6; denetim + `max_size=2` ile eşzamanlı test |
| 17 | Alembic URL | `alembic/env.py:_database_url` ham URL | `postgresql://` SQLAlchemy'de **psycopg2** arar (kurulu değil) → alembic PG'de açılmaz | `env.py` URL'yi `postgresql+psycopg://`ye normalleştirir (kapı dışı, mevcut dosya) |
| 18 | `sqlite3.Row` | `quality/nutrition.py:469` `isinstance(row, sqlite3.Row)` | PG satırı tuple → `else` dalına düşer, **aynı sonuç** | **DEĞİŞİKLİK YOK** → `src/quality/` kapısı/bağımsız inceleme tetiklenmez (isteyerek kaçınıldı) |

`json_extract`, `executescript`, `row_factory`: kodda yok (ölçüldü). İndeks erişimi tuple (`row[0]`), ad erişimi yok → `dict_row` gerekmez.

#### 4.2 Alembic baseline stratejisi — öneri: **ayrı PG ağacı, tek baseline**

Ölçülen: 21 revizyondan yalnız 0001/0003/0004/0005/0008 `dialect.name == "postgresql"` dalı taşıyor; **0007** (584 satır) SQLite tablo yeniden inşası + `PRAGMA legacy_alter_table`, **0019** `rowid`, **0011** `batch_alter_table`, 0007/0014/0015/0020/0021 çıplak `AUTOINCREMENT`. Zincir PG'de çalışmaz; çalıştırmak için 6+ revizyonu yeniden yazmak gerekir ve bu yazım, taşıyacak veri olmadığı için (0006/0007 verinin kimlik göçüdür) **hiçbir şeyi korumaz**.

| Seçenek | Karar |
|---|---|
| **A. `alembic/versions/pg/` altında yeni ağaç, `pg_0001_baseline` (öneri)** | `env.py` dialect'e göre `version_locations` seçer. Eski SQLite zinciri **dokunulmaz** (42-6'da arşivlenir/silinir). PG baseline = elle yazılı, açık SQL (`op.execute`), `_ensure_db` sonucundan **bir kez** üretilen taslak + insan incelemesi. Sonraki PG değişiklikleri `pg_0002…` |
| B. Mevcut zinciri PG'de baştan koşturmak | Elendi: yukarıdaki 6+ revizyonun yeniden yazımı, test edilecek ölü göç mantığı, 584 satırlık 0007 |
| C. Aynı zincire `0022_postgres_baseline`, `down_revision = 0021` | Elendi: 0022 öncesi 0001-0021 yine koşmak zorunda. `down_revision=None` ikinci kök → iki head, `upgrade head` belirsiz |
| D. SQLAlchemy `create_all` / autogenerate | Elendi: `target_metadata=None`, kodda ORM modeli yok (CLAUDE.md: ORM yok) |

Konum notu: kapı hook'u `alembic/versions/` ön ekini korur; `alembic/versions/pg/` bu ön eke girer (kapsam içi, `--approve --paths alembic/versions/pg/pg_0001_baseline.py` ister). Alembic `versions/`'ı özyinelemeli taramaz (varsayılan), alt klasör SQLite zincirine karışmaz — 42-3a'da `alembic heads` ile doğrulanır.
`_ensure_db()` PG kipinde **NO-OP** olur (şemanın sahibi alembic); `readiness` üretimde head denetler. "Migration parity" kuralı (CLAUDE.md) 42-6'da güncellenir: PG ağacı tek yetki; SQLite `_ensure_db` silinince parite testi PG ↔ PG baseline olur.
**Kapsam:** baseline = bugünkü `_ensure_db` şemasının PG eşi (parite anlamlı olsun). Şifreleme sütunları (42-4) ve eğitim tabloları (42-5) `pg_0002/0003` olarak gelir. Bedeli: SQLite hâlâ yaşadığı için 42-4/42-5'te her şema değişikliği **iki yerde** yazılır (`_ensure_db` + PG ağacı). Alternatif (baseline'a baştan koymak) SQLite'a hiç yazılmayan şemayı sokar ve pariteyi bozar → elendi.

#### 4.3 Şema paritesi testi (üç katman)
1. **Mevcut (kalır, 42-6'ya dek):** `tests/test_migration_parity.py` — SQLite zinciri ↔ `_ensure_db`. Dokunulmaz.
2. **Yeni, `-m postgres`:** PG baseline'ı gerçek PG'de uygula → `information_schema` + `pg_indexes` + `pg_constraint` oku; `_ensure_db` sonrası SQLite'ı `PRAGMA table_info/index_list/foreign_key_list` ile oku; **normalleştirilmiş** karşılaştır: tablo kümesi, sütun adı+sırası, nullability, tür sınıfı (`INTEGER/BIGINT→int`, `TEXT/VARCHAR→text`, `REAL/DOUBLE→float`), PK, UNIQUE (sütun kümesiyle, ad değil), CHECK ifadeleri, FK. **Belgelenmiş istisnalar:** `AUTOINCREMENT↔IDENTITY`, tetikleyici gövdesi, `DEFAULT` ifadesi. Fark = kırmızı.
3. **Statik gerileme koruması (SQLite'a özgü söz dizimi sızmasın):** `src/` altında `AUTOINCREMENT|INSERT OR |BEGIN IMMEDIATE|PRAGMA|sqlite_master|lastrowid|sqlite3\.(IntegrityError|OperationalError|Error)` arayan test; izin listesi = `dialect.py`, `baglanti.py` SQLite dalı, `sema_*.py`, `core.py`, `retention.py` SQLite yedeği, `readiness.py` SQLite dalı. Yeni sızıntı = kırmızı.

#### 4.4 Tam paketin PG'de koşturulması (Docker) ve SQLite'a özgü kalacaklar
- **Ön koşul (engelleyici):** Docker Desktop'ın bu makinede çalışması. Kapalıyken `-m postgres` testleri atlanır; "yeşil" demek için atlama sayısı ayrıca raporlanır (CLAUDE.md iş akışı (b)).
- Altyapı: oturum başı şablon DB (`alembic upgrade head` bir kez) → worker başı `CREATE DATABASE … TEMPLATE` → test başı `TRUNCATE … RESTART IDENTITY CASCADE` (tüm tablolar tek ifade) + katalog seed fixture'ı. `TRUNCATE` vs. test başı DB klonu: **ölçülecek**; hipotez TRUNCATE ~10–30 ms, klon ~50–100 ms.
- Sınıflandırma **betikle** (elle sayım yok): `scripts/pg_test_siniflandir.py` her test dosyasını A/B/C'ye ayırır, tam liste `.tmp/reports/pg_test_siniflari.csv`'ye yazılır, ekrana özet.
  - **A:** yalnız uygulama API'si → iki motorda koşar.
  - **B:** doğrudan `sqlite3.connect(db_path)` (46 dosya aday) → `tests/yardimci/db.py::db_baglan()` ile taşınır.
  - **C:** SQLite'a özgü → `@pytest.mark.sqlite_only`: `test_migration_parity.py` (zincir), WAL/`busy_timeout` testleri, `sqlite_yedek_al`/`integrity_check`, `test_dialect_42.py` SQLite yarısı, `test_db_core_bolme_32.py` (yapısal; iki motorda geçer, doğrulanacak). PG koşusunda atlanır, 42-6'da silinir.
- **Birleştirme ölçütü (42-3b):** tam paket SQLite'ta (bugünkü passed/skipped/xfailed sayısı) **ve** PG'de yeşil; PG koşusunun atlananları nedeniyle dökülür. Çıktı `-rf --tb=short` ile dosyaya (Görev 40a). Bir kez kırmızı görülen test kök neden bulunana kadar merge engeli (Görev 40b).
- `tests/safety_gate/`: DB'ye dokunup dokunmadığı **doğrulanacak**; dokunuyorsa önce/sonra aynı çıktı kanıtı, baseline `update_baseline` ile DEĞİŞMEZ.
- Kota/çift harcama testleri PG'de **gerçek eşzamanlı** iş parçacığıyla yeniden yazılır (satır/kilit davranışı SQLite'ınkinden farklı).

#### 4.5 Zero-PHI (`kalici_metadata`) ve 42-4 şifreleme ilişkisi
- `kalici_metadata` (`src/governance/events.py:302`) **Python tarafı ve DB'den bağımsız**: kapalı anahtar listesi (sayı/bool, sabit kümeli metin, süzülmüş `matched_rule_ids`/`source_types`). PG geçişi onu değiştirmez; `tests/test_zero_phi_olaylar_48.py` iki motorda koşar.
- `kpi.py` (`src/governance/kpi.py:23-87`) `decision_events`'ten şunları okur: `status`, `event_type` (zaten açık sütun) ve `metadata` içinden `blocking`, `review_required`, `evidence_found`, `denetim_turu`, `pending_review_rule_count`, `pending_review_citation_count` (hepsi sayı/bool). **`matched_rule_ids` KPI çıktısına girmiyor** (events.py yorumu + test).
- **Öneri (42-4'te uygulanır, 42-3 baseline'ı etkilemez; Samet onayı gerekir — karar K3):** `decision_events.metadata` **bölünür**: sayı/bool/sabit-küme alanları açık `metadata` sütununda kalır (KPI ve `retention` değişmez), `matched_rule_ids` (ilacı ima eden tek alan) yeni `kural_kimlikleri_enc` sütununda AES-GCM ile şifrelenir. Gerekçe: karar 1a'nın nedeni kural kimliğinin ilaç ima etmesi; sayaçlar PHI değil, şifrelenmeleri yalnız KPI'ı çözme maliyetine bağlar. Alternatif — tüm blob şifreli, KPI çözülmüş veri üzerinden hesaplanır — elendi: her KPI okumasında toplu çözme, anahtar yokken KPI'ın çökmesi, kazanım yok.
- `interaction_logs.metadata` şifrelenirken `beta_admin.py:157` `LIKE` kırılır → `conversation_id` açık sütuna taşınır (B3). `clinical_decisions.istek/final_answer`, `saved_artifacts.data_json` yalnız sütun düzeyinde; arama yüzeyleri (`account_id, target_key, artifact_type`) açık kalır (S8 tablosu).
- **PG'ye özgü yeni sızıntı yüzeyleri (zero-PHI):**
  1. `psycopg` hata metinleri sorgu ve anahtar değeri taşır (`DETAIL: Key (account_id)=(…) already exists`). `dialect` hataları **sabit metne** çevirir (42-2'de bağlantı hatası için var; `UniqueViolation`/`LockNotAvailable` için genişler); kodda hiçbir yerde `str(psycopg_hatasi)` log'a girmez — test: log yakalama + tüm psycopg istisna türleri.
  2. **Sunucu tarafı log:** PG, hata veren ifadenin parametrelerini sunucu log'una yazabilir. Dağıtım denetim listesi (42-6): `log_statement=none`, `log_min_duration_statement=-1`, `log_parameter_max_length_on_error=0`, `log_parameter_max_length=0`; sağlayıcı bu ayarları kısıtlıyorsa **teklif aşamasında** öğrenilir (Samet'ten gerekenler, madde 4).
  3. `pg_stat_statements` normalize eder (parametre yok); açılırsa sorun değil, ama `auto_explain` kapalı kalmalı.

#### 4.6 `lock_timeout` ve havuz ayarları
- **Kilit:** `pg_advisory_xact_lock` bekleme süresizdir; Görev 55'in SQLite sözleşmesi (süre dolunca `VeritabaniMesgul` → 503) PG'de de geçerli olmalı. Tasarım: `SET LOCAL lock_timeout = <CUREMENU_DB_TIMEOUT ms>` ardından `pg_advisory_xact_lock`; `LockNotAvailable` (SQLSTATE 55P03) → `VeritabaniMesgul`. **Varsayım (doğrulanacak):** `lock_timeout`'un danışma (advisory) kilidi beklemesini de kestiği. Kesmiyorsa yedek tasarım: `pg_try_advisory_xact_lock` + 25 ms aralıklı döngü, toplam süre aşılınca `VeritabaniMesgul`. Test (`-m postgres`): bağlantı A kilidi tutar, B `timeout + ε` içinde `VeritabaniMesgul` alır; A bırakınca B geçer.
- **Kilit kapsamı (karar K2):** 42-2 tek genel anahtar kullanıyor (`GENEL_YAZICI_KILIDI`, SQLite `BEGIN IMMEDIATE` paritesi). PG'de bu yalnız kilidi alan 5 çağıranı (billing 198/281/329, tokens 39, şifre sıfırlama) birbirine karşı seri yapar; SQLite'ta ise **her** yazıcı bloklanıyordu. İki risk: (a) genel kilit gereksiz seri hale getirir; (b) kota satırlarına kilitsiz yazan başka bir yol varsa PG'de çift harcama açılır (SQLite onu `BEGIN IMMEDIATE` ile örtüyordu). **Öneri:** kaynak başına anahtar (`hashtextextended('kota:'||account_id, 0)`), ve 42-3a'da `user_quotas/users_premium/sifre_sifirlama/revoked_refresh_tokens` yazarlarının **tamamı** kilit altında mı denetlenir; değilse o yazma `SELECT … FOR UPDATE` ya da koşullu `UPDATE … RETURNING` alır. Elenen: genel kilidi sonsuza dek tutmak (basit ama ölçeklenmez, denetim gerektirmez — bu yüzden bir kez denetleyip ince kilide geçmek daha ucuz).
- **Oturum zaman aşımları** (havuz `configure`/`options` ile): `statement_timeout` (öneri 30 s), `idle_in_transaction_session_timeout` (öneri 60 s; unutulan işlem kilit tutmasın), `lock_timeout` yukarıdaki. Değerler `config.py` ayarı; sabit sayılar 42-3a'da ölçümle kesinleşir.
- **Havuz:** `min 2 / max 10` (42-2 varsayılanı). Formül: `işçi_sayısı × max_size ≤ 0,8 × (sağlayıcı max_connections − 10)`. 2 işçide 20 bağlantı. Eklenecekler: `max_lifetime` (~30 dk; sağlayıcı yük devretmesi/NAT zaman aşımı), `max_idle`, `check=ConnectionPool.check_connection` (getconn'da ölü bağlantı süzme), `reconnect_timeout`. `PoolTimeout` → `VeritabaniMesgul` (503), 500 DEĞİL.
- **Kendi kendini kilitleme (madde 16):** istek `Depends(get_db)` ile 1 bağlantı tutarken yardımcı işlev `conn` almayıp kendi bağlantısını açarsa, havuz dolunca tüm istekler ikinci bağlantıyı bekler. 42-3a: `_connect()` çağıranlarını tara (iç içe açanlar listelenir), düzelt ya da `conn` geçir; test: `max_size=2`, 6 eşzamanlı istek, 10 s içinde bitmeli.
- TLS: üretimde `verify-full/verify-ca` zaten `config.py:292` ile zorunlu; sağlayıcı CA zinciri `CUREMENU_DB_SSLROOTCERT`.

#### 4.7 Sürüm sabitleme (Görev 57 borcu)
- Ölçülen: `requirements.txt:29` `psycopg[binary,pool]>=3.2` (alt sınır), `constraints.txt` içinde **psycopg ailesi yok**; kurulu: `psycopg 3.2.3`, `psycopg-binary 3.2.3`, `psycopg-pool 3.3.3`. `SQLAlchemy==2.0.51` ve `alembic==1.18.5` zaten sabit.
- Plan: `constraints.txt`'e `psycopg==`, `psycopg-binary==`, `psycopg-pool==` eklenir (`constraints.txt` kapı listesinde değil; `requirements.txt` gated, dokunulursa `--approve --paths requirements.txt`). `psycopg` ile `psycopg-binary` **aynı** sürümde olmalı (ikili tekerlek sürüme kenetli). Hangi sürüm: 42-3a'nın ilk adımında `pip index versions` + OSV/CVE taraması; güncel kararlıya çıkmak gerekiyorsa Görev 57 deseniyle **ayrı tur** (yükselt → paket → sabitle), 42-3'ün diğer işine karıştırılmaz.
- `psycopg2` kurulmaz (alembic URL'si `+psycopg` ile sürücüyü açıkça seçer). `DEPENDENCY_SECURITY` gerekçe tablosuna psycopg-binary (paketli libpq/OpenSSL güncelleme sorumluluğu: tekerlek yükseltmesiyle gelir) satırı eklenir.

#### 4.8 Kapı yolları (tam liste)
**Kapıdan geçmesi gereken (kurucu `--approve`, dizin/dosya yolu, glob değil):**
| Yol | Neden | Alt görev |
|---|---|---|
| `alembic/versions/pg/pg_0001_baseline.py` | yeni dosya, `alembic/versions/` ön eki | 42-3a |
| `requirements.txt` | yalnız sürüm sabitleme gerekirse (şu an `>=3.2`; `constraints.txt` kapı dışı) | 42-3a (koşullu) |
| `src/database.py` | **dokunulmaz** (cephe) | — |

**Kapı dışı, mevcut dosya düzenlemeleri:** `src/db/dialect.py`, `src/db/baglanti.py`, `src/db/profiles.py` (`_siki_islem`, 369/509), `src/db/clinical.py` (38), `src/db/tokens.py` (46), `src/db/budget.py` (37), `src/db/consent.py` (47), `src/db/core.py` (`_ensure_db` PG'de NO-OP), `src/routers/auth.py` (149), `src/routers/tools.py` (1008), `src/readiness.py`, `src/retention.py`, `src/config.py`, `alembic/env.py`, `constraints.txt`, `tests/**`, `scripts/**`, `docs/**`.
**Bilerek DOKUNULMAYAN korumalı yollar:** `src/quality/**` (madde 18: `nutrition.py:469` değişmez), `src/rules/**`, klinik `data/**`, `src/graph.py`. Bu yüzden 42-3 için bağımsız inceleme alt ajanı **zorunlu değil** (CLAUDE.md Orkestrasyon madde 2 yalnız bu yollara dokunan görevlerde). Yine de `profiles.py` şifre sıfırlama kilidi ve `tokens.py` kota yolu güvenlik-kritik olduğundan, **tek odaklı** `silent-failure-hunter` turu 42-3a sonunda önerilir (kural 47-c: yalnız rapor).
**Yeni `src/` dosyası PLANLANMIYOR** (hata demetleri ve kilit kipi `dialect.py` içinde) → `src/` yeni-dosya kapısı açılmaz.

### 5. Elenen alternatifler (özet)
| Alternatif | Neden elendi |
|---|---|
| SQLAlchemy Core/ORM'e geçmek | CLAUDE.md "No ORM"; ~50 dosyada sorgu yeniden yazımı; Alembic dışında `src/`'ye SQLAlchemy sokar |
| Çift lehçe sonsuza dek | 42-1 kararı; her SQLite'a özgü satır iki kez yazılır, test yüzeyi iki katı (SQLite 42-6'da silinir) |
| Mevcut Alembic zincirini PG'de koşturmak | 4.2: 6+ revizyonun yeniden yazımı, taşıyacak veri yok |
| Genel yazıcı kilidini kalıcı bırakmak | 4.6: gereksiz seri; kilitsiz yazarlar PG'de sessiz çift harcama açar — ince kilit + denetim daha ucuz |
| Test başına tam DB klonu | Hipotez: TRUNCATE'ten yavaş (ölçülecek); TRUNCATE tercih, ölçüm tersini gösterirse klon |
| Zaman damgasını `timestamptz`'e çevirmek | Bu görevin işi değil; sorgu/Python `isoformat()` sözleşmesini bozar, AYRI iş |

### 6. Dezavantajlar (ne pahasına)
- SQLite ile PG'nin aynı anda yaşadığı 42-3…42-6 arası şema değişiklikleri iki yerde yazılır.
- Tam paket PG koşusu ek ~13–16 dk (tahmin); merge öncesi iki tam koşu (SQLite + PG).
- FK'ler ilk kez uygulanacak: eski testlerde yetim satır kuran fixture'lar kırmızı verecek; bunlar **gerçek veri modelinin ihlalleri** olabilir, düzeltmek zaman alır.
- PG ayrıntıları (lock_timeout–advisory, `to_char` DEFAULT) bu makinede Docker kapalı olduğundan **doğrulanmadı**; yanlış çıkarsa 42-3a'da küçük yeniden tasarım payı var.
- Çalışan beta yok → Render beta kullanıcıları yeniden kayıt olur (Samet'in kararı; iletişim sorumluluğu Samet'te).

### 7. Güvenlik etkisi
- **Altı değişmez (`food_constraints.py`):** etkilenmez; `src/quality/**` ve `src/rules/**` dokunulmaz (madde 18).
- **Zero-PHI:** yeni yüzey = psycopg hata metni ve sunucu log'u (4.5); ikisi için test ve dağıtım maddesi var. Bağlantı dizesi log'a girmez (42-2 kuralı sürer).
- **Fail-closed:** (a) `_siki_islem` PG'de sözdizimi hatası verip şifre sıfırlamada 500 üretirdi → kilit kipiyle `False` (kod yanmaz) korunur; (b) kota yolunda kilit alınamazsa `VeritabaniMesgul` (503), kilitsiz devam YOK; (c) `PoolTimeout` 503, 500 değil; (d) GENERATE→CHECK→REPAIR→422 hattına dokunulmaz.
- **Rıza kaydı (`consent_records`):** UPDATE tetikleyicisi PG'de yeniden kurulur, DELETE serbest kalır (hesap silme); test zorunlu.
- **Ürün değişmezi (kullanıcı sayı girmez):** etkilenmez.

### 8. Karar noktaları (Samet onayı)
| # | Karar | Önerim |
|---|---|---|
| K1 | Alembic: `alembic/versions/pg/` ayrı ağaç + tek baseline | **ONAYLANDI (Samet, 12 Kas 2026)** |
| K2 | Yazıcı kilidi kaynak başına (hesap bazlı) + yazar denetimi | **ONAYLANDI (12 Kas 2026)**; yazar denetimi yine şart, kilitsiz yazar bulunursa o yazma `FOR UPDATE`/koşullu `UPDATE … RETURNING` alır |
| K3 | `decision_events.metadata` bölünür (sayaçlar açık, `matched_rule_ids` şifreli) | **ONAYLANDI (12 Kas 2026) — karar 1a'nın DARALTILMIŞ yorumu olarak.** Karar 1a ("`decision_events.metadata` şifrelensin") şöyle okunur: metadata'nın PHI/ilaç ima eden kısmı (`matched_rule_ids`) şifrelenir; sayı/bool/sabit-küme alanları açık kalır (KPI ve saklama değişmez). Uygulama 42-4'te |
| K4 | 42-3 baseline = bugünkü şemanın eşi; şifre/eğitim sütunları sonraki PG revizyonları | **ONAYLANDI (12 Kas 2026)** |
| K5 | Docker Desktop bu makinede açılır (42-3a'nın PG adımları için engelleyici) | **Bekliyor.** Not: FK adımı (aşağıda) SQLite'ta koşar, Docker gerektirmez |

**Ek karar (Samet, 12 Kas 2026): 42-3a'nın İLK adımı PG değil, SQLite'ta FK'dir.** `PRAGMA foreign_keys=ON` SQLite bağlantısında açılır (`baglanti.py::_sqlite_baglan`), tam paket koşulur, kırılan fixture/kod yolları düzeltilir. Amaç: madde 15'teki FK kırmızılarını PG'den ÖNCE, ucuz ortamda yakalamak. Kurallar: (a) her kırmızı kök nedenle düzeltilir; testi gevşetmek ya da FK'yi kapatmak çözüm sayılmaz (yetim satır gerçek bir veri modeli ihlaliyse kod düzeltilir); (b) `PRAGMA foreign_keys` bağlantı başınadır, `_ensure_db`'nin tablo yeniden inşa göçleri (`sema_kimlik.py:246-252`, `sema_tablolar.py:331-339` DROP/RENAME) FK açıkken kırılabilir → o göç yolunda bağlantı geçici olarak FK kapalı çalışır (SQLite belgesinin önerdiği desen) ve bu istisna testle sabitlenir; (c) silme sırası (`src/db/privacy.py:372,444`, `src/db/retention.py:54`) FK altında doğrulanır; (d) çıktı `-rf --tb=short` ile dosyaya, kırmızı listesi `.tmp/reports/fk_kirmizilari.txt`; (e) FK açık hâliyle tam paket yeşil olmadan 42-3a'nın PG adımlarına geçilmez.

### 9. İş bölümü güncellemesi (42-2 sonrası)

| Alt görev | İçerik | Tahmin |
|---|---|---|
| **42-3a** | **(0) SQLite'ta `PRAGMA foreign_keys=ON` + kırılan fixture/kod yollarının düzeltilmesi (Docker gerekmez; tam paket FK açıkken yeşil olmadan (1)'e geçilmez).** (1) Docker doğrulaması + hipotez testleri (lock_timeout–advisory, `to_char` DEFAULT, `ON CONFLICT`, bool→int); sorgu uyumu envanteri uygulaması (madde 1-3, 6-7, 13-17); `_siki_islem` kilit kipi; hata demetleri; `env.py` URL; `_ensure_db` PG'de NO-OP; `pg_0001_baseline`; parite katmanları 2-3; psycopg sürüm sabitleme; havuz ayarları + kendi-kendini-kilitleme denetimi; `silent-failure-hunter` turu | 4–5 gün |
| **42-3b** | Test sınıflandırma betiği (A/B/C), `db_baglan` yardımcı, şablon DB + TRUNCATE altyapısı, B sınıfının taşınması, tam paket PG'de yeşil (+ SQLite aynı sayılarla), FK yetim fixture düzeltmeleri, süre ölçümü | 3–4 gün |
| 42-4 | Şifreleme (karar K3 ile) — `pg_0002` + `_ensure_db` eşi; `kural_kimlikleri_enc`, `conversation_id` açık sütun | 3–4 gün (değişmedi) |
| 42-5 | Eğitim verisi — `pg_0003`; `riza-saglik-v2` artık "yeni DB'de ilk sürüm" (sürüm tuzağı yok) | 3–4 gün (değişmedi) |
| 42-6 | `pg_dump` yedeği + geri yükleme testi, dağıtım dokümanı (PG sunucu log ayarları dahil), `render.yaml` ve `docs/operasyon/render_kullanici_sayimi.md` **arşiv/silme**, SQLite modu + `_ensure_db` DDL + zincir + C sınıfı testlerin silinmesi, "Migration parity" kuralının güncellenmesi, README hooksPath notu | 2–3 gün (+1: silme işi) |

Toplam ≈ **16–21 iş günü** (önceki 13–17; fark: 42-3'ün ikiye bölünmesi ve FK/havuz/kilit denetimi). Hepsi tek oturum, sıralı, her yeşil adım commit; tam paket görev başına bir kez (PG için ayrıca bir kez).

### 10. Riskler ve geri dönüş
1. **Sessiz çift harcama (kota):** kilitsiz yazar kalırsa. Önlem: 4.6 yazar denetimi + gerçek eşzamanlı PG testi. Geri dönüş: genel kilide dönüş (tek satır).
2. **Rıza trigger'ı eksik kurulursa** rıza geçmişi değişebilir. Önlem: baseline testi UPDATE'i reddeder.
3. **FK'lerin açığa çıkardığı eski hatalar:** kapsam şişebilir; çözüm tek tek, "tek başına geçiyor" gerekçesi yok (Görev 31/40).
4. **Havuz kilitlenmesi** canlıda 503 fırtınası. Önlem: denetim + `max_size=2` testi + `PoolTimeout→503`.
5. **Docker/PG ortamı yok** → plan doğrulanamaz. K5 zorunlu.
6. **Sağlayıcı PG sürümü / log ayarı kısıtı** (>=13 kısıtı ve 4.5-2). Önlem: teklifte sor.
7. **Geri dönüş:** bu görev yalnız kod ekler; SQLite yolu 42-6'ya dek çalışır durumda kalır. `CUREMENU_DATABASE_URL` boşaltılırsa uygulama SQLite'a döner. Üretimde tek yönlü adım yalnız 42-6 (SQLite silme) — o adımdan önce PG'de tam paket + yedek geri yükleme testi yeşil olmalı.

**DUR.** Bu planda kod/şema/bağımlılık değişikliği YOK; K1–K4 onaylandı (12 Kas 2026), K5 ve "Mantığı anladım, kodu yaz" cümlesi beklenir; sonra 42-3a başlar (ilk adım SQLite FK=ON, kapı gerektirmez; baseline dosyası için kapı) (kapı: `--approve --paths alembic/versions/pg/pg_0001_baseline.py`).
