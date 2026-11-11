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
