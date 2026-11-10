# Klinik eczacı (Melih Bey) onayı bekleyen ilaç kuralları

Görev 44 (8 Kasım 2026). Hüsna Gökçel (diyetisyen) bu kuralları onayladı; klinik eczacı ulaşılamadı.
Kayıt: `data/clinical_evidence_registry.json` → her kuralda `eczaci_onayi_bekliyor: true`.

**Davranış:** Kural, eşleşen besinde kendi seviyesini verir (taslak değil). Kuralın kapsamı dışındaki besin için ilaç hâlâ
"Emin değilim" verir (`kapsam_onayli_mi` / `taslak_ilac_mi`, `src/medical_knowledge/medication_rules.py`). Bayrak YALNIZ
Melih Bey'in onayıyla kalkar; kalktığında o ilacın kapsam dışı besini "kayıtlı kısıt yok" olur (kasıtlı gevşeme: ayrı onay gerekir).

Form: `data/klinik_onay/husna_toplu_2026-11-08.xlsx` (sha256 `7587e1f87a77d567fa90ce7c2f6ddea9a09bf1bee7c57e15fa44ce97419c3c13`), sayfa 1.
Kanıt: FDA etiketi (sayfa referansı kayıtta) + uzman formu (madde N = sayfa 1 satır N+1).

| Kural kimliği | İlaç / besin | Seviye | Form | FDA etiketi (sayfa) | Melih Bey: Onay/Düzelt/Sil + not |
|---|---|---|---|---|---|
| `ramipril-potassium-salt-substitute:v1` | Ramipril / tuz ikamesi, K takviyesi | Dikkat | madde 1 (satır 2), Onay | s.4, 19 | |
| `spironolactone-potassium-rich-foods:v1` | Spironolakton / tuz ikamesi, K takviyesi, muz | **Kaçın** (Dikkat'ten) | madde 2 (satır 3), Düzelt | s.4, 9, 14 | |
| `lithium-sodium-intake-consistency:v1` | Lityum / tuzsuz, az tuzlu, düşük sodyumlu | Dikkat | madde 3 (satır 4), Onay | s.18, 20 | |
| `lithium-caffeine-intake:v1` (YENİ) | Lityum / kafein kaynakları | Dikkat | madde 3 (satır 4) | sayfa referansı yok (yalnız uzman formu) | |
| `losartan-potassium-salt-substitute:v1` | Losartan / tuz ikamesi, K takviyesi | Dikkat | madde 4 (satır 5), Onay | s.9, 24, 26 | |
| `valsartan-potassium-salt-substitute:v1` | Valsartan / tuz ikamesi, K takviyesi | Dikkat | madde 5 (satır 6), Onay | s.10, 24 | |
| `colchicine-grapefruit:v1` | Kolşisin / greyfurt | Kaçın | madde 6 (satır 7), Onay | s.5, 13, 15 | |
| `tacrolimus-grapefruit:v1` | Takrolimus / greyfurt | Kaçın | madde 8 (satır 9), Onay | s.6, 29 | |
| `cyclosporine-grapefruit:v1` | Siklosporin / greyfurt | Kaçın | madde 9 (satır 10), Onay | s.15, 16 | |
| `allopurinol-alcohol-cns:v1` | Allopürinol / alkol | Dikkat | madde 10 (satır 11), Onay | s.7, 15 | |
| `levothyroxine-soy-absorption:v1` | Levotiroksin / soya | Dikkat | madde 11 (önceki onay 2026-10-30; satır 12 yeniden Onay) | §7.9 s.13 | |
| `levothyroxine-walnut-absorption:v1` | Levotiroksin / ceviz | Dikkat | madde 12 (satır 13), Onay | §7.9 s.13 | |
| `levothyroxine-grapefruit-absorption:v1` | Levotiroksin / greyfurt (suyu dahil) | Dikkat | madde 13 (satır 14), Onay | §7.9 s.13 | |
| `levothyroxine-fiber-absorption:v1` (YENİ) | Levotiroksin / pamuk tohumu küspesi, yüksek lifli besinler | Dikkat | madde 14 (satır 15), Onay | §7.9 s.13 | |

## Eczacıya özel sorular
- Spironolakton: Kaçın kapsamı şimdilik yalnız tuz ikamesi, potasyum takviyesi ve muz. "Potasyumdan zengin diğer besinler" listesi onaylı bir kaynaktan gelmedi (docs/klinik/husna_sorular_2.md madde 2).
- Allopürinol / alkol: etiketteki gerekçe uyuşukluktur, emilim etkileşimi değil.
- "Hindistan cevizi" levotiroksin ceviz kuralını tetikler (fail-closed yanlış pozitif, Görev 37-4'te kabul edildi).

## Bu listenin dışında
- Simvastatin + greyfurt (`simvastatin-grapefruit-juice:v1`): Kaçın ve TASLAK kalır; Hüsna kaynağa tekrar bakacak.
- Linezolid/MAO (`linezolid-high-tyramine:v2`): terimler eklendi (sıkılaştırma); kural zaten onaylı çalışıyordu, eczacı bayrağı konmadı.
