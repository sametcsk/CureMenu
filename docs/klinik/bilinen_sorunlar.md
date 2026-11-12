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

## Görev 50d — Tek bileşenli temel gıdaları yapısal kuralla "içeriği bilinir" işaretlemek (Görev 50b'de bulundu, ayrı görev)
- Görev 50 `icerik_bilinir` yalnız katalog girdisini ve malzemeli standart yemeği "içeriği bilinir" sayar. Tarçın, soğan, sebze gibi tek bileşenli temel gıdalar alerjili profilde "Emin değilim" alır.
- Görev 50b çıkış hattı bu kartları (gerekçesi yalnız "alerji içeriği bilinmiyor", adı tanınan, alerjen grubu alias'ı olmayan) ENGELLEMEZ, yalnız kart olarak gösterir (kurucu kararı, 11 Kasım 2026). Kart yine "Emin değilim" der.
- Yapılacak: tek bileşenli temel gıdaları yapısal bir kuralla (liste değil) "içeriği bilinir" işaretlemek. **Kural Hüsna onayına.**
- İlgili kesin sonuç (Görev 50b ölçümü, fındık profili): "ızgara tavuk", "mevsim salata", "tam tahıl" öneri metninde ENGELLENİR (niteleyici sözcük sözlükte yok, kural (a)); fail-closed yanlış pozitif.
- 50b inceleme 2. tur (Y1, 12 Kasım 2026): aynı yanlış pozitif artık Kaçın düzeyi her profilde (ör. varfarin: "ızgara tavuk / mevsim salata") — önerilen "ad tanınmadı" öğesi engeller. "notr" sunum da engeller (ör. varfarin bilgi cevabında "tam tahıl").
- **Bilinen açık (50b ORTA-2, kurucu kararı 12 Kasım 2026):** ayrıştırıcı model taslağındaki niteleyiciyi düşürürse taslaktan deterministik geri kazanım YALNIZ öğenin hemen önündeki, "-lı/-li/-lu/-lü" ekli ve sözlükte tanınmayan sıfatı yakalar ("nutellalı krep", "oreolu krep"). Ek almamış niteleyici ya da marka ("X marka gofret", "nutella krep") ayrıştırıcı düşürürse YAKALANMAZ; öğe yalın adıyla ("krep") değerlendirilir. Harfiyen biçim (önde+arkada her sözlük dışı sözcük) "bir", "ve", "yiyebilirsin" yüzünden derlemde engeli 15 → 31'e çıkardı, reddedildi. Kilit: `tests/test_sohbet_uygunluk_50b.py::test_orta2_bilinen_acik_eksiz_niteleyici` (xfail strict).
- Kabul edilen fail-closed yanlış pozitif (50b odaklı inceleme DÜŞÜK): sözlükte olmayan yiyecek dışı -lı sıfatlar ("proteinli kahvaltı", "lezzetli çorba", "dengeli etli") Kaçın düzeyi profilde öğeyi "ad tanınmadı" yapar ve öneri metnini engeller. Kesmeli marka eki ("Nutella'lı") yakalanır.
- Besin önermeyen elle yazılmış hızlı cevaplar (açıklama, ürün/güven, levotiroksin/varfarin zamanlaması) kısıtlı profilde çıkış denetimine girmez (`chat_intents.intent_fast_answer_turlu` ikinci değeri); öneren dallar (tatlı, kahve, IBS, kahvaltı, akşam, diyabet ara öğünü) girer. Yeni dal eklenirken tür açıkça seçilmelidir.

## Görev 50b K2 — Menü taramasında içeriği bilinmeyen malzeme "uygun" sınıfına çıkabilir (ayrı görev)
- `menu_agent.py:207-209`: alerjili profilde malzeme listesi dolu ama içeriği bilinmeyen kalem (`["krep", "nutella"]`) `alerji_icerik_belirsiz` False, `_yemek_denetimi` ihlalsiz → menüde yazan malzemeyle "uygun" olabilir. Kurucu kararı (11 Kasım 2026): ayrı görev; yön: alerjili profilde `icerik_bilinir` olmayan malzemede tavan "teyit".

## D-003 + ORTA-2 — Profilin yanlış alanına yazılan alerji/intolerans (Görev 50'de bulundu, ayrı görev)
- D-003 (denetim 2026-11-11): `hastaliklar=["laktoz intoleransı"]` → süt/peynir "Kayıtlı kısıt bulunmadı" (öğe `unresolved_profile_items`'ta, hastalık kaynaklı çözümsüz öğe karardan bilinçli çıkarılıyor; değişmez 1).
- ORTA-2 (Görev 50 bağımsız inceleme 1. tur): `hastaliklar=["fındık alerjisi"]` hiç kural üretmiyor (evidence boş); "nutella" kartta "Kayıtlı kısıt bulunmadı", markette "safe". Görev 50 düzeltmesi yalnız ALERJİ alanını (`alerji_alani_dolu`) görür.
- İkisi aynı ürün kararı: hastalık alanında bilinen alerji/intolerans adı geçerse "Emin değilim" mi, yoksa kullanıcı doğru alana mı yönlendirilir. Kurucuya sorulacak; değişmez 1 (hastalık asla besin olmaz) korunmalı.

## DÜŞÜK — Yalnız boşluk içeren alerji kaydı market'te "safe" (Görev 50 bağımsız inceleme 2. tur, ayrı görev)
- `assess_item_health("nutella", allergies=["  "], diseases=[])` → `safe`; boş liste `[]` → `unknown`. Profil modeli (`AileUyesi.alerjiler`) boşluklu öğeyi elemiyor; `health.py` ham listeye (`has_profile_data`, `if not allergies`), çözücü temizlenmiş listeye (`_clean`) bakıyor.
- `main` ile aynı davranış (Görev 50 gevşetmedi). Düzeltme yönü: `health.py`'de alerji listesini `_clean` ile aynı biçimde temizlemek (tek satır) ya da modelde boş öğeyi elemek. Kurucu kararı (11 Kasım 2026): ayrı görev.

## YÜKSEK — `cikisi_denetle` onarımında `RizaGerekli` yutuluyor (Görev 50b odaklı inceleme, ayrı görev)
- Yer: `src/chat_guvenlik.py` `cikisi_denetle`, `generate_with_safety_repair` çevresindeki `except Exception` (Görev 25c'den). `_yeniden_yaz` → `invoke_with_model_fallback` → `llm_izni_kontrol` rıza eksikse `RizaGerekli` atar; bu blok onu da yakalayıp `CIKIS_GUVENLI_DEGIL` döndürür.
- **Doğrulama (12 Kasım 2026, sonda):** yurt dışı aktarım rızası olmadan LLM çağrısı YAPILMIYOR. `llm_izni_kontrol` istemci kurulmadan önce çalışır (`src/llm.py`, `invoke_with_model_fallback` başı); sondada `build_llm` 0 kez çağrıldı, sonuç `CIKIS_GUVENLI_DEGIL`, onarım 0. Ayrıca `/api/chat` `Depends(yurtdisi_rizasi_sart)` ile rızayı baştan şart koşar; kısıtlı profilde taslak ayrıştırması (`sohbet_ayristirici.ayristir`) `RizaGerekli`'yi yutmaz.
- Gerçek etki: tur ortasında rıza geri alınırsa kullanıcı 403 `consent_required` (rıza istemi) yerine "güvenle eşleştiremedim" metni görür; davranış fail-closed, veri aktarımı yok. Kurucu YÜKSEK işaretledi (rıza akışının sessizce bozulması).
- Düzeltme yönü: `except RizaGerekli: raise` (v2 `denetim.py:250` ile aynı desen) + test.

## Bilinen etiket sorunu — denetlenmiş niyet cevabı `response_path="deterministic_intent"` (Görev 50b)
- Kısıtlı profilde besin öneren elle yazılmış cevap artık çıkış denetiminden geçer ve LLM ile yeniden yazılabilir (onarım ≤2) ya da `CIKIS_GUVENLI_DEGIL` olur; karar kaydı ve tur kaydı yine `deterministic_intent` + `fast_path: True` der. Analitik/denetim kaydı yanıltıcı. Düzeltme yönü: denetimden geçen/değişen cevaba ayrı yol etiketi (analitik `event_name` kapalı kümesini etkiler mi kontrol edilmeli).

## Borç — `src/routers/chat.py` 1679 satır (Görev 50b)
- Bilinen borç listesindeki dosya (800 sınırı; 27 Eyl 1646) Görev 50b ile 1663 → 1679 oldu (+16: şablon erken dönüşü, niyet cevabı denetimi, doğal yol istisnası). Bölme ayrı görev; 50b denetim adımları `chat_guvenlik.py`'ye taşınabilir.
