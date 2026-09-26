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
