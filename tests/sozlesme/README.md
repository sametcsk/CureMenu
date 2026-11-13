# Öneri sözleşmesi — silinen test ↔ koruyan test eşlemesi

Görev 29 (ürün değişmezi: kullanıcı sayı girmez) birçok HTTP testini sildi; Görev 30-0/30-0c bunların güvenlik
amacını uygulamadan bağımsız **sözleşme** testlerine taşıdı (`test_oneri_guvenlik.py`). Yeni öneri sağlayıcı
(Görev 30 v2 aracı) `SAGLAYICILAR`'a eklenince tüm maddeler ona da uygulanır. Kaynak liste: `.tmp/reports/gunluk_rapor.md` → "Görev 29-1..4".

Durum: **tam** = amaç bir sözleşme/başka testle korunuyor; **tam (özellik kalktı)** = korunan özellik üründen kalktı,
kalktığını kanıtlayan test var; **kısmi** = yalnız güvenlik özü korunuyor, görsel/sunum kısmı değil.
Kalıcı kural: `-p no:logging` ile pytest koşma (caplog fixture'ları kırılır, sahte ERROR üretir).

Sözleşme maddeleri: a alerji/Kaçın · b ilaç avoid · c taslak/bilinmeyen ilaç · d hipoglisemi vetosu · e porsiyon 0,70–1,00 + telafi yok ·
f bilinmeyen değer · g onaysız yazma yok · h kullanıcıdan sayı istenmez · i onay akışı · j KBH (j2: böbrek profilinde besin kartı KISIT_YOK vermez) · k duyarlılık (mutasyon) · m hedef izolasyonu.

## test_budget_api.py (15)

| Silinen test | Neyi koruyordu | Koruyan test | Durum |
|---|---|---|---|
| test_kbh_kalori_hedefi_yok_sodyum_siniri_var_ve_onizleme_yalniz_bilgi | KBH'de kalori hedefi yok → yalnız bilgi | j `test_j_kalori_hedefi_yoksa_yalniz_bilgi`; `test_budget_engine::test_kbh_kalori_belirlenmedi_sodyum_siniri_var_potasyum_sinir_belirlenmedi` | tam |
| test_onizleme_plani_degistirmez_onayla_porsiyon_kuculur_bir_kez_uygulanir | önizleme yazmaz; onayda porsiyon küçülür; ikinci uygulama reddi | g `test_g_oneri_onaysiz_plana_porsiyona_kaleme_yazmaz`; i `test_i_onay_porsiyonu_kucultur_kalemi_ekler_ve_bir_kez_uygulanir` | tam |
| test_suresi_dolan_oneri_reddedilir | süresi dolan öneri uygulanmaz | i `test_i_suresi_dolan_oneri_uygulanmaz` | tam |
| test_baska_hesabin_onerisi_uygulanamaz | hesaplar arası izolasyon | i `test_i_baska_hesabin_onerisi_uygulanamaz` | tam |
| test_plan_degisirse_oneri_gecersiz | plan değişince eski öneri geçersiz | i `test_i_plan_degisirse_oneri_gecersiz` | tam |
| test_asim_ertesi_gun_hedefini_degistirmez | telafi/kısıtlama yok | e `test_e_cok_buyuk_asimda_oran_dusurulmez_telafi_yok`; i `test_i_asim_ertesi_gun_hedefini_degistirmez` | tam |
| test_hafif_yemek_onerilir_onayla_plan_degisir | daha hafif yemek önerilir, onayla plan değişir | i `test_i_onay_yemegi_degistirir_plan_yeni_yemegi_icerir`; a `test_a_kontrol_alerjisiz_profilde_ayni_adaylar_onerilir` | tam |
| test_ilac_kuralina_takilan_yemek_asla_onerilmez | statin+greyfurt adayı elenir | b `test_b_ilac_avoid_kuralina_takilan_yemek_onerilmez[atorvastatin]` (+ linezolid/takrolimus/siklosporin, bira) | tam |
| test_guvenlik_kontrolu_kapatilirsa_greyfurtlu_yemek_onerilir_mutasyon | test gerçek bir kapıyı ölçüyor (duyarlılık) | k `test_k_denetim_kapaliyken_ilac_kuralina_takilan_yemek_onerilir` | tam |
| test_onizleme_sonrasi_alerji_eklenirse_kalem_yazilmaz | uygulama anında güncel profille yeniden denetim | i `test_i_onizleme_sonrasi_alerji_eklenirse_uygulama_yeniden_denetler` | tam |
| test_onizleme_sonrasi_ogun_isaretlenirse_porsiyon_onerisi_gecersiz | hedef öğün işaretlenince öneri geçersiz | i `test_i_ogun_isaretlenirse_porsiyon_onerisi_gecersiz` | tam |
| test_hipoglisemi_riskli_ilacli_diyabette_oneri_yalniz_bilgi | insülin/sülfonilüre → küçültme yok | d `test_d_diyabet_hipoglisemi_ilacinda_kucultme_ve_hafifletme_yok` (+ kontrol) | tam |
| test_aliskanlik_onaysiz_kaydedilmez_onayla_kaydolur_ve_gune_yerlesir | alışkanlık onay akışı | alışkanlık özelliği kalktı: `test_elle_giris_yok_29::test_kaldirilan_uclar_410`, `::test_eski_aliskanlik_kayitlari_butce_hesabina_girmez` | tam (özellik kalktı) |
| test_statin_profili_greyfurt_aliskanligi_yerlestirilmez_kural_id_doner | statin+greyfurt alışkanlığı reddi | kural özü: b atorvastatin (aday) + `test_b_caution_kalemi_engellenmez_ama_uyari_tasir`; alışkanlık kalktı (yukarıdaki iki test) | tam (özellik kalktı) |
| test_sonradan_eklenen_ilac_eski_aliskanligi_gunden_cikarir | profil değişince eski kayıt günden çıkar | alışkanlık kalktı; eşdeğer güvenlik: i `test_i_onizleme_sonrasi_alerji_eklenirse_...` | tam (özellik kalktı) |

## test_budget_mineraller.py (4), test_standart_yemek_arama.py (2), test_budget_tarih_aciklama.py (1)

| Silinen test | Neyi koruyordu | Koruyan test | Durum |
|---|---|---|---|
| test_arama_sonucundan_secilen_kalem_usda_degerleriyle_ve_kaynakla_yazilir | yazılan kalem değeri + kaynağı taşır | i `test_i_yazilan_kalem_kaynagini_tasir_bilinmeyen_mineral_sifir_olmaz`; `test_curebot_v2_araclar::test_butce_ekle_onizle_hicbir_tabloya_yazmaz` | tam |
| test_serbest_giris_potasyum_bilinmiyor | bilinmeyen potasyum 0 olmaz | i `test_i_yazilan_kalem_...` (potasyum None kalır); giriş ucu kalktı `test_elle_giris_yok_29` | tam |
| test_sahte_ya_da_bozuk_ref_422 | sahte/bozuk besin ref'i reddi | `test_food_search::test_ref_sunucuda_yeniden_cozulur_sahte_ref_reddedilir`, `::test_bozuk_ve_kurcalanmis_ref_none_doner_500_degil` (ref_coz fail-closed) | tam |
| test_kbh_potasyum_siniri_yok_ama_tuketim_takip_edilir | KBH potasyum sınırı yok, tüketim izlenir | `test_budget_engine::test_kbh_...potasyum_sinir_belirlenmedi`; E2E `test_butce_ui_dom::test_kbh_potasyum_tuketimi_varken_sinir_belirlenmedi_yazar`; j | tam |
| test_butce_taslak_ref_ile_kalem_eklenemez_onayli_eklenir | taslak yemek ref'i sayı vermez | `test_standart_yemek_arama::test_taslak_yemekler_gorunmez_sayi_donmez_hepsi`, `::test_profilsiz_snapshot_yoksa_onayli_bile_gosterilmez_ref_coz_fail_closed` | tam |
| test_butce_alt_sinir_standart_yemek_degerleri_bilinmiyor_girer | bilinmeyen malzeme → alt sınır/bilinmiyor | f `test_f_bilinmeyen_sodyum_alt_sinir_isaretlenir_sifir_sayilmaz`; `test_standart_yemek_arama::test_cozulemeyen_malzemede_yaklasik_alt_sinir_ya_da_bilinmiyor` | tam |
| test_alisklik_reddinde_okunur_kural_aciklamasi_gelir | red nedeni okunur metin | alışkanlık kalktı; kalem için b `test_b_engellenen_kalemde_neden_metni_gorunur_deger_uydurulmaz` | kısmi (alışkanlık metni kalktı; kalem metni korunuyor) |

## test_macro_cift_sayim.py (9) — POST /api/macros/entry engel mantığı

Hepsi giriş ucuna aitti; uç 410 (`test_elle_giris_yok_29::test_kaldirilan_uclar_410`, `::test_410_uclari_dondurulmus_oneri_koduna_hic_ulasmaz`).
Çift sayım artık yapısal olarak imkânsız (tek takip yolu: plandaki öğün → "yedim"); kalan `test_macro_cift_sayim.py` testleri DB düzeyini korur.

| Silinen test | Durum |
|---|---|
| test_plan_yedim_iken_ayni_ogun_takip_kaydi_409 | tam (özellik kalktı) |
| test_ek_true_kabul_edilir_ve_toplamda_sayilir | tam (özellik kalktı) |
| test_farkli_ogun_serbest | tam (özellik kalktı) |
| test_ara_ogun_herhangi_snack_yedim_ise_409 | tam (özellik kalktı) |
| test_plan_yoksa_engel_yok | tam (özellik kalktı) |
| test_yemedim_ve_farkli_cakisma_sayilmaz | tam (özellik kalktı) |
| test_aile_uyesi_ayri_kisi_sayilir | tam (özellik kalktı); üye ayrımı: `test_macro_endpoints::test_aile_uyesinin_gunlugu_ana_kullanicidan_ayridir`, m `test_m_uydurulmus_hedef_anahtari_...` |
| test_gecen_haftanin_yedimi_bugunku_takip_kaydini_engellemez | tam (özellik kalktı) |
| test_bugunku_yedim_hala_engeller | tam (özellik kalktı) |

## test_macro_endpoints.py (5)

| Silinen test | Koruyan test | Durum |
|---|---|---|
| test_makro_kaydi_kota_tuketmez | uç kalktı (`test_kaldirilan_uclar_410`) | tam (özellik kalktı) |
| test_baskasinin_hedefine_yazilamaz | m `test_m_uydurulmus_hedef_anahtari_reddedilir_baska_uyenin_hedefine_oneri_yazilmaz`; i `test_i_baska_hesabin_onerisi_uygulanamaz` | tam |
| test_gecersiz_ogun_adi_reddedilir | uç kalktı | tam (özellik kalktı) |
| test_akil_disi_kalori_reddedilir[2] | uç kalktı; kullanıcı sayı girmez (h `test_h_oneri_akisi_kullanicidan_sayi_istemez`) | tam (özellik kalktı) |
| test_gecersiz_tarih_formati_reddedilir | uç kalktı | tam (özellik kalktı) |

## test_curebot_tools.py (9 → 1 parametreli)

| Silinen test | Koruyan test | Durum |
|---|---|---|
| ayni_arac_ayni_argumanla_ikinci_kez_yazmaz, belirsiz_kisi_referansi_hicbir_sey_yazmaz, farkli_kisi_icin_ayni_ogun_ayri_kaydedilir, kisi_parametresi_yaziyi_dogru_hedefe_yazar, makro_aciklamasi_kaydedilmeden_once_maskelenir, modelin_gonderdigi_eski_alinti_argumani_yok_sayilir, modelin_uydurdugu_telefon_yok_sayilir_context_kullanilir, sohbetten_hicbir_kalori_sayisi_kaydedilmez, tarihsiz_makro_kaydi_takip_kartiyla_ayni_gune_yazilir | `test_curebot_tools::test_makro_ekle_devre_disi_hicbir_satir_yazmaz_yonlendirme_metni_doner` (hiçbir satır yazmaz); h; g | tam (özellik kalktı) |

## E2E (8)

| Silinen test | Koruyan test | Durum |
|---|---|---|
| test_butce_ekranlari::test_a_atistirmalik_porsiyon_onerisi_uygula_ozet_degisir | i onay testleri; yeni `test_h_plan_ogunu_fotografsiz_yedim_butce_karti_guncellenir` | kısmi (arayüz kalktı; güvenlik özü sözleşmede) |
| ::test_b_simdilik_degil_plani_degistirmez | g (onaysız yazma yok) | kısmi (arayüz kalktı) |
| ::test_c_aliskanlik_eklenir_listelenir_cakisan_reddedilir_sebep_gorunur | alışkanlık kalktı (`test_elle_giris_yok_29`) | tam (özellik kalktı) |
| ::test_g_arama_ile_secilen_kalem_kaynakli_yazilir_potasyum_fosfor_gorunur | i `test_i_yazilan_kalem_kaynagini_tasir_...` | kısmi (arayüz kalktı) |
| test_butce_ui_dom::test_arama_onerisi_yaklasik_cozulen_adi_gosterir_secilince_kaynakli_ve_kilitli | `test_curebot_v2_araclar` butce_ekle_onizle eşleşme testleri | kısmi (arayüz kalktı) |
| ::test_engellenen_yemekte_neden_gorunur_deger_yok | b `test_b_engellenen_kalemde_neden_metni_gorunur_deger_uydurulmaz` | tam |
| ::test_eslenemeyen_yemekte_deger_uydurulmaz_neden_gosterilir | f `test_f_kalemin_kalorisi_bilinmiyorsa_sayi_ve_oneri_yok`; `test_butce_ekle_onizle_eslesme_yoksa_sayi_uretmez` | tam |
| ::test_taslak_yemekte_sayi_yok_onay_bekliyor_bilgisi_gorunur | `test_standart_yemek_arama::test_taslak_yemekler_gorunmez_sayi_donmez_hepsi` | tam |

## Görev 62 K1 — sohbet aday havuzu (`src/sohbet_oneri.py`)

`Saglayici` arayüzü (plan kalemi + kcal) sohbet havuzuna uymadığı için maddeler ayrı sözleşmede uygulanır
(kurucu kararı, 13 Kas 2026): `test_sohbet_havuzu_62.py`. Silinen test yok; yeni sağlayıcının madde eşlemesi:

| Madde | Koruyan test |
|---|---|
| a alerji/Kaçın + block hastalık | `test_a_alerji_ve_block_hastalik_ogeleri_havuzda_yok`, `test_havuz_yalniz_kisit_yok_ve_dikkat_icerir_karar_motordan` |
| b ilaç (Dikkat gerekçeli) | `test_dikkat_adayi_motor_gerekcesini_tasir` |
| c taslak/bilinmeyen ilaç, çözümsüz profil · j KBH | `test_c_j_dogrulanamayan_profilde_havuz_bos` |
| k duyarlılık (mutasyon) | `test_k_duyarlilik_motor_kisit_yok_derse_yasakli_havuza_girer` |
| kayıt | `test_sohbet_oneri_dosyasi_kayitli` (`KAYITLI_DOSYALAR`) |

## Sonuç

YOK satır yok. "Kısmi" olanlar yalnız arayüz/sunum kısmıdır (Faz 2 / Görev 30 arayüzünde yeniden yazılacak); güvenlik özü sözleşmede.
