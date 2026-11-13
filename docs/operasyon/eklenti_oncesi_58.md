# Eklenti öncesi durum fotoğrafı (Görev 58, Adım B-1)

Tarih: 2026-11-13 · Dal: `gorev58-eklentiler` · Taban: `main` `d07367d`

Yalnız okuma yapıldı. `~/.claude-mem/` içeriği (DB, günlük, `.env`) açılmadı ve sorgulanmadı; yalnız dosya adları ve toplam boyut alındı.

## 1. `claude plugin list` (ham çıktı)

```
Installed plugins:
  claude-code-setup@claude-plugins-official  1.0.0   user   enabled
  claude-mem@thedotmack                      15.18.3 user   DISABLED
  headroom@headroom-marketplace              0.36.5  user   DISABLED
  pr-review-toolkit@claude-plugins-official  1.0.1   local  enabled

Skills-directory plugins (.claude/skills/*):
  humanizer@skills-dir      2.11.2  user  ~\.claude\skills\humanizer      loaded
  task-observer@skills-dir  1.0.0   user  ~\.claude\skills\task-observer  loaded
```

Not: `installed_plugins.json` 15.18.1 diyordu, `claude plugin list` 15.18.3 gösteriyor (marketplace `autoUpdate: true` ile güncellenmiş; eklenti devre dışı olduğu hâlde).

## 2. `~/.claude/settings.json` (yalnız anahtarlar)

- `enabledPlugins`: `claude-mem@thedotmack` = false · `claude-code-setup@claude-plugins-official` = true · `headroom@headroom-marketplace` = false
- `extraKnownMarketplaces`: `claude-plugins-official`, `headroom-marketplace` (thedotmack burada YOK)
- Üst düzey `hooks` anahtarı: YOK (claude-mem hook'ları plugin içinden gelir, bu dosyaya yazılı değildi)

`~/.claude/plugins/known_marketplaces.json` anahtarları: `claude-plugins-official`, `thedotmack` (`autoUpdate: true`), `headroom-marketplace`.

## 3. `~/.claude/plugins` altında claude-mem'e ait yollar

```
cache\thedotmack\claude-mem\                  (sürüm klasörleri)
data\claude-mem-thedotmack\
data\claude-mem-inline\
marketplaces\thedotmack\                      (alt klasörler: claude-mem-cursor, claude-mem-grok-bot, docker\claude-mem, hermes\claude-mem)
marketplaces\thedotmack-claude-mem\           (yinelenen klon; known_marketplaces.json'da kaydı yok)
```

## 4. `~/.claude-mem` (yalnız adlar ve boyut)

Toplam: 91,1 MB, 39 dosya.

Üst düzey: `.cleanup-v12.4.3-applied`, `.cwd-remap-applied-v1`, `.env`, `backfill.json`, `chroma-sync-state.json`, `claude-mem.db`, `claude-mem.db-shm`, `claude-mem.db-wal`, `settings.json`, `supervisor.json`, `telemetry.json`, `worker.pid`; klasörler: `backups/` (1 dosya, `claude-mem-pre-12.4.3-2026-08-27T15-29-45-117Z.db`), `chroma/` (6 dosya, `chroma.sqlite3` + vektör `.bin` dosyaları + kilit), `corpora/`, `logs/` (20 günlük dosyası, `claude-mem-2026-08-27.log` … `claude-mem-2026-09-25.log`), `observer-sessions/`, `state/`.

Son DB yazımı: 25 Eyl 2026.

## 5. Worker süreci ve port

- `Get-Process` (bun / claude-mem / chroma): sonuç boş.
- `Win32_Process` komut satırında `claude-mem`: sonuç boş.
- `supervisor.json` PID'leri (worker 8812, chroma-mcp 31140, başlangıç 25 Eyl 2026): `tasklist` "No tasks are running" (ikisi de ölü; dosya bayat).
- 37700–37800 aralığında dinleyen TCP portu: yok.
- `claude-mem` komutu PATH'te yok.
- `worker.pid` dosyası duruyor (bayat).

Sonuç: worker çalışmıyor, port dinlenmiyor.

## 6. sha256 — `.claude/` ve `.githooks/` (worktrees, skills, `__pycache__` hariç)

```
48e0524d56d62f44c07ca3347c63399678fb78de569220a6fb066878ee23bb4f  .claude/agents/safety-regression-reviewer.md
77c31311889d9c11d04664e6cd0fe52cc089a337cc021b820d7aa77176bb868e  .claude/hooks/architecture_gate.py
5f4d856f4ea5b6f6b4c57ca36121717bf76d017d609a15bc3879808805203a57  .claude/hooks/secret_env_guard.py
299873a724279af4fba6433ef7e2fd30cbbac09b9a40cfd391c8a19068773e06  .claude/kapi_izi.jsonl   (commit'lerle değişir)
7c7d2d27f8aa63cddcf0455a532a19837d6fab793beea89b8354f90b15663409  .claude/settings.json
ca7caff23c567c0746cbf3e9c55ad12905f89259b831e16a4176b78d981fdebe  .claude/settings.local.json
82379a125027fbb59b254c38a9a27b049bc740afbadf08686cd0a591c8a96ceb  .githooks/post-commit
12a4b14ea465f49e8e763dfd4989f1ff0918b589c5cadab5b832f64f4d2fd0a0  .githooks/pre-commit
a82f41f349e1837dc02a9b35dbfd8557168ad831f52101b9fa47bf23d0c2587f  .githooks/pre-push
```

`.claude/skills/`: 23 girdi (find-skills dahil; `find-skills/SKILL.md` git blob `a41bdd07…`).

Kullanıcı dizini (karşılaştırma için):

```
774370c97f9a2c4db70a8504e3b706521a1d1f99e19153becb904be748a29f84  ~/.claude/settings.json
5d68f79ad0e6e5f4928510b6e58c2e33d6eab50da3b9e7f6079118c7790b2132  ~/.claude/plugins/installed_plugins.json
571f5999c8139e1582b9569f8979d98538e29a46a88662f60a61e9cb095036cc  ~/.claude/plugins/known_marketplaces.json
38d110b42bf5a5285db6e00e09adda0fcce1eaad4431d3e4586e97f4e0039213  ~/.claude/skills/task-observer/SKILL.md
```

## 7. Depoda claude-mem izi

- `git grep -i claude-mem` (docs hariç): sonuç boş.
- Klasör `CLAUDE.md` dosyalarında `claude-mem-context` bloğu: yok.
- Ortam değişkenleri `CLAUDE_MEM*`, `DISABLE_TELEMETRY`, `DO_NOT_TRACK`: tanımlı değil.
