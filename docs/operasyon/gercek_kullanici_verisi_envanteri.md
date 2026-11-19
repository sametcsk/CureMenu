# Gerçek kullanıcı verisi envanteri (salt okunur, 19 Kas 2026)

Kapsam: yerel `healmenu.db`, yedekler, Chroma, eski Render kurulumu (yalnız koddan). Bağlantılar `mode=ro`; çıktıda yalnız sayı ve tarih var. Ad, e-posta, telefon, hesap kimliği, profil içeriği ve sağlık verisi bu belgeye yazılmadı. Render'a bağlanılmadı. Ölçüm betiği oturum geçici klasöründeydi, repoya girmedi.

## 1. Yerel `healmenu.db`: hesap sayısı

| Ölçü | Sayı |
|---|---|
| Toplam hesap (`profiles`) | **45** |
| Test/sentetik görünen | **31** |
| Gerçek görünen | **14** |
| E-postası olan hesap | 0 (45'inin hepsi telefonla kayıtlı) |

**Ayırt ölçütü** (sezgisel, kesin değil): kullanıcı adında `test`, `e2e`, `sentetik`, `deneme`, `demo`, `example`, `dummy`, `fake`, `smoke`, `kesif`, `playwright`, `pytest` geçmesi, ya da telefonun `5550xxxxxx` / `0555xxxxxxx` sahte kalıbında olması. Dağılım: ad kalıbı 30, telefon kalıbı 5 (kesişim var, birleşim 31). Geri kalan 14 hesap hiçbir kalıba uymadığı için "gerçek görünen" sayıldı.

Sınırlar:
- 14, "gerçek" için **üst sınırdır**; içinde elle açılmış test hesabı olabilir. Kesin ayrım için Samet'in 14 hesabı tek tek tanıması gerekir (ben kimlik basmadım).
- 45 hesabın hepsi telefonla kayıtlı olduğundan e-posta alanı ayrım için kullanılamadı.
- Kayıt ayı dağılımı: Haziran 3, Temmuz 11, Ağustos 23, Eylül 7, Kasım 1 (2026).
- Etkinlik: 45 hesabın hepsinde `interaction_logs` kaydı var (test 31, gerçek 14). Başka tablolar: `clinical_decisions` 6 test + 6 gerçek, `saved_artifacts` 7 test + 1 gerçek, `media_assets` 1 gerçek, `user_goals` 2 test + 1 gerçek, `meal_status` 1 test. Gerçek görünen 1 hesabın **görsel/medya kaydı** var.

## 2. Rıza kaydı

`consent_records` toplam 12 satır, **yalnız 2 hesapta** (1 test görünen, 1 gerçek görünen). Her hesapta 4 tür var (hepsi `granted=1`):

| Tür | Sürüm | Hesap sayısı | İlk-son tarih |
|---|---|---|---|
| `saglik` | `riza-saglik-v1` | 2 | 2026-11-15 / 2026-11-17 |
| `yurtdisi` | `riza-yurtdisi-v1` | 2 | 2026-11-15 / 2026-11-17 |
| `aydinlatma_okundu` | `aydinlatma-v1` | 2 | 2026-11-15 / 2026-11-17 |
| `kullanim_kosullari` | `kullanim-kosullari-v1` | 2 | 2026-11-15 / 2026-11-17 |

Rıza günleri: 15 Kas 2026'da 4 satır, 17 Kas 2026'da 8 satır.

**Rıza kaydı olmayan hesap: 43** (test görünen 30, gerçek görünen 13). Yani gerçek görünen 14 hesabın 13'ünün sağlık + yurt dışı aktarım rızası yok; bu hesaplar rıza ekranından ÖNCE (Haziran-Eylül) açılmış. Bu hesapların verisi, aktarım rızası olmadan açılmış beta döneminden kalmadır. Pilot sunucusuna taşınmaması bu yüzden zorunlu.

## 3. Hesap silme akışı

Kaynak: `src/routers/privacy.py:161-204` (`DELETE /api/account`), `src/db/privacy.py:337-495` (`delete_account_relational_db`).

Ne yapıyor: oturumlu kullanıcı + **kendi şifresi** (`sifreyi_dogrula`) ister; Chroma kullanıcı hafızasını siler (hata verirse 503, hiçbir şey silinmez); ilişkisel + analitik + LLM-kullanım kayıtlarını **tek SQLite işleminde** siler (yarım silinmiş hesap olmaz, D-016); çerezleri temizler. Silinen tablolar: etkileşimler, klinik kararlar ve olayları, günlük makrolar, diyetisyen bağlantıları, saklanan çıktılar, medya, hedefler, öğün durumu, abonelik, kota, bütçe tabloları, `consent_records`, geri bildirim, şifre sıfırlama, `profiles`, `analytics_events`, `llm_usage`. Gözden geçirilen kişi anahtarlı tabloların tamamı kapsanıyor (yerel DB'de silme akışında olmayan kişi anahtarlı tablo bulunmadı).

**Toplu ve kayıtlı silme için kullanılabilir mi: HAYIR, olduğu gibi değil.**
1. Hesap sahibinin **şifresi ve oturumu** gerekir; yönetici ya da betik yolu yok. 45 hesabın şifresi bilinmeden bu uç kullanılamaz.
2. Hız sınırı **saat başına 3** (`privacy.py:162`).
3. İşlev (`delete_account_relational_db`) telefonla çağrılıyor; e-postasız hesapta sorun yok (45'i telefonlu) ama toplu çağıran bir betik yok. Betik gerekir (yeni dosya, `mentor-architect`).
4. **Silme kaydı tutulmuyor.** Yanıt gövdesinde silinen satır sayıları dönüyor (`deleted`), ama hiçbir tabloya ya da log dosyasına "şu tarihte silindi" yazılmıyor. Başarıda log yok (`log_failure` yalnız hata için). Yani "kim, ne zaman, kaç satır" ispatı bugün yok. Zero-PHI kuralına uyan çözüm: yalnız tarih + sayı + takma hesap kimliği (HMAC) içeren bir silme defteri tablosu (Alembic parite kuralı gerekir).
5. **Yedekler ve Chroma yedekleri silmeden etkilenmez** (aşağıda, madde 4).
6. İşlem tamamen geri alınamaz.

## 4. Bu veri başka nerede var

Kişi verisi içeren konumlar (yerel makine; hepsi `.gitignore`'da):

| Konum | İçerik (sayı) | Not |
|---|---|---|
| `healmenu.db` (+ `-wal`, `-shm`) | 45 profil, 12 rıza, 800 etkileşim kaydı | Ana kaynak |
| `.tmp/backups/backup_verified_recipes_*.db` | **19 dosya**, her birinde 45 profil, 12 rıza, 800 etkileşim, 146 tarif | Adı "tarif yedeği" ama **tam DB kopyası**; toplam `.tmp/backups` 520 MB. Tarif göçü öncesi alınmış. Silmeden etkilenmez |
| `chroma_db/` (184 MB) | `kullanici_hafizasi` **45 kayıt**; klinik koleksiyonlar (kullanıcı verisi değil) | Silme akışı bu koleksiyonu temizler |
| `.tmp/backups/chroma_db_20261119/` | `kullanici_hafizasi` 45 kayıt (183 MB) | Yedek |
| `.tmp/backups/chroma_kullanici_hafizasi_20261119_095917/` | `kullanici_hafizasi` 45 kayıt (183 MB) | Yedek |
| `.tmp/g72/sentetik.db` | 2 profil, 11 rıza | Adı sentetik; doğrulanmadı |
| `.tmp/g72/olcum_gomme_once/db.sqlite`, `olcum_gomme_sonra/db.sqlite` | 1 profil, 4 rıza (her biri) | Ölçüm; sentetik olduğu varsayılıyor |
| `.tmp/kesif67/kesif.db` | 1 profil, 9 rıza | Keşif testi |
| `.tmp/smoke62/ilk_deneme/smoke.db` | 1 profil, 3 rıza | Duman testi |
| `.tmp/smoke62/smoke.db`, `.tmp/smoke64/smoke.db`, `smoke_2.db`, `.tmp/healthcheck-ready-final/healthcheck.db` | 0 profil | Boş |

Ek kontroller:
- **Log dosyası yok**: `src/logger.py` dosyaya yazmıyor; uygulama günlüğü yalnız standart çıktıya gidiyor, yerelde `*.log` bulunmadı. (Zero-PHI telemetri kuralı kalıcı log tutmuyor.)
- `data/migration_backups/pre0012_verified_recipes.json`: yalnız tarif, kişi verisi yok.
- `outputs/`: sunum/panel belgeleri; kişi verisi taranmadı (içerik okunmadı), kayıt dışı kopya olma ihtimali var.
- `.tmp/catalog.py.bak`, `.tmp/healthcheck*/chroma/`: kullanıcı verisi içermiyor/boş (yalnız `.tmp/healthcheck-ready-final/healthcheck.db` doğrulandı; Chroma dizinleri açılmadı).
- Git geçmişi: `*.db` ve `chroma_db/` ignore'da; commit edilmiş kişi verisi **aranmadı** (bu envanterin kapsamı dışında; istenirse ayrı bakılır).
- Uygulama içi günlük DB yedeği (`CUREMENU_DB_BACKUP_SCHEDULER`, `retention.py:40`): son **7 gün** tutulur; yerelde zamanlayıcı çalışmadığı için `backups/` klasörü boş. Sunucuda aynı volume'da kalır.

## 5. Eski Render kurulumu (yalnız `render.yaml`'dan)

- Servis: `curemenu-samet-closed-beta`, tür `web`, `runtime: python`, plan `standard`, bölge **Frankfurt**, `branch: main`, `autoDeployTrigger: off`, 1 örnek.
- Volume: `curemenu-beta-data`, bağlanma yolu `/var/data`, **1 GB**.
- Veri yolları: `CUREMENU_DB_PATH=/var/data/healmenu.db`, `CHROMA_PERSIST_DIR=/var/data/chroma_db`; günlük yedek `/var/data/backups` (7 gün).
- Ortam: `APP_ENV=staging`, `BETA_DAVETLI_EPOSTALAR` (davet listesi), hukuki alanlar (`sync: false`), günlük LLM tavanı 2.0 USD.
- Sağlayıcı: Gemini (staging'de EVREN yasak).

**Bu veriler orada da var mı: koddan kanıtlanamaz.**
- Yerel DB ile Render DB ayrı dosyalardır; `render.yaml` hiçbir veri taşımaz. Repoda "yerel veriyi Render'a kopyalama" betiği ya da kaydı bulunmadı.
- Render canlı DB sayım sonucu (`docs/operasyon/render_kullanici_sayimi.md` komutu) **hiçbir yerde kayıtlı değil**; günlük raporda yalnız "Render sayımı ön şartı kaldırıldı" notu var. Yani Render'da gerçek kullanıcı verisi olup olmadığı bilinmiyor. Beta kayıtları o sunucuya yapıldıysa orada olur; yerel DB'deki 45 hesabın hangisinin Render'da olduğu da bilinmiyor.
- Render'da da: günlük yedekler (7 gün) ve Chroma `kullanici_hafizasi` aynı volume'da durur.

## Özet ve açık kararlar (Samet'e)

1. Yerelde 45 hesap, 14'ü gerçek görünüyor; 13'ünün rızası yok. Bu verinin pilota **girmemesi** ve ne yapılacağı (silme, saklama) kararı sizde. Hukuki saklama/silme süresi avukat sorusu.
2. Verinin 19 tam DB yedeğinde ve 2 Chroma yedeğinde kopyası var (toplam yaklaşık 900 MB). Silme akışı bunlara dokunmaz; ayrıca silinmeleri gerekir.
3. Toplu + kayıtlı silme için betik ve silme defteri tablosu yok (yeni dosya + Alembic; `mentor-architect` diyagramı gerekir). İster misiniz?
4. Render canlı DB sayımını sizin koşmanız gerekir (komut `render_kullanici_sayimi.md`'de); ben bağlanmadım.
