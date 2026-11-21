# CureMenu (HealMenu)

AI-assisted personalized nutrition **decision support** — never diagnosis, treatment, or dosage advice. FastAPI + LangGraph + Google Gemini + local Chroma RAG + raw SQLite (WAL).

Full context: `handoff_context.md` at the repo root. Read it before any non-trivial change. Bu dosyanın girdilerinin tarihçesi (kim, ne zaman, hangi olay): `docs/claude_md_gecmisi.md`.

## Which skill to use

In this order — the first that applies runs first; they stack, they do not replace each other.

| # | Skill | Engages when |
|---|---|---|
| 1 | `mentor-architect` | **Before** a new DB table/schema change, a new architectural unit (router, `src/` package, LangGraph node, new dependency, Faz 2 skeleton), a root change touching 3+ files in `src/quality/**` or `src/medical_knowledge/**`, or an infrastructure decision. Diagram → explain → wait for approval. |
| 2 | `clinical-safety-review` | Touching clinical advice, constraints, evidence, privacy, auth, upload, or health copy. **Takes precedence on content** — it can veto anything the others allow. |
| 3 | `fastapi-best-practices` | Writing or changing backend code under `src/` — endpoints, dependencies, request/response models. |
| 4 | `bulletproof-react` | Building Faz 2 interfaces (Next.js B2B, Expo B2C). Never applies to `frontend/`. |
| 5 | `karpathy-minimalism` | Any code writing or refactoring. Owns the stack decisions (no ORM, frozen legacy surface, no UI bloat). |
| 6 | `google-cr-standards` | Reviewing a diff or code just written. Owns the file-size ratchet and the known-debt list. |

`mentor-architect` governs **sequence** (when code may start). `clinical-safety-review` governs **content** (whether it is safe). When both apply, both apply.

## Non-negotiables

**The six food-safety invariants** (`src/quality/food_constraints.py`, detailed in `handoff_context.md` §3):
1. Health conditions never become forbidden ingredients.
2. Allergies resolve through the deterministic catalog — never ban a raw string.
3. Health-label and hard-avoid sets stay disjoint.
4. Every constraint carries deterministic provenance.
5. Unresolvable text collects in `unresolved_profile_items`.
6. `profile_hard_avoid_ingredients` calls `resolve_food_constraints` directly.

**Zero-PHI telemetry** (`src/llm_telemetry.py`): only scalar counts and metrics are recorded. No prompt text, chat content, disease, medication, allergy, lab value, image content, or raw account id — anywhere in telemetry, analytics, logs, or beta-admin payloads. Account ids are HMAC-SHA256 hashed. Telemetry is best-effort and must never break a product request.

**Eğitim verisi istisnası (Görev 42):** sıfır-PHI kuralı telemetri/analitik/log içindir; kimliksiz eğitim tabloları ayrı bir amaçtır ve YALNIZ `egitim_kaydi_yaz` üzerinden, `model_gelistirme` açık rızası geçerliyken yazılır (rıza yoksa/geri alınmışsa/eski sürümse hiçbir şey yazılmaz; geri almada satırlar silinir). Ham metin ve kullanıcı sayısı yok. Şifreleme iddiası yalnız "DB ya da yedek sızarsa hassas alanlar okunamaz"dır; "sağlayıcı okuyamaz" iddiası hiçbir yerde yapılmaz (DB ve uygulama aynı sağlayıcıda).

**Fail-closed generation**: GENERATE → CHECK → REPAIR (≤2) → fail closed with `422`. Never remove a guard, widen a repair bound, or let an unchecked draft reach the client.

**Migration parity**: a table created by raw SQL in `_ensure_db()` (`src/db/core.py`) needs a matching revision in `alembic/versions/`.

**Architecture gate**: `.claude/hooks/architecture_gate.py` runs as a `PreToolUse` hook and **denies** Write/Edit on `src/database.py`, `src/graph.py`, `requirements.txt`, and any brand-new file under `src/`, `apps/`, or `alembic/versions/` until the gate is open. Run `mentor-architect` first; the Founder opens the gate from a terminal with `python .claude/hooks/architecture_gate.py --approve --paths <path> --reason "..."` (interactive, 90-minute expiry). Tests, docs, markdown, `frontend/`, `scripts/`, and edits inside existing modules are never gated. `architecture_gate` hook'u `src/quality/` ve `src/rules/`'u (v3 yamasıyla klinik `data/` dosyalarını da) korur; `--approve` glob'u reddeder (dizin ya da dosya yolu ver).

**Kapı commit/push anında (Görev 43):** **Korumalı yollara (kapı hook'unun `_gate_reason` işlevinin döndürdüğü her yol: `src/quality/`, `src/rules/`, `src/database.py`, `src/graph.py`, `requirements.txt`, klinik `data/` dosyaları, `src/`/`apps/`/`alembic/versions/` altındaki yeni dosyalar) Bash/python/PowerShell ile yazmak YASAKTIR; yalnız kapı açıkken ve dosya araçlarıyla (Write/Edit) yazılır.** Hook yalnız Write/Edit'i görür; açığı `.githooks/pre-commit` + `scripts/kapi_denetimi.py` kapatır: korumalı yol commit'e giriyorsa kapı AÇIK ve o yolu kapsıyor olmalı, değilse commit reddedilir (`--close` sonrası da). `post-commit` korumalı commit için kapı durumunu `.claude/kapi_izi.jsonl`'e (yerel, gitignore) yazar; `pre-push` gönderilen her commit için iz arar (iz yok / commit anında kapı kapalı / commit zamanı kapı aralığı dışında / kapı yolu kapsamıyor → push reddedilir). `--no-verify` pre-commit'i atlar ama post-commit iz bırakır, push'ta yakalanır; kancaları tamamen kapatan commit izsiz kalır ve push'ta yakalanır. Liste tek kaynaktan gelir (betik hook'u içe aktarır, kopya liste yok; hook değiştirilmez). İzin başladığı andan ÖNCEKİ commit'ler denetlenmez; birleştirme commit'i atlanır (içerik özgün commit'lerde denetlendi). Sınır: iz dosyasını elle yazmak disiplin denetimini aşar (kasıtlı sahteciliğe karşı savunma değildir). Testler: `tests/test_kapi_commit_denetimi_43.py`.

**Ürün değişmezi (Görev 29, kalıcı):** Kullanıcı CureMenu'de HİÇBİR YERDE kalori, sodyum, makro veya besin değeri girmez; uygulama yalnız ne yeneceğini önerir. Tek takip: plandaki öğün → "yedim" (fotoğraf kanıt olarak; fotoğraftan sayı ÇIKARILMAZ, değer plandaki doğrulanmış tariften gelir). Plan dışı yeme ileride CureBot sohbetiyle (Görev 30, v2): LLM yalnız yemek adını anlar, değer onaylı tablodan gelir, akşam önerisi bütçe motorundan, plan kullanıcı onayıyla değişir. Kullanıcıdan sayı alan yeni alan/uç/araç eklenmez.

**Öneri sözleşmesi (Görev 30-0):** plan/porsiyon/yemek değişikliği ÖNEREN her yeni kod `tests/sozlesme/test_oneri_guvenlik.py` `SAGLAYICILAR`'a kayıtlı olmalı (statik test `test_oneri_ureten_dosya_kayitli` zorlar).

Serbest Türkçe metinden klinik sayı (kalori, makro, doz) regex ile çıkarılmaz; yalnız yapılandırılmış form veya şemalı model çıktısı + deterministik motor.

## Klinik onay kuralları

(Görev 38b) ONAY KAYDI KURALI — provenance/onay kaydı yalnız kurucunun AÇIKÇA onayladığı maddeler için yazılır; kapsam dışı ek (ör. çoğul/çekim varyantı) önce sorulur, onaylanmadan kayda geçmez.

**Kabul edilen FP (Görev 37-4):** "hindistan cevizi" levotiroksin ceviz kuralını tetikler (fail-closed yanlış pozitif; Samet kabul etti). Dondurulmuş referans (`tests/test_eslestirici_gevseme_yok.py`) DEĞİŞMEZ; ilaç kuralına sol-bağlam istisnası EKLENMEZ.

**Hibrit katman (Görev 74, `HIBRIT_KATMAN`, varsayılan açık):** motor karar verir; model yalnız kural boşluğunda eksik GİRDİYİ (malzeme/ilaç kimliği) tamamlar ve alerjeni yalnız EKLEYEBİLİR (`src/hibrit/tipik_icerik.py`: `alerjen_karari` kacin/teyit, "kısıt yok" bu yoldan çıkmaz). Alerjen denetimi ve hastalık kuralları birlikte çalışır, en ağır seviye kazanır (Kaçın > Teyit > Dikkat > kısıt yok). Tohum yalnız yemek adıyla `scripts/hibrit_tohum.py` ile üretilir (`bilgi_onbellegi` durum `tohum`, etiket "Tipik tarife göre (otomatik)"); çalışma anında model çağrılmaz. H12 (tek bileşenli temel gıda) yalnız `data/hibrit_varsayilanlari.json` ad listesiyle etkin (kurucu onayı 16 Kas 2026); kategori yalnız aday üretir. Kapalıyken davranış Aşama 0 ile birebir (`tests/test_hibrit_74.py` T1). Ölçümler: `docs/olcum/gorev74_*.md`.

**Hüsna Gökçel formu (Görev 41)** (`data/klinik_onay/husna_2026-10-30.xlsx`, sha256 `B890A40E…E4413A`, kayıt: `data/clinical_evidence_registry.json` → `uzman_onaylari`): işlenenler M3–M5, M7–M9, M10 (`data/ilac_dipnotlari.json`, `KararKarti.ilac_dipnotlari`), M15–M17 (`daily_limits.json` değer bazlı `onaylayan`), M11–M13 (`uzman_formu` kanıt türü, `provenance.py`) ve M6 (profil kuralı çıktısı `unknown` = Emin değilim, `belirsiz_ingredients`) işlendi (kurucu diyagram onayı 30 Eki 2026). **Uygulanmayan, ayrı görev:** M14 yeni intoleranslar (fruktoz/histamin/FODMAP/kafein — toplu formda liste onayı), M18 KBH evre, M20 çoklu hastalık (en sıkı değer yerine kombinasyon kuralı; Hüsna "Değiştir" dedi), M21 diğer hastalıklar için sınır (Hüsna "gerekir"), M22 diyetisyen kalori girişi (Hüsna "evet"; ürün değişmezi HASTA içindir, diyetisyenin danışanı için panelden kalori hedefi girmesi değişmeze aykırı değil — mevcut diyetisyen geçersiz kılma mekanizmasının uzantısı; uygulama diyetisyen paneli görevinde), M23–M25 öneri davranışı (porsiyon küçültme kalkacak, BMH alt sınırı, tekrarlayan aşım kalkacak — Görev 30 yeniden tasarımı), M27 tuzu az tarif listesi, M1 statin tutarsızlığı (simvastatin taslak Kaçın KALIR; toplu formda soruldu), M26 alışkanlık "yerleştir ve uyar" (alışkanlıklar Görev 29'da kaldırıldı; Görev 30'da uygulanacak). **M2 uygulanmadı (karar b, Samet 30 Eki 2026):** Hüsna "dikkat" dedi ama koşulu "böbrek hastalığı"; ilaç kuralı hastalıktan bağımsız tetiklendiği için böbreksiz kullanıcıda Emin değilim → Dikkat gevşemesi üretiyordu (bağımsız inceleme). Kural YAZILMADI; ramipril/spironolakton potasyum kuralları TASLAK (onaylayan=null) kaldı; cevap `data/clinical_evidence_registry.json` → `uzman_cevaplari_bekleyen` ("böbreksiz kullanıcı için cevap bekleniyor, toplu form 6-Açık sorular"). Gevşeme kilidi: `tests/test_husna_onay_41.py::test_m2_gevseme_kilidi_boyreksiz_kullanici`. **Borç:** hastalık koşullu ilaç kuralı alanı (kural yalnız belirli hastalık profilinde tetiklensin) Hüsna'nın kombinasyon kurallarıyla (M20) birlikte tasarlanacak. Gut + sakatat artık `block` (hard_avoid) ve Kaçın'daki terim Dikkat listesinden düşer (`food_constraints.py`).

## Stack constraints

- **No ORM (Backend).** Raw `sqlite3`, parameterized `?` placeholders. `SQLAlchemy` is present only as Alembic's dependency and is never imported under `src/`.
- **Frontend Architecture (Dual Stack):**
  - **Legacy (Faz 1) — `frontend/`, dondurulmuş.** Vanilla ES6 modülleri, build step yok ve eklenmeyecek. Bug ve güvenlik düzeltmesi evet, **yeni ekran/özellik hayır** — onlar Faz 2'ye gider. Pinned-CDN sürümleri, DOMPurify ve `tests/test_frontend_dependencies.py` allowlist'i bu dizin için aynen yürürlükte; testler yeşil kalır.
  - frontend/ istisnası (Görev 2): mevcut ekranlara en küçük dokunuş — plan hücresi detayı, öğün durumu düğmeleri, profil formuna alan. Yeni ekran/kütüphane/build adımı yok.
  - İstisna (Görev 23b): beta için bütçe ekranları frontend/'e eklendi; dondurma diğer işler için geçerli.
  - İstisna (Görev 28-2): yalnız kayıt davet kontrolü, widget 👍/👎+not, erken sürüm bandı, alt sekme çubuğu ve yüzen düğme mobil düzeltmesi.
  - İstisna (Görev 28-3): yalnız `/sifre-sifirla` sayfası ve profilde "Şifre değiştir" formu.
  - İstisna (Görev 28-3 merge): `giris.html`'e yalnız "Şifreni mi unuttun? Bize yaz: {{DESTEK_ILETISIM}}" metni (değer `DESTEK_ILETISIM` ayarından, yasal alanlarla aynı yer tutucu kapısı).
  - İstisna (Görev 28-3b): yalnız `kayit.html` (e-posta zorunlu, telefon isteğe bağlı), `giris.html` (tek alan "E-posta veya telefon") ve `auth-manager.js` (iki API yolu); başka değişiklik yok.
  - İstisna (Görev 29-3): yalnız KALDIRMA ve "yedim" düğmeleri — `budget-ui.js` (atıştırmalık formu + alışkanlık paneli çıkar, kart yalnız gösterim), `dashboard.html` (alışkanlık paneli, onboarding alışkanlık adımı, atıştırmalık düğmesi), `weekly-plan-manager.js` ("📸 Fotoğrafla işaretle" / "Fotoğrafsız işaretle", yedim sonrası bütçe kartı yenileme), `profile-family-manager.js` (onboarding alışkanlık çağrısı). Yeni ekran/kütüphane yok; koruma: `tests/test_elle_giris_yok_29.py`.
  - İstisna (Görev 62, hata düzeltme): yalnız `menu-scanner.js` (uyarı satırları liste olarak korunur), `profile-privacy.js` (silme başarısında panelde mesaj, sonra yönlendirme; `giris.html`'e dokunulmaz), `dashboard.html` + `weekly-plan-manager.js` ("Plan oluştur" düğmesi `disabled` doğar, `init` açar). Yeni ekran/kütüphane yok.
  - İstisna (Görev 67, hata düzeltme G6): yalnız `menu-scanner.js` "teyit" bölüm başlığı "Muhtemelen Uygun" → "Emin değilim — Garsona Teyit Ettirin" (satır 98) ve aynı başlığı tanıyan ayrıştırıcı kalıbı (satır 117; başlık değişince zorunlu — satır 117 ayrıca kurucu onaylı, 14 Kas 2026). Ek hata düzeltmesi (14 Kas 2026, kurucunun "kök bulunursa önce kırmızı test, sonra düzeltme" talimatıyla): `menu-scanner.js` `menuScanSurumu` — hedef değişimi geçmişi (`loadMenuHistory()` gecikme 0) kendisinden sonra başlayan taramanın sonucunu silmez; kilit: `tests/e2e/test_menu_gecmis_yarisi_67.py`. Yeni ekran/kütüphane yok.
  - İstisna (Görev 72, kurucu onaylı): yalnız `chat-widget.js` netleştirme sorusunun hızlı yanıt düğmeleri (`secenekler` olayı, textContent) ve profil ekranında tanınmayan ilaç için kalıcı uyarı (K3); `weekly-plan-manager.js` kayıtlı planda uygunluğu değişen öğün rozeti + "Planı yeniden oluştur" düğmesi (K5); `profile-privacy.js` tek oturumlu istek yardımcısı (401'de yenile+tekrarla, 403 `sifre_hatali`'da tekrarlama yok, 429 ayrı mesaj) (K7a). Yeni ekran/kütüphane yok.
  - İstisna (Görev 74 Aşama 0, kurucu onaylı 15 Kas 2026): yalnız `budget-ui.js` (kalori engeline göre "Profilimi güncelle" düğmesi; mineral/şeker göstergeleri veri koşullu) ve `chat-widget.js` (karar kartlarında sunucudan gelen `ortak_notlar` bir kez; kart başına sunucudan gelen `kaynak_etiketi`). Yeni ekran/kütüphane yok.
  - İstisna (Görev 74 Aşama 1, marka teyidi; kurucu onaylı 16 Kas 2026): yalnız `profile-family-manager.js` K3 uyarısında sunucudan gelen `ilac_onerileri` için "Evet, X = Y" düğmesi (`/api/profile/ilac-teyit`; öznitelikte yalnız sıra numarası). Yeni ekran/kütüphane yok.
  - İstisna (Görev 42-5): yalnız sağlık rıza ekranına AYRI, varsayılanı BOŞ "model geliştirme" onay kutusu (`riza-saglik-v2`); hizmet kutuya bağlı değil. Başka değişiklik yok.
  - İstisna (Görev 84): frontend/ altında plan yükleme mesajı ve Faz A2 sohbet balonu değişiklikleri onaylıdır.
  - **Faz 2 — B2B (Diyetisyen Web Paneli):** React (Next.js) + Tailwind CSS + Shadcn UI (v0.dev / 21st.dev standartları).
  - **Faz 2 — B2C (Mobil Uygulama):** React Native (Expo) + NativeWind (Tailwind CSS).
  - **UI Minimalizmi:** Gereksiz 3. parti UI/animasyon kütüphane şişkinliği yok; Tailwind CSS ve Shadcn/v0.dev standartları kullanılır. React'e geçiş framework şişkinliğine izin vermez.
- **No casual dependencies.** Prefer the standard library & vetted primitives.
- **User-facing Turkish copy** goes through `src/messages.py`.
- Keep the existing Turkish domain vocabulary (`telefon`, `profil`, `kimin_icin`, `hedef`) and Turkish docstrings.

Mimari kararlar `docs/architecture/principles.md`'ye uyar; çelişki varsa dur ve sor.

Python/JSON dosyası yazarken bash heredoc kullanma; Write/Edit aracını kullan (kaçış hataları).

## Commands

```bash
python run.py                                    # run locally
python -m pytest -q tests --ignore=tests/e2e     # full suite (E2E excluded), seri
python -m pytest -q tests --ignore=tests/e2e -n 12 --dist loadfile   # full suite paralel (Görev 35; aynı passed/skipped/xfailed sayısı; pytest-xdist, requirements-dev)
python -m pytest -q tests/test_food_constraints.py tests/test_generative_repair.py
python -m pytest -q tests/test_llm_telemetry.py tests/test_privacy_redaction.py
python scripts/cost_report.py                    # LLM unit economics
```

**Safety gate** (`tests/safety_gate/`, `handoff_context.md` §12.5): hızlı kapı kırmızıysa commit yok (`python -m pytest -q -m safety_gate_hizli tests/safety_gate`); tam kapı kırmızıysa push yok (`python -m pytest -q -m safety_gate tests/safety_gate`, `.githooks/pre-push` çalıştırır; `git config core.hooksPath .githooks`). `git push --no-verify` ile hook'u atlamak YASAK. The baseline changes only through `python -m tests.safety_gate.update_baseline --reason "..."`.

## Test ve kanıt kuralları

- (Görev 62) HER test koşusunun (hedefli, hızlı kapı, tam kapı, tam paket, e2e, tekrar) çıktısı
`-rf --tb=short` ile `.tmp/reports/<ad>.txt`'ye yazılır; ekrana yalnız son satır. Tekrar koşularında her koşu ayrı
dosyaya (`<ad>_<n>.txt`). Ekrana `| Select-Object -Last 1` / `| tail -1` ile doğrudan basılan koşu kanıt sayılmaz.
Uzun koşularda (e2e, tam paket) makinenin bekleme/uyku moduna girmediği doğrulanır (Kernel-Power 506/507); bekleme
gördüyse koşu geçersizdir, tekrarlanır.
- (Görev 40) (a) Paralel tam paket koşularında çıktı HER ZAMAN `-rf --tb=short` ile dosyaya kaydedilir (`> .tmp/reports/<ad>.txt 2>&1`); ekrana yalnız son satırlar. (b) Bir kez kırmızı görüldüyse kök neden bulunana kadar o testi değiştiren dal merge edilmez. Görev 40: kural 'kırmızı sonradan yeşile döndü' gerekçesini kabul etmez.
- (Görev 31) Tam pakette herhangi bir kırmızı varken merge yapılmaz; "tek başına geçiyor" merge gerekçesi değildir (kararsız test = çözülmemiş hata; kök neden bulunur).
- (Görev 38d) Küçük/yalnız-veri değişiklikleri dahil her push öncesi paralel tam paket koşulur.
- (Görev 30-0c) pytest `-p no:logging` ile KOŞMA — caplog fixture'larını kırar (13 sahte ERROR).
- (Görev 73) Korumalı yol içeren görevlerde sıra: testler → kapı AÇIKKEN commit (Görev 43 pre-commit kapalıyken reddeder) → kapıyı kapat (`--close`, `--status` göster) → kapı KAPALIYKEN kapı testleri + tam paket (kapı açıkken tam paket ~45 ek skip verir, kanıt sayılmaz) → merge → 38d → push.

Görev 47 iş akışı kuralları:

**(a) Kök neden protokolü**
- Kırmızı ya da kararsız testte önce hatayı yeniden üret; yeniden üretemediğin hatayı "düzeldi" sayma.
- Hipotez kur, tek değişkenle dene, kanıtı (komut + çıktı) göster.
- "Tekrar koştum geçti" kök neden değildir ve kabul edilmez (Görev 31/40 kuralıyla aynı).
- Kök neden, denenen hipotezler ve kanıt `.tmp/reports/gunluk_rapor.md`'ye yazılır.

**(b) Bitti demeden önce kanıt**
- Her "tamam" iddiası için komutu, çıktının ham son satırını, test sayısını ve dosya yolunu ver.
- Koşmadığın testi geçti sayma; atlanan (skipped) testleri ayrıca say ve nedenini yaz.
- Kapı testi atlanıyorsa (ör. `test_architecture_gate_data.py` açık kapı yüzünden) o test koşmamış sayılır.

**(c) pr-review-toolkit kullanım kuralı**
- `/review-pr` tam hâliyle kullanılmaz (çok alt ajan başlatır, Orkestrasyon kuralına aykırı).
- Yalnız `silent-failure-hunter` ve `pr-test-analyzer`, korumalı görevlerde bağımsız inceleme adımının parçası olarak, elle çağrılır (Orkestrasyon madde 2'nin sınırları geçerli).
- İki agent birlikte çağrılmaz; 1. tur silent-failure-hunter, 2. tur yalnız test kapsamı şüpheliyse pr-test-analyzer (görev başına tek ajan, en fazla 2 tur sınırı korunur).
- `code-simplifier` `src/quality/`, `src/rules/` ve klinik `data/` yollarında çalıştırılmaz.
- Bu agent'lar korumalı yollara yazmaz, yalnız rapor verir; düzeltmeyi ana oturum Write/Edit ile ve kapı açıkken yapar.

## Orkestrasyon

1. Alt ajan YOK. Tüm iş tek oturumda, sırayla.
2. Tek istisna — bağımsız inceleme: yalnız `src/quality/**`, `src/rules/**`, alerjen/ilaç katmanı veya klinik prompt'lara dokunan görevlerde, commit öncesi TEK bir inceleme alt ajanı. Aynı görevde en fazla 2 inceleme turu; 2. turda hâlâ YÜKSEK bulgu varsa kapsamı daralt ya da DUR ve kurucuya sor.
3. Paralel worktree yok; web sitesi çekirdek görevlerinden sonra sırayla.
4. Token disiplini: test/kapı çıktısında yalnız son satırlar; büyük dosyada yalnız gereken aralık; aynı ölçümü tekrarlama. Tam paket görev başına bir kez (commit öncesi).
5. Her görev sonunda `.tmp/reports/gunluk_rapor.md`'ye yaz ve "görev bitti, /clear önerilir" de; /clear sonrası günlük rapor + `git log`'dan devam.
6. Sahiplik (`src/quality/**`, `src/rules/**`, `tests/safety_gate/baseline/**` sıralı), her yeşil adım commit, aynı hata 2. kez → buraya tek satır kural, DUR noktaları, `--amend` / `--no-verify` / force yasağı aynen geçerli.

7. Her görev ayrı dalda başlar (`gorevNN-ad`); `main`'e yalnız onaylı `--no-ff` merge ile girilir.
8. `git commit -a` / `-am` yok; dosyalar tek tek `git add <dosya>` ile eklenir.
8b. (Görev 67) main ile karşılaştırma ya da kırmızı göstermek için `git stash` YASAK; yalnız geçici klon/worktree ya da Edit ile geçici geri alma.

8c. (Görev 74 A1) Bash ile python/sed yaması bu görevde üçüncü kez oldu. Bundan sonra kaynak/test dosyalarına yalnız Write/Edit ile yaz (heredoc, `sed -i`, `python -c` yazması yok).

9. Bilinen bir gevşeme (onaylı ya da taslak, herhangi bir seviye: Kaçın, Dikkat, teyit, intolerans) varken merge YAPILMAZ; rapor edilir ve DURulur. "Gevşeme yok" kanıtı `tests/test_eslestirici_gevseme_yok.py` (dondurulmuş eski referansa karşı) ve güvenlik kapısıdır.
10. YÜKSEK bulgunun düzeltmesi, tur sınırından bağımsız olarak en az bir odaklı bağımsız incelemeden geçer (yalnız o değişikliğe bakan, tek tur).

## Token ekonomisi

- 300 satırdan büyük dosyayı bütün okuma: önce Grep ile yeri bul, sonra Read ile `offset`/`limit` kullan.
- Aynı dosyayı aynı oturumda ikinci kez okuma; değişmediyse önceki okumaya güven.
- Ölçüm script'leri ekrana yalnız özet ve farkları basar; tam liste `.tmp/reports/` altına dosya olarak yazılır.
- Test çıktısı `.tmp/reports/<ad>.txt`'e yazılır, ekrana yalnız son satır; tam pytest çıktısı yalnız hata varsa okunur.
- Her commit sonrası kullanıcıya "bu noktada /clear önerilir" notu düş.
- Rapor kısa olabilir ama ham son satırlar, `dosya:satır` ve sayılar ASLA kısaltılmaz.

## Known debt — do not re-report

### Dosya boyutu ve mimari
These files already exceed the 800-line ceiling: `src/routers/chat.py`, `src/routers/tools.py`, `src/nodes.py`, `src/curebot_intent.py`. Flag only changes that make them **longer**. Net satır artmaz.

(Görev 23c/32) `src/db/core.py` bölündü (`baglanti.py`, `sema_tablolar.py`, `sema_kimlik.py`, `sema_ek.py`; `core.py` orkestratör + yeniden ihraç; yeni modüller `core`'u import etmez, test: `tests/test_db_core_bolme_32.py`).

(Görev 74 A1, 16 Kas 2026, kurucu kararı): `src/quality/besin_karari.py` 800 satır tavanını aştı (~830; ilaç-besin taslağı + `_ilac_besin_taslagi`). Bu turda bırakıldı; bölünmesi ayrı görev (`mentor-architect`). Net satır artmaz kuralı o zamana dek yeni ekleme yapmaz.

`src/database.py` is a thin façade over the `src/db/` package. Never edit it directly; change the module under `src/db/` and re-export from `src/db/__init__.py` if needed.

(Görev 25d-2) `src/chat_guvenlik.py` still imports `_baglam` from `src/routers/budget.py` (a service importing from a router); it should move to `src.budget.baglam.kur`.

Also known: routers re-implement the bounded repair loop inline instead of calling `generate_with_safety_repair`. Converge it when touching that code; do not copy the pattern further. Note there are now **two** signatures of that contract — `generate_with_safety_repair` (async) and `generate_with_safety_repair_sync` (for the synchronous classic graph in `src/nodes.py`). Changing one obliges changing the other.

(Görev 42-2, Samet onaylı sapma): "üretimde SQLite reddi" 42-6'ya ertelendi (Render beta SQLite ile canlı; erken ret dağıtımı açılmaz kılar). Bugün `config.py` üretimde PostgreSQL seçilirse `sslmode` verify-full/verify-ca şart koşar, SQLite yolunu henüz reddetmez. `src/db/dialect.py` (çeviri, havuz, `yazici_kilidi`, `tablo_sutunlari`, `eklenen_id`) hazır; sorgular 42-3'te geçirilir. PG testleri `-m postgres` (`docker compose -f docker-compose.test.yml up -d --wait`), sunucu yoksa atlanır. Sır hook'u `CUREMENU_DATABASE_URL: Optional[str] = None` alan tanımını yanlış engelliyor; yama önerisi `.tmp/sir_hook_yamasi.diff` (hook değişmedi).

### Çıkış denetimi
(Görev 25d-3b, bilinen açıklar): "…maz" ile biten olumlu sunumlar ("X kilo yapmaz") `celiskili_sunumlar` çıkış denetiminden geçebilir; "etiketi kontrol et, X harika" geçer.

(Görev 33b, bilinen açık): böbrek profilinde özel gerekçeli "Emin değilim" kartı için yapısal çıkış kuralı var (`celiskili_sunumlar`), ama "…mez/…maz" ile biten cümle olumsuz sayılıp geçer ("Sosis, evre fark etmez, harika."); ek çekimi ("tuz ikameni kullan") eşleşmez. Dikkat kartlarına yapısal kural UYGULANMADI (olgusal "Ispanak demir için iyi bir kaynak" yanlış pozitifi; `test_icin_edati_yanlis_pozitif_uretmez`). Sucuk fosfat kuralında yok (Hüsna sorusu: `.tmp/reports/husna_kbh_formu.csv`).

(Görev 34, bilinen açık/FP): çıkış denetimi olumsuzluğu öbek bazında (virgül; `_bagimsiz_olumlu`). Virgülsüz yazım ("Fıstık ezmesi yeme sorun yok") bu yola girmez; fail-closed kabul edilen yanlış pozitifler: uyarı + bağımsız olumlu öbek ("uzak dur, rahat ol", "kilo aldırmaz ama alerjin var, yeme", "sorun olmaz diye düşünme").

### İlaç katmanı
(Görev 26-2b, bilinen açık): "metformin vildagliptin" gibi ikinci etken maddesi tanınmayan kombinasyon yazımı tek ilaca (metformin) eşleniyor; tanınmayan ikinci etken "Emin değilim"e düşmüyor. Taslak ilaç (tüm kuralları `onaylayan=null`) eşleşmeyen besinde artık "Emin değilim" verir (`taslak_ilac_mi`, `taslak_kapsam_disi`); `menu_agent` plan/tarif süzgeci yalnız eşleşen kurala bakar (bilinmeyen ilaçta da engellemez).

(Görev 26 merge, borç → 25e): `menu_agent` plan/tarif süzgeci ve `ilac_etkilesim.yemekte_riskli_ilac_etkilesimi` yalnız eşleşen kurala bakıyor (taslak/bilinmeyen ilaç boşluğu görünmüyor); `chat.py` hızlı yolu yalnız `avoid` kurallarını engelliyor.

(Görev 28-2/4, 25e-6): menü taraması ve `ilac_etkilesim.yemekte_riskli_ilac_etkilesimi` taslak/tanınmayan ilaçta "Emin değilim" veriyor (`tests/test_ilac_belirsiz_25e6.py`). `routers/tools.py::_check_tool_output_safety` (plan/tarif/atıştırmalık/bütçe/CureBot araçları/öğün değişimi) ve sohbet grafiği `denetleyici_node` zaten `review_required` + uyarı veriyor (metin `user_facing_safety_guidance` ile yumuşatılıyor, ham "Emin değilim" geçmez). `nodes.py::mutfak_sefi_node._check` yalnız avoid/block'a bakar (bilinmeyen ilaç etiketi yukarıdaki denetleyiciden gelir). Ölü kod: `nodes.py::aile_ortak_menu_olustur` üretimde çağrılmıyor (yalnız testler + `tests/safety_gate/llm_payload.py`); canlı bir yola bağlanırsa taslak/bilinmeyen ilaç etiketi eklenmeli, aksi halde silinmeli. Ayrıca (Görev 50) `nodes.py:988`'deki birleşik `ResolvedFoodConstraints` `alerji_alani_dolu` bayrağını vermiyor (varsayılan False): canlı yola bağlanırsa üyelerin bayrağı OR'lanmalı, yoksa alerjili ailede içeriği bilinmeyen besin sessizce "kısıt yok" alır (fail-open).

(Görev 36, kural bazlı taslak): ilaç-besin kararı kural bazında (`kural_taslak_mi`): eşleşen kural kendi seviyesini verir, taslak kural yalnız sıkılaştırır, kartta `TASLAK_KURAL_NOTU`; eşleşme yokken ≥1 onaylı kuralı olan ilaç (levotiroksin) onaylı davranışta kalır, tüm kuralları taslak olan ilaç "Emin değilim". `test_kismen_onayli_ilac_yok` kalktı, yerine `tests/test_kural_bazli_taslak_36.py`. Bilinen açıklar: taslak notu yalnız `besin_karari` kartında (`safety_checker`/`routers/tools`/`menu_agent` açıklamasında yok); "hindistan cevizi" levotiroksinde ceviz kuralını tetikler (fail-closed FP); levotiroksin taslak kuralları Hüsna onayı bekliyor: `.tmp/reports/husna_levotiroksin_formu.csv`.

### Böbrek ve profil çözümü
(Görev 33, borç): (1) Profilde böbrek EVRESİ/diyaliz/nakil alanı yok; evre-bağımlı sınırlar (potasyum GFH<30, fosfor, protein) yazılamıyor → ayrı görev: kategori seçimi (G1–G5/diyaliz/nakil), SAYI YOK, DB göçü + `mentor-architect`. Bugün böbrek profilinde kuralı olmayan her besin "Emin değilim" (`besin_karari.py`, `KBH_KURAL_KIMLIGI`); KCl tuz ikamesi ve fosfat katkılı gıda TASLAK Dikkat (`onaylayan=null`, Hüsna onayı bekliyor: `.tmp/reports/husna_kbh_formu.csv`). (2) KDOQI 2020 (AJKD) yayıncı 403 verdiği için indirilemedi; TND beslenme kılavuzu bulunamadı. KBH kuralları KDIGO 2024 (s.113) + T.C. Sağlık Bakanlığı KBH Klinik Protokolü 2020 (s.31-32; TND DEĞİL) ile kayıtlı (`data/clinical_evidence_registry.json` → `hastalik_kurallari`). (3) Nakil ayrı kural almadı; yalnız genel böbrek kartını alır.

(Görev 38b) Borç: profil çözümü (alerji/hastalık metni) çoğul/çekim eklerini genel olarak tanımıyor ("ağaç yemişleri" tek tek alias'la çözüldü); profil çözümünün `turkce_eslestirici` ile çekimleri tanıması ayrı görev olarak değerlendirilecek.

### Bütçe ve Görev 30 ön koşulları
(Görev 23c) Taslak eşikler diyetisyen onayı bekliyor: `src/budget/haftalik.py` "yoğun dilim" (`DILIM_MIN_ASIM_GUNU`, `DILIM_YOGUNLUK_ESIGI`) ve "tekrarlayan aşım" (`TEKRARLAYAN_ASIM_ESIGI`, `MIN_VERI_GUNU`).

(Görev 29, borç): (1) Eski `budget_habits` kayıtları artık bütçeye GİRMEZ (`servis.gun_durumu`; test `test_eski_aliskanlik_kayitlari_butce_hesabina_girmez`); tablo, dışa aktarma ve silme aynen. (2) `src/budget/oneri.py` + `servis.atistirmalik_onizle/oneriyi_uygula` donduruldu, 410 uçları oraya ulaşmaz (test var); v2 `butce_ekle_onizle` yalnız `atistirmalik_etkisi`'ni kullanır. **Görev 30 ön koşulu:** dondurulmuş öneri kodu yeniden açılmadan ÖNCE silinen HTTP güvenlik testleri (ilaç kuralı, alerji, hipoglisemi, kalem güvenliği, alışkanlık/statin-greyfurt vb.) yeniden yazılır; silinen testlerin tam listesi `.tmp/reports/gunluk_rapor.md` → "Görev 29-1..4" bölümü (`test_budget_api` 15 test, `test_budget_mineraller` 4, `test_standart_yemek_arama` 2, `test_budget_tarih_aciklama` 1, E2E 8). (3) `makro_ekle` aracı devre dışı ama araç listesinde ve prompt'ta duruyor (Görev 30'da kaldırılır).

(Görev 30-0) **Görev 30:** v2 aracı alerjili profilde de güvenli öneri üretebilmeli (bugün alerjili profilde `siki` süzgeç her adayı "içerik bilgisi yeterli değil" diye eler; kontrol testi `test_a_kontrol_alerjisiz_profilde_ayni_adaylar_onerilir`).

(Görev 30-0c) Silinen Görev 29 testleri ↔ koruyan test eşlemesi `tests/sozlesme/README.md`.

### Auth ve hesap
(Görev 28-3b, bilinçli kabul): (1) Şifre sıfırlamada hedefli kilitleme — e-postayı bilen biri 5 yanlış denemeyle hesabın açık kodunu yakıp saatlik hesap sınırını doldurabilir (hizmet engelleme; admin yeni kod üretir). Hesap başına sınır IP'ye bağlı olmadığı için bu bedelle seçildi. (2) Şifre sıfırlama/değiştirmeden sonra eski access token ≤15 dk geçerli kalır (`pv` yalnız yenileme jetonunda denetlenir): beta için kabul, sonra değerlendirilecek.

(Görev 28-3 merge, borç): telefonla kayıtlı eski hesaplar e-postasız → şifre sıfırlama yok (canlıya geçişte e-posta ekleme akışı gerekir; beta hesapları e-postayla kayıtlı).

### Eval, widget ve analitik
(Görev 25d-4/5, eval borcu): canlı eval kota nedeniyle eksik (v1 41/69, v2 45/69 erişilemedi); ücretli katman sonrası yeniden koşulacak. `gemini-2.5-flash` 404 → model zinciri resmi listeden güncellenmeli.

(Görev 28-2 merge, borç): v2 widget'a bağlanınca (25e) geri bildirim akışı v2 `mesaj_id`/`mod`/`kullanilan_araclar`'na bağlanmalı (bugün widget yalnız v1 SSE `mesaj_id` olayını kullanıyor, `yol="v1"`). `/api/analytics/event` anonim 500'ün kök nedeni bulunamadı (4 senaryoda yeniden üretilemedi; `_optional_account` savunması + `tests/test_analytics_anonim_olay.py` var).
