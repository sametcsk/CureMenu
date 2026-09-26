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
