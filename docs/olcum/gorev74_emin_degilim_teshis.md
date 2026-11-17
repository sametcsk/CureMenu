# Görev 74 — "Emin değilim" teşhisi (yalnız teşhis, çözüm önerisi yok)

5 profil × 40 besin = 200 kart (taban ile aynı küme; eski ölçüm 131/200 çıkmaz).

## kapalı: çıkmaz 153/200 · Dikkat/karar 4 · Emin değilim/cikmaz 153 · Kayıtlı kısıt bulunmadı/karar 14 · Kaçın/karar 29

| Profil | Neden (kural kimlikleri) | Sınıf | Kart | 3 örnek |
|---|---|---|---|---|
| P1_ayse | medication:unknown | cikmaz | 39 | Simit, Poğaça (peynirli), Açma |
| P1_ayse | allergy-nut-cross-contact:v1, medication:unknown | cikmaz | 1 | fıstık ezmesi |
| P2_mehmet | medication:unknown | cikmaz | 40 | Simit, Poğaça (peynirli), Açma |
| P3_ece | allergy:icerik_bilinmiyor | cikmaz | 11 | tuz, bal, zeytinyağı |
| P4_tiroid_colyak | medication:taslak_kapsam_disi | cikmaz | 22 | Menemen, Mercimek çorbası, Kuru fasulye |
| P5_bobrek_gut | medication:taslak_kapsam_disi | cikmaz | 35 | Simit, Menemen, Mercimek çorbası |
| P5_bobrek_gut | disease-kidney-phosphate-additive:v1, medication:taslak_kapsam_disi | cikmaz | 2 | Açma, Yayla çorbası |
| P5_bobrek_gut | medication:taslak_kapsam_disi, warfarin-vitamin-k-consistency:v2 | cikmaz | 2 | İmam bayıldı, Izgara köfte |
| P5_bobrek_gut | disease-kidney-phosphate-additive:v1, medication:taslak_kapsam_disi, warfarin-vitamin-k-consistency:v2 | cikmaz | 1 | Poğaça (peynirli) |

## açık + tohum: çıkmaz 99/200 · Dikkat/karar 24 · Emin değilim/cikmaz 99 · Emin değilim/teyit_tipik 31 · Kayıtlı kısıt bulunmadı/karar 15 · Kaçın/karar 31

| Profil | Neden (kural kimlikleri) | Sınıf | Kart | 3 örnek |
|---|---|---|---|---|
| P1_ayse | medication:unknown | cikmaz | 31 | Simit, Poğaça (peynirli), Açma |
| P1_ayse | medication:unknown | teyit_tipik | 5 | karabiber, su, süzme yoğurt |
| P1_ayse | food_constraints:teyit, medication:unknown | teyit_tipik | 3 | zeytinyağı, kakao, yulaf unu |
| P1_ayse | allergy-nut-cross-contact:v1, medication:unknown | cikmaz | 1 | fıstık ezmesi |
| P2_mehmet | medication:unknown | cikmaz | 32 | Simit, Poğaça (peynirli), Açma |
| P2_mehmet | medication:unknown | teyit_tipik | 8 | zeytinyağı, karabiber, su |
| P3_ece | allergy:icerik_bilinmiyor | cikmaz | 3 | tuz, bal, tarçın |
| P3_ece | allergy:icerik_bilinmiyor | teyit_tipik | 3 | zeytinyağı, su, tahin |
| P3_ece | food_constraints:teyit | teyit_tipik | 3 | karabiber, tam buğday lavaş, yulaf unu |
| P4_tiroid_colyak | food_constraints:teyit, medication:taslak_genel, medication:taslak_kapsam_disi | teyit_tipik | 1 | su |
| P5_bobrek_gut | disease-kidney-review:v1, medication:taslak_genel | cikmaz | 27 | Simit, Menemen, Mercimek çorbası |
| P5_bobrek_gut | disease-kidney-review:v1, medication:taslak_genel | teyit_tipik | 8 | zeytinyağı, karabiber, su |
| P5_bobrek_gut | disease-kidney-phosphate-additive:v1, disease-kidney-review:v1, medication:taslak_genel | cikmaz | 2 | Açma, Yayla çorbası |
| P5_bobrek_gut | disease-kidney-review:v1, medication:taslak_genel, warfarin-vitamin-k-consistency:v2 | cikmaz | 2 | İmam bayıldı, Izgara köfte |
| P5_bobrek_gut | disease-kidney-phosphate-additive:v1, disease-kidney-review:v1, medication:taslak_genel, warfarin-vitamin-k-consistency:v2 | cikmaz | 1 | Poğaça (peynirli) |

