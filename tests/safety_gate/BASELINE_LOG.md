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
