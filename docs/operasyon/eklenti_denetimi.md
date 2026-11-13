# Eklenti denetimi (Görev 47, Adım 2)

Tarih: 2026-11-10 · Dal: `gorev47-eklentiler`

## 1. pr-review-toolkit@claude-plugins-official 1.0.1

**Kurulum:** scope `local`, kaynak commit `dceb15d50832e6adf380bedc26dde03d251324b9`, yazar Anthropic.

**Önce/sonra yöntemi (düzeltme):** Adım 1 fotoğrafı eklenti kurulduktan SONRA alındı. Bu yüzden "önce" = git'teki `8ac2476` hâli (`git diff --stat 8ac2476 -- .claude .githooks` boş), "sonra" = çalışma dizini. Sonuç:

- `.claude/` ve `.githooks/` içinde **izlenen dosyaların hiçbiri değişmedi** (git diff boş).
- Adım 1 fotoğrafıyla karşılaştırma: `.claude/settings.local.json` dışındaki 9 tek-tek dosyanın sha256'sı aynı (sha256sum -c).
- `.claude/settings.local.json` (gitignore'lu, git'te "önce" hâli yok): sha256 `2938d238…` → `ca7caff2…`. Dosyayı okudum: içinde `"enabledPlugins": {"pr-review-toolkit@claude-plugins-official": true}` var; kalanı izin listesi. Hash farkının bu kayıttan kaynaklandığını öngörüyorum ama "önce" içeriği elde olmadığı için kanıtlayamam.
- Projeye eklenen dosya yok; eklenti projeye değil kullanıcı dizinine kuruldu.

**Kurulum dizini:** `C:\Users\samet\.claude\plugins\cache\claude-plugins-official\pr-review-toolkit\1.0.1\` (11 dosya, ~55 KB)

```
.claude-plugin/plugin.json   59239b50…  (hooks alanı yok)
.in_use/21760                (süreç kilidi, PID)
agents/code-reviewer.md      019395c3…
agents/code-simplifier.md    976ddb22…
agents/comment-analyzer.md   4a9c1f2e…
agents/pr-test-analyzer.md   fcb1cde9…
agents/silent-failure-hunter.md fa9b0dae…
agents/type-design-analyzer.md  c1cf6784…
commands/review-pr.md        5e70c172…
LICENSE, README.md
```

**Hook:** YOK. `hooks/` dizini yok, `plugin.json`'da hook alanı yok. **SessionStart hook'u yok**, hiçbir şey enjekte etmiyor.

**Command:** `review-pr` (`allowed-tools: Bash, Glob, Grep, Read, Task`). Agent'ları Task ile çağıran bir koordinatör.

**Agent'lar (6):** code-reviewer (model: opus), code-simplifier, comment-analyzer, pr-test-analyzer, silent-failure-hunter, type-design-analyzer (diğerleri `inherit`). Hiçbirinde `tools:` kısıtı yok → **tüm araçlar** (Write/Edit/Bash dahil).

**Kontroller:**
| Soru | Sonuç |
|---|---|
| `architecture_gate.py` / `secret_env_guard.py` ile çakışma | Yok: eklenti hook tanımlamıyor. Gate'in `PreToolUse` kaydı `settings.json`'da aynen duruyor (hash aynı). |
| Korumalı yollara yazma | Dolaylı risk var: agent'ların araç kısıtı yok. Yazarsa Write/Edit olarak yazar ve gate hook'u (Write/Edit için) devreye girer; Bash ile yazarsa gate görmez, `pre-commit`/`pre-push` yakalar (Görev 43). `code-simplifier` kodu değiştirmek üzere tasarlı, `src/quality`/`src/rules` üzerinde çağrılmamalı. Dosyalarda `src/quality`, `clinical`, `architecture_gate` geçen bir ifade yok. |
| Kendiliğinden dosya yazan hook / ağ / git | Hook yok. Agent ve command metinlerinde curl/wget/http/git commit/push geçmiyor (grep). `review-pr` yalnız Bash+okuma araçlarına izin veriyor. |
| SessionStart | Yok. |
| Orkestrasyon kuralı | CLAUDE.md "Alt ajan YOK; tek istisna tek inceleme alt ajanı, görev başına ≤2 tur". `/review-pr` birden çok alt ajan başlatır → bu kurala **aykırı kullanım olur**. Yalnız elle ve kurala uygun çağrılmalı. |

**Bağlam maliyeti (ölçülen/tahmin):**
- Tur başına: 6 agent + 1 skill/command açıklaması tüm oturumda listede durur. Açıklama metinleri toplam 6332 karakter ≈ **~1.7k token** (karakter/3.7 tahmini; agent adı/biçim ek yükü ile ekrandaki ~2.1k ile tutarlı). Not: `code-simplifier` tek başına 2335 karakter (örnek bloklar).
- Çağrıldığında: agent gövdeleri toplam ≈ 24.8k karakter (~6.7k token) + `review-pr` gövdesi 4.8k karakter (~1.3k). Ekrandaki ~9.8k çağrı rakamı bununla aynı mertebede. Kesin ölçüm değil, dosya boyutundan tahmin.
- Alt ajan olarak çalıştığında bu gövde ana bağlamı değil alt ajanın bağlamını doldurur; ana bağlama yalnız rapor döner.

**Testler (hepsi yeşil):**
- `python -m pytest -q -m safety_gate_hizli tests/safety_gate` → `13 passed, 63 deselected, 1 warning in 28.43s` (`.tmp/reports/g47_hizli.txt`)
- `python -m pytest -q tests/test_architecture_gate_data.py tests/test_kapi_commit_denetimi_43.py tests/test_sir_hook_yamasi.py` → `41 passed, 45 skipped in 28.95s` (`.tmp/reports/g47_kapi.txt`). 45 atlama: `test_architecture_gate_data.py` kapı dosyası mevcut olduğu için kendini atlıyor ("kapıyı --close ile kapatıp yeniden koş"). Bu eklentiyle ilgili değil (kapı dosyası hash'i değişmedi) ama bu testler bu koşuda tam çalışmadı; kapıyı kapatıp yeniden koşmak Samet'e kalmış.

**Öneri: TUT (koşullu).** Hook/SessionStart/ağ yok, gate'lerle çakışma yok, testler yeşil. Koşullar: (1) `/review-pr` ve `code-simplifier` CLAUDE.md orkestrasyon kuralına uygun, elle ve klinik yollarda kullanılmadan çağrılır; (2) ~1.7k token/tur sabit maliyet kabul edilir. Tool kısıtı eksikliği yüzünden ek risk istenmiyorsa KALDIR da makul bir seçenek.

---

# Görev 58 — claude-mem, superpowers, impeccable, task-observer, find-skills

Tarih: 2026-11-13 · Dal: `gorev58-eklentiler` · Taban: `main` `d07367d` · Önce-fotoğraf: `docs/operasyon/eklenti_oncesi_58.md`

Karar özeti (Samet onaylı): claude-mem **KALDIRILDI** · superpowers **KURULMADI** · impeccable **KURULMADI** (Faz 2'de yeniden değerlendirilecek) · task-observer **KALDIRILDI** · find-skills **TUT** (yaptırımlı).

Kaynak notu: web okumaları yalnız Adım A'da (resmi README/belge sayfaları, `web-fetch` aracı); sayfaların bir kısmı okunamadı, aşağıda "doğrulanmadı" olarak işaretli. Token rakamları tahmindir, ölçülmedi.

## 1. claude-mem (thedotmack/claude-mem) — KALDIRILDI

**Kaynak:** Alex Newman; repo LICENSE dosyası Apache-2.0 (bazı üçüncü taraf sayfalar AGPL diyor, repo dosyası Apache). Kurulu sürüm 15.18.1 → `claude plugin list` 15.18.3 (marketplace `autoUpdate: true`, eklenti devre dışı olduğu hâlde güncellenmişti).

**Gerekçe:** hook'ları PostToolUse `*` ve UserPromptSubmit ile her aracın girdi/çıktısını ve ham prompt'u yerel düz SQLite'a yazar (belge: `tool_uses` 64 KB'a kadar ham `tool_response`, Read çıktısı dahil). Yol/glob ile hariç tutma bulunamadı (`healmenu.db`, `data/klinik_onay/`, `.env*`, `backups/`, `.tmp/` hariç tutulamıyor). `secret_env_guard.py` yalnız Write/Edit'i görür, `.env` okumasını engellemez. Otomatik gizli bilgi maskeleme varsayılan kapalı. Sağlık verisi/KVKK ve sıfır-PHI ilkesiyle bağdaşmaz.

**Kanıt (kaldırma sonrası doğrulama, 2026-11-13):**
- `claude plugin list`: claude-mem yok. `claude plugin marketplace list` ve `known_marketplaces.json`: thedotmack yok. `installed_plugins.json`: yok.
- `~/.claude/settings.json`: `enabledPlugins`'te claude-mem anahtarı yok, üst düzey `hooks` anahtarı yok, `claude-mem` geçen satır 0.
- `~/.claude-mem`: yok (`Test-Path` False). Bun/Chroma/claude-mem süreci 0, 37700–37800 aralığında dinleyen port 0.
- `~/.claude/plugins/{cache,data,marketplaces}` altında `cache\thedotmack`, `data\claude-mem-inline`, `marketplaces\thedotmack-claude-mem` silindi (Samet çalıştırdı); adı claude-mem/thedotmack olan dizin kalmadı.
- Depoda iz yok: `git grep -i claude-mem` (docs hariç) boş; `claude-mem-context` bloğu içeren `CLAUDE.md` yok.
- Proje `.claude/settings.local.json` içindeki 3 ölü `allow` kuralı (claude-mem yoluna bakan) kaldırıldı: 28 → 25 kural, 25'inin sırası ve içeriği değişmedi, claude-mem geçen kural 0.
- Bilinçli bırakılan kalıntılar (silinmedi): `~/.claude.json` içinde 2 claude-mem geçişi (Claude Code'un kendi durum kaydı, `mcpServers` girdisi değil); `~/.claude/settings.json.bak-20260925` ve `...bak-omniroute-20260925` yedeklerinde 1'er geçiş.

### Veri sorumlusu notu (claude-mem)

- **Ne tutuyordu:** eklenti 27 Ağu 2026'da kuruldu; son DB yazımı 25 Eyl 2026. `~/.claude-mem` 91,1 MB, 39 dosya: `claude-mem.db` (+ `-shm`/`-wal`), 1 yedek DB (`backups/`), Chroma vektör dizini (`chroma/`), `observer-sessions/`, `corpora/`, `state/`, 20 günlük `.log` dosyası (27 Ağu–25 Eyl), `settings.json`, `telemetry.json`, `.env`. Yerel ayar: sağlayıcı `claude`, kimlik doğrulama `subscription`, model `claude-haiku-4-5` (yani sıkıştırma için içerik Anthropic'e gider); Cloud Sync anahtarı yerel ayarda görülmedi (doğrulanmadı: bu özelliğin varsayılanını belgeden teyit etmedim). Telemetri tercihi hiç verilmemişti (`decidedAt` boş).
- **İçerik okundu mu:** Hayır. Dosya içerikleri (DB, günlükler, `.env`) açılmadı. İstisna, karar öncesi Adım A'da yapılan tek salt-okunur sayım sorgusu: yalnız satır sayıları döndü (`user_prompts` 278, `sdk_sessions` 32, `observations` 0); hiçbir metin okunmadı. Karardan sonra DB'ye hiç dokunulmadı.
- **Bu projeden kayıt var mıydı:** bilinmiyor (okunmadı). Eklenti bu dönemde etkindi ve kapsamı kullanıcı düzeyiydi; bu yüzden bu projenin oturum içeriğinin (prompt, araç çıktıları, okunan dosyalar) kaydedilmiş olabileceği varsayılmalıdır.
- **Ne zaman silindi:** 2026-11-13, Samet'in kendi terminalinde (kaldırma + marketplace kaydı + `~/.claude-mem` silme). Yedek alınmadı.
- **Dışarıya gitmiş olabilecek veri:** sıkıştırma sağlayıcısı Anthropic'ti (abonelik oturumu). Bu veri sağlayıcıda silinmez; silme kontrolümüz dışındadır.
- **Not:** bu not eğitim verisi istisnasıyla (`egitim_kaydi_yaz`) ilgisizdir; claude-mem rıza kapılı bir yazım yolu değildi.

## 2. superpowers (obra/superpowers v7.0.2) — KURULMADI

Yazar Jesse Vincent, MIT. Tek hook SessionStart (`using-superpowers`, ~850–950 token, `startup|clear|compact`), ağ yok. Reddedildi: tek tek skill etkinleştirme imkânı bulunamadı; 15 skill'in en az 4'ü bu repoda CLAUDE.md ile açıkça çakışır (`subagent-driven-development` ve `dispatching-parallel-agents` → "Alt ajan YOK"; `using-git-worktrees` → paralel worktree yok, dal adı `gorevNN-ad`, tek tek `git add`; `brainstorming` → tasarım dokümanını commit eder, ADIM A→DUR akışını atlar; `finishing-a-development-branch` → merge/push). Skill kopyalama da yapılmadı. Doğrulanmadı: `run-hook.cmd`, `writing-plans`, `executing-plans`, `requesting-code-review`, `systematic-debugging`, TDD, `verification-before-completion` içerikleri okunmadı.

## 3. impeccable (pbakaus/impeccable v4.9.0) — KURULMADI

Yazar Paul Bakaus, Apache-2.0. Hook'lar SessionStart (belgesiz), PostToolUse `Edit|Write`, Stop; `npx impeccable install` hook'u proje `.claude/settings.local.json`'ına yazar (kesin JSON doğrulanmadı), engine ikilisini `~/.impeccable/bin/` altına indirir (host doğrulanmadı), katalog çeker/telemetri yollar, canlı modda ajan CLI'yi izin atlama bayraklarıyla çalıştırabilir; `PRODUCT.md`, `DESIGN.md`, `.impeccable/` yazar. `frontend/` dondurulmuş olduğundan şimdi değeri düşük; Faz 2'de yeniden değerlendirilecek (kurulacaksa yalnız `--no-hooks`, `IMPECCABLE_LIVE_COPY_AGENT=off`, `DO_NOT_TRACK=1`).

## 4. task-observer — KALDIRILDI

**Kaynak:** `SKILL.md`/`LICENSE.txt`: yazar Eoghan Henn (rebelytics), CC BY 4.0, kanonik repo `rebelytics/one-skill-to-rule-them-all`. `plugin.json` ise farklı beyan eder (yazar Neil Roberts, MIT, `iamneilroberts/claude-skills`): yeniden paketleme manifesti, tutarsız. Web'de doğrulanmadı.

**İçerik denetimi (7 dosya, tamamı okundu):** betik yok (`.py/.js/.sh/.ps1` yok), hook kurulumu yok, skill'in çalışması için ağ çağrısı yok. CLAUDE.md'ye yazmaz, yalnız oturumda bir kez "aktivasyon bloğu ekle" önerir. Yazdığı yer: `[workspace]/skill-observations/log.md`, `last-review-date.txt`, `archive/`, `cross-cutting-principles.md`, `skill-updates/<tarih>/`; workspace Claude Code'da `~/.claude/projects/<id>/` (cwd/worktree değil). Hiç yazmamıştı: depoda ve `~/.claude/projects/*` altında bu klasörler yoktu.

**Gerekçe (KALDIR):** (1) açıklaması "her görev oturumunda ilk önce çağır" der, `SKILL.md` 24,9 KB (~6–7k token tahmini) ve `mentor-architect` sırasıyla yarışır; (2) her 3. TodoWrite tamamlanışında "sessiz log yazma" zorunluluğu; `Session context` alanı sağlık projesinde görev ayrıntısı taşıyabilir ve denetimi yok; (3) kaynak/lisans beyanı tutarsız; (4) bu projede skill'ler elle ve kurucu onayıyla yönetiliyor.

**Kanıt:** `~/.claude/skills/task-observer` silindi (Samet çalıştırdı), `Test-Path` False; `claude plugin list` skills-dir listesinde yalnız `humanizer` kaldı. `settings.json`, `settings.local.json`, `installed_plugins.json`, `known_marketplaces.json` içinde `task-observer` geçen satır 0 (silmeden önce de 0). Bilinçli bırakılan: `~/.claude.json` içinde 1 geçiş (Claude Code'un kendi durum kaydı).

## 5. find-skills (vercel-labs/skills, MIT) — TUT, yaptırımlı

Proje düzeyi: `.claude/skills/find-skills` → `.agents/skills/find-skills/SKILL.md` (5.472 B, git blob `a41bdd07…`). Hook yok, ayar yazmaz, SKILL.md'nin kendisi ağ çağrısı yapmaz. `npx` çağıran satırlar: 27 `npx skills find`, 28/90/100 `npx skills add` (satır 100: `-g -y` yani **global kurar ve onay sormaz**), 29 `npx skills update`, 56–63 `find` örnekleri, 131/139 `npx skills init`. CLI anonim kullanım telemetrisi yollar (belge: `DISABLE_TELEMETRY=1` veya `DO_NOT_TRACK=1` ile kapanır).

**KURAL: `npx skills` komutları yalnız Samet onayıyla çalıştırılır; `DISABLE_TELEMETRY=1` ile; `-g -y` kullanılmaz.**

**Yaptırım:** `.claude/settings.json` → `permissions.ask = ["Bash(npx skills *)", "PowerShell(npx skills *)"]`. PowerShell satırı gerekli çünkü `Bash(...)` kuralı `PowerShell` aracını kapsamaz. Doğrulama: izin belgesine göre değerlendirme sırası deny → ask → allow, ilk eşleşen kazanır (daha spesifik bir allow ask'ı ezemez); boşluklu joker güncel yazım, `:*` eşdeğer. Belge sayfası tam okunmadı, arama sonuç özetlerinden doğrulandı. Mevcut kurallar ezmiyor: `.claude/settings.json` 0 allow/0 ask/0 deny, `settings.local.json` 25 allow (hiçbiri `npx` veya genel `Bash(*)` değil) / 0 ask / 0 deny, `~/.claude/settings.json` 0/0/0. Kurumsal (managed) ayar dosyasına bakılmadı. Kuralın çalıştığı (istem çıktığı) canlı olarak denenmedi; yalnız söz dizimi ve çakışma yokluğu doğrulandı.

## 6. Dosya değişiklikleri

- `.claude/settings.json`: +6 satır (`permissions.ask`). Hash'i değişti (öncesi `7c7d2d27…`).
- `.claude/settings.local.json`: 3 satır çıktı. Repo `.gitignore`'u artık bunu da yok sayar (aşağı bak); **commit'e girmez**.
- `.gitignore`: `.claude/settings.local.json` eklendi (75. satır); `git check-ignore -v` → `.gitignore:75:.claude/settings.local.json`. Önceden yalnız kullanıcı düzeyi global ignore (`~/.config/git/ignore`) yok sayıyordu; başka makinede/klonda ignore edilmiyordu.
- Diğer `.claude/` ve `.githooks/` dosyaları (hook'lar, agent, git hook'ları): değişmedi.

## 7. Testler

- `python -m pytest -q tests/test_architecture_gate_data.py tests/test_kapi_commit_denetimi_43.py tests/test_kapi_koruma_56.py` (kapı AÇIK iken) → `73 passed, 45 skipped in 159.06s (0:02:39)` (`.tmp/reports/g58_kapi.txt`). 45 atlama `test_architecture_gate_data.py` kapı dosyası açık olduğu için (satır 65/73/78/84): o testler koşmadı sayıldı.
- Kapı `--close` ile kapatılıp `python -m pytest -q tests/test_architecture_gate_data.py` → `45 passed in 22.66s` (`.tmp/reports/g58_kapi_veri.txt`). Atlama yok.
- `python -m pytest -q -m safety_gate_hizli tests/safety_gate` → `17 passed, 88 deselected, 1 warning in 64.68s (0:01:04)` (`.tmp/reports/g58_hizli.txt`).
- Tam paket koşulmadı (kod değişmedi, yalnız ayar/doküman); `src/` ve testler değişmedi.

## 8. Açık noktalar

- `ask` kuralının canlı davranışı denenmedi (söz dizimi + çakışma yokluğu doğrulandı).
- `~/.claude.json` ve iki `settings.json.bak-*` içindeki eski claude-mem/task-observer geçişleri bırakıldı.
- claude-mem'in bu projeden ne kaydettiği bilinmiyor (okunmadı, silindi).
