# Bilinen sorunlar (klinik eşleştirme)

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

## Görev 50c — Kaçın kuralı olan ilaç/hastalık profillerinde içeriği bilinmeyen besin (Görev 50'de bulundu, ayrı görev)
- Görev 50 (D-001) düzeltmesi yalnız ALERJİ alanından gelen kurallarla tetiklenir (kurucu kararı 2, 11 Kasım 2026). Kaçın düzeyinde kuralı olan ilaç/hastalık profillerinde (linezolid/MAO, spironolakton, greyfurt ilaçları, gut) içeriği bilinmeyen besin hâlâ "Kayıtlı kısıt bulunmadı" alabilir; ör. linezolid + pizza.
- Yapılacak: önce ölçüm (kaç profil × besin), sonra tasarım; `besin_karari.icerik_bilinir` yüklemi yeniden kullanılabilir.
- İlgili: alerjili profilde Dikkat kararı veren ama içeriği bilinmeyen besin de Dikkat'te kalır (düzeltme yalnız "kısıt yok" dalını sıkılaştırır; onaylı tasarım).

## D-003 + ORTA-2 — Profilin yanlış alanına yazılan alerji/intolerans (Görev 50'de bulundu, ayrı görev)
- D-003 (denetim 2026-11-11): `hastaliklar=["laktoz intoleransı"]` → süt/peynir "Kayıtlı kısıt bulunmadı" (öğe `unresolved_profile_items`'ta, hastalık kaynaklı çözümsüz öğe karardan bilinçli çıkarılıyor; değişmez 1).
- ORTA-2 (Görev 50 bağımsız inceleme 1. tur): `hastaliklar=["fındık alerjisi"]` hiç kural üretmiyor (evidence boş); "nutella" kartta "Kayıtlı kısıt bulunmadı", markette "safe". Görev 50 düzeltmesi yalnız ALERJİ alanını (`alerji_alani_dolu`) görür.
- İkisi aynı ürün kararı: hastalık alanında bilinen alerji/intolerans adı geçerse "Emin değilim" mi, yoksa kullanıcı doğru alana mı yönlendirilir. Kurucuya sorulacak; değişmez 1 (hastalık asla besin olmaz) korunmalı.

## DÜŞÜK — Yalnız boşluk içeren alerji kaydı market'te "safe" (Görev 50 bağımsız inceleme 2. tur, ayrı görev)
- `assess_item_health("nutella", allergies=["  "], diseases=[])` → `safe`; boş liste `[]` → `unknown`. Profil modeli (`AileUyesi.alerjiler`) boşluklu öğeyi elemiyor; `health.py` ham listeye (`has_profile_data`, `if not allergies`), çözücü temizlenmiş listeye (`_clean`) bakıyor.
- `main` ile aynı davranış (Görev 50 gevşetmedi). Düzeltme yönü: `health.py`'de alerji listesini `_clean` ile aynı biçimde temizlemek (tek satır) ya da modelde boş öğeyi elemek. Kurucu kararı (11 Kasım 2026): ayrı görev.
