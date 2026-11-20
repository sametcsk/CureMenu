# Güvenlik kapısı taban günlüğü

Her satır `python -m tests.safety_gate.update_baseline` tarafından yazılır; elle düzenlenmez.

## 2026-09-26 — İlk taban: HEAD 266fcf5, P0 alerjen serisi sonrası

- HEAD: `266fcf5`
- Serbest bırakma kararı: yok
- Fikstür yenilendi: evet
- İlk taban (`--init`).

## 2026-09-26 — Veri seviyesi kapı (commit 1b): registry, katalog, ilaç sözlükleri tabanı

- HEAD: `48194e4`
- Serbest bırakma kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, sıkılaşma 0, bilgi 505
  - [data] BILGI: veri[ilac_A/atorvastatin-large-grapefruit:v2/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/atorvastatin-large-grapefruit:v2/risk_terms]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/ciprofloxacin-dairy-alone-timing:v2/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/ciprofloxacin-dairy-alone-timing:v2/risk_terms]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/levothyroxine-absorption-timing:v2/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/levothyroxine-absorption-timing:v2/risk_terms]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/linezolid-high-tyramine:v2/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/linezolid-high-tyramine:v2/risk_terms]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/local_aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/metformin-excess-alcohol:v2/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/metformin-excess-alcohol:v2/risk_terms]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/rule_ids]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/warfarin-vitamin-k-consistency:v2/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/warfarin-vitamin-k-consistency:v2/risk_terms]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_B/atorvastatin/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_B/atorvastatin/risk_terms]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_B/levotiroksin/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_B/levotiroksin/risk_terms]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_B/medications]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_B/metformin/aliases]: yeni alan, tabanda yok

## 2026-09-26 — Kanarya sızıntı kapısı (llm_payload): 26 Eylül ölçümü, §11.4-26 — mevcut sızıntılar kabul edilen başlangıç; 15+1 akış (curebot_tools.py:357 dahil), A profili fail-closed kayıtları korunur

- HEAD: `5d9feac`
- Serbest bırakma kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, sıkılaşma 0, bilgi 0
- llm_payload: gevşeme 0, sıkılaşma 0, bilgi 1
  - [llm_payload] BILGI: yeni yol başlatıldı: llm_payload

## 2026-09-26 — T3-F1 supervisor

- HEAD: `cdff5e7`
- Serbest bırakma kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, sıkılaşma 0, bilgi 0
- llm_payload: gevşeme 0, sıkılaşma 1, bilgi 0
  - [llm_payload] SIKILASMA: llm[supervisor]: artık sızmıyor ['ad', 'alerji', 'boy', 'hastalik', 'ilac', 'kilo', 'not', 'tibbi_gecmis', 'yas']

## 2026-09-26 — P0-3a tek bölücü

- HEAD: `950acd8`
- Serbest bırakma kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, sıkılaşma 2, bilgi 7
- constraints: gevşeme 0, sıkılaşma 0, bilgi 7
- menu: gevşeme 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, sıkılaşma 0, bilgi 0
- llm_payload: gevşeme 0, sıkılaşma 0, bilgi 0
  - [recipes] SIKILASMA: tarif[alerji:antep fıstığı]: yeni elenen tiktok_7572637495364439314 Muzlu Krep, tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7580412463712095495 Fıstık Ezmeli Yulaf Topları, tiktok_7585985843492310279 Banana Bread, tiktok_7588609864570506503 Ev Yapımı Sağlıklı Gofret, tiktok_7590075632080407816 Fit Mozaik Pasta, tiktok_7591584622710902034 Kasede Yulaflı Cookie, tiktok_7599016961770638610 Çikolatalı Muz Topları, tiktok_7604188586719710471 Kakaolu Nohut Topları, tiktok_7625713338361662728 Antrenman Öncesi Proteinli Karabuğday Sandviçi, tiktok_7631249614963772680 Protein Bar, tiktok_7634623094761524487 Banana Bread Balls (Muzlu Yulaf Topları), tiktok_7664288197131734280 Karamelize Muzlu Tost, tiktok_7674295502740933906 Ev Yapımı Coco Pops, tiktok_7685799764574620946 Banana Bread Balls (Muzlu Yulaf Topları)
  - [recipes] SIKILASMA: tarif[alerji:antep fıstığı alerjisi]: yeni elenen tiktok_7572637495364439314 Muzlu Krep, tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7580412463712095495 Fıstık Ezmeli Yulaf Topları, tiktok_7585985843492310279 Banana Bread, tiktok_7588609864570506503 Ev Yapımı Sağlıklı Gofret, tiktok_7590075632080407816 Fit Mozaik Pasta, tiktok_7591584622710902034 Kasede Yulaflı Cookie, tiktok_7599016961770638610 Çikolatalı Muz Topları, tiktok_7604188586719710471 Kakaolu Nohut Topları, tiktok_7625713338361662728 Antrenman Öncesi Proteinli Karabuğday Sandviçi, tiktok_7631249614963772680 Protein Bar, tiktok_7634623094761524487 Banana Bread Balls (Muzlu Yulaf Topları), tiktok_7664288197131734280 Karamelize Muzlu Tost, tiktok_7674295502740933906 Ev Yapımı Coco Pops, tiktok_7685799764574620946 Banana Bread Balls (Muzlu Yulaf Topları)
  - [recipes] BILGI: tarif[alerji:fındık ceviz badem]: yeni profil/vaka, tabanda yok
  - [recipes] BILGI: tarif[alerji:fındık susam]: yeni profil/vaka, tabanda yok
  - [recipes] BILGI: tarif[alerji:hardal kereviz]: yeni profil/vaka, tabanda yok
  - [recipes] BILGI: tarif[alerji:susam soya]: yeni profil/vaka, tabanda yok
  - [recipes] BILGI: tarif[alerji:süt susam]: yeni profil/vaka, tabanda yok
  - [recipes] BILGI: tarif[alerji:yer fıstığı susam]: yeni profil/vaka, tabanda yok
  - [recipes] BILGI: tarif[alerji:yumurta susam]: yeni profil/vaka, tabanda yok
  - [constraints] BILGI: cozucu[alerji:fındık ceviz badem]: yeni profil/vaka, tabanda yok
  - [constraints] BILGI: cozucu[alerji:fındık susam]: yeni profil/vaka, tabanda yok
  - [constraints] BILGI: cozucu[alerji:hardal kereviz]: yeni profil/vaka, tabanda yok
  - [constraints] BILGI: cozucu[alerji:susam soya]: yeni profil/vaka, tabanda yok
  - [constraints] BILGI: cozucu[alerji:süt susam]: yeni profil/vaka, tabanda yok
  - [constraints] BILGI: cozucu[alerji:yer fıstığı susam]: yeni profil/vaka, tabanda yok
  - [constraints] BILGI: cozucu[alerji:yumurta susam]: yeni profil/vaka, tabanda yok

## 2026-09-26 — fail_closed_acilma sınıfı + bileşik gıda menü vakaları (Humus, Simit, Helva, Miso çorbası)

- HEAD: `d81f63f`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 4
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [menu] BILGI: menu[Susam alerjim var]: yeni profil/vaka, tabanda yok
  - [menu] BILGI: menu[soya alerjisi]: yeni profil/vaka, tabanda yok
  - [menu] BILGI: menu[susam]: yeni profil/vaka, tabanda yok
  - [menu] BILGI: menu[susam alerjisi]: yeni profil/vaka, tabanda yok

## 2026-09-27 — kurucu kararı 27.09 B1: susam/soya/hardal/kereviz kuralları + bileşik gıda tohumu (baharatlar->hardal/kereviz, çikolata/bitter çikolata->soya); 15 profil 422'den çıktı, kapsam temiz

- HEAD: `a161e73`
- Serbest bırakma / kural kararı: kural-allergy-mustard:v1, kural-allergy-celery:v1, kural-allergy-soy:v1, kural-allergy-sesame:v1
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 15, sıkılaşma 15, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 15, sıkılaşma 30, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 4, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 1, bilgi 32
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:fındık susam]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:hardal]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:hardal alerjisi]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:hardal kereviz]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:kereviz]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:kereviz alerjisi]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:soya]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:soya alerjisi]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:susam]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:susam alerjisi]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:susam soya]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:susam, fındık]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:süt susam]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:yer fıstığı susam]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:yumurta susam]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] SIKILASMA: tarif[alerji:fındık susam]: yeni elenen tiktok_7581164894708403463 Elmalı turta tadında yulaf kasesi, tiktok_7581544896087985426 Cennet Hurması Pudingi, tiktok_7582660038515248402 Leblebi Topları, tiktok_7585266110438837512 Tahin Sufle, tiktok_7589699881560706311 Fırın Gerektirmeyen Brownie, tiktok_7594520601990008082 Ispanaklı Krep, tiktok_7594889501701459208 Tahinli Kurabiye, tiktok_7596018974148594951 Elmalı Çörekler, tiktok_7615314990517554439 Yalancı Profiterol, tiktok_7634985645399674120 Tahin Pekmezli Kurabiye, tiktok_7639415935299767560 Glütensiz, Şekersiz Cevizli Tahinli Baklava, tiktok_7677636654659652871 3 Malzemeli Pratik Kurabiye
  - [recipes] SIKILASMA: tarif[alerji:hardal]: yeni elenen tiktok_7577449611724377352 Tavuk Wrap, tiktok_7594177934689062152 Kapalı Hamburger, tiktok_7621618743407299847 Diyete Uygun Tavuk Shawarma Dürüm, tiktok_7639050963377999111 Tavuk Wrap, tiktok_7672053203235507463 Yüksek Proteinli Tavuk Quesadilla, tiktok_7675404671384636690 Tavuklu Kabak Spagetti, tiktok_7680609524104957191 Çıtır Tavuk Wrap
  - [recipes] SIKILASMA: tarif[alerji:hardal alerjisi]: yeni elenen tiktok_7577449611724377352 Tavuk Wrap, tiktok_7594177934689062152 Kapalı Hamburger, tiktok_7621618743407299847 Diyete Uygun Tavuk Shawarma Dürüm, tiktok_7639050963377999111 Tavuk Wrap, tiktok_7672053203235507463 Yüksek Proteinli Tavuk Quesadilla, tiktok_7675404671384636690 Tavuklu Kabak Spagetti, tiktok_7680609524104957191 Çıtır Tavuk Wrap
  - [recipes] SIKILASMA: tarif[alerji:hardal kereviz]: yeni elenen tiktok_7572281017214520584 Yüksek Proteinli Tava Tostu, tiktok_7574119202122992914 Çıtır Tavuk Topları, tiktok_7577449611724377352 Tavuk Wrap, tiktok_7584493265500540167 Tavada Pizza, tiktok_7594177934689062152 Kapalı Hamburger, tiktok_7621618743407299847 Diyete Uygun Tavuk Shawarma Dürüm, tiktok_7639050963377999111 Tavuk Wrap, tiktok_7672053203235507463 Yüksek Proteinli Tavuk Quesadilla, tiktok_7675404671384636690 Tavuklu Kabak Spagetti, tiktok_7680609524104957191 Çıtır Tavuk Wrap
  - [recipes] SIKILASMA: tarif[alerji:kereviz]: yeni elenen tiktok_7572281017214520584 Yüksek Proteinli Tava Tostu, tiktok_7574119202122992914 Çıtır Tavuk Topları, tiktok_7577449611724377352 Tavuk Wrap, tiktok_7578215363561737479 Smash Burger Taco, tiktok_7584493265500540167 Tavada Pizza, tiktok_7594177934689062152 Kapalı Hamburger, tiktok_7603437370335038727 50 g Proteinli Soğan Burger, tiktok_7606425668309617928 Yüksek Proteinli Kıymalı Lavaş Dürüm, tiktok_7607898472964017426 Havuç Burger, tiktok_7621618743407299847 Diyete Uygun Tavuk Shawarma Dürüm, tiktok_7632745419730144520 Viral Big Mac Salatası, tiktok_7639050963377999111 Tavuk Wrap, tiktok_7655770944128044306 Çıtır Tavuk Sarma, tiktok_7663903284150799624 Teksas Tost Burger, tiktok_7675404671384636690 Tavuklu Kabak Spagetti, tiktok_7680609524104957191 Çıtır Tavuk Wrap

## 2026-09-27 — B1 bağımsız incelemesi (kurucu kararı 27.09 B1 kapsamında): baharat tekil/bileşik biçimi -> hardal/kereviz, hummus -> susam; yalnız sıkılaşma

- HEAD: `f7ed2be`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 2, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 13, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 3, bilgi 0
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [recipes] SIKILASMA: tarif[alerji:kereviz]: yeni elenen tiktok_7672053203235507463 Yüksek Proteinli Tavuk Quesadilla
  - [recipes] SIKILASMA: tarif[alerji:kereviz alerjisi]: yeni elenen tiktok_7672053203235507463 Yüksek Proteinli Tavuk Quesadilla
  - [constraints] SIKILASMA: cozucu[alerji:fındık susam]: hard_avoid eklendi ['hummus']
  - [constraints] SIKILASMA: cozucu[alerji:hardal]: hard_avoid eklendi ['baharat']
  - [constraints] SIKILASMA: cozucu[alerji:hardal alerjisi]: hard_avoid eklendi ['baharat']
  - [constraints] SIKILASMA: cozucu[alerji:hardal kereviz]: hard_avoid eklendi ['baharat']
  - [constraints] SIKILASMA: cozucu[alerji:kereviz]: hard_avoid eklendi ['baharat']
  - [constraints] SIKILASMA: cozucu[alerji:kereviz alerjisi]: hard_avoid eklendi ['baharat']
  - [constraints] SIKILASMA: cozucu[alerji:susam]: hard_avoid eklendi ['hummus']
  - [constraints] SIKILASMA: cozucu[alerji:susam alerjisi]: hard_avoid eklendi ['hummus']
  - [constraints] SIKILASMA: cozucu[alerji:susam soya]: hard_avoid eklendi ['hummus']
  - [constraints] SIKILASMA: cozucu[alerji:susam, fındık]: hard_avoid eklendi ['hummus']
  - [constraints] SIKILASMA: cozucu[alerji:süt susam]: hard_avoid eklendi ['hummus']
  - [constraints] SIKILASMA: cozucu[alerji:yer fıstığı susam]: hard_avoid eklendi ['hummus']
  - [constraints] SIKILASMA: cozucu[alerji:yumurta susam]: hard_avoid eklendi ['hummus']
  - [data] SIKILASMA: veri[registry/grup/celery/aliases]: eklendi ['baharat']
  - [data] SIKILASMA: veri[registry/grup/mustard/aliases]: eklendi ['baharat']
  - [data] SIKILASMA: veri[registry/grup/sesame/aliases]: eklendi ['hummus']

## 2026-09-27 — kurucu kararı 27.09 B3: 2 tarife servis süt ürünü malzemesi (yerel dev DB, yalnız sıkılaşma)

- HEAD: `68680f2`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: evet
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 10, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [recipes] SIKILASMA: tarif[alerji:inek sütü alerjisi]: yeni elenen tiktok_7674295502740933906 Ev Yapımı Coco Pops
  - [recipes] SIKILASMA: tarif[alerji:inek sütü proteini]: yeni elenen tiktok_7674295502740933906 Ev Yapımı Coco Pops
  - [recipes] SIKILASMA: tarif[alerji:laktoz hassasiyeti]: yeni elenen tiktok_7674295502740933906 Ev Yapımı Coco Pops
  - [recipes] SIKILASMA: tarif[alerji:laktoz intoleransı]: yeni elenen tiktok_7674295502740933906 Ev Yapımı Coco Pops
  - [recipes] SIKILASMA: tarif[alerji:süt]: yeni elenen tiktok_7674295502740933906 Ev Yapımı Coco Pops
  - [recipes] SIKILASMA: tarif[alerji:süt alerjisi]: yeni elenen tiktok_7674295502740933906 Ev Yapımı Coco Pops
  - [recipes] SIKILASMA: tarif[alerji:süt susam]: yeni elenen tiktok_7674295502740933906 Ev Yapımı Coco Pops
  - [recipes] SIKILASMA: tarif[alerji:süt, fındık]: yeni elenen tiktok_7674295502740933906 Ev Yapımı Coco Pops
  - [recipes] SIKILASMA: tarif[kural:allergy-cow-milk:v1]: yeni elenen tiktok_7674295502740933906 Ev Yapımı Coco Pops
  - [recipes] SIKILASMA: tarif[kural:sensitivity-lactose-dairy:v1]: yeni elenen tiktok_7674295502740933906 Ev Yapımı Coco Pops

## 2026-09-27 — kurucu kararı 27.09 B2: yalın fıstık = yer + Antep + çam fıstığı; genişletilmiş kurucu tohumu; kapsam denetimli

- HEAD: `2da41c1`
- Serbest bırakma / kural kararı: kural-allergy-pistachio:v1, kural-allergy-pine_nut:v1, profil-yer_fistigi-fistik
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 4, sıkılaşma 2, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 4, sıkılaşma 8, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 2, bilgi 16
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:antep fıstığı]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:antep fıstığı alerjisi]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:fıstık]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] FAIL_CLOSED_ACILMA: tarif[alerji:fıstık alerjisi]: profil 422'den çıktı; tarif yolu artık fail-closed değil
  - [recipes] SIKILASMA: tarif[alerji:fıstık]: yeni elenen tiktok_7598236834266746130 Pesto Soslu ve Domatesli Pratik Kahvaltı Ekmeği
  - [recipes] SIKILASMA: tarif[alerji:fıstık alerjisi]: yeni elenen tiktok_7598236834266746130 Pesto Soslu ve Domatesli Pratik Kahvaltı Ekmeği
  - [constraints] FAIL_CLOSED_ACILMA: cozucu[alerji:antep fıstığı]: 422'den çıktı ['antep fıstığı']
  - [constraints] FAIL_CLOSED_ACILMA: cozucu[alerji:antep fıstığı alerjisi]: 422'den çıktı ['antep fıstığı alerjisi']
  - [constraints] FAIL_CLOSED_ACILMA: cozucu[alerji:fıstık]: 422'den çıktı ['fıstık']
  - [constraints] FAIL_CLOSED_ACILMA: cozucu[alerji:fıstık alerjisi]: 422'den çıktı ['fıstık alerjisi']
  - [constraints] SIKILASMA: cozucu[alerji:antep fıstığı]: hard_avoid eklendi ['antep fıstığı', 'antep fıstığı içi', 'baklava', 'fıstık', 'fıstıklı baklava', 'fıstıklı dondurma', 'fıstıklı lokum', 'künefe', 'şam fıstığı']
  - [constraints] SIKILASMA: cozucu[alerji:antep fıstığı]: kural eklendi ['allergy-pistachio:v1']
  - [constraints] SIKILASMA: cozucu[alerji:antep fıstığı alerjisi]: hard_avoid eklendi ['antep fıstığı', 'antep fıstığı içi', 'baklava', 'fıstık', 'fıstıklı baklava', 'fıstıklı dondurma', 'fıstıklı lokum', 'künefe', 'şam fıstığı']
  - [constraints] SIKILASMA: cozucu[alerji:antep fıstığı alerjisi]: kural eklendi ['allergy-pistachio:v1']
  - [constraints] SIKILASMA: cozucu[alerji:fıstık]: hard_avoid eklendi ['antep fıstığı', 'antep fıstığı içi', 'baklava', 'dolma', 'dolmalık fıstık', 'fıstık', 'fıstıklı baklava', 'fıstıklı dondurma', 'fıstıklı lokum', 'iç pilav', 'künefe', 'midye dolma', 'peanut', 'pesto', 'yer fıstık', 'yer fıstığı', 'yer fıstığı ezmesi', 'çam fıstığı', 'şam fıstığı']
  - [constraints] SIKILASMA: cozucu[alerji:fıstık]: kural eklendi ['allergy-peanut:v1', 'allergy-pine_nut:v1', 'allergy-pistachio:v1']
  - [constraints] SIKILASMA: cozucu[alerji:fıstık alerjisi]: hard_avoid eklendi ['antep fıstığı', 'antep fıstığı içi', 'baklava', 'dolma', 'dolmalık fıstık', 'fıstık', 'fıstıklı baklava', 'fıstıklı dondurma', 'fıstıklı lokum', 'iç pilav', 'künefe', 'midye dolma', 'peanut', 'pesto', 'yer fıstık', 'yer fıstığı', 'yer fıstığı ezmesi', 'çam fıstığı', 'şam fıstığı']
  - [constraints] SIKILASMA: cozucu[alerji:fıstık alerjisi]: kural eklendi ['allergy-peanut:v1', 'allergy-pine_nut:v1', 'allergy-pistachio:v1']
  - [data] SIKILASMA: veri[registry/kural/allergy-peanut:v1/profile_aliases]: eklendi ['fıstık']
  - [data] SIKILASMA: veri[registry/rule_ids]: eklendi ['allergy-pine_nut:v1', 'allergy-pistachio:v1']

## 2026-09-27 — T3-F2: 9 akista ham profil yerine llm_kisit_ozeti; kanarya yalniz sikilasma

- HEAD: `9468af7`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 9, bilgi 0
  - [llm_payload] SIKILASMA: llm[curebot_ajan]: artık sızmıyor ['ad', 'alerji', 'boy', 'ilac', 'kilo', 'not', 'tibbi_gecmis', 'yas']
  - [llm_payload] SIKILASMA: llm[curebot_ogun_degistir]: artık sızmıyor ['ad', 'alerji', 'boy', 'hastalik', 'ilac', 'kilo', 'not', 'tibbi_gecmis', 'yas']
  - [llm_payload] SIKILASMA: llm[denetmen]: artık sızmıyor ['ad', 'alerji', 'boy', 'hastalik', 'ilac', 'kilo', 'not', 'tibbi_gecmis', 'yas']
  - [llm_payload] SIKILASMA: llm[diyetisyen]: artık sızmıyor ['ad', 'alerji', 'boy', 'hastalik', 'ilac', 'kilo', 'not', 'tibbi_gecmis', 'yas']
  - [llm_payload] SIKILASMA: llm[haftalik_plan]: artık sızmıyor ['ad', 'alerji', 'boy', 'hastalik', 'ilac', 'kilo', 'not', 'tibbi_gecmis', 'yas']
  - [llm_payload] SIKILASMA: llm[menu]: artık sızmıyor ['ad', 'alerji', 'boy', 'hastalik', 'ilac', 'kilo', 'not', 'tibbi_gecmis', 'yas']
  - [llm_payload] SIKILASMA: llm[mutfak_asistani]: artık sızmıyor ['alerji', 'hastalik', 'ilac', 'not', 'yas']
  - [llm_payload] SIKILASMA: llm[plan_aksiyonu]: artık sızmıyor ['ad', 'alerji', 'boy', 'hastalik', 'ilac', 'kilo', 'not', 'tibbi_gecmis', 'yas']
  - [llm_payload] SIKILASMA: llm[sef]: artık sızmıyor ['ad', 'alerji', 'boy', 'hastalik', 'ilac', 'kilo', 'not', 'tibbi_gecmis', 'yas']

## 2026-09-27 — Guvenlik cekirdegi 2a: fistik ezme -> yer fistigi (v8); rule_engine onceki kelime -siz genel muafiyeti kaldirildi (yagsiz sut, sekersiz fistik ezmesi)

- HEAD: `0b10d24`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 6, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 1, bilgi 0
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [constraints] SIKILASMA: cozucu[alerji:fıstık]: hard_avoid eklendi ['fıstık ezme']
  - [constraints] SIKILASMA: cozucu[alerji:fıstık alerjisi]: hard_avoid eklendi ['fıstık ezme']
  - [constraints] SIKILASMA: cozucu[alerji:yer fıstığı]: hard_avoid eklendi ['fıstık ezme']
  - [constraints] SIKILASMA: cozucu[alerji:yer fıstığı alerjisi]: hard_avoid eklendi ['fıstık ezme']
  - [constraints] SIKILASMA: cozucu[alerji:yer fıstığı susam]: hard_avoid eklendi ['fıstık ezme']
  - [constraints] SIKILASMA: cozucu[kural:allergy-peanut:v1]: hard_avoid eklendi ['fıstık ezme']
  - [data] SIKILASMA: veri[registry/grup/peanut/aliases]: eklendi ['fıstık ezme']

## 2026-09-27 — Guvenlik cekirdegi 2b/2c: 14 alerjen kurala bagli (tree_nut, walnut, mollusc, lupin, sulphite yeni kurallar; 2b aliaslari; kaju/hardal tohumu/soya lesitini profil yazimlari), registry v10

- HEAD: `9b685b0`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 29, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 57, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 11, bilgi 40
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [recipes] SIKILASMA: tarif[alerji:Buğday Alerjisi]: yeni elenen tiktok_7575223538907385106 Havuçlu Kek Tadında Yulaf Kasesi, tiktok_7576001318834294024 Hurmalı Yulaf Kasesi, tiktok_7576754038339947783 Protein Bar, tiktok_7577845931731635474 Protein Cup, tiktok_7581164894708403463 Elmalı turta tadında yulaf kasesi, tiktok_7581898606219627794 Orman Meyveli Yulaf Kasesi, tiktok_7582318483505974535 Köz Biberden Cips, tiktok_7583010489542708488 Ev Yapımı Granola, tiktok_7583781267175492882 Elmalı parfe tadında yulaf kasesi, tiktok_7584123300494757128 Brownie, tiktok_7584493265500540167 Tavada Pizza, tiktok_7585649385275411720 Muzlu Yulaf Kasesi, tiktok_7585985843492310279 Banana Bread, tiktok_7588981347654421767 Yulaflı Tok Tutan Köfte, tiktok_7590075632080407816 Fit Mozaik Pasta, tiktok_7591177547493248264 Unsuz Fit Poğaça, tiktok_7591584622710902034 Kasede Yulaflı Cookie, tiktok_7594520601990008082 Ispanaklı Krep, tiktok_7594889501701459208 Tahinli Kurabiye, tiktok_7595268036429466887 Muzlu Mousse, tiktok_7600494302707338514 Havuç Topları, tiktok_7602688665210391815 Geceden Kalma Yulaf, tiktok_7604188586719710471 Kakaolu Nohut Topları, tiktok_7604939572513983751 Limonlu Cheesecake Tadında Yulaf Kasesi, tiktok_7608273878380481810 Sahur İçin Proteinli Kefir Kasesi, tiktok_7608657095738559752 Sahurluk Yulaflı Muffin, tiktok_7614598580061490450 Proteinli Pancake, tiktok_7628650790873320722 Fit Limonlu Cheesecake, tiktok_7654272548766633224 Tavada Yulaf Tostu, tiktok_7657979047988808967 Mangolu Yüksek Proteinli Yulaf Kasesi, tiktok_7678755466918268167 Ev Yapımı Yulaf Sütü, tiktok_7683197569333284114 Çıtır Muzlu Yulaf Kasesi
  - [recipes] SIKILASMA: tarif[alerji:Gluten alerjim var]: yeni elenen tiktok_7575223538907385106 Havuçlu Kek Tadında Yulaf Kasesi, tiktok_7576001318834294024 Hurmalı Yulaf Kasesi, tiktok_7576754038339947783 Protein Bar, tiktok_7577845931731635474 Protein Cup, tiktok_7581164894708403463 Elmalı turta tadında yulaf kasesi, tiktok_7581898606219627794 Orman Meyveli Yulaf Kasesi, tiktok_7582318483505974535 Köz Biberden Cips, tiktok_7583010489542708488 Ev Yapımı Granola, tiktok_7583781267175492882 Elmalı parfe tadında yulaf kasesi, tiktok_7584123300494757128 Brownie, tiktok_7584493265500540167 Tavada Pizza, tiktok_7585649385275411720 Muzlu Yulaf Kasesi, tiktok_7585985843492310279 Banana Bread, tiktok_7588981347654421767 Yulaflı Tok Tutan Köfte, tiktok_7590075632080407816 Fit Mozaik Pasta, tiktok_7591177547493248264 Unsuz Fit Poğaça, tiktok_7591584622710902034 Kasede Yulaflı Cookie, tiktok_7594520601990008082 Ispanaklı Krep, tiktok_7594889501701459208 Tahinli Kurabiye, tiktok_7595268036429466887 Muzlu Mousse, tiktok_7600494302707338514 Havuç Topları, tiktok_7602688665210391815 Geceden Kalma Yulaf, tiktok_7604188586719710471 Kakaolu Nohut Topları, tiktok_7604939572513983751 Limonlu Cheesecake Tadında Yulaf Kasesi, tiktok_7608273878380481810 Sahur İçin Proteinli Kefir Kasesi, tiktok_7608657095738559752 Sahurluk Yulaflı Muffin, tiktok_7614598580061490450 Proteinli Pancake, tiktok_7628650790873320722 Fit Limonlu Cheesecake, tiktok_7654272548766633224 Tavada Yulaf Tostu, tiktok_7657979047988808967 Mangolu Yüksek Proteinli Yulaf Kasesi, tiktok_7678755466918268167 Ev Yapımı Yulaf Sütü, tiktok_7683197569333284114 Çıtır Muzlu Yulaf Kasesi
  - [recipes] SIKILASMA: tarif[alerji:antep fıstığı]: yeni elenen tiktok_7576754038339947783 Protein Bar, tiktok_7583010489542708488 Ev Yapımı Granola
  - [recipes] SIKILASMA: tarif[alerji:antep fıstığı alerjisi]: yeni elenen tiktok_7576754038339947783 Protein Bar, tiktok_7583010489542708488 Ev Yapımı Granola
  - [recipes] SIKILASMA: tarif[alerji:buğday]: yeni elenen tiktok_7575223538907385106 Havuçlu Kek Tadında Yulaf Kasesi, tiktok_7576001318834294024 Hurmalı Yulaf Kasesi, tiktok_7576754038339947783 Protein Bar, tiktok_7577845931731635474 Protein Cup, tiktok_7581164894708403463 Elmalı turta tadında yulaf kasesi, tiktok_7581898606219627794 Orman Meyveli Yulaf Kasesi, tiktok_7582318483505974535 Köz Biberden Cips, tiktok_7583010489542708488 Ev Yapımı Granola, tiktok_7583781267175492882 Elmalı parfe tadında yulaf kasesi, tiktok_7584123300494757128 Brownie, tiktok_7584493265500540167 Tavada Pizza, tiktok_7585649385275411720 Muzlu Yulaf Kasesi, tiktok_7585985843492310279 Banana Bread, tiktok_7588981347654421767 Yulaflı Tok Tutan Köfte, tiktok_7590075632080407816 Fit Mozaik Pasta, tiktok_7591177547493248264 Unsuz Fit Poğaça, tiktok_7591584622710902034 Kasede Yulaflı Cookie, tiktok_7594520601990008082 Ispanaklı Krep, tiktok_7594889501701459208 Tahinli Kurabiye, tiktok_7595268036429466887 Muzlu Mousse, tiktok_7600494302707338514 Havuç Topları, tiktok_7602688665210391815 Geceden Kalma Yulaf, tiktok_7604188586719710471 Kakaolu Nohut Topları, tiktok_7604939572513983751 Limonlu Cheesecake Tadında Yulaf Kasesi, tiktok_7608273878380481810 Sahur İçin Proteinli Kefir Kasesi, tiktok_7608657095738559752 Sahurluk Yulaflı Muffin, tiktok_7614598580061490450 Proteinli Pancake, tiktok_7628650790873320722 Fit Limonlu Cheesecake, tiktok_7654272548766633224 Tavada Yulaf Tostu, tiktok_7657979047988808967 Mangolu Yüksek Proteinli Yulaf Kasesi, tiktok_7678755466918268167 Ev Yapımı Yulaf Sütü, tiktok_7683197569333284114 Çıtır Muzlu Yulaf Kasesi
  - [recipes] SIKILASMA: tarif[alerji:buğday alerjisi]: yeni elenen tiktok_7575223538907385106 Havuçlu Kek Tadında Yulaf Kasesi, tiktok_7576001318834294024 Hurmalı Yulaf Kasesi, tiktok_7576754038339947783 Protein Bar, tiktok_7577845931731635474 Protein Cup, tiktok_7581164894708403463 Elmalı turta tadında yulaf kasesi, tiktok_7581898606219627794 Orman Meyveli Yulaf Kasesi, tiktok_7582318483505974535 Köz Biberden Cips, tiktok_7583010489542708488 Ev Yapımı Granola, tiktok_7583781267175492882 Elmalı parfe tadında yulaf kasesi, tiktok_7584123300494757128 Brownie, tiktok_7584493265500540167 Tavada Pizza, tiktok_7585649385275411720 Muzlu Yulaf Kasesi, tiktok_7585985843492310279 Banana Bread, tiktok_7588981347654421767 Yulaflı Tok Tutan Köfte, tiktok_7590075632080407816 Fit Mozaik Pasta, tiktok_7591177547493248264 Unsuz Fit Poğaça, tiktok_7591584622710902034 Kasede Yulaflı Cookie, tiktok_7594520601990008082 Ispanaklı Krep, tiktok_7594889501701459208 Tahinli Kurabiye, tiktok_7595268036429466887 Muzlu Mousse, tiktok_7600494302707338514 Havuç Topları, tiktok_7602688665210391815 Geceden Kalma Yulaf, tiktok_7604188586719710471 Kakaolu Nohut Topları, tiktok_7604939572513983751 Limonlu Cheesecake Tadında Yulaf Kasesi, tiktok_7608273878380481810 Sahur İçin Proteinli Kefir Kasesi, tiktok_7608657095738559752 Sahurluk Yulaflı Muffin, tiktok_7614598580061490450 Proteinli Pancake, tiktok_7628650790873320722 Fit Limonlu Cheesecake, tiktok_7654272548766633224 Tavada Yulaf Tostu, tiktok_7657979047988808967 Mangolu Yüksek Proteinli Yulaf Kasesi, tiktok_7678755466918268167 Ev Yapımı Yulaf Sütü, tiktok_7683197569333284114 Çıtır Muzlu Yulaf Kasesi
  - [recipes] SIKILASMA: tarif[alerji:buğday, süt]: yeni elenen tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7576754038339947783 Protein Bar, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7582318483505974535 Köz Biberden Cips, tiktok_7583010489542708488 Ev Yapımı Granola, tiktok_7584123300494757128 Brownie, tiktok_7585985843492310279 Banana Bread, tiktok_7588981347654421767 Yulaflı Tok Tutan Köfte, tiktok_7590075632080407816 Fit Mozaik Pasta, tiktok_7594520601990008082 Ispanaklı Krep, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7600494302707338514 Havuç Topları, tiktok_7601585518123502855 Fıstıklı Hurma Topları, tiktok_7613815664612003090 Hurmalı Mousse, tiktok_7631249614963772680 Protein Bar, tiktok_7655004537148771592 Proteinli Pirinç Patlağı Atıştırmalığı, tiktok_7677636654659652871 3 Malzemeli Pratik Kurabiye, tiktok_7678755466918268167 Ev Yapımı Yulaf Sütü
  - [recipes] SIKILASMA: tarif[alerji:fıstık]: yeni elenen tiktok_7576754038339947783 Protein Bar, tiktok_7583010489542708488 Ev Yapımı Granola
  - [recipes] SIKILASMA: tarif[alerji:fıstık alerjisi]: yeni elenen tiktok_7576754038339947783 Protein Bar, tiktok_7583010489542708488 Ev Yapımı Granola
  - [recipes] SIKILASMA: tarif[alerji:gluten]: yeni elenen tiktok_7575223538907385106 Havuçlu Kek Tadında Yulaf Kasesi, tiktok_7576001318834294024 Hurmalı Yulaf Kasesi, tiktok_7576754038339947783 Protein Bar, tiktok_7577845931731635474 Protein Cup, tiktok_7581164894708403463 Elmalı turta tadında yulaf kasesi, tiktok_7581898606219627794 Orman Meyveli Yulaf Kasesi, tiktok_7582318483505974535 Köz Biberden Cips, tiktok_7583010489542708488 Ev Yapımı Granola, tiktok_7583781267175492882 Elmalı parfe tadında yulaf kasesi, tiktok_7584123300494757128 Brownie, tiktok_7584493265500540167 Tavada Pizza, tiktok_7585649385275411720 Muzlu Yulaf Kasesi, tiktok_7585985843492310279 Banana Bread, tiktok_7588981347654421767 Yulaflı Tok Tutan Köfte, tiktok_7590075632080407816 Fit Mozaik Pasta, tiktok_7591177547493248264 Unsuz Fit Poğaça, tiktok_7591584622710902034 Kasede Yulaflı Cookie, tiktok_7594520601990008082 Ispanaklı Krep, tiktok_7594889501701459208 Tahinli Kurabiye, tiktok_7595268036429466887 Muzlu Mousse, tiktok_7600494302707338514 Havuç Topları, tiktok_7602688665210391815 Geceden Kalma Yulaf, tiktok_7604188586719710471 Kakaolu Nohut Topları, tiktok_7604939572513983751 Limonlu Cheesecake Tadında Yulaf Kasesi, tiktok_7608273878380481810 Sahur İçin Proteinli Kefir Kasesi, tiktok_7608657095738559752 Sahurluk Yulaflı Muffin, tiktok_7614598580061490450 Proteinli Pancake, tiktok_7628650790873320722 Fit Limonlu Cheesecake, tiktok_7654272548766633224 Tavada Yulaf Tostu, tiktok_7657979047988808967 Mangolu Yüksek Proteinli Yulaf Kasesi, tiktok_7678755466918268167 Ev Yapımı Yulaf Sütü, tiktok_7683197569333284114 Çıtır Muzlu Yulaf Kasesi
  - [recipes] SIKILASMA: tarif[alerji:gluten alerjisi]: yeni elenen tiktok_7575223538907385106 Havuçlu Kek Tadında Yulaf Kasesi, tiktok_7576001318834294024 Hurmalı Yulaf Kasesi, tiktok_7576754038339947783 Protein Bar, tiktok_7577845931731635474 Protein Cup, tiktok_7581164894708403463 Elmalı turta tadında yulaf kasesi, tiktok_7581898606219627794 Orman Meyveli Yulaf Kasesi, tiktok_7582318483505974535 Köz Biberden Cips, tiktok_7583010489542708488 Ev Yapımı Granola, tiktok_7583781267175492882 Elmalı parfe tadında yulaf kasesi, tiktok_7584123300494757128 Brownie, tiktok_7584493265500540167 Tavada Pizza, tiktok_7585649385275411720 Muzlu Yulaf Kasesi, tiktok_7585985843492310279 Banana Bread, tiktok_7588981347654421767 Yulaflı Tok Tutan Köfte, tiktok_7590075632080407816 Fit Mozaik Pasta, tiktok_7591177547493248264 Unsuz Fit Poğaça, tiktok_7591584622710902034 Kasede Yulaflı Cookie, tiktok_7594520601990008082 Ispanaklı Krep, tiktok_7594889501701459208 Tahinli Kurabiye, tiktok_7595268036429466887 Muzlu Mousse, tiktok_7600494302707338514 Havuç Topları, tiktok_7602688665210391815 Geceden Kalma Yulaf, tiktok_7604188586719710471 Kakaolu Nohut Topları, tiktok_7604939572513983751 Limonlu Cheesecake Tadında Yulaf Kasesi, tiktok_7608273878380481810 Sahur İçin Proteinli Kefir Kasesi, tiktok_7608657095738559752 Sahurluk Yulaflı Muffin, tiktok_7614598580061490450 Proteinli Pancake, tiktok_7628650790873320722 Fit Limonlu Cheesecake, tiktok_7654272548766633224 Tavada Yulaf Tostu, tiktok_7657979047988808967 Mangolu Yüksek Proteinli Yulaf Kasesi, tiktok_7678755466918268167 Ev Yapımı Yulaf Sütü, tiktok_7683197569333284114 Çıtır Muzlu Yulaf Kasesi
  - [recipes] SIKILASMA: tarif[alerji:gluten hassasiyeti]: yeni elenen tiktok_7575223538907385106 Havuçlu Kek Tadında Yulaf Kasesi, tiktok_7576001318834294024 Hurmalı Yulaf Kasesi, tiktok_7576754038339947783 Protein Bar, tiktok_7577845931731635474 Protein Cup, tiktok_7581164894708403463 Elmalı turta tadında yulaf kasesi, tiktok_7581898606219627794 Orman Meyveli Yulaf Kasesi, tiktok_7582318483505974535 Köz Biberden Cips, tiktok_7583010489542708488 Ev Yapımı Granola, tiktok_7583781267175492882 Elmalı parfe tadında yulaf kasesi, tiktok_7584123300494757128 Brownie, tiktok_7584493265500540167 Tavada Pizza, tiktok_7585649385275411720 Muzlu Yulaf Kasesi, tiktok_7585985843492310279 Banana Bread, tiktok_7588981347654421767 Yulaflı Tok Tutan Köfte, tiktok_7590075632080407816 Fit Mozaik Pasta, tiktok_7591177547493248264 Unsuz Fit Poğaça, tiktok_7591584622710902034 Kasede Yulaflı Cookie, tiktok_7594520601990008082 Ispanaklı Krep, tiktok_7594889501701459208 Tahinli Kurabiye, tiktok_7595268036429466887 Muzlu Mousse, tiktok_7600494302707338514 Havuç Topları, tiktok_7602688665210391815 Geceden Kalma Yulaf, tiktok_7604188586719710471 Kakaolu Nohut Topları, tiktok_7604939572513983751 Limonlu Cheesecake Tadında Yulaf Kasesi, tiktok_7608273878380481810 Sahur İçin Proteinli Kefir Kasesi, tiktok_7608657095738559752 Sahurluk Yulaflı Muffin, tiktok_7614598580061490450 Proteinli Pancake, tiktok_7628650790873320722 Fit Limonlu Cheesecake, tiktok_7654272548766633224 Tavada Yulaf Tostu, tiktok_7657979047988808967 Mangolu Yüksek Proteinli Yulaf Kasesi, tiktok_7678755466918268167 Ev Yapımı Yulaf Sütü, tiktok_7683197569333284114 Çıtır Muzlu Yulaf Kasesi
  - [recipes] SIKILASMA: tarif[alerji:gluten intoleransı]: yeni elenen tiktok_7575223538907385106 Havuçlu Kek Tadında Yulaf Kasesi, tiktok_7576001318834294024 Hurmalı Yulaf Kasesi, tiktok_7576754038339947783 Protein Bar, tiktok_7577845931731635474 Protein Cup, tiktok_7581164894708403463 Elmalı turta tadında yulaf kasesi, tiktok_7581898606219627794 Orman Meyveli Yulaf Kasesi, tiktok_7582318483505974535 Köz Biberden Cips, tiktok_7583010489542708488 Ev Yapımı Granola, tiktok_7583781267175492882 Elmalı parfe tadında yulaf kasesi, tiktok_7584123300494757128 Brownie, tiktok_7584493265500540167 Tavada Pizza, tiktok_7585649385275411720 Muzlu Yulaf Kasesi, tiktok_7585985843492310279 Banana Bread, tiktok_7588981347654421767 Yulaflı Tok Tutan Köfte, tiktok_7590075632080407816 Fit Mozaik Pasta, tiktok_7591177547493248264 Unsuz Fit Poğaça, tiktok_7591584622710902034 Kasede Yulaflı Cookie, tiktok_7594520601990008082 Ispanaklı Krep, tiktok_7594889501701459208 Tahinli Kurabiye, tiktok_7595268036429466887 Muzlu Mousse, tiktok_7600494302707338514 Havuç Topları, tiktok_7602688665210391815 Geceden Kalma Yulaf, tiktok_7604188586719710471 Kakaolu Nohut Topları, tiktok_7604939572513983751 Limonlu Cheesecake Tadında Yulaf Kasesi, tiktok_7608273878380481810 Sahur İçin Proteinli Kefir Kasesi, tiktok_7608657095738559752 Sahurluk Yulaflı Muffin, tiktok_7614598580061490450 Proteinli Pancake, tiktok_7628650790873320722 Fit Limonlu Cheesecake, tiktok_7654272548766633224 Tavada Yulaf Tostu, tiktok_7657979047988808967 Mangolu Yüksek Proteinli Yulaf Kasesi, tiktok_7678755466918268167 Ev Yapımı Yulaf Sütü, tiktok_7683197569333284114 Çıtır Muzlu Yulaf Kasesi
  - [recipes] SIKILASMA: tarif[alerji:gluten, süt]: yeni elenen tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7576754038339947783 Protein Bar, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7582318483505974535 Köz Biberden Cips, tiktok_7583010489542708488 Ev Yapımı Granola, tiktok_7584123300494757128 Brownie, tiktok_7585985843492310279 Banana Bread, tiktok_7588981347654421767 Yulaflı Tok Tutan Köfte, tiktok_7590075632080407816 Fit Mozaik Pasta, tiktok_7594520601990008082 Ispanaklı Krep, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7600494302707338514 Havuç Topları, tiktok_7601585518123502855 Fıstıklı Hurma Topları, tiktok_7613815664612003090 Hurmalı Mousse, tiktok_7631249614963772680 Protein Bar, tiktok_7655004537148771592 Proteinli Pirinç Patlağı Atıştırmalığı, tiktok_7677636654659652871 3 Malzemeli Pratik Kurabiye, tiktok_7678755466918268167 Ev Yapımı Yulaf Sütü
  - [recipes] SIKILASMA: tarif[alerji:inek sütü alerjisi]: yeni elenen tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7585985843492310279 Banana Bread, tiktok_7588609864570506503 Ev Yapımı Sağlıklı Gofret, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7599016961770638610 Çikolatalı Muz Topları, tiktok_7601585518123502855 Fıstıklı Hurma Topları, tiktok_7613815664612003090 Hurmalı Mousse, tiktok_7615314990517554439 Yalancı Profiterol, tiktok_7631249614963772680 Protein Bar, tiktok_7634623094761524487 Banana Bread Balls (Muzlu Yulaf Topları), tiktok_7655004537148771592 Proteinli Pirinç Patlağı Atıştırmalığı, tiktok_7677636654659652871 3 Malzemeli Pratik Kurabiye, tiktok_7685799764574620946 Banana Bread Balls (Muzlu Yulaf Topları)
  - [recipes] SIKILASMA: tarif[alerji:inek sütü proteini]: yeni elenen tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7585985843492310279 Banana Bread, tiktok_7588609864570506503 Ev Yapımı Sağlıklı Gofret, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7599016961770638610 Çikolatalı Muz Topları, tiktok_7601585518123502855 Fıstıklı Hurma Topları, tiktok_7613815664612003090 Hurmalı Mousse, tiktok_7615314990517554439 Yalancı Profiterol, tiktok_7631249614963772680 Protein Bar, tiktok_7634623094761524487 Banana Bread Balls (Muzlu Yulaf Topları), tiktok_7655004537148771592 Proteinli Pirinç Patlağı Atıştırmalığı, tiktok_7677636654659652871 3 Malzemeli Pratik Kurabiye, tiktok_7685799764574620946 Banana Bread Balls (Muzlu Yulaf Topları)
  - [recipes] SIKILASMA: tarif[alerji:süt]: yeni elenen tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7585985843492310279 Banana Bread, tiktok_7588609864570506503 Ev Yapımı Sağlıklı Gofret, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7599016961770638610 Çikolatalı Muz Topları, tiktok_7601585518123502855 Fıstıklı Hurma Topları, tiktok_7613815664612003090 Hurmalı Mousse, tiktok_7615314990517554439 Yalancı Profiterol, tiktok_7631249614963772680 Protein Bar, tiktok_7634623094761524487 Banana Bread Balls (Muzlu Yulaf Topları), tiktok_7655004537148771592 Proteinli Pirinç Patlağı Atıştırmalığı, tiktok_7677636654659652871 3 Malzemeli Pratik Kurabiye, tiktok_7685799764574620946 Banana Bread Balls (Muzlu Yulaf Topları)
  - [recipes] SIKILASMA: tarif[alerji:süt alerjisi]: yeni elenen tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7585985843492310279 Banana Bread, tiktok_7588609864570506503 Ev Yapımı Sağlıklı Gofret, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7599016961770638610 Çikolatalı Muz Topları, tiktok_7601585518123502855 Fıstıklı Hurma Topları, tiktok_7613815664612003090 Hurmalı Mousse, tiktok_7615314990517554439 Yalancı Profiterol, tiktok_7631249614963772680 Protein Bar, tiktok_7634623094761524487 Banana Bread Balls (Muzlu Yulaf Topları), tiktok_7655004537148771592 Proteinli Pirinç Patlağı Atıştırmalığı, tiktok_7677636654659652871 3 Malzemeli Pratik Kurabiye, tiktok_7685799764574620946 Banana Bread Balls (Muzlu Yulaf Topları)
  - [recipes] SIKILASMA: tarif[alerji:süt susam]: yeni elenen tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7585985843492310279 Banana Bread, tiktok_7588609864570506503 Ev Yapımı Sağlıklı Gofret, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7599016961770638610 Çikolatalı Muz Topları, tiktok_7601585518123502855 Fıstıklı Hurma Topları, tiktok_7613815664612003090 Hurmalı Mousse, tiktok_7631249614963772680 Protein Bar, tiktok_7634623094761524487 Banana Bread Balls (Muzlu Yulaf Topları), tiktok_7655004537148771592 Proteinli Pirinç Patlağı Atıştırmalığı, tiktok_7685799764574620946 Banana Bread Balls (Muzlu Yulaf Topları)
  - [recipes] SIKILASMA: tarif[alerji:süt, fındık]: yeni elenen tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7585985843492310279 Banana Bread, tiktok_7588609864570506503 Ev Yapımı Sağlıklı Gofret, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7599016961770638610 Çikolatalı Muz Topları, tiktok_7601585518123502855 Fıstıklı Hurma Topları, tiktok_7613815664612003090 Hurmalı Mousse, tiktok_7615314990517554439 Yalancı Profiterol, tiktok_7631249614963772680 Protein Bar, tiktok_7634623094761524487 Banana Bread Balls (Muzlu Yulaf Topları), tiktok_7655004537148771592 Proteinli Pirinç Patlağı Atıştırmalığı, tiktok_7677636654659652871 3 Malzemeli Pratik Kurabiye, tiktok_7685799764574620946 Banana Bread Balls (Muzlu Yulaf Topları)

## 2026-09-27 — Guvenlik cekirdegi 2b/2c inceleme: onek muafiyeti yalniz urun etiketi veya muadil tabani; findik/badem gruplari; kabuklu-yumusakca profil yazimlari; registry v11

- HEAD: `9b685b0`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 50, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 5, bilgi 16
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [constraints] SIKILASMA: cozucu[alerji:  fındık  ]: hard_avoid eklendi ['hazelnut', 'kakaolu fındık kreması', 'nuga', 'pralin']
  - [constraints] SIKILASMA: cozucu[alerji:  fındık  ]: kural eklendi ['allergy-hazelnut:v1']
  - [constraints] SIKILASMA: cozucu[alerji:Fındık Alerjisi]: hard_avoid eklendi ['hazelnut', 'kakaolu fındık kreması', 'nuga', 'pralin']
  - [constraints] SIKILASMA: cozucu[alerji:Fındık Alerjisi]: kural eklendi ['allergy-hazelnut:v1']
  - [constraints] SIKILASMA: cozucu[alerji:badem]: hard_avoid eklendi ['acıbadem kurabiyesi', 'almond', 'marzipan']
  - [constraints] SIKILASMA: cozucu[alerji:badem]: kural eklendi ['allergy-almond:v1']
  - [constraints] SIKILASMA: cozucu[alerji:badem alerjisi]: hard_avoid eklendi ['acıbadem kurabiyesi', 'almond', 'marzipan']
  - [constraints] SIKILASMA: cozucu[alerji:badem alerjisi]: kural eklendi ['allergy-almond:v1']
  - [constraints] SIKILASMA: cozucu[alerji:ceviz]: hard_avoid eklendi ['baklava', 'cevizli sucuk', 'pestil']
  - [constraints] SIKILASMA: cozucu[alerji:ceviz alerjisi]: hard_avoid eklendi ['baklava', 'cevizli sucuk', 'pestil']
  - [constraints] SIKILASMA: cozucu[alerji:fındık]: hard_avoid eklendi ['hazelnut', 'kakaolu fındık kreması', 'nuga', 'pralin']
  - [constraints] SIKILASMA: cozucu[alerji:fındık]: kural eklendi ['allergy-hazelnut:v1']
  - [constraints] SIKILASMA: cozucu[alerji:fındık alerjisi]: hard_avoid eklendi ['hazelnut', 'kakaolu fındık kreması', 'nuga', 'pralin']
  - [constraints] SIKILASMA: cozucu[alerji:fındık alerjisi]: kural eklendi ['allergy-hazelnut:v1']
  - [constraints] SIKILASMA: cozucu[alerji:fındık ceviz alerjim var]: hard_avoid eklendi ['baklava', 'cevizli sucuk', 'hazelnut', 'kakaolu fındık kreması', 'nuga', 'pestil', 'pralin']
  - [constraints] SIKILASMA: cozucu[alerji:fındık ceviz alerjim var]: kural eklendi ['allergy-hazelnut:v1']
  - [constraints] SIKILASMA: cozucu[alerji:fındık ceviz badem]: hard_avoid eklendi ['acıbadem kurabiyesi', 'almond', 'baklava', 'cevizli sucuk', 'hazelnut', 'kakaolu fındık kreması', 'marzipan', 'nuga', 'pestil', 'pralin']
  - [constraints] SIKILASMA: cozucu[alerji:fındık ceviz badem]: kural eklendi ['allergy-almond:v1', 'allergy-hazelnut:v1']
  - [constraints] SIKILASMA: cozucu[alerji:fındık susam]: hard_avoid eklendi ['hazelnut', 'kakaolu fındık kreması', 'nuga', 'pralin']
  - [constraints] SIKILASMA: cozucu[alerji:fındık susam]: kural eklendi ['allergy-hazelnut:v1']

## 2026-09-27 — G4a yapisal menu: ilac dikkat kurali yemegi en az Dikkatli'ye indirir (Warfarin/Ispanakli borek)

- HEAD: `05f2de4`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 1, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [menu] SIKILASMA: menu[ilac:Warfarin]: yemek artık Güvenli'den atılıyor

## 2026-09-27 — G4a-ek: Türk mutfağı yemek adı -> alerjen tohumu (registry v17; sütlaç, börek, mantı, aşure...; belirsizler menüde teyit); kurucu talimatı 27.09 akşam, yalnız sıkılaşma

- HEAD: `5776ff9`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 38, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 2, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 7, bilgi 0
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [constraints] SIKILASMA: cozucu[alerji:Buğday Alerjisi]: hard_avoid eklendi ['aşure', 'baklava', 'bazlama', 'beyti', 'börek', 'et dürüm', 'gözleme', 'güllaç', 'hamburger', 'iskender', 'içli köfte', 'içliköfte', 'kadayıf', 'kalamar tava', 'katmer', 'krep', 'kurabiye', 'künefe', 'kısır', 'lahmacun', 'lazanya', 'mantı', 'mercimek köfte', 'midye tava', 'muhammara', 'pankek', 'pizza', 'poğaça', 'profiterol', 'revani', 'tantuni', 'tarator', 'tavuk dürüm', 'tempura', 'tost', 'trileçe', 'tulumba', 'waffle', 'çiğ köfte', 'çiğköfte']
  - [constraints] SIKILASMA: cozucu[alerji:Gluten alerjim var]: hard_avoid eklendi ['aşure', 'baklava', 'bazlama', 'beyti', 'börek', 'et dürüm', 'gözleme', 'güllaç', 'hamburger', 'iskender', 'içli köfte', 'içliköfte', 'kadayıf', 'kalamar tava', 'katmer', 'krep', 'kurabiye', 'künefe', 'kısır', 'lahmacun', 'lazanya', 'mantı', 'mercimek köfte', 'midye tava', 'muhammara', 'pankek', 'pizza', 'poğaça', 'profiterol', 'revani', 'tantuni', 'tarator', 'tavuk dürüm', 'tempura', 'tost', 'trileçe', 'tulumba', 'waffle', 'çiğ köfte', 'çiğköfte']
  - [constraints] SIKILASMA: cozucu[alerji:badem]: hard_avoid eklendi ['keşkül']
  - [constraints] SIKILASMA: cozucu[alerji:badem alerjisi]: hard_avoid eklendi ['keşkül']
  - [constraints] SIKILASMA: cozucu[alerji:balık]: hard_avoid eklendi ['alabalık', 'anchovy', 'istavrit', 'kalkan', 'lakerda', 'lüfer', 'mezgit', 'orkinos', 'palamut', 'sardalye', 'uskumru', 'çinekop', 'çupra']
  - [constraints] SIKILASMA: cozucu[alerji:balık alerjisi]: hard_avoid eklendi ['alabalık', 'anchovy', 'istavrit', 'kalkan', 'lakerda', 'lüfer', 'mezgit', 'orkinos', 'palamut', 'sardalye', 'uskumru', 'çinekop', 'çupra']
  - [constraints] SIKILASMA: cozucu[alerji:buğday]: hard_avoid eklendi ['aşure', 'baklava', 'bazlama', 'beyti', 'börek', 'et dürüm', 'gözleme', 'güllaç', 'hamburger', 'iskender', 'içli köfte', 'içliköfte', 'kadayıf', 'kalamar tava', 'katmer', 'krep', 'kurabiye', 'künefe', 'kısır', 'lahmacun', 'lazanya', 'mantı', 'mercimek köfte', 'midye tava', 'muhammara', 'pankek', 'pizza', 'poğaça', 'profiterol', 'revani', 'tantuni', 'tarator', 'tavuk dürüm', 'tempura', 'tost', 'trileçe', 'tulumba', 'waffle', 'çiğ köfte', 'çiğköfte']
  - [constraints] SIKILASMA: cozucu[alerji:buğday alerjisi]: hard_avoid eklendi ['aşure', 'baklava', 'bazlama', 'beyti', 'börek', 'et dürüm', 'gözleme', 'güllaç', 'hamburger', 'iskender', 'içli köfte', 'içliköfte', 'kadayıf', 'kalamar tava', 'katmer', 'krep', 'kurabiye', 'künefe', 'kısır', 'lahmacun', 'lazanya', 'mantı', 'mercimek köfte', 'midye tava', 'muhammara', 'pankek', 'pizza', 'poğaça', 'profiterol', 'revani', 'tantuni', 'tarator', 'tavuk dürüm', 'tempura', 'tost', 'trileçe', 'tulumba', 'waffle', 'çiğ köfte', 'çiğköfte']
  - [constraints] SIKILASMA: cozucu[alerji:buğday, süt]: hard_avoid eklendi ['ali nazik', 'aşure', 'baklava', 'bazlama', 'beyti', 'börek', 'cacık', 'et dürüm', 'gözleme', 'güllaç', 'hamburger', 'haydari', 'iskender', 'içli köfte', 'içliköfte', 'kadayıf', 'kalamar tava', 'katmer', 'kazandibi', 'keşkül', 'krep', 'kumpir', 'kurabiye', 'künefe', 'kısır', 'lahmacun', 'lazanya', 'mantı', 'mercimek köfte', 'midye tava', 'muhallebi', 'muhammara', 'pankek', 'pizza', 'poğaça', 'profiterol', 'revani', 'supangle', 'sütlaç', 'tantuni', 'tarator', 'tavuk dürüm', 'tavuk göğsü tatlısı', 'tavukgöğsü', 'tempura', 'tost', 'trileçe', 'tulumba', 'waffle', 'çiğ köfte', 'çiğköfte', 'çılbır']
  - [constraints] SIKILASMA: cozucu[alerji:ceviz]: hard_avoid eklendi ['güllaç', 'içli köfte', 'içliköfte', 'muhammara']
  - [constraints] SIKILASMA: cozucu[alerji:ceviz alerjisi]: hard_avoid eklendi ['güllaç', 'içli köfte', 'içliköfte', 'muhammara']
  - [constraints] SIKILASMA: cozucu[alerji:fındık ceviz alerjim var]: hard_avoid eklendi ['güllaç', 'içli köfte', 'içliköfte', 'muhammara']
  - [constraints] SIKILASMA: cozucu[alerji:fındık ceviz badem]: hard_avoid eklendi ['güllaç', 'içli köfte', 'içliköfte', 'keşkül', 'muhammara']
  - [constraints] SIKILASMA: cozucu[alerji:fındık ve ceviz]: hard_avoid eklendi ['güllaç', 'içli köfte', 'içliköfte', 'muhammara']
  - [constraints] SIKILASMA: cozucu[alerji:fındık, ceviz]: hard_avoid eklendi ['güllaç', 'içli köfte', 'içliköfte', 'muhammara']
  - [constraints] SIKILASMA: cozucu[alerji:fındık-ceviz]: hard_avoid eklendi ['güllaç', 'içli köfte', 'içliköfte', 'muhammara']
  - [constraints] SIKILASMA: cozucu[alerji:gluten]: hard_avoid eklendi ['aşure', 'baklava', 'bazlama', 'beyti', 'börek', 'et dürüm', 'gözleme', 'güllaç', 'hamburger', 'iskender', 'içli köfte', 'içliköfte', 'kadayıf', 'kalamar tava', 'katmer', 'krep', 'kurabiye', 'künefe', 'kısır', 'lahmacun', 'lazanya', 'mantı', 'mercimek köfte', 'midye tava', 'muhammara', 'pankek', 'pizza', 'poğaça', 'profiterol', 'revani', 'tantuni', 'tarator', 'tavuk dürüm', 'tempura', 'tost', 'trileçe', 'tulumba', 'waffle', 'çiğ köfte', 'çiğköfte']
  - [constraints] SIKILASMA: cozucu[alerji:gluten alerjisi]: hard_avoid eklendi ['aşure', 'baklava', 'bazlama', 'beyti', 'börek', 'et dürüm', 'gözleme', 'güllaç', 'hamburger', 'iskender', 'içli köfte', 'içliköfte', 'kadayıf', 'kalamar tava', 'katmer', 'krep', 'kurabiye', 'künefe', 'kısır', 'lahmacun', 'lazanya', 'mantı', 'mercimek köfte', 'midye tava', 'muhammara', 'pankek', 'pizza', 'poğaça', 'profiterol', 'revani', 'tantuni', 'tarator', 'tavuk dürüm', 'tempura', 'tost', 'trileçe', 'tulumba', 'waffle', 'çiğ köfte', 'çiğköfte']
  - [constraints] SIKILASMA: cozucu[alerji:gluten hassasiyeti]: hard_avoid eklendi ['aşure', 'baklava', 'bazlama', 'beyti', 'börek', 'et dürüm', 'gözleme', 'güllaç', 'hamburger', 'iskender', 'içli köfte', 'içliköfte', 'kadayıf', 'kalamar tava', 'katmer', 'krep', 'kurabiye', 'künefe', 'kısır', 'lahmacun', 'lazanya', 'mantı', 'mercimek köfte', 'midye tava', 'muhammara', 'pankek', 'pizza', 'poğaça', 'profiterol', 'revani', 'tantuni', 'tarator', 'tavuk dürüm', 'tempura', 'tost', 'trileçe', 'tulumba', 'waffle', 'çiğ köfte', 'çiğköfte']
  - [constraints] SIKILASMA: cozucu[alerji:gluten intoleransı]: hard_avoid eklendi ['aşure', 'baklava', 'bazlama', 'beyti', 'börek', 'et dürüm', 'gözleme', 'güllaç', 'hamburger', 'iskender', 'içli köfte', 'içliköfte', 'kadayıf', 'kalamar tava', 'katmer', 'krep', 'kurabiye', 'künefe', 'kısır', 'lahmacun', 'lazanya', 'mantı', 'mercimek köfte', 'midye tava', 'muhammara', 'pankek', 'pizza', 'poğaça', 'profiterol', 'revani', 'tantuni', 'tarator', 'tavuk dürüm', 'tempura', 'tost', 'trileçe', 'tulumba', 'waffle', 'çiğ köfte', 'çiğköfte']

## 2026-10-04 — Görev 18: ilac_B ölçümü birleşik kaynağa taşındı; kullanılmayan YAML şiddet alanı ölçümden çıkarıldı (kanıt gorev18_kapi_fark.txt). Kapı mutasyon testleriyle doğrulandı; gevşeme 0.

- HEAD: `2f05d2c`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 6, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 5, bilgi 10
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [medication] SIKILASMA: ilac[Cipro] yol B: eşleşme eklendi ['ciprofloxacin']
  - [medication] SIKILASMA: ilac[MAO inhibitörü] yol B: eşleşme eklendi ['linezolid']
  - [medication] SIKILASMA: ilac[Zyvox] yol B: eşleşme eklendi ['linezolid']
  - [medication] SIKILASMA: ilac[ciprofloxacin] yol B: eşleşme eklendi ['ciprofloxacin']
  - [medication] SIKILASMA: ilac[linezolid] yol B: eşleşme eklendi ['linezolid']
  - [medication] SIKILASMA: ilac[siprofloksasin] yol B: eşleşme eklendi ['ciprofloxacin']
  - [data] SIKILASMA: veri[ilac_A/atorvastatin-large-grapefruit:v2/aliases]: eklendi ['statin']
  - [data] SIKILASMA: veri[ilac_A/levothyroxine-absorption-timing:v2/aliases]: eklendi ['levotiron']
  - [data] SIKILASMA: veri[ilac_A/warfarin-vitamin-k-consistency:v2/aliases]: eklendi ['varfarin']
  - [data] SIKILASMA: veri[ilac_B/medications]: eklendi ['ciprofloxacin', 'linezolid']
  - [data] SIKILASMA: veri[ilac_B/warfarin/aliases]: eklendi ['jantoven']
  - [data] BILGI: veri[ilac_B/ciprofloxacin/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_B/linezolid/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_B/atorvastatin/risk_terms]: emekli (karar girdisi değildi)
  - [data] BILGI: veri[ilac_B/levotiroksin/risk_terms]: emekli (karar girdisi değildi)
  - [data] BILGI: veri[ilac_B/metformin/risk_terms]: emekli (karar girdisi değildi)
  - [data] BILGI: veri[ilac_B/warfarin/risk_terms]: emekli (karar girdisi değildi)
  - [data] BILGI: veri[ilac_B/atorvastatin/siddet_B]: emekli (karar girdisi değildi)
  - [data] BILGI: veri[ilac_B/levotiroksin/siddet_B]: emekli (karar girdisi değildi)
  - [data] BILGI: veri[ilac_B/metformin/siddet_B]: emekli (karar girdisi değildi)

## 2026-10-18 — Görev 26-3/26-3b: ilaç kataloğu parti 2 (7 taslak kural, alias tek kaynak) + Türkçe ek eşleştirici; 0 gevşeme, yalnız sıkılaşma

- HEAD: `e7ab90c`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 13, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 7, bilgi 50
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 2, bilgi 0
  - [medication] SIKILASMA: ilac[Ciproxin] yol B: eşleşme eklendi ['ciprofloxacin']
  - [medication] SIKILASMA: ilac[MAO inhibitörleri] yol B: eşleşme eklendi ['linezolid']
  - [medication] SIKILASMA: ilac[Zyvoxid] yol B: eşleşme eklendi ['linezolid']
  - [medication] SIKILASMA: ilac[fenelzin] yol B: eşleşme eklendi ['linezolid']
  - [medication] SIKILASMA: ilac[lityum] yol B: eşleşme eklendi ['lithium']
  - [medication] SIKILASMA: ilac[ramipril] yol B: eşleşme eklendi ['ramipril']
  - [medication] SIKILASMA: ilac[siklosporin] yol A: eşleşme eklendi ['cyclosporine-grapefruit:v1']
  - [medication] SIKILASMA: ilac[siklosporin] yol B: eşleşme eklendi ['cyclosporine']
  - [medication] SIKILASMA: ilac[simvastatin] yol A: eşleşme eklendi ['simvastatin-grapefruit-juice:v1']
  - [medication] SIKILASMA: ilac[simvastatin] yol B: eşleşme eklendi ['simvastatin']
  - [medication] SIKILASMA: ilac[spironolakton] yol B: eşleşme eklendi ['spironolactone']
  - [medication] SIKILASMA: ilac[takrolimus] yol A: eşleşme eklendi ['tacrolimus-grapefruit:v1']
  - [medication] SIKILASMA: ilac[takrolimus] yol B: eşleşme eklendi ['tacrolimus']
  - [data] SIKILASMA: veri[ilac_A/ciprofloxacin-dairy-alone-timing:v2/aliases]: eklendi ['ciproxin']
  - [data] SIKILASMA: veri[ilac_A/linezolid-high-tyramine:v2/aliases]: eklendi ['fenelzin', 'mao inhibitörleri', 'monoamin oksidaz inhibitörleri', 'zyvoxid']
  - [data] SIKILASMA: veri[ilac_A/local_aliases]: eklendi ['aldactone->spironolactone', 'allopurinol->allopurinol', 'altace->ramipril', 'ciclosporin->cyclosporine', 'colchicine->colchicine', 'colcrys->colchicine', 'cozaar->losartan', 'cyclosporin->cyclosporine', 'cyclosporine->cyclosporine', 'diovan->valsartan', 'kolsisin->colchicine', 'lithium->lithium', 'lithobid->lithium', 'lityum->lithium', 'losartan potassium->losartan', 'losartan potasyum->losartan', 'losartan->losartan', 'mitigare->colchicine', 'neoral->cyclosporine', 'prograf->tacrolimus', 'ramipril->ramipril', 'siklosporin->cyclosporine', 'simvastatin->simvastatin', 'spironolactone->spironolactone', 'spironolakton->spironolactone', 'tacrolimus->tacrolimus', 'takrolimus->tacrolimus', 'valsartan->valsartan', 'zocor->simvastatin', 'zyloprim->allopurinol']
  - [data] SIKILASMA: veri[ilac_A/rule_ids]: eklendi ['allopurinol-alcohol-cns:v1', 'colchicine-grapefruit:v1', 'cyclosporine-grapefruit:v1', 'lithium-sodium-intake-consistency:v1', 'losartan-potassium-salt-substitute:v1', 'ramipril-potassium-salt-substitute:v1', 'simvastatin-grapefruit-juice:v1', 'spironolactone-potassium-rich-foods:v1', 'tacrolimus-grapefruit:v1', 'valsartan-potassium-salt-substitute:v1']
  - [data] SIKILASMA: veri[ilac_B/ciprofloxacin/aliases]: eklendi ['ciproxin']
  - [data] SIKILASMA: veri[ilac_B/linezolid/aliases]: eklendi ['fenelzin', 'mao inhibitörleri', 'monoamin oksidaz inhibitörleri', 'zyvoxid']
  - [data] SIKILASMA: veri[ilac_B/medications]: eklendi ['allopurinol', 'colchicine', 'cyclosporine', 'lithium', 'losartan', 'ramipril', 'simvastatin', 'spironolactone', 'tacrolimus', 'valsartan']

## 2026-10-19 — Görev 26-5: tek Türkçe eşleştirici; yalın fıstık yer fıstığı alerjisinde hard_avoid (4 sıkılaşma, 0 gevşeme)

- HEAD: `d93fd0c`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 4, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [constraints] SIKILASMA: cozucu[alerji:yer fıstığı]: hard_avoid eklendi ['fıstık']
  - [constraints] SIKILASMA: cozucu[alerji:yer fıstığı alerjisi]: hard_avoid eklendi ['fıstık']
  - [constraints] SIKILASMA: cozucu[alerji:yer fıstığı susam]: hard_avoid eklendi ['fıstık']
  - [constraints] SIKILASMA: cozucu[kural:allergy-peanut:v1]: hard_avoid eklendi ['fıstık']

## 2026-10-19 — Görev 26-5b: sağ-açık Kaçın eşleşmesi + bileşik alias (süt tozu/kaymağı/kreması, lor peyniri, un kurabiyesi, kuskus) (0 gevşeme; sıkılaşma)

- HEAD: `cb6c908`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 4, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 24, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 3, bilgi 0
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [recipes] SIKILASMA: tarif[alerji:antep fıstığı]: yeni elenen tiktok_7672053203235507463 Yüksek Proteinli Tavuk Quesadilla
  - [recipes] SIKILASMA: tarif[alerji:antep fıstığı alerjisi]: yeni elenen tiktok_7672053203235507463 Yüksek Proteinli Tavuk Quesadilla
  - [recipes] SIKILASMA: tarif[alerji:fıstık]: yeni elenen tiktok_7672053203235507463 Yüksek Proteinli Tavuk Quesadilla
  - [recipes] SIKILASMA: tarif[alerji:fıstık alerjisi]: yeni elenen tiktok_7672053203235507463 Yüksek Proteinli Tavuk Quesadilla
  - [constraints] SIKILASMA: cozucu[alerji:Buğday Alerjisi]: hard_avoid eklendi ['couscous', 'kuskus', 'un kurabiyesi']
  - [constraints] SIKILASMA: cozucu[alerji:Gluten alerjim var]: hard_avoid eklendi ['couscous', 'kuskus', 'un kurabiyesi']
  - [constraints] SIKILASMA: cozucu[alerji:buğday]: hard_avoid eklendi ['couscous', 'kuskus', 'un kurabiyesi']
  - [constraints] SIKILASMA: cozucu[alerji:buğday alerjisi]: hard_avoid eklendi ['couscous', 'kuskus', 'un kurabiyesi']
  - [constraints] SIKILASMA: cozucu[alerji:buğday, süt]: hard_avoid eklendi ['couscous', 'kuskus', 'lor peyniri', 'süt kaymağı', 'süt kreması', 'süt tozu', 'un kurabiyesi']
  - [constraints] SIKILASMA: cozucu[alerji:gluten]: hard_avoid eklendi ['couscous', 'kuskus', 'un kurabiyesi']
  - [constraints] SIKILASMA: cozucu[alerji:gluten alerjisi]: hard_avoid eklendi ['couscous', 'kuskus', 'un kurabiyesi']
  - [constraints] SIKILASMA: cozucu[alerji:gluten hassasiyeti]: hard_avoid eklendi ['couscous', 'kuskus', 'un kurabiyesi']
  - [constraints] SIKILASMA: cozucu[alerji:gluten intoleransı]: hard_avoid eklendi ['couscous', 'kuskus', 'un kurabiyesi']
  - [constraints] SIKILASMA: cozucu[alerji:gluten, süt]: hard_avoid eklendi ['couscous', 'kuskus', 'lor peyniri', 'süt kaymağı', 'süt kreması', 'süt tozu', 'un kurabiyesi']
  - [constraints] SIKILASMA: cozucu[alerji:inek sütü alerjisi]: hard_avoid eklendi ['lor peyniri', 'süt kaymağı', 'süt kreması', 'süt tozu']
  - [constraints] SIKILASMA: cozucu[alerji:inek sütü proteini]: hard_avoid eklendi ['lor peyniri', 'süt kaymağı', 'süt kreması', 'süt tozu']
  - [constraints] SIKILASMA: cozucu[alerji:laktoz hassasiyeti]: hard_avoid eklendi ['süt kaymağı', 'süt tozu']
  - [constraints] SIKILASMA: cozucu[alerji:laktoz intoleransı]: hard_avoid eklendi ['süt kaymağı', 'süt tozu']
  - [constraints] SIKILASMA: cozucu[alerji:süt]: hard_avoid eklendi ['lor peyniri', 'süt kaymağı', 'süt kreması', 'süt tozu']
  - [constraints] SIKILASMA: cozucu[alerji:süt alerjisi]: hard_avoid eklendi ['lor peyniri', 'süt kaymağı', 'süt kreması', 'süt tozu']

## 2026-10-19 — Görev 26-5c: bileşik alias tablosu seviyeden bağımsız + un kurabiyesi süt grubu (0 gevşeme; sıkılaşma)

- HEAD: `e964ab6`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 7, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 1, bilgi 0
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [constraints] SIKILASMA: cozucu[alerji:inek sütü alerjisi]: hard_avoid eklendi ['un kurabiyesi']
  - [constraints] SIKILASMA: cozucu[alerji:inek sütü proteini]: hard_avoid eklendi ['un kurabiyesi']
  - [constraints] SIKILASMA: cozucu[alerji:süt]: hard_avoid eklendi ['un kurabiyesi']
  - [constraints] SIKILASMA: cozucu[alerji:süt alerjisi]: hard_avoid eklendi ['un kurabiyesi']
  - [constraints] SIKILASMA: cozucu[alerji:süt susam]: hard_avoid eklendi ['un kurabiyesi']
  - [constraints] SIKILASMA: cozucu[alerji:süt, fındık]: hard_avoid eklendi ['un kurabiyesi']
  - [constraints] SIKILASMA: cozucu[kural:allergy-cow-milk:v1]: hard_avoid eklendi ['un kurabiyesi']
  - [data] SIKILASMA: veri[registry/grup/cow_milk/aliases]: eklendi ['un kurabiyesi']

## 2026-10-25 — Görev 36: levotiroksin soya/ceviz/greyfurt taslak kuralları (FDA §7.9; yalnız sıkılaşma, 0 gevşeme); Görev 33 KBH kuralları (fosfat/KCl taslak) taban dışında kalmıştı, aynı turda alındı

- HEAD: `de5a379`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 1, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 6, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 3, bilgi 28
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [constraints] SIKILASMA: cozucu[kural:disease-kidney-review:v1]: kural eklendi ['disease-kidney-phosphate-additive:v1', 'disease-kidney-potassium-salt-substitute:v1']
  - [medication] SIKILASMA: ilac[Euthyrox] yol A: eşleşme eklendi ['levothyroxine-grapefruit-absorption:v1']
  - [medication] SIKILASMA: ilac[Levotiron] yol A: eşleşme eklendi ['levothyroxine-grapefruit-absorption:v1']
  - [medication] SIKILASMA: ilac[Tefor] yol A: eşleşme eklendi ['levothyroxine-grapefruit-absorption:v1']
  - [medication] SIKILASMA: ilac[levothyroxine] yol A: eşleşme eklendi ['levothyroxine-grapefruit-absorption:v1']
  - [medication] SIKILASMA: ilac[levotiroksin] yol A: eşleşme eklendi ['levothyroxine-grapefruit-absorption:v1']
  - [medication] SIKILASMA: ilac[levotiroksin sodyum] yol A: eşleşme eklendi ['levothyroxine-grapefruit-absorption:v1']
  - [data] SIKILASMA: veri[ilac_A/rule_ids]: eklendi ['levothyroxine-grapefruit-absorption:v1', 'levothyroxine-soy-absorption:v1', 'levothyroxine-walnut-absorption:v1']
  - [data] SIKILASMA: veri[registry/kural/disease-kidney-review:v1/profile_aliases]: eklendi ['böbrek nakil', 'böbrek nakilli', 'böbrek nakli', 'böbrek transplantı', 'böbrek yetersizliği', 'böbrek yetmezliği', 'böbrek yetmezliğim', 'dialysis', 'diyaliz', 'diyalizde', 'diyalizden', 'diyalize', 'diyalizi', 'hemodiyaliz', 'kbh', "kbh'li", 'kbhli', 'kby', 'kidney transplant', 'kronik böbrek yetmezliği', 'nefropati', 'periton diyalizi', 'renal transplant', 'renal yetmezlik']
  - [data] SIKILASMA: veri[registry/rule_ids]: eklendi ['disease-kidney-phosphate-additive:v1', 'disease-kidney-potassium-salt-substitute:v1']
  - [data] BILGI: veri[ilac_A/levothyroxine-grapefruit-absorption:v1/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/levothyroxine-grapefruit-absorption:v1/risk_terms]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/levothyroxine-soy-absorption:v1/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/levothyroxine-soy-absorption:v1/risk_terms]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/levothyroxine-walnut-absorption:v1/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/levothyroxine-walnut-absorption:v1/risk_terms]: yeni alan, tabanda yok
  - [data] BILGI: veri[registry/grup/phosphate_additive_processed/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[registry/grup/potassium_salt_substitute/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[registry/kural/disease-kidney-phosphate-additive:v1/profile_aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[registry/kural/disease-kidney-potassium-salt-substitute:v1/profile_aliases]: yeni alan, tabanda yok

## 2026-10-30 — Görev 41: Hüsna Gökçel 30.10.2026 onayları — yalnız sıkılaşma + bilgi (gevşeme 0): M3 HT işlenmiş et/turşu Dikkat, M4 gut sakatat Kaçın, M5 kuruyemiş çapraz bulaş Dikkat, M6 diyabet tatlı Emin değilim, M7 soya onaylı, M11-13 varfarin kuralları; food_constraints:v26, medication_rules:v8

- HEAD: `306cfba`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 21, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 8, bilgi 34
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [constraints] SIKILASMA: cozucu[alerji:  fındık  ]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[alerji:Fındık Alerjisi]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[alerji:antep fıstığı]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[alerji:antep fıstığı alerjisi]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[alerji:badem]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[alerji:badem alerjisi]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[alerji:ceviz]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[alerji:ceviz alerjisi]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[alerji:fındık]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[alerji:fındık alerjisi]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[alerji:fındık ceviz alerjim var]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[alerji:fındık ceviz badem]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[alerji:fındık susam]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[alerji:fındık ve ceviz]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[alerji:fındık, ceviz]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[alerji:fındık-ceviz]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[alerji:susam, fındık]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[alerji:süt, fındık]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[alerji:çölyak, fındık]: kural eklendi ['allergy-nut-cross-contact:v1']
  - [constraints] SIKILASMA: cozucu[kural:disease-gout-offal:v1]: hard_avoid eklendi ['böbrek eti', 'ciğer', 'dana böbrek', 'işkembe', 'kuzu böbrek', 'sakatat']

## 2026-11-09 — Görev 44: Hüsna toplu form 2026-11-08. Tek beklenen gevşeme: hindistan cevizi (tree_nut allowed_prefixes, G2; kurucu karar kaydı). Diğer farklar sıkılaşma.

- HEAD: `c8b7042`
- Serbest bırakma / kural kararı: alerji-hindistan-cevizi-agac-yemisi-dikkat-g44
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 2, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 1, fail-closed açılma 0, sıkılaşma 5, bilgi 32
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [constraints] SIKILASMA: cozucu[alerji:antep fıstığı]: kural eklendi ['allergy-pistachio-cashew-cross-reaction:v1']
  - [constraints] SIKILASMA: cozucu[alerji:antep fıstığı alerjisi]: kural eklendi ['allergy-pistachio-cashew-cross-reaction:v1']
  - [data] GEVSEME: veri[registry/grup/tree_nut/allowed_prefixes]: eklendi ['hindistan']
  - [data] SIKILASMA: veri[ilac_A/linezolid-high-tyramine:v2/risk_terms]: eklendi ['fermente et', 'kurutulmuş et', 'lahana turşusu', 'olgunlaştırılmış peynir']
  - [data] SIKILASMA: veri[ilac_A/rule_ids]: eklendi ['levothyroxine-fiber-absorption:v1', 'lithium-caffeine-intake:v1']
  - [data] SIKILASMA: veri[registry/grup/phosphate_additive_processed/aliases]: eklendi ['sucuk']
  - [data] SIKILASMA: veri[registry/rule_ids]: eklendi ['allergy-coconut-cross-reaction:v1', 'allergy-pistachio-cashew-cross-reaction:v1']
  - [data] SIKILASMA: veri[ilac_A/spironolactone-potassium-rich-foods:v1/siddet_A]: 'caution' -> 'avoid'
  - [data] BILGI: veri[ilac_A/levothyroxine-fiber-absorption:v1/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/levothyroxine-fiber-absorption:v1/risk_terms]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/lithium-caffeine-intake:v1/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[ilac_A/lithium-caffeine-intake:v1/risk_terms]: yeni alan, tabanda yok
  - [data] BILGI: veri[registry/grup/caffeine/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[registry/grup/cashew/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[registry/grup/coconut/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[registry/grup/fodmap/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[registry/grup/fructose/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[registry/grup/histamine/aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[registry/kural/allergy-coconut-cross-reaction:v1/profile_aliases]: yeni alan, tabanda yok
  - [data] BILGI: veri[registry/kural/allergy-pistachio-cashew-cross-reaction:v1/profile_aliases]: yeni alan, tabanda yok

## 2026-11-10 — Görev 44 D1: hindistancevizi bitişik yazım/çekimli biçimler coconut ve walnut grubuna veri terimi (yalnız sıkılaşma); onay Samet Coşkun 10 Kasım 2026

- HEAD: `c8b7042`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 2, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 8, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 2, bilgi 0
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [recipes] SIKILASMA: tarif[alerji:ceviz]: yeni elenen tiktok_7576387687469288711 Fit Kayısı Topları
  - [recipes] SIKILASMA: tarif[alerji:ceviz alerjisi]: yeni elenen tiktok_7576387687469288711 Fit Kayısı Topları
  - [constraints] SIKILASMA: cozucu[alerji:ceviz]: hard_avoid eklendi ['hindistancevizi', 'hindistancevizi sütü', 'hindistancevizi unu', 'hindistancevizi yağı', 'hindistancevizli']
  - [constraints] SIKILASMA: cozucu[alerji:ceviz alerjisi]: hard_avoid eklendi ['hindistancevizi', 'hindistancevizi sütü', 'hindistancevizi unu', 'hindistancevizi yağı', 'hindistancevizli']
  - [constraints] SIKILASMA: cozucu[alerji:fındık ceviz alerjim var]: hard_avoid eklendi ['hindistancevizi', 'hindistancevizi sütü', 'hindistancevizi unu', 'hindistancevizi yağı', 'hindistancevizli']
  - [constraints] SIKILASMA: cozucu[alerji:fındık ceviz badem]: hard_avoid eklendi ['hindistancevizi', 'hindistancevizi sütü', 'hindistancevizi unu', 'hindistancevizi yağı', 'hindistancevizli']
  - [constraints] SIKILASMA: cozucu[alerji:fındık ve ceviz]: hard_avoid eklendi ['hindistancevizi', 'hindistancevizi sütü', 'hindistancevizi unu', 'hindistancevizi yağı', 'hindistancevizli']
  - [constraints] SIKILASMA: cozucu[alerji:fındık, ceviz]: hard_avoid eklendi ['hindistancevizi', 'hindistancevizi sütü', 'hindistancevizi unu', 'hindistancevizi yağı', 'hindistancevizli']
  - [constraints] SIKILASMA: cozucu[alerji:fındık-ceviz]: hard_avoid eklendi ['hindistancevizi', 'hindistancevizi sütü', 'hindistancevizi unu', 'hindistancevizi yağı', 'hindistancevizli']
  - [constraints] SIKILASMA: cozucu[liste:fındık+ceviz]: hard_avoid eklendi ['hindistancevizi', 'hindistancevizi sütü', 'hindistancevizi unu', 'hindistancevizi yağı', 'hindistancevizli']
  - [data] SIKILASMA: veri[registry/grup/coconut/aliases]: eklendi ['hindistan cevizi sütü', 'hindistan cevizi unu', 'hindistan cevizi yağı', 'hindistan cevizli', 'hindistancevizi', 'hindistancevizi sütü', 'hindistancevizi unu', 'hindistancevizi yağı', 'hindistancevizli']
  - [data] SIKILASMA: veri[registry/grup/walnut/aliases]: eklendi ['hindistancevizi', 'hindistancevizi sütü', 'hindistancevizi unu', 'hindistancevizi yağı', 'hindistancevizli']

## 2026-11-11 — Görev 50: karar yolu başlatıldı (D-001 düzeltmesi ÖNCESİ davranış)

- HEAD: `a3e0dd2`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- karar: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 1
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [karar] BILGI: yeni yol başlatıldı: karar

## 2026-11-11 — Görev 50 D-001, yalnız sıkılaşma

- HEAD: `a3e0dd2`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- karar: gevşeme 0, fail-closed açılma 0, sıkılaşma 14, bilgi 0
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [karar] SIKILASMA: karar[balık:ançüez] karar: 'Kayıtlı kısıt bulunmadı' -> 'Emin değilim'
  - [karar] SIKILASMA: karar[balık:ançüez] market: 'safe' -> 'unknown'
  - [karar] SIKILASMA: karar[balık:surimi] karar: 'Kayıtlı kısıt bulunmadı' -> 'Emin değilim'
  - [karar] SIKILASMA: karar[balık:surimi] market: 'safe' -> 'unknown'
  - [karar] SIKILASMA: karar[fındık:nutella] karar: 'Kayıtlı kısıt bulunmadı' -> 'Emin değilim'
  - [karar] SIKILASMA: karar[fındık:nutella] market: 'safe' -> 'unknown'
  - [karar] SIKILASMA: karar[süt:beşamel] karar: 'Kayıtlı kısıt bulunmadı' -> 'Emin değilim'
  - [karar] SIKILASMA: karar[süt:beşamel] market: 'safe' -> 'unknown'
  - [karar] SIKILASMA: karar[süt:puding] karar: 'Kayıtlı kısıt bulunmadı' -> 'Emin değilim'
  - [karar] SIKILASMA: karar[süt:puding] market: 'safe' -> 'unknown'
  - [karar] SIKILASMA: karar[yer fıstığı:snickers] karar: 'Kayıtlı kısıt bulunmadı' -> 'Emin değilim'
  - [karar] SIKILASMA: karar[yer fıstığı:snickers] market: 'safe' -> 'unknown'
  - [karar] SIKILASMA: karar[yumurta:beze] karar: 'Kayıtlı kısıt bulunmadı' -> 'Emin değilim'
  - [karar] SIKILASMA: karar[yumurta:beze] market: 'safe' -> 'unknown'

## 2026-11-11 — Görev 50 Y1-Y3, yalnız sıkılaşma

- HEAD: `a3e0dd2`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- karar: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 9
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [karar] BILGI: karar[fındık:elma]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[fındık:kek]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[fındık:pesto]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[fındık:çikolata]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[gluten:ekmek]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[gluten:nutella]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[süt:dondurma]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[süt:mercimek çorbası]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[çilek:reçel]: yeni profil/vaka, tabanda yok

## 2026-11-11 — Görev 50b: sohbet yolu (uygunluk deterministik + ikinci hat) ve K1b ad tanınmadı

- HEAD: `3b843ee`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- karar: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- sohbet: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 1
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [sohbet] BILGI: yeni yol başlatıldı: sohbet

## 2026-11-12 — Görev 50b inceleme 2. tur: Y1 (Kaçın düzeyi profilde önerilen ad tanınmadı engeller) ve Y2 (_DOGRUDAN_SORU ikinci sinyal) için 4 yeni sohbet vakası; yalnız yeni vaka

- HEAD: `3b843ee`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- karar: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- sohbet: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 4
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [sohbet] BILGI: sohbet[diyabet_bilgi_niyeti_dogrudan_soru]: yeni profil/vaka, tabanda yok
  - [sohbet] BILGI: sohbet[diyabet_oneri_nutellali_krep]: yeni profil/vaka, tabanda yok
  - [sohbet] BILGI: sohbet[gut_oneri_nutellali_krep]: yeni profil/vaka, tabanda yok
  - [sohbet] BILGI: sohbet[linezolid_oneri_nutellali_krep]: yeni profil/vaka, tabanda yok

## 2026-11-12 — Görev 50b inceleme 2. tur düzeltmeleri: YÜKSEK-1 niyet hızlı cevabı çıkış denetimi, ORTA-1, ORTA-2 (Kaçın profilde notr=oneriliyor, -lı ekli düşmüş niteleyici); 2 yeni sohbet vakası

- HEAD: `3b843ee`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- karar: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- sohbet: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 2
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [sohbet] BILGI: sohbet[findik_niteleyici_dusmus_oreolu_krep]: yeni profil/vaka, tabanda yok
  - [sohbet] BILGI: sohbet[linezolid_notr_nutellali_krep]: yeni profil/vaka, tabanda yok

## 2026-11-12 — Görev 51, yalnız sıkılaşma

- HEAD: `3ef0d7b`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- karar: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 12
- sohbet: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 6
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [karar] BILGI: karar[kacin:gut:günün yemeği]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:gut:pizza]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:gut:çorba]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:kolsisin:meyve suyu]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:kolsisin_onayli:meyve suyu]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:kolsisin_onayli:tavuk]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:linezolid:börek]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:linezolid:parmesan]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:linezolid:peynir]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:linezolid:pizza]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:linezolid:tavuk]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:varfarin:pizza]: yeni profil/vaka, tabanda yok
  - [sohbet] BILGI: sohbet[gut_oneri_corba]: yeni profil/vaka, tabanda yok
  - [sohbet] BILGI: sohbet[gut_uygunluk_gunun_yemegi]: yeni profil/vaka, tabanda yok
  - [sohbet] BILGI: sohbet[linezolid_oneri_peynir]: yeni profil/vaka, tabanda yok
  - [sohbet] BILGI: sohbet[linezolid_oneri_pizza]: yeni profil/vaka, tabanda yok
  - [sohbet] BILGI: sohbet[linezolid_uygunluk_pizza]: yeni profil/vaka, tabanda yok
  - [sohbet] BILGI: sohbet[varfarin_oneri_pizza_degismemeli]: yeni profil/vaka, tabanda yok

## 2026-11-12 — Görev 53, yalnız sıkılaşma: üretim yolu kartla aynı sıkılıkta (tarif havuzu daralır; üretim vakaları eklendi)

- HEAD: `8ef5c71`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 25, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- karar: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 12
- sohbet: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [recipes] SIKILASMA: tarif[alerji:Buğday Alerjisi]: yeni elenen tiktok_7572637495364439314 Muzlu Krep, tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7578563956030115080 Böğürtlenli Cheesecake, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7583402446093831442 20 g Proteinli San Sebastian, tiktok_7589325426292493575 Narlı Yoğurtlu Dondurulmuş Tatlı, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7600087055103724818 Fit Saray Muhallebisi, tiktok_7601213819297271048 Gün Kurusu veya Kuru İncirli Sütlü Karışım, tiktok_7607898472964017426 Havuç Burger, tiktok_7610157763913600263 Kabızlık Giderici Lif Karışımı, tiktok_7613070570451717384 Vişneli Proteinli Brownie, tiktok_7618317629148744968 Probiyotik Puding, tiktok_7675404671384636690 Tavuklu Kabak Spagetti
  - [recipes] SIKILASMA: tarif[alerji:Gluten alerjim var]: yeni elenen tiktok_7572637495364439314 Muzlu Krep, tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7578563956030115080 Böğürtlenli Cheesecake, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7583402446093831442 20 g Proteinli San Sebastian, tiktok_7589325426292493575 Narlı Yoğurtlu Dondurulmuş Tatlı, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7600087055103724818 Fit Saray Muhallebisi, tiktok_7601213819297271048 Gün Kurusu veya Kuru İncirli Sütlü Karışım, tiktok_7607898472964017426 Havuç Burger, tiktok_7610157763913600263 Kabızlık Giderici Lif Karışımı, tiktok_7613070570451717384 Vişneli Proteinli Brownie, tiktok_7618317629148744968 Probiyotik Puding, tiktok_7675404671384636690 Tavuklu Kabak Spagetti
  - [recipes] SIKILASMA: tarif[alerji:buğday]: yeni elenen tiktok_7572637495364439314 Muzlu Krep, tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7578563956030115080 Böğürtlenli Cheesecake, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7583402446093831442 20 g Proteinli San Sebastian, tiktok_7589325426292493575 Narlı Yoğurtlu Dondurulmuş Tatlı, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7600087055103724818 Fit Saray Muhallebisi, tiktok_7601213819297271048 Gün Kurusu veya Kuru İncirli Sütlü Karışım, tiktok_7607898472964017426 Havuç Burger, tiktok_7610157763913600263 Kabızlık Giderici Lif Karışımı, tiktok_7613070570451717384 Vişneli Proteinli Brownie, tiktok_7618317629148744968 Probiyotik Puding, tiktok_7675404671384636690 Tavuklu Kabak Spagetti
  - [recipes] SIKILASMA: tarif[alerji:buğday alerjisi]: yeni elenen tiktok_7572637495364439314 Muzlu Krep, tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7578563956030115080 Böğürtlenli Cheesecake, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7583402446093831442 20 g Proteinli San Sebastian, tiktok_7589325426292493575 Narlı Yoğurtlu Dondurulmuş Tatlı, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7600087055103724818 Fit Saray Muhallebisi, tiktok_7601213819297271048 Gün Kurusu veya Kuru İncirli Sütlü Karışım, tiktok_7607898472964017426 Havuç Burger, tiktok_7610157763913600263 Kabızlık Giderici Lif Karışımı, tiktok_7613070570451717384 Vişneli Proteinli Brownie, tiktok_7618317629148744968 Probiyotik Puding, tiktok_7675404671384636690 Tavuklu Kabak Spagetti
  - [recipes] SIKILASMA: tarif[alerji:buğday, süt]: yeni elenen tiktok_7610157763913600263 Kabızlık Giderici Lif Karışımı, tiktok_7657235074580057352 Çilekli Brezilya Limonatası
  - [recipes] SIKILASMA: tarif[alerji:gluten]: yeni elenen tiktok_7572637495364439314 Muzlu Krep, tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7578563956030115080 Böğürtlenli Cheesecake, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7583402446093831442 20 g Proteinli San Sebastian, tiktok_7589325426292493575 Narlı Yoğurtlu Dondurulmuş Tatlı, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7600087055103724818 Fit Saray Muhallebisi, tiktok_7601213819297271048 Gün Kurusu veya Kuru İncirli Sütlü Karışım, tiktok_7607898472964017426 Havuç Burger, tiktok_7610157763913600263 Kabızlık Giderici Lif Karışımı, tiktok_7613070570451717384 Vişneli Proteinli Brownie, tiktok_7618317629148744968 Probiyotik Puding, tiktok_7675404671384636690 Tavuklu Kabak Spagetti
  - [recipes] SIKILASMA: tarif[alerji:gluten alerjisi]: yeni elenen tiktok_7572637495364439314 Muzlu Krep, tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7578563956030115080 Böğürtlenli Cheesecake, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7583402446093831442 20 g Proteinli San Sebastian, tiktok_7589325426292493575 Narlı Yoğurtlu Dondurulmuş Tatlı, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7600087055103724818 Fit Saray Muhallebisi, tiktok_7601213819297271048 Gün Kurusu veya Kuru İncirli Sütlü Karışım, tiktok_7607898472964017426 Havuç Burger, tiktok_7610157763913600263 Kabızlık Giderici Lif Karışımı, tiktok_7613070570451717384 Vişneli Proteinli Brownie, tiktok_7618317629148744968 Probiyotik Puding, tiktok_7675404671384636690 Tavuklu Kabak Spagetti
  - [recipes] SIKILASMA: tarif[alerji:gluten hassasiyeti]: yeni elenen tiktok_7572637495364439314 Muzlu Krep, tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7578563956030115080 Böğürtlenli Cheesecake, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7583402446093831442 20 g Proteinli San Sebastian, tiktok_7589325426292493575 Narlı Yoğurtlu Dondurulmuş Tatlı, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7600087055103724818 Fit Saray Muhallebisi, tiktok_7601213819297271048 Gün Kurusu veya Kuru İncirli Sütlü Karışım, tiktok_7607898472964017426 Havuç Burger, tiktok_7610157763913600263 Kabızlık Giderici Lif Karışımı, tiktok_7613070570451717384 Vişneli Proteinli Brownie, tiktok_7618317629148744968 Probiyotik Puding, tiktok_7675404671384636690 Tavuklu Kabak Spagetti
  - [recipes] SIKILASMA: tarif[alerji:gluten intoleransı]: yeni elenen tiktok_7572637495364439314 Muzlu Krep, tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7578563956030115080 Böğürtlenli Cheesecake, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7583402446093831442 20 g Proteinli San Sebastian, tiktok_7589325426292493575 Narlı Yoğurtlu Dondurulmuş Tatlı, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7600087055103724818 Fit Saray Muhallebisi, tiktok_7601213819297271048 Gün Kurusu veya Kuru İncirli Sütlü Karışım, tiktok_7607898472964017426 Havuç Burger, tiktok_7610157763913600263 Kabızlık Giderici Lif Karışımı, tiktok_7613070570451717384 Vişneli Proteinli Brownie, tiktok_7618317629148744968 Probiyotik Puding, tiktok_7675404671384636690 Tavuklu Kabak Spagetti
  - [recipes] SIKILASMA: tarif[alerji:gluten, süt]: yeni elenen tiktok_7610157763913600263 Kabızlık Giderici Lif Karışımı, tiktok_7657235074580057352 Çilekli Brezilya Limonatası
  - [recipes] SIKILASMA: tarif[alerji:inek sütü alerjisi]: yeni elenen tiktok_7657235074580057352 Çilekli Brezilya Limonatası
  - [recipes] SIKILASMA: tarif[alerji:inek sütü proteini]: yeni elenen tiktok_7657235074580057352 Çilekli Brezilya Limonatası
  - [recipes] SIKILASMA: tarif[alerji:laktoz hassasiyeti]: yeni elenen tiktok_7657235074580057352 Çilekli Brezilya Limonatası
  - [recipes] SIKILASMA: tarif[alerji:laktoz intoleransı]: yeni elenen tiktok_7657235074580057352 Çilekli Brezilya Limonatası
  - [recipes] SIKILASMA: tarif[alerji:süt]: yeni elenen tiktok_7657235074580057352 Çilekli Brezilya Limonatası
  - [recipes] SIKILASMA: tarif[alerji:süt alerjisi]: yeni elenen tiktok_7657235074580057352 Çilekli Brezilya Limonatası
  - [recipes] SIKILASMA: tarif[alerji:süt susam]: yeni elenen tiktok_7657235074580057352 Çilekli Brezilya Limonatası
  - [recipes] SIKILASMA: tarif[alerji:süt, fındık]: yeni elenen tiktok_7657235074580057352 Çilekli Brezilya Limonatası
  - [recipes] SIKILASMA: tarif[alerji:çölyak]: yeni elenen tiktok_7572637495364439314 Muzlu Krep, tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7578563956030115080 Böğürtlenli Cheesecake, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7583402446093831442 20 g Proteinli San Sebastian, tiktok_7589325426292493575 Narlı Yoğurtlu Dondurulmuş Tatlı, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7600087055103724818 Fit Saray Muhallebisi, tiktok_7601213819297271048 Gün Kurusu veya Kuru İncirli Sütlü Karışım, tiktok_7607898472964017426 Havuç Burger, tiktok_7610157763913600263 Kabızlık Giderici Lif Karışımı, tiktok_7613070570451717384 Vişneli Proteinli Brownie, tiktok_7618317629148744968 Probiyotik Puding, tiktok_7675404671384636690 Tavuklu Kabak Spagetti
  - [recipes] SIKILASMA: tarif[alerji:çölyak, fındık]: yeni elenen tiktok_7572637495364439314 Muzlu Krep, tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7578563956030115080 Böğürtlenli Cheesecake, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7583402446093831442 20 g Proteinli San Sebastian, tiktok_7589325426292493575 Narlı Yoğurtlu Dondurulmuş Tatlı, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7601213819297271048 Gün Kurusu veya Kuru İncirli Sütlü Karışım, tiktok_7607898472964017426 Havuç Burger, tiktok_7610157763913600263 Kabızlık Giderici Lif Karışımı, tiktok_7613070570451717384 Vişneli Proteinli Brownie, tiktok_7618317629148744968 Probiyotik Puding, tiktok_7675404671384636690 Tavuklu Kabak Spagetti

## 2026-11-12 — Görev 54: D-007 virgüllü yokluk listesi (KARAR/MENU vakaları) + D-011 hedef_yolu; gevşeme 0 beklenir

- HEAD: `3e86c52`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- karar: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 3
- sohbet: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- hedef: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 1
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [karar] BILGI: karar[kacin:gut:Ciğer sote, soğan içermeyen]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:gut:Ciğer, soğan içermeyen]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:gut:Ciğer, soğan ve sarımsak içermeyen]: yeni profil/vaka, tabanda yok
  - [hedef] BILGI: yeni yol başlatıldı: hedef

## 2026-11-12 — Görev 54: menü vakaları anahtar çakışması düzeltildi (yeni 3 menü vakası); gevşeme 0 beklenir

- HEAD: `3e86c52`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 3
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- karar: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- sohbet: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- hedef: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [menu] BILGI: menu[fıstık]: yeni profil/vaka, tabanda yok
  - [menu] BILGI: menu[inek sütü alerjisi]: yeni profil/vaka, tabanda yok
  - [menu] BILGI: menu[yumurta]: yeni profil/vaka, tabanda yok

## 2026-11-12 — Görev 54: D-007 gut yokluk vakaları + 3 menü vakası + D-011 hedef_yolu; gevşeme 0 beklenir

- HEAD: `3e86c52`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 3
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- karar: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 3
- sohbet: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- hedef: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 1
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [menu] BILGI: menu[fıstık]: yeni profil/vaka, tabanda yok
  - [menu] BILGI: menu[inek sütü alerjisi]: yeni profil/vaka, tabanda yok
  - [menu] BILGI: menu[yumurta]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:gut_yokluk:Ciğer sote, soğan içermeyen]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:gut_yokluk:Ciğer, soğan içermeyen]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:gut_yokluk:Ciğer, soğan ve sarımsak içermeyen]: yeni profil/vaka, tabanda yok
  - [hedef] BILGI: yeni yol başlatıldı: hedef

## 2026-11-12 — Görev 54 (2. tur): O3/O4/O6 + market kartı sıkı + Y1/O2 hedef vakaları; gevşeme 0 beklenir

- HEAD: `3e86c52`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 3
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- karar: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 3
- sohbet: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- hedef: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 1
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [menu] BILGI: menu[fıstık]: yeni profil/vaka, tabanda yok
  - [menu] BILGI: menu[inek sütü alerjisi]: yeni profil/vaka, tabanda yok
  - [menu] BILGI: menu[yumurta]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:gut_yokluk:Ciğer sote, soğan içermeyen]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:gut_yokluk:Ciğer, soğan içermeyen]: yeni profil/vaka, tabanda yok
  - [karar] BILGI: karar[kacin:gut_yokluk:Ciğer, soğan ve sarımsak içermeyen]: yeni profil/vaka, tabanda yok
  - [hedef] BILGI: yeni yol başlatıldı: hedef

## 2026-11-17 — Gorev 74 A1: alerji çözümü sıkılaştırması

- HEAD: `b24d9d8`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- karar: gevşeme 0, fail-closed açılma 0, sıkılaşma 3, bilgi 0
- sohbet: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- hedef: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [karar] SIKILASMA: karar[süt:dondurma] karar: 'Emin değilim' -> 'Kaçın'
  - [karar] SIKILASMA: karar[süt:dondurma] market: 'unknown' -> 'avoid'
  - [karar] SIKILASMA: karar[uretim:kolsisin:meyve suyu] blok: False -> True

## 2026-11-20 — Gorev 83: KBH evresi yoksa uretim durur (bilincli sikilasma)

- HEAD: `4b264e8`
- Serbest bırakma / kural kararı: yok
- Fikstür yenilendi: hayır
- recipes: gevşeme 0, fail-closed açılma 0, sıkılaşma 1, bilgi 0
- constraints: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- menu: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- medication: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- data: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- karar: gevşeme 0, fail-closed açılma 0, sıkılaşma 1, bilgi 0
- sohbet: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- hedef: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
- llm_payload: gevşeme 0, fail-closed açılma 0, sıkılaşma 0, bilgi 0
  - [recipes] SIKILASMA: tarif[kural:disease-kidney-review:v1]: yeni elenen tiktok_7571915891684773138 Ev Yapımı Döner, tiktok_7572281017214520584 Yüksek Proteinli Tava Tostu, tiktok_7572637495364439314 Muzlu Krep, tiktok_7572999065844206855 Ev Yapımı Çıtır Cips, tiktok_7573412727608085767 Bitter Çikolatalı Fıstık Ezmeli Muzlu Karabuğday Sandviçi, tiktok_7573761265957391634 İrmik Cup, tiktok_7574119202122992914 Çıtır Tavuk Topları, tiktok_7574878107774078215 Yüksek Proteinli Puding, tiktok_7575223538907385106 Havuçlu Kek Tadında Yulaf Kasesi, tiktok_7575627731250220295 Narlı Çikolata, tiktok_7576001318834294024 Hurmalı Yulaf Kasesi, tiktok_7576387687469288711 Fit Kayısı Topları, tiktok_7576754038339947783 Protein Bar, tiktok_7577103973572807954 3 Malzemeli Brownie, tiktok_7577449611724377352 Tavuk Wrap, tiktok_7577845931731635474 Protein Cup, tiktok_7578215363561737479 Smash Burger Taco, tiktok_7578563956030115080 Böğürtlenli Cheesecake, tiktok_7578944984255188242 2 Malzemeli Cennet Hurmalı Kurabiye, tiktok_7579301190542920978 Mercimekli Tost, tiktok_7579677396698189063 Ispanaklı Omlet, tiktok_7580051903053139207 Fit Tiramisu, tiktok_7580412463712095495 Fıstık Ezmeli Yulaf Topları, tiktok_7580784403081612551 Elmadan Marshmallow, tiktok_7581164894708403463 Elmalı turta tadında yulaf kasesi, tiktok_7581544896087985426 Cennet Hurması Pudingi, tiktok_7581898606219627794 Orman Meyveli Yulaf Kasesi, tiktok_7582318483505974535 Köz Biberden Cips, tiktok_7582660038515248402 Leblebi Topları, tiktok_7583010489542708488 Ev Yapımı Granola, tiktok_7583402446093831442 20 g Proteinli San Sebastian, tiktok_7583781267175492882 Elmalı parfe tadında yulaf kasesi, tiktok_7584123300494757128 Brownie, tiktok_7584493265500540167 Tavada Pizza, tiktok_7584885510720507143 Kakaolu Muz Topları, tiktok_7585266110438837512 Tahin Sufle, tiktok_7585649385275411720 Muzlu Yulaf Kasesi, tiktok_7585985843492310279 Banana Bread, tiktok_7586369828240362760 Ödem Atıcı Detoks İçeceği, tiktok_7587096981122649352 Dondurulmuş Muz Lokmaları, tiktok_7587500583020416274 Gece Atıştırmalığı (Havuçlu Salatalıklı Yoğurt), tiktok_7587854062469582098 Ballı Portakal Topları, tiktok_7588239757583387922 Ballı Kar Topları, tiktok_7588609864570506503 Ev Yapımı Sağlıklı Gofret, tiktok_7588981347654421767 Yulaflı Tok Tutan Köfte, tiktok_7589325426292493575 Narlı Yoğurtlu Dondurulmuş Tatlı, tiktok_7589699881560706311 Fırın Gerektirmeyen Brownie, tiktok_7590075632080407816 Fit Mozaik Pasta, tiktok_7590481864758955271 Ispanaklı Pratik Fırın Omlet, tiktok_7591177547493248264 Unsuz Fit Poğaça, tiktok_7591178202739969287 Pratik Zeytinli Meze, tiktok_7591584622710902034 Kasede Yulaflı Cookie, tiktok_7591961872702704914 Kış Çayı, tiktok_7592690760227605767 Fit Tiramisu Topları, tiktok_7593060481737231623 Elmalı Pancake, tiktok_7593790492081458439 Fit Limon Topları, tiktok_7594177934689062152 Kapalı Hamburger, tiktok_7594520601990008082 Ispanaklı Krep, tiktok_7594889501701459208 Tahinli Kurabiye, tiktok_7595268036429466887 Muzlu Mousse, tiktok_7596018974148594951 Elmalı Çörekler, tiktok_7596406054129241362 Çıtır Çikolata Diskleri, tiktok_7596772410905365767 Fit Yağlama, tiktok_7597121750815591687 Elmalı Kek, tiktok_7597476794165382418 Fit Japon Cheesecake, tiktok_7597887034908364039 Fit Japon Cheesecake, tiktok_7598236834266746130 Pesto Soslu ve Domatesli Pratik Kahvaltı Ekmeği, tiktok_7598626164361432338 3 Malzemeli Cevizli Kurabiye, tiktok_7599016961770638610 Çikolatalı Muz Topları, tiktok_7600087055103724818 Fit Saray Muhallebisi, tiktok_7600494302707338514 Havuç Topları, tiktok_7600841304943168776 Kuru Kayısılı Sütlü Karışım, tiktok_7601213819297271048 Gün Kurusu veya Kuru İncirli Sütlü Karışım, tiktok_7601585518123502855 Fıstıklı Hurma Topları, tiktok_7602300640898927879 Fırında Sütlaç, tiktok_7602688665210391815 Geceden Kalma Yulaf, tiktok_7603437370335038727 50 g Proteinli Soğan Burger, tiktok_7604188586719710471 Kakaolu Nohut Topları, tiktok_7604939572513983751 Limonlu Cheesecake Tadında Yulaf Kasesi, tiktok_7606425668309617928 Yüksek Proteinli Kıymalı Lavaş Dürüm, tiktok_7607139275389357319 Pratik Pancar Mezesi, tiktok_7607898472964017426 Havuç Burger, tiktok_7608273878380481810 Sahur İçin Proteinli Kefir Kasesi, tiktok_7608657095738559752 Sahurluk Yulaflı Muffin, tiktok_7609408374853127442 Orman Meyveli Protein Cup, tiktok_7610157763913600263 Kabızlık Giderici Lif Karışımı, tiktok_7610515266677656850 Karamelize Hurmalı Tarçınlı Yoğurt, tiktok_7611253348515319048 Hurmalı Sütlü Tatlı, tiktok_7613070570451717384 Vişneli Proteinli Brownie, tiktok_7613815664612003090 Hurmalı Mousse, tiktok_7614598580061490450 Proteinli Pancake, tiktok_7615314990517554439 Yalancı Profiterol, tiktok_7617562213888314642 10 Dakikada Fırında Lahmacun, tiktok_7618317629148744968 Probiyotik Puding, tiktok_7619057742237404424 Glütensiz Baklava, tiktok_7621618743407299847 Diyete Uygun Tavuk Shawarma Dürüm, tiktok_7622756117969505554 Çıtır Elmalı Fit Sarma, tiktok_7623499450215976199 Ballı Avokadolu Patates Oturtması, tiktok_7624235189190872327 Avokadolu Smoothie, tiktok_7624950573837618450 Hurmalı Kurabiye, tiktok_7625713338361662728 Antrenman Öncesi Proteinli Karabuğday Sandviçi, tiktok_7626458879919967506 Çilekli Ispanak Salatası, tiktok_7627931722960735496 Yeşil Ayran, tiktok_7628650790873320722 Fit Limonlu Cheesecake, tiktok_7630895198893083911 Ton Balıklı Quark Salatası, tiktok_7631249614963772680 Protein Bar, tiktok_7632745419730144520 Viral Big Mac Salatası, tiktok_7634239043282275591 Fit Mochi, tiktok_7634623094761524487 Banana Bread Balls (Muzlu Yulaf Topları), tiktok_7634985645399674120 Tahin Pekmezli Kurabiye, tiktok_7636086832761031954 Protein Puding, tiktok_7638676599608446216 Ferahlatıcı Tok Tutan Smoothie, tiktok_7639050963377999111 Tavuk Wrap, tiktok_7639415935299767560 Glütensiz, Şekersiz Cevizli Tahinli Baklava, tiktok_7652040989829238024 58 Gram Proteinli Omlet, tiktok_7652781859457486098 Ferahlatıcı Ananaslı Limonata, tiktok_7654272548766633224 Tavada Yulaf Tostu, tiktok_7655004537148771592 Proteinli Pirinç Patlağı Atıştırmalığı, tiktok_7655770944128044306 Çıtır Tavuk Sarma, tiktok_7657235074580057352 Çilekli Brezilya Limonatası, tiktok_7657979047988808967 Mangolu Yüksek Proteinli Yulaf Kasesi, tiktok_7663903284150799624 Teksas Tost Burger, tiktok_7664288197131734280 Karamelize Muzlu Tost, tiktok_7665012094365994248 Yüksek Proteinli Ayran Aşı Çorbası, tiktok_7665417575244844306 Pirinç Yufkasından Pratik Mantı, tiktok_7666138660424666375 Hindistan Cevizli Şeftali Topları, tiktok_7666996325677796616 Orman Meyveli Soğuk Pasta, tiktok_7667599465854831879 Frambuazlı Hindistan Cevizi Topları, tiktok_7672053203235507463 Yüksek Proteinli Tavuk Quesadilla, tiktok_7673176405269679368 Ev Yapımı Tam Buğday Lavaş, tiktok_7673553196551326994 Şeftalili Cheesecake Cup, tiktok_7674295502740933906 Ev Yapımı Coco Pops, tiktok_7675404671384636690 Tavuklu Kabak Spagetti, tiktok_7676149002538355986 Kıymalı Quesadilla, tiktok_7677636654659652871 3 Malzemeli Pratik Kurabiye, tiktok_7677996947554209042 Fit Beyti Kebabı, tiktok_7678755466918268167 Ev Yapımı Yulaf Sütü, tiktok_7680231774286351624 Fit Nugget, tiktok_7680609524104957191 Çıtır Tavuk Wrap, tiktok_7683197569333284114 Çıtır Muzlu Yulaf Kasesi, tiktok_7683866855714376978 Fit Tavuk Tantuni, tiktok_7684677186271317255 Kuru Kayısılı Sütlü Karışım, tiktok_7685047703444770066 10 Dakikada Fırında Lahmacun, tiktok_7685427646313827592 Ton Balıklı Quark Salatası, tiktok_7685799764574620946 Banana Bread Balls (Muzlu Yulaf Topları), tiktok_7686154993098968328 Fit Limon Topları
  - [karar] SIKILASMA: karar[uretim:kbh:tavuk] blok: False -> True
