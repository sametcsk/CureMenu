# CureBot v2 — Mimari Tasarım (14 Ekim 2026)

Kaynak: Görev 25a envanteri (`.tmp/reports/gorev25a_curebot_envanter.md`).

## Bugünkü durum (25a bulguları)
- /api/chat = 22 basamaklı merdiven; ilk eşleşen basamak cevap verir. ~250 alt dize kalıbı 4 dosyada (curebot_intent.py, chat_intents.py vb.); bozuk kodlamalı kalıplar, ölü kod (chat.py:1204-1221).
- **P0: Klinik kararı LLM veriyor.** "Atorvastatin + greyfurt": ilaç–besin modülü "caution" biliyor ama sohbet giriş kapısı çağırmıyor (chat.py:667-731); doğal cevap yolunda ilaç–besin denetimi yok (chat.py:503-506); araç döngüsünün son metni denetlenmiyor (chat.py:1588).
- 503'te yedek modele geçilmiyor (llm.py:146-155 yalnız "model bulunamadı"); hata şablonu yanlış niyete düşüyor; gecikme 5–42 sn.
- Araçlar kopuk: bütçe motoru, yemek arama, standart yemekler, saat bağlı değil; "bugün kaç kalori" bütçeden farklı sayı; "simit yedim ekle" hiçbir şey kaydetmiyor.
- Kalite ölçülmüyor (25b ile çözülüyor).
- Korunacaklar: tek LLM çıkış kapısı (rıza + maskeleme, llm.py:101-102); hedef kişi netleştirme; GENERATE→CHECK→REPAIR≤2→fail-closed; sayı disiplini; karar kayıtları + Chroma'nın dışa aktarma/silme/saklama kapsamında olması.

## v2 ilkeleri
1. Model düşünür ve konuşur; **karar ve sayı deterministik araçlardan** gelir.
2. Her eylem bir araçtır; yazan araçlar önizleme + kullanıcı onayı ister.
3. Hafızaya yazma kullanıcı onayıyla.
4. Çıkış denetimi: cevapta geçen her yemek/malzeme kural motorundan yeniden geçer; model metni kural kararıyla çelişirse engelle + onar (≤2), olmazsa fail-closed güvenli metin.
5. Kalite sabit altın setle (tests/eval/) her değişiklikte ölçülür.

## Bileşenler
- **Ön kapılar (aynen):** rıza, kota, enjeksiyon, hedef kişi, profil çelişkisi.
- **Ajan:** tek orkestratör, Gemini fonksiyon çağırma; mod sınıflandırma (karar/öneri/takip/plan/bilgi/tahlil/duygusal/kapsam_dışı) politika seçer (izinli araçlar + cevap kuralları).
- **Araçlar:** besin_karar (kural motoru + ilaç–besin + alerji/intolerans), yemek_ara (USDA + onaylı standart yemekler), butce_durum, butce_ekle (önizleme→onay), plan_oku, plan_degistir (öneri→onay), tarif_ara (profil süzgeçli), hafiza_oner (öneri→onay).
- **Çıkış denetimi:** varlık çıkarma (yemek/malzeme) → kural motoru → çelişki kontrolü; karar kartları araç çıktısından (yapılandırılmış), metinden değil; araç çıktısında olmayan sayılar silinir.
- **Mod politikaları:** tahlil = sayı yorumu yok, hekime yönlendir (acil eşik tablosu ancak hekim/diyetisyen onaylıysa); duygusal = empati, suçlama yok, gerekirse profesyonel destek; kapsam dışı = nazik ret + yönlendirme.
- **Dayanıklılık:** 503/504/429'da üstel geri çekilmeli yeniden deneme + yedek model; hata metni moda uygun.

## Aşamalar
- **25b:** Altın soru seti + ölçüm düzeneği (taban ölçüm).
- **25c:** Mevcut sistemde acil yamalar: ilaç–besin kontrolü sohbet girişine, son metin denetimi, 503 yedek model, kırık kalıplar ("ekle", "tahlilimde", "ilacı alayım").
- **25d:** v2 ajanı + araçlar bayrak arkasında, gölge modda; altın setle eski/yeni karşılaştırma.
- **25e:** Geçiş; eski merdiven ve kalıplar silinir.
