# Bilinen sorunlar (klinik eşleştirme)

## "kola" terimi "kolay" sözcüğünü yakalıyor (Görev 44'te bulundu, düzeltilmedi)
- Terim `kola` (kafein / lityum-kafein kuralı), "kolay tarif" gibi metinlerde sağ-açık eşleşir: kafein intoleransında ve lityum kullanıcısında Dikkat verir.
- Yön: fail-closed yanlış pozitif (gevşeme değil). Kurucu kararı (8 Kasım 2026): bu görevde düzeltilmez.
- Not: dondurulmuş referans eşleştirici (`tests/test_eslestirici_gevseme_yok.py`) ve ilaç kuralı sol-bağlam istisnası politikasıyla birlikte değerlendirilmeli.

## YÜKSEK ÖNCELİK — ayrı görev: `medication_safety_events` metadata'sında ilaç adı (Görev 44 incelemesinde bulundu, 10 Kasım 2026)
- `src/medical_knowledge/safety_checker.py::medication_safety_events` olay metadata'sına `normalized_names` (normalleştirilmiş ilaç adları) yazıyor. Sıfır-PHI kuralı (telemetri/log/analitik: ilaç adı yok, yalnız sayaç) ile çelişir.
- Bu diff'ten gelmiyor (önceden vardı). Kurucu kararı: Görev 44'te DOKUNULMAZ; ayrı görev, YÜKSEK öncelik. Önce olayın nereye yazıldığı/okunduğu doğrulanmalı (kimlik hash'li mi, saklanıyor mu), sonra adlar sayaca çevrilmeli.
