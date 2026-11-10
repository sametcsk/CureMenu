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
