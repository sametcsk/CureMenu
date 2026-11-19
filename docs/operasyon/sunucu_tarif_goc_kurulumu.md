# Tarif göçü ve klinik RAG: sunucuda tekrarlama adımları

Durum: teşhis belgesi (19 Kas 2026). Betik bağımlılıkları koddan okundu; sunucuda (Render) koşulmadı.

## Doğrulanan sıra

| # | Komut | Ne yapar | Bayraklar |
|---|---|---|---|
| 0 | `python -m alembic upgrade head` | Şema. `scripts/bootstrap_staging.py` açılışta kendisi yapar. | — |
| 1 | `python scripts/tarif_rol_ve_porsiyon_hazirla.py` (önce kuru) | 9 tarifin `kategori`/`porsiyon` alanını düzeltir. | `--apply` yazar (önce `create_db_backup`), `--db-path <yol>` |
| 2 | (1'in içinde) `run_backfill(only_complete=True, include_approx=True)` | TÜM tarifler için USDA kalori/makro göçü. | `--apply` ile birlikte çalışır, ayrı komut gerekmez |
| 3 | `python scripts/backfill_recipe_minerals.py --db <yol> --apply` | K/P/Na (varsayılan kuru çalıştırma; rapor CSV). | `--db` zorunlu, `--rapor`, `--apply` |
| 4 | `python scripts/sync_clinical_evidence.py --rebuild` | Kayıt doğrulama + PDF hash/sayfa denetimi + Chroma `clinical_official_evidence_v1` yeniden kurulum. | `--download`, `--check-only`, `--rebuild` |

Önerilen sıranın iki farkı (koddan doğrulandı):

1. **`backfill_recipe_macros --apply --only-complete --include-approx` ayrı koşulmaz.** `tarif_rol_ve_porsiyon_hazirla.py --apply` aynı bayraklarla `run_backfill` çağırır (`scripts/tarif_rol_ve_porsiyon_hazirla.py:173-180`). Ayrıca koşmak gereksiz. Betik yalnız kendi 9 tarifini değil, tüm tarifleri göçürür.
2. **`ingest_rag ... --rebuild` ayrı koşulmaz.** `sync_clinical_evidence.py --rebuild` içeride `build_collection(rebuild=True)` çağırır (`scripts/sync_clinical_evidence.py:228-236`).

Porsiyon adımı makro/mineralden ÖNCE gelmeli: ikisi de porsiyon başına hesaplar.
Sıra: porsiyon → makro (1+2 aynı komut) → mineral → klinik RAG. RAG adımı tariflere bağlı değil, sona ya da başa alınabilir.

## Kopya tarifler (5 çift): `scripts/kopya_tarif_pasifle.py`

Silme yok; yalnız `aktif=0`. Varsayılan kuru çalıştırma, `--apply` önce DB yedeği alır (`.tmp/backups/`), sonra yazar. Tekrar çalıştırılabilir (zaten kapalı olan atlanır, değişecek bir şey yoksa yedek de alınmaz). Korunacak nüsha DB'de yoksa kopya kapatılmaz.

```
python scripts/kopya_tarif_pasifle.py --db-path <yol>            # kuru: neyin kapanacağını yazar
python scripts/kopya_tarif_pasifle.py --db-path <yol> --apply
```

Sıra: 1. adımdan (porsiyon/rol) ÖNCE koşulabilir; bağımsızdır. Geri alma: `UPDATE verified_recipes SET aktif = 1 WHERE recipe_id = '<id>'`.
Korunanlar: eski kimlik; Quark'ta `tiktok_7685427646313827592` (salata). Kapanacaklar: `tiktok_7686154993098968328`, `tiktok_7685799764574620946`, `tiktok_7630895198893083911`, `tiktok_7685047703444770066`, `tiktok_7684677186271317255`.

## Kayıt doğrulaması (engel kalktı)

`validate_registry_with_warnings` her kuraldan `source_id` ister; `expert_form` kuralları uzman formu kaydıyla doğrulanır (uzman_onaylari kaydı + `data/klinik_onay/*.xlsx` dosyası + sha256).
- `warfarin-vitamin-k-supplement:v1` (form madde 11) ve `warfarin-fish-oil:v1` (madde 12): formda adıyla var, `approved`, geçiyor.
- `lithium-caffeine-intake:v1`: `pending`, kayıtta KALIR; sorunları hata değil UYARI olur (`sync` stderr'e `UYARI:` basar, raporda `warnings`). Kafein yalnız "tuzsuz diyet" satırının cevap metninde geçiyor, ayrı madde olarak sorulmadı; Hüsna sorusu `docs/klinik/husna_sorular_2.md` madde 20.
- Fail-closed: `approved` (ya da durumu belirsiz) bir kuralın kaynağı/formu/hash'i geçersizse `sync_evidence` `failed` olur, yeniden kurulum başlamaz ve `bootstrap_staging` servisi açmaz.
Gerçek kayıtta sonuç: 0 hata, 1 uyarı.

## Chroma HNSW (düzeltildi, yeniden kurulum gerekir)

Kök neden: Chroma HNSW dizinini yalnız her `hnsw:sync_threshold` (varsayılan 1000) yeni vektörde diske yazar. 395 parçalık `clinical_official_evidence_v1` diskte yalnız başlangıç başlığıyla kalmıştı (`index_metadata.pickle` yok). `src/ingest_rag.py` artık koleksiyonu `hnsw:sync_threshold=2` ile kurar (1 geçersiz). Düzeltme yalnız YENİDEN KURULAN koleksiyonu etkiler:

```
python -m src.ingest_rag <PDF klasörü> --collection clinical_official_evidence_v1 --rebuild --registry data/clinical_evidence_registry.json
```

- Yerelde yapıldı (yedek `.tmp/backups/chroma_db_20261119`).
- Sunucuda: bootstrap koleksiyon doluyken yeniden kurmaz (`count() > 0`). Mevcut sunucu koleksiyonu için yukarıdaki komut (ya da `sync_clinical_evidence.py --rebuild`) elle koşulmalı (PDF'ler `/var/data/official_evidence` altında).
- `kullanici_hafizasi` (kaynağı başka yerde olmayan kullanıcı hafızası) aynı durumdaydı. Yeniden kurulum yerinde, vektörler aynen taşınarak (yeniden gömme yok) yapılır: **uygulama sunucusu kapalıyken**
  ```
  python scripts/chroma_hnsw_kalici_yap.py --koleksiyon kullanici_hafizasi --persist-dir /var/data/chroma_db           # kuru
  python scripts/chroma_hnsw_kalici_yap.py --koleksiyon kullanici_hafizasi --persist-dir /var/data/chroma_db --apply
  ```
  Tüm Chroma dizinini yedekler (`.tmp/backups/chroma_kullanici_hafizasi_<zaman>`; hesap verisi içerir, repo dışında tut/sil), tekrar çalıştırılabilir (eşik zaten ayarlıysa no-op). `src/memory.py` artık yeni kurulumda koleksiyonu eşikle açar. Yerelde uygulandı (45 kayıt korundu).

## Sunucu davranışı (bilmen gerekenler)

- Bootstrap RAG'i yalnız koleksiyon BOŞSA kurar (`_official_evidence_is_ready`: `count() > 0` ise atlar). Mevcut sunucuda yeni TEMD kaynakları otomatik girmez; `sync_clinical_evidence.py --rebuild` elle koşulmalı (disk: `/var/data`, `CHROMA_PERSIST_DIR=/var/data/chroma_db`).
- Bootstrap PDF'leri `/var/data/official_evidence` altına `download=True` ile kayıttaki `url`'den indirir ve `sha256` doğrular; PDF'leri sunucuya elle taşımak gerekmez. Yerel kopyalar `data/rag_candidates/official/` altındadır ve `.gitignore`'dadır (`data/rag_candidates/`). Hash farkı kapalı başarısız olur.
- 5 TEMD PDF'i (`temd_*`) yerelde var; sunucuya taşıma yolu = kayıttaki TEMD URL'si.
- **Lisans/telif: doğrulanamadı.** Kayıtta ve raporlarda lisans ya da yeniden dağıtım alanı yok. TEMD kılavuzları üçüncü taraf yayın; metin parçaları sunucudaki Chroma'ya yazılıyor. Kurucu kararı gerekir (kullanım izni yazılı alınmış mı?). Bu belge bu konuda bir şey iddia etmez.
- **Sunucudaki 146 tarifin kaynağı doğrulanamadı.** Tarifleri yükleyen bir tohum betiği/alembic verisi bulunamadı (`alembic/versions/*0004*`, `*0008*` tarif içeriyor olabilir; bakılmadı). Yerel tarifler `scripts/tiktok_recipe_harvester.py` ile yerel DB'ye girmiş. Sunucu DB'sinde 146 tarif yoksa 1-3. adımların etkisi yoktur. Önce sunucuda `SELECT besin_kaynagi, COUNT(*) FROM verified_recipes GROUP BY 1` ile doğrula (yerel: `llm_estimate` 109, `usda_sr_legacy_v1` 37).

## Güvenlik notu

Koşulardan önce DB yedeği (`create_db_backup` `--apply` ile otomatik alır; mineral betiği için elle yedek al).
Kuru çalıştırma sonuçlarını göçten önce karşılaştır (`gevşeme=0` doğrulaması için `tests/test_eslestirici_gevseme_yok.py` + güvenlik kapısı).
