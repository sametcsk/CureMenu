# Görev 42-1 — PostgreSQL + şifreleme + eğitim verisi: PLAN (kod yok)

Dal: `gorev42-postgres-plan` · Tarih: 30 Eki 2026 · Durum: **KARARLAR İŞLENDİ (Samet, 30 Eki 2026) — 42-2 diyagram onayı bekliyor** (mentor-architect kapısı; `src/db/*`, `requirements.txt`, yeni `src/` dosyaları, alembic revizyonları kapı kapsamında).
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
- **KARAR: canlı DB sayımı, 42-2'den ÖNCE ve DURDURUCU.** Salt-okunur komut `docs/operasyon/render_kullanici_sayimi.md` içinde (yalnız tablo başına `count(*)`, hiçbir değer/ad/id basmaz; bağlantı `mode=ro` URI). Samet Render Shell'de çalıştırır. **Herhangi bir kullanıcı tablosu 0'dan büyükse plan DURUR** (veri taşıma + rıza sürümü yeniden tasarlanır).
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
- **Sürüm tuzağı (önemli):** v2 yayımlanınca "en yüksek sürüm güncel; eski sürümle verilen rıza geçersizleşir" (`legal.py`/`consent.py`) → mevcut tüm kullanıcılar `saglik` rızasını yeniden vermek zorunda kalır. Gerçek kullanıcı yokken kabul edilebilir; **varsa** v2 yerine yalnız `model_gelistirme` için ayrı belge türü (`riza-model-gelistirme-v1`) daha az yıkıcı. **KARAR 6: `riza-saglik-v2`** (aynı ekran, ayrı boş kutu; v2 metnine şifreleme iddia sınırı cümlesi — B2 — aynen girer, "sağlayıcı okuyamaz" YOK). **Ön koşul: Render sayım sonucu 0 olmalı** (aşağı, A4); teknik olarak ayrı satır olduğundan her iki yol aynı tabloyu kullanır → karar sonradan geri alınabilir.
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
| + | Render sayımı 0 değilse plan DURUR |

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

**DUR.** Bu planda kod/şema/bağımlılık değişikliği YOK; mentor-architect onayından sonra 42-2 başlar.
