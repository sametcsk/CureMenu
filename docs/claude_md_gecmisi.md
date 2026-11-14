# CLAUDE.md geçmişi (Görev 71, 14 Kas 2026)

Görev 71'de `CLAUDE.md` değişiklik günlüğü biçiminden konu başlıklarına geçirildi. Kural cümleleri birebir korundu; bu dosya yalnız tarih, onay ve olay anlatısını tutar. Görev 71 öncesi tam metin: `git show ab94750:CLAUDE.md`.

Kaynak denetim: `.tmp/reports/prompt_audit_71.md`; ayrıştırma tablosu: `.tmp/reports/gorev71_adimA.md`.

## Girdi tarihleri ve onaylar

| Görev | Tarih | Onay / bağlam | Yeni yeri |
|---|---|---|---|
| 2 | — | frontend/ istisnası | Stack → Frontend |
| 23b | 2026-10-07 | beta bütçe ekranları | Stack → Frontend |
| 23c | 14 Oct 2026 | db/core borcu + taslak eşikler | Known debt → Dosya boyutu; Bütçe |
| 25d-2 | 15 Oct 2026 | — | Known debt → Dosya boyutu ve mimari |
| 25d-3b | 16 Oct 2026 | bilinen açıklar | Known debt → Çıkış denetimi |
| 25d-4/5 | 16 Oct 2026 | eval borcu | Known debt → Eval |
| 26-2b | 16 Oct 2026 | bilinen açık | Known debt → İlaç |
| 26 merge | 16 Oct 2026 | borç → 25e | Known debt → İlaç |
| 28-2/4, 25e-6 | 17 Oct 2026 (Updated) | — | Known debt → İlaç |
| 28-2 | 2026-10-17 | Samet onaylı | Stack → Frontend |
| 28-2 merge | 17 Oct 2026 | borç | Known debt → Eval/widget |
| 28-3 | 2026-10-17 | Samet onaylı | Stack → Frontend |
| 28-3 merge | 2026-10-17 / 17 Oct 2026 | Samet onaylı; borç | Stack → Frontend; Known debt → Auth |
| 28-3b | 2026-10-17 / 17 Oct 2026 | Samet onaylı; bilinçli kabul | Stack → Frontend; Known debt → Auth |
| 29 | 17 Oct 2026 | Ürün değişmezi: "Samet, 17 Eki 2026, kalıcı"; borç | Non-negotiables; Known debt → Bütçe |
| 29-3 | 2026-10-17 | Samet onaylı | Stack → Frontend |
| 30-0 | 21 Oct 2026 | — | Non-negotiables (Öneri sözleşmesi); Known debt → Bütçe |
| 30-0c | 21 Oct 2026 | — | Test ve kanıt; Known debt → Bütçe |
| 31 | 22 Oct 2026 | — | Test ve kanıt |
| 33 | 24 Oct 2026 | borç | Known debt → Böbrek |
| 33b | 24 Oct 2026 | bilinen açık | Known debt → Çıkış denetimi |
| 34 | 24 Oct 2026 | bilinen açık/FP | Known debt → Çıkış denetimi |
| 36 | 25 Oct 2026 | kural bazlı taslak | Known debt → İlaç |
| 37-4 | 29 Oct 2026 | kabul edilen FP | Klinik onay kuralları |
| 38b | 29 Oct 2026 | — | Klinik onay kuralları; Known debt → Böbrek/profil |
| 38d | 29 Oct 2026 | — | Test ve kanıt |
| 40 | 29 Oct 2026 | — | Test ve kanıt |
| 41 | 30 Oct 2026 | Hüsna Gökçel formu | Klinik onay kuralları |
| 42 | 2026-10-30 | Eğitim verisi istisnası, Samet onaylı | Non-negotiables |
| 42-2 | 30 Oct 2026 | Samet onaylı sapma | Known debt → Dosya boyutu ve mimari |
| 42-5 | 2026-10-30 | Samet onaylı | Stack → Frontend |
| 43 | 30 Oct 2026 | kapı commit/push anında | Non-negotiables |
| 47 | — | iş akışı kuralları | Test ve kanıt kuralları; Orkestrasyon |
| 62 | 2026-11-13 / 13 Nov 2026 | Samet onaylı — hata düzeltme | Stack → Frontend; Test ve kanıt |
| 67 | 2026-11-14 | Samet onaylı — hata düzeltme G6; madde 8b "14 Kas 2026, ikinci ihlal sonrası" | Stack → Frontend; Orkestrasyon |

## CLAUDE.md'den çıkan metin (birebir)

Kapanmış (Görev 43, 30 Eki 2026 — KAPANDI):
- ~~`architecture_gate` hook'u `src/quality` ve `src/rules`'u korumuyor; glob eşlemesi sessizce eşleşmiyor~~

Kapanmış (Görev 32):
- `src/db/core.py` borcu Görev 32'de kapandı (bölme: `baglanti.py`, `sema_tablolar.py`, `sema_kimlik.py`, `sema_ek.py`; `core.py` ~280 satır orkestratör + yeniden ihraç; yeni modüller `core`'u import etmez, test: `tests/test_db_core_bolme_32.py`).
- `src/database.py` is **no longer debt** — it is a 130-line façade over the `src/db/` package (18 modules).

Bayat rakamlar (Bulgu 2–5 kuralı: güncellenmez, kaldırılır):
- These files already exceed the 800-line ceiling (verified 27 Sep 2026 with `wc -l`): `src/routers/chat.py` (1646), `src/routers/tools.py` (1462), `src/nodes.py` (1188 — was 1026 on 20 Sep; grew with security fix `5dd5859` and the 27 Sep auditor fixes), `src/curebot_intent.py` (1058).

Süreler (Bulgu 8):
- `# full suite (E2E excluded), seri ~40 dk`
- `# full suite paralel ~11 dk (Görev 35; …)`
- Görev 38d: "Küçük/yalnız-veri değişiklikleri dahil her push öncesi paralel tam paket (3–5 dk) koşulur."

Olay anlatısı:
- Görev 40: "Görev 39'daki merge (`test_http_fail_closed_200_guvenli_metin` bir tam koşuda kırmızı, kök neden bulunamadan merge) bu kuralın İHLALİYDİ; kural 'kırmızı sonradan yeşile döndü' gerekçesini kabul etmez."
- Görev 34: "Önce/sonra ölçüm: `.tmp/reports/olc34_once.txt` / `olc34_sonra.txt`."
- Görev 26 merge: "Kısmen onaylı ilaç koruma testiyle yasak (`test_kismen_onayli_ilac_yok`)." (Görev 36'da test kalktı; bkz. CLAUDE.md → İlaç katmanı.)

Onaylı diff'lerin eski metni (birebir):
- H1 (Bulgu 1, eski yol): **Migration parity**: a table created by raw SQL in `_ensure_db()` (`src/database.py`) needs a matching revision in `alembic/versions/`.
- H10 (Bulgu 8): python -m pytest -q tests --ignore=tests/e2e # full suite (E2E excluded), seri ~40 dk
- H10 (Bulgu 8): python -m pytest -q tests --ignore=tests/e2e -n 12 --dist loadfile # full suite paralel ~11 dk (Görev 35; aynı passed/skipped/xfailed sayısı; pytest-xdist, requirements-dev)
- H8 (Bulgu 9): ~~`architecture_gate` hook'u `src/quality` ve `src/rules`'u korumuyor; glob eşlemesi sessizce eşleşmiyor~~ — **KAPANDI (Görev 43, 30 Eki 2026):** hook `src/quality/` ve `src/rules/`'u (v3 yamasıyla klinik `data/` dosyalarını da) korur;

Bulgu 7 (çelişki giderildi; Görev 62 kuralı geçerli):
- "Komut çıktısını `| tail` / `| Select-Object -Last` ile sınırla; tam pytest çıktısı yalnız hata varsa."
