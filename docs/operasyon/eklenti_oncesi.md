# Eklenti öncesi durum fotoğrafı (Görev 47)

Tarih: 2026-11-10 · Dal: `gorev47-eklentiler` · Başlangıç: `main` @ `8ac2476`

Not: `.claude/commands/` dizini yok. `.claude/skills/` (2675 dosyanın çoğu) ve `.claude/worktrees/` dizin başına toplu özetle verildi (dosya sayısı + sıralı dosya sha256'larının birleşik sha256'sı). Yeniden üretmek için aynı komut: `find <dizin> -type f | sort | xargs sha256sum | sha256sum`.

## A. Tek tek (ayar, hook, agent, .githooks)

```
48e0524d56d62f44c07ca3347c63399678fb78de569220a6fb066878ee23bb4f  .claude/agents/safety-regression-reviewer.md
79757fa689a33ec8e20250865d5507f08c30fa65761dd8a8b0bfcfff8a9e891b  .claude/architecture_gate.json
a01ae108bdb0a50117b170733f0701731953de92c36ac703a3b9b7b5d0368909  .claude/hooks/architecture_gate.py
5f4d856f4ea5b6f6b4c57ca36121717bf76d017d609a15bc3879808805203a57  .claude/hooks/secret_env_guard.py
8ea2de9c85cfe22169ec41b9cd04e634bb092b0de6592cfc53739f07972de414  .claude/kapi_izi.jsonl
7c7d2d27f8aa63cddcf0455a532a19837d6fab793beea89b8354f90b15663409  .claude/settings.json
2938d238847bcb674440d39d804c1ce85235a6bb8353eee0942fe90c378c2ad4  .claude/settings.local.json
82379a125027fbb59b254c38a9a27b049bc740afbadf08686cd0a591c8a96ceb  .githooks/post-commit
12a4b14ea465f49e8e763dfd4989f1ff0918b589c5cadab5b832f64f4d2fd0a0  .githooks/pre-commit
a82f41f349e1837dc02a9b35dbfd8557168ad831f52101b9fa47bf23d0c2587f  .githooks/pre-push
```

## B. Dizin başına toplu özet

```
.claude/skills/agent-reach/  9  4779f0f287b3b92b1efc71b072d41e778ce856587fab31c327cdd55c75b9b4a5
.claude/skills/api-design/  33  2de961f819353e5022882fff8cbe6543a65568db10f42ad66bc6bb9d3ffc1639
.claude/skills/banner-design/  2  8a276a6d0bfb337900130db1e6613e363cf8ae0856fd30a10715c296dcb23982
.claude/skills/brand/  18  cadd559f24b982d82ddadd181ff0d9c295271ea337fcc5dd5606e322a9d27b4a
.claude/skills/bulletproof-react/  1  92fe9028ad6b3017c1f4930e639ccf32f1d413f95d4e8d8229e9ae2e50a5338c
.claude/skills/clinical-safety-review/  1  845518f175e9aebda23d990752511c81f1953ea222605fc6d3266d5a700eca08
.claude/skills/design/  35  70ac8baa7545cd967e298023131025d313f7e64d30b84c3cd36f011c471e9642
.claude/skills/design-system/  27  15f66a7de2efb3876416a543c81e5f2a80aa0e3b77d560363bc47ea574d33aa1
.claude/skills/fastapi-best-practices/  1  509182c2f9478f0213bafa6d6dcb91ee1bf5c84883a541f8babe38e7b47b7de6
.claude/skills/find-skills/  1  975b6705a7e49c97d7e04be5a95a916478628be0f190669970d58425928727ea
.claude/skills/google-cr-standards/  1  3414c08d972ac16266e4bbcfb11958aff154827558afdd9f8b9fb8498ecb3e35
.claude/skills/healthcare-audit-logger/  4  29395b26fcb050ee919315b61f2b3fa9f7e9654edd50979a25330e02c4cede91
.claude/skills/hipaa-guardian/  28  ba78c8cf38ad6a28b7043d303dcf923fc4a6dcf2ab190e37c07f71c9485fcb38
.claude/skills/i-have-adhd/  1  8874040c41f4b0bba483c8276398fec39c7d6efebbac479567e04651e79207b9
.claude/skills/karpathy-minimalism/  1  22f9f187af56e28e7e4a77c7a2fe67e1e4709b22931596f1d6df97584eb07651
.claude/skills/mentor-architect/  1  5955a0641ab327c22d7559095ce81dcd2e1da6493f2c78495dccbc42698ef4f0
.claude/skills/security-audit/  20  a82cd2fe33c2b57753cbce858280f961d5cd6a9f99705e9e2f250f2cfebe56e0
.claude/skills/slides/  6  70bcce8229652dbc69929297abd36514258d6556b21e96d6927a2633175fe769
.claude/skills/slop-detector/  1  e9bcd68352012a5ad3073b60177252e2d3f35f4401672d8dd20b9d970b55ec53
.claude/skills/testing-integration/  18  b094447b89668ba88245231e98657d772042ef0532bd682922d1cea9865a1507
.claude/skills/testing-llm/  8  e2cb0a22b1df74e9d647f4f315a383d323d49c9fb1423540217047d2693b24bd
.claude/skills/ui-styling/  16  75961d4b99fb8fe7cc44355a6d06af8324b93b642a806330a8a262e70dd423da
.claude/skills/ui-ux-pro-max/  68  db5e621181599063f1680f2e4d14efb23ecf138b0c14f49a05c738dc0100aa64
.claude/worktrees/agent-a529ad8dc72da9dca/  783  6d9ca5eb0982097a22112fbd0d3a486c849b140b16c4ce27a27ec1991421395d
.claude/worktrees/agent-a8ea56327c4c0f331/  1038  6c6a8dee059e0181fbe6c02d20b5fdcce9ea3b36eca664894ea21b208c422a12
.claude/worktrees/agent-ad5c49db27d17ea41/  1034  66b7b1db159ec974b98b30839595bd96472378c59670801cd5d7a7694b4c3acb
```

Toplam dosya (`.claude` + `.githooks`, `__pycache__` hariç): **2675**
