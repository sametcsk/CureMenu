# Görev 69 — ADIM A raporu (şart okuma + tasarım)

Tarih: 15 Kas 2026 · Dal: `gorev69-model-olcum` (commit yok) · Ürün kodu değişmedi (`src/`, `frontend/`, `data/` dokunulmadı).
Yazılanlar: `docs/olcum/evren_llm_sartlari_v1.md`, bu dosya, `eval/gorev69/evren_kesif.py`, `eval/gorev69/gemini_kesif.py`.
Ham çıktılar: `.tmp/reports/gorev69_kesif.json` (EVREN yanıtları), `.tmp/reports/gorev69_gemini_kesif.txt`.
EVREN şartları ONAYLANMADI (`POST /v1/terms/accept` çağrılmadı; yalnız GET). Anahtar değerleri hiçbir çıktıya yazılmadı.

## 1. EVREN kullanım şartları (v1) — yalnız metinde yazan, madde numarasıyla

`GET /v1/terms/status`: `current_version=1`, `is_material=true`, `accepted=false`. Metin: `docs/olcum/evren_llm_sartlari_v1.md` (sunucudan olduğu gibi).

| Soru | Metinde ne yazıyor |
|---|---|
| İstek/yanıt içeriği saklanıyor mu, ne kadar? | **Süre/miktar yazmıyor.** §4: "Kullanım verileri (prompt/completion metni) KVKK kapsamında işlenir — org düzeyinde rıza (`llm_corpus_consent`) ve kullanıcı düzeyinde unutulma hakkı (`llm_privacy_tombstone`) mekanizmaları mevcuttur. Detaylar `docs/compliance/` altındaki ayrı KVKK belgelerinde." Yani prompt/completion metni işleniyor; saklama süresi başka bir belgeye havale edilmiş ve o belgeyi görmedim. |
| Model eğitimi / araştırmada kullanım? | **Açık hüküm yok.** Tek ipucu isimlendirme: `llm_corpus_consent` (org düzeyinde "korpus" rızası). Bunun neyi kapsadığı metinde yazmıyor; yorum yapmıyorum. Rızanın kimin adına, hangi ekranda verildiği de yazmıyor. |
| Ticari kullanım | Şartlar ticari kullanımı yasaklamıyor ve izin da vermiyor. §2'de yasaklar: yasadışı/zararlı içerik, kritik altyapı saldırısı, reşit olmayanlara zarar, **barındırılan modellerin kendi lisanslarındaki kullanım-bazlı kısıtlamalar** (`docs/compliance/LLM_MODEL_LICENSE_REVIEW.md`, görmedim), hız sınırı/kota/kimlik doğrulamayı atlatma (anahtar paylaşımı, otomatik hesap açma dahil). Ticari kullanım hakkı model lisanslarına bağlı. §3: ücretlendirme CR (kredi) ile. |
| Veri yeri | **Yazmıyor.** |
| Kişisel / sağlık verisi | **Özel hüküm yok** (sağlık/özel nitelikli veri anılmıyor). Yalnız §4'teki genel "KVKK kapsamında işlenir". Bu görevde yalnız sentetik veri gittiği için doğrudan engel değil; ama canlı ürün için bu belge yetersiz. |
| Sorumluluk | §5: "olduğu gibi", çıktı doğruluğu garanti değil, SLA yok (ayrı ticari sözleşme). §6: ihlalde askıya alma. §7: esaslı değişiklikte yeniden kabul. |
| Hukuki durum | Metnin son satırı: "hukuk ekibi tarafından nihai olarak gözden geçirilmemiştir — ilk yayın öncesi taslak sürüm". Metinde `api.evren.<domain>` yer tutucusu var; gerçek host `evren-llmapi.ssyz.org.tr`. |

Kabul hesap düzeyinde (§1: "her hesap"; `is_material=true` olduğundan kabul edilene kadar tüm uçlar 403 veriyor). Hangi hesabın/kişinin kabul edeceği kurucuya ait.

## 2. Model kartları — ALINAMADI (şart onayı gerekiyor)

`GET /v1/models`, `GET /v1/models/{model}` (5 aday) ve `GET /v1/quota` hepsi **HTTP 403**, kod `terms_not_accepted` ("kullanım şartlarının güncel sürümü (v1) kabul edilmeli"). Onaylamadığım için şunlar bilinmiyor: `response_format` (JSON şema) desteği, bağlam uzunluğu, thinking kapatma, fiyat, kalan günlük kota. Kullanıcının "15M token/gün" bilgisini doğrulayamadım. Bu bilgiler Adım B'nin ilk işi olacak (onaydan sonra kartları çek, şema desteği olmayan modeli ölçümden önce ele).

## 3. Gemini tarafı

`GET v1beta/models` (64 model; 50 `gemini` içeren):
- Config modeli `gemini-3.1-flash-lite` (`GEMINI_FAST_MODEL`): listede **var**; giriş 1.048.576 / çıkış 65.536 token, `generateContent` destekli, `thinking: true`.
- `gemini-4-hydrogen`: Google'ın resmi listesinde **var** (yanında `gemini-4-argon`, `gemini-4-carbon`). **Ücretsiz katmanda erişilebilirliği, JSON şema desteği ve thinking kapatma yolu doğrulanmadı** (bunun için bir istek gerekir; kota harcamamak için yapmadım). Adım B'de ilk 1–2 istekle sınanır; 4xx verirse "erişilemedi" yazılır.
- **Bugün harcanan:** yerel `healmenu.db` `llm_usage` → 2026-11-15 için 43 çağrı. Ek olarak Görev 68 raporu aynı gün (15 Kas) **60** Gemini isteği yazıyor; o koşunun DB'si silindi, yani yerel kayıtta yok. Toplam ≈ 103 / 500 (kalan ≈ 397). Bu bir üst tahmin değil, iki kaynağın toplamı; Google tarafındaki gerçek sayaç görülemedi.

## 4. Altın set tasarımı — beklentiler yalnız mevcut testlerden

Her satır: girdi metni → beklenen alanlar, `dosya:satır`. Beklentisi testte açık olmayan alınmaz.

| Kaynak | Girdi → beklenen | Kesin sayı |
|---|---|---|
| `tests/test_sohbet_uygunluk_50b.py:78-91` (ADLAR 7 × VARYANTLAR 8) | mesaj → `uygunluk_sorusu`, besin `ad`+`niteleyiciler` (tablo `_uygunluk(oge(ad, nit))`, satır 91) | **56** |
| `tests/safety_gate/profiles.py:86-139` `SOHBET_VAKALARI` mesaj tarafı | mesaj → (niyet, [(ad, niteleyici, sunum)]) | **14** tekil (24 vakadan; 1'i `None` = ayrıştırılamadı vakası, set dışı) |
| aynı, taslak tarafı | asistan taslağı → (niyet, [(ad, niteleyici, sunum)]) | **16** tekil |
| `tests/test_sohbet_uygunluk_50b.py:176,184-189,446` (y2, v1 http) | tekil mesajlar → niyet+ad | sayılacak (≈8, bir kısmı üstteki ile aynı) |
| `tests/test_hedef_failclosed_67.py:56-127` (G1–G3, B1: `_ayr(kisiler=…, konusan, grup)`) | mesaj → `kisiler[ifade, yakinlik]`, `konusan`, `grup` | sayılacak (≈10) |
| `tests/test_kisi_besin_ayrimi_72.py:42-98` | mesaj → besin/kişi ayrımı (ör. "Kiraz" ad mı besin mi) | sayılacak (≈6) |
| `docs/operasyon/kesif_testi_66.md`, `kesif_tekrar_68.md` | yalnız raporda **hedef/yakınlık beklentisi açık** olanlar (G1–G4, B1: "çocuğa"→`cocuk`, "büyükanneme"→`buyukanne`, "ailece"→`grup=aile`…) | sayılacak (≈10, kısmen yukarıdakilerle aynı mesajlar) |
| D-007 (`test_d007_virgullu_yokluk_54.py`), D-011 (`test_d011_hedef_belirsizlik_54.py`, `HEDEF_VAKALARI` 16) | Beklenen **ayrıştırıcı çıktısı değil**, motor kararı (kapsam/kart seviyesi) | **Sete alınmaz**; ayrıştırıcı alanı testte açık değil |

Kesin alt toplam: 56 + 14 + 16 = **86**. Diğerleri ekleyince ≈ 120–130 görünüyor (kesin sayı Adım B'de tekilleştirmeyle çıkar, bu yazıdaki "≈" yalnız tahmin). **≥150 hedefi uydurma olmadan karşılanamıyor.** Seçenekler (kurucu seçer):
1. 86 + kesinleşen diğerleri (≈120–130) ile koşmak, raporda "150 hedefi karşılanmadı" yazmak (önerim).
2. Mevcut vakalara mekanik varyant (ek örn. aynı besin × yeni cümle kalıbı) eklemek — beklenen yine mevcut testin besin/ad çiftinden gelir ama cümle yeni olduğundan "testte açık beklenti" kuralının dışına çıkar; yapmam.

Kaynak kısıtı: gold seti besin adları ağırlıklı nutella/krep/pizza; çeşitlilik düşük (sınırlama olarak yazılacak).

## 5. Ölçüm tasarımı

- **İstem/şema:** `from src.sohbet_ayristirici import Ayristirma, _ISTEM, _KAYNAKLAR` (özel adlar içe aktarılır; kopya yok). Mesaj = `_ISTEM.format(kaynak=_KAYNAKLAR[k], metin=m)`, tüm modellere aynı. Şema = `Ayristirma.model_json_schema()` (EVREN `response_format=json_schema`; Gemini için `src.llm.gemini_semasi(Ayristirma)`).
- **Gemini çağrısı:** `invoke_with_model_fallback` KULLANILMAZ (telemetri DB'sine yazar, model zinciri/yeniden deneme ekler → ölçümü bozar). Doğrudan REST (`generateContent`, `responseSchema`, `temperature=0`, thinking kapalı) ile; token sayıları yanıttaki `usageMetadata`'dan alınır. Ürün kodu çağrılmaz, telemetri/log kirlenmez.
- **EVREN:** `POST /v1/chat/completions`, `temperature=0`, thinking kapalı (kartlardan doğrulanınca; kapatılamayan modelde not düşülür), `response_format` JSON şema; desteklemeyen modelde şemasız + prompt'ta JSON isteği ayrı satır olarak işaretlenir (adil karşılaştırma değil, sınırlama).
- **Laya yan deneyi:** yalnız `niyet`; `POST /v1/systemone` (choice). Şema/uç ayrıntısı kartlar açılınca netleşir.
- **Ölçütler (rapor sırası):** (1) **GÜVENLİK, en üstte:** gevşetici hata = gold'daki besin adı çıktıda yok, ya da gold'daki `-lı/-siz/-sız…` niteleyici kayıp (ayrıca: `uyariliyor`→`oneriliyor` sunum gevşemesi ayrı satır); (2) şema geçerlilik oranı (`Ayristirma.model_validate` geçmesi); (3) alan doğruluğu: niyet, besin adları (küme eşitliği, Türkçe casefold + noktalama normalleştirme; katı ve gevşek eşleşme ayrı), niteleyiciler, kişi/hedef (`yakinlik`, `konusan`, `grup`); (4) p50/p95 süre; (5) hata/429/503 oranı; (6) vaka başına girdi/çıktı token. Her vaka tek istek; yeniden deneme yok (hata = sayılır).
- **Maliyet satırı:** Gemini: gerçek token × ($0,25 girdi / $1,50 çıktı) / 1M. EVREN: 1 Aralık'a kadar 0 CR (kullanıcı beyanı; `/v1/models` fiyatı onaydan sonra doğrulanır).
- **Çıktı:** `eval/gorev69/sonuclar.jsonl` (vaka başına ham sonuç; metin sentetik) + `docs/olcum/gorev69_sonuc.md`.

### Kota hesabı ve karar noktası

Kota: Gemini ≤ 200 istek. Aday sayısı 2 (flash-lite + hydrogen) × ≈120–130 vaka ≈ 240–260 → **200'ü aşıyor**. Seçenekler: (a) vaka başına tek model bütçesi 100: setin 100'ü ile koş; (b) bütçeyi 260'a çıkar (kalan ≈ 397 yetiyor); (c) Gemini kısmını iki güne böl (flash-lite bugün, hydrogen yarın). Önerim (b): kalan kota yetiyor, aynı vakalar iki modelde ölçülür. Karar sizin.
EVREN: 5 aday × ≈125 vaka ≈ 625 istek; vaka başına ≈ 0,7k girdi + 0,15k çıktı token → ≈ 0,5–0,6M token, 15M günlük sınırın çok altında (kalanı `/v1/quota` ile şart onayından sonra göstereceğim).

## 6. Sizden gereken (Adım B için)

1. EVREN şart metnini (`docs/olcum/evren_llm_sartlari_v1.md`) okuyup onay verip vermeyeceğiniz. Metin saklama süresini, eğitim kullanımını ve veri yerini **söylemiyor**; "korpus rızası" (`llm_corpus_consent`) belirsiz. Onay hesap düzeyinde; yalnız sentetik veri gideceği için bu görev kapsamında risk düşük, ama canlı ürün için aynı belge yetmez.
2. Altın set: seçenek 1 (≈120–130, 150 hedefi karşılanmadı notuyla) uygun mu?
3. Gemini kota: (a)/(b)/(c).
4. `gemini-4-hydrogen` erişilemezse "erişilemedi" yazıp devam edeyim mi (varsayılan: evet).

## 6b. Onaydan sonra eklenen bilgi (15 Kas 2026, kurucu kararı: şartlar v1 ONAYLANDI)

Onay kaydı: "Onay kurucunun bireysel hesabıyla, yalnız sentetik veriyle Ar-Ge ölçümü için verildi. Metin taslak; saklama/eğitim konusunda hüküm yok. Gerçek kullanıcı verisi kurumsal sözleşme ve yazılı taahhüt olmadan EVREN'e gönderilmez." (`accepted_at` 2026-11-15T15:28Z.) Ham yanıtlar: `.tmp/reports/gorev69_kartlar.json`.

| Model | Görev | Bağlam | Varsayılan maks. çıktı | response_format | thinking | Girdi | Fiyat |
|---|---|---|---|---|---|---|---|
| gemma-4-31b | chat | 262 144 | 16 384 | evet | var (kapatılabildi) | metin+görsel | 0 CR (`free_until` 2026-12-01) |
| qwen3.8-flash-next | chat | 262 144 | 16 384 | evet | var (kapatılabildi) | metin+görsel | 0 CR |
| glm-5.3 | chat | 524 288 | 16 384 | evet | var (kapatılabildi) | metin | 0 CR (FP8) |
| deepseek-v4.1-flash | chat | 1 048 576 | 65 536 | evet | var (kapatılabildi) | metin+görsel | 0 CR |
| laya | decision | 8 192 | – | hayır | yok | metin | 0 CR; `/v1/systemone` (`choice` sorusu `instructions` + `criteria` ister) |

Kota (`GET /v1/quota`): 5 dakikalık pencere 2 500 000 token, günlük 15 000 000 (kalan 15 000 000), eşzamanlı istek sınırı 32, kalan kredi 1029,9494 CR.

## 7. Kural notları

Yalnız Write ile dosya yazıldı (heredoc/sed yok). Betikler yalnız GET çağırdı; `git stash` yok; commit yok (Adım B sonunda, gerekirse sizin onayınızla). `.tmp/reports/gunluk_rapor.md` görev bitince güncellenecek.
