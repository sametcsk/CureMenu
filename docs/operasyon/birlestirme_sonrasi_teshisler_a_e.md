# Birleştirme sonrası teşhisler (a, c, d, e) — 19 Kas 2026

**Güncelleme (kararlar sonrası, aynı gün):**
- (a) Toplamlar da düzeltildi: `yaklasik_mi` gerçek kayıt biçimine bakıyor (`besin_kaynagi`), `planlanan_kalan.yaklasik` ve haftalık `yaklasik` eklendi. Gün toplamı zaten OR ile doğruydu. Market/plan düğümlerinde tarif kalorisi dışarı verilmiyor. Birleşti.
- (c) `scripts/kopya_tarif_pasifle.py` (kuru varsayılan, `--apply`, tekrar çalıştırılabilir). Yerelde yalnız kuru koşuldu (5 tarif pasifleşecek), `--apply` koşulmadı.
- (d) (i) `klinik_bilgi_getir` hatada `kanit_alinamadi=True` + `hata_turu` döner, çağıranlar (`ilac_etkilesim`, `nodes`) "eşleşme yok"tan ayrı mesaj verir. (ii) kök neden `hnsw:sync_threshold`; düzeltme + yeniden kurulum yapıldı. Ayrıntı ve sunucu adımı: `sunucu_tarif_goc_kurulumu.md`. Düzeltme sonrası kopyada `O V O`, `V O V O`, `O V O V O` dizileri ve `klinik_bilgi_getir` çağrıları hatasız.
- (e) Validator uygulandı. K vitamini ve balık yağı geçiyor. **Lityum + kafein geçmiyor ve onaysız kalıyor** (form satırı tuzsuz diyet sorusu; kafein cevap metninde): kurucu kararı bekliyor.

(b) ayrı belgede: `docs/operasyon/sunucu_tarif_goc_kurulumu.md`.

## a) llm_estimate tarif sayıları nasıl gösteriliyordu

Doğrulandı: sayı kesin gibi çıkıyordu.
- `src/verified_recipes.py` `_yaklasik_mi` yalnız `usda_partial_v1`'e bakıyordu; `llm_estimate` için `yaklasik=False`, `sayilar_acik=True` idi.
- Sızan tüketiciler: plan hücresi detayı (`src/routers/profile.py:680` → `weekly-plan-manager.js:436` "~" koymuyor), CureBot v2 `tarif_ara.py:36`.
- Zaten doğru olanlar: `food_search.py:242`, `budget/durum.py:91`.
- Yerel DB: `llm_estimate` 109 tarif, bunların 91'inde kalori dolu (18'inde yok); `usda_sr_legacy_v1` 37.
- Düzeltme (kırmızı test önce): `tests/test_llm_yaklasik_etiketi.py`, `_yaklasik_mi` kökte `llm_estimate` + kalori dolu → `True`. Dal `fix/llm-yaklasik-etiketi` (commit `9c4cb12`), tam paket `5916 passed, 57 skipped, 1 xfailed`. main'e MERGE EDİLMEDİ.
- Davranış değişikliği (onay iste): `src/curebot_tools.py:224` USDA olmayan `yaklasik` sayıyı "~N kcal" gösterir; `llm_estimate` kalorisi CureBot tarif listesinde artık "kalori hesaplanamadı" yerine "~N kcal" çıkar. Talimat ("her tüketicide yaklaşık etiketiyle") buna uyar; eski sıkı davranış (LLM sayısı hiç gösterme) tercih edilirse `curebot_tools.py`'ye `llm_estimate` dalı eklenir.

## c) Aynı adlı tarif çiftleri (yerel DB, 146 tarif)

Birebir kopya (malzeme listesi eşit) — 5 çift:

| Ad | Kimlikler | Not | Öneri |
|---|---|---|---|
| Fit Limon Topları | `tiktok_7593790492081458439` / `tiktok_7686154993098968328` | hazırlanış metni farklı | eski kimliği tut, hazırlanış metinlerini gözden geçir |
| Banana Bread Balls | `…7634623094761524487` / `…7685799764574620946` | her şey eşit | eski kimliği tut |
| Ton Balıklı Quark Salatası | `…7630895198893083911` (ana yemek) / `…7685427646313827592` (salata) | kategori farklı; `ogun_rolu_ve_porsiyon_plani.md:45` ikisini de anıyor | kategoriyi öğün rolü kararıyla belirle, sonra tek kalsın |
| 10 Dakikada Fırında Lahmacun | `…7617562213888314642` / `…7685047703444770066` | kalori NULL, her şey eşit | eski kimliği tut |
| Kuru Kayısılı Sütlü Karışım | `…7600841304943168776` / `…7684677186271317255` | hazırlanış farklı | eski kimliği tut |

Eski kimlik önerisi gerekçesi: sunucuda kayıtlı plan/öğün durumları eski kimliğe bağlı olma ihtimali yüksek (bu DB'de başka tabloda `recipe_id` referansı bulunmadı, sunucu doğrulanamadı). Silmeden önce `aktif=0` yapmak güvenli yol.

Adı aynı ama farklı tarif (kopya DEĞİL) — 3 çift, birleştirme önerilmez: Tavuk Wrap (590/540 kcal, 10/8 malzeme), Protein Bar (llm 112 / USDA 214), Fit Japon Cheesecake (kalori NULL / 309).
Talimattaki "5" yalnız birebir kopyalara uyuyor.

## d) Chroma `InternalError` teşhisi

Yeniden üretildi (gerçek DB'nin kopyasında, ham `chromadb`, langchain olmadan): hata `Error creating hnsw segment reader: Nothing found on disk`.

Koşul (kopyada ölçüldü): `clinical_official_evidence_v1` sorgusu, aynı süreçte `klinik_kutuphane_v2` sorgusundan SONRA tekrar edildiğinde düşer.
- `O V O` → 3. çağrı HATA; `V O V O` → 4. HATA; `V O O` ok; `V V O O` ok; `O O O` ok; `O K O` ok; `O L O` (L = eski `klinik_kutuphane`) ok.
- Yani ilk sorgu çalışır, aradan v2 geçince official'ın ikinci sorgusu düşer.

Veri tarafı bulgusu: `clinical_official_evidence_v1` (395 satır) ve `kullanici_hafizasi` (45) HNSW dizinlerinde `index_metadata.pickle` YOK, `link_lists.bin` 0 bayt, `data_level0.bin` yalnız 167600 bayt (başlangıç boyutu). Vektörler sqlite'ta var ama HNSW dizini diske hiç yazılmamış. Kopyada sağlıklı olanlar (`klinik_kutuphane`, `_v2`) pickle'a sahip.
Bu, ikinci okuyucu oluşturmada "diskte bir şey yok" sonucuyla uyumlu; neden v2 sorgusunun official okuyucusunu düşürdüğünü (önbellek çıkarma mı, başka mı) çözmedim, o kısım hipotez.

Kod yeri: `src/memory.py:271-286` iki `Chroma` örneği (`_klinik_db`, `_official_klinik_db`) arka arkaya sorgulanır; `:289-296` önce v2, sonra official `similarity_search_with_score`. Hata `src/memory.py:333-335`'te `except Exception` ile yutulur: `log_failure(...)` + `ClinicalEvidence("")` döner. Sonuç: ilk istekten sonra klinik kanıt sessizce BOŞ gelir (fail-closed, ama kanıtsız). Üretimde `readiness.py:87-88` ayrı istemci olduğu için sağlık kontrolü bunu yakalamaz.

Kopya yolu: `C:\Users\samet\AppData\Local\Temp\claude\9fd18f1cb67400d1\b5c9a1d3-5bc1-4ef7-b7a2-6b19003d681f\scratchpad\chroma_kopya` (betikler aynı klasörde `chroma_*.py`). Gerçek `chroma_db` değişmedi.

## e) Kaynaksız 3 kural için `source_id` önerisi

Doğrulandı: `scripts/sync_clinical_evidence.py:69-76` bu 3 kural için `unknown source_id` döndürür (çıktı: 3 sorun). Üçü `evidence_class: expert_form`; metinleri etiketin konuyu içermediğini kendileri söylüyor ("FDA Coumadin etiketinde balık yağı geçmez", "etiket sayfası bağlanmadı", "lityum etiketi sayfa referansı kaydedilmedi").

Öneri: `warfarin_fda` / `lithium_fda`'ya BAĞLAMAYIN. Kural sayfası etiket `included_pages` (6,13,16 / 18,20) içinde olmadığı için hem doğrulama yine düşer hem de etiket kanıtı yokken var gibi görünür.
Doğru kaynak uzman formudur:

| Kural | Kaynak (`uzman_onaylari` anahtarı) | Dosya | sha256 |
|---|---|---|---|
| `warfarin-vitamin-k-supplement:v1` (madde 11) | `husna_2026-10-30` | `data/klinik_onay/husna_2026-10-30.xlsx` | `B890A40E…E4413A` |
| `warfarin-fish-oil:v1` (madde 12) | `husna_2026-10-30` | aynı | aynı |
| `lithium-caffeine-intake:v1` (madde 3, sayfa 1 satır 4) | `husna_toplu_2026-11-08` | `data/klinik_onay/husna_toplu_2026-11-08.xlsx` | `7587E1F8…9C3C13` |

Şema sorunu: `sources` girdileri PDF şemalı (`filename`, `url`, `included_pages`), kural da `pages` ister. Formlar xlsx. Önerilen yol: `validate_registry_structure`'da `evidence_class == "expert_form"` kuralları, `source_id` yerine `uzman_formu.onay_kaynagi` ile `uzman_onaylari` içinde doğrulansın (sayfa denetimi atlanır). Değişen: `scripts/sync_clinical_evidence.py` (kapı dışı) + üç kuralın doğrulanabilir alanı (zaten var, `uzman_formu.onay_kaynagi`). `data/clinical_evidence_registry.json` değişmez, dolayısıyla veri kapısı gerekmez.
Alternatif: kayda `sources`'a xlsx girdisi eklemek (kapı + şema genişletme); önermiyorum.
Kapı gerektiren tek durum: kayıt dosyasına yazmak. Onayını bekliyorum.
