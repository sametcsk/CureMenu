# CureMenu (HealMenu) — Handoff Context

## GÜNCEL DURUM (2 Ekim 2026)

**28 Eylül–2 Ekim arası (`git log` ile, 27 Eylül 12:00'den sonra 51 commit; hepsi `main`'de):**
- **Görev 2 (30 Eylül):** öğün durumu (4 değer) + deterministik kalori hesabı v2 + diyetisyen onayı (`eb8adde`); öğün kaydı haftalık plana, profil kalori formu (`51d09b2`); hesap silme/dışa aktarma `meal_status` kapsar (`3c1568c`); `QUOTA_BYPASS` test anahtarı, varsayılan kapalı (`e052fb4`); CLAUDE.md'ye frontend/ Görev 2 istisnası (`5400c31`). Frontend düzeltmeleri: bütçe konum metni 400'e düşmez (`a1d4f34`), haftalık plan 429 mesajı (`bfa77fd`).
- **Paket A, KVKK/gizlilik (1 Ekim, merge `abfd90c`):** Profilim > Gizlilik ve verilerim, veri indir + hesap sil (`309d816`); tablo sınıflandırma kaydı (`88e8afa`); diyetisyen yanıtları rıza kapsamı izin listesinden kurulur, telefon sızıntısı kapandı (`2decdd2`); Türkçe silme onayı, analitik silme bayraktan bağımsız (`59b4903`); alembic 0011 idempotent + `_ensure_db`→upgrade parity testi (`ed93aae`).
- **Paket B, ana akış (1 Ekim, merge `3d52539`):** alternatif öğün sunucuda kalıcı, yeniden denetim (`cd02035`); Hedefim kartı, engelli gruplarda sayı yok, günlük takip kartı kaldırıldı (`07cf99d`); haftalık uyum özeti (`06e0483`); öğün değişiminin tek yolu, CureBot da güvenlik denetiminden geçer (`b7c6ea1`).
- **Paket C, ayrıntı aşağıda.**
- **Hâlâ 27 Eylül bölümünde olan G4b → G8 sırası bu günlerde ilerlemedi:** commit geçmişinde G4b/G4c yok.

- **Paket C main'de:** merge `94c7543` — tek öğün değişim yolu, tarif kaynağı etiketi (uzman onaylı / yapay zekâ), kota mesajı, E2E 30/30, geliştirici araçları, doğrulanmış tarifte de ilaç-besin denetimi (`7513679`), öğün detayında ilaç uyarısı (`3aa036b`).
- **Görev 8b:** `.claude/worktrees/` `.gitignore`'a eklendi (`9e2d864`). Dal `main`, ağaç temiz, `origin/main`'in 33 commit önünde; push yapılmadı.
- **Açık teknik borç** (`.tmp/reports/gunluk_rapor.md`, 2 Ekim): `_check_tool_output_safety` ve `plan_ogun_degisimini_uygula` router içinde; ortak modüle taşınacak (Faz 2, mimari kapı kararı). `test_menu_scan_stores_preview_by_uid_not_base64` aralıklı kırılıyor.
- **Bu bölümdeki test sayısı yok:** Paket C sonrası tam paket bu belgede ölçülmedi; aşağıdaki 27 Eylül sayıları o tarihe aittir. Çekirdek dondurma planı (G4b → G8) sırası aşağıda geçerliliğini korur mu, kurucu teyit etmeli.

## DEVAM NOKTASI (27 Eylül gece)

Oturum haftalık limit nedeniyle **1 Ekim'e kadar** kapalı. Plan: `docs/plan/cekirdek_dondurma.md`, günlük: `.tmp/reports/gunluk_rapor.md`. Dal `claude/happy-einstein-ldw5yr`, main'e fast-forward edildi.

**Bitenler (çekirdek dondurma planı):**
- G0 küçük düzeltmeler: hook temiz ağaç, eol=lf, test ağ kilidi (`9927a72`).
- G1 P0-3b alias öneri hattı `scripts/catalog_pipeline/` (`8d161c8`).
- B1–B8 kurucu kararları: susam/soya/hardal/kereviz, fıstık üst kümesi, menü fail-closed, sohbet sayı kaydetmez (`a161e73`…`86faa70`).
- G2.5 prompt denetimi: denetmen fail-closed, LLM klinik sayı üretmez (`6b97461`, `b6dcad0`, `124e190`).
- G3 T3-F2: LLM'e teşhis değil kısıt özeti gider, 9 akış (`fa749d8`).
- Güvenlik çekirdeği 2: 14 alerjenin hepsi kurala bağlı, fıstık ezmesi P0 kapandı (`9b685b0`, `ce1ea22`).
- G4a yapısal çıktı altyapısı + menü JSON sözleşmesi + hâl ekleri (`5776ff9`).
- G4a-ek yemek adı → alerjen tablosu (Kaçın/teyit), registry v17, Gemini düz şema düzeltmesi (`50ae485`). Paket: `2056 passed, 2 skipped, 31 warnings in 511.79s (0:08:31)`.

**Sıradaki (sıra bağlayıcı), hedef 10 Ekim 2026 — `core-freeze-2026-10-10`:**
1. **G4b:** supervisor, haftalık plan, buzdolabı ve kalan elle JSON ayrıştıran yollar `response_schema`'ya taşınır. Yollar: `src/nodes.py:167/765/1156`, `src/routers/tools.py:235` (`_parse_json_model`, 5 çağıran) `:1175` `:1429`, `src/curebot_intent.py:606`. Yeni şema eklenince gerçek Gemini ile elle doğrula (düz şema, 1–2 çağrı).
2. **G4c:** CureBot `makro_ekle` için şemalı malzeme çıkarımı + deterministik USDA, CureBot serbest yanıt sayı temizliği. Yeni modül gerekirse **mimari kapı: önce mentor-architect, sonra kurucudan `python .claude/hooks/architecture_gate.py --approve --paths <yol> --reason "..."` iste.**
3. **G5** iddia yumuşatma → **G6** QR fotoğraftan okuma (yeni bağımlılık = kapı) → **G7** promptfoo yaşayan eval (yeni araç = kapı) → **G8** dondurma, tag.

**Bekleyen kurucu kararları:**
- Web sitesi kararları: `docs/design/web_sitesi.md`.
- Denetim yeniden denemede geçse de eski "blocked" olayı genel uyarı gösteriyor (günlük, G2.5).
- T3-F2 kalanları: §11.4-28.
- Kararsız test: `test_menu_scan_stores_preview_by_uid_not_base64`.

**Bekleyen diyetisyen kararları:**
- `scripts/catalog_pipeline/tohum.py` `DIYETISYEN_SORULARI` (24 soru). Paket: `.tmp/catalog_proposals/diyetisyen_paketi.csv`. İçerik: yemek adı tablosu, laktoz grubu, "yumurtasız X" öneki, sülfit/yumuşakça/fıstık daraltmaları.
- Hastalık kuralları ve LLM kategori etiketleri.

**Kurucu kararı 27.09 gece:** "mantı" kesin listede kalır; üretilen metinde "mantıklı" fazla engellemesi kabul edildi. Sağ sınır deseni borç listesinde (§11.4-28, "G4 yapısal çıktı" maddesinin altında).

**Sürüm:** v4 (Master) · **Son doğrulama:** 25 Eylül 2026
**Baz commit:** `c33f959`
**Test paketi — pytest'in bastığı ham son satır:**

```
1156 passed, 1 skipped, 31 warnings in 327.21s (0:05:27)
```

**Amaç:** Projeye sıfırdan giren bir akıl hocası modelin (Claude Opus 5.5 / Gemini), kıdemli bir yazılım mimarının veya devralan bir mühendisin; mimariyi, klinik güvenlik doktrinini, besin hesaplama motorunu, geliştirme cephaneliğini, tamamlanmış operasyonları, **açık kalan yalanları** ve önümüzdeki problemleri **tek okumada** eksiksiz kavraması.

> **Bu dokümanın kardinal kuralı:** Buradaki her teknik iddia, diskteki fiziksel dosya okunarak, canlı veritabanı sorgulanarak veya `git log` ile doğrulanmıştır. Henüz inşa edilmemiş hedefler **[PLANLANMIŞ]**, şeması var ama verisi taşınmamış olanlar **[ŞEMA VAR, VERİ YOK]** etiketi taşır. **Yapılan ile planlanan arasındaki bu ayrımı korumak, bu dokümanın en önemli kuralıdır.** Bir iddiayı doğrulayamıyorsan yazma; asla tahmin etme.
>
> **v4'ün kendi öz eleştirisi:** Bu dosyanın bir önceki hali (aynı şekilde "v4" etiketliydi, 23 Eylül) **doğrulanmamış üç iddia** içeriyordu — malzeme sayısı (204 → gerçek 331), çekirdek gıda sayısı (60+ → gerçek 7793) ve en ciddisi, klinik provenans ayrımının "CANLI" olduğu iddiası (gerçekte yalnızca şema; veri hiç taşınmadı, bkz. §5.6). Bu sürüm o üç iddiayı düzeltir. Aynı hatanın tekrarlanmaması için §12 "Operasyonel Dersler" yazılmıştır.

---

## 0. Belge Kimliği ve v3 → v4 Deltası

`CLAUDE.md` (otomatik yüklenen proje talimatı) **bu dosyaya işaret eder.** Bu, tek otoriter bağlam kaynağıdır.

**20 Eylül (v3) sürümünden bu yana gerçekleşen değişimler — doğrulanmış hali:**

| v3'teki durum (20 Eylül) | v4'teki gerçek (24 Eylül, doğrulandı) |
|---|---|
| 927 test toplanıyor | **1156 passed, 1 skipped** (87 test dosyası, 0 failed, 31 warning — 25 Eylül) |
| 18 tablo, 7 migration | **19 ürün tablosu + `alembic_version`, 9 migration** (0008 `core_foods` & provenans şeması, 0009 `besin_detay_json`) |
| Tarif makroları LLM tahmini (deterministik motor yok) | **Deterministik USDA SR Legacy Besin Motoru (Faz 1-4) kodu TAMAM:** `core_foods` tablosu (7793 gıda), `measurements.py` (503 satır) iki adımlı ölçü dönüştürücü, `ingredient_nutrition_map.json` (**390 malzeme**), `src/quality/nutrition.py` (647 satır), `scripts/backfill_recipe_macros.py` |
| Tariflerde fail-closed besin garantisi yok | **Sıfır Tahmin / Fail-Closed Kuralı CANLI:** ölçülemeyen ("yeteri kadar tuz") veya belirsiz porsiyonlu ("4-6 porsiyon", `None`) tariflerde asla 0/1 varsayılmaz |
| Atıf (`icerik_kaynagi`) ile onay (`onaylayan_uzman`) karışıktı | **[ŞEMA VAR, VERİ YOK]** — 0008 kolonları açtı, **veri hiç taşınmadı.** 146/146 tarifte TikTok URL'si hâlâ `besin_kaynagi` içinde, `icerik_kaynagi = ''`, `onaylayan_uzman = 'Dyt. Emin Ölçekçi'`. Ayrıntı: §5.6 |
| 6 Güvenlik/Mimari Açığı (denetim bulguları) | **6 sorun TDD ile düzeltildi ve commit'lendi** — commit hash'leriyle birlikte §6 |
| 146 tarifin besin durumu bilinmiyordu | **Canlı tarama yapıldı:** 30 tam USDA · 116 kısmi · 313 bloker geçişi. Ayrıntı: §5.5 |
| Frontend tek yığın (`frontend/`, vanilla) | **İkinci repo açıldı:** `curemenu-frontend` monorepo (Next.js + Expo + design-tokens), tek commit, bilinçli boş iskelet. Ayrıntı: §9 |

---

## 1. Proje Kimliği ve Bootstrapping Vizyonu

### 1.1 Ne yapıyoruz

CureMenu, Türkçe konuşan kullanıcılar için **yapay zekâ destekli kişiselleştirilmiş beslenme karar destek sistemi**dir.

**Kritik sınır:** Bu bir **karar destek** sistemidir — **teşhis, tedavi ya da doz tavsiyesi değildir.** Bu sınır kozmetik değil, mimarinin içine gömülüdür: `src/messages.py` içindeki tıbbi sorumluluk reddi kaldırılamaz, `src/quality/food_constraints.py` (241 satır) içindeki 6 değişmez kural hastalık isimlerinin yasaklı gıdaya dönüşmesini **deterministik olarak** engeller.

### 1.2 Kim yapıyor

- **Kurucu (Founder):** Samet — tek kişilik kurucu; ekonometri öğrencisi. CureMenu ticari bir girişimdir.
- **Çalışma modeli:** Kurucu + Claude Code (uygulama) + dış danışman model (mimari akıl hocalığı).

> **Düzeltme (25 Eylül 2026):** Bu belgenin önceki sürümü projeyi "Ankara Hacı Bayram
> Veli Üniversitesi, Ekonometri, bitirme projesi" olarak tanımlıyordu. Bu **yanlıştır**.
> Kurucunun öğrencilik durumu bir bağlamdır, projenin kimliği değil: CureMenu bir
> ödev/bitirme çalışması değil, ticari bir girişimdir. Mimari kararlar buna göre
> okunmalıdır — "teslim tarihi" değil, "altı ay sonra tek kişinin bakabilmesi" ölçüttür.

Bu tek kişilik olma durumu bir kısıt değil, **mimari bir girdi**dir: her karar, altı ay sonra tek bir insanın bakımını sürdürebileceği kadar basit olmak zorundadır. `karpathy-minimalism` kuralı tam olarak bunu korur.

### 1.3 Bootstrapping doktrini — vizyonun ekonomik omurgası

Proje **hibe, yatırım veya dış fon olmadan** ayakta kalacak şekilde tasarlanmıştır. "En ucuz çalışan çözüm" bir slogan değil, kod seviyesinde uygulanan bir kısıttır:

| Karar | Elenen pahalı alternatif | Gerekçe |
|---|---|---|
| Yerel embedding (`sentence-transformers`) | OpenAI/Cohere embedding API | Embedding maliyeti **$0** |
| Gemini **Flash-Lite** varsayılan model | Pro/Ultra sınıfı model | Token başı maliyet minimumu |
| Raw **SQLite (WAL)** | Managed Postgres / RDS | Aylık $0 altyapı; tek instance yeter |
| **Yerel ChromaDB** (disk persistansı) | Pinecone / Weaviate Cloud | Vektör DB maliyeti $0 |
| **Faz 1 frontend dondurulmuş** (vanilla ES6, CDN-pinned, build step yok) | React SPA + build pipeline | Sıfır build altyapısı, sıfır CI maliyeti |
| **Eşzamanlılık SQLite içinde çözüldü** | Redis kilidi / Postgres advisory lock | Yeni servis yok, yeni fatura yok — bkz. §7 |
| Token/maliyet telemetrisi (`scripts/cost_report.py`) | — | Birim ekonomiyi ölçmeden ölçekleme yok |
| **USDA SR Legacy deterministik motor** | LLM ile makro tahmini | Sıfır LLM API maliyeti, deterministik matematiksel kesinlik |

**Sonuç:** Sistemin marjinal kullanıcı maliyeti neredeyse yalnızca Gemini token maliyetidir ve bu maliyet **ölçülmektedir**.

### 1.4 Ürün doktrini — üç cümle

1. **Karar desteği ≠ teşhis/tedavi/doz.** Bu, pazarlama tercihi değil **hukuki sınır**dır; mimariye gömülüdür.
2. **Deterministik olan LLM'e devredilmez.** Yasaklama, alerji çözümü, kısıt provenance'ı ve besin makro hesaplaması — hepsi Python'dur. LLM yalnızca *önerir*; *izin veren ve hesaplayan* deterministik katmandır.
3. **Şüphede kal — kapat.** Güvensizlik veya belirsizlik, sessiz başarıya değil **açık başarısızlığa** (422 + Türkçe güvenli mesaj) gider.

### 1.5 Pazara çıkış — iki kanal

**Kanal A — B2C mobil abonelik (öncelikli):**
Kullanıcı kendi profilini (hastalık, alerji, ilaç, hedef) girer; haftalık plan, doğrulanmış tarif önerisi, market listesi, menü fotoğrafı tarama ve buzdolabı tarama özelliklerini kullanır.
**Durum:** Özelliklerin tamamı **çalışıyor**. Kota ve tier altyapısı (`users_premium`, `user_quotas`, `config/tiers.json`) **canlı ve eşzamanlılık korumalı**. **Ödeme sağlayıcı entegrasyonu (iyzico) kodlanmadı** — [PLANLANMIŞ]. Şemada `iyzico_*_ref` alanları hazır bekliyor.

**Kanal B — B2B diyetisyen SaaS paneli:**
Diyetisyen kendi danışanlarını (rızaya dayalı) yönetir, uzman kurallarını sisteme enjekte eder, doğrulanmış tarif havuzunu besler.
**Durum:** `dietitians` ve `dietitian_clients` tabloları, `src/routers/dietitians.py` (394 satır) uçları ve `tests/test_dietitian_consent_gate.py` KVKK rıza kapısı canlıdır. **UI yok** — Faz 2'ye bağlı.

### 1.6 Olgunluk matrisi (24 Eylül 2026)

| Alan | Durum |
|---|---|
| Klinik güvenlik çekirdeği (6 değişmez) | ✅ Canlı, test edilmiş (`test_food_constraints.py`) |
| Fail-closed üretken hat (GENERATE→CHECK→REPAIR→422) | ✅ Canlı, **10 çağrı noktası** (8 async + 2 senkron), bkz. §4.2 |
| Sıfır-PHI telemetri | ✅ Canlı, test edilmiş (`test_llm_telemetry.py`) |
| Değişmez kimlik uzayı (`account_id`) | ✅ 0006 + 0007 tamamlandı (`test_identity_migration.py`) |
| Eşzamanlılık / çift harcama kalkanı | ✅ Canlı (`test_concurrency.py`) |
| KVKK cascade silme (11 tablo) | ✅ Canlı (`test_account_privacy.py`) |
| Deterministik USDA besin motoru (Faz 1-4) | ✅ **Kod canlı** (`src/quality/nutrition.py`, `test_nutrition_engine.py` 15 test) |
| Tarif makrolarının USDA'ya taşınması (backfill) | 🟡 **Script hazır, `--apply` hiç çalıştırılmadı.** DB'deki 146 tarif hâlâ LLM tahmini makro taşıyor |
| Tarif provenans ayrımı (atıf ≠ onay) | 🟡 **[ŞEMA VAR, VERİ YOK]** — bkz. §5.6, açık klinik risk |
| CureBot araç katmanı (LangGraph `ToolNode`) | ✅ Canlı |
| Doğrulanmış tarif havuzu + TikTok hasatçısı | ✅ Canlı (script + reader) |
| Kota / tier motoru | ✅ Canlı (atomik CAS) |
| Prod dağıtımı / kapalı beta | 🟡 Checklist var (`docs/RAILWAY_DEPLOYMENT_CHECKLIST.md`), **uygulanmadı** |
| B2B diyetisyen paneli | 🟡 Şema + API uçları + rıza kapısı var, Faz 2 UI bekliyor |
| Ödeme sağlayıcı (iyzico) | ⬜ [PLANLANMIŞ] — şema alanları hazır, kod yok |
| Faz 2 monorepo iskeleti (`curemenu-frontend`) | 🟡 **Kuruldu ve çalışıyor, ama bilinçli olarak boş** — ekran/component/UI kütüphanesi kararı yok |

---

## 2. Teknik Mimari ve Yığın

### 2.1 Teknoloji yığını (doğrulanmış)

| Katman | Teknoloji | Not |
|---|---|---|
| Dil | **Python 3.11 / 3.12** | |
| Web | **FastAPI** + **Uvicorn** | `api.py` (kök) uygulama fabrikası |
| Orkestrasyon | **LangGraph** + **LangChain** | İki ayrı graph (klasik senkron 6-node + CureBot `ToolNode`) |
| LLM | **Google Gemini** | Varsayılan Flash-Lite; model adları `.env` ile |
| RAG | **ChromaDB** (yerel disk persistansı) | Bulut yok |
| Embedding | **sentence-transformers** (yerel) | Maliyet $0 |
| Veritabanı | **raw `sqlite3`** (WAL + `busy_timeout`) | **ORM YOK** |
| Migration | **Alembic** | **9 revizyon**, hepsi elle yazılmış |
| Şema/validasyon | **Pydantic v2** | |
| Rate limit | **SlowAPI** | |
| Auth | **PyJWT** (access + refresh, tek kullanımlık JTI revocation) | |
| Besin veritabanı | **USDA SR Legacy** | `core_foods` tablosu, **7793 gıda** (100g baz) |
| PDF | **PyMuPDF** | `src/ingest_rag.py` |
| Görüntü | **opencv-python-headless** | **`opencv-python` asla kurulmaz** |
| Guardrails | **nemoguardrails** | `ENABLE_NEMO_GUARDRAILS=false` — varsayılan kapalı |
| E2E | **Playwright** | `tests/e2e/` |

### 2.2 ORM yasağı (doktrin)

- `src/` altında **hiçbir yerde SQLAlchemy import edilmez.**
- Tüm sorgular raw `sqlite3`, **parametreli `?` placeholder** ile yazılır.
- Tek istisna kalıbı: `IN (...)` listeleri için `",".join("?" for _ in ids)` — **placeholder üretilir, değer değil.** Değerler her zaman `params` ile bağlanır (`src/db/privacy.py`, `src/db/beta_admin.py`). SQL injection yüzeyi yoktur.
- `SQLAlchemy` yalnızca **Alembic'in bağımlılığı** olarak `requirements.txt`'te bulunur.
- `alembic/env.py` içinde `target_metadata = None` → **autogenerate yok**, her migration elle yazılır ve test edilir.

### 2.3 Dosya haritası — ana omurga (satır sayıları `wc -l` ile ölçüldü, 24 Eylül)

```
api.py                               FastAPI app, router montajı, middleware, CORS, rate limit
run.py                               yerel çalıştırıcı
src/
  database.py                  130   FAÇADE — src/db'yi yeniden ihraç eder (BORÇ DEĞİL)
  db/                                18 modüllük veri erişim paketi
  graph.py                     128   İKİ LangGraph: klasik 6-node + curebot_app
  nodes.py                    1175   Klasik graph düğümleri (+ senkron bounded repair)  [BORÇ]
  curebot_intent.py           1058   Niyet sınıflandırma / yönlendirme                  [BORÇ]
  curebot_tools.py             678   CureBot araç katmanı (@tool'lar, kalori provenans etiketi)
  menu_agent.py                313   Restoran menü ajanı (merkezi onarıma BAĞLI DEĞİL)
  economist_agent.py           111   Bütçe/market ajanı (merkezi onarıma BAĞLI DEĞİL)
  verified_recipes.py           92   Doğrulanmış tarif okuyucu
  ingest_rag.py                      Sürümlü, tekrarlanabilir klinik RAG derleyicisi
  llm.py                             Gemini istemcisi, timeout, retry
  llm_telemetry.py                   Sıfır-PHI telemetri
  messages.py                        TÜM kullanıcıya dönük Türkçe metin + tıbbi uyarı
  memory.py                          Chroma kullanıcı hafızası
  analytics.py                       Takma adlı analitik
  auth.py                            JWT üretimi/doğrulaması, bağımlılıklar
  scanner.py                         Görüntü doğrulama (magic bytes, MIME, piksel/boyut limitleri)
  quality/
    food_constraints.py        241   KLİNİK GÜVENLİK KALBİ — 6 değişmez + merkezi onarım
    nutrition.py               647   FAZ 4: Deterministik USDA besin hesaplama motoru
    measurements.py            503   İki adımlı TR hacim/adet → USDA gramaj dönüştürücü
    rule_engine.py                   Kural motoru
    recommendation_contract.py
    metabolic.py                     BMR/TDEE/makro
    retrieval_filter.py              RAG sonuç filtresi
    evidence.py                      Kanıt/atıf doğrulaması
  rules/
    food_constraints.json            TEK yasaklama otoritesi
    medication_food.yaml             İlaç-gıda etkileşimleri
    registry.py                      Alias eşleştirme
  routers/                     11 dosya
    chat.py                   1646   [BORÇ]
    tools.py                  1457   [BORÇ]
    dietitians.py              394   B2B diploma doğrulama + KVKK rıza kapısı
    media.py                         [BORÇ: content_type allowlist yok — bkz. known-debt #3]
alembic/versions/              9 revizyon (0001 → 0009)
data/
  core_foods_usda_sr_legacy.csv      USDA SR Legacy 100g referans gıdaları — 7793 satır
  ingredient_nutrition_map.json      390 Türkçe malzeme (348 eşlenmiş · 42 no_usda_equivalent)
  *.provenance.json                  SHA-256 bütünlük kilitleri
frontend/                            Faz 1 — DONDURULMUŞ (vanilla ES6, build step yok)
tests/                               87 test dosyası · 1156 passed, 1 skipped (25 Eylül)
scripts/
  backfill_recipe_macros.py          Faz 4: deterministik makro backfill CLI & yedekleme
  oneoff/
    measure_recipe_integrity.py      Salt-okunur kapsam ölçümü (A–H bölümleri + CSV)
    map_candidates.py                USDA aday eşleme üreticisi (karar için tablo basar)
    inspect_portion_anomalies.py     Tek seferlik porsiyon anomali analizi
    rejected/
      fix_batch_portion_anomalies.py Batch/tek-porsiyon düzeltici — UYGULANMADI (bkz. §13.1/3)
  seed_core_foods.py                 USDA core_foods tohumlama scripti
  build_ingredient_map.py            Malzeme haritası derleyici & provenans kilitleyici
  build_core_foods_dataset.py        USDA SR Legacy veri seti derleyici
  dietitian_verify.py                Diploma onay/ret CLI
  cost_report.py                     LLM birim ekonomisi
```

### 2.4 Veritabanı — 19 ürün tablosu, 9 migration

**Migration paritesi kuralı:** `_ensure_db()` içinde raw SQL ile oluşturulan her tablonun `alembic/versions/` altında eşleşen bir revizyonu olmak **zorundadır**. Bu, `tests/test_migration_parity.py` tarafından makine ile denetlenir.

| Revizyon | İçerik |
|---|---|
| `20260706_0001` | manual sqlite baseline |
| `20260715_0002` | refresh token revocation |
| `20260908_0003` | analytics, telemetry, artifacts, media |
| `20260916_0004` | curebot tools + verified data (5 yeni tablo) |
| `20260918_0005` | Faz 2 kimlik + hedefler + ticarileşme (`profiles.account_id`, `user_goals`, `users_premium`, `user_quotas`) |
| `20260919_0006` | **EXPAND + BACKFILL** — 7 tabloya nullable `account_id` + geri doldurma |
| `20260920_0007` | **CONTRACT** — 7 tablo yeniden inşa, `telefon` düşer, UNIQUE kısıtları `account_id` ile bağlanır |
| `20260921_0008` | `core_foods` tablosu + `verified_recipes` yeniden inşası: `icerik_kaynagi TEXT NOT NULL DEFAULT ''` eklenir, `onaylayan_uzman` üzerindeki `NOT NULL` düşer. **Veri taşımaz** (docstring'inde açıkça yazılıdır) |
| `20260922_0009` | `verified_recipes.besin_detay_json` kolonu (JSON sözleşmesi) |

**19 ürün tablosu:** `profiles`, `interaction_logs`, `clinical_decisions`, `decision_events`, `daily_macros`, `saved_artifacts`, `media_assets`, `dietitians`, `dietitian_clients`, `user_goals`, `users_premium`, `user_quotas`, `icd11_cache`, `revoked_refresh_tokens`, `analytics_events`, `llm_usage`, `expert_rules`, `verified_recipes`, `core_foods`. (+ `alembic_version` = toplam 20 fiziksel tablo.)

---

## 3. Altı Deterministik Gıda Güvenliği Değişmezi

Bunlar projenin **klinik güvenlik çekirdeği**dir. Hepsi `src/quality/food_constraints.py` içinde yaşar ve LLM'e **hiçbir şekilde** devredilmez — deterministik Python'dur.

1. **Sağlık durumları asla yasaklı gıdaya dönüşmez.** "Diyabet" bir malzeme değildir; hastalık adı `hard_avoid` listesine giremez.
2. **Alerjiler deterministik katalog üzerinden çözülür** — ham string asla yasaklanmaz.
3. **Sağlık etiketi kümesi ile hard-avoid kümesi ayrık (disjoint) kalır.**
4. **Her kısıt deterministik köken (provenance) taşır** — hangi profil alanından, hangi kuralla türediği izlenebilir.
5. **Çözülemeyen metinler `unresolved_profile_items` içinde toplanır** — sessizce düşürülmez, sessizce yasaklanmaz.
6. **`profile_hard_avoid_ingredients` doğrudan `resolve_food_constraints`'i çağırır** — paralel/ikinci bir çözümleme yolu yoktur.

---

## 4. Üretken Katman ve Sınırlı Onarım (Bounded Repair)

### 4.1 Sözleşme

```
GENERATE  →  CHECK  →  REPAIR (en fazla 2)  →  hâlâ bloklu ise  HTTP 422
```

**Fail-closed.** Denetlenmemiş bir taslak istemciye **asla** ulaşmaz. Bir korumayı kaldırmak, onarım sınırını genişletmek veya denetimi atlamak yasaktır.

### 4.2 Çağrı noktası sayımı (24 Eylül, grep ile doğrulandı)

| Dosya | Satır | Tür |
|---|---|---|
| `src/curebot_tools.py` | 366, 482 | async |
| `src/routers/chat.py` | 1389 | async |
| `src/routers/tools.py` | 678, 1036, 1300, 1354, 1428 | async |
| `src/nodes.py` | 892, 1077 | **senkron** (`generate_with_safety_repair_sync`) |

**Toplam: 10 çağrı noktası (8 async + 2 senkron).**

**İki imza vardır ve birbirine bağımlıdır:** `generate_with_safety_repair` (async) ve `generate_with_safety_repair_sync` (klasik senkron graph için). **Birini değiştirmek diğerini değiştirmeyi zorunlu kılar.**

### 4.3 Bilinen sapma

`src/menu_agent.py` (313 satır) ve `src/economist_agent.py` (111 satır) merkezî yardımcıdan **geçmez**; onarım döngüsünü kendi içlerinde yeniden kurar. Ayrıca bazı router'lar aynı kalıbı satır içi tekrar eder. **Bu bilinen borçtur; o koda dokunulduğunda yakınsatılır, kalıp daha ileri kopyalanmaz.**

---

## 5. Deterministik Besin Hesaplama Motoru (Faz 1-4)

### 5.1 Neden bu mimari — elenen alternatifler

| Alternatif | Neden elendi |
|---|---|
| **LLM'e makro tahmini yaptırmak** (mevcut durum) | Deterministik değil, tekrarlanabilir değil, denetlenemez. Aynı tarif iki farklı kalori verir. Klinik karar desteğinde kabul edilemez. Ayrıca her tarif için token maliyeti. |
| **TürKomp (Türkiye Ulusal Gıda Kompozisyon Veri Tabanı)** | Türk mutfağına daha yakın olması cazipti; ancak **makine tarafından okunabilir toplu indirme/açık lisanslı dağıtım yolu yok** — veri web arayüzüne bağlı, programatik ve yeniden üretilebilir bir provenans kilidi kurulamıyor. "Tekrarlanabilirlik" kuralı gereği elendi. |
| **Ticari besin API'si (Nutritionix, Edamam vb.)** | Aylık ücret + dış bağımlılık + internet bağımlılığı. Bootstrapping doktrinini doğrudan ihlal eder. |
| **✅ USDA SR Legacy (seçilen)** | Kamu malı, tek CSV olarak indirilebilir, sürümü sabit, SHA-256 ile kilitlenebilir, çevrimdışı, $0. Dezavantajı: Türk mutfağına özgü gıdalar (kaşar, sucuk, tarhana) doğrudan yoktur — elle eşleme haritası (`ingredient_nutrition_map.json`) bu boşluğu kapatır ve boşluk kapanmadığında **fail-closed** olunur. |

### 5.2 İki adımlı ölçü dönüştürücü — mimari kararın kalbi

Türkçe tariflerde miktarlar hacimseldir ("1 su bardağı"), USDA ise **gıdaya özgü** gram ağırlığı verir. Tek adımlı "1 su bardağı = 200 g" yaklaşımı **su yoğunluğu varsayımıdır ve yanlıştır.**

```
"1 su bardağı rendelenmiş hindistan cevizi"
  → Adım 1: TR hacim → US hacim   (200 ml / 236.588 ml = 0.8453 cup)
  → Adım 2: US hacim → USDA gıdaya özgü gram  (1 cup hindistan cevizi = 80 g)
  → 0.8453 × 80 = 67.6 g          (200 g DEĞİL — %196 hata önlendi)
  → USDA 12104 @ 354 kcal/100g → ~239 kcal
```

Bu, `tests/test_nutrition_engine.py::test_calculate_recipe_nutrition_coconut_density_benchmark` ile kilitlenmiştir (65 g < gramaj < 70 g, 230 kcal < kalori < 250 kcal).

Genel hesap akışı:

```
Her malzeme:
  Metin ("1 su bardağı yulaf ezmesi")
    → Miktar ayrıştırma (1, "su bardağı")
    → Ad normalizasyonu (açıklayıcı parantez + hazırlık sıfatı ayıklama)
    → İki adımlı dönüşüm → gramaj
    → (gramaj / 100.0) × CoreFood[food_id]
    → Porsiyon bölümü: toplam / porsiyon_sayisi
```

**Ad normalizasyonu** (`_clean_and_resolve_ingredient_name`): sondaki açıklayıcı parantez (`bitter çikolata (%70 kakao)` → `bitter çikolata`) ve hazırlık sıfatları (`rendelenmiş`, `kıyılmış`, `doğranmış`, `haşlanmış`, `kavrulmuş`, `közlenmiş`, `kurutulmuş`, `taze`, `ezilmiş`, `sıkılmış`, `çekilmiş`) ayıklanır — **ancak yalnızca ayıklanmış ad katalogda karşılık bulursa.** Bulmazsa fail-closed korunur.

### 5.3 Sıfır Tahmin / Fail-Closed Kuralı

1. **Ölçülemeyen / tanımsız malzemeler:** `"yeteri kadar tuz"`, `"bir tutam karabiber"`, `"yarım avuç fındık"` veya USDA kataloğunda eşleşmeyen malzemeler varsa:
   - Asla sessizce varsayılan `0.0` atanmaz.
   - `tam_hesaplandi = False`, `besin_kaynagi = "usda_partial_v1"`.
   - Ana kolonlar (`kalori`, `protein_g`, `karbonhidrat_g`, `yag_g`, `lif_g`, `sodyum_mg`) `NULL` / `None` kalır.
   - Hesaplanabilen kısım `besin_detay_json` içinde `kismi_toplam` + `malzeme_dokumu` olarak **şeffafça** saklanır; eksikler `eksik_malzemeler` listesine yazılır.
2. **Belirsiz porsiyon kuralı:** Porsiyon metni `"4-6 porsiyon"`, `"Belirtilmemiş"`, `"Çoklu porsiyon"`, `"2,5 kase"`, `"450-550 ml"`, `None` gibi aralık veya belirsizlik taşıyorsa:
   - Asla sessizce varsayılan 1 atanmaz.
   - `tam_hesaplandi = False`, makrolar `None`, `besin_detay_json.porsiyon_sayisi = null`.
3. **`no_usda_equivalent` de bloker sayılır.** `su`, `kaynar su`, `soğuk su` gibi kalorisiz maddeler haritada `food_id: null` ile işaretlidir; `nutrition.py:373` `food_id is None` durumunda fail-closed olur. **Bu, bilinçli ve önemli bir gerçektir:** bir malzemeyi `no_usda_equivalent` yapmak o tarifi **açmaz**, yalnızca katalog tutarlılığını sağlar.

### 5.4 `besin_detay_json` sözleşmesi (Alembic 0009)

```json
{
  "tam_hesaplandi": true,
  "eksik_malzemeler": [],
  "porsiyon_sayisi": 1,
  "toplam_gramaj": 350.5,
  "malzeme_dokumu": [
    {
      "malzeme": "yulaf ezmesi",
      "miktar_metni": "100 g",
      "gramaj": 100.0,
      "status": "exact_mass",
      "food_id": "08120",
      "kalori": 379.0,
      "protein_g": 13.15,
      "karbonhidrat_g": 67.7,
      "yag_g": 6.52,
      "lif_g": 10.1,
      "sodyum_mg": 6.0,
      "reason": null
    }
  ],
  "porsiyon_basina": { "kalori": 379.0, "protein_g": 13.15, "karbonhidrat_g": 67.7, "yag_g": 6.52, "lif_g": 10.1, "sodyum_mg": 6.0 }
}
```

`status` değerleri — kodda **gerçekten üretilen** tam liste
(`grep -n 'status="' src/quality/measurements.py src/quality/nutrition.py`,
yeniden doğrulandı 25 Eylül 2026):

| status | Üreten | Anlam |
|---|---|---|
| `exact_mass` | `measurements.py:368` | Doğrudan ağırlık birimi ("100 g", "1 kg") |
| `density_volume` | `measurements.py:388,419,430,442` | Hacim → gıdaya özel USDA yoğunluğuyla gram |
| `piece_weight` | `measurements.py:467` | Adet → USDA parça ağırlığı ("1 adet muz") |
| `unknown_ingredient` | `measurements.py:344` | Malzeme `ingredient_nutrition_map.json` içinde yok |
| `no_usda_equivalent` | `measurements.py:354` | Haritada var ama USDA karşılığı bilinçli olarak yok (ör. su, sumak, kefir) |
| `unresolvable` | `measurements.py:323,333,399,451,476` · `nutrition.py:450,478` | Miktar ayrıştırılamadı ("yeteri kadar"), birim tanınmadı, hacimde gıdaya özel yoğunluk yok veya malzeme adı boş |
| `missing_core_food` | `nutrition.py:526` | food_id çözüldü ama `core_foods` tablosunda aktif satır yok |

**`density_volume_water_fallback` artık yoktur.** Hacimle ölçülen bir malzemenin
gıdaya özel yoğunluğu bulunamadığında motor eskiden su yoğunluğuna (1 g/ml)
düşüyordu; bu sessiz bir tahmindi ve `abef5a9` ile kaldırıldı. Aynı durum bugün
`unresolvable` üretir — yani tarif fail-closed olur.

`volume_converted`, `portion_multiplied` ve `unmatched_food` **kodda yoktur** —
bu adlar yalnızca Faz 4 plan taslağında geçiyordu. Eşleşmeyen malzemenin
gerçek statüsü `unknown_ingredient`'tır.

### 5.5 Güncel kapsam — canlı veritabanından ölçüldü (25 Eylül 2026, `c33f959` sonrası)

**146 tarif · 27 tam hesaplandı (%18.5) · 119 kısmi (%81.5) · 323 bloker geçişi.**

Ölçüm komutu: `python scripts/oneoff/measure_recipe_integrity.py` (salt-okunur;
DB'ye yazmaz, CSV'yi `.tmp/reports/` altına döker).

**Bu sayılara nasıl gelindi — dürüst tarihçe:**

| Aşama | Tam | Kısmi | Bloker | Ne oldu |
|---|---|---|---|---|
| `134ed34` öncesi | 30 | 116 | 313 | **Yanıltıcı** — 30 tamın 14'ü sessiz malzeme değiştirmesiyle yanlış hesaplanıyordu |
| Sessiz değiştirme kaldırıldı | 16 | 130 | 377 | Gerçek kapsam ortaya çıktı (düşüş bir gerileme değil) |
| `b456057` + `4269165` (katalog genişletme) | 26 | 120 | ~330 | 59 yeni USDA eşlemesi |
| `36df857` (d2 — kuru/taze ve form hataları) | 24 | 122 | 329 | Kuru dut, biber salçası, hurma şurubu/suyu, kefir `no_usda_equivalent` oldu → **2 tarif kapandı** |
| `c33f959` (d3 — fl oz / liter hacim türetmesi) | **27** | **119** | **323** | Su/buz hacmi kendi USDA kaydından çözüldü → **3 tarif açıldı** (Fit Yağlama, Hurmalı Mousse, Elmadan Marshmallow) |

**d2'nin sayıyı geriye götürmesi beklenen ve doğru davranıştır:** yanlış eşlenmiş
bir malzemeyle "tam hesaplandı" demek, hiç hesaplamamaktan daha tehlikelidir.
Kapanan 2 tarif, açık bir eşleme hatasıyla hesaplanıyordu.

> **Önceki ölçüm neden yanıltıcıydı?** Aynı veritabanı `134ed34` öncesinde
> 30 tam / 116 kısmi / 313 bloker geçişi veriyordu. O 30 tamın **14'ü**
> sessiz malzeme değiştirmeyle yanlış hesaplanıyordu: `ham_ad` katalogda
> bulunamayınca motor LLM'in sadeleştirdiği `ad` alanına düşüyor,
> "elma suyu konsantresi" elma, "yumurta beyazı" tam yumurta olarak
> hesaplanıyordu (85 geçiş / 42 ayrık çift). Değiştirme kaldırıldı;
> ad fallback artık 0. Düşüş bir gerileme değil, gerçek kapsamın
> ortaya çıkmasıdır.
>
> Bloker sayısı `4a37098` ("kavrulmuş"/"közlenmiş" sıfat ayıklamasının
> kaldırılması) ile 376'dan 377'ye çıktı: `közlenmiş kırmızı biber` (190 g)
> artık çiğ `kırmızı biber`e düşmediği için bloker. `kavrulmuş fındık`
> sayıyı değiştirmedi; miktarı zaten "yeteri kadar" olduğu için
> `unresolvable` idi — haritaya kayıt eklemek onu tek başına açmaz.

Kategori dağılımı: tatlı 56 · ana yemek 29 · kahvaltı 27 · ara öğün 24 · içecek 6 · salata 3 · çorba 1.

**En sık ölçü blokerleri** (ölçüm script'i H bölümü — 259 geçiş, 180 ayrık
`(malzeme, miktar_metni)` çifti; statüsü `unresolvable` olanlar):

| Malzeme | Miktar metni | Geçiş |
|---|---|---|
| tuz | yeteri kadar | 12 |
| karabiber | yeteri kadar | 8 |
| maydanoz | 1 avuç | 6 |
| protein tozu | 1 ölçek | 4 |
| tarçın | yeteri kadar | 4 |
| tam buğday lavaş | 1 adet | 4 |
| tam buğday lavaş | 2 adet | 4 |
| süzme yoğurt | 3 yemek kaşığı | 4 |
| chia tohumu | 1 yemek kaşığı | 4 |
| limon suyu | birkaç damla | 3 |
| salatalık | 1 adet / 2 adet | 3 + 3 |
| acı sos | isteğe bağlı | 3 |

Buna ek olarak **30 ayrık malzeme adı** hiç çözülemiyor (`unknown_ingredient`
veya `no_usda_equivalent`): en sık `elma suyu konsantresi` (9), `pirinç yufkası`
(5), `sumak` (4), `şekersiz bitter çikolata` (3), `domates sosu` (3).

**Blokerlerin sınıflandırması ve tedavisi:**

- **Sınıf A — katalog boşluğu:** Malzeme haritada yok. Tedavi: `build_ingredient_map.py` ile yeni USDA eşlemesi. 8 boşluk `b456057`, 59 boşluk `4269165` ile kapatıldı. Kapatılamayanlar bilinçli olarak `no_usda_equivalent` yapılır (§5.9 Genel Eşleme Kuralı) — bu tarifi **açmaz**, yalnızca katalog tutarlılığını sağlar.
- **Sınıf B — parça/hacim gram ağırlığı yok:** "1 adet lavaş", "2 dilim peynir", "1 ölçek protein tozu" gibi ~97 bloker. Tedavi: USDA `food_portion.csv` parça/dilim ağırlıklarının haritaya eklenmesi. **[SIRADAKİ İŞ]**
- **Sınıf C — gerçekten ölçülemez:** "yeteri kadar tuz", "1 avuç maydanoz". Tedavi **yok ve olmamalı** — fail-closed doğru davranıştır. Açık soru: bu malzemelerin "isteğe bağlı / ihmal edilebilir" olarak işaretlenip işaretlenmeyeceği **[KARAR VERİLMEDİ, AYRI KONU]**.
- **Sınıf D — belirsiz porsiyon:** 9 tarif. Bir kısmı `2437792` ile çözüldü (sayılabilir servis birimleri: `dilim`, `top`, `taco`, `dürüm`, "N adet <servis adı>"; açıklayıcı parantez ayıklama: "1 porsiyon (tarif tamamı)").

### 5.6 ⚠️ AÇIK KLİNİK RİSK — provenans ayrımı yapılmadı

**Bu, bu dokümanın en önemli düzeltmesidir.**

Alembic `0008`, `verified_recipes` tablosuna `icerik_kaynagi` kolonunu ekledi ve `onaylayan_uzman` üzerindeki `NOT NULL` kısıtını kaldırdı — **amaç, "içeriğin nereden geldiği" (atıf) ile "kim klinik olarak onayladı" (onay) ayrımını mümkün kılmaktı.** Migration'ın kendi docstring'i bunu açıkça söyler:

> "Veri taşınır, silinmez: `INSERT ... SELECT` ortak kolonları kopyalar, eski makro değerleri yerinde kalır. Onları düzeltmek şema adımının değil, backfill script'inin işidir."

**Canlı veritabanı sorgusu (24 Eylül) gerçeği gösteriyor:**

- 146/146 tarifte TikTok video URL'si hâlâ **`besin_kaynagi`** kolonunda.
- 146/146 tarifte **`icerik_kaynagi = ''`** (boş).
- 146/146 tarifte **`onaylayan_uzman = 'Dyt. Emin Ölçekçi'`**.

**Ve `scripts/backfill_recipe_macros.py` bu iki kolona hiç dokunmuyor** — yalnızca makroları, `besin_kaynagi`'nı ve `besin_detay_json`'ı günceller. Yani provenans veri göçünün **hiçbir implementasyonu yoktur.**

**Neden risk:** Sistem şu anda, sosyal medyadan hasat edilmiş 146 tarifin tamamını tek bir diyetisyenin klinik onayından geçmiş gibi sunuyor. Bu, atıf ile onayın karışmasıdır ve tam olarak 0008'in çözmeye çalıştığı sorundur.

**Yapılması gereken (kodlanmadı):**
1. `besin_kaynagi` içindeki URL → `icerik_kaynagi`'na taşı.
2. Gerçekten klinik onay yoksa `onaylayan_uzman`'ı `NULL` yap (0008 bunu artık mümkün kılıyor).
3. `besin_kaynagi`'nı yalnızca besin verisinin kaynağı için kullan (`usda_sr_legacy_v1` / `usda_partial_v1` / `llm_estimate`).
4. UI/copy tarafında atıf ile onayı ayrı göster.

### 5.7 Backfill CLI ve pre-apply güvenlik yedeği

`scripts/backfill_recipe_macros.py`:

- **Varsayılan mod `--dry-run`** — veritabanına yazmaz, diff raporu üretir (`--min-diff` eşiğiyle en büyük sapmaları listeler).
- **`--apply` verildiğinde**, herhangi bir `UPDATE` çalıştırmadan **hemen önce** DB'yi `.tmp/backups/backup_verified_recipes_<YYYYMMDD_HHMMSS>.db` dosyasına kopyalar ve yolunu + boyutunu terminalde raporlar.
- Güncelleme `executemany` ile tek transaction içinde atomiktir.
- **`--apply` bugüne kadar HİÇ çalıştırılmadı.** DB'deki 146 tarifin makroları hâlâ Faz 1 LLM tahminidir.

### 5.8 Provenans kilidi

`data/ingredient_nutrition_map.provenance.json` ve `data/core_foods_usda_sr_legacy.provenance.json` SHA-256 tutar; `tests/test_ingredient_map.py` her koşuda dosyanın hash'ini yeniden hesaplayıp karşılaştırır. Veri dosyası elle değiştirilirse test kırmızıya döner. Ayrıca harita → `core_foods` referans bütünlüğü (FK benzeri) ve fiziksel yoğunluk sınırları (cup 5–400 g, tbsp 0.5–30 g, tsp 0.1–10 g) makine ile denetlenir.

**Güncel harita istatistiği (25 Eylül 2026):** 390 malzeme · 348 `mapped` ·
42 `no_usda_equivalent` · 0 çözümsüz. Provenans `generated_at: 2026-09-24T21:49:33Z`,
`sha256: 56eb7ef7…`.

### 5.9 Genel Eşleme Kuralı — kataloğa eklenen her satır için bağlayıcı

Bu kural `scripts/build_ingredient_map.py` başında kodun içinde de yazılıdır;
burada özeti ve gerekçesi durur. **Kurucu onayıyla bağlayıcıdır:** kataloğa
yeni satır ekleyen herkes önce bu altı maddeyi geçmek zorundadır.

1. **Alias yalnızca aynı gıda + aynı durum + benzer yağ oranıysa.** "Çiğ" ile
   "haşlanmış", "taze" ile "kuru", "tam yağlı" ile "light" aynı kayda
   bağlanamaz. Bağlanamayan malzeme eşlenmez — `no_usda_equivalent` olur.
   Örnek uygulamalar: `dut kurusu`, `biber salçası`, `hurma şurubu`,
   `hurma suyu`, `kefir` / `sade kefir` (USDA'da yalnızca lowfat kayıt var,
   43 kcal/100 g, ±%15 bandının dışında).
2. **Hacim yoğunluğu yalnızca hedef kaydın KENDİ USDA porsiyon verisinden gelir.**
   Başka bir gıdanın cup/tbsp gramajı miras alınmaz, su yoğunluğu varsayılmaz.
   Kendi verisi yoksa hacimle ölçülen malzeme `unresolvable` kalır.
3. **`YOGUNLUK_MIRAS_ALMAYANLAR`** (`build_ingredient_map.py`): kimyasal bileşimi
   bütün gıdayla aynı ama fiziksel formu (dolayısıyla yoğunluğu) farklı olanlar —
   `badem unu`, `karabuğday patlağı`, `fındık ezmesi`, `hurma ezmesi`. Bunlar
   **kütlede (gram) çözülür, hacimde fail-closed olur.** Bileşim eşleşmesi
   eşlemeyi korur; form farkı hacmi kapatır.
4. **`fl oz` / `liter` porsiyonundan hacim türetmesi** (`c33f959`): USDA'nın bazı
   sıvı kayıtlarında (`14429` musluk suyu, `14210` espresso) `cup` satırı yoktur
   ama `fl oz` (29.6 g) ve `liter` (1000 g) satırı vardır. `1 US cup ≡ 8 fl oz ≡
   236.5882 ml` bir **birim özdeşliğidir, varsayım değildir** — bu yüzden cup
   gramajı kaydın kendi `fl oz`/`liter` satırından türetilebilir. Türetme
   2. ve 3. maddeyi **delmez**: başka kayıttan asla miras alınmaz ve
   `YOGUNLUK_MIRAS_ALMAYANLAR` türetmeden önce uygulanır. Yalnız `oz` (ağırlık)
   satırı olan kayıtlar (ör. `12108` kuru hindistan cevizi) hâlâ açılmaz.
5. **Et/tavuk çiğ varsayılır.** Tarif gramajı çiğ ağırlıktır → çiğ kayıt;
   yalnızca "haşlanmış/pişmiş" açıkça yazıyorsa pişmiş kayıt kullanılır.
6. **"X veya Y" seçenekleri** (`nutrition.py` içinde, katalogda değil): iki
   seçeneğin kalori, karbonhidrat **ve** sodyum değerleri birbirinin ±%15'i
   içindeyse ilk seçenek kullanılır ve dökümüne "ilk seçenek kullanıldı" notu
   düşülür; değilse malzeme `unresolvable` kalır.

**Neden bu kadar katı:** bir malzemeyi yanlış eşlemek, hiç eşlememekten daha
tehlikelidir. Eşlenmeyen malzeme tarifi fail-closed yapar ve kullanıcı sayı
görmez; yanlış eşlenen malzeme kullanıcıya **güvenilir görünen yanlış bir sayı**
gösterir. Bu yüzden katalog genişletmeleri kapsamı bazen **düşürür** (§5.5) ve
bu beklenen davranıştır.

---

## 6. Altı Güvenlik / Klinik Düzeltmesi (commit hash'leriyle)

Bir dış denetim turunda bulunan 6 açığın her biri **ayrı TDD döngüsü + ayrı test dosyası + ayrı commit** ile kapatıldı.

| # | Commit | Dosya | Sorun ve düzeltme | Test |
|---|---|---|---|---|
| 1 | `76bb46a` | `src/economist_agent.py` | Kullanıcıdan gelen `location_info` doğrudan prompt'a giriyordu → prompt injection yüzeyi. Sanitize edildi ve `user_location` çerçevelendi. | `test_economist_agent_security.py` |
| 2 | `5dd5859` | `src/nodes.py` | Aile menüsü üreticisi deterministik kısıtları ve sınırlı onarımı **atlıyordu** → alerjen/yasak gıda sızma yolu. Kısıtlar ve bounded repair zorunlu kılındı. | `test_nodes_family_safety.py` |
| 3 | `1f576cf` | `src/menu_agent.py` | Restoran menü ajanında ikincil deterministik guardrail yoktu. Eklendi. | `test_menu_agent_security.py` |
| 4 | `6e74c5b` | `src/routers/chat.py` | CureBot araç akışında **kanıtsız klinik sınır yumuşatması** yapılabiliyordu (kaynaksız "şu kadarı sorun değil" ifadeleri). Engellendi. | `test_chat_stream_softening.py` |
| 5 | `c902a75` | `src/db/logs.py` | E-posta ile kayıtlı kullanıcılarda etkileşim loglarında kullanıcı adı `account_id` üzerinden çözülmüyordu → yanlış kimlik ilişkilendirmesi. Düzeltildi. | `test_db_logs_identity.py` |
| 6 | `2700039` | `src/curebot_tools.py`, `verified_recipes` | `tarif_oner` aracı, `besin_kaynagi` USDA değilken bile kaloriyi kesin bir sayı gibi sunuyordu. **Tahmini kalori artık açıkça etiketleniyor.** | `test_curebot_tools_provenance.py` |

### 6.1 Commit mesajı düzeltmesi — `cdc7035` (ölçüm hatası)

`cdc7035` ("tarif filtresini ham_ad üzerinden kontrol et") commit mesajında etki
**"146 aktif tarif · 121 → 110"** olarak yazılmıştır. **Bu rakam yanlıştır.**

Ölçüm doğrudan `sqlite` ile veritabanının tamamı üzerinde yapılmış, oysa
`suz_tarifleri` tariflere `dogrulanmis_tarifleri_getir` üzerinden erişir ve bu
fonksiyonun `limit` varsayılanı **100**'dür. Yani filtrenin fiilen gördüğü
popülasyon 146 değil, alfabetik ilk 100 tariftir.

**Gerçek ölçüm: erişilebilir 100 tarif üzerinde 85 → 76.**

Commit mesajı `--amend` yasağı nedeniyle düzeltilmemiştir; bağlayıcı kayıt
budur. İki ayrı sonuç doğurur:

1. Bir filtre değişikliğinin etkisi ölçülürken **ölçüm yolu ürün yoluyla aynı
   olmalıdır** — doğrudan SQL ile ölçmek yanıltır. Sonraki ölçümler
   (`8d19dea`, registry v3) `limit=10000` ile 146 tarifin tamamı üzerinde
   yapılmıştır ve bu ayrım commit mesajında açıkça belirtilmiştir.
2. **46 aktif tarif hiçbir zaman kullanıcıya sunulmuyor.** `limit=100`
   tavanının bilinçli bir sayfalama mı yoksa sessiz bir kesinti mi olduğu ayrı
   bir açık maddedir (bkz. §11.4). → **`096bd00` ile kapandı.**

### 6.2 Commit mesajı düzeltmesi — `8d19dea` (ölçüm yolu hatası)

`8d19dea` ("süt/gluten/yumurta alias boşluklarını kapat") commit mesajı etkiyi
**"146 aktif tarif üzerinde ölçüm — süt/laktoz 57→47, çölyak 105→101,
yumurta 103→102"** olarak kaydeder. **Bu rakamlar yanlıştır.**

**Doğru ölçüm (146 aktif tarifin tamamı, ürün yolunun gördüğü havuz):**

| Profil | Commit mesajındaki (yanlış) | Doğrusu |
|---|---|---|
| süt / laktoz | 57 → 47 | **62 → 50** |
| çölyak | 105 → 101 | **110 → 105** |
| yumurta | 103 → 102 | **111 → 110** |

Değişiklik sonrası değerler bağımsız olarak doğrulanabilir: `096bd00` sonrası
tam havuz üzerinde yapılan 9 profilli ölçüm süt 50, yumurta 110 verir; çölyak
105 değeri `00aba55` öncesine aittir (`00aba55` "köy ekmeği" içeren iki tarifi
ayrıca eler, 105 → 103).

`--amend` yasağı nedeniyle commit mesajı düzeltilmemiştir; **bağlayıcı kayıt
budur.** Yön (hiçbir profilde yeni geçen tarif yok) doğruydu; hatalı olan
mutlak sayılardır.

---

## 7. Gizlilik, Sıfır-PHI Telemetri ve Eşzamanlılık

### 7.1 Sıfır-PHI telemetri

`src/llm_telemetry.py` — **katı allowlist** ile çalışır: yalnızca skaler sayaç ve metrikler kaydedilir.

**Telemetri, analytics, log ve beta-admin payload'larının HİÇBİRİNDE bulunamayacaklar:**
prompt metni · sohbet içeriği · hastalık · ilaç · alerji · laboratuvar değeri · görüntü içeriği · ham hesap kimliği.

- Hesap kimlikleri **HMAC-SHA256** ile pseudonimleştirilir.
- Telemetri **best-effort**'tur: bir telemetri hatası **asla** ürün isteğini bozamaz.
- **KVKK cascade silme:** `src/db/privacy.py` 11 tabloyu (`profiles`, `interaction_logs`, `clinical_decisions`, `decision_events`, `daily_macros`, `dietitian_clients`, `saved_artifacts`, `media_assets`, `user_goals`, `users_premium`, `user_quotas`) tek transaction içinde atomik olarak siler.

### 7.2 Eşzamanlılık ve çift harcama kalkanı

SQLite üzerinde çoklu istek yarışlarını engellemek için dört katmanlı kalkan:

1. **Bağlantı PRAGMA'ları:** `journal_mode=WAL`, `busy_timeout=60000` (`src/db/core.py`).
2. **`immediate_transaction`:** `BEGIN IMMEDIATE` ile RESERVED kilidi transaction başında alınır.
3. **Atomik CAS kota tüketimi** (`src/db/billing.py`):
   ```sql
   UPDATE user_quotas SET chat_sayaci = chat_sayaci + 1, updated_at = ?
    WHERE account_id = ? AND chat_sayaci < ?
   ```
   Yetki hükmü `cursor.rowcount == 1` kontrolüdür. Ayrı `SELECT` yoktur, yarış penceresi sıfırdır.
4. **Tek kullanımlık refresh JTI** (`src/db/tokens.py`): `INSERT OR IGNORE INTO revoked_refresh_tokens`.

---

## 8. Backend Faz A–C: Kimlik Dikişi, B2B Akışı, KVKK Rıza Kapısı

| Commit | Ne yapıldı |
|---|---|
| `1666874` | **Temel ayrıştırma.** `src/database.py` → `src/db/` paketi (18 modül); `database.py` 130 satırlık bir façade'a indi. Aynı commit kimlik göçünün iskeletini ve migration paritesi/test yalıtımı altyapısını taşıdı. (35 dosya, +6826/−1138) |
| `6a3da8f` | **`account_id` kimlik doğrulama ve yönetişim yoluna taşındı** — token üretimi, bağımlılıklar ve governance olayları artık değişmez hesap kimliğini kullanır. |
| `385c636` | **E-posta ile kayıt ve kimlik çözümleme dikişi** — `telefon` tek kimlik olmaktan çıktı; e-posta ve telefon aynı `account_id`'ye çözülür. (15 dosya) |
| `beac526` | **KVKK ihraç ve silme yolu `account_id`'ye taşındı** — cascade silme artık telefona değil değişmez kimliğe bağlı. |
| `20260919_0006` | **EXPAND + BACKFILL** — 7 tabloya nullable `account_id` eklendi ve mevcut satırlar geri dolduruldu. |
| `20260920_0007` | **CONTRACT** — 7 tablo yeniden inşa edildi, `telefon` kolonu **düşürüldü**, UNIQUE kısıtları `account_id`'ye bağlandı. |
| `7137a31` | **B2B: diyetisyen diploma doğrulaması + KVKK danışan rıza kapısı.** `src/routers/dietitians.py` (394 satır), `scripts/dietitian_verify.py` onay/ret CLI'ı, `tests/test_dietitian_consent_gate.py` (583 satır). Diploma yüklemesi `src/scanner.py::_validate_base64_image` üzerinden magic byte + MIME eşleşmesi + piksel/boyut limiti + cv2 çözülebilirlik denetiminden geçer. (9 dosya, +1992/−5) |

### 8.1 KVKK rıza kaydı ve rıza kapısı (Görev 21c)

- **Metinler:** `docs/legal/<ad>-v<N>.md` (aydinlatma, kullanim-kosullari, gizlilik, riza-saglik, riza-yurtdisi, aile-beyan). Yayımlanmış sürüm DEĞİŞTİRİLMEZ (`tests/test_legal_texts.py` v1 özetlerini sabitler); değişiklik = yeni `-vN+1` dosyası, en yüksek sürüm güncel sayılır ve eski sürümlü rıza geçersizleşir. `{{ALAN}}` yer tutucuları `settings`ten dolar (`LEGAL_*`, `HOSTING_*`, `AI_TRANSFER_*`); `APP_ENV` prod/staging/beta iken boş ya da `[...]` yer tutucu kalırsa uygulama AÇILMAZ (`Settings.validate_startup_security`). Sayfalar: `/aydinlatma`, `/gizlilik`, `/kullanim-kosullari`; API: `GET /api/legal/{sayfa}`.
- **Kayıt:** `consent_records` (Alembic `20261005_0014`), yalnız ekleme (UPDATE tetikleyicisi engeller), güncel durum = (tür, üye) için son satır. `GET/POST /api/consent`; sürüm uyuşmazsa 409. Hesap silinince satırlar da silinir; dışa aktarma `consent_history` (schema_version 5).
- **Kapı:** `src/privacy/consent.py`. Uç nokta kapısı (`saglik_rizasi_sart`, `yurtdisi_rizasi_sart`) 403 `{"code":"consent_required","missing":[...]}`; LLM merkezi (`invoke_with_model_fallback` → `llm_izni_kontrol`) her model çağrısından önce `yurtdisi`yi denetler (bağlam değişkeni uç nokta kapısından gelir; hesapsız çağrı gerçek ortamda reddedilir, betikler `sistem_cagrisi()` ile işaretlenir). Kapıyı kapatan bayrak YOKTUR. Yeni uç nokta `tests/test_consent_gate.py::KAPI_HARITASI`'na yazılmadan test geçmez.
- **Testler:** `client` fixture'ı kayıt/girişten sonra GERÇEK rıza satırları ekler (`riza_ver`); rızayı sınayan test `@pytest.mark.rizasiz` kullanır. Kimlik ezmesi kullanan testler `riza_ver_hesaba` fixture'ını alır.

**Kimlik göçünün açık kalan tek parçası:** JWT `sub` alanı hâlâ login kimliğidir (`account_id` değil). Sahadaki token'ları geçersiz kılmamak için çift-okuma penceresine ertelendi.

---

## 9. Frontend Durumu — İki Repo

### 9.1 `frontend/` — Faz 1, DONDURULMUŞ

Vanilla ES6 modülleri, **build step yok ve eklenmeyecek.** Pinned-CDN sürümleri, DOMPurify XSS savunması ve `tests/test_frontend_dependencies.py` allowlist'i bu dizin için aynen yürürlükte.

**Kural:** Bug ve güvenlik düzeltmesi **evet**; yeni ekran/özellik **hayır** — onlar Faz 2'ye gider.

### 9.2 `curemenu-frontend` — Faz 2 monorepo (ayrı repo)

**Git durumu (24 Eylül):** tek commit — `fdfd9c6 chore: frontend monorepo iskeleti`. Çalışma ağacı temiz. Tüm dosyalar 21.09.2026 tarihli.

**Teknoloji kararı ve elenen alternatif:**

| Alternatif | Neden elendi / seçildi |
|---|---|
| **Flutter** | Dart, backend'in (Python) ve legacy frontend'in (JS) dışında **üçüncü bir dil** getirir. Tek kişilik kurucu için bakım yükü katlanır. Web + mobil tek kod tabanı vaadi Expo ile de karşılanıyor. **Elendi.** |
| **Ayrı native (Swift + Kotlin)** | İki ayrı kod tabanı, iki ayrı derleme zinciri, iki ayrı mağaza akışı. Solo founder için imkânsız. **Elendi.** |
| **✅ React (Next.js) + React Native (Expo)** | Tek dil (TypeScript), tek zihinsel model, paylaşılan `design-tokens` ve `api-client` paketleri. Expo Router iOS + Android + Web'i tek kod tabanından verir. **Seçildi.** |

**Workspace yapısı:**

| Paket | Rol |
|---|---|
| `apps/marketing` | Next.js App Router — tanıtım sitesi + diyetisyen abonelik/kayıt (B2B giriş kapısı) |
| `apps/app` | Expo Router — iOS + Android + Web tek kod tabanı (B2C) |
| `packages/design-tokens` | **Tek kaynak, iki tüketici** — Tailwind (web) ve NativeWind (mobil) aynı token'ları okur |
| `packages/api-client` | Boş placeholder — backend sözleşmesi bağlanmadı |

**Kanıtlanmış tek-kaynak iddiası:** `colors.brand` geçici olarak `#ff00ff` yapıldığında üretilen CSS **hem** `apps/marketing/.next/...css` **hem de** `apps/app/dist/_expo/...css` içinde değişti. İddia test edilerek doğrulandı, varsayılmadı.

**Sürüm ve araç kararları (her biri gerçek bir çakışmayı kapatıyor):**

- **Node 24.x** (`.nvmrc` = `24`). Node 25 dışlandı: React Native'in `engines` alanı tek sayılı non-LTS hatları reddediyor.
- **pnpm 12.5.1**, izole linker.
- `design-tokens` **CommonJS + `.d.ts`** olarak derlenir — Tailwind'in config yükleyicisi ve NativeWind'in Tailwind CLI'ı bundler'sız düz Node süreçleridir, ESM'i yükleyemezler.
- Üç `pnpm overrides` girdisi (`@react-native/metro-config: 0.86.3`, `@types/react: ~19.2`, `@types/react-dom: ~19.2`) — her biri gerçek bir `pnpm peers check` çakışmasını kapatır.
- **Tailwind 3.x'e sabitlendi** — `nativewind@4` → `react-native-css-interop` peer'ı `tailwindcss: "~3"` istiyor.
- `moduleResolution: node16` — TS 6.0 `node10` için TS5107 hatası veriyor.
- `deprecated eslint@9.39.5` uyarısı **bilinçlidir**: ESLint 10, `eslint-plugin-import@2.32.0` peer aralığının dışında.

**Bilinen tuzaklar (README'de kayıtlı):**
- `apps/app` içinde `pnpm add` değil **`npx expo install`** kullanılır.
- `react-native-css-interop`, `apps/app`'in **doğrudan** bağımlılığı olmalıdır (pnpm izole linker + `jsxImportSource: 'nativewind'`).
- Tailwind `content` glob'larında yalnızca `/` kullanılır.

**Repo README'sinin kendi ifadesiyle:** "Bu repo bilinçli olarak **boş bir iskelettir**: `pnpm dev` çalışır, boş bir web sayfası ve boş bir mobil ekran açılır. Ekran, component ve UI kütüphanesi kararı yoktur."

**Henüz VERİLMEMİŞ kararlar:**
- Renk paleti / marka kimliği (token dosyası var, değerler placeholder).
- UI kütüphanesi (`CLAUDE.md` Shadcn UI / v0.dev standartlarını işaret ediyor, ama kurulmadı).
- Ekran envanteri ve navigasyon ağacı.
- Auth akışının istemci tarafı (token saklama, refresh stratejisi).
- `api-client`'ın backend sözleşmesine bağlanması.
- State management yaklaşımı.

---

## 10. Geliştirme Cephaneliği (Skills · Hooks · Kurallar)

### 10.1 Skill yönlendirme sırası (`CLAUDE.md`)

1. **`mentor-architect`** — Yeni tablo/şema, yeni mimari birim (router, `src/` paketi, LangGraph node, yeni bağımlılık, Faz 2 iskeleti), `src/quality/**` veya `src/medical_knowledge/**` içinde 3+ dosyaya dokunan kök değişiklik, altyapı kararı. Diyagram → Türkçe açıklama → Kurucu onayı (*"Mantığı anladım, kodu yaz"*) gelene kadar kod yazılmaz. **Sırayı yönetir.**
2. **`clinical-safety-review`** — Klinik tavsiye, kısıt, kanıt, gizlilik, auth, upload veya sağlık metni dokunuşlarında. **İçerikte son söz onundur — diğerlerinin izin verdiğini veto edebilir.**
3. **`fastapi-best-practices`** — `src/` altındaki backend kodu.
4. **`bulletproof-react`** — Faz 2 arayüzleri (Next.js B2B, Expo B2C). `frontend/` için **asla** geçerli değildir.
5. **`karpathy-minimalism`** — Her kod yazımı/refactor. Yığın kararlarının sahibi (ORM yok, dondurulmuş legacy, UI şişkinliği yok).
6. **`google-cr-standards`** — Diff incelemesi. Dosya boyutu mandalının (800 satır) ve bilinen borç listesinin sahibi.

### 10.2 Hooks

- **`.claude/hooks/secret_env_guard.py`** — `.env` dosyalarını ve 24+ karakterlik gerçek sırları repoya yazılmaktan korur.
- **`.claude/hooks/architecture_gate.py`** — `PreToolUse` hook'u olarak `src/database.py`, `src/graph.py`, `requirements.txt` ve `src/`, `apps/`, `alembic/versions/` altındaki **yepyeni** dosyalarda Write/Edit'i **reddeder**. Kapı, Kurucu tarafından terminalden açılır:
  ```bash
  python .claude/hooks/architecture_gate.py --approve --paths <path> --reason "..."
  ```
  Etkileşimlidir, elle yazılan bir onay kelimesi ister, **90 dakikada kendiliğinden kapanır**. Hook, kapı dosyasının kendisine yazmayı da bloklar.
  **Kapı dışı (hiç yavaşlamaz):** testler, dokümanlar, markdown, `frontend/`, `scripts/`, mevcut modüllerin içindeki düzenlemeler.
  **Dürüst sınır:** hook yalnızca `Write|Edit|NotebookEdit` eşleştirir. Unutmayı ve sürüklenmeyi durdurur; kasıtlı bir bypass'a karşı savunma değildir.

---

## 11. Bilinen Borç ve Riskler

### 11.1 Dosya boyutu mandalı (800 satır tavanı)

Bu dört dosya tavanı **zaten** aşıyor; yalnızca onları **daha uzun** yapan değişiklikler raporlanır:

| Dosya | Satır (`wc -l`, 25 Eylül) |
|---|---|
| `src/routers/chat.py` | 1646 |
| `src/routers/tools.py` | 1457 |
| `src/nodes.py` | **1175** (20 Eylül'de 1026 idi — güvenlik düzeltmesi `5dd5859` ile büyüdü) |
| `src/curebot_intent.py` | 1058 |

`src/database.py` **artık borç değildir** — 18 modüllük `src/db/` paketi üzerinde 130 satırlık bir façade'dır. Asla doğrudan düzenlenmez.

### 11.2 `docs/plan/known-debt.md` içindeki beş madde

1. **`consent_id` aynı anda birincil anahtar ve taşıyıcı davet sırrı** (`src/routers/dietitians.py::danisan_daveti`). Hafifletici: `danisan_onami_ver(consent_id, account_id)` kurbanın kendi oturumunu gerektirir. Hedef çözüm: `davet_token TEXT UNIQUE` + `davet_token_bitis_at`.
2. **Diploma ret gerekçesi kalıcı değil** — `scripts/dietitian_verify.py --reject --reason` ekrana basar, hiçbir kolona yazmaz. Hedef: `red_gerekcesi`, `red_gerekcesi_at`, `inceleyen_operator`.
3. **`src/routers/media.py::_decode`, `data:` URL'sindeki istemci beyanlı `content_type`'ı allowlist ve byte/MIME doğrulaması olmadan kabul ediyor.** Diploma yolu **etkilenmez** (o yol `scanner.py::_validate_base64_image`'den geçer). Kural: **`media.py`'ye herhangi bir sebeple dokunulduğunda aynı commit'te kapatılır.**
4. **Diploma BLOB'ları `media_assets.data` içinde** — diploma başına 2 MB (`MAX_DIPLOMA_BYTES`), ~10² diyetisyen → ~200 MB tavan. Nesne depolamaya geçiş ayrı bir mimari karardır (yeni bağımlılık + imzalı URL/proxy erişim modeli + iki sistemli KVKK silme + yeni yedekleme stratejisi). Tetikleyici: Postgres göçü.

5. **Kanarya teardown'u `healmenu.db-shm` yüzünden kırılabiliyor (flaky).** `tests/conftest.py:165` içindeki `_gercek_depolar_kanaryasi`, kayıtlı bir paket koşumunda (`.tmp/reports/suite_F.txt`) yalnızca WAL yan dosyası değiştiği için hata verdi; hiçbir test başarısız olmadı. Kayıtlı çıktılarda **1 koşumda 1 kez**; 25 Eylül'de üç temiz koşum. Kök neden araştırılmadı: (a) eşzamanlı `run.py` yanlış alarmı ile (b) gerçek yalıtım kaçağı tek gözlemle ayırt edilemiyor, kanaryayı gevşetmek koruma değerini düşürür. Tetikleyici: ikinci görülüş, CI, veya parmak izi kodunun değişmesi.

> **Not:** 1 ve 2. maddelerin "Faz B/C sıfır şema değişikliği yaptı" gerekçesi **artık bayattır** — 0008 ve 0009 revizyonları açıldı, ki bu tam olarak o maddelerin belirttiği tetikleme koşuludur. Bu bayatlama `known-debt.md` içinde de kayıtlıdır.

### 11.3 Mimari borç

- **Router'lar sınırlı onarım döngüsünü satır içi yeniden kuruyor** — merkezî `generate_with_safety_repair`'i çağırmak yerine. `menu_agent.py` ve `economist_agent.py` de aynı durumda. O koda dokunulduğunda yakınsatılır; kalıp kopyalanmaz.
- **İki imzalı onarım sözleşmesi** — `generate_with_safety_repair` (async) ve `generate_with_safety_repair_sync` (klasik senkron graph). Birini değiştirmek diğerini zorunlu kılar.
- **JWT `sub` = login kimliği**, `account_id` değil. Çift-okuma penceresine ertelendi.
- **Tarif filtresinin merkezî çözücüye yakınsatılması** — `mentor-architect`, Faz 0 sonrası. `verified_recipes.suz_tarifleri` merkezî çözücüyü (`resolve_food_constraints` + `avoided_ingredients_in_text`) değil `RuleEngine.check_rules`'u çağırıyor. `RuleEngine` ayrıca `rule_engine.py:295-313`'te registry'de karşılığı olmayan profil alerjisini **ham string** olarak metinde arayıp bloke ediyor; bu, değişmez #2 ("ham string asla yasaklanmaz") ve #6 ("paralel çözümleme yolu yok") ile çelişir. "yulaf unu" yanlış pozitifinin kökü de bu iki farklı eşleştirme mantığıdır. Güvenli yöne hata yapıyor (fazla eliyor), bu yüzden acil değil. Ham-string yolunu kullanan `check_rules` çağrı noktaları: `menu_agent.py:101`, `nodes.py:289`, `nodes.py:861`, `nodes.py:1044`, `verified_recipes.py:74`, `grocery/health.py:45`, `routers/chat.py:505`, `routers/chat.py:697`, `routers/tools.py:278`. `contains_positive_food_mention`'ı doğrudan çağıran iki yer daha var: `menu_agent.py:93`, `nodes.py:1065`.

### 11.4 Kodlanmamış, bekleyen işler

1. **Provenans veri göçü** (§5.6) — **en yüksek klinik öncelik.** Şema var, implementasyon yok.
2. **Backfill `--apply`** — 146 tarifin makroları hâlâ LLM tahmini. Ayrı, açık Kurucu onayı gerekir.
3. **Sınıf B bloker kapatması** — USDA `food_portion.csv` parça/dilim/hacim gram ağırlıkları (~97 bloker).
4. **Batch/tepsi porsiyon anomalileri** — `scripts/fix_batch_portion_anomalies.py` yazıldı, commit'lenmedi, `--apply` çalıştırılmadı. (Örn. 3 malzemeli cevizli kurabiye: 82 kcal girilmiş vs 738 kcal hesaplanmış.)
5. **Haftalık plan üretimi hâlâ LLM makro tahmini kullanıyor** — deterministik motor tarif bazında çalışıyor, plan üretim yoluna bağlanmadı.
6. **CureBot kategori hatası** — kategori eşleştirmede bilinen hata, henüz kök nedeni tespit edilmedi.
7. **"İsteğe bağlı malzemeler" kararı** — Sınıf C blokerlerin (tuz, baharat, süs maydanozu) hesaplamadan muaf tutulup tutulmayacağı. Kurucu kararıyla **ayrı bir konu** olarak ertelendi.
8. **`scripts/inspect_portion_anomalies.py` → `scripts/oneoff/`'a taşınacak** (taşınacak, **silinmeyecek**).
9. **iyzico ödeme entegrasyonu** — şema alanları hazır, kod yok.
10. **Prod dağıtımı** — Railway checklist'i var, işletilmedi.
11. **Yulaf / çölyak klinik kararı bekliyor** — düz `yulaf`, `yulaf ezmesi`, `yulaf kepeği` çölyak profilinde şu an **tamamen serbest** (gluten alias listesinde yok). Kurucu önerisi: "glutensiz" etiketi yoksa **CAUTION** (uyarı, blok değil — tarif görünür, "sertifikalı glutensiz yulaf kullanın" uyarısı eklenir); diyetisyen onayı bekleniyor. Ölçüm (25 Eylül 2026, 146 aktif tarif): **42 tarif yulaf içeriyor, bunların 30'u çölyak filtresinden geçiyor, yalnızca 2'si "glutensiz yulaf" etiketi kullanıyor.** `yulaf unu` bilinçli olarak bloke (çapraz bulaşma + avenin), düz yulaf değil — bu asimetri karar verilene kadar sürecek.
12. ~~**`dogrulanmis_tarifleri_getir` `limit=100` tavanı**~~ — **KAPANDI: `096bd00`.** `limit: int | None = 100` oldu; `None` geçildiğinde `LIMIT` cümlesi hiç kurulmuyor, `suz_tarifleri` de `limit=None` geçiyor. Ürün yolundan erişilebilir havuz 100 → 146. 9 kural profilinde erişilebilir tarif: süt 37→50, laktoz 37→50, yumurta 82→110, yer fıstığı 87→131, kabuklu 100→146, balık 100→144, çölyak 71→103, gut 100→146, böbrek 100→146. **Hiçbir profilde kaybolan tarif yok.** Kilit testi: `tests/test_verified_recipes_limit.py` (4 test). Bkz. §6.1.
13. **Sıralama / çeşitlilik borcu** — `suz_tarifleri` (`src/verified_recipes.py:103`) `ad ASC` sırasında **ilk `limit` uygun tarifte** `break` ediyor (`if len(uygun) >= limit: break`). Havuz artık 146 olsa da kullanıcı her seferinde **aynı alfabetik ilk 8 tarifi** görüyor; yeni erişilebilir olan tarifler pratikte yalnızca alfabetik olarak öne geçtiklerinde görünür.
    > **`limit=None` düzeltmesinin kullanıcıya görünen etkisi, bu borç çözülene kadar sınırlıdır; Beta 0 öncesi önceliğidir.**

    Hedef: deterministik ama profil/oturum bazında değişen bir sıralama (ör. `recipe_id` üzerinden tohumlanmış karıştırma veya kategori dengeleme). Rastgelelik testleri kırmamalı; tohum profil anahtarından türetilmeli.
14. **Ölçek notu — `suz_tarifleri` tüm aktif havuzu belleğe çekiyor.** `limit=None` ile `dogrulanmis_tarifleri_getir` aktif tariflerin tamamını tek listede döndürüyor; eleme Python tarafında yapılıyor. **146 tarifte sorun değil.** Havuz binlere çıktığında sayfalı/iteratif okumaya (cursor veya `LIMIT/OFFSET` döngüsü) geçilmelidir. Tetikleyici: aktif tarif sayısı ~1000'i geçtiğinde veya `suz_tarifleri` gecikmesi ölçülebilir hale geldiğinde.
15. **Mükerrer tarifler — 8 tarif adı iki kez kayıtlı.** 146 aktif satır, **138 farklı `ad`**, yani **8 fazlalık satır**. `recipe_id`'lerin tamamı farklı; çifte kayıt ad düzeyindedir. Çiftler: "10 Dakikada Fırında Lahmacun", "Banana Bread Balls (Muzlu Yulaf Topları)", "Fit Japon Cheesecake", "Fit Limon Topları", "Kuru Kayısılı Sütlü Karışım", "Protein Bar", "Tavuk Wrap", "Ton Balıklı Quark Salatası" — her biri ×2.

    **Ölçüm sonucu:** profil karşılaştırmalarında satır sayısı farkı (`fark`) ile ada göre küme farkı (`yeni`) arasında görülen **±1 sapmaların kaynağı budur** — aynı ad iki satırda olduğu için liste uzunluğu artarken ad kümesi artmaz. Bir ölçüm ada göre tekilleştiriyorsa, ayrıntılı sayımı `recipe_id` üzerinden yapmak gerekir.

    **Not:** Bu maddeden önce `handoff_context.md` ve `docs/plan/known-debt.md` içinde **mükerrer/dedupe başlığında kayıtlı bir borç yoktu** (grep: `mükerrer|dedupe|duplicate|tekrar eden tarif` → 0 sonuç). Atıf yapılacak mevcut bir madde bulunmadığı için burada **yeni** kaydedilmiştir.
16. **KLİNİK KURAL KAPSAMI — yüksek öncelik, diyetisyen işi. Kod tarafından çözülmeyecek.** Ayrıntı: §11.5.
17. **P0-3: boşluklu alerji listesi bölme kontrolü registry alias'larını da kapsayacak.** `426a50f` ile profil alerji metni normalize ediliyor (`src/quality/rule_engine.py:104-148`, `_alerji_igneleri`). Boşlukla yazılmış liste ("fındık ceviz alerjim var") bugün **yalnızca her kelime katalogda tam alias ise** kelimelerine bölünüyor (`_katalog_tam_alias`). Katalogda olmayan alerjenler ("susam soya") bölünmez. Kurucu kararı (25 Eylül 2026): P0-3'te bu kontrol registry `ingredient_groups` alias'larını da kapsayacak. Aynı turda "fıstık" eşleme kararı verilecek (bugün registry'ye değil ham-metin yoluna düşüyor; 18 tarif bloke, yer fıstığı kuralının 15'inin üst kümesi + 3 Antep fıstıklı). Kabul edilmiş davranış: "yok" dolgu kelimesi olarak soyulur, "fındık alerjim yok" fındığı bloke eder (güvenli yönde fazla bloklama). Not: §11.3'teki ham-metin yolu satır aralığı artık `src/quality/rule_engine.py:373-406`'dır.
    **T1-c'den (25 Eylül 2026) P0-3'e devredilenler:** (1) `tahin` katalogda yok. "susam" profilinde "Tahinli simit" menüde Güvenli'de kalıyor (`.tmp/reports/t1c_probe_susam.txt`). Ham "susam" iğnesi "Tahinli" içinde geçmiyor, susam grubu gelince `tahin → susam` alias'ı gerekecek. (2) Boşlukla yazılmış karışık değer "fındık susam" hâlâ sızdırıyor: öbek iğnesi `resolve_all` ile fındığa çözülüyor, susam ne hard_avoid'a ne unresolved'a giriyor (`unres=[] hard=1`). Virgüllü yazım ("susam, fındık") T1-c ile 422 alıyor. Bu, P0-3'ün bölme kontrolünün işi.
18. **Kararsız test: `tests/test_persistence.py::test_fridge_scan_stores_preview_by_uid_not_base64_in_log`, tam pakette aralıklı düşüyor.** 25 Eylül 2026'da 6 tam koşunun 2'sinde düştü (`1 failed, 1350 passed, 1 skipped`). Tek başına 5/5, dosya olarak 5/5 geçti. Paket sırası sabit (pytest-randomly/xdist yok), bu yüzden sıradan çok zamanlama sorunu gibi görünüyor. Hata mesajı yakalanmadı. `dd05fcc` (F3) ile ilgisi yok: fridge-scan yolu `natural_fallback_answer`'ı çağırmıyor.
    **Düzeltme (26 Eylül 2026):** önceki "yazma hatası yutuluyor" şüphesi bu kanıtla çelişiyor. Hata yutulmuyordu, `log_failure` ile loglanıyordu. Ayrıca 26 Eylül'de menü varyantı düştü: `test_menu_scan_stores_preview_by_uid_not_base64`, **`:286`** (`assert (None)`). `media_uid` yalnız `media_kaydet` commit dahil hatasız dönerse atanıyor. Düşüş `metadata.get("media_uid")` satırında değil, `GET /api/media` satırında oldu. Yani **yazma başarılı, taze bağlantıyla okuma satırı bulamadı.** Elenen adaylar: eski WAL anlık görüntüsü (`get_db` her istekte taze bağlantı açıyor), silme yolu (tek `DELETE` hesap silmede, `src/db/privacy.py:239`), kimlik önbelleği (`kimlik_cozumle` önbelleksiz), tablo yeniden kurma yarışı (test DB'si nihai şemayla doğuyor), açılış görevleri (yok). **Kalan hipotez: yazma ve okuma farklı DB dosyasına gitti.** Mekanizması bulunamadı. Tekrar oranı: 26 Eylül'de geçerli tam koşuların 1/7'si düştü; teşhis eklentisiyle tam paket 0/3, dosya tek başına 0/5 düştü (eklenti zamanlamayı değiştirmiş olabilir).
    **Yapılanlar:** iki testin assertion mesajı artık yazma ve okuma DB yolunu ayrı ayrı, `media_assets` satır sayısını, uid satırını ve hesap kimliğini taşıyor (`medya_izi` fixture'ı, `_medya_teshisi`). Bir sonraki düşüş kendi kanıtını getirecek. `except Exception` → `(sqlite3.Error, ValueError)` (`binascii.Error` bir `ValueError`); `log_failure` kaldı. Beklenmeyen istisna artık istek seviyesine çıkıyor, bunu `test_persist_preview_beklenmeyen_istisnayi_yutmaz` kilitliyor.
19. **Uzman kuralı alias JSON'u bozuksa uyarı sessizce kayboluyor** (`src/verified_recipes.py:61-62`, `aliases = []` → kural atlanıyor). Yasak kaybı yok; uzman kuralları yalnız uyarı üretir (`:51-56`). Öncelik: düşük–orta.
20. **P0-1b bulguları (25 Eylül 2026, ölçüm: `.tmp/measure_p0_1b*.py`, `.tmp/reports/p0_1b_*.json`). Tasarım T1/T2'de.**
    - **F1: `resolve_food_constraints` paralel bir çözücü.** Registry/katalog eşleşmesini `RuleEngine.check_rules`'tan (`src/quality/rule_engine.py:278-290`) bağımsız yapıyor (`src/quality/food_constraints.py:127-157`) ve P0-1 normalizasyonunu kullanmıyor. Katalog yolunda kullanıcının **ham metni** yasak terim oluyor (`:154`): "fındık alerjisi" → `['fındık alerjisi']`, "fındık, ceviz" → tek terim `['fındık, ceviz']`. Ham terimle metin taraması "Fındıklı kek"i yakalamıyor (`text_avoids_ingredients` → True). Üretim yollarının son `check_rules` kontrolü yakalıyor. Hazır yanıt yollarında (`src/chat_intents.py:78/109/183`, `src/curebot_intent.py`) şu an aday metinlerde bu alerjenler olmadığı için gizli risk olarak duruyor.
    - **F2: Menü taramanın "Güvenli" listesi deterministik kontrolden geçmiyor.** `src/menu_agent.py:84-85` profil özetinin tamamını hem alerji hem hastalık olarak veriyor. Sağlık etiketi süzgeci (`src/quality/food_constraints.py:183-185`) bunu siliyor ve hard_avoid boş kalıyor. Katalog-yalnız alerjenler (fındık, ceviz, badem, midye, karides, buğday) **yazımdan bağımsız** uygulanmıyor. Ölçümde "Fındıklı baklava" düz "fındık" profilinde bile Güvenli bölümünden geçti. Yalnız ham menü metninin uyarıları başa ekleniyor (`src/routers/tools.py:865/926`, `src/curebot_tools.py:552`). Çağrı noktaları: `src/routers/tools.py:864/925`, `src/curebot_tools.py:545`.
    - **Çözülemeyen alerjide 422 ile ürün kilidi.** fıstık (tek başına), antep fıstığı, susam, soya, hardal, kereviz, gluten ve alerji alanındaki "çölyak" `unresolved_profile_items`'a düşüyor. Haftalık plan, menü tarama, buzdolabı, plan-aksiyon ve CureBot araçları 422 dönüyor (`src/routers/tools.py:631/847/908/1001/1251`, `src/curebot_tools.py:134`). Güvenli tarafta ama kullanıcı bu özellikleri hiç kullanamıyor.
      **T1-b (25 Eylül 2026) sonrası:** alerji alanındaki gluten / gluten alerjisi / gluten hassasiyeti / gluten intoleransı / çölyak / buğday / buğday alerjisi artık çölyak kuralına bağlanıyor (`cross_field_aliases`, registry v4), 422 kalktı. "gluten, süt" ve "çölyak, fındık" çözülüyor. Kalan çözülemeyenler: fıstık (tek başına), antep fıstığı, susam, soya, hardal, kereviz → P0-3.
      **P0-3b (27 Eylül 2026, kurucu kararı 27.09 B1) sonrası:** susam, soya, hardal ve kereviz registry kuralıyla çözülüyor (registry v5/v6, bileşik gıda alias'larıyla; 15 fikstür profili 422'den çıktı). 27.09 B2 sonrası fıstık, antep fıstığı ve çam fıstığı da çözülüyor (4 fikstür profili 422'den çıktı). Hâlâ 422: acı bakla/lupin, sülfit, yumuşakça.
      Ölçüm (`.tmp/measure_t1b_gluten.py`, 146 tarif): alerji alanındaki "gluten" önce **146/146** tarifi geçiriyordu (tarif filtresi hiçbirini elemiyordu), şimdi 103 (hastalık alanındaki "çölyak" ile küme eşit). "buğday" 125 → 103: arpa/çavdar/malt fazla bloklaması kabul edildi (provenans gerekçesi).
      `src/menu_agent.py` içindeki geçici özet birleşimi (T2-a `b75d31f`) kaldırıldı; menü denetimi artık yalnız yapılandırılmış profil listelerinden kuruluyor. Menü ölçümü (`.tmp/measure_t2a_menu.py`) Güvenli'de kalan 5/14 → 3/14. Kalan 3: "süt" ve "süt alerjisi" → Sütlaç (F4 katalog boşluğu), Warfarin → Ispanaklı börek (kural şiddeti "avoid" değil, tutarlılık uyarısı).
    - **F4: Katalog boşluğu: "Sütlaç".** `IngredientCatalog().resolve_all("Sütlaç")` → `[]`. Süt alerjisinde `check_rules` sütlacı geçiriyor. Benzer tatlı/yemek adları için katalog taraması gerekiyor.
21. **İki paralel ilaç ad sözlüğü (25 Eylül 2026, M1 ölçümü: `.tmp/measure_m1_ilac.py`).** İlaç adı iki bağımsız yerde tanınıyor:
    - **A:** `src/medical_knowledge/normalizer.py` `LOCAL_MEDICATION_ALIASES`. Kullanan: `check_medication_food_safety` (menü, plan, buzdolabı, araçlar, `src/nodes.py`).
    - **B:** `src/rules/medication_food.yaml`. Kullanan: `profile_matches_medication` (`src/chat_intents.py:26/28/67/145/152`, `src/presentation.py:84-85`).

    B'de **siprofloksasin ve linezolid kuralı yok**. Bu ilaçları kullanan kişi için sohbet/hazır yanıt yolunda ilaç uyarısı çıkmıyor. Aynı Türkçe yazımın iki yere ayrı ayrı eklenmesi gerekiyor (M1'de varfarin/levotiron iki yere de eklendi). **Çözüm sırası:** Alerji için tek çözücü (T1) bittikten sonra ilaç için de tek çözücü kurulsun, A ve B tek kaynaktan beslensin.

    **Kullanıcıya dönük metin sorunu (M1'de bulundu, düzeltilmedi):** "fenelzin", "MAO inhibitörleri" veya "Zyvoxid" yazan kullanıcı linezolid kuralına eşleniyor. İki yerde "linezolid" adını görüyor:
    - `src/ilac_etkilesim.py:102-108` (`yemekte_riskli_ilac_etkilesimi`) şunu üretiyor: `"linezolid: Linezolid/MAOI ile tiramin yüksek gıdalar…"`.
    - Profil özetindeki prompt kuralı (`src/ilac_etkilesim.py` `ilac_etkilesim_ozeti` → `src/profil_utils.py:109/141`) LLM'e `"- linezolid: …"` veriyor. LLM kullanıcıya "linezolid kullandığınız için" diyebilir.

    Metin, kullanıcının yazdığı ilaç adını veya sınıf adını göstermeli. T2-b'de ya da ayrı bir işte düzeltilecek.
22. **Klinik eczacı için kural adayları. Kural yazılmayacak; bu bir soru listesidir.** M1'de bu ilaçlar `unknown` bırakıldı (farklı etken maddeyi mevcut kurala bağlamak klinik karar). Eczacıya sorulacaklar:
    - spironolakton, ACE inhibitörleri (ramipril, enalapril) → potasyum
    - lityum → sodyum/tuz alımındaki değişim
    - siklosporin, takrolimus → greyfurt
    - metotreksat → alkol
    - simvastatin → greyfurt (mevcut atorvastatin kuralıyla tutarlılık)
    - klaritromisin → besin etkileşimi var mı?
    - digoksin → besin etkileşimi var mı?

    Onaylanan her aday `data/catalog_decisions.provenance.json`'a `gerekli_uzman=klinik_eczaci`, `uzman_onayi=onaylandi` ile girer.
23. **`aile_ortak_menu_olustur` (`src/nodes.py:929`) `src/` içinde hiçbir yerden çağrılmıyor.** Yalnız `tests/test_nodes_family_safety.py` kullanıyor. T1-c'de (`610dcf3`) güvenlik deseni burada da düzeltildi (`:1041`, denetime üye alerjileri eklendi), ama ürün yolunda bu kodun bir etkisi yok. Bugün `unresolved` toplanıyor (`:955`) ama hiçbir yerde kullanılmıyor.
    **Kurucu kararı (25 Eylül 2026): SİLİNMEZ, bağlanmamış özelliktir.** Router'a bağlanmadan önce üç şart:
    - `mentor-architect` tasarımı (diyagram + onay; yeni router/uç nokta mimari birimdir).
    - `family_profiles` için `unresolved_profile_items` doluysa **422 kapısı** (diğer üretim yollarıyla aynı fail-closed davranış).
    - **Aile üyesi başına KVKK açık rızası.** Rıza veri sahibinden alınır; hesap sahibinin üye adına (temsilen) verdiği rıza yeterli değildir.
24. **ICD-11 LLM kullanımı: sağlık verisinin yurt dışına aktarımı (KVKK, avukata sorulacak) + ilke 1 ihlali riski (karar yolunda LLM).** Ölçüm (26 Eylül 2026, salt okuma):
    - **(a) Tetikleyiciler.** Tek çağrı noktası `profil_ozeti_olustur` (`src/profil_utils.py:100`). Bu fonksiyonu tek kişi ve çoklu kapsamda her profil snapshot'ı çağırır (`src/profile_context.py:217,225`); aile kapsamı ham listeyi kullanır (`:210`, `src/profil_utils.py:131`). Snapshot'ı çözen akışlar: haftalık plan, menü tarama, buzdolabı, plan aksiyonları (`src/routers/tools.py:584-1243`), market (`src/routers/grocery.py:39,100`), medya (`src/routers/media.py:67,91`), CureBot araçları (`src/curebot_tools.py:90,110`), sohbet (`src/profile_context.py:294`), gizlilik router'ı (`src/routers/privacy.py:53`).
    - **(b) Gönderilen.** Profilin **tüm hastalık listesi**, virgülle birleştirilmiş ham kullanıcı metni olarak (`ham_metin`, `src/profil_utils.py:55,60`), `invoke_with_model_fallback` ile Gemini'ye. Listedeki tek bir öğe `_ICD11_COMMON_MAP`'te yoksa, haritada olanlar da dahil hepsi gönderilir (`:50-55`). Başka profil alanı, ad veya hesap kimliği gönderilmez. Şablon: `PATIENT INPUT: <hastalık1>, <hastalık2>` + JSON `[{"orijinal", "icd11"}]` isteği. Sonuç, anahtarı küçük harfli hastalık listesi olan `icd11_cache` tablosuna **süresiz** yazılır (`:35-37,87`).
    - **(c) Karar veriyor mu? Bugün hayır.** Çıktı yalnız `profile_summary` metnine girer (`src/profil_utils.py:117`). Bu metin LLM prompt'larına (`src/nodes.py:173,709,802`, `src/menu_agent.py:146`, `src/routers/tools.py:662`, `src/curebot_tools.py:669`) ve yerel RAG sorgusuna (`src/nodes.py:531`, embedding yerel HuggingFace, `src/memory.py:67`) gider. Deterministik denetimler yapılandırılmış `snapshot.quality_profile()` listelerini kullanır (`src/profile_context.py:100-109`, `src/nodes.py:283,790`). Menü denetimi T1-b'den beri yalnız yapılandırılmış listelerden kurulur. **Tek istisna:** çağrılmayan `aile_ortak_menu_olustur` özet metnini hastalık ve alerji olarak denetime veriyor (`src/nodes.py:958-961`, §11.4-23). Router'a bağlanırsa LLM çıktısı karar yoluna girer.
    - **(d) Deterministik kapsam** (`_ICD11_COMMON_MAP`, 11 anahtar, tam eşleşme): `profiles.py` hastalık girişleri 2/3 (%67; "kronik böbrek hastalığı" LLM'e gider), registry hastalık `profile_aliases` 2/9 (%22), `condition_aliases` yazımları 8/54 (%15). `condition_aliases` (13 anahtar) üç kümenin de %100'ünü tanıyor. Ancak bu döngüsel bir ölçüm (aynı kaynaktan türetilmiş), ve `heart`/`liver` gibi kaba anahtarlar tek bir ICD-11 koduna uzman eşlemesi olmadan bağlanamaz.
    - **(e) Hata davranışı: sessiz geçiş, fail-closed değil.** Hata veya timeout olursa `log_failure` çağrılır ve ham adlar `title()` ile döndürülür (`src/profil_utils.py:89-93`). Bu yedek sonuç da **süresiz önbelleğe** yazılır (`:92`); geçici bir hata o hastalık kombinasyonu için ICD çevirisini kalıcı olarak kapatır. Karar yolunu etkilemediği için güvenlik açısından zararsız, ama ilke 10'un karşı örneği.
    - **Önerilen yön:** deterministik eşleme öncelikli (condition_aliases anahtarı → uzman onaylı ICD-11 kodu). LLM yalnızca "öneri → uzman onayı" hattında, çevrimdışı çalışır; canlı istek akışında sağlık verisi dışarı gitmez (ilke 7, 12).
    - **Çözüldü (canlı akış):** LLM çağrısı kaldırıldı. `icd_11_cevir` yalnız `_ICD11_COMMON_MAP` ile çalışıyor; haritada olmayan ad kodsuz ve ham kalıyor, `title()` ve uydurma kod yok (`src/profil_utils.py`, test: `tests/test_icd11_deterministik.py`). **Açık kalan:** sağlık verisi (`profile_summary` içindeki hastalık/alerji) menü, plan ve CureBot üretim prompt'larında Gemini'ye gidiyor. **Avukat sorusu #1:** yurt dışı aktarım için açık rıza yeterli mi? Cevaba göre yerel/açık model değerlendirilecek.
    - **Çözüldü (`bacdfbd`): okuma/yazma kaldırıldı, tablo migration ile boşaltıldı; DROP ayrı karar.** `icd_11_cevir` önbelleğe dokunmuyor. `src/db/icd11.py` ve re-export'lar silindi. Alembic `20260926_0010` `DELETE FROM icd11_cache` çalıştırıyor, downgrade no-op (türetilebilir önbellek, geri yükleme yok).
    - **Açık kalan: yalnız `_ensure_db` ile açılan DB'ler.** Uygulama açılışında Alembic çalışmıyor (`src/`, `run.py`, `api.py`'de `alembic` yok). Prod'da runbook adım 5 `alembic upgrade head`'i elle çalıştırıyor (`docs/DEPLOYMENT_RUNBOOK.md:17`), `/ready` da production'da `alembic_version != head` ise kırmızı (`src/readiness.py:58-60`); prod 0010'u almak zorunda. Yerel dev DB (26 Eylül) `alembic_version = 20260921_0008`'de ve `icd11_cache`'te 13 satır var. 0009 kolonu `_ensure_db` tarafından eklendiği için düz `upgrade head` 0009'da "duplicate column" ile durur (kod okumasından çıkarım; çalıştırılmadı). **Öneri:** geliştirici DB'leri için yedek → `alembic stamp 20260922_0009` → `alembic upgrade head`. Kalıcı çözüm: tabloyu iki otoritede birden DROP etmek (`_ensure_db` + migration, tek karar); bu soru ortadan kalkar. **DROP kararı: sonraki migration ile.** Yerel dev DB 26 Eylül'de yükseltildi: yedek `.tmp/db_backup_20260926/`, `alembic stamp 20260922_0009` → `upgrade head`; sonuç `alembic_version = 20260926_0010`, `icd11_cache` 0 satır, `_ensure_db` hatasız.
25. **Model değişikliği politikası:** yeni LLM/VLM yalnız kendi Türkçe değerlendirme setimizde (promptfoo, planlı) ölçülerek alınır. Tıbbi fine-tune modeller karar yoluna girmez (ilke 1). QR çözümü deterministik kütüphane ile yapılır, model kullanılmaz.
26. **Veri azaltma (26 Eylül ölçümü): sağlık verisi taşıyan 13 canlı LLM satırı; EVET 2, BELİRSİZ 7, HAYIR 4.** Bütün çağrılar `invoke_with_model_fallback` (`src/llm.py:64`) üzerinden geçiyor. "Yalnız türetilmiş kısıt listesi yeter mi?" sorusunun cevabı:

    | Satır | Giren | Yeter mi |
    |---|---|---|
    | `nodes.py:179` supervisor | tam özet + hafıza + sohbet | EVET (boolean bayrak) |
    | `curebot_intent.py:689` planlayıcı | yalnız boolean + mesaj | EVET (zaten minimal) |
    | `nodes.py:261` diyetisyen, `:577` denetmen, `:765`/`tools.py:662` plan, `:1139` mutfak, `menu_agent.py:181,217,310`, `graph.py:114,117` CureBot ajanı, `tools.py:1292,1346,1415`+`curebot_tools.py:357` plan aksiyonları | tam özet (veya `quality_profile()` JSON) + `hard_avoid` | BELİRSİZ (diyabet/HT/böbrek için kategori etiketi gerekir) |
    | `nodes.py:224` triyaj, `:853` şef, `:1164` raporlayıcı, `curebot_intent.py:1050` doğal yanıt | tam özet / ham listeler; şefte hastalığa özel talimat (`:823-824`) | HAYIR |

    Kapsam dışı: `nodes.py:1032` (bağlı değil), `scanner.py:309,340` ve `economist_agent.py:53,102` (sağlık verisi yok). Serbest metin 3 akış ailesinde kaçınılmaz (CureBot mesajı, klasik graf sohbet geçmişi, plan aksiyonu `sebep`). `resolve_food_constraints` çıktısı 6 prompt ailesine zaten gidiyor, ama ham özetin **yanında**.
    **İlke: LLM'e teşhis değil, kısıt gider.** Hastalık/ilaç adı gerekiyorsa takma ad (‹KOŞUL_A›) gider, yanıtta yerelde geri yazılır. Tasarım taslağı: `docs/design/t3_veri_azaltma.md` (onay bekliyor).
    **İlke 1 çelişkileri (ürün kararı bekliyor):** `nodes.py:224` triyaj (LLM klinik çelişki çözüyor), `nodes.py:1164` raporlayıcı (LLM ADIME 'Diagnosis' yazıyor; tıbbi cihaz yazılımı riski, avukat listesine). **Öneri:** triyaj LLM kararı kaldırılır, raporlayıcı deterministik şablon + tanıyı diyetisyen yazar.
27. **Harici LLM sağlayıcı politikası (kurucu metni, 26 Eylül 2026).**
    - Canlı kullanıcı akışı: yalnız Gemini (ücretli katman doğrulanacak, kurucu kontrol ediyor); yeni sağlayıcı canlı akışa girmez.
    - Verisiz işler (promptfoo, çevrimdışı alias hattı; girdi yalnız malzeme adı / sentetik vaka): NVIDIA API katalog, EVREN vb. kullanılabilir; her sağlayıcı için kullanım koşulları özeti, veri saklama/eğitim maddesi ve kullanım yeri buraya yazılır.
    - Alias hattında konsensüs en az 2 model ailesi; yoksa `tek_aile` işaretli, otomatik değil.
    - DeepSeek'in kendi API'si hiçbir iş için kullanılmaz.
    - API anahtarları yalnız `.env`'de.
    - **Kayıtlı sağlayıcılar (verisiz işler):** henüz yok. Bugün yalnız Gemini (`GOOGLE_API_KEY`) tanımlı; P0-3b hattı tek aile modunda çalışıyor.
    - Test ağ kilidi (`tests/conftest.py` `_test_ag_kilidi`): pytest süreci içindeki yerel olmayan senkron socket bağlantısı, yerel olmayan host adı çözümlemesi (Windows asyncio bağlantıları dahil) ve `src.llm.build_llm` ile gerçek LLM istemcisi kurulumu engellenir; ürün kodu hatayı yutsa bile test teardown'da kırmızı olur. **Kapsam dışı (bilinen açıklar):** E2E'nin ayrı süreçte başlattığı sunucu ve tarayıcı, sayısal dış IP'ye asyncio bağlantısı, UDP, doğrudan `_socket` kullanımı, oturum kapsamlı fixture'ların kurulumu ve `src/llm.py` içindeki import anında kurulan (şu an kullanılmayan) `llm`/`fast_llm` nesneleri.
28. **Borç listesi (kurucu kararı 27.09 B7).**
    - **CureBot serbest yanıt sayı temizliği** (`src/routers/chat.py` ~1423 doğal hızlı yol, ~1568 araç döngüsü): klinik sayı süzgeci bu iki yolda yama düzeyinde. Kalıcı çözüm Görev 4 yapısal çıktısıyla. Sahip: backend; zaman: beta öncesi.
    - **Denetmen `SAFE: NO` gerekçesi serbest metin olarak `RiskClassified` metadata'sına giriyor** (`src/nodes.py` ~625/670; klinik karar kaydına gider). Hedef: sabit gerekçe kodu (serbest metin yok). Sahip: backend + klinik güvenlik incelemesi; zaman: beta öncesi.
    - **Known-debt dosyaların büyümesi:** `wc -l` (27.09): `src/nodes.py` 1189 (B5 sonrası 1188; CLAUDE.md kaydı güncellendi), `src/routers/tools.py` 1462, `src/routers/chat.py` 1646. Yeni davranış bu dosyalara eklenmez, dokunulan kod modüle taşınır. Sahip: backend; zaman: çekirdek dondurma (Görev 8) öncesi ölçüm, bölme beta sonrası.
    - ~~**Denetmen yeniden deneme sonrası kullanılabilirlik**~~ — **çözüldü (B5, `0f90a95`)**: sonuç son denetim turundan belirlenir, önceki tur izi kalır (`9e0bc81`, `8bcfec5`, `0f90a95`).
    - **B6 — sohbet sayı kaydetmez** (`efd8253`, `2155279`; kurucu kararı 27.09 öğlen: (c) kalır): `makro_ekle` sohbetten kalori/makro sayısı kaydetmez, hesaplanamayan alanlar sayılır, takip kartı ve `makro_ozeti` "hesaplanamadı" der; kalori takip kartından. (b) şemalı malzeme çıkarımı + USDA → plan Görev 4. Sahip: backend.
    - **`src/curebot_tools.py` satır sayısı:** 721 (`wc -l`, 27.09; 800 tavanına yakın). Yeni araç davranışı ayrı modüle. Sahip: backend.
    - ~~**B3**~~ — **yerel dev DB'de uygulandı** (`e60fe94`); prod adımı `docs/DEPLOYMENT_RUNBOOK.md` Deployment Öncesi madde 8.
    - ~~**B2**~~ — **uygulandı** (registry v7): yalın fıstık = yer + Antep + çam fıstığı, genişletilmiş kurucu tohumu; kapsam koruması "LLM'e soruldu, satır dönmedi" kodları kurucu tohumuyla denetler (`sorulan_kodlar`, parti bazlı ayrıştırma eşiği).
    - **Kapsam denetimi açıkları (B2 incelemesi, DÜŞÜK):** `sorulan_kodlar` birikimi fikstür/registry değişince geçersiz kılınmıyor (fikstür özeti + registry sürümü yanına yazılmalı); `yer_fistigi` kapsam dışında (yalın "fıstık" profilinin yer fıstığı kısmını motor engelliyor, kapsam doğrulamıyor); `avoided_ingredients_in_text` yalın "fıstık" kelimesini eşliyor, "fıstığı" çekimini kaçırıyor (`check_rules` yakalıyor; `src/quality` metin eşleyicisi — mimari kapı). Sahip: backend; zaman: beta öncesi.
    - **T3-F2 kalanları (`fa749d8`, 27.09).** (a) CureBot araç sonucu LLM'e ToolMessage olarak dönüyor; `ogun_degistir` çözülemeyen-profil mesajı hastalık adını taşıyor (kanarya `curebot_ajan: ["hastalik"]`). Çözüm: araç LLM'e adsız metin döner, kullanıcı metni ayrı; kapının fail-closed tespiti birlikte güncellenir. (b) Kapsam dışı kalan ham profil yolları: triyaj + raporlayıcı (F4), CureBot doğal yanıt + `curebot_intent.py` onarım bulgusu (F3), `aile_ortak_menu_olustur` (ham `profil_ozeti_listesi`), denetmende yerel RAG'ın ilaç adıyla getirdiği alıntılar, `nodes.py:375` governance metadata'sında ham `found_risks`. (c) Kalite: diyabet/HT için şef ve plan talimatları kaldırıldı; onaylı `llm_etiketi` gelene kadar "genel dengeli" (diyetisyen listesi; promptfoo Görev 7 öncesi/sonrası ölçer). (d) İlaç zamanlama/tutarlılık nüansı (warfarin, levotiroksin, siprofloksasin) nötr "dikkat" satırına indi; `notr_kisit` eczacı onayı bekliyor. Sahip: backend + klinik; zaman: (a)(b-aile/RAG/metadata) beta öncesi, F3/F4 planına göre.
    - **Güvenlik çekirdeği 2 kalanları (`9b685b0`, `ce1ea22`, registry v11).** (a) ~~`_EKLER` hâl eklerini kapsamıyor~~ — **çözüldü (G4a K1)**: `_HAL_EKLERI` eklendi, fikstür taraması `.tmp/reports/k1_hal_eki_tarama.txt` (yeni eşleşmelerin hepsi yalın hâli zaten eşleşen kelimenin çekimi); menü malzemeleri yapısal ve yalın. ~~Bileşik kelime "Sütlaç"~~ — **çözüldü (G4a-ek, registry v17)**: Türk mutfağı yemek adı tablosu `tohum.py` `_YEMEK_KESIN` (sütlü tatlılar, hamur işleri, bulgurlu köfteler, cevizli mezeler, adında "balık" geçmeyen balıklar → grup alias'ı, menüde Kaçın) ve `_YEMEK_TEYIT` (kebap/döner marinesi, börek/pide peyniri, köfte galetası, barbunya, sushi; serbest metinde başka kelimenin başı olan kek/pişi/açma/pasta/dondurma/salmon/barbun ve "glutensiz ekmek ile sandviç" ve "yumurtasız sebzeli mücver" kilitleri nedeniyle sandviç/mücver → grubun yeni `teyit_aliases` alanı → `ResolvedFoodConstraints.teyit_ingredients`, YALNIZ menüde tabanı "teyit"e çeker, tarif/üretim metni denetimini değiştirmez); her satır provenans (`alias_onerisi` / `teyit_aliasi_ekleme`) + diyetisyen CSV. Kapsam testi `tests/test_yemek_adi_tohumu.py`. Serbest metinde yaygın kelime olan "lokma" ve profil muafiyeti olmayan yumurta:kek/krep, süt:krep bilinçli olarak yalnız teyit. (b) Diyetisyen kararı bekleyen fazla/eksik engelleme soruları `scripts/catalog_pipeline/tohum.py` `DIYETISYEN_SORULARI` (24 soru; buğday alerjisinde "glutensiz" muafiyeti, soymak fiili, dolmalık biber, hindistan cevizi, pirinç makarnası dahil). (c) Bilgi: açık "yer fıstığı" profili artık Antep fıstıklı ürünü ve pesto'yu engellemiyor (eski ham iğne yayılımı sahteydi; değişmez #1/#2 ile uyumlu). Sahip: backend + diyetisyen; zaman: (a) beta öncesi, (b) açık beta öncesi onay paketi.
    - **G4 yapısal çıktı — gerçek Gemini şema uyumu (27.09 elle doğrulama).** Pydantic'in ham JSON şeması (`$defs`/`$ref`, `maxLength`/`minLength`/`maxItems`, `default`, `title`) gerçek API'de `400 INVALID_ARGUMENT` aldı: G4a menü hattı canlıda her istekte düşerdi (testler sahte istemciyle geçiyordu). Düzeltme: `src/llm.py` `gemini_semasi()` düz şema (inline, yalnız type/properties/required/items/enum/description) gönderir; sınırlar yanıt üzerinde aynı pydantic modeliyle doğrulanır (uymayan = `StructuredOutputError`). Doğrulama script'i test değil (ağ kilidi); sonuç `.tmp/reports/g4aek_gemini_sema.txt` (2 çağrı, sentetik menü, `200 OK`, iki şema da geçerli). Yeni şema eklenince aynı elle doğrulama tekrarlanır; kalıcı kontrol G7 eval'inde.
    - **Üretilen metin denetiminde sağ sınır yok (G4a-ek incelemesi).** `src/quality/food_constraints.py` `_avoid_pattern` yalnız sol sınır koyar. Bu yüzden kısa kök başka kelimenin başına da uyar: "mantı" → "mantıklı", "kalkan" → "kalkanı", "kısır" → "kısırlaştır". Kurucu kararı 27.09 gece: mantı kesin listede kalır, fazla engelleme kabul edildi. Düzeltme G7 ölçümünden sonra yapılacak: önce testler, sonra kapıda gevşeme denetimi. Desen değişikliği başka terimlerde gevşeme yaratabilir.
    - **Kararsız test:** `tests/test_persistence.py::test_menu_scan_stores_preview_by_uid_not_base64` tam koşuda ara sıra kırılıyor (medya satırı var, UID satırı yok), tek başına geçiyor; iki kez görüldü (27.09). Sahip: backend.
    - **Diyetisyen CSV'si:** `.tmp/catalog_proposals/diyetisyen_paketi.csv` başlık, "fazla engelleme olabilir" notları ve sorular artık koddan üretilir (`tohum.DIYETISYEN_BASLIK` / `DIYETISYEN_SORULARI`); B1'de elle eklenen satırlar `--apply` ile silinmişti.

### 11.5 KLİNİK KURAL KAPSAMI (yüksek öncelik — diyetisyen kararı, kod kararı değil)

**Kural yazılmayacaktır.** Aşağıdaki boşlukların her biri klinik içerik gerektirir ve
uzman onayı olmadan registry'ye kural eklenmesi yasaktır. Bu bölüm bir **görev listesi
değil, bir kapsam beyanıdır**: ürünün bugün ne yaptığını ve **ne yapmadığını** kayda
geçirir.

#### 11.5.0 Onay politikası

`data/catalog_decisions.provenance.json` içindeki her karar bu tabloya göre onaylanır:

| Değişiklik türü | Merge için | Açık Beta öncesi |
|---|---|---|
| Kısıtlama yönü (daha çok bloklar: ad/alan eşlemesi, alias ekleme) | Kurucu geçici onayı (`onay_turu=gecici_kisitlama`) | Uzman onayı (`uzman_onayi=onaylandi`) |
| Gevşetme (bloklamayı kaldıran/daraltan) ve hastalık kuralları (yeni kural veya kural içeriği) | **Uzman onayı şart**, kurucu onayı yetmez | — |
| İlaç ad / sınıf eşlemeleri | Kurucu geçici onayı (kısıtlama yönündeyse) | **Klinik eczacı** onayı (`gerekli_uzman=klinik_eczaci`) |

Alan eşlemeleri (`tur=alan_eslemesi`, ör. T1-b'de alerji alanındaki gluten/buğday →
çölyak kuralı) mevcut bir kuralın içeriğini değiştirmez, yalnız başka bir alandaki
yazımı ona yönlendirir. Bu yüzden kısıtlama yönü sayılır; onaylayan
`gerekli_uzman=diyetisyen`'dir.

#### 11.5.1 Registry v6'da ne var, ne yok

`src/rules/food_constraints.json` (`food_constraints:v7`) **15 kural** içerir:
12 alerji/hassasiyet (inek sütü, laktoz, yumurta, yer fıstığı, Antep fıstığı, çam fıstığı, kabuklu deniz ürünleri,
balık, hardal, kereviz, soya, susam) + 3 hastalık (çölyak/gluten, gut/sakatat, kronik böbrek/inceleme).
v4 → v5: hardal/kereviz/soya/susam grup + kuralı ve bileşik gıda alias'ları (kurucu kararı 27.09 B1; kısıtlama yönü, diyetisyen onayı açık beta öncesi bekliyor).
v5 → v6: yalnız alias ("baharat" → hardal/kereviz, "hummus" → susam; B1 bağımsız incelemesi, kural sayısı aynı).
v6 → v7: pistachio + pine_nut grup/kuralı, yer fıstığı kuralına yalın "fıstık" profil yazımı; yalın "fıstık" = yer + Antep + çam fıstığı; genişletilmiş kurucu tohumu (baklava, künefe, fıstıklı lokum/dondurma, şam fıstığı; iç pilav, dolma, midye dolma, pesto, dolmalık fıstık) (kurucu kararı 27.09 B2; kısıtlama yönü, fazla engelleme olabilir, diyetisyen onayı bekliyor).
v3 → v4 farkı yalnız çölyak kuralındadır: `cross_field_aliases.alerjiler` (7 yazım) ve
alerji dilinde `cross_field_message`. Kural sayısı ve kural içeriği aynıdır.

**Kural bulunmayan hastalıklar:**

| Alan | Durum |
|---|---|
| Varfarin / K vitamini | Registry'de **kural yok** (ilaç katmanında var — bkz. 11.5.3) |
| Diyabet | **Hiçbir deterministik katmanda kural yok** |
| Hipertansiyon / sodyum | **Hiçbir deterministik katmanda kural yok** |
| Gut | Yalnızca **sakatat** kapsanıyor; deniz ürünü/pürin yükü kapsanmıyor |

Programatik doğrulama: hiçbir kuralın `profile_aliases` listesinde `diyabet`,
`diabetes`, `hipertansiyon`, `tansiyon`, `varfarin` veya `warfarin` **geçmiyor**.
`condition_aliases` içinde `diabetes` ve `hypertension` girdileri vardır; bunlar
yalnızca profil metnini normalize eder, **hiçbir kuralı tetiklemez**.

#### 11.5.2 Katalogda okunmayan alanlar

`ingredient_catalog:v1` (76 girdi) kuralların okuduğu alanlar yalnızca:
`allergens`, `gluten_status`, `purine_level`, `tags`.

**Hiçbir kural tarafından okunmayan alanlar:** `vitamin_k_level`, `ckd_caution_tags`,
`milk_product`. Yani katalogda veri var, onu kullanan kural yok — alan varlığı
kapsam sanılmamalıdır.

#### 11.5.3 Varfarin: deterministik kapsam ilaç katmanındadır, gıda registry'sinde değil

Varfarin **kapsanıyor**, ama ayrı bir katmanda:
`src/medical_knowledge/data/high_risk_medications.json:5-10`
(`warfarin-vitamin-k-consistency:v2`), `check_medication_food_safety` üzerinden.
Çağrı noktaları: `src/nodes.py:19` (import), `src/nodes.py:316`, `src/nodes.py:419`,
`src/grocery/health.py:26`, `src/ilac_etkilesim.py:104`.
Kural metni `src/rules/medication_food.yaml:27,37`'de de yankılanır.

**Diyabet ve hipertansiyonun böyle bir karşılığı yoktur — hiçbir deterministik
katmanda kural yok.**

#### 11.5.4 Doğrulama görevi: kullanıcı diyabet / hipertansiyon / varfarin seçerse ne görüyor?

Bu bölüm **salt rapordur; bu tur hiçbir düzeltme yapılmamıştır.**

**(a) LLM'e hastalığa uygunluk üretmesi söyleniyor, üretileni doğrulayan bir katman yok.**

| Dosya:satır | İçerik |
|---|---|
| `src/nodes.py:734` | "sugar-free alternatives for diabetics" |
| `src/nodes.py:823-824` | "if the patient has 'hipertansiyon' … you MUST strictly reduce or eliminate salt (tuz) … add a 'Chef's Medical Note'" / "If they have diabetes, remove added sugar" |
| `src/nodes.py:1005` | çıktının "MUST be BOTH sugar-free and gluten-free" olması isteniyor |
| `src/nodes.py:1122` | "sugar for a diabetic" |

Bu talimatların çıktısını doğrulayan **deterministik bir kontrol yoktur**: menü/tarif/plan
grafiği yalnızca `RuleEngine.check_rules` üzerinden geçer ve o motorda diyabet veya
hipertansiyon kuralı bulunmaz (11.5.1). Yani "şekersiz" veya "tuzu azaltılmış" iddiası
**üretim anında LLM'e bırakılmıştır.**

Aynı prompt'ların içindeki kısmi hafifletme: `src/nodes.py:1009` ve `src/nodes.py:1124`
"do not claim clinical certainty" der.

**(b) İddia yumuşatma katmanı yalnızca sohbet yolunda çalışıyor.**

`soften_generated_guidance` (`src/presentation.py:146`; temizleme `src/presentation.py:165-183`)
yalnızca iki yerden çağrılıyor: `src/chat_response.py:85` ve `src/curebot_intent.py:847`.
**`src/nodes.py` (menü/tarif/plan grafiği) ve `src/routers/tools.py` bu fonksiyonu hiç
çağırmıyor** — `src/routers/tools.py:50` yalnızca `format_rule_risks_for_user` ve
`user_facing_safety_guidance` import eder. Asimetri budur: aynı iddia sohbette
yumuşatılır, menüde yumuşatılmaz.

**(c) Deterministik metinler uygun şekilde temkinlidir.**

| Dosya:satır | İçerik |
|---|---|
| `src/presentation.py:30-31` | `DIABETES_GUIDANCE` — "… tercih etmek daha uygun olur." (öneri dili, garanti değil) |
| `src/presentation.py:43-44` | `WARFARIN_GUIDANCE` — "… tamamen kesmek yerine …" (tutarlılık mesajı) |
| `src/presentation.py:174-175` | "warfarin etkileşimi yaratmayacak şekilde" → "Warfarin kullanımı açısından uzmanla değerlendirilmek üzere" olarak **aktif olarak yeniden yazılıyor** |
| `src/curebot_intent.py:829-841` | sayısal sodyum/potasyum limitleri niteliksel yönlendirmeyle değiştiriliyor |
| `src/chat_intents.py:23,29,153,155` | diyabet/varfarin niyet eşleşmesi → yukarıdaki temkinli metinlere yönlendirir |
| `src/messages.py:63` | "Diyabetime uygun akşam yemeği öner" — **kullanıcı tarafı öneri çipi**, ürün iddiası değil |

**Özet bulgu:** Arayüzdeki sabit metinlerde "bu hastalığa uygun/güvenli" iddiası
üretilmiyor; risk **LLM üretimi menü/tarif/plan yolundadır** ve orada hem doğrulayıcı
kural hem yumuşatma katmanı yoktur. Kapatma kararı klinik onaya bağlıdır.

---

## 12. Operasyonel Dersler (YENİ)

Bu bölüm kod hakkında değil, **bu projede nasıl çalışıldığı** hakkındadır. Üç kuralın her biri **yaşanmış bir başarısızlıktan** türetilmiştir ve yeni bir session'ın veya dış danışmanın bunları tekrarlamaması zorunludur.

### 12.1 Arka plan agent raporları bağımsız doğrulama olmadan kabul edilmez

**Ne oldu:** Paralel çalıştırılan arka plan agent'ları rate limit'e takıldığında, **uydurma / doğrulanmamış bulgular** üretti. Rapor biçimsel olarak kusursuz görünüyordu — dosya yolları, satır numaraları, "kanıt" alıntıları. Bağımsız kontrol edildiğinde bir kısmının karşılığı diskte yoktu.

**Kural:** Hiçbir denetim/inceleme raporu — bir agent'tan, bir alt-agent'tan veya bir dış modelden gelsin — **bağımsız doğrulama olmadan kabul edilmez.** Her bulgu, dosyanın kendisi okunarak teyit edilir. "Agent şöyle dedi" bir kanıt değildir.

**Neden önemli:** Bu proje klinik karar desteği üretiyor. Uydurma bir "güvenli" raporu, gerçek bir açığı kapatılmamış bırakır.

### 12.2 3. parti skill/plugin kurulumu tek tek ve denetlenerek yapılır

**Ne oldu (ECC vakası):** Tek bir komutla **407 skill + 143 agent + 34 hook** incelenmeden kuruldu. Hiçbiri okunmadı, hiçbirinin organizasyonu doğrulanmadı. Sonradan temizlendi.

**Kural — toplu/denetimsiz kurulum YASAKTIR.** Her 3. parti skill/plugin:
1. **Tek tek** kurulur.
2. `SKILL.md` (veya eşdeğeri) **okunur**.
3. Yayıncı organizasyonu **doğrulanır**.
4. Hangi tool'lara eriştiği ve hangi hook'ları kurduğu **açıkça bilinir**.

**Neden önemli:** Bir hook `PreToolUse` seviyesinde çalışır ve her dosya yazımını görür. Okunmamış bir hook, okunmamış bir kod değil — **okunmamış bir yetkidir.**

### 12.3 "Testler geçti" ham pytest çıktısı olmadan kabul edilmez

**Ne oldu:** Bu kural birkaç kez çiğnendi. Uyarı sayıları yanlış raporlandı, "X geçti" denildi ama komut hiç koşmadı, commit'ler atlandı. Ayrıca PowerShell'in `Measure-Object -Line` sayımının `wc -l`'den **düşük** çıktığı (chat.py 1507 vs 1646) tespit edildi — yani ölçüm aracının kendisi de yanlış rapor üretebiliyor.

**Kural:**
- **Tahmini sayı yasaktır.** "Yaklaşık 1100 test" gibi bir ifade yazılmaz.
- Test iddiası **yalnızca pytest'in bastığı ham son satır** yapıştırılarak kurulur. Kendi hesaplanan bir toplam kabul edilmez.
- Aynı disiplin diğer ölçümler için de geçerlidir: satır sayısı `wc -l` ile, tablo sayısı canlı `sqlite_master` sorgusuyla, commit hash'i `git log` ile alınır.
- Bu dokümanın kendisi de bu kurala tabidir — başlıktaki blok pytest'in ürettiği satırın birebir kopyasıdır.

**Neden önemli:** Bir "yeşil" iddiası, bir sonraki kararın zeminidir. Yanlış zemin, üstüne inşa edilen her şeyi çürütür. Bu dosyanın önceki sürümündeki üç yanlış iddia (§ belge başı) tam olarak bu şekilde oluştu.

### 12.4 Türetilmiş çalışma kuralları

- **Her madde: ayrı test + ayrı onay + ayrı commit.** Toplu commit yoktur.
- **Kurucu onayı olmadan commit atılmaz.**
- **`--apply` içeren hiçbir script Kurucu'nun ayrı ve açık onayı olmadan çalıştırılmaz.**
- **Yeni bağımlılık eklemeden önce gerekçelendirilir.**
- **Tek seferlik script'ler silinmez, `scripts/oneoff/` altına taşınır.**
- **Hiçbir "kod kanıtı" uydurulmaz** — her iddia gerçek dosya okumasına dayanır.
- **Etki ölçümü kod çalışma ağacındayken yapılır; stash'teki kod ölçülmüş sayılmaz.** Bir `git stash` içindeki değişiklik import edilmez, dolayısıyla ölçüm onu görmez. Karşılaştırma yapılacaksa her iki taraf da sırayla çalışma ağacına yazılır (ör. `git show HEAD:<yol>` ile geçici takas + `finally` ile geri yazma) ve ölçüm iki kez koşulur.
- **Yerel ve push edilmemiş commit'te yanlış gruplama olursa kurucu onayıyla `reset --soft` yapılabilir; ağaç hash eşitliği doğrulanır. `--amend` yasağı sürer.** Önce ve sonra `git rev-parse HEAD^{tree}` alınır; iki hash aynı olmalıdır. İlk uygulama 25 Eylül 2026, T1-b: PowerShell'de satır içi commit mesajı reddedildi, stage'deki kod docs commit'ine girdi (`52abafb`). Soft reset ile `f5a1ebb` (kod) ve `12bde36` (docs) olarak ayrıldı, ağaç `f897034d1af890c29e33d4f2668fd4ebcf69f453` iki durumda da aynı. Çok satırlı commit mesajı PowerShell'de dosyadan verilir: `git commit -F .tmp/msg.txt`.

### 12.5 Kalıcı güvenlik kapısı (`tests/safety_gate/`)

**Kural: hızlı kapı kırmızıysa commit yok; tam kapı kırmızıysa push yok. Taban yalnız `update_baseline` ile güncellenir.**

```bash
python -m pytest -q -m safety_gate_hizli tests/safety_gate   # hızlı kapı, commit öncesi
python -m pytest -q -m safety_gate tests/safety_gate         # tam kapı, push öncesi ve CI
git config core.hooksPath .githooks                          # repo başına bir kez: pre-push tam kapıyı çalıştırır
python -m tests.safety_gate.update_baseline --reason "<neden>"            # yalnız sıkılaşma
python -m tests.safety_gate.update_baseline --reason "..." --allow-release --provenance <decision_id>
```

- **Neden var:** P0 serisinin etki ölçümleri `.tmp/measure_*.py` ile elle yapıldı. Kapı bu ölçümleri kalıcı teste çevirir. Bir değişiklik tek bir tarifi, çözücü sonucunu, menü vakasını veya ilaç eşleşmesini **gevşetirse** paket kırmızı olur. Sıkılaşma yeşil kalır, terminalde `safety_gate: tabandan fark` bölümünde raporlanır (tam liste `.tmp/reports/safety_gate_rapor.txt`).
- **Kapsam, kilitlenen yollar:** (1) tarif yolu `suz_tarifleri`, 146 tarifin donmuş fikstürüyle geçici SQLite üzerinden; (2) `resolve_food_constraints_from_snapshot` (`hard_avoid ⊇`, kural id `⊇`, `unresolved ⊆`); (3) menü doğrulayıcı `menu_danismani`, LLM mock'lu en kötü senaryo (tabanda 3/14 Güvenli'de kalıyor); (4) iki ilaç yolu: A `check_medication_food_safety`, B `profile_matches_medication` (§11.4-21). Profil seti tek dosyada: `tests/safety_gate/profiles.py` (67 tarif/çözücü profili, 14 menü vakası, 38 ilaç yazımı).
- **İki kademe (P0-3a sonrası):** hızlı kapı `tests/safety_gate/test_hizli_kapi.py` — veri, çözücü (tüm profiller), ilaç, `llm_payload`, sessiz düşme + tarif yolunda sabit örneklem (`profiles.HIZLI_TARIF_ORNEKLEMI`, her normalizasyon özelliğinden bir temsilci) ve örneklemde çapraz yol değişmezi. Tam kapı bütün yolları ve profilleri koşar; `.githooks/pre-push` onu her push'ta çalıştırır. **`git push --no-verify` yasaktır.** Örneklemin kaçırabileceği sınıf (yalnız nadir bir yazımı etkileyen `check_rules` değişikliği) push'tan önce tam kapıda yakalanır; kapsam farkı `.tmp/reports/hizli_kapi_kapsam_farki.txt`.
- **Çapraz yol değişmezleri (P0-3a, tabana bağlı değil):** (1) çözücünün `hard_avoid` terimini (grup muafiyetiyle) içeren her fikstür tarifi tarif yolunda bloke olmalı; (2) alerji değerinin tanınmayan kelimesi sessizce düşmez, `unresolved` (422) olur. Ters yön bilgisi `.tmp/reports/capraz_yol_bilgi.txt`.
- **Kapsam dışı:** LLM üretim yolları (haftalık plan, CureBot cevapları, `src/routers/tools.py` üretimleri). Kapı bunların çıktısını denetlemez. Onlar promptfoo ile ayrı bir adımda ele alınacak.
- **Taban bugünkü açıkları da içerir** (Sütlaç F4, Warfarin → Ispanaklı börek; 27.09 B1'den beri susam/soya/hardal/kereviz çözülüyor, 27.09 B2'den beri fıstık ailesi de çözülüyor; lupin/sülfit/yumuşakça hâlâ 422). Kapı "doğru" demez, "HEAD'den kötü değil" der.
- **Gevşeme** yalnız `data/catalog_decisions.provenance.json` içinde `yon=gevsetme` **ve** `uzman_onayi=onaylandi` olan bir kararla tabana alınır (§11.5.0). Kısıtlama kararı serbest bırakma yetkisi değildir.
- **Fikstür yenileme:** `--refresh-fixture` canlı DB'yi salt okuma kipinde okur. Tarif kıyası `recipe_id` kesişimi üzerinden yapılır. Yeni tarif ve çıkarılan tarif ayrı raporlanır, ikisi de gevşeme sayılmaz. Her güncelleme `tests/safety_gate/BASELINE_LOG.md`'ye yazılır.
- **Kapı ısırıyor mu:** `test_kapi_isiriyor_registry_alias_cikarilinca` gluten grubundan `un` alias'ını geçici çıkarır ve gevşemenin yakalandığını doğrular. Not: süt/laktoz/yumurta alias'ları tek başına çıkarıldığında katalog yolu aynı alerjeni yine yakaladığı için davranış kapısında iz bırakmaz (26 Eylül 2026 taraması).
- **Veri seviyesi kapı (`baseline/data.json`) bu kör noktayı kapatır.** Registry, katalog ve iki ilaç sözlüğü doğrudan ürünün yükleyicilerinden okunur, aynı tek yönlü kuralla karşılaştırılır:
  - **⊇ (düşerse gevşeme):** grup `aliases`, `profile_aliases`, `cross_field_aliases`, kural id'leri, katalog girdileri ve girdilerin `aliases`/`allergens`/`tags` alanları, `LOCAL_MEDICATION_ALIASES` çiftleri, ilaç `aliases`/`risk_terms`.
  - **⊆ (eklenirse gevşeme):** `allowed_prefixes`.
  - **Sıra (düşerse gevşeme, `gate.SIRALAR`):** `outcome` block>caution, `always_review`, `gluten_status` contains>unknown>free, `purine_level` high>moderate>unknown>low, A şiddeti avoid>caution, B şiddeti high>medium. Tanınmayan değer gevşeme sayılır.
  - **Eşit kalmalı:** `catalog_conditions` (AND mantığıyla çalışır, `rule_engine.py:301`; koşul eklemek daraltır), `ingredient_group`, `profile_field`, `condition_aliases` (değişmez 1'deki sağlık etiketi süzgecini besler, iki yönde de risklidir), ilaç kuralının `medication` alanı.
  - Isırık testleri: `cow_milk` grubundan bir alias silinince ve gluten grubuna `yulaf` muafiyeti eklenince kapı KIRMIZI olur.
  - Katalogda hiçbir kuralın okumadığı alanlar (`vitamin_k_level`, `ckd_caution_tags`, `milk_product`, §11.5.2) kilitlenmez.
  - Bir taban dosyası silinirse kapı hata verir. Yeni bir yol yalnız `update_baseline` ile boş tabandan başlatılabilir.

---

## 13. Ürün / Vizyon Yol Haritası

### 13.1 Kısa vade (Faz 1.5 — mevcut işin kapanışı)

| # | İş | Durum |
|---|---|---|
| 1 | Provenans veri göçü (atıf ≠ onay) | **Kodlanmadı — en yüksek klinik öncelik** |
| 2 | Sınıf B bloker kapatması (USDA `food_portion.csv`) | Sıradaki |
| 3 | Batch porsiyon anomalisi düzeltmesi + `--apply` | Script hazır, onay bekliyor |
| 4 | Backfill `--apply` (146 tarif) | Onay bekliyor |
| 5 | Haftalık plan üretiminin deterministik motora bağlanması | Kodlanmadı |
| 6 | CureBot kategori hatası | Kök neden tespit edilmedi |
| 7 | Kapalı beta + Railway dağıtımı + gerçek birim ekonomi ölçümü | Checklist var |
| 8 | Unicode kesir ayrıştırması (`¼`, `½`, `⅓`, `¾`) | Kodlanmadı — aşağıdaki nota bakınız |

**Unicode kesirler (Faz 1.x ölçü işi kapsamında, borç değil eksik özellik):**
`MeasurementConverter` bugün `1/4 su bardağı` ifadesini çözer (50.0 g) ama
`¼ su bardağı` ifadesini çözemez — `unresolvable` döner. Bu bir hata değil,
ayrıştırıcının hiç görmediği bir gösterimdir: tek karakterlik kesir glifleri
(`U+00BC`, `U+00BD`, `U+2153`, `U+00BE` …) sayı desenine uymaz. Tedavi, Sınıf B
bloker kapatmasıyla aynı turda yapılacak bir normalizasyon adımıdır
(glif → `1/4` eşlemesi, ayrıştırmadan önce). `docs/plan/known-debt.md`'ye
**yazılmadı**: bekleyen iş, taşınan borç değil.

### 13.2 Faz 2 — B2B diyetisyen paneli (özellik listesi, önceliklendirilmiş)

Backend'in **zaten sahip olduğu** yeteneklere dayanır; her madde mevcut bir tabloya/uca karşılık gelir.

| Öncelik | Özellik | Dayandığı mevcut altyapı |
|---|---|---|
| P0 | Diyetisyen kayıt + diploma yükleme + onay bekleme durumu | `dietitians`, `src/routers/dietitians.py`, `scanner.py`, `dietitian_verify.py` |
| P0 | Danışan daveti + **KVKK rıza kapısı** (danışan kendi oturumundan onaylar) | `dietitian_clients`, `test_dietitian_consent_gate.py` |
| P0 | Danışan listesi ve profil görüntüleme (yalnızca rıza verilmiş) | `profiles`, rıza kapısı |
| P1 | **Uzman kuralı enjeksiyonu** — diyetisyenin kendi kısıtlarını sisteme yazması | `expert_rules` tablosu |
| P1 | **Doğrulanmış tarif havuzunu besleme** — diyetisyenin tarif ekleyip klinik onay imzası koyması | `verified_recipes` + 0008 provenans kolonları (§5.6 kapandıktan sonra anlamlı olur) |
| P1 | Danışan ilerleme takibi (günlük makro, hedef) | `daily_macros`, `user_goals`, `metabolic.py` |
| P2 | Abonelik/faturalandırma (diyetisyen tarafı) | `users_premium`, `user_quotas`, iyzico [PLANLANMIŞ] |
| P2 | Danışan için haftalık plan üretimi (diyetisyen tetikli) | Klasik graph + bounded repair |
| P3 | Raporlama / dışa aktarma (KVKK uyumlu) | `src/db/privacy.py` ihraç yolu |

**Mimari not:** Panelin hiçbir özelliği deterministik güvenlik katmanını atlayamaz. Diyetisyenin girdiği "uzman kuralı" da `food_constraints.py` çözümlemesinden geçer — **uzman olmak 6 değişmezi askıya almaz.**

### 13.3 Faz 2 — B2C mobil (Expo)

Backend özellikleri hazır; iş tamamen istemci tarafındadır: ekran envanteri, auth akışı, `api-client` sözleşmesi, offline davranışı, mağaza yayını.

---

## Ek A — Envanter (24 Eylül 2026, ölçülmüş)

| Ölçü | Değer | Nasıl ölçüldü |
|---|---|---|
| Test paketi | `1156 passed, 1 skipped, 31 warnings in 327.21s (0:05:27)` | `python -m pytest -q tests --ignore=tests/e2e` ham çıktısı (25 Eylül) |
| Test dosyası | **87** | `ls tests/test_*.py \| wc -l` |
| Alembic revizyonu | **9** (0001 → 0009) | `ls alembic/versions/*.py \| wc -l` |
| Ürün tablosu | **19** (+ `alembic_version`) | canlı `sqlite_master` sorgusu |
| `src/db/` modülü | **18** | `ls src/db/*.py \| wc -l` |
| `src/routers/` dosyası | **11** | `ls src/routers/*.py \| wc -l` |
| USDA `core_foods` | **7793 gıda** | `data/core_foods_usda_sr_legacy.csv` satır sayısı − başlık |
| Malzeme kataloğu | **331** (304 mapped · 27 `no_usda_equivalent`) | `data/ingredient_nutrition_map.json` |
| Harita provenansı | `generated_at: 2026-09-24T12:21:21`, `byte_count: 280304` | `*.provenance.json` |
| Doğrulanmış tarif | **146** (30 tam · 116 kısmi · 313 bloker geçişi) | canlı `verified_recipes` taraması |
| Bounded repair çağrı noktası | **10** (8 async + 2 senkron) | grep |
| Frontend monorepo | tek commit `fdfd9c6`, temiz ağaç | `git log` (`curemenu-frontend`) |

---

## Ek B — Devralan İçin Çalışma Kuralları

### B.1 Asla yapılmayacaklar

1. **Sır veya `.env` yazma.** `secret_env_guard.py` bunu bloklar.
2. **`opencv-python` kurma.** Yalnızca `opencv-python-headless`.
3. **Telemetriye PHI ekleme.** Hastalık, ilaç, alerji, lab değeri, prompt metni, ham hesap kimliği — hiçbiri.
4. **Teşhis / tedavi / doz iddiası üretme.** Bu bir karar destek sistemidir.
5. **`src/messages.py`'deki tıbbi sorumluluk reddini kaldırma.**
6. **ORM önerme.** SQLAlchemy `src/` altına giremez.
7. **`frontend/`'e yeni ekran/özellik ekleme.** Dondurulmuş: bug ve güvenlik düzeltmesi evet, yeni özellik Faz 2'ye gider.
8. **Koruma kaldırma, onarım sınırını genişletme, denetlenmemiş taslağı istemciye gönderme.**
9. **`src/database.py`'yi doğrudan düzenleme.** Kapılı yoldur; değişiklik `src/db/` altında yapılır.
10. **Eksik malzemeli tariflere sessizce 0.0 kalori, belirsiz porsiyona sessizce 1 atama.** Fail-closed zorunludur.
11. **Tahmini test/ölçüm sayısı raporlama.** Ham çıktı olmadan "geçti" denmez. (§12.3)
12. **Toplu/denetimsiz skill veya plugin kurma.** (§12.2)
13. **Bir agent raporunu doğrulamadan kabul etme.** (§12.1)

### B.2 Mutlaka yapılacaklar

1. **Mimari değişiklikten önce `mentor-architect`:** Mermaid diyagramı çiz → Türkçe gerekçelendir → Kurucu *"Mantığı anladım, kodu yaz"* diyene kadar bekle.
2. **Yeni tablo → yeni Alembic revizyonu + `_ensure_db()` yansıması, aynı commit'te.**
3. **Üretken bir özellik yazıyorsan `generate_with_safety_repair` kullan** (senkron yoldaysa `_sync` ikizi — **ikisi birlikte değişir**).
4. **Çok yazarlı bir yola dokunuyorsan `immediate_transaction` kullan.**
5. **Kullanıcıya dönük Türkçe metin `src/messages.py`'den geçer.**
6. **Türkçe alan adlarını koru:** `telefon`, `profil`, `kimin_icin`, `hedef`.
7. **`media.py`'ye dokunursan `content_type` allowlist'ini aynı commit'te kapat.** (known-debt #3)
8. **Her madde: ayrı test + ayrı onay + ayrı commit.**

---

## Tek Cümlelik Özet

> **CureMenu, deterministik klinik güvenlik çekirdeği (6 değişmez) ve USDA SR Legacy deterministik besin hesaplama motoruyla desteklenen, sınırlı-onarımlı ve fail-closed bir üretken karar destek sistemidir; değişmez `account_id` kimliği, atomik eşzamanlılık kalkanı ve sıfır-PHI telemetrisiyle bootstrapping disiplinini koruyarak B2C mobil aboneliğe ve B2B diyetisyen SaaS'ına ilerler — motorun kodu bitti, ancak tarif verisi henüz motora taşınmadı ve atıf/onay ayrımı hâlâ açık bir klinik borçtur.**

---
*Doküman sonu · v4 · 25 Eylül 2026. Her teknik iddia diskteki dosya okunarak, canlı veritabanı sorgulanarak veya `git log` ile doğrulanmıştır. Test iddiası pytest'in bastığı ham satırın birebir kopyasıdır: `1156 passed, 1 skipped, 31 warnings in 327.21s (0:05:27)`.*
