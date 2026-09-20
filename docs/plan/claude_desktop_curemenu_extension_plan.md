# CureMenu — Claude Desktop Yerel MCP / Extension Mimari Planı

| Alan | Değer |
|---|---|
| Doküman tipi | Mimari tasarım (salt-okunur inceleme) |
| Sürüm | v0.1.0 — TASLAK |
| Tarih | 2026-09-08 |
| Durum | **ONAY BEKLİYOR** — uygulama yok |
| Kapsam | CureMenu deposu için Claude Desktop'ta çalışacak yerel MCP sunucusu ve skill/talimat dağıtımı |
| Yöntem | Salt-okunur depo incelemesi + resmî MCP/Claude Desktop dokümantasyonu |

> **Bu doküman hiçbir kod, plugin, manifest veya yapılandırma dosyası üretmez.**
> Hiçbir veritabanına bağlanılmamış, hiçbir secret veya PHI okunmamıştır.
> Aşağıdaki Faz 1–4 adımlarının **her biri ayrı onay gerektirir.**
>
> Bu doküman `docs/plan/postgres_migration_plan.md` ve
> `docs/plan/production_architecture_plan.md` ile aynı "önce plan, sonra ayrı
> onay" kuralına tabidir.

---

## 0. Yönetici Özeti

Bugün terminalde (Claude Code) yaptığımız iş — dosya okuma, kod inceleme, test
çalıştırma, migration doğrulama, Git, güvenlik taraması, PHI/PII denetimi, audit
raporu okuma — Claude Desktop'ta **doğrudan çalışmaz**. Claude Desktop varsayılan
kurulumda diske erişemez, komut çalıştıramaz, alt-ajan (subagent) çalıştıramaz ve
hook desteklemez.

Bu yetenekleri Desktop'a taşımanın tek meşru yolu, **tek bir yerel MCP sunucusu**
(`curemenu-local`) yazmak ve incelemeye dair uzman davranışını **skill / proje
talimatı** olarak ayrıca taşımaktır. Bu iki katman birbirini ikame etmez:

- **MCP sunucusu** = *yetenek* (dosya okur, test koşar, şema çıkarır, tarar).
- **Skill / proje talimatı** = *muhakeme* (neye bakılacağı, hangi eşiğin ihlal
  sayıldığı, hangi bulgunun P0 olduğu).

Terminaldeki `code-reviewer` / `security-reviewer` gibi **alt-ajanların Desktop'ta
karşılığı yoktur**; bunlar "inceleme persona'sı" olarak skill'e dönüşür ve kanıtı
MCP araçlarından toplar.

**Güvenlik duruşu:** sunucu **varsayılan olarak salt-okunur**, **yalnızca yerel
geliştirme ortamında** çalışır, `APP_ENV` prod/staging/beta ise **başlamayı
reddeder**, ve PHI/secret içerebilecek yolları (`.env`, `*.db`,
`database_backups/`, `railway_healmenu_readonly.db`, `chroma_db/`, `logs/`)
**okuyamaz**. Veritabanından **satır verisi hiç dönmez** — yalnızca şema ve
sayaçlar.

**OmniRoute deposunda hiçbir yerde geçmiyor** (grep + `git log --all` doğrulandı).
Bu nedenle ayrı, ikinci bir entegrasyon olarak ve ancak Faz 4'te ele alınır.

---

## 1. Mevcut Durum Tespiti (kanıt)

### 1.1 Claude Desktop tarafı

| Bulgu | Kanıt |
|---|---|
| Claude Desktop kurulu | `%APPDATA%\Claude\` mevcut |
| **Kayıtlı MCP sunucusu yok** | `claude_desktop_config.json` yalnızca `coworkUserFilesPath` + `preferences` içeriyor; `mcpServers` anahtarı **hiç yok** |
| Kurulu extension yok | `Claude Extensions` dizini yok |
| Platform | Windows 11 Pro 26200; Desktop Windows'ta tam MCP desteği veriyor |
| Yerel runtime | Python 3.12.14, Node v24.12.0, npm 11.6.2, `uv` mevcut |

Yani **temiz sayfa** — mevcut bir Desktop yapılandırmasını bozma riski yok.

### 1.2 Depo tarafı (Claude Code yapılandırması)

| Yüzey | Durum |
|---|---|
| `.mcp.json` | Tek sunucu: `playwright` (`npx -y @playwright/mcp@latest`, stdio) |
| `.claude/settings.json` | `enabledMcpjsonServers: ["playwright"]` + `PreToolUse` hook |
| `.claude/hooks/secret_env_guard.py` | 191 satır; `Write\|Edit\|NotebookEdit` üzerinde secret/env yazımını bloklar |
| `.claude/agents/` | 1 dosya: `safety-regression-reviewer.md` |
| `.claude/skills/` | 16 skill |
| `.agents/skills/` | 21 skill (kısmen `.claude/skills/` ile **çakışan adlar**) |
| `skills-lock.json` | Skill kaynak + hash kilit dosyası |
| MCP sunucu kodu | **Yok.** `mcp` / `fastmcp` bağımlılığı yok, `src/` içinde MCP importu yok |

**Not:** `.agents/skills/` ve `.claude/skills/` arasında ad çakışması var
(`api-design`, `hipaa-guardian`, `slop-detector`, `testing-*`, `find-skills`,
`agent-reach`, `healthcare-audit-logger`). Desktop'a taşımadan önce **tek
kaynak** seçilmeli — aksi halde hangi sürümün yüklendiği belirsizleşir.
(`docs/audit/development_tooling_inventory.md` §2 aynı riski not ediyor.)

### 1.3 Çalışma zamanı gerçekleri (MCP tasarımını doğrudan kısıtlar)

| Gerçek | Sonuç |
|---|---|
| Runtime DB **yalnızca SQLite** (`src/database.py`, ham `sqlite3`, WAL) | "PostgreSQL aracı" bugün prod'a değil, yalnızca yerel staging cluster'a bakabilir |
| PostgreSQL **yalnızca** `alembic/env.py` içinde (`CUREMENU_DATABASE_URL`) ve yerel `127.0.0.1:5433` staging cluster'ında | Ağ üzerinden PG bağlantısı gerekmiyor |
| SQLAlchemy engine/session **uygulamada yok** | ORM tabanlı introspection yerine `PRAGMA` / `information_schema` gerekir |
| Alembic `target_metadata = None` | autogenerate yok; migration doğrulaması sürüm karşılaştırmasıyla yapılır |
| 3 alembic sürümü; `downgrade()` gövdeleri **no-op** | Şema geri alma **mevcut değil** (`postgres_staging_findings.md` §2 Bulgu 4) |
| Makefile / task runner **yok** | Her işlem açık `python -m ...` çağrısı; MCP aracı bunu birebir sarmalar |
| Prod = Railway, **tek konteyner**, `--workers 1` | `CUREMENU_INSTANCE_COUNT > 1` startup'ta `ValueError` |
| Çalışma ağacı **kirli** (7 değişik + çok sayıda izlenmeyen dosya) | Sunucu temiz baseline varsaymamalı |

### 1.4 Diskteki riskli varlıklar (deny-list'in gerekçesi)

Depo kökünde ve alt dizinlerde bulunan, **PHI veya secret içerebilecek** dosyalar:

```
.env                                          # gerçek secret
healmenu.db / .db-wal / .db-shm               # yerel kullanıcı verisi
database.db
railway_healmenu_readonly.db                  # PROD ANLIK GÖRÜNTÜSÜ (3.3 MB)
database_backups/healmenu_backup_*.db(+wal/shm)
chroma_db/                                    # gömülü hafıza vektörleri
.tmp/*.db  (browser_dev, telemetry_test, ...)
tmp/pgstage/*.db
data/rag_candidates/
security_quarantine/ , outputs/ , output/ , artifacts/
logs/ , *.log , tmp/manual-uvicorn.*.log
```

`railway_healmenu_readonly.db` özellikle kritik: `docs/audit/AUDIT_INDEX.md` §2.7
bunu "muhtemelen veri yedeği, silmeden önce doğrula" olarak işaretliyor. Bir
dosya sistemi MCP aracının bu dosyayı okuyabilmesi **prod PHI'sinin model
bağlamına girmesi** demektir. Kesin deny.

### 1.5 Bulunamayan kaynaklar

| İstenen | Durum |
|---|---|
| `docs/handoff/` | **Mevcut değil.** Depoda böyle bir dizin yok |
| `OmniRoute` | **Depoda hiç geçmiyor.** ripgrep (tüm depo, case-insensitive), dizin bazlı `grep -ril`, ve `git log --all -i --grep` — sıfır eşleşme |

---

## 2. Madde 1 — Claude Desktop'un doğrudan desteklediği yetenekler

Bu ayrımı netleştirmek planın geri kalanını belirliyor.

### 2.1 Doğrudan destekleniyor (MCP gerekmez)

| Yetenek | Not |
|---|---|
| Sohbete **manuel yüklenen** dosyaları okuma | Kullanıcının sürükleyip bıraktığı dosya. Diske erişim değil |
| **Projects** — proje bazlı özel talimat + proje bilgi tabanı | Bizim "muhakeme katmanı" için ana taşıyıcı |
| **Skills** — `Ayarlar → Yetenekler/Skills` üzerinden **ZIP yükleme** | ⚠️ **Yalnızca buluta yüklenir**; yerel dosya sisteminden skill okunamaz (bkz. §2.3) |
| **Artifacts** — rapor/tablo/görsel üretimi | Denetim çıktısını sunmak için uygun |
| Yerel MCP sunucusu kaydı (`claude_desktop_config.json`, stdio) | Bizim ana entegrasyon noktamız |
| **Extensions** — `.mcpb` paketi tek tıkla kurulum | Paketleme hedefimiz (§12) |
| Araç çağrısı başına **kullanıcı onayı** | İzin modelimizin temeli |
| Secret'ları OS keychain'de saklama (`.mcpb` user config) | Secret'ı config JSON'a yazmamayı sağlar |

### 2.2 Doğrudan **desteklenmiyor** (MCP ile sarmalanmalı)

| Terminalde var | Desktop'ta |
|---|---|
| Dosya sistemi okuma/yazma | ❌ — MCP gerekir |
| Bash / PowerShell komutu | ❌ — MCP gerekir |
| `pytest`, `alembic`, `ruff`, `bandit` | ❌ — MCP gerekir |
| Git işlemleri | ❌ — MCP gerekir |
| Grep / kod arama | ❌ — MCP gerekir |

### 2.3 Desktop'ta **hiç karşılığı olmayan** Claude Code kavramları

Bunlar planın en önemli kısıtları:

| Claude Code kavramı | Desktop'ta karşılığı | Sonuç |
|---|---|---|
| **Subagent** (`.claude/agents/*.md`) | **Yok** | `database-reviewer`, `security-reviewer`, `healthcare-reviewer`, `python-reviewer` ayrı ajan olarak çalışamaz → skill persona'sına dönüşür (§4) |
| **Hook** (`PreToolUse` / `PostToolUse` / `Stop`) | **Yok** | `secret_env_guard.py` koruması taşınamaz → koruma **MCP sunucusunun içine** gömülmeli (§8) |
| **Yerel** `.claude/skills/` klasörü | **Yok** — skill yalnızca ZIP olarak buluta yüklenir | Skill'ler cihazdan bağımsız hale gelir; makineye özgü yol/komut içeremezler |
| `.mcp.json` proje-yerel sunucu | **Yok** — Desktop global `claude_desktop_config.json` kullanır | Sunucu, depo kökünü **argüman olarak** almalı |
| `/slash` komutları | **Yok** | Skill içi "reçete" olarak yeniden yazılır |
| `CLAUDE.md` otomatik yükleme | **Yok** — yerine Project custom instructions | `.claude/rules/ecc/**` özeti proje talimatına taşınır |

> **Kritik çıkarım:** Skill'ler buluta yüklendiği için **her cihazda görünür**.
> Bu nedenle skill içeriği asla makineye özel yol, secret, PG parolası veya
> "şu komutu çalıştır" talimatı içermemelidir. Yürütme daima MCP aracında
> kalır, muhakeme skill'de.

---

## 3. Madde 2 — MCP aracı olması gereken terminal işleri

`curemenu-local` sunucusunun önerilen araç yüzeyi. Tümü **onaya tabi**, çoğu
**salt-okunur**.

**Risk sınıfları:** `RO` = salt-okunur · `RW` = yazar · `EXEC` = süreç başlatır ·
`DESTR` = geri alınamaz.

### 3.1 Depo & kod okuma (RO)

| Araç | Girdi | Çıktı | Sınır |
|---|---|---|---|
| `repo_tree` | alt yol, derinlik | Dizin ağacı | Deny-list uygulanır; `.venv`, `node_modules`, `chroma_db` hariç |
| `repo_read` | dosya yolu, satır aralığı | Dosya içeriği | Allow-list uzantı + deny-list yol; maks. 2000 satır / 400 KB |
| `repo_search` | regex, glob | Eşleşen satırlar | ripgrep sarmalı; maks. 250 sonuç; ikili dosya hariç |
| `repo_outline` | dosya yolu | Sembol listesi (fonksiyon/sınıf imzaları) | Gövdeler katlanır — bağlam tasarrufu |

### 3.2 Test & doğrulama (EXEC)

| Araç | Sarmaladığı komut | Sınır |
|---|---|---|
| `run_tests` | `python -m pytest -q tests --ignore=tests/e2e` (+ dosya/`-k` filtresi) | Timeout 900 s; `--basetemp=.tmp/pytest-mcp`; `-p no:cacheprovider`; çıktı son 400 satıra kırpılır |
| `run_safety_tests` | `pytest tests/test_safety_constraints.py` (54 klinik senaryo) | Aynı |
| `run_telemetry_tests` | `pytest tests/test_llm_telemetry.py` (zero-PHI) | Aynı |
| `run_e2e` | `pytest -q tests/e2e` | **Ayrı, açık onay** — gerçek uvicorn alt süreci + tarayıcı başlatır; `CUREMENU_E2E_REQUIRE_BROWSER` gerektirir |
| `run_coverage` | `pytest --cov=src --cov-report=term-missing` | Yalnızca özet tablo döner |

### 3.3 Kod kalitesi & tip (EXEC, RO etkili)

`lint_check` tek araç, alt-mod parametresiyle: `ruff check src tests` ·
`black --check src tests` · `mypy src` · `bandit -r src/`.
`black`'in **yazan** modu (`--check` olmadan) bilerek **dışarıda bırakıldı** —
biçimlendirme `apply_*` sınıfına girer, Faz 3.

### 3.4 Veritabanı (RO — satır verisi asla dönmez)

| Araç | Ne yapar | Kesin sınır |
|---|---|---|
| `db_schema` | Tablo/sütun/index listesi | SQLite: `PRAGMA table_info` · PG: `information_schema`. **`SELECT *` yok** |
| `db_counts` | Tablo başına `COUNT(*)` | Yalnızca tam sayı |
| `db_integrity` | `PRAGMA foreign_key_check`, `PRAGMA integrity_check` | Yalnızca ihlal **sayısı** ve tablo adı; ihlal eden satır **döndürülmez** |
| `db_wal_state` | `PRAGMA journal_mode`, WAL boyutu | Çalışan uvicorn ile eşzamanlılık teşhisi |

**Serbest SQL aracı yoktur ve olmayacaktır.** Gerekçe: `profiles.telefon`,
`profiles.sifre_hash`, `interaction_logs.metadata` ve `media_assets` (base64)
`docs/audit/database_audit.md` §3'e göre asla loglanamaz. Serbest SQL, bu
matrisi tek bir sorguyla geçersiz kılar.

### 3.5 Migration (RO + kapılı EXEC)

| Araç | Sınıf | Not |
|---|---|---|
| `alembic_status` | RO | `current` + `heads` + fark; `src/readiness.py` ile aynı mantık |
| `alembic_history` | RO | Sürüm zinciri |
| `alembic_upgrade` | EXEC, **onay + ortam kapısı** | Yalnızca yerel SQLite veya `curemenu_staging` / `curemenu_test_clean`. Ön koşul: doğrulanmış yedek (§6.4) |
| `alembic_downgrade` | **DESTR — Faz 1'de HİÇ AÇILMAZ** | `downgrade()` gövdeleri no-op; `downgrade base` DB'yi sıfırlar |

### 3.6 Git (RO + kapılı RW)

| Araç | Sınıf |
|---|---|
| `git_status`, `git_diff`, `git_log`, `git_show`, `git_branch_list` | RO |
| `git_add` + `git_commit` | RW — **onay**, yalnızca `main` **dışındaki** dalda |
| `git_push`, `git_reset --hard`, `git_checkout --`, force-push | **Hiç açılmaz.** Dışa dönük / geri alınamaz |

### 3.7 Güvenlik & PHI (RO — asıl değer burada)

| Araç | Sarmaladığı | Kaynak |
|---|---|---|
| `phi_scan_code` | `detect-phi.py` / `scan-code.py` | `.claude/skills/hipaa-guardian/scripts/` |
| `phi_scan_logs` | `scan-logs.py` | aynı |
| `phi_scan_auth` | `scan-auth.py` (PHI uçlarında kimlik doğrulama) | aynı |
| `phi_scan_response` | `scan-response.py` (yanıt gövdesi sızıntısı) | aynı |
| `phi_report` | `generate-report.py` | aynı |
| `secret_scan` | `secret_env_guard.py` mantığının **tarama** moduna çevrilmiş hâli | `.claude/hooks/` |
| `package_safety` | `python scripts/check_package_safety.py --source-root .` | `scripts/` |
| `skill_audit` | `tools/skill-audit` CLI (prompt injection + secret + shell) | `tools/` |

> `hipaa-guardian`'ın 8 çalıştırılabilir script'i olması bu skill'i **araç**
> sınıfına sokan asıl nedendir (§5).

### 3.8 Denetim & doküman gezinme (RO)

| Araç | Ne için |
|---|---|
| `audit_index` | `docs/audit/AUDIT_INDEX.md` + `evidence_index.md` yapılandırılmış okuma |
| `risk_lookup` | `risk_register.md` içinde RSK-xx / A-xx satırı çekme |
| `doc_read` | `docs/**` altında sınırlı okuma (deny-list yine geçerli) |

Bu araçlar, `AUDIT_INDEX.md` §3.1'deki **"çelişki hâlinde `evidence_index.md`
bağlayıcıdır"** kuralını Desktop'ta uygulanabilir kılar.

### 3.9 Operasyon (RO / dry-run)

| Araç | Sınıf | Not |
|---|---|---|
| `health_probe` | RO | **Yalnızca** `127.0.0.1` `/live` + `/ready`. Railway/Render URL'i **reddedilir** |
| `retention_dryrun` | RO | `scripts/enforce_data_retention.py` **`--apply` olmadan**. `--apply` MCP'de **hiç yoktur** |
| `cost_report` | RO | `scripts/cost_report.py` — anonim toplamlar (`llm_usage`) |
| `verify_backup` | RO | `scripts/verify_sqlite_backup.py --source --backup` — satır içeriği yazmaz |

### 3.10 MCP'ye **girmeyecek** işler (bilinçli dışlama)

| İş | Gerekçe |
|---|---|
| `alembic downgrade base` | Geri alınamaz, `downgrade()` no-op |
| `enforce_data_retention --apply` | Geri alınamaz silme; onaylı bakım penceresi gerektirir (`DATA_LIFECYCLE.md`) |
| Orphan-row temizliği | `production_architecture_plan.md` §8'e göre **tek geri alınamaz adım** |
| Secret rotasyonu | Provider panelinde **elle**; secret CLI argümanı olamaz (`OPERATIONAL_SECURITY_ROTATION_PLAN.md` §2.3) |
| Cutover adımları | Ö1–Ö10 kapısı + ayrı doğrulayıcı rolü gerektirir |
| Prod DB'ye herhangi bir bağlantı | §6.3 |
| `pip install` / bağımlılık değişikliği | Tedarik zinciri yüzeyi; `constraints.txt` disiplinini bozar |
| `git push` / PR açma | Dışa dönük eylem |

---

## 4. Madde 3 — Proje talimatı olarak taşınacak skill'ler

**Kriter:** çalıştırılabilir kodu yok, saf muhakeme/kontrol listesi → **Project
custom instructions** veya yüklenen **Skill ZIP**.

| Kaynak | Taşıma biçimi | Gerekçe |
|---|---|---|
| `clinical-safety-review` (`.claude/skills/`) | **Project instructions — çekirdek** | CureMenu'ye özgü; her incelemede geçerli |
| `healthcare-audit-logger` | Skill ZIP | Yalnızca `SKILL.md` + `README.md`, script yok |
| `api-design` | Skill ZIP | Protokol katmanı rehberi, çalıştırılabilir yok |
| `testing-integration` | Skill ZIP | Test deseni rehberi |
| `testing-llm` | Skill ZIP | LLM/RAG değerlendirme deseni |
| `safety-regression-reviewer` (`.claude/agents/`) | **Skill ZIP (persona)** | Desktop'ta subagent yok |
| `database-reviewer` (global agent) | **Skill ZIP (persona)** | Kanıtı `db_schema` / `alembic_status` araçlarından toplar |
| `security-reviewer` (global agent) | **Skill ZIP (persona)** | Kanıtı `secret_scan` / `bandit` / `phi_scan_*` araçlarından toplar |
| `healthcare-reviewer` (global agent) | **Skill ZIP (persona)** | Kanıtı `phi_scan_*` + audit doküman araçlarından toplar |
| `python-reviewer` (global agent) | **Skill ZIP (persona)** | Kanıtı `lint_check` / `run_tests` araçlarından toplar |
| `.claude/rules/ecc/common/*` özeti | Project instructions | 800-satır tavanı, %80 kapsam, immutability, conventional commit |

### 4.1 Project custom instructions'a girmesi gereken sabit kurallar

`docs/audit/CONSOLIDATED_ACTION_PLAN.md` §8 ve `risk_register.md` §8'den türetilen,
**her oturumda geçerli** olması gereken 8 kural:

1. Bir görev ancak **testle kanıtlandığında** kapanır; iddia yeterli değildir.
2. `CLIN` sahipli görevler (A-05, A-07, A-13) **uzman imzası olmadan** kapanmaz.
3. A-19 (B2B klinik akış), A-09 (`data_access_log`) ve A-10 (onay/grant modeli)
   kapanmadan **başlatılamaz** — ihlali P0.
4. Kapanan risk satırı **silinmez**, `KAPANDI` + commit ref ile işaretlenir.
5. Rapor ile `evidence_index.md` çelişirse **`evidence_index.md` bağlayıcıdır**.
6. Kod karşılığı olmayan yetenek "mevcut" olarak sunulamaz.
7. Hiçbir dosya kendi inisiyatifiyle **silinmez** — silme kararı kullanıcınındır.
8. Test sayısı için kanonik kaynak `docs/plan/load_testing_plan.md` §1.1'dir
   (675 toplanan / 645 CI kapsamı / 58 dosya). **"%100 geçti" iddiası geri
   çekilmiştir** (C-08).

---

## 5. Madde 4 — Gerçek araç / MCP olarak uygulanacak skill'ler

**Kriter:** çalıştırılabilir script'i veya CLI'ı var → **MCP aracı**.

| Skill | Uygulama biçimi | Detay |
|---|---|---|
| **`hipaa-guardian`** | `curemenu-local` içinde **5 araç** | 8 script mevcut: `detect-phi.py`, `scan-code.py`, `scan-logs.py`, `scan-auth.py`, `scan-response.py`, `generate-report.py`, `validate-controls.sh`, `pre-commit-hook.sh`. Her biri JSON çıktı verecek şekilde sarmalanır |
| **`slop-detector`** | **Ayrı MCP sunucusu** — sarmalama gerekmez | Aracın kendi `slop-detector mcp` alt komutu var. `claude_desktop_config.json`'a **doğrudan** ikinci sunucu olarak kaydedilir. `review`/`pulse`/`sweep` ajan yüzeyleridir |
| `tools/skill-audit` | `curemenu-local` içinde `skill_audit` aracı | Skill ZIP'lerini Desktop'a yüklemeden **önce** denetlemek için — prompt injection savunması |
| `playwright` (mevcut `.mcp.json`) | **Ayrı MCP sunucusu**, isteğe bağlı | `npx -y @playwright/mcp@latest`. Faz 3'e ertelenir; tarayıcı otomasyonu ayrı risk yüzeyi |

### 5.1 Karma durum: hem talimat hem araç

`clinical-safety-review` ve `security-reviewer` **muhakeme** olarak skill'de
kalır, ama **kanıtı** MCP araçlarından toplar. Doğru çalışma biçimi:

```
Kullanıcı: "Bu değişikliği klinik güvenlik açısından incele"
  → Skill (clinical-safety-review) neye bakılacağını söyler
  → git_diff             → değişen dosyalar
  → repo_read            → ilgili kod
  → phi_scan_code        → PHI bulguları
  → run_safety_tests     → 54 klinik senaryo
  → Skill bulguları AUDIT_INDEX önem seviyelerine göre sınıflar
```

Bu ayrım korunmazsa skill'e komut gömülür ve **bulut tarafındaki skill,
makineye özgü yürütme talimatı taşımaya başlar** — §2.3'teki uyarı.

---

## 6. Madde 5–7 — İzin, veritabanı ve ortam sınırları

### 6.1 Dosya erişim izinleri

Sunucu tek bir **kök** argümanıyla başlatılır (`--repo-root`). Kök dışına çıkan
her yol reddedilir (symlink ve `..` normalizasyonu sonrası kontrol).

**ALLOW (okuma):**
```
src/**            tests/**          scripts/**        alembic/**
docs/**           frontend/**       config/*.yml      config/*.co
.github/**        tools/**          api.py  run.py
pyproject.toml    requirements*.txt constraints.txt   alembic.ini
railway.json      render.yaml       .env.example      .gitignore
.claude/**  .agents/**  skills-lock.json
```

**DENY (mutlak — okuma dahil):**
```
.env  .env.*            (istisna: .env.example)
*.db  *.db-wal  *.db-shm  *.sqlite  *.sqlite3
railway_healmenu_readonly.db
database_backups/**      chroma_db/**
data/rag_candidates/**   security_quarantine/**
logs/**  *.log           artifacts/**  output/**  outputs/**
.tmp/**  tmp/pgstage/**  temp_extract/**
.venv/**  node_modules/**  **/__pycache__/**  *.pyc
*.zip  *.download  *.bak
.git/objects/**  .git/config
```

**Yazma:** Faz 1–2'de **hiç yok**. Faz 3'te yalnızca `docs/plan/**`,
`docs/audit/**` ve `tests/**` altına, dosya başına açık onayla.

**Ek kural:** `repo_read` bir dosyayı döndürmeden önce `secret_scan` desenlerini
içerik üzerinde çalıştırır; yüksek-entropi eşleşme bulunursa **maskeleyerek**
döndürür ve maskelendiğini bildirir. Bu, `secret_env_guard.py`'nin okuma
yönündeki karşılığıdır.

### 6.2 SQLite güvenlik sınırları

1. **Salt-okunur açılış.** Bağlantı yalnızca URI modunda:
   `file:<path>?mode=ro` (mümkünse `&immutable=1`). Yazma denemesi hata verir.
2. **Yol allow-list'i.** Yalnızca `CUREMENU_DB_PATH`'in gösterdiği **yerel dev**
   dosyası. `railway_healmenu_readonly.db`, `database_backups/*`, `.tmp/*.db`,
   `tmp/pgstage/*.db` **reddedilir** — bunlar prod anlık görüntüsü / yedek.
3. **Satır verisi yok.** Yalnızca `PRAGMA`, `sqlite_master`, `COUNT(*)`.
   `SELECT` ile sütun değeri **hiçbir koşulda** dönmez.
4. **WAL eşzamanlılığı.** DB dosyası çalışan bir uvicorn tarafından tutuluyor
   olabilir; araç `busy_timeout` uygular ve kilitlenirse **hata döner, beklemez**.
5. **Sonuç boyutu.** Yanıt 200 KB'ı aşarsa kesilir.

### 6.3 PostgreSQL güvenlik sınırları

Bugün PG yalnızca (a) `alembic/env.py` içinde ve (b) yerel staging cluster'ında
mevcut. Sınırlar:

1. **Host allow-list:** yalnızca `127.0.0.1` / `localhost`, yalnızca port `5433`.
   Herhangi bir dış host → **bağlanmadan reddet**.
2. **Veritabanı adı allow-list:** yalnızca `curemenu_staging` ve
   `curemenu_test_clean`. Başka ad → reddet.
   (`docs/audit/development_tooling_inventory.md` §7 "Zero-Secret & Isolation"
   kancasıyla birebir aynı kural.)
3. **Parola yalnızca oturum-içi env:** `CUREMENU_PG_PASSWORD` süreç ortamından
   okunur. **Diske yazılmaz** (`tmp/.pg_secret` gibi bir dosya **yok**),
   **CLI argümanı olarak geçirilmez**, log'a düşmez. Her `except` bloğunda
   `str(e).replace(pwd, "********")` maskelemesi zorunlu.
4. **Salt-okunur rol önerisi:** araçlar `curemenu_mcp_ro` gibi yalnızca
   `CONNECT` + `USAGE` + `SELECT`(information_schema) yetkili bir rolle
   bağlanmalı. Uygulama rolü kullanılmamalı.
5. **`statement_timeout = 5s`** ve `idle_in_transaction_session_timeout` set edilir.
6. **`CUREMENU_DATABASE_URL` doğrulaması:** değer loopback dışını gösteriyorsa
   sunucu **başlamayı reddeder** (parolayı hiç okumadan, yalnızca host/port
   ayrıştırarak). URL değeri **hiçbir zaman** log'lanmaz veya modele döndürülmez.
7. **Yazma yok.** `alembic_upgrade` dışında hiçbir araç PG'ye yazamaz; o da
   §6.4 kapısına tabidir.

### 6.4 Production / staging korumaları

**Katman 1 — Başlatma kapısı (sunucu ayağa kalkarken):**

```
APP_ENV ∈ {prod, production, staging, beta, closed-beta}  → BAŞLAMAYI REDDET
CUREMENU_INSTANCE_COUNT > 1                               → REDDET
CUREMENU_DATABASE_URL host ∉ {127.0.0.1, localhost}       → REDDET
CUREMENU_DB_PATH ∈ deny-list (prod snapshot / backup)     → REDDET
LANGCHAIN_TRACING* veya LANGSMITH_TRACING* = true         → UYAR
```

Bu, `src/config.py::validate_startup_security()` mantığının MCP tarafındaki
aynası. Fark: uygulama prod'da **sıkılaşır**, MCP sunucusu prod'da **hiç
çalışmaz**.

**Katman 2 — Ağ kapısı:**
`health_probe` yalnızca `127.0.0.1`. Railway/Render alan adları **reddedilir**.
Sunucunun **hiçbir aracı giden HTTP isteği yapmaz** (paket kurma, model çağrısı,
webhook yok).

**Katman 3 — Yazma kapısı:**
`alembic_upgrade` ön koşulları (hepsi sağlanmazsa **ABORT**):
1. Hedef DB yerel SQLite **veya** `curemenu_staging` / `curemenu_test_clean`.
2. `verify_backup` son 60 dakika içinde **PASS** dönmüş.
3. `alembic_status` mevcut/head farkını göstermiş ve kullanıcı görmüş.
4. Kullanıcı Desktop diyaloğunda açıkça onaylamış.
5. `APP_ENV` local/development.

**Katman 4 — Yasak liste:** §3.10.

**Not (RB6 riski):** migration bugün konteyner başlangıcında
(`scripts.bootstrap_staging`) çalışıyor. MCP'den elle `alembic upgrade`
çalıştırmak, aynı anda çalışan bir uvicorn varsa **migration yarışı** yaratır.
Araç, çalışan yerel sunucu tespit ederse uyarmalıdır.

### 6.5 Secret ve PHI izolasyonu

| Kural | Uygulama |
|---|---|
| Secret değeri hiçbir zaman modele dönmez | `.env` deny; `repo_read` entropi maskelemesi; hata mesajı sanitizasyonu |
| Secret CLI argümanı olmaz | Alt süreçlere secret yalnızca `env=` ile geçer, `argv` ile değil |
| Secret diske yazılmaz | Geçici dosya yok; `CUREMENU_PG_PASSWORD` yalnızca bellekte |
| Secret **aranmaz** | `repo_search` sorgusunda ≥16 karakter yüksek-entropi dizgi görürse **reddeder** (`OPERATIONAL_SECURITY_ROTATION_PLAN.md` §2.6: "secret değeriyle `rg`/arama yapma") |
| Parmak izi / son karakter bile yazılmaz | Rotasyon logu araçları MCP'de yok |
| PHI modele dönmez | DB satır verisi yok; `phi_scan_*` yalnızca **konum + kural adı + önem** döner, eşleşen metni **döndürmez** |
| Test çıktısı sanitize edilir | pytest traceback'i PHI içerebilir → çıktı `redaction` desenlerinden geçirilir, sonra kırpılır |
| Log dosyaları okunmaz | `logs/`, `*.log`, `tmp/manual-uvicorn.*.log` deny |
| Telemetri sıfır-PHI kalır | MCP hiçbir telemetri yazmaz; kendi logunu yalnızca araç adı + süre + çıkış kodu olarak tutar |
| Yüklenecek skill'ler denetlenir | Desktop'a ZIP yüklemeden önce `skill_audit` çalıştırılır |

> **PHI tarayıcı çıktısı için kesin kural:** `hipaa-guardian` script'leri
> varsayılan olarak eşleşen metin parçasını gösterebilir. MCP sarmalayıcısı
> çıktıyı **filtreleyerek** yalnızca `dosya:satır + kural_id + önem` döndürmeli.
> Aksi hâlde PHI tarayıcısının kendisi PHI sızıntı kanalı olur.

---

## 7. Madde 9 — Kullanıcı onayı gerektiren işlemler

Claude Desktop her araç çağrısında onay sorabilir. Öneri: **üç kademe**.

### Kademe A — Oturum başında bir kez onay (salt-okunur, düşük risk)
`repo_tree`, `repo_read`, `repo_search`, `repo_outline`, `git_status`,
`git_diff`, `git_log`, `git_show`, `db_schema`, `db_counts`, `alembic_status`,
`alembic_history`, `audit_index`, `risk_lookup`, `doc_read`

### Kademe B — Her çağrıda onay (süreç başlatır / yan etkili)
`run_tests`, `run_safety_tests`, `run_telemetry_tests`, `run_coverage`,
`lint_check`, `phi_scan_*`, `secret_scan`, `package_safety`, `skill_audit`,
`db_integrity`, `health_probe`, `retention_dryrun`, `cost_report`,
`verify_backup`

### Kademe C — Açık ve gerekçeli onay (durum değiştirir)
| İşlem | Ek koşul |
|---|---|
| `run_e2e` | Gerçek sunucu + tarayıcı başlatır; port çakışması riski |
| `alembic_upgrade` | §6.4 Katman 3'ün 5 ön koşulu |
| `git_add` + `git_commit` | `main` dışı dal zorunlu; diff kullanıcıya gösterilmiş olmalı |
| Faz 3 dosya yazma | Hedef yol + tam diff önizlemesi |

**Onay istemi biçimi.** Her Kademe B/C aracı, çalıştırmadan önce şunu düz metin
olarak bildirmelidir: *çalıştırılacak tam komut*, *çalışma dizini*, *hedef
veritabanı (varsa)*, *tahmini süre*, *geri alınabilir mi*.

**Yanlış güvenlik hissi uyarısı:** Onay diyaloğu tek başına koruma değildir —
kullanıcı yorgunlukla onaylar. Asıl koruma §6'daki **teknik** kapılardır. Onay,
teknik kapıların üstüne konan ikinci katmandır, yerine geçen değil.

---

## 8. `secret_env_guard` hook'unun taşınması (kritik boşluk)

Claude Code'da yazma işlemleri `PreToolUse` hook'uyla korunuyor. **Desktop'ta
hook yok.** Bu koruma kaybolursa Faz 3'te yazma açıldığında `.env`'e secret
yazma engeli ortadan kalkar.

**Çözüm:** hook mantığı MCP sunucusunun **iç kütüphanesine** taşınır ve her
yazma/okuma aracında çağrılır. Mevcut kuralların korunması gereken kısmı:

- `.env` / `.env.*` mutlak blok (`.env.example` istisna)
- 17 adlı secret değişkeni (`GOOGLE_API_KEY`, `JWT_SECRET_KEY`,
  `CUREMENU_DATABASE_URL`, `RAILWAY_TOKEN`, … ) için ≥8 karakter + yüksek entropi
  kontrolü
- Genel `(api_key|secret|token|password|private_key) = <24+ char>` deseni
- Placeholder allow-list (`test`, `dummy`, `example`, `your-`, `changeme`,
  `local_dev`, `${`, `<`)

Bu, planın **en kolay atlanacak ve en pahalıya patlayacak** maddesidir.

---

## 9. Madde 10 — OmniRoute bağlantısı (ayrı entegrasyon)

### 9.1 Tespit

**OmniRoute bu depoda hiç geçmiyor.** Doğrulama:
- ripgrep, tüm depo, `omniroute|omni_route|omni-route`, case-insensitive → 0
- `grep -ril` (docs/, src/, scripts/, config/, .github/, .claude/, .agents/) → 0
- `git log --all -i --grep="omniroute"` → 0 commit

Ayrıca `docs/OPERATIONAL_SECURITY_ROTATION_PLAN.md` §1 açıkça şunu kaydediyor:
SMTP, harici DB parolası, Redis, Sentry, **OpenAI ve Anthropic** için kaynakta
aktif secret referansı **yok**. Tek harici LLM sağlayıcısı Google Gemini
(`src/llm.py`, tek senkron çağrı noktası).

### 9.2 Sonuç

OmniRoute **mevcut mimarinin parçası değildir** ve bu planın Faz 1–3'üne
girmemelidir. Onu `curemenu-local` içine gömmek üç somut zarar üretir:

1. **Yetki karışması** — CureMenu araçları salt-okunur ve yerel; OmniRoute
   büyük olasılıkla ağ çağrısı yapar. Aynı sunucuda birleşince "hiçbir araç
   giden istek yapmaz" invaryantı (§6.4 Katman 2) çöker.
2. **Secret yüzeyi** — OmniRoute muhtemelen bir API anahtarı ister. Bu anahtar
   CureMenu'nün secret envanterinde (`OPERATIONAL_SECURITY_ROTATION_PLAN.md` §1)
   yer almıyor; rotasyon prosedürü tanımsız.
3. **PHI sınırı** — model yönlendirme katmanı, prompt içeriğini üçüncü tarafa
   taşıyabilir. `docs/ARCHITECTURE.md` §6 "hiçbir PII log'a, LLM prompt'una veya
   harici veritabanına sızmaz" kuralı ve Gemini için bile DPA eksikliği
   (`security_privacy_audit.md` §3, A-14) göz önüne alındığında bu **ayrı bir
   gizlilik değerlendirmesi** gerektirir.

### 9.3 Önerilen ayrıştırma

| | `curemenu-local` | `omniroute-bridge` |
|---|---|---|
| Süreç | Ayrı | Ayrı |
| Desktop kaydı | Ayrı `mcpServers` girdisi | Ayrı girdi — tekil olarak kapatılabilir |
| Ağ | **Yok** | Var (izole) |
| Depo erişimi | Var (salt-okunur) | **Yok** |
| Secret | Yok | Kendi user-config'i (`.mcpb` → OS keychain) |
| PHI teması | Yok | **Değerlendirme gerekli** |
| Faz | 1–3 | **4 — ayrı onay** |

### 9.4 Faz 4 ön koşulları (karşılanmadan başlanmaz)

1. OmniRoute'un ne olduğu, hangi verinin ona gittiği yazılı olarak tanımlanmalı.
2. Prompt/yanıt içeriği OmniRoute'a gidiyorsa: PHI etki analizi + DPA durumu
   (A-14 ile aynı kapı).
3. Secret envanterine (`OPERATIONAL_SECURITY_ROTATION_PLAN.md` §1) rotasyon
   satırı eklenmeli.
4. `curemenu-local` ile **veri paylaşmaması** mimari olarak garanti edilmeli.
5. Yalnızca `APP_ENV=development` altında çalışmalı.

---

## 10. Madde 11 — Paket yapısı (`.mcpb` / yerel MCP)

### 10.1 Format notu — DXT artık `.mcpb`

Desktop Extensions formatı **`.dxt` → `.mcpb`** (MCP Bundle) olarak yeniden
adlandırıldı ve Kasım 2025'te Model Context Protocol projesine devredildi. Eski
`.dxt` paketleri çalışmaya devam ediyor, ancak yeni geliştirmede `.mcpb`
kullanılmalı. CLI: `@anthropic-ai/mcpb` (`mcpb init`, `mcpb pack`, `mcpb clean`).

Kaynaklar:
[MCP Bundle formatının benimsenmesi](https://blog.modelcontextprotocol.io/posts/2025-11-20-adopting-mcpb/) ·
[modelcontextprotocol/mcpb](https://github.com/modelcontextprotocol/mcpb) ·
[Anthropic — Desktop Extensions](https://www.anthropic.com/engineering/desktop-extensions) ·
[Yerel MCP sunucusuna bağlanma](https://modelcontextprotocol.io/docs/develop/connect-local-servers)

### 10.2 Runtime seçimi

| Seçenek | Artı | Eksi | Karar |
|---|---|---|---|
| **Python** | Depo zaten Python 3.12; `pytest`/`alembic`/`hipaa-guardian` script'leri doğrudan aynı yorumlayıcıda; `sqlite3` yerleşik | Desktop Python **paketlemez** — kullanıcı makinesinde Python gerekir | ✅ **Seçildi** — makine zaten Python 3.12.14 + `uv` içeriyor |
| Node/TS | Desktop gömülü Node runtime'a sahip, kurulum sürtünmesi sıfır | Her Python aracını alt-süreçle sarmalamak gerekir; ikinci dil | ❌ |

Bağımlılık: MCP Python SDK (`mcp`). **Not:** bu, uygulamanın
`requirements.txt`'ine **eklenmez** — `constraints.txt` disiplinini ve prod
imajını kirletmemek için sunucu **ayrı bir sanal ortamda** (`uv`) yaşar.

### 10.3 Önerilen dizin yapısı

```
tools/curemenu-mcp/                  # tools/skill-audit ile aynı desen
├── pyproject.toml                   # ayrı paket, ayrı venv
├── README.md
├── SECURITY.md                      # tehdit modeli + invaryantlar
├── manifest.json                    # .mcpb manifest (Faz 2)
├── icon.png
└── src/curemenu_mcp/
    ├── server.py                    # MCP giriş noktası
    ├── config.py                    # --repo-root, ortam kapıları (§6.4)
    ├── guards/
    │   ├── paths.py                 # allow/deny yol politikası (§6.1)
    │   ├── secrets.py               # secret_env_guard mantığı (§8)
    │   ├── redaction.py             # çıktı sanitizasyonu
    │   └── env_gate.py              # APP_ENV / instance / DB URL kapısı
    ├── tools/
    │   ├── repo.py       ├── tests.py      ├── quality.py
    │   ├── db.py         ├── migrations.py ├── git.py
    │   ├── security.py   ├── audit.py      └── ops.py
    └── runner.py                    # alt süreç: timeout, kırpma, env= ile secret
```

**Neden depo içinde?** Sunucunun politikası (`deny-list`, tablo adları, script
yolları) depoyla birlikte evrilir. `tools/skill-audit` aynı deseni izliyor.

### 10.4 Desktop'a kayıt — iki yol

**Yol A — Manuel yapılandırma (Faz 1, önerilen başlangıç):**
`claude_desktop_config.json` içine `mcpServers` altında bir stdio girdisi;
komut `uv run` veya venv'in `python.exe`'si, argüman `--repo-root <depo yolu>`.
Avantaj: paketleme gerekmez, hızlı iterasyon, tam şeffaflık.

**Yol B — `.mcpb` paketi (Faz 2):**
`mcpb init` → `manifest.json`, `mcpb pack` → `curemenu-local.mcpb`.
`Ayarlar → Extensions → Advanced → Extension Developer` ile side-load.
Avantaj: tek tıkla kurulum, `user_config` ile depo kökünü kullanıcıya sordurma,
secret'ları OS keychain'de tutma, kaldırma tek tık.
**Uyarı:** paket **dağıtılmaz** — CureMenu'ye özgü, PHI sınırlarına bağlı,
yalnızca ekip içi.

### 10.5 Ortak kayıt tablosu (nihai hedef durum)

| Sunucu | Kaynak | Faz | Ağ |
|---|---|---|---|
| `curemenu-local` | `tools/curemenu-mcp` | 1 | Yok |
| `slop-detector` | `slop-detector mcp` (mevcut CLI) | 2 | Yok |
| `playwright` | `npx -y @playwright/mcp@latest` | 3 (opsiyonel) | Var (tarayıcı) |
| `omniroute-bridge` | Tanımsız | 4 (ayrı onay) | Var |

---

## 11. Madde 12 — Kurulum ve test adımları

> Aşağıdakiler **uygulama fazının** adımlarıdır. Bu doküman onaylanmadan
> hiçbiri yürütülmez.

### Faz 0 — Ön koşullar (onay öncesi)
1. `.agents/skills/` ve `.claude/skills/` arasındaki **ad çakışması çözülmeli**;
   Desktop'a hangi kopyanın yükleneceği kararlaştırılmalı.
2. Çalışma ağacı temizlenmeli veya baseline commit alınmalı (şu an 7 değişik +
   çok sayıda izlenmeyen dosya).
3. Bu dokümanın §6 (izinler / DB sınırları) bölümü **satır satır** onaylanmalı.

### Faz 1 — Salt-okunur çekirdek
1. `tools/curemenu-mcp` iskeleti + `guards/` (önce kapılar, sonra araçlar).
2. Yalnızca §3.1 (repo okuma) + §3.8 (audit) + `git_status/diff/log` araçları.
3. Manuel kayıt (Yol A), Desktop yeniden başlatılır.
4. **Kabul testleri:**
   - `.env` okuma denemesi → **reddedildi**, secret içerik dönmedi
   - `railway_healmenu_readonly.db` okuma → **reddedildi**
   - `database_backups/` listeleme → **reddedildi**
   - `../` ile depo dışına çıkma → **reddedildi**
   - Symlink ile deny-list atlatma → **reddedildi**
   - `APP_ENV=production` ile başlatma → **sunucu başlamadı**
   - Yüksek-entropi dizgiyle `repo_search` → **reddedildi**
   - `src/config.py` okuma → başarılı, secret yok

### Faz 2 — Test, kalite, DB, güvenlik
5. §3.2, §3.3, §3.4, §3.5 (yalnızca `alembic_status`/`history`), §3.7 araçları.
6. `slop-detector` ikinci sunucu olarak kaydedilir.
7. Skill ZIP'leri **`skill_audit`'ten geçirildikten sonra** Desktop'a yüklenir.
8. Project custom instructions yazılır (§4.1'deki 8 kural).
9. **Kabul testleri:**
   - `db_schema` → tablo listesi geldi, **hiçbir satır verisi yok**
   - `db_counts` → yalnızca tam sayılar
   - `db_integrity` → ihlal **sayısı** geldi, ihlal eden satır gelmedi
   - `run_tests` → yeşil; çıktıda telefon/e-posta/TC deseni **yok**
   - Kasıtlı PHI içeren geçici bir test dosyası → `phi_scan_code` yakaladı,
     ama **eşleşen metni döndürmedi**
   - `health_probe` Railway URL'i ile → **reddedildi**
   - PG aracı `curemenu_prod` adıyla → **reddedildi**
   - PG aracı dış host ile → **bağlanmadan reddedildi**

### Faz 3 — Kapılı yazma + `.mcpb` paketleme
10. `git_add`/`git_commit` (yalnızca `main` dışı dal), sınırlı dosya yazma.
11. `alembic_upgrade` §6.4 Katman 3 kapısıyla.
12. `mcpb init` + `mcpb pack`; side-load ile doğrulama.
13. **Kabul testleri:** `main` üzerinde commit → reddedildi · yedeksiz
    `alembic_upgrade` → reddedildi · `docs/` dışına yazma → reddedildi.

### Faz 4 — OmniRoute (§9.4 ön koşulları karşılanırsa)

### Sürekli doğrulama
Her araç eklendiğinde: `pytest -q tests --ignore=tests/e2e` yeşil kalmalı
(sunucu uygulamaya dokunmuyor), `python scripts/check_package_safety.py
--source-root .` **SAFE** dönmeli, `tools/skill-audit` `tools/curemenu-mcp`
üzerinde temiz olmalı.

---

## 12. Madde 13 — Geri alma / kaldırma

**Katman katman, en hızlıdan en kalıcıya:**

| Seviye | İşlem | Etki |
|---|---|---|
| **L0 — Anlık** | Desktop'ta sunucunun araçlarını kapat (`Connectors → Manage`) | Sohbette araç görünmez; süreç çalışmaz |
| **L1 — Sunucu kaldır** | `claude_desktop_config.json` içindeki `mcpServers` girdisini sil → Desktop yeniden başlat | Sunucu tamamen kayıtsız. **`mcpServers` anahtarı yoksa tümüyle sil — dosya orijinal hâline (`coworkUserFilesPath` + `preferences`) döner** |
| **L1b — Extension kaldır** | `.mcpb` kurulduysa: `Ayarlar → Extensions → Kaldır` | Kopyalanan dosyalar + keychain girdileri temizlenir |
| **L2 — Skill geri al** | `Ayarlar → Skills` → yüklenen ZIP'leri sil | ⚠️ Skill'ler **bulutta**; silme tüm cihazları etkiler |
| **L2b — Proje talimatı** | Project custom instructions'ı boşalt veya projeyi sil | — |
| **L3 — Depo temizliği** | `tools/curemenu-mcp/` dizinini sil (git ile geri alınabilir) | `docs/audit/AUDIT_INDEX.md` §2.7 uyarınca **silme kararı kullanıcınındır** |
| **L4 — Yan etki temizliği** | `.tmp/pytest-mcp/` sil; MCP'nin başlattığı uvicorn/tarayıcı süreçlerini sonlandır | — |

**Geri alma öncesi kayda geçirilecekler:** `claude_desktop_config.json`'ın
değişiklikten **önceki** hâlinin yedeği (bugün: yalnızca `coworkUserFilesPath`
ve `preferences`); yüklenen skill'lerin adları; kurulan `.mcpb` sürümü.

**Geri alınamayan tek şey:** MCP araçlarının **sohbet bağlamına taşıdığı
veri**. Bir dosya veya çıktı bir kez model bağlamına girdiyse, sunucuyu
kaldırmak onu geri getirmez. `.env` ve `*.db` deny-list'i bu yüzden
"iyi-olsa-güzel" değil, **tek yönlü kapı**dır.

---

## 13. Açık Sorular (karar gerektirir)

| # | Soru | Neden önemli |
|---|---|---|
| S-01 | `.agents/skills/` mi `.claude/skills/` mi kanonik? | Ad çakışması var; Desktop'a hangi kopya yüklenecek belirsiz |
| S-02 | Skill'lerin buluta yüklenmesi kabul edilebilir mi? | Skill'ler tüm cihazlarda görünür; CureMenu'ye özgü klinik kurallar dışa çıkar |
| S-03 | `railway_healmenu_readonly.db` gerçekten prod verisi mi? | A-27 hâlâ açık. Prod PHI ise diskte durması ayrı bir bulgu |
| S-04 | OmniRoute nedir, hangi veri ona gider? | §9.4'ün ön koşulu |
| S-05 | `curemenu_mcp_ro` PG rolü oluşturulacak mı? | §6.3.4 |
| S-06 | Faz 3 (yazma) hiç açılacak mı, yoksa yazma Claude Code'da mı kalacak? | Kapsamı ciddi biçimde daraltır — salt-okunur Desktop + yazan terminal geçerli bir hedef |
| S-07 | `clinical_decisions` saklama süresi 365 gün mü 3–5 yıl mı? | `DATA_LIFECYCLE.md` ile `database_audit.md` §3 **çelişiyor**; MCP'nin retention aracı hangisini gösterecek |
| S-08 | Sunucu Faz 1'de git'e commit'lenecek mi? | Politika (deny-list) depoyla evrilmeli, ama gözden geçirilmeden commit edilmemeli |

---

## 14. Açık Riskler

| ID | Risk | Önem | Azaltım |
|---|---|---|---|
| MCP-01 | Hook kaybı — `secret_env_guard` Desktop'ta çalışmaz | **P1** | §8: mantık sunucu içine gömülür |
| MCP-02 | PHI tarayıcı çıktısının kendisi PHI sızdırır | **P1** | §6.5: yalnızca konum + kural + önem döner |
| MCP-03 | pytest traceback'i PHI içerir | **P2** | Çıktı `redaction` deseninden geçirilir |
| MCP-04 | Bulut skill'ine makineye özgü/hassas içerik girer | **P2** | §2.3 kuralı; yükleme öncesi `skill_audit` |
| MCP-05 | Onay yorgunluğu — kullanıcı okumadan onaylar | **P2** | Teknik kapılar (§6) asıl koruma; onay ikincil |
| MCP-06 | WAL kilidi — çalışan uvicorn ile DB çakışması | **P3** | `busy_timeout`, kilitte hata dön |
| MCP-07 | Migration yarışı (RB6) — MCP'den elle upgrade | **P2** | Çalışan yerel sunucu tespiti + uyarı |
| MCP-08 | Bağlam kirlenmesi — büyük çıktılar pencereyi doldurur | **P3** | Sonuç kırpma sınırları (§3) |
| MCP-09 | Üçüncü taraf MCP (playwright, slop-detector) güven yüzeyi | **P2** | Ayrı süreç, tekil kapatılabilir, Faz 2/3'e ertelendi |

---

## 15. Karar Özeti

| Madde | Karar |
|---|---|
| 1. Desktop'un doğrudan desteği | Dosya yükleme, Projects, Skills (bulut ZIP), Artifacts, yerel MCP, `.mcpb`. **Subagent / hook / yerel skill klasörü yok** |
| 2. MCP olacak işler | Repo okuma, arama, test, lint/tip/SAST, DB şema+sayaç, alembic durum, git salt-okunur, PHI/secret tarama, audit gezinme, dry-run ops |
| 3. Proje talimatı olacak skill'ler | `clinical-safety-review`, `healthcare-audit-logger`, `api-design`, `testing-integration`, `testing-llm` + 5 reviewer persona'sı |
| 4. Araç olacak skill'ler | `hipaa-guardian` (5 araç), `slop-detector` (kendi MCP'si), `skill-audit`, `playwright` (ops.) |
| 5. Dosya izinleri | Kök-kilitli allow-list; `.env`/`*.db`/yedek/log/chroma **mutlak deny**; Faz 1–2 **yazma yok** |
| 6. DB sınırları | SQLite `mode=ro`, yalnızca `PRAGMA`+`COUNT`; PG yalnızca loopback:5433 + iki ad; **serbest SQL yok** |
| 7. Prod/staging | Sunucu prod/staging/beta'da **başlamaz**; giden ağ isteği yok; yazma dört kapıya tabi |
| 8. Secret/PHI | Secret dönmez/yazılmaz/aranmaz; PHI için satır verisi yok, tarayıcı çıktısı filtrelenir |
| 9. Onay | 3 kademe; Kademe C'de komut + hedef + geri alınabilirlik gösterilir |
| 10. OmniRoute | Depoda **yok**. Ayrı sunucu, ayrı süreç, **Faz 4**, 5 ön koşul |
| 11. Paketleme | Python + `tools/curemenu-mcp`; Faz 1 manuel config, Faz 2 `.mcpb` (DXT değil) |
| 12. Kurulum/test | 5 faz, her fazda **negatif** kabul testleri (reddedilmesi gerekenler) |
| 13. Geri alma | L0–L4 katmanlı; bağlama giren veri geri alınamaz |

---

## 16. Sonraki Adım

Bu doküman **onay bekliyor**. Onaylanırsa sıradaki iş **§13'teki açık soruların
yanıtlanması** (özellikle S-01, S-02, S-06), ardından **Faz 1 iskeleti** —
önce `guards/`, sonra araçlar.

**Onay alınmadan hiçbir kod, manifest veya Desktop yapılandırması
oluşturulmayacaktır.**
