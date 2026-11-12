# Dependency Security

Son doğrulama: 12 Kasım 2026 (Görev 57, D-022/D-025). Aşağıdaki "20 Temmuz" bölümleri tarihî kayıttır; güncel durum bu başlığın altındadır.

## Görev 57 — Yükseltme sonrası durum (12 Kasım 2026)

Yöntem: temiz sanal ortam, `pip install -c constraints.txt -r requirements-dev.txt`, `pip check` temiz. Denetim iki yolla: `pip-audit --no-deps -r constraints.txt` ve kurulu ortam (`pip-audit -l`).

| Ölçüm | Önce | Sonra |
|---|---|---|
| `constraints.txt` | 20 paket / 215 kayıt | 4 paket / 49 kayıt (chromadb 5, pillow 40, setuptools 3, torch 1) |
| Kurulu ortam | 21 paket / 227 kayıt | 5 paket / 61 kayıt (aynı dört + `pip 25.0.1`: 12 kayıt, kurulum aracı, uygulama paketi değil) |

Yükseltilenler: PyJWT 2.13.0→2.15.0, aiohttp 3.14.1→3.14.4 (+yarl 1.25.1, aiohttp şartı), anyio 4.14.2, certifi 2026.10.18, pillow 12.3.0, urllib3 2.8.0, cryptography 50.0.0, pyasn1 0.6.5, oauthlib 4.0.1, filelock 4.2.1, soupsieve 2.9.0, multidict 6.9.1, langgraph-sdk 0.4.6, OpenTelemetry ailesi 1.45.1 (+semantic-conventions 0.66b1, yeni `opentelemetry-exporter-otlp-common`). `opencv-python-headless==5.0.0.93` sabitlendi (D-025). Üretim kapanımında olmayan gitpython, msgpack, pypdf, streamlit ve yanlış paket `opencv-python` kısıttan çıkarıldı (`scripts/`, `tests/`, `src/` içinde import yok; `msgpack` yalnız `pip-audit`'in kendi bağımlılığı).

### Kalan advisory'ler ve gerekçe

| Paket | Kayıt | Neden kaldı / neden uygulanamaz |
|---|---|---|
| chromadb 1.5.9 | 5 (PYSEC-2026-311 [2 kez geçer], -3813, -3814, -3815) | Düzeltme sürümü yok. Hepsi sunucu kipine ait (ön kimlik doğrulamasız kod enjeksiyonu, kimlik doğrulamalı kod enjeksiyonu, yetki doğrulama eksikliği, `SimpleRBACAuthorizationProvider`). Uygulama yalnız gömülü `PersistentClient` kullanır; `HttpClient`/sunucu yok (grep boş). Sunucu kipi açılırsa yeniden değerlendirilir (aşağıdaki "ChromaDB Çalıştırma Sınırı"). |
| torch 2.12.1 | 1 (PYSEC-2025-194, düzeltme 2.13.0) | `torch.jit.script` ile ilgili; uygulama `torch.jit` kullanmaz, torch yalnız `sentence-transformers` üzerinden gömme çıkarır. **Bilerek yükseltilmedi** (kurucu kararı): gömme çıktısı/model yükleme davranışı RAG sonuçlarını etkileyebilir; ayrı görev, bkz. `docs/klinik/bilinen_sorunlar.md`. |
| setuptools 81.0.0 | 3 (düzeltme 83+) | `torch 2.12.1` `setuptools<82` şartı koyar; torch yükseltilmeden yükseltilemez. Yalnız paketleme/kurulum aracı, çalışma zamanı istek yolunda değil. |
| pillow 12.3.0 | 40 (hepsi düzeltme 13.0.0) | `fastembed 0.8.0` `pillow<13` şartı koyar; çözümleyici 13.0.0'ı reddeder. `src/` içinde PIL import'u yok (görüntü işleme `cv2`); pillow'u `fastembed` yalnız görüntü/çok kipli modüllerinde (`fastembed/image`, `late_interaction_multimodal`) içe aktarır; `nemoguardrails` fastembed'in yalnız metin sağlayıcısını kullanır (kaynak okuma, kurulu paketler); uygulamada görüntü gömme yolu yok. fastembed 13'ü destekleyince yükseltilir. |

Not: `psycopg`, `psycopg-binary`, `psycopg-pool` (Görev 42-2) kurulu ama `constraints.txt`'te sabit değil; ayrı borç.

## Temiz Ortam Provası

Bağımlılıklar, mevcut proje `.venv` ortamı değiştirilmeden Git dışındaki aşağıdaki
geçici sanal ortamda yeniden kurulup doğrulandı:

- Geçici venv: `C:\tmp\curemenu-dependency-rehearsal-20260720_211655`
- Python: `3.12.13`
- Kaynak: `requirements-dev.txt`
- Kurulum sonucu: başarılı
- `pip check`: `No broken requirements found`
- `opencv-python`: kurulmadı
- `opencv-python-headless`: `5.0.0.93`

Playwright Python bağımlılığı kuruldu; bu prova kapsamında Playwright browser
binary kurulumu yapılmadı.

## pip-audit Sonuçları

Denetimler hem temiz ortamda kurulu paketlere hem de requirements dosyalarına
ayrı ayrı uygulandı.

| Denetim | Sonuç |
|---|---|
| Kurulu temiz ortam | `chromadb 1.5.9 / PYSEC-2026-311` ve geçici venv'in paket yönetim aracı olan `pip 25.0.1` için advisory kayıtları |
| `requirements.txt` | `chromadb 1.5.9 / PYSEC-2026-311` |
| `requirements-dev.txt` | `chromadb 1.5.9 / PYSEC-2026-311` |

Uygulamanın runtime bağımlılık listesinde doğrulanan tek advisory
`chromadb 1.5.9 / PYSEC-2026-311` oldu. `pip 25.0.1` bulguları uygulama runtime
paketi değil, temiz geçici venv'i yöneten paket kurulum aracına aittir.

`pip-audit`, ChromaDB bulgusu için düzeltilmiş bir sürüm bildirmedi. Bu nedenle
kör bir major/minor upgrade yapılmayacaktır. Upstream düzeltme takip edilecek;
düzeltme yayımlandığında mevcut Chroma privacy, RAG, readiness ve regression
testleriyle kontrollü biçimde değerlendirilecektir.

## ChromaDB Çalıştırma Sınırı

ChromaDB HTTP server internete veya güvenilmeyen bir ağa açılmamalıdır. Mevcut
kapalı beta yaklaşımında Chroma yalnızca uygulamanın yerel/özel persistence
katmanı olarak tutulmalı; ağ üzerinden sunulması gerekirse kimlik doğrulama,
ağ izolasyonu, TLS ve sürüm düzeltmesi ayrıca doğrulanmadan yayınlanmamalıdır.

## Kalan Aksiyonlar

1. `PYSEC-2026-311` için ChromaDB upstream duyurularını ve fixed version bilgisini
   takip et.
2. Fixed version yayımlandığında ayrı bir geçici ortamda kurulum ve tam regression
   testi yap.
3. Yeni build ortamlarında paket yönetim aracını güncel ve denetlenmiş sürümde
   tut.
4. Tekrarlanabilir kurulum için doğrulanmış bir constraints/lock yaklaşımını ayrı
   ve kontrollü bakım turunda değerlendir.

Bu kayıt yalnızca bilinen advisory veritabanıyla yapılan teknik denetimi gösterir;
tam güvenlik veya klinik doğrulama garantisi değildir.
