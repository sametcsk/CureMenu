# CureMenu — Load Testing Plan

**Durum:** Taslak · Uygulanmadı · Kod değişikliği içermez
**Kapsam:** Yük, dayanıklılık ve kapasite ölçüm stratejisi.
**Amaç:** "Aynı anda çok sayıda kullanıcıyı kaldırabilir" iddiasını **kanıta** dönüştürmek. Bugün bu iddianın hiçbir ölçümü yoktur.

---

## 1. Mevcut Durum

### 1.1 Test altyapısı

| Boyut | Durum |
|---|---|
| Toplanan test öğesi | **675** (repo kökü) · **645** (CI kapsamı, `tests/e2e` hariç) — bkz. aşağıdaki kanonik envanter |
| Test dosyası | **58** (`tests/` altında `test_*.py`) |
| Test fonksiyonu | **620** `def test_` tanımı; 675 ile fark parametrizasyondan gelir |
| E2E | `tests/e2e/` altında **3 Python dosyası: 2 test dosyası (`test_critical_user_flows.py`, `test_xss_regression.py`) + 1 `conftest.py`**, **30 test öğesi**, Playwright — **CI'da çalıştırılmıyor** |

#### Kanonik test envanteri

Bu satır tüm plan ve denetim dokümanlarının tek referansıdır:

> **Repo kökünde `pytest --collect-only -q` → 675 test öğesi** (58 test dosyası, 620 `def test_` tanımı; aradaki fark parametrizasyondan). **CI kapsamı** (`pytest -q tests --ignore=tests/e2e`) → **645 test öğesi**. Aradaki **30 öğe** `tests/e2e/` altındadır ve CI'da çalıştırılmaz: 645 + 30 = 675.
>
> Bu bir **collect-only ölçümüdür** (2026-09-08). Testler çalıştırılmamıştır; **geçiş oranı ve süre ölçülmemiştir.**

**645 ↔ 675 çelişkisi böylece kapanır:** iki rakam da doğrudur, farklı kapsamları sayarlar. 645 eskimiş bir ölçüm değildir; CI'nın `--ignore=tests/e2e` ile koştuğu alt kümedir.
| **Yük testi** | **0 — locust / k6 / artillery / vegeta hiçbiri yok** |
| Kapsam ölçümü (coverage) | **Yok** — CI'da `--cov` yok |
| Performans regresyon kapısı | Yok |

`.github/workflows/ci.yml` yalnızca şunları yapar: checkout → Python 3.11 + Node 20 → pip install → `compileall` → `node --check` → `pytest -q tests --ignore=tests/e2e`.

Kapsam yok (kural: %80 minimum — **ihlal**), **CI'da E2E testleri çalıştırılmıyor** (dosyalar var, `--ignore=tests/e2e` ile hariç tutuluyor), lint/type yok, güvenlik taraması yok, şema parite kontrolü yok.

### 1.2 Test paketinin gizlediği maliyet

`tests/conftest.py` içinde:

```python
def pytest_configure():
    auth.PASSWORD_HASH_ITERATIONS = auth.LEGACY_PASSWORD_HASH_ITERATIONS
```

Bu, testlerde şifre hash maliyetini **kasten düşürür**. Doğru bir hız optimizasyonudur, ancak yan etkisi şudur: **production'daki 600.000 iterasyonun CPU maliyeti hiçbir testte görünmez.** Yük testi bunu ölçmezse, en olası kesinti nedeni ölçüm dışında kalır.

Ayrıca autouse fixture `icd_11_cevir`, `generate_curebot_natural_answer` ve `plan_curebot_semantically` fonksiyonlarını monkeypatch eder — yani **LLM maliyeti de test paketinde görünmez.**

### 1.3 Bilinmeyen büyüklükler

Bugün cevabı olmayan sorular:

- Tek worker kaç eşzamanlı sohbeti taşır? (SSE 75 sn tutuyor)
- Kaç eşzamanlı login event loop'u kilitler?
- SQLite yazma çakışması hangi eşzamanlılıkta `database is locked` üretir?
- Chroma sorgusu yük altında ne kadar yavaşlar?
- Bellek profili: sentence-transformers modeli + Chroma + torch kaç MB?
- Gemini rate limit'ine hangi kullanıcı sayısında çarpılır?
- 1 GB disk hangi kullanım hacminde dolar?

---

## 2. Risk

| # | Risk | Şiddet |
|---|---|:--:|
| L1 | **Kapasite bilinmeden yayın** — mağaza lansmanı ani trafik getirir, davranış öngörülemez | KRİTİK |
| L2 | **Ölçüm production'da yapılırsa gerçek kullanıcı verisi ve LLM maliyeti etkilenir** | KRİTİK |
| L3 | **Yük testi LLM sağlayıcısına gerçek istek atarsa** maliyet patlar ve kota tükenir | YÜKSEK |
| L4 | **Sentetik veri gerçek profillerle karışırsa** sağlık verisi kirlenir | YÜKSEK |
| L5 | **Gerçekçi olmayan senaryo** yanlış güven verir (ör. yalnızca `/health` dövmek) | YÜKSEK |
| L6 | **Ölçüm ortamı production'dan farklıysa** sonuçlar taşınamaz | ORTA |
| L7 | **Kapsam kapısı yok** — regresyon sessizce girer | ORTA |
| L8 | **E2E CI dışında** — kritik akış bozulması geç fark edilir | ORTA |

---

## 3. Hedef Durum

### 3.1 Test piramidi (hedef)

```
        ╱ Yük & dayanıklılık ╲     ← yeni: k6/Locust, nightly + sürüm öncesi
      ╱  E2E (Playwright)      ╲   ← mevcut ama CI dışında → CI'ya alınır
    ╱   Entegrasyon (API)        ╲ ← mevcut, güçlü
  ╱     Birim                      ╲← mevcut, güçlü
```

### 3.2 Ölçülecek senaryolar

| # | Senaryo | Neden kritik | Ölçülen |
|:--:|---|---|---|
| Y1 | **Login fırtınası** | PBKDF2 600k, event loop'ta | p95 gecikme, CPU, diğer endpoint'lerin etkilenmesi |
| Y2 | **Eşzamanlı sohbet (SSE)** | 75 sn bağlantı tutma | Eşzamanlı bağlantı tavanı, timeout oranı |
| Y3 | **Profil okuma/yazma karışımı** | Blob overwrite + SQLite kilidi | Kayıp güncelleme sayısı, `database is locked` |
| Y4 | **Görsel yükleme** (menü/buzdolabı) | 8 MB base64 gövde, 700 KB BLOB | Bellek, disk büyümesi, gecikme |
| Y5 | **RAG sorgusu** | Chroma + in-process embedding | p95, CPU, bellek |
| Y6 | **Karma gerçekçi profil** | Gerçek kullanım dağılımı | Uçtan uca kapasite |
| Y7 | **Dayanıklılık (soak), 2-4 saat** | Bellek sızıntısı, disk büyümesi, bağlantı sızıntısı | Zaman içinde trend |
| Y8 | **Rate limit doğrulama** | Limitlerin gerçekten uygulanıp uygulanmadığı | 429 oranı, limit isabetleri |

**Y1 ve Y3 önceliklidir** — mevcut mimarideki iki bilinen kırılma noktasını doğrudan hedeflerler.

### 3.3 Ölçüm ilkeleri

1. **Asla production'da çalıştırılmaz.** Ayrı, production'a eşdeğer yapılandırılmış staging.
2. **LLM sağlayıcısı sahtelenir** (deterministik gecikme enjekte eden sahte uç). Gerçek sağlayıcıya karşı yalnızca küçük ölçekli, bütçesi onaylı ayrı bir koşu yapılır.
3. **Sentetik veri işaretlenir** ve koşu sonunda silinir; sentetik hesaplar ayrı ad alanında olur.
4. **Test verisi gerçek sağlık verisi içermez.**
5. Her koşu **yapılandırma parmak izi** ile kaydedilir (worker sayısı, DB motoru, sürüm) — aksi halde karşılaştırılamaz.

### 3.4 Hedef eşikler (başlangıç önerisi — ölçümden sonra revize edilir)

| Metrik | Hedef |
|---|---|
| `/api/login` p95 | < 800 ms (hash dahil) |
| Profil okuma p95 | < 200 ms |
| Sohbet ilk token'a kadar (TTFB) p95 | < 3 sn |
| Hata oranı (5xx) | < %0,5 |
| Sohbet timeout oranı | < %1 |
| Kayıp güncelleme | **0** |
| `database is locked` | **0** |
| Bellek büyümesi (4 saat soak) | < %10 |

Bu eşikler **hedef değil, hipotezdir**; ilk ölçüm sonrası ürün tarafıyla kalibre edilir.

---

## 4. Bağımlılıklar

| Bağımlılık | Neden |
|---|---|
| **Staging ortamı** (production'a eşdeğer) | Sonuçların taşınabilir olması |
| **Sahte LLM uç noktası** | Maliyet ve kota koruması (L3) |
| **Sentetik veri üreteci** | Gerçek sağlık verisi kullanılmaması (L4) |
| **Metrik toplama** (CPU, RAM, event loop gecikmesi, DB bekleme) | Yalnızca istemci tarafı gecikme yetersizdir |
| Araç seçimi (k6 / Locust) | Ekip yetkinliği ve CI entegrasyonu |
| PostgreSQL geçişi | Ölçek senaryolarının (çoklu worker) anlamlı olması için |

**Araç önerisi:** **k6** — tek ikili dosya, CI dostu, eşik (threshold) tanımı yerleşik, SSE/stream desteği için özel senaryo yazılabilir. Alternatif **Locust**, Python ekosistemi ve mevcut test yardımcılarının yeniden kullanımı avantajı sunar. Ekip Python ağırlıklı olduğu için **Locust da savunulabilir**; karar dokümante edilmelidir.

---

## 5. Tahmini Efor

| # | Adım | Efor (AG) |
|:--:|---|:--:|
| Y.0 | Araç seçimi + staging ortamı hazırlığı | 1-2 |
| Y.1 | Sahte LLM uç noktası + sentetik veri üreteci | 1-2 |
| Y.2 | Senaryo Y1 (login) + Y3 (profil) — ilk gerçek ölçüm | 1-2 |
| Y.3 | Senaryo Y2 (SSE), Y4 (görsel), Y5 (RAG) | 2 |
| Y.4 | Karma profil Y6 + soak Y7 | 1-2 |
| Y.5 | Metrik toplama ve raporlama (kapasite raporu şablonu) | 1-2 |
| Y.6 | CI entegrasyonu (nightly duman yükü + sürüm öncesi tam koşu) | 1 |
| **Toplam** | | **8-13 AG** |

> **F6 efor farkı (5-7 AG ↔ 8-13 AG).** Çatı plan (`production_architecture_plan` §6) F6 kalemini **5-7 AG** olarak sayar; bu plan **8-13 AG** verir. İki sayı **doğrudan karşılaştırılabilir değildir**, çünkü kapsamlar örtüşmez:
>
> - **Çatı planın F6'sı** (§4) yük testinin yanında **kaos/failover provası** ve **geri yükleme provası** kalemlerini de içerir — bu iki kalem bu planda hiç yer almaz (geri yükleme provası `production_cutover_runbook` §6'da, failover ise `async_jobs_and_scaling_plan` kapsamındadır).
> - **Bu planın 8-13 AG'si** yük testi hattının tamamıdır: araç seçimi ve senaryo yazımı (Y.0-Y.2), veri hazırlığı (Y.3), soak koşusu (Y.4), metrik/raporlama (Y.5) ve CI entegrasyonu (Y.6). Çatı plan bunlardan yalnızca ilk kapasite kanıtını kritik yola koyar; soak, raporlama şablonu ve CI entegrasyonu sürüm sonrası kalemlerdir.
>
> Yani fark tek bir kalem eşlemesiyle kapanmaz; **bilinçli kapsam ayrımıdır.** Bkz. çatı plan §6.1.

**Ayrıca (yük dışı test borcu):**

| # | Adım | Efor (AG) |
|:--:|---|:--:|
| T.1 | CI'ya kapsam ölçümü + %80 kapısı | 0,5-1 |
| T.2 | E2E'nin CI'ya alınması (ayrı job) | 1 |
| T.3 | Şema parite testi (Alembic ↔ `_ensure_db`) | 0,5 |
| T.4 | Güvenlik taraması (bandit/pip-audit) CI'a | 0,5 |
| T.5 | Gerçek iterasyonlu hash için ayrı, işaretli performans testi | 0,5 |

---

## 6. Başarı Kriteri

| # | Kriter |
|---|---|
| Z1 | **Kapasite raporu yayımlanmış**: "N eşzamanlı kullanıcıda p95 = X ms, hata oranı = %Y" — sürüm ve yapılandırma parmak izi ile |
| Z2 | **Kırılma noktası bilinmiş**: sistemin bozulmaya başladığı eşzamanlılık sayısı ölçülmüş |
| Z3 | **Y3 senaryosunda kayıp güncelleme = 0** (bugün > 0 beklenir; bu ölçüm, blob riskinin kanıtı olur) |
| Z4 | **Soak testinde bellek/disk trendi düz** |
| Z5 | **Nightly duman yükü CI'da**, eşik aşımında başarısız olur |
| Z6 | **Yük testi hiçbir gerçek kullanıcı verisine dokunmamış** ve LLM maliyeti bütçe içinde kalmış |
| Z7 | **Ölçüm PostgreSQL öncesi ve sonrası tekrarlanmış** → geçişin kazanımı sayısal olarak gösterilmiş |
| Z8 | CI'da kapsam ≥ %80 kapısı aktif |

---

## 7. Geri Dönüş Planı

Yük testi üretim kodunu değiştirmez; klasik anlamda "geri dönüş" gerektirmez. Ancak üç durum için çıkış planı gerekir:

| Durum | Çıkış planı |
|---|---|
| **Yanlış ortama koşu başlatıldı** (production) | Koşu derhal durdurulur; rate limit sayaçları sıfırlanır; sentetik veri işaretinden silinir; olay kaydı tutulur. **Önleme:** yük testi araçları production hedefini reddedecek şekilde yapılandırılır (host allowlist). |
| **Sentetik veri temizlenemedi** | Sentetik hesaplar ayrı telefon ön ekinde/ad alanında tutulur; toplu silme sorgusu önceden hazırlanır ve staging'de doğrulanır |
| **CI yük kapısı yanlış pozitif üretiyor** | Kapı `required` yerine `warning` moduna alınır; eşikler kalibre edilir; sonra tekrar zorunlu yapılır |

**Kalıcı kural:** Yük testi araçlarında production alan adı **hiçbir zaman** varsayılan hedef olmaz.

---

## 8. İlk Uygulanacak Görevler

| # | Görev | Çıktı | Efor |
|:--:|---|---|:--:|
| 1 | **Araç kararı** (k6 vs Locust) — ekip yetkinliği, CI entegrasyonu, SSE desteği karşılaştırması | Karar kaydı | 0,5 AG |
| 2 | **Hedef eşzamanlılık tanımı** — ürün tarafından: lansmanda kaç aktif kullanıcı bekleniyor, tepe/ortalama oranı | Ölçüm hedefi | 0,25 AG |
| 3 | **Staging ortamı kararı** — production'a eşdeğer mi, maliyeti ne | Ortam planı | 0,5 AG |
| 4 | **Sahte LLM uç noktası tasarımı** — gecikme dağılımı, hata enjeksiyonu | Tasarım notu | 0,5 AG |
| 5 | **Sentetik veri politikası** — ad alanı, işaretleme, temizleme sorgusu | Politika | 0,5 AG |
| 6 | **CI'a kapsam kapısı eklenmesi** (`--cov`, %80) | Kural ihlali kapanır | 0,5 AG |
| 7 | **İlk ölçüm: Y1 (login fırtınası)** — mevcut mimaride, PostgreSQL öncesi taban çizgisi | Taban çizgisi raporu | 1 AG |

> **Not:** 7 numaralı görev **kasten önce** yapılmalıdır. PostgreSQL ve async iyileştirmelerinden **önce** alınan taban çizgisi olmadan, sonraki iyileştirmelerin kazanımı kanıtlanamaz. Bu ölçüm production kodunu değiştirmez, yalnızca staging'e yük uygular.
