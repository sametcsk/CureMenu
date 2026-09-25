# Bilinen Teknik Borç

Bu dosya `handoff_context.md` §10'un ("Bilinen Borç, Riskler ve Önümüzdeki
Problemler") **ekidir**. §10 tek satırlık indekstir; burada Faz B/C (B2B
diyetisyen yolu, commit `7137a31`) sırasında bilinçli olarak açık bırakılan
maddeler ayrıntılı yazılır.

Her madde aynı üç soruyu yanıtlar: **ne**, **neden şimdi kapatılmadı**,
**hangi koşulda ele alınmalı**.

Durum: 25 Eylül 2026 · baz commit `980f91f` ("docs(handoff): statü listesini,
kapsam sayılarını ve genel eşleme kuralını gerçekle hizala") · tam paket
(`python -m pytest -q tests --ignore=tests/e2e`) ham son satırı:

```
1156 passed, 1 skipped, 31 warnings in 150.39s (0:02:30)
```

(Atlanan modül `tests/test_batch_portion_fix.py`; gerekçesi
`scripts/oneoff/rejected/fix_batch_portion_anomalies.py` başlığındadır.)

---

## 1. `consent_id` bir hamil-sırdır (ayrı `davet_token` kolonu yok)

**Ne.** KVKK rıza daveti `src/routers/dietitians.py::danisan_daveti` içinde
`uuid4` tabanlı bir `consent_id` üretir ve bunu diyetisyene döndürür.
Diyetisyen değeri kanal dışı (telefon, e-posta, WhatsApp) danışana iletir;
danışan `POST /api/me/consents/{consent_id}/accept` ile rızayı verir.
Yani `consent_id` hem **birincil anahtar** hem de **davet sırrı** olarak
çalışır — bu iki rol normalde ayrılır.

Sızıntının sınırı dar: `danisan_onami_ver(consent_id, account_id)` yalnızca
davetteki `account_id` ile **oturum açmış** kişi çağırdığında yazar. Yani
`consent_id`'yi ele geçiren bir üçüncü taraf onu tek başına kullanamaz;
kurbanın oturumu da gerekir. Kalan risk, değerin log/ekran görüntüsü/destek
kaydı yoluyla yayılması ve iptal edilememesidir — ayrı bir token olsa tek
başına döndürülebilir, `consent_id` döndürülemez.

**Neden şimdi kapatılmadı.** Ayrı kolon = şema değişikliği = yeni alembic
revizyonu (0008 zinciri) + migration parite testi. Faz B/C'nin en değerli
özelliği **sıfır şema değişikliği** ile inmesiydi: `dietitians`,
`dietitian_clients` ve `media_assets` üçü de `_FAZ0007_SEMA` içinde zaten
vardı. `consent_id` uuid4 olduğu için tahmin edilemez; v1 için kabul edilebilir
bulundu ve buraya yazıldı.

> **Gerekçe bayatladı (24 Eylül 2026).** Yukarıdaki "sıfır şema değişikliği"
> gerekçesi artık geçerli değildir: `20260921_0008` (`core_foods` +
> `verified_recipes` provenans kolonları) ve `20260922_0009`
> (`besin_detay_json`) revizyonları açıldı. Maddenin kendi yazdığı tetik
> koşulu — "zaten bir şema değişikliği yapılırken" — **gerçekleşti**; madde
> yalnızca o iki revizyonun kapsamı besin motoru olduğu için beklemektedir.

**Hangi koşulda ele alınmalı.** **Faz 3'te açılacak `0010` revizyonuna madde 2
ile birlikte girer** — tek revizyon, dört kolon:
`davet_token TEXT UNIQUE`, `davet_token_bitis_at TEXT` (bu madde) ve
`red_gerekcesi TEXT`, `red_gerekcesi_at TEXT`, `inceleyen_operator TEXT`
(madde 2).

Tetikleyen olay **belirlendi**: davet kanalı ürün içi derin link (deep link)
kanalına taşınıyor. Bu, maddenin kendi yazdığı birinci tetik koşuludur —
"davet kanalı ürün içine alınırsa … değer bir mesajlaşma sağlayıcısının
loglarına düşer". Derin link üretildiği anda `consent_id` hem birincil anahtar
hem de taşınabilir sır olmaktan çıkmalı; iptal edilebilir ve süresi dolabilen
ayrı bir `davet_token` zorunlu hale gelir.

Halen bağımsız olarak da öncelik kazandırır:

- destek ekibi rıza davetlerini görebilen bir ekran isterse.

---

## 2. Diploma reddi gerekçesi kalıcı kayda geçmiyor

**Ne.** `scripts/dietitian_verify.py --reject <id> --reason "..."` gerekçeyi
alır, operatörün ekranına basar ve `dogrulama_durumu`'nu `rejected` yapar.
Gerekçe metni **hiçbir yere yazılmaz** — `dietitians` tablosunda karşılığı
olan bir kolon yoktur. Sonuç: reddedilen diyetisyen neden reddedildiğini
sistemden öğrenemez, ikinci bir operatör ilk kararın gerekçesini göremez ve
"aynı belge iki kez reddedildi mi" sorusu yanıtsız kalır.

**Neden şimdi kapatılmadı.** Madde 1 ile aynı gerekçe: kolon eklemek şema
değişikliğidir ve Faz B/C'nin sıfır-revizyon iddiasını bozardı. Ayrıca
kapalı betada doğrulanacak diyetisyen sayısı ~10² mertebesinde ve süreci tek
bir insan yürütüyor; bugünkü ölçekte ekran çıktısı + operatörün kendi notu
yetiyor.

> **Gerekçe bayatladı (24 Eylül 2026).** Madde 1 ile aynı sebep: "Faz B/C'nin
> sıfır-revizyon iddiası" artık korunmuyor — `20260921_0008` ve
> `20260922_0009` açıldı. Bu maddenin birinci tetik koşulu ("şema değişikliği
> zaten açıldığında") da böylece **gerçekleşti**.

**Hangi koşulda ele alınmalı.** **Madde 1 ile birlikte, Faz 3'te açılacak
`0010` revizyonunda** — `red_gerekcesi TEXT`, `red_gerekcesi_at TEXT`,
`inceleyen_operator TEXT`. Tek revizyon, tek migration parite testi, tek
`_ensure_db()` yansıması; iki maddeyi ayrı revizyonlara bölmek `dietitians`
tablosunu iki kez yeniden inşa etmek demektir ve gereksizdir.

Halen bağımsız olarak da öncelik kazandırır:

- doğrulamayı birden fazla operatör yürütmeye başladığında;
- reddedilen diyetisyene ürün içinden bildirim gönderilecekse — bildirimin
  metni kayıttan üretilmek zorundadır, operatörün hafızasından değil.

---

## 3. `src/routers/media.py::_decode` istemcinin `content_type`'ını allowlist'siz kabul ediyor

**Ne.** Eski medya yükleme yolu, `data:` URL'inin başlığında **istemcinin
beyan ettiği** MIME türünü alıp doğrudan saklıyor; bir allowlist ile
karşılaştırmıyor ve baytların o türle uyuştuğunu doğrulamıyor. Bir istemci
`image/png` beyan edip başka bir yük gönderebilir; tür daha sonra okuyan
tarafın davranışını yönlendirdiği için bu bir tür-karışıklığı yüzeyidir.

**Bu, diploma yolunu etkilemez** ve bu yüzden ayrı bir bulgudur. Diploma
`src/routers/dietitians.py:167` üzerinden **sıkı** yolu kullanır —
`src/scanner.py::_validate_base64_image`: sihirli bayt kontrolü, beyan/gerçek
MIME uyumu, piksel ve boyut sınırı, `cv2` ile çözülebilirlik. Saklanan tür
istemciden değil, `_validate_base64_image`'in döndürdüğü **gerçek** türdür.

**Neden şimdi kapatılmadı.** Faz B/C'nin kapsamı B2B diyetisyen yoluydu;
`media.py` o yola hiç girmiyor. Bulgu keşif sırasında görüldü, plana "ayrı
bulgu, bu turda düzeltilmiyor" olarak yazıldı ve kapsam genişlemesini önlemek
için orada bırakıldı. Düzeltmek `frontend/`'in mevcut yükleme akışını da
doğrulamayı gerektirir.

**Hangi koşulda ele alınmalı.** `media.py`'ye herhangi bir sebeple
dokunulduğunda **aynı commit'te** — kalıcı bir TODO'ya dönüşmemeli. Bundan
bağımsız olarak, aşağıdakilerden biri olursa kendi başına öncelik kazanır:

- yüklenen medya kullanıcıya veya üçüncü tarafa **geri servis edilmeye**
  başlarsa (saklanan `content_type` o anda bir `Content-Type` başlığı olur);
- medya baytları bir LLM'e veya harici bir servise iletilirse.

Hedef durum: `_decode` da `_validate_base64_image`'i çağırsın; iki yükleme
yolu tek doğrulayıcıda buluşsun.

---

## 4. Diploma BLOB'ları veritabanında duruyor (~200 MB tavan)

**Ne.** Diploma görselleri `media_assets.data` içinde BLOB olarak saklanıyor.
Ürün sınırı diploma başına 2 MB (`MAX_DIPLOMA_BYTES`), diyetisyen başına tek
aktif kopya, beklenen diyetisyen sayısı ~10² → **üst sınır ~200 MB**. Bu,
SQLite dosyasının, yedeklerin ve yedek transfer süresinin doğrudan büyümesi
demek.

**Neden şimdi kapatılmadı.** Nesne depolamaya geçmek yeni bir bağımlılık,
yeni bir kimlik/erişim modeli (imzalı URL veya proxy okuma), yeni bir silme
yolu (KVKK hesap silme artık iki sistemi birden temizlemek zorunda) ve yeni
bir yedekleme stratejisi demek — yani **ayrı bir mimari karardır**, bir
uygulama detayı değil. Bugünkü ölçekte 200 MB SQLite için sorun değil ve
`media_assets` şeması hazırdı, sıfır revizyonla çalıştı.

**Hangi koşulda ele alınmalı.** Herhangi biri gerçekleştiğinde:

- diyetisyen sayısı 10³'e yaklaştığında (tavan ~2 GB olur);
- diploma dışındaki medya (menü/buzdolabı fotoğrafları) kalıcı saklanmaya
  başlandığında — asıl büyüme oradan gelir, diplomadan değil;
- **Postgres göçüyle birlikte** — göç sırasında BLOB'ları taşımak, göçten
  sonra taşımaktan ucuzdur (bkz. `docs/plan/postgres_data_migration_b3_plan.md`);
- yedekleme penceresi veya yedek boyutu operasyonel sınırı zorladığında.

Karar verilirken `mentor-architect` akışı işletilir: bu bir yapı kararıdır.

---

## 5. Kanarya teardown'u `healmenu.db-shm` yüzünden kırılabiliyor (flaky)

**Ne.** `tests/conftest.py:165` içindeki `_gercek_depolar_kanaryasi` oturum
sonunda gerçek `healmenu.db` ve `chroma_db/` parmak izini karşılaştırır;
değişmişse oturumu kırmızıya çevirir. Kaydedilmiş bir tam paket koşumunda
(`.tmp/reports/suite_F.txt`) kanarya **yalnızca WAL yan dosyası** değiştiği
için patladı:

```
____________ ERROR at teardown of test_kategori_filtresi_uygulanir ____________
KANARYA: testler gercek veri depolarina dokundu.
  - healmenu.db-shm
```

O koşumun ham son satırı:

```
1123 passed, 1 skipped, 31 warnings, 1 error in 241.73s (0:04:01)
```

Yani **hiçbir test başarısız olmadı**; hata yalnızca teardown'da, tek bir
dosya (`healmenu.db-shm`) için üretildi ve `healmenu.db`'nin kendisi
değişmedi. Rapor edilen test (`tests/test_verified_recipes.py::
test_kategori_filtresi_uygulanir`) yalnızca kanaryanın iliştiği son testtir,
suçlu değildir.

**Görülme sıklığı.** `.tmp/reports/` altındaki kayıtlı paket çıktılarında
**1 koşumda 1 kez**. Aynı olay iki anlatı günlüğünde (`d_sira.txt`,
`d_step_msgs.txt`) daha geçiyor ama ikisi de bu aynı koşuma atıf yapıyor —
yani bağımsız tekrar yok. 25 Eylül'de aynı paket dört kez arka arkaya
koşturuldu, dördü de temiz: `327.21s`, `211.25s`, `151.19s`, `150.39s`.

**Neden şimdi kapatılmadı.** Kök neden araştırması bilinçli olarak
yapılmadı. İki makul açıklama var ve ayırt etmek için tekrar üretilebilir bir
vaka gerekiyor: (a) kanaryanın kendi mesajının söylediği yanlış alarm —
`python run.py` veya başka bir süreç aynı anda DB'ye dokunmuştu; (b) bir
testin yalıtım zarfını atlayıp gerçek DB'yi WAL modunda açması, ki bu yalnız
`-shm`'yi tazeler, veriyi değiştirmez. (a) ise düzeltilecek bir şey yoktur;
(b) ise gerçek bir yalıtım kaçağıdır. Tek bir gözlemle ikisi arasında karar
vermek, kanaryayı gevşetme riski taşır — ve kanaryanın işi tam olarak bu
sınıfı yakalamaktır. Gevşetmek (yan dosyaları parmak izinden çıkarmak)
kolaydır ama koruma değerini düşürür.

**Hangi koşulda ele alınmalı.** Aşağıdakilerden biri olursa:

- aynı hata **ikinci kez** görülürse (o an hangi süreçlerin çalıştığı
  not edilerek) — o zaman (a)/(b) ayrımı yapılabilir;
- CI kurulup paket temiz bir makinede, `run.py` çalışmadan koşmaya
  başladığında — orada çıkarsa (b)'dir ve gerçek kaçak aranır;
- kanarya parmak izi kodu herhangi bir sebeple değiştirildiğinde, aynı
  commit'te yan dosya (`-shm`, `-wal`) politikası açıkça kararlaştırılır.

Bu madde **bir test hatası değil, bir belirsizliktir**: kaydı tutulur ki
ikinci görülüşünde "ilk defa oluyor" denmesin.
