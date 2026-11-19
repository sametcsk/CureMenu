# Pilot sunucu ayarları (Görev 79 Adım B)

Yalnız değişken adları ve onaylı metinler; sır değerleri bu dosyaya YAZILMAZ (Railway paneline girilir).

## Mod ve sağlayıcı

| Değişken | Pilot değeri | Not |
|---|---|---|
| `APP_ENV` | `pilot` | Production kapılarının tamamı + EVREN izni + davet listesi zorunluluğu |
| `LLM_PROVIDER` | `evren` (sonra `gemini`) | EVREN kapanınca yalnız bu değişken değişir; kod değişmez |
| `EVREN_API_KEY` | (sır) | |
| `GOOGLE_API_KEY` | (sır; görüntü için ücretsiz anahtar) | Pilotta yalnız kurgu veri |
| `BETA_DAVETLI_EPOSTALAR` | diyetisyen e-postaları | Boşsa `pilot` açılmaz |
| `KAYNAK_YAYINCI_IZINLI` | `FDA` | Resmî kanıt kurulumu yalnız FDA kaynaklarını indirir. Lisans netleşince boşaltılır (boş = hepsi) |

`pilot` modunda açılış, hukuki 8 alan dolu olmadan, JWT/CORS/host/cookie/DEBUG kapıları sağlanmadan ve davet listesi boşken REDDEDİLİR. EVREN yasağı yalnız `pilot`ta kalkar; `staging`, `production`, `beta` modlarında sürer.

## Onaylı hukuki metinler (kurucu onayı, 19 Kas 2026)

`AI_TRANSFER_REGION`:

> Metin istekleri Türkiye'de barındırılan EVREN yapay zekâ ağ geçidine (evren-llmapi.ssyz.org.tr), görüntü istekleri Google'ın Gemini hizmetine (Google veri merkezleri, ABD dâhil olabilir) gönderilir. Bu bir test ortamıdır; yalnız kurgu veri girilmelidir.

`AI_TRANSFER_BASIS` (kurucu onayı: taslak olduğu gibi kullanılacak):

> Pilot yalnız kurgu veriyle çalışır; gerçek kişisel veri ve sağlık verisi girilmez. Ücretsiz Google anahtarında girdilerin Google tarafından ürün geliştirmede kullanılabileceği şartlar geçerli olabileceğinden gerçek veri yasaktır. Hukuki dayanak ve açık rıza metni avukat onayına tabidir.

Köşeli parantez içeren değer açılışı durdurur; metinlerde parantez yok (yalnız yuvarlak parantez).

## Tarif aktarımı (yalnız `verified_recipes`; kullanıcı verisi yok)

Yerelde:
`python scripts/tarif_disa_aktar.py --db-path healmenu.db --cikti .tmp/tarif_aktarim.json`

Sunucuda (dosyayı `railway` CLI ile taşıdıktan sonra; önce kuru, sonra `--apply`):
`python scripts/tarif_ice_aktar.py --db-path $RAILWAY_VOLUME_MOUNT_PATH/healmenu.db --girdi tarif_aktarim.json`
`python scripts/tarif_ice_aktar.py --db-path ... --girdi ... --apply`

Sonra `railway_pilot_plani.md` §3 adım 3-5 (kopya pasifleme, rol/porsiyon/makro göçü, mineral).
Çıktı dosyası `.gitignore`'da (`tarif_aktarim*.json`), repoya girmez. `icerik_kaynagi` olduğu gibi taşınır; arayüzde bu alan gösterilmiyor (yalnız CureBot `tarif_ara` aracı çıktısında `kaynak` olarak var).

## Bilinen sınırlar

- Pilotta `klinik_kutuphane_v2` yok (kabul); `klinik_bilgi_getir` yalnız FDA etiketleriyle cevap verir. Deterministik kural motoru etkilenmez.
- Görüntü çağrıları EVREN modunda da Google'a gider (model adı `gemini-` önekli).
- `/ready` kayıt denetimi dosya doğrulamaz (`verify_files=False`) ve Chroma sayısına bakar; yayıncı süzgeci `/ready`yi gevşetmez, bu yüzden `/ready` değişmedi.
