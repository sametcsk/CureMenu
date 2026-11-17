# Bilinen sorunlar (klinik eşleştirme)

## YAYIN ÖNCESİ ZORUNLU (Görev 74, kurucu kararı 15 Kas 2026)
Gerçek kullanıcıya açılmadan önce hepsi kapanmalı. Kaynak: `docs/operasyon/hibrit_74_tasarim.md` → "Kurucu kararları".
- **(a) Diyetisyen onayı:** hibrit karar katmanı çerçevesine (P1–P7, temkinli varsayılanlar dosyası, `HIBRIT_KATMAN`) tek seferlik **yazılı** onay.
- **(b) Avukat görüşü:**
  - L1: yurt dışı rıza metninin besin kartı / menü genel bilgisini kapsaması.
  - L3: Gemini ücretsiz katmanı.
  - L4: "genel bilgi" sorumluluğu ve tıbbi cihaz sınıfı.
- **(c) Gemini ücretli katman — GERÇEK KULLANICI VERİSİ ÜCRETSİZ KATMANDA İŞLENEMEZ.**
  - Gemini fiyat sayfası (aistudio.google.com/docs/pricing, 15 Kas 2026) ücretsiz katman için "Used to improve our products: Yes", ücretli için "No" diyor.
  - Bugün üretim `gemini-3.1-flash-lite` ücretsiz katmanda (Görev 67 kotası: `free_tier_requests, limit: 500`).
  - Sağlık bağlamı taşıyan her çağrı ücretli katmana geçmeden gerçek kullanıcıya açılamaz.
- **(d) Alerji/intolerans kurallarının uzman onayı (Görev 74 Aşama 0 (d), kurucu kararı 15 Kas 2026):**
  - 18 alerji + 1 intolerans kuralında (`src/rules/food_constraints.json`) `durum`/`onaylayan` yok; kayıt "kurucu geçici kısıtlama, uzman onayı bekliyor" (`data/catalog_decisions.provenance.json`).
  - Bu kartlarda kullanıcı etiketi "Alerji kaydına göre" / "İntolerans kaydına göre" (`kisit_turu` alanından); "Taslak kural" gösterilmez, "Diyetisyen onaylı" yazılmaz. İç durum değişmedi.
  - Tek seferlik onay listesi: `docs/klinik/husna_sorular_2.md` → "19. Tek seferlik onay listesi".
- **(e) Kuralsız / onaysız ilaçta yanlış güvence (Görev 74 Aşama 1 adım 3, kurucu kararı 16 Kas 2026):**
  - Hibrit açıkken kimliği belli kuralsız ilaç (ör. amlodipin) ve yalnız taslak kurallı ilaç + eşleşmeyen besin (ör. amlodipin + greyfurt) artık "Kayıtlı kısıt bulunmadı" değil **"Dikkat"** + "İlaç kaydın var, bu yemek için kayıtlı kural yok…" notu (ilaç adı taşımaz; etiket "Genel bilgi"). Ama kural tabanında bu etkileşimler HÂLÂ yok: gerçek etkileşim bilgisi eksik.
  - **Güncelleme (Görev 74 A1, kurucu kararı 17 Kas 2026; diyetisyen çerçeve onayı kapsamında BİLİNEN ve KABUL EDİLMİŞ hibrit davranışı):** kullanıcı kuralsız ilacı teyit edince model yalnız etken madde adıyla "Taslak kural (otomatik)" besin listesi üretir (arka planda, bir kez). Listedeki besin Dikkat ya da Kaçın; **listede OLMAYAN besin diğer kısıtlara göre karar alır ve başka kısıt yoksa "Kayıtlı kısıt bulunmadı" seviyesinde kalır**, kartın ilk gerekçe satırı "İlacın için kayıtlı besin kuralı yok, eczacına danış." Bu, 16 Kas kararındaki "her besin en az Dikkat"ten bilinçli bir gevşemedir: modelin listesi eksikse gerçek bir etkileşim ("kısıt yok") görünebilir. Model erişilemez/önbellek boşsa eski davranış (Dikkat). Taslak kurallı ilaç varken "doğrulanamadı" notu ve Dikkat korunur (maskelenmez). Gevşeme kilidi: `tests/test_ilac_besin_taslak_74.py` (`test_y1_*`).
  - **Bilinen gevşeme (Görev 74 A1, 2. inceleme ORTA, kurucu kararı 17 Kas 2026: hazır tarif malzeme satırı tohuma gitmez):** alerjisiz ama hastalık/ilaç profilinde, tohumun malzeme satırında yakalayacağı hastalık/ilaç Dikkat'i artık bu satırlarda çalışmaz (davranış Aşama 0'a döner). Alerjili profilde katalogda olmayan satır `icerik_bilinmiyor` yoluyla fail-closed kalır. Tohum yalnız yemek adı içindir.
  - Kapanış koşulu: 5. adımdaki genel bilgi metni bu örnekleri (amlodipin + greyfurt dahil) kapsamalı ve kapattığı örneklerle test yazılmalı; kapanmayan örnek varsa bu madde açık kalır.
  - Ayrıca: `kural_taslak_mi` anahtarsız kuralı taslak sayar (warfarin/levotiroksin/siprofloksasin zamanlama kuralları); ayar KAPALIYKEN bu üç ilaçta eşleşmeyen besin "Emin değilim" (sıkılaşma). Onay kaydı uydurulmadı; onay Hüsna'dan gelince `onaylayan` yazılır.

## Görev 74 Aşama 0 (d) — kurucu kararı bekleyen: anahtarsız ilaç kuralları kapsam açıyor (15 Kas 2026)
- Önceden var olan davranış; bu dal değiştirmedi. Bağımsız inceleme (2. tur, ORTA) buldu.
- `kural_taslak_mi` (`src/medical_knowledge/medication_rules.py:75-81`) `onaylayan` ANAHTARI olmayan kaydı "eski onaylı" sayar → `kapsam_onayli_mi` True → `taslak_ilac_mi` False.
- Anahtarsız kurallar: `warfarin-vitamin-k-consistency:v2`, `levothyroxine-absorption-timing:v2`, `ciprofloxacin-dairy-alone-timing:v2` (`clinical_review_status: pending`).
- Sonuç: siprofloksasinin tek karar kuralı anahtarsız → siprofloksasin + elma "Kayıtlı kısıt bulunmadı" (Emin değilim değil). Levotiroksinde kapsamı yalnız anahtarsız zamanlama kuralı açıyor (diğer 4 kural eczacı bekliyor).
- Kart etiketi artık bu kuralları "Taslak kural" gösteriyor (onay yalnız dolu `onaylayan` ile söylenir); karar ise onaylı davranışta → etiket ile kapsam kararı tutarsız.
- Seçenekler: (1) bu üç kurala onay kaydı (`onaylayan`) yazmak (kimin onayıyla?); (2) `kural_taslak_mi` anahtarsızı taslak saysın (sıkılaştırma: eşleşmeyen besin "Emin değilim"; `tests/test_kural_bazli_taslak_36.py` etkilenir).

## Görev 72 — açık kalanlar (15 Kas 2026)
- **Plan üretiminde akış (streaming) yok (K6, bu görevin kapsamı dışında, kurucu kararı 6):** haftalık plan tek LLM çağrısında ~2000 çıktı token'ı üretiyor; kullanıcı sonucun tamamını bekliyor (kurucu oturumunda 10,6–87,9 sn). Plan süresinin %93'ü bu tek çağrı. Gömme modeli artık açılışta ısınıyor: ilk istek 7,84 sn → 0,13 sn (`.tmp/reports/g72_k6_once.txt`, `g72_k6_sonra.txt`). LLM gecikmesi aynen duruyor. Ayrı görev: plan akışı (gün gün SSE) ve/veya yedek sağlayıcı. Kaynak: `docs/operasyon/elle_test_72_teshis.md` K6.
- **TÜBİTAK sonrası iş paketi — besin değeri/hazır tarif envanteri (madde 7; çözüm önerisi yok, yalnız mevcut durum):**
  - Plan hücresinde kalori/makro: yok, bilinçli (LLM tahmini siliniyor, `nodes.py:687-700`). Eski kayıtlarda LLM tahmini kalmış olabilir. K5 kayıtlı planı kurallarla yeniden denetliyor ama metni temizlemiyor.
  - Öğün detayında kalori/protein/karbonhidrat/yağ: yalnız doğrulanmış tarif **tam adla** eşleşirse var (`verified_recipes.py:203-207`).
  - Plan ↔ hazır tarif eşleşmesi: kurucunun planında **0/28**; son 3 planın üçünde 0. Plan istemi tarif havuzuna bakmıyor; LLM serbest ad üretiyor (`routers/tools.py` plan yolu, `nodes.py:702+`).
  - Hazır tarifler: 146 aktif (tatlı 56, ana yemek 29, kahvaltı 27, ara öğün 24, içecek 6, salata 3, çorba 1). Besin detayı dolu olan: **25**.
  - Mikro besin: bütçe kartında sodyum var; tarif tablosunda `potasyum_mg`/`fosfor_mg` kolonları var.
  - Atıştırmalıkta kalori: plan hücresinde yok; atıştırmalık girişi kaldırıldı (Görev 29).
  - Yemek fotoğrafından içerik tanıma: yok (ürün değişmezi: fotoğraf yalnız "yedim" kanıtı).
  - Besin değeri tabanı: `core_foods` 7793 satır (USDA eşli) ve `ingredient_nutrition_map.json`.
  - Kaynak: `docs/operasyon/elle_test_72_teshis.md` → "Madde 7 — Envanter".
- **Bağımsız inceleme (silent-failure-hunter, 1. tur) — düzeltilmeyen DÜŞÜK bulgular (ayrı görev):**
  1. K1: bekleyen netleştirme sorusunun süre/tur sınırı yok. Günlüğe yazılmadan dönen turlardan sonra (v2 prompt-injection dönüşü, kota 429) eski soru bekler kalır. Cevap seçilen kişinin profiliyle işlendiği için yanlış kişiye karar riski yok, yalnız bayat bağlam. Öneri: zaman sınırı (ör. 15 dk) ve yalnız `conversation_id` varken kabul.
  2. K1: asıl soru günlüğün redakte/kırpılmış `istek` alanından okunuyor; 4000 karakteri aşan soru kesik işlenir (`ChatRequest.mesaj` uzunluk sınırı yok).
  3. K1: v2 `netlestirme_kaydet` yazma hatası `info` seviyesinde loglanıyor; `warning` olmalı.
  4. K1: v1 netleştirme turu `bg_tasks` ile cevaptan sonra yazılıyor. Çok hızlı düğme basışında bekleyen durum henüz yazılmamış olabilir (yalnız kod okuması, yeniden üretilmedi).
  5. K6: kapanışta `to_thread` içindeki ısıtma iş parçacığı durdurulamıyor; executor kapanırken model yüklemesi bitene kadar beklenebilir.
  6. K7b: zaten geri alınmış danışana tekrar DELETE 200 dönüyor ve `riza_geri_alindi_at` yeniden yazılıyor (ilk zaman kaybolur). Öneri: `AND riza_durumu != 'revoked'`.
  7. K3: `cozumsuz_profil_mesaji`, ilaçla aynı metni taşıyan hastalık/alerji öğesini ilaç sayıp genel mesajdan düşürüyor (küçük etki).
  8. ~~K5 kalıntısı: kısıt çözümü hatasında 500 + bantsız önbellek planı~~ — KAPANDI (2. tur ORTA-B: `kayitli_plan_denetimi_profil`; önbellek/geçmiş planı "denetlenemedi" bandı alır).
  9. 2. tur bilgi notu (gerileme değil, tabanda kabul): `tests/safety_gate/baseline/llm_payload.json` triyaj/raporlayıcı/curebot_dogal_yanit akışlarında `ilac` alanı zaten sızıyor (profil özeti + `nodes.py` kural uyarısı). "Tanınmayan ilaç adı hiç LLM'e gitmez" genel bir iddia DEĞİL; Görev 72 yalnız yeni eklenen adlı metinlerin (kart gerekçesi, araç sonucu, sohbet geçmişi, karar kaydı) sızmasını kapattı. Ayrı görev: bu akışlarda ilaç adının en aza indirilmesi.

## Görev 67 — kurucu kararları ve açık kalanlar (14 Kas 2026)
- **Ayrıştırıcı düşünce hedef (karar 1, uygulandı):** üyeli hesapta `sohbet_ayristirici.ayristir` None dönerse (hata/kota/zaman aşımı) yedek çözümleyici hedefi kesinleştirmez. "Kimin için?" sorusu sorulur (`HEDEF_KIMIN_ICIN_SORUSU`; seçenekler Kendim / her üye / Tüm aile, yedek yolun bulduğu adaylar başta). LLM çağrılmaz, kota yakılmaz. Seçeneklerden biri birebir yazılırsa hedef o olur (`parser_unavailable_choice`); bu olmadan kesintide soru döngüye girer. Üyesiz hesapta değişiklik yok. FAMILY_TERMS ve önek tabloları büyütülmedi (karar 1b reddedildi). Bilinen bedel: kesinti boyunca üyeli hesapta her tur bir soru alır. Seçenek cevabı soru içermediği için asıl soru cevap turundan sonra yeniden yazılmalı. Bağımsız inceleme DÜŞÜK-2 (açık): günlük LLM harcama tavanı yüzünden ayrıştırıcı None dönerse kullanıcı önce "Kimin için?" sorusunu, tavan mesajını ise ancak cevap verdikten sonra görür. Fail-closed, yalnız kullanılabilirlik sorunu. Öneri: tavan aşıldıysa doğrudan tavan mesajı dönsün. DÜŞÜK-3c (açık): kesintiden sonra "Kendim" cevabıyla gelen turun HTTP üzerinden uçtan uca kilidi yok. Eski arayüzde hızlı seçenek düğmesi yok (frontend dondurulmuş), seçenekler metin olarak gösteriliyor. Testler: `tests/test_ayristirici_dustu_67.py`, `tests/test_hedef_ozellik_67.py` P4.
- **Borç — dosya boyutu:** `src/target_resolution.py` 865 → 1052 satır (800 tavanı üstünde). Bölme yeni `src/` dosyası demek, bu yüzden `mentor-architect` + kapı gerekir. Aday bölme: ayrıştırıcı birleştirme (`_gonderme_eslesmesi`, `_ayristirmayla_birlestir`, seçenek sorusu) ayrı modüle.
- **Pilot 005/012 Dikkat → Emin değilim (bilgi, Hüsna'ya iletilecek):** `tests/test_drug_food_scenarios.py:108` (varfarin + ıspanaklı börek, hastalık "atriyal fibrilasyon") ve `:122` (siprofloksasin + ayran, hastalık "idrar yolu enfeksiyonu"). Bu bir sıkılaşma, G5 kararının doğrudan sonucu: hastalık metni kural tabanında çözülmüyor (`unresolved_profile_items`), bu yüzden kart "Emin değilim" veriyor. Gevşeme değil.
- **Açık inceleme notları (kod değişmedi):**
  - O2: ayrıştırma LLM çağrısı kota (`kota_tuket_veya_reddet`) ve istek süresi (`tur_baslat`) korumasından ÖNCE çalışıyor (`chat.py` / `chat_v2.py` hedef çözümü). Netleştirmeyle biten ya da kotayı aşan istek kota yakmadan bir ayrıştırma çağrısı maliyeti üretir. Üst sınır `SOHBET_AYRISTIRMA_SURE_SN`.
  - O3 (kısmen): kesmesiz çekimdeki ("Elaya") gerçek gönderme artık elenmiyor, D-011 gereği soruluyor (`test_o3_kesmesiz_cekimde_gercek_gonderme_elenmez`). Elenen gönderme için ayrı bir sinyal yok. Tipografik kesme (’) yolu ayrıca doğrulanmadı.
  - D1: `src/menu_agent.py` kart tabanı sınıfı yükselttiğinde gerekçe hep `MENU_GEREKCE_OLASI` oluyor. Asıl neden çözümsüz profil, taslak ilaç ya da Dikkat olabilir; metin sınıfla tam örtüşmüyor (O1 düzeltmesi Dikkat gerekçesini korur).
  - D2: `besin_karari` çözümsüz hastalık metnini ham hâliyle `gerekce`'ye yazıyor. Log ya da LLM istemine maskesiz gidip gitmediği doğrulanmadı. `profile:unresolved` kimliği `cikista_engelleyici_mi` ile her önerilen besini engeller: çözümsüz hastalığı olan kullanıcıda CureBot neredeyse hiçbir şey öneremez (fail-closed, beklenen).
  - D3: `chat_guvenlik` yeniden kullanılan ayrıştırmanın aynı mesaja ait olduğu yapısal olarak garanti edilmiyor. Bugün iki çağıran da `req.mesaj` veriyor. Mesaj metni `tg` içinde tutulup eşitlik denetlenebilir.
  - D5: hedef notu v1'de yalnız akış yolunda yazılıyor. Erken dönen yollarda not kayboluyor; karar yine sıkı kaldığı için gevşeme değil.

## Görev 64 sonrası açık kalanlar (13 Kas 2026, dokunulmadı)
- `src/routers/chat.py` `_explicit_input_safety_answer`: "önermiyorum… açık çakışmalar" listesine Kaçın OLMAYAN CONFIRMED bulgular da giriyor (ör. diyabet profilinde baklava: kural `outcome: unknown`, metin "kesin yasak değildir"). Cevap "önermiyorum" der ama madde Kaçın değildir. Seviye değişikliği yasak olduğu için Görev 64'te dokunulmadı; kurucu kararı.
- Ham iç etiketin kullanıcıya gidebileceği, erişimi DOĞRULANMAMIŞ iki yol (aynı kök: ham `found_risks` metin olarak): `chat.py` basit cevap engeli (`GUARDRAIL_UYARI.format(sebep=uyari_mesaji)`; sabit small-talk/tahlil cevabı alerjen içermediği için erişim düşük) ve `nodes.py` `mutfak_sefi` engelli dalı (`"Tespit edilen riskler: " + reasons` → `tarif_metni`; sohbet `final_response_text` engelli durumda bu metni kullanmaz). Test ile doğrulanacak. Ayrıca `src/models.py` `DenetleyiciKarari.uyari_mesaji` (denetçi çıktı modeli) ham metni taşıyabilir; API yanıtına ham çıkıp çıkmadığı doğrulanmadı.
- Görev 64 bağımsız inceleme DÜŞÜK bulguları (düzeltilmedi, Görev 64 öncesinden):
  - DÜŞÜK-2: `bulgu_satirlari` aynı kimlikte (hedef, tür, kısıt, malzeme) yalnız en ağır seviyeyi yazar; hafif seviyenin FARKLI açıklaması gösterilmez (seviye korunur, ek metin düşer). Menü kutusunun eski davranışı; sohbet/araç yolları için yeni.
  - DÜŞÜK-4: `chat.py` `_menu_recall_answer` / `_artifact_followup_decision` `[:6]` kesmesi sessiz ("ve N bulgu daha" yok). Sıra artık ağır seviye önce.
  - Odaklı inceleme DÜŞÜK-3: iç etiket yalnız metnin BAŞINDAYSA ayıklanır (`evidence.ic_etiketi_ayir`); "Not: Alerji riski (Kesin İhlal): süt" gibi ortada geçen etiket geçer. Bugün tüm üreticiler etiketle başlar ve çağıranlar öğe başına biçimlendirir (gerileme yok).
  - DÜŞÜK-5: `chat_guvenlik.tur_baslat` istek son tarihini ContextVar'a kurup geri almıyor; üretimde her istek kendi bağlamında koştuğu için sızmıyor, ama `copy_context` olmayan uzun ömürlü bir bağlamda çağrılırsa sızar. Testlerdeki sızıntı `tests/conftest.py` `_istek_son_tarihi_sizmaz` ile kapandı (kök neden: `tests/v2_sahte.tur`).

## ~~Görev 64 — sohbet deterministik güvenlik cevabı ve kombinasyon notu sıklığı~~ — KAPANDI (Görev 64, 13 Kas 2026: `bulgu_satirlari` tek işlev, iç etiket deseni `evidence.py`'de, kombinasyon notu karttan; `tests/test_sohbet_cevap_64.py`)
- `response_path=deterministic_safety` cevabı ("Bu seçeneği mevcut haliyle önermiyorum…") iç etiketi ("Alerji riski (Kesin İhlal): fıstık") ve aynı bulguyu birden çok kez yazıyor. Kaynak: `src/routers/chat.py:752`, CONFIRMED bulguları tekilleştirmeden `render_finding` ile yazıyor. Aynı metnin ikinci üreticisi `src/chat_response.py:82`. Görev 62 K5'in menü kutusunda giderdiği kökün (tipsiz kanal + iç etiket) sohbet belirtisi. Kanıt: `docs/operasyon/smoke_62.md`.
- Kombinasyon notu ("Diyabet ile hipertansiyon birlikteyken…") Görev 62 ORTA-1 düzeltmesinden (`d4a9024`) sonra her sohbet karar cevabının sonunda yazılıyor (metin tek kanal). Konumu ve sıklığı ürün kararı.

## ~~Görev 62 — E2E kırmızısı `test_family_target_selectors_and_chat_payload`~~ — KAPANDI (kök neden: makine bekleme moduna girdi, 13 Kas 2026)
- E2E 1. koşu (`.tmp/reports/g62_e2e.txt`): `1 failed, 59 passed in 3901.56s`, `Page.goto: Timeout 30000ms exceeded`.
- Kanıt, Windows Sistem günlüğü (Kernel-Power):
  - 506 bekleme girişi 17:37:23;
  - 507/506 kısa uyanma ve yeniden giriş 17:48:26;
  - 507 çıkış 18:35:15 (yerel).
- Test izi (`.tmp/reports/e2e_failures/test_family_target_selectors_and_chat_payload/trace.zip`):
  - bağlam 17:48:30'da açıldı;
  - sunucu `/dashboard` ve betikleri 24–190 ms'de 200 döndürdü;
  - 47 dk hiç ağ olayı yok;
  - 18:35:15'te devam etti.
- 65 dakikanın 58'i bekleme. Kaynak/port çakışması yok: aralıkta başka koşu yok, E2E her koşuda boş port seçer (`tests/e2e/conftest.py:82`).
- Tekrar: tek test 5/5 `1 passed` (`g62_e2e_family_1..5.txt`), tam e2e `60 passed in 428.03s`.

## Görev 62 — hızlı kapı kırmızısı: kök neden BİLİNMİYOR (kurucu istisnasıyla merge edildi, 13 Kas 2026)
- Hızlı kapı bir koşuda `1 failed, 16 passed, 88 deselected` verdi (17:07:45 yerel). Çıktı kaydedilmedi: ekrana yalnız son satır basılmıştı. Hangi test olduğu bilinmiyor.
- Aynı aralıkta arka plan işi ve güç olayı yok.
- 18/18 tekrar yeşil:
  - 8 tekrar aynı gün (`g62_hizli_kirmizi.txt`, `g62_hizli_tekrar1..4.txt`, `g62_hizli_sira1..2.txt` ve dosyasız bir tekrar);
  - 10 tekrar `g62_hizli_kanit_1..10.txt`.
- Kurucu istisnasıyla merge edildi (13 Kas 2026). Bu tek seferlik bir istisnadır; "kırmızının kök nedeni bulunmadan merge yok" kuralı değişmedi.
- Tekrar görülürse çıktı artık kayıtlı olacak (CLAUDE.md, Görev 62 çıktı kuralı); o zaman kök neden aranır.

## Görev 62 — kabul edilen anlam değişikliği ve düşük bulgular (13 Kas 2026)
- **D3, kabul (kurucu):** menü yemeğinin `kaynak` alanı artık "son seviyeyi kim belirledi" anlamında (`src/models.py` `MenuSonucYemegi.kaynak`). Seviye deterministik adayla aynıysa (model aynı ya da daha az temkinli olsa da) `deterministik`; LLM seviyeyi yükselttiyse `mufettis`/`model`. Eski anlam "modelin sınıfı değişti mi" idi. Bu alanı okuyan analiz/rapor buna göre yorumlanmalı.
- **DÜŞÜK-1 (tasarım gereği):** motorun kendi kurduğu karar metni (`tg.sablon`, v2 `_bitir`) `cikis_celiskisi`'nden ve v2 `_sayi_denetle`'den geçmiyor (`chat_guvenlik.py:380-381`, `ajan.py:185-188`). Görev 62 Y1 düzeltmesinden sonra ikinci ve sonraki ilaç kuralı açıklamaları da bu yoldan gidiyor. Metinler kural tabanından geliyor. "Metinde kanıtsız sayı yok" kuralı bu yolda uygulanmıyor.
- **DÜŞÜK-2 (biçim):** `karar_kisa_cevabi` gerekçeleri boşlukla birleştiriyor. Noktayla bitmeyen gerekçe sonraki cümleye bitişebiliyor; çok öğeli mesajda satırlar uzuyor.
- **DÜŞÜK-3 (test):** Görev 62 tek kanal metni yalnız sentetik `KararKarti` ile kilitli. Gerçek taslak kurallı ilaçla v1 HTTP + v2 uçtan uca kilit (kart olayda yok + not metinde var) yok.

## Bağımlılık: torch 2.12.1 yükseltilmedi (Görev 57, 12 Kasım 2026, kurucu kararı) — ayrı görev
- `torch` 2.13.0'a (PYSEC-2025-194, `torch.jit.script`; uygulamada kullanılmıyor) geçilmedi: `sentence-transformers` gömme çıktısı ve model yükleme davranışı RAG sonuçlarını değiştirebilir.
- Zincir: `torch 2.12.1` → `setuptools<82` şartı yüzünden setuptools 81.0.0'da kaldı (3 advisory); `fastembed 0.8.0` → `pillow<13` şartı yüzünden pillow 12.3.0'da kaldı (40 advisory, düzeltme 13.0.0). Gerekçe tablosu: `docs/DEPENDENCY_SECURITY.md`.
- Ayrı görev ön koşulu: yükseltme öncesi/sonrası aynı sorgularla RAG getirme (retrieval) çıktısı karşılaştırması + `tests/safety_gate` + gömme süresi ölçümü.

## "kola" terimi "kolay" sözcüğünü yakalıyor (Görev 44'te bulundu, düzeltilmedi)
- Terim `kola` (kafein / lityum-kafein kuralı), "kolay tarif" gibi metinlerde sağ-açık eşleşir: kafein intoleransında ve lityum kullanıcısında Dikkat verir.
- Yön: fail-closed yanlış pozitif (gevşeme değil). Kurucu kararı (8 Kasım 2026): bu görevde düzeltilmez.
- Not: dondurulmuş referans eşleştirici (`tests/test_eslestirici_gevseme_yok.py`) ve ilaç kuralı sol-bağlam istisnası politikasıyla birlikte değerlendirilmeli.

## ~~YÜKSEK — `medication_safety_events` metadata'sında ilaç adı~~ — KAPANDI (Görev 48, 11 Kasım 2026)
- Kaynakta: `normalized_names`, `unknown_hashes` (tuzsuz sha256), `matched_rules` (ilaç adlı kural sözlüğü) kaldırıldı → sayaç + `matched_rule_ids`. Ayrıca `response_preview`, `AIFallbackActivated.message`, `risk_items`, `ExplainabilityLogged.user_id/explainability` kaldırıldı.
- Kalıcılık sınırında: `decision_events.metadata` yalnız `src/governance/events.py::kalici_metadata` izin listesinden geçer (fail-closed). `RuleTriggered.risks` bellekte kalır (kullanıcıya engelleme gerekçesi), diske yazılmaz.
- Geçmiş satırlar: `scripts/zero_phi_temizlik_48.py` (yedek zorunlu). Komutlar: `docs/operasyon/zero_phi_temizlik_48.md`. Test: `tests/test_zero_phi_olaylar_48.py`.

## Bilinen açık — Render'ın eski yedeklerinde temizlik öncesi veri kalır (Görev 48, 11 Kasım 2026)
- Temizlik betiği yalnız CANLI veritabanını değiştirir. Uygulamanın günlük kopyaları (`<db dizini>/backups/healmenu-YYYYMMDD.db`, `YEDEK_SAKLAMA_GUN = 7`) ve Render disk anlık görüntüleri temizlik öncesi `decision_events.metadata`'yı (ilaç adı, alerji/hastalık risk cümleleri, ad hash'i) AYNEN taşır.
- Uygulama kopyaları en geç 7 gün içinde döner. Render anlık görüntülerinin saklama süresi Render panelinden doğrulanmalı; o süre dolana kadar eski veri yedekte durur.
- Temizlik betiğinin kendi aldığı `healmenu-oncesi-gorev48-*.db` kopyası döndürülmez (adı günlük desene uymaz); doğrulamadan sonra ELLE silinmeli (bkz. operasyon dokümanı).
- Kapsam dışı (kurucu kararı 2): `clinical_decisions.istek/final_answer` ve `interaction_logs` ürün verisi olarak sağlık içeriği taşımaya devam eder; 42-4 şifreleme kapsamında.

## ~~Görev 50c — Kaçın kuralı olan ilaç/hastalık profillerinde içeriği bilinmeyen besin~~ — KAPANDI (Görev 51, 12 Kasım 2026)
- Kapanış: `besin_karari._kapsam_karari`. Dal YALNIZ terimlerinden en az biri besin verisinde (standart yemek malzemeleri ∪ besin haritası ∪ kısıt grubu alias'ları) geçen Kaçın kuralıyla tetiklenir (ilaç `avoid`, onay durumundan bağımsız; hastalık `BLOCK`). Varfarin (sarı kantaron) tetiklemez. Besin tek bileşenli değilse (standart yemek / harita / katalog adı değil) `food:kapsam_bilinmiyor`; kural teriminin üst adıysa (peynir ↔ eski peynir; USDA ailesi) `food:tur_belirsiz` → "Emin değilim". Market (alerjisiz profilde yalnız bu kimlikler) ve menü (kart tavanı, yalnız yükselir; Kaçın yalnız malzeme kartından, ad kartı yalnız teyit) aynı karardan. Testler: `tests/test_kacin_kapsam_51.py`. Sorular: `docs/klinik/husna_sorular_2.md` madde 10–14.
- Geçici sıkılaştırma (Hüsna cevabına kadar, taslak): linezolid + peynir ailesi (peynir, kaşar, parmesan, cheddar, peynirli standart yemek) "Emin değilim".
- **KAPANDI (Görev 53, `besin_karari.uretim_karari`; kademeli model — aşağıdaki kalan açıklar hariç) — plan/tarif yolu:** `routers/tools.py::_check_tool_output_safety` (`assess_item_health(..., medications=[])`, ~satır 314) kartı ilaçsız çağırır ve `unknown` kararını yok sayar (yalnız `avoid`/`caution` kullanılır); linezolid + "Pizza: hamur, domates, parmesan, pepperoni" tarifi ne engellenir ne uyarı verir (ölçüldü, Görev 51: `blocked=False review_required=False`). Görev 51 değişikliğinden etkilenmez (önce/sonra aynı), yani plan/tarif/atıştırmalık/öğün değişimi araçlarında K-1 hâlâ açıktır. Düzeltme yönü: ilaçlı kart çağrısı + `unknown` → `review_required`; `tools.py` 800 satır borç listesinde (yalnız uzamamalı).
- **Kapı fikstürleri (Görev 51'de eklendi):** `profiles.KARAR_KACIN_VAKALARI` (12 vaka, kolşisin onay simülasyonu dahil) ve 6 sohbet vakası (linezolid + pizza/peynir, gut + çorba/günün yemeği, varfarin + pizza kontrol). Menü vakası eklenemedi: `menu_vaka_anahtari` ilaç başına tek anahtar (aynı ilaçla ikinci yemek çakışır); menü kapsamı birim testte (`tests/test_kacin_kapsam_51.py`).
- **Görev 51 incelemesi ORTA-1/ORTA-2/DÜŞÜK-1 kapandı:** kapsam dalı Dikkat'ten önce (sıra Kaçın > Emin değilim > Dikkat); menü tavanı ilaçları `snapshot ∪ fc.medication_food_constraints`'ten alır (aile profilinde ikisi şimdilik aynı, doğrulandı); katalog muafiyeti yalnız USDA'ya eşli girdinin tüm adlarına (`tavuk eti`, `salatalık`), haritasız girdiler (`soya peyniri`, `tofu`, `glutensiz ekmek`) kapsam sorusuna girer. Not: `beyaz ekmek`, `buğday makarnası` USDA eşli girdilerin (`normal ekmek`, `makarna`) adı olduğu için muaf kalır.
- İlgili: alerjili profilde Dikkat kararı veren ama içeriği bilinmeyen besin de Dikkat'te kalır (düzeltme yalnız "kısıt yok" dalını sıkılaştırır; onaylı tasarım).

## Görev 50d'ye eklendi — Görev 51 kabul edilen fail-closed yanlış pozitifler (kurucu kararı 2, 12 Kasım 2026)
- Linezolid/gut/MAO-İ profilinde, besin haritasında ve standart yemeklerde olmayan tek bileşenli/yalın adlar "Emin değilim" (`food:kapsam_bilinmiyor`): **kahve, çay, sebze, tahıl, ızgara tavuk** (ölçüldü), nutella/gofret/puding gibi markalar da aynı dalda. Balık katalogda bilindiği için etkilenmiyor (ilk tahmin yanlıştı).
- Yön: fail-closed. Çözüm 50d ile (tek bileşenli temel gıdaları yapısal kuralla bilinir işaretlemek; kural Hüsna onayına).

## Görev 50d — Tek bileşenli temel gıdaları yapısal kuralla "içeriği bilinir" işaretlemek (Görev 50b'de bulundu, ayrı görev)
- Görev 50 `icerik_bilinir` yalnız katalog girdisini ve malzemeli standart yemeği "içeriği bilinir" sayar. Tarçın, soğan, sebze gibi tek bileşenli temel gıdalar alerjili profilde "Emin değilim" alır.
- Görev 50b çıkış hattı bu kartları (gerekçesi yalnız "alerji içeriği bilinmiyor", adı tanınan, alerjen grubu alias'ı olmayan) ENGELLEMEZ, yalnız kart olarak gösterir (kurucu kararı, 11 Kasım 2026). Kart yine "Emin değilim" der.
- Yapılacak: tek bileşenli temel gıdaları yapısal bir kuralla (liste değil) "içeriği bilinir" işaretlemek. **Kural Hüsna onayına.**
- İlgili kesin sonuç (Görev 50b ölçümü, fındık profili): "ızgara tavuk", "mevsim salata", "tam tahıl" öneri metninde ENGELLENİR (niteleyici sözcük sözlükte yok, kural (a)); fail-closed yanlış pozitif.
- **Görev 62 K1 (13 Kas 2026): ÖNERİ YOLU çözüldü, SORGU YOLU AÇIK.** Kaçın düzeyi profilde (`kacin_duzeyi_profil`) sohbet öğün önerisi besin adlarını motorun aday havuzundan alır (`src/sohbet_oneri.py`; T1 standart yemek ∪ T2 katalog, `uretim_karari` süzgeci); CHECK değişmedi. Kullanıcının kendi sorgusundaki niteleyici ("taze elma yiyebilir miyim" → "Emin değilim") bu yolla çözülmez, açık kalır (motor `besin_karari.py:340` niteleyiciyi ada katar; ayrım kelime listesi ya da gevşeme ister).
- Görev 62 K1 bilinçli kabul: havuz dar (30 yemek + 76 katalog girdisi; zeytin, bal, reçel, çay yok) ve adlar kanonik yazılır ("normal ekmek", "kırmızı et", "Poğaça (peynirli)"). Veride ayrı gösterim adı alanı YOK (T1 `es_adlar`, T2 `aliases` eşleme takma adlarıdır; seçimi yeni bir karar noktası olurdu). **50d ile genişler.** Havuz 3'ün altındaysa (KBH, tanınmayan ilaç, çözümsüz alerji profilinde 0) LLM çağrılmaz, taslak yok sayılır ve mevcut denetimli deterministik merdiven cevap verir (serbest üretime dönülmez).
- 50b inceleme 2. tur (Y1, 12 Kasım 2026): aynı yanlış pozitif artık Kaçın düzeyi her profilde (ör. varfarin: "ızgara tavuk / mevsim salata") — önerilen "ad tanınmadı" öğesi engeller. "notr" sunum da engeller (ör. varfarin bilgi cevabında "tam tahıl").
- **Bilinen açık (50b ORTA-2, kurucu kararı 12 Kasım 2026):** ayrıştırıcı model taslağındaki niteleyiciyi düşürürse taslaktan deterministik geri kazanım YALNIZ öğenin hemen önündeki, "-lı/-li/-lu/-lü" ekli ve sözlükte tanınmayan sıfatı yakalar ("nutellalı krep", "oreolu krep"). Ek almamış niteleyici ya da marka ("X marka gofret", "nutella krep") ayrıştırıcı düşürürse YAKALANMAZ; öğe yalın adıyla ("krep") değerlendirilir. Harfiyen biçim (önde+arkada her sözlük dışı sözcük) "bir", "ve", "yiyebilirsin" yüzünden derlemde engeli 15 → 31'e çıkardı, reddedildi. Kilit: `tests/test_sohbet_uygunluk_50b.py::test_orta2_bilinen_acik_eksiz_niteleyici` (xfail strict).
- Kabul edilen fail-closed yanlış pozitif (50b odaklı inceleme DÜŞÜK): sözlükte olmayan yiyecek dışı -lı sıfatlar ("proteinli kahvaltı", "lezzetli çorba", "dengeli etli") Kaçın düzeyi profilde öğeyi "ad tanınmadı" yapar ve öneri metnini engeller. Kesmeli marka eki ("Nutella'lı") yakalanır.
- Besin önermeyen elle yazılmış hızlı cevaplar (açıklama, ürün/güven, levotiroksin/varfarin zamanlaması) kısıtlı profilde çıkış denetimine girmez (`chat_intents.intent_fast_answer_turlu` ikinci değeri); öneren dallar (tatlı, kahve, IBS, kahvaltı, akşam, diyabet ara öğünü) girer. Yeni dal eklenirken tür açıkça seçilmelidir.

**KAPANDI — Görev 67 (G6, kurucu kararı 14 Kas 2026):** kart menü sınıfının tabanıdır; her "Emin değilim" (alerji içerik-bilinmiyor dahil) → "teyit", Dikkat → "dikkatli", sınıf sırası kart sırasıyla aynı; "teyit" başlığı "Emin değilim — Garsona Teyit Ettirin". Zeytinyağı/limon yanlış pozitifi (alerjili menü "teyit") bilerek kabul edildi. Testler: `tests/test_menu_kart_taban_67.py`. Market yüzeyindeki benzer muafiyet (`src/grocery/health.py`) çözümsüz profil öğesi için kapatıldı (karar 3, aşağıda).

## Görev 50b K2 — (KAPANDI, Görev 67; tarihçe) Görev 51'de bilerek kapsam dışı: Görev 51 menü kart tavanı (Kaçın kurallı ilaç/hastalık, `food:kapsam_bilinmiyor` / `food:tur_belirsiz`) alerji "içerik bilinmiyor" kimliğini KAPSAMAZ; zeytinyağı, limon gibi katalog dışı malzemeler her alerjili menüyü "teyit" yapardı (çölyak + Izgara Somon; `tests/test_menu_agent_security.py`). 50d çözülünce uygulanır. Eski kayıt: Menü taramasında içeriği bilinmeyen malzeme "uygun" sınıfına çıkabilir (ayrı görev)
- `menu_agent.py:207-209`: alerjili profilde malzeme listesi dolu ama içeriği bilinmeyen kalem (`["krep", "nutella"]`) `alerji_icerik_belirsiz` False, `_yemek_denetimi` ihlalsiz → menüde yazan malzemeyle "uygun" olabilir. Kurucu kararı (11 Kasım 2026): ayrı görev; yön: alerjili profilde `icerik_bilinir` olmayan malzemede tavan "teyit".

## D-003 + ORTA-2 — Profilin yanlış alanına yazılan alerji/intolerans (Görev 50'de bulundu, ayrı görev)
- D-003 (denetim 2026-11-11): `hastaliklar=["laktoz intoleransı"]` → süt/peynir "Kayıtlı kısıt bulunmadı" (öğe `unresolved_profile_items`'ta, hastalık kaynaklı çözümsüz öğe karardan bilinçli çıkarılıyor; değişmez 1).
- ORTA-2 (Görev 50 bağımsız inceleme 1. tur): `hastaliklar=["fındık alerjisi"]` hiç kural üretmiyor (evidence boş); "nutella" kartta "Kayıtlı kısıt bulunmadı", markette "safe". Görev 50 düzeltmesi yalnız ALERJİ alanını (`alerji_alani_dolu`) görür.
- İkisi aynı ürün kararı: hastalık alanında bilinen alerji/intolerans adı geçerse "Emin değilim" mi, yoksa kullanıcı doğru alana mı yönlendirilir. Kurucuya sorulacak; değişmez 1 (hastalık asla besin olmaz) korunmalı.
- **Sohbet kartı tarafı KAPANDI — Görev 67 (G5, kurucu kararı 14 Kas 2026):** her ikisi: çözümsüz hastalık metni kartta "Emin değilim" (Kaçın değil; değişmez 1) + `unresolved_profil_hatasi` + `HASTALIK_ALANI_DUZELT` yönlendirmesi; plan/dolap/menü ile tek kaynak (`unresolved_profile_items`). Testler: `tests/test_cozumlenmeyen_profil_38.py`. **Market tarafı da KAPANDI (Görev 67 karar 3, 14 Kas 2026):** `src/grocery/health.py` alerjisiz profilde de `COZUMSUZ_PROFIL_KIMLIGI` (`profile:unresolved`, tek kaynak `unresolved_profile_items`) taşıyan kartı uygular. Çözümsüz hastalıkta market "unknown" verir, sohbetten gevşek kalmaz. Testler: `tests/test_ayristirici_dustu_67.py::test_market_*`.

## DÜŞÜK — Yalnız boşluk içeren alerji kaydı market'te "safe" (Görev 50 bağımsız inceleme 2. tur, ayrı görev)
- `assess_item_health("nutella", allergies=["  "], diseases=[])` → `safe`; boş liste `[]` → `unknown`. Profil modeli (`AileUyesi.alerjiler`) boşluklu öğeyi elemiyor; `health.py` ham listeye (`has_profile_data`, `if not allergies`), çözücü temizlenmiş listeye (`_clean`) bakıyor.
- `main` ile aynı davranış (Görev 50 gevşetmedi). Düzeltme yönü: `health.py`'de alerji listesini `_clean` ile aynı biçimde temizlemek (tek satır) ya da modelde boş öğeyi elemek. Kurucu kararı (11 Kasım 2026): ayrı görev.

## ~~YÜKSEK — `cikisi_denetle` onarımında `RizaGerekli` yutuluyor~~ — KAPANDI (Görev 51, `3ef0d7b`; `except RizaGerekli: raise`, test `tests/test_riza_cikis_denetimi_51.py`)
## (eski kayıt) YÜKSEK — `cikisi_denetle` onarımında `RizaGerekli` yutuluyor (Görev 50b odaklı inceleme, ayrı görev)
- Yer: `src/chat_guvenlik.py` `cikisi_denetle`, `generate_with_safety_repair` çevresindeki `except Exception` (Görev 25c'den). `_yeniden_yaz` → `invoke_with_model_fallback` → `llm_izni_kontrol` rıza eksikse `RizaGerekli` atar; bu blok onu da yakalayıp `CIKIS_GUVENLI_DEGIL` döndürür.
- **Doğrulama (12 Kasım 2026, sonda):** yurt dışı aktarım rızası olmadan LLM çağrısı YAPILMIYOR. `llm_izni_kontrol` istemci kurulmadan önce çalışır (`src/llm.py`, `invoke_with_model_fallback` başı); sondada `build_llm` 0 kez çağrıldı, sonuç `CIKIS_GUVENLI_DEGIL`, onarım 0. Ayrıca `/api/chat` `Depends(yurtdisi_rizasi_sart)` ile rızayı baştan şart koşar; kısıtlı profilde taslak ayrıştırması (`sohbet_ayristirici.ayristir`) `RizaGerekli`'yi yutmaz.
- Gerçek etki: tur ortasında rıza geri alınırsa kullanıcı 403 `consent_required` (rıza istemi) yerine "güvenle eşleştiremedim" metni görür; davranış fail-closed, veri aktarımı yok. Kurucu YÜKSEK işaretledi (rıza akışının sessizce bozulması).
- Düzeltme yönü: `except RizaGerekli: raise` (v2 `denetim.py:250` ile aynı desen) + test.

## Bilinen etiket sorunu — denetlenmiş niyet cevabı `response_path="deterministic_intent"` (Görev 50b)
- Kısıtlı profilde besin öneren elle yazılmış cevap artık çıkış denetiminden geçer ve LLM ile yeniden yazılabilir (onarım ≤2) ya da `CIKIS_GUVENLI_DEGIL` olur; karar kaydı ve tur kaydı yine `deterministic_intent` + `fast_path: True` der. Analitik/denetim kaydı yanıltıcı. Düzeltme yönü: denetimden geçen/değişen cevaba ayrı yol etiketi (analitik `event_name` kapalı kümesini etkiler mi kontrol edilmeli).

## Borç — `src/routers/chat.py` 1679 satır (Görev 50b)
- Bilinen borç listesindeki dosya (800 sınırı; 27 Eyl 1646) Görev 50b ile 1663 → 1679 oldu (+16: şablon erken dönüşü, niyet cevabı denetimi, doğal yol istisnası). Bölme ayrı görev; 50b denetim adımları `chat_guvenlik.py`'ye taşınabilir.

- **Görev 53 kalan açıklar:** (1) Alerji içerik-bilinmiyor / taslak ilaç / KBH gibi "Emin değilim" üretimde ENGEL değil, kart gerekçeli uyarıdır (kurucu kararı); (2) nodes.py menü `_check` ölü kod (`aile_ortak_menu_olustur`): uyarılar çıktıya eklenmiyor; (3) serbest metinde olumsuzluk filtresi (`olumlu_besin_adlari`) "X içermez" anlatımını besin saymaz — "…maz" ile biten olumlu sunum açığı Görev 25d-3b ile aynı; (4) "glutensiz yulaf unu" çölyakta artık havuzdan düşer (kart=Kaçın, yulaf kuralı): sertifikalı glutensiz yulaf için Hüsna sorusu; (5) doğrulanmış tarif ilaç avoid kuralıyla düşünce kullanıcıya gerekçe metni gösterilmez ("hazır tarif yok" mesajı).

## Borç — "tek yokluk mantığı" ve D-007 kalan açıkları (Görev 54)
- **Dört ayrı yokluk (içermeyen/yok/-siz) mantığı var:** `src/quality/rule_engine.py` (`_liste_durumu`, üç durumlu: var/yok/belirsiz), `src/quality/besin_karari.py:486` (`_HARIC`) ve `:519` (olumsuzluk/uyarı regex'i), `src/medical_knowledge/medication_rules.py:149` (`_NON_INGREDIENT_SUFFIX` kopyası). Eşleştirici tek (`turkce_eslestirici`), yokluk süzgeci değil. Birleştirme ayrı görev: önce besin_karari/ilaç yollarının virgüllü liste davranışı ölçülmeli (bugün D-007'den etkilenmiyor ama aynı vakaları üç yerde farklı okuyabilir).
- **D-007 kalan açık (kurucu kararıyla):** virgülsüz yokluk listesi eski davranışta: "Ciğer sote soğan içermeyen", "Kuzu böbrek tuz eklenmeden" (virgül yok) hâlâ yokluk sayılır (market gut: `safe`). Virgüllü listede çıplak ilk üye + kapanış bağlacı yok -> "Emin değilim" (bilinçli; "süt, yumurta içermeyen kek" alerjide teyit). `-lı/-li/-lu/-lü` eki (bulunma) virgülsüz listede de yokluk üyesi olamaz.
- **ORTA borç (Görev 54, O5):** `check_rules()["belirsiz_kacin"]` yalnız market (`grocery/health.py`) ve menü (`menu_agent._yokluk_belirsiz_mi`) tarafından okunuyor. Okumayan üretim yolları belirsizi serbest sayar (eski davranışla aynı, gevşeme değil): `routers/tools.py:287` (`_check_tool_output_safety`), `nodes.py:327/878/1081/1102`, `routers/chat.py:526/726` (`_simple_chat_state`), `verified_recipes.py:110/174`, `besin_karari.py:446`. Ayrı görev: belirsizi "Emin değilim"e çeviren ortak tüketici.
- **Market yanlış pozitifi (Görev 54, kurucu kararı):** Kaçın kurallı alerjisiz profilde market, kart "Kaçın" derse kartı izler (Görev 50 ilkesi). Kart yokluk mantığı taşımaz; bu yüzden gut + "Ciğer, soğan ve sarımsak içermeyen" (kapanış bağlaçlı gerçek yokluk listesi) markette `avoid` kalır; kural motoru tek başına `serbest` der. Çözüm "tek yokluk mantığı" borcundadır (kart, kural motoru ve ilaç kuralı aynı yokluk okumasını paylaşmalı).
- **D-011 kabul edilen yanlış pozitifler (fail-closed, soru doğurur):** 1. tekil çekim kalıbı "diyetim" (-tim) gibi isimleri de yakalar; yalnız mesajda başka bir kişi de anılıyorsa soru çıkar. Test: `tests/test_d011_hedef_belirsizlik_54.py`. Düz çoğul ad ("Canlar") eşleşmez (kendisine düşer).
- **D-011 kalan tanıma boşlukları (Görev 54, 2. tur inceleme ORTA, eski davranışla aynı, gevşeme değil):** 1. çoğul geniş zaman dışındaki biçimler ("yesek", "yiyecez", "yedik" 5 harf) ve 1. tekil geniş zaman/konuşma dili ("yerim", "yiycem") tanınmıyor; "Ece ile yesek mi" yalnız Ece'ye gider. Kalıp eklemek (-sAk: "yasak"; -dIk: "plastik") yanlış pozitif doğurur, ayrı görevde veri destekli çözülmeli. `-dIk` kalıbı >=6 harfte "plastik" gibi adlarla çakışır (yalnız hedeflenmemiş kişi varken fazladan konuşanı dahil eder; güvenli yön). Hedefli kişi + yalnız fiil çekimi ("Ece için kek yapacağım, yerim de") tek hedef kalır (kurallı karar). Kullanım sürtünmesi: hedeflenmemiş kişi + yeme olmayan 1. tekil fiil ("oğlum yemek yemiyor ne yapayım") artık sorar.
- **Market gut uyarı cümlesi (Görev 54):** "Gut hastalığında sakatat önerilmez." markette `avoid` (kart Kaçın); eskiden kural motoru `safe` diyordu. `tests/test_medical_knowledge.py` buna göre güncellendi.

## Borç — yenileme çerezi yolu `/api` (Görev 55, D-014, DÜŞÜK)
- Yenileme çerezi `path="/api"` ile her `/api/*` isteğine gider. Gerçek koruma artık jeton türü kontrolüdür (`get_current_user` yalnız `type="access"` kabul eder); çerez yolu ek derinlik olurdu. Daraltmak için çıkış (`/api/logout`) ve şifre değiştirme (`/api/account/password`) uçlarının `/api/refresh/...` altına taşınması gerekir (yoksa bu uçlar yenileme çerezini göremez ve iptal edemez). Seçenek (b): URL taşıma + frontend + test güncellemesi, ayrı görev.
- Frontend (donuk): `AuthManager.logout` `/api/logout` yanıtının durumuna bakmıyor; sunucu 503 (iptal yazılamadı, çerez silinmedi) verse bile yerel durumu temizleyip yönlendiriyor. Sunucu tarafı "Çıkış tamamlanamadı, tekrar dene." gövdesi üretir, istemci henüz göstermiyor. `api-client.js`'de 503 için özel karşılık yok. Frontend'e dokunulmadı (dondurma).

## Borç — Görev 55 inceleme artıkları
- **ORTA:** `src/quota_gate.py:105-116` `kota_iade_et` her hatayı log'suz yutuyor (`except Exception: return False`). İade `immediate_transaction` kullandığı için yük altında kilit alınamazsa (`VeritabaniMesgul`) iade sessizce başarısız olur; kullanıcı 5xx alır ve hakkını da kaybeder. Aynı sınıf `api.py` iade döngüsünde de geçerli. Düzeltme yönü: `log_failure` + zero-PHI sayaç, tercihen `VeritabaniMesgul` için tek yeniden deneme.
- **DÜŞÜK:** `src/routers/auth.py` `change_password` içinde yutulan `VeritabaniMesgul` (eski yenileme jetonu iptali) ve `api.py` 503 handler'ı log/sayaç üretmiyor; kilit çatışma oranı görünmez. Yalnız sayı (zero-PHI) loglanmalı. `routers/auth.py`'de logger yok.
- **DÜŞÜK:** `src/routers/tools.py` `lab_scan` yolunda `VeritabaniMesgul`'un yukarı bırakılması (`except (KotaAsildi, VeritabaniMesgul)`) için test yok; düzeltme yalnız hedefli testler ve hızlı kapıyla doğrulandı.
- **Yayın notu (D-014):** `type`'sız eski erişim jetonları dağıtım anında 401 alır (kasıtlı, köprü yok). Etki ≤15 dk ömürlü jetonlarla sınırlı; istemci 401'de `/api/refresh` ile sessiz yeniler, yenileme jetonu geçersizse kullanıcı yeniden giriş yapar.

## Borç — Görev 60: silinen diyetisyenin kimliği danışan satırında kalıyor (Görev 42-3a KVKK envanteri)
- **Bulgu:** diyetisyen hesabı silinince `src/db/privacy.py::delete_account_relational_db` `dietitians` ve `dietitian_clients` satırlarını siler, ama danışana ait `budget_overrides.dietitian_id` ve `user_goals.onaylayan_dietitian_id` silinmiş diyetisyenin kimliğini taşımaya devam eder. Kaynak: `tests/test_kvkk_silme_envanteri_42_3a.py` (`ANAHTAR_OLMAYAN_BENZER_SUTUNLAR`).
- **Karar (Samet, 13 Kas 2026):** hesap silinince iki alan NULL olur; satırlar danışana ait olduğu için silinmez, onay durumu ve tarihi korunur, arayüzde "silinmiş hesap" gösterilir.
- **Uygulama:** Görev 60 (`src/db/privacy.py` kapılı; Görev 42-3a dalında yapılmadı). Görev 60'ta envanter testindeki işaret kaldırılır, NULL'lamayı kanıtlayan test eklenir.

## Borç — Görev 71b: eski ajan worktree'leri
- 3 eski ajan worktree'sinde (`.claude/worktrees/agent-*`) main'de olmayan commit var; içerik main'e girmiş mi kontrol edilecek, kontrol edilmeden silinmez.

## Borç — toplama hataları (Görev 71c, 14 Kas 2026)
- **Bulgu:** argümansız `python -m pytest --collect-only -q` (e2e dahil) `5466 tests collected, 14 errors` verir. Resmi paket `tests --ignore=tests/e2e` ile koşar ve bu hataları görmez (Görev 71b: `5656 passed`). Düzeltme YAPILMADI; kayıt: `.tmp/reports/g71c_collect.txt`.
- **14 dosyanın hepsinde aynı ilk hata satırı:** `E   ImportError: cannot import name 'SABIT_GUN' from 'conftest' (...\tests\e2e\conftest.py)`
- **Dosyalar:** `tests/sozlesme/test_oneri_guvenlik.py`, `tests/test_budget_api.py`, `tests/test_budget_mineraller.py`, `tests/test_budget_tarih_aciklama.py`, `tests/test_curebot_v2_25d5.py`, `tests/test_curebot_v2_ajan.py`, `tests/test_curebot_v2_araclar.py`, `tests/test_curebot_v2_degismezler.py`, `tests/test_haftalik_sodyum_dilim.py`, `tests/test_llm_gunluk_tavan.py`, `tests/test_macro_cift_sayim.py`, `tests/test_ogun_tarih_kopya.py`, `tests/test_sinir_kaynagi.py`, `tests/test_sodyum_alt_sinir.py`.
- **Not (gözlem, kök neden değil):** `conftest` adı `tests/e2e/conftest.py`'ye çözülüyor; kök neden araştırılmadı.

## Borç — Görev 74 A1: paketli ürün "eser miktarda içerebilir" uyarısı H12 adlarında yok (kurucu, 17 Kas 2026)
- **Bulgu:** H12 onaylı tek bileşenli adlarda (zeytinyağı, bal, tarçın…) kart "kısıt yok" verir; paketli market ürününde etiketteki "eser miktarda … içerebilir" uyarısı bu yolda görünmez (içerik yalnız ad üzerinden çözülür).
- **Çözüm yolu:** barkod/etiket okuma (ayrı görev). O zamana dek bilinen sınır.
