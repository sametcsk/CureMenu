# Görev 72 — Kurucunun elle test bulguları: teşhis (ADIM A, kod yok)

Tarih: 15 Kas 2026 · Dal: `gorev72-elle-test` (main @ 08854ec, kod değişmedi).

**Kanıt kaynakları:**
- Kurucunun oturumu, yerel `healmenu.db` (salt-okunur; yalnız metadata, süre ve kural kimliği okundu, sağlık metni loga basılmadı).
- LLM'siz yeniden üretim: TestClient ve geçici DB'li gerçek uvicorn.
- Tek gerçek ölçüm koşusu: geçici DB, **4 Gemini isteği** (bütçe 15).

Ham çıktılar `.tmp/g72/`: `bugun.txt`, `cevaplar.txt`, `ece_alan.txt`, `planlar.txt`, `eslesme.txt`, `repro6.txt`, `repro6b.txt`, `olcum5*.txt`, `envanter.txt`. Geçici DB'ler silindi, sunucular kapatıldı.

**Kurucu ek kuralları uygulandı:**
- Hardcode yok: yeni kelime ya da ilaç listesi önerilmiyor.
- Her çözümde "hangi veriden türetiliyor" satırı var.
- Her madde için üç kez "neden?" soruldu, tasarım düzeyine inildi.
- Aynı köke çıkan maddeler birleştirildi.

## Kök haritası (7 madde → 6 kök)

| Kök | Kapsadığı madde(ler) | Özet |
|---|---|---|
| **K1** Sohbette "bekleyen soru" durumu yok | 1 | Netleştirme cevabı yeni soru gibi işleniyor; asıl soru kayboluyor |
| **K2** Kişi adı ile besin sözlüğü ayrılmıyor | 1 ("demir") | Soyadı "Demir", ilaç-etkileşim terimi "demir" olarak besin kartı üretiyor |
| **K3** Profil metni girişte çözülmüyor; "tanınmadı" sinyali iki ayrı mekanizmada | 2 + aile cevabının gizlenmesi (+ 66/G5) | "Tansiyon ilacı" hiçbir yerde uyarı almıyor, ama her kartı "Emin değilim" yapıp öneriyi engelliyor |
| **K4** Kısıt türü veride yok; metin, değerin yazıldığı alandan tahmin ediliyor | 3 | Laktoz kuralı `alerjiler` alanında, mesajı "alerji" kalıbına düşüyor |
| **K5** Kayıtlı çıktıların kural/politika sürümü yok | 4 | Aile planı 20 Ağustos'tan; kalori temizliğinden (25 Eylül) önceki LLM tahminlerini gösteriyor |
| **K6** Tek, yedeksiz LLM sağlayıcısına senkron bağımlılık + soğuk başlangıç | 5 (+ madde 1'in tetikleyicisi) | Plan süresinin %93'ü tek LLM çağrısı; ilk istekte +17 s model yükleme; ayrıştırıcı 10 s'de düşüyor |
| **K7** Mutasyon/hesap uçlarında sonuç ve hata anlamı belirsiz | 6 | Başkasının üyesini silme 200; 401 hem "jeton bitti" hem "yanlış şifre" demek |

---

## K1 — Netleştirme cevabı yeni besin sorgusu gibi işleniyor (madde 1)

**Olay sırası (kurucu oturumu, `interaction_logs` metadata, `llm_usage`):**

| Saat | Kaynak | Yol | Neden |
|---|---|---|---|
| 13:33:56 | `message_relationship` | `natural_fast_path` | "kızıma… öner": 3 öneri |
| 13:34:43 | `continuity` | `error_fallback` | "tavuk soteyi nasıl yaparım": 8 LLM çağrısı, toplam 29,8 s, 30 s tur sınırı (`CHAT_TOPLAM_SURE_SN`); bir çağrı 12,3 s sürüp 7 token üretmiş |
| 13:35:16 | `parser_unavailable` | `clarification` | Tekrar denemede ayrıştırıcı 9,7 s'de zaman aşımı → "Bu soru kimin için?" |
| 13:35:52 | `parser_unavailable_choice` | `deterministic_decision` | "ece demir": ayrıştırıcı yine 9,8 s'de düştü; seçenek birebir eşleşti → hedef **Ece doğru çözüldü**. Ama mesaj "ece demir" yeni soru olarak işlendi: "Emin değilim: mesajını güvenle değerlendiremedim" + "demir" kartı |

**Nedenler:**
- **(a) Yüzey:** "ece demir" besin sorusu sanıldı.
- **Neden 1:** Hedef seçimi doğru tanındı (`target_resolution.py:683-695`, `_secenek_cevabi`), ama tur, mesajın kendisini soru olarak işledi (`chat.py:1033` `tur_baslat(snapshot, req.mesaj, …)`).
- **Neden 2:** Asıl soru ("tavuk soteyi nasıl yaparım") hiçbir yerden geri çağrılmıyor. Netleştirme turu `user_message` ile kaydediliyor (`chat.py:1006-1014`), ama sonraki tur bunu yalnız hedef sürekliliği için okuyor (`chat.py:155-174`). Netleştirme turunda `target_id` boş olduğu için o satır bile atlanıyor (`:167`).
- **Neden 3 / (b) tasarım kökü:** **Her mesaj bağımsız yorumlanıyor; "bekleyen soru" diye bir sunucu durumu yok.**
  - Netleştirme sorusu bir durum geçişi değil, sıradan bir cevap metni.
  - Seçenekler yapısal olarak saklanmıyor: `ResolvedTurn.metadata()` aday listesini yazmıyor (`curebot_intent.py:105`).
  - Seçenek cevabı yalnız ayrıştırıcı düştüğünde aranıyor (`target_resolution.py:663-664`).
  - Bu boşluk `bilinen_sorunlar.md` Görev 67'de not edilmiş: "asıl soru cevap turundan sonra yeniden yazılmalı".

**Arayüz düğmesi:** Yok.
- Netleştirme akışı yalnız `message` olayı gönderiyor (`chat.py:1016-1018`); seçenekler metne gömülü.
- `chat-widget.js`'te seçenek olayı işleyicisi yok; yalnız sabit hızlı istemler var (`:16-35`).

**(c) Aynı kökten etkilenen başka yüzeyler:**
- **v2 sohbet:** `chat_v2.py:53-54` aynı şekilde durumsuz netleştirme döndürüyor.
- **CureBot araç yolu:** `curebot_tools.py:123-124` netleştirme metni döndürüyor, cevabı bağlamıyor.
- **Diğer netleştirme sebepleri:** "Kimin için?" dışındaki tüm sorular (`name_ambiguous`, `multiple_children`, `message_multi` vb., `target_resolution.py:737-1000`) aynı yolu izliyor. 68'deki #44/#120 soruları da cevaplandığında asıl soruyu kaybeder.
- Plan, menü, market ve dolap etkilenmiyor: bu yüzeylerde `kimin_icin` açık seçimle geliyor, netleştirme yok.

**Çözüm yönü:** Netleştirme turunu bir **durum** olarak kaydet.
- Saklanacaklar: bekleyen asıl mesajın referansı, sunulan seçeneklerin kimlik listesi, gerekçe (`reason`).
- Sonraki turda, son tur `clarification_required` ise ve mesaj sunulan seçeneklerden birine eşleşiyorsa: hedefi seçenekten al, **asıl mesajı** o hedefle işle.
- Eşleşme yoksa durum düşer ve mesaj normal tur olur. Ayrıştırıcının durumundan bağımsız çalışır.
- Arayüzde: seçenekleri yapısal bir SSE olayıyla gönder; düğme olarak çizmek dondurulmuş `frontend/` için istisna ister (kurucu kararı). Faz 2'de doğal yer.

**Hangi veriden türetiliyor:**
- Seçenek etiketleri: hesabın kayıtlı üye adları (`profile.aile_uyeleri[].ad`) + sabit "Kendim/Tüm aile" etiketleri (`messages.py`). Bugün `_secenekler` (`target_resolution.py:668-671`) bunu zaten yapıyor; yeni kelime listesi yok.
- Asıl mesaj: aynı konuşmanın son netleştirme turunun `interaction_logs.istek` alanı. Zaten saklanıyor; yeni PHI yüzeyi yok.
- Eşleşme: mevcut `_secenek_cevabi` normalizasyonu. "Kızım" gibi bir yakınlık sözcüğü seçenek değildir; birebir eşleşmezse yeniden sorulur. İstenirse yakınlık eşleşmesi kayıtlı `yakinlik` alanından türetilir, liste yazılmaz.

**Güvenlik analizi — ayrıştırıcı düştüğünde açık seçili üye + önceki tur aynı kişi:**
- **Bugün:** Ayrıştırıcı None ise her tur soruluyor (kurucu kararı 1). Kurucunun oturumunda üç sinyal (seçili üye Ece, önceki hedef Ece, `continuity`) tutarlıyken bile soru geldi.
- **Risk:** Ayrıştırıcı düşünce kişi göndermesi yalnız deterministik yedek yolla aranıyor (`_deterministik`, `target_resolution.py:698+`). Bu yol 66'da yönelme hâlini kaçırıyordu (G2); 67'de karar 1b ile büyütülmedi. Mesaj başka birini anıyorsa ("kayınvalidem de yiyebilir mi?") ve yedek yol bunu görmüyorsa, Ece+sen için cevap verilir: **yanlış kişi**.
- **Seçenekler:**
  - **(A) Bugünkü davranış:** her zaman sor. Güvenli. Bedel: her kesintide bir tur kaybı.
  - **(B)** Seçili üye == önceki hedef **ve** deterministik yol hiçbir kişi göndermesi bulmadıysa: seçili üye + sen, en sıkı karar (68'de G1 için doğrulanan davranış), görünür not ile ("Ayrıştırma yapılamadı; Ece ve senin için en temkinli karar"). Kalan risk: yedek yolun kaçırdığı gönderme (66 G2 sınıfı); başka kişinin kısıtı atlanır.
  - **(C)** B + mesajda, hesabın üye adı/yakınlığı olmayan ama kişi gibi duran sözcük varsa soru. Bu bir sezgi (büyük harf, ek kalıbı) ve kelime/kalıp listesi gerektirir; ek kurala aykırı. **Önermiyorum.**
- **Önerim:** Önce K1'i düzelt. Kurucunun gördüğü asıl kötü deneyim sorunun kendisi değil, cevabın asıl soruyu kaybetmesi. Karar 1 (A) korunur. (B) ayrı bir karar: kalan riski kabul ediyorsan uygulanır. **Karar senin.**

**Kapı ve büyüklük:**
- **Kapı:** `chat.py` ve `target_resolution.py` mevcut modüller (kapı yok). Ancak ikisi 800 satır tavanı üstünde (net satır artmaz kuralı). Durum için yeni modül gerekirse `src/` altında yeni dosya demek: `mentor-architect` + kapı. Şema değişmez (`interaction_logs.metadata` JSON).
- **Büyüklük:** orta.

**Test planı (kırmızı önce):**
1. Üyeli hesap; ayrıştırıcı sahte None → tur 1 "tavuk soteyi nasıl yaparım" → soru → tur 2 "Ece Demir" → cevap tavuk sote içeriyor, kart "demir" içermiyor, hedef Ece.
2. Aynısı ayrıştırıcı çalışırken.
3. Seçeneklerde olmayan cevap → yeniden soru, asıl soru korunmaz (durum düşer).
4. Başka konuşmanın bekleyen sorusu bu konuşmayı etkilemez (`conversation_id`).
5. v2 (`chat_v2.py`) için aynı üç test.

---

## K2 — "demir": kişi adı besin sanılıyor (madde 1'in ikinci kökü)

**Nedenler:**
- **(a) Yüzey:** "ece demir" → kart "demir: Emin değilim — içeriği kural tabanında bilinmiyor".
- **Neden 1:** `besin_adlarini_cikar` "demir"i besin buldu (`chat_guvenlik.py:115`, `besin_karari.py:159`).
- **Neden 2:** Besin sözlüğü, ilaç-etkileşim terimlerini de besin adı olarak alıyor. `besin_karari.py:118-121` → `medications_unified.json:121` "demir" (demir takviyesi etkileşimi).
- **Neden 3 / (b) tasarım kökü:** **Sözlük tüm veri kaynaklarından kurulurken metnin hangi parçasının kişi göndermesi olduğu hiç bilinmiyor.**
  - Hedef çözümü kişiyi bulur (`target_resolution` ad eşleşmesi), ama bulduğu metin aralığı (span) besin çıkarımına iletilmiyor.
  - Hedef ve besin çıkarımı aynı mesajı birbirinden habersiz okuyor.
  - Ek bulgu: ilaç-etkileşim terimleri ("demir", "kalsiyum") besin değil; besin sözlüğüne bilinçli mi girdiği belgelenmemiş.

**(c) Aynı kökten etkilenen başka yüzeyler:**
- **Çıkış denetimi:** `chat_guvenlik.py:363-365` cevap metnindeki adlardan kart üretiyor. Cevap "Ayşe Demir için…" diye başlarsa "demir" kartı çıkabilir. **Doğrulanmadı.** Kart `uyari_karti_mi` süzgecinden geçiyor; "Emin değilim"in bu süzgeçte sayılıp sayılmadığını test etmedim.
- **v2:** `curebot_v2/denetim.py:28` ve `curebot_v2/modlar.py:22` aynı `besin_adlarini_cikar`.
- **Menü:** menü metninde kişi adı olmaz (etkilenmez). **Market:** öğe adı kullanıcı listesinden gelir (etkilenmez).

**Çözüm yönü:** Hedef çözümünün eşleştirdiği kişi aralıklarını (üye adı/soyadı token'ları) besin çıkarımından **çıkar**.

**Hangi veriden türetiliyor:** Hesabın kayıtlı üye adları (`aile_uyeleri[].ad`, `ana_kullanici.ad`) ve hedef çözümünün bulduğu konumlar. Kelime listesi yok.

**Güvenlik notu (karar gerektirir):**
- Üye adı aynı zamanda gerçek bir besin olabilir ("Kiraz", "Ayva", "Bal" adları).
- Bu durumda maskeleme gerçek besin sorusunu kaybettirir ("Kiraz kiraz yiyebilir mi?").
- **Fail-closed seçenek:** aralık hem kişi hem besin ise kart KALIR, yalnız ad tam olarak kişi göndermesiyse ve mesajda başka besin yoksa düşer.
- Kurucunun hangisini istediği belirlenmeli.

**Kapı ve büyüklük:**
- **Kapı:** değişiklik `chat_guvenlik.py` (kapısız) ya da `besin_karari.py` (`src/quality/`, kapılı) içinde. İlaç terimlerinin sözlükten çıkarılması `src/quality/` + klinik inceleme ister.
- **Büyüklük:** küçük-orta.

**Test planı:**
1. Soyadı katalog terimi olan üye ("Demir") + "Ece Demir" mesajı → "demir" kartı yok.
2. Üye adı = besin ("Kiraz") + "Kiraz kiraz yiyebilir mi" → kiraz kartı VAR.
3. Çıkış: cevap metni "Ayşe Demir için…" → "demir" kaynaklı engel/kart yok.

---

## K3 — Tanınmayan ilaç: girişte çözüm yok, sinyal ikiye bölünmüş (madde 2 + aile cevabının gizlenmesi)

**Nedenler:**
- **(a) Yüzey:**
  - Aile önerisinde ~12 kalem "Emin değilim — Kayıtlı ilaçlardan en az biri kural tabanında tanınmıyor".
  - Cevap "Hazırlanan cevabı… güvenle eşleştiremediğim için göstermiyorum" (`messages.py:473`).
- **Neden 1:** Ayşe'nin "Tansiyon ilacı" değeri katalogda yok → `medication:unknown` → her besin "Emin değilim" (`besin_karari.py:349`, `:368-381`).
- **Neden 2:** `medication:unknown` kimliği çıkışta **engelleyici** (`besin_karari.py:437-447`). Ailece kapsamda Ayşe dahil olduğu için modelin önerdiği her besin taslağı engelliyor; kullanıcı yalnız kartları görüyor. Fail-closed, doğru seviye; ama kullanıcı **nedenini ve neyi düzelteceğini** bilmiyor:
  - gerekçe ilacın adını vermiyor (`:380`);
  - profil ekranı ilacı uyarısız gösteriyor (`profile-family-manager.js:657`, `:678`).
- **Neden 3 / (b) tasarım kökü:** **Profil serbest metin olarak kabul ediliyor; çözümleme girişte değil, her kullanım anında ve iki farklı mekanizmayla yapılıyor.**
  - Alerji/hastalık → `unresolved_profile_items` (`food_constraints.py:210-279`). Tek kaynak, plan 422 verir, kart "profilini düzelt" der.
  - İlaç → `food_constraints.py:168` ham geçer, `unresolved_profile_items`'a hiç girmez. Tanınmama her çağrıda `check_medication_food_safety` içinde yeniden hesaplanır (`besin_karari.py:346-349`).
  - Profil kaydetme ucu hiçbir alanı doğrulamıyor. Girişte yalnız ön yüzdeki sabit bir öneri çipi listesi var (`frontend/app.js:28` `ILAC_SECENEKLERI_FALLBACK`; katalogdan türetilmemiş bir **hardcode kopya**).

**(c) Aynı kökten etkilenen başka yüzeyler:**
- **Sohbet:** `chat_guvenlik.py:100-105` `kacin_duzeyi_profil`, tanınmayan ilacı "Kaçın düzeyi profil" sayıyor. Bu, bileşik besinlerde ayrıca "kapsam bilinmiyor" sorusunu tetikliyor (`besin_karari.py:397`).
- **Plan / tarif / atıştırmalık:**
  - Tanınmayan ilaç planı **engellemiyor**: `weekly_plan` yalnız `unresolved_profile_items`'a bakıyor (`routers/tools.py:615`), çıktı `review_required` + uyarı ile geçiyor.
  - Aynı profilde çözümsüz hastalık 422 veriyor. **Yüzeyler arası tutarsızlık:** ilaç gevşek, hastalık sıkı.
- **Menü:** `menu_agent.py` `MENU_GEREKCE_ILAC_BELIRSIZ` (ilaç adı yok). **Market:** `grocery/health.py:33` aynı `besin_karari`.
- **Profil:** ilaç listesi uyarısız (`profile-family-manager.js:664-682`).

**Çözüm yönü (seviye DEĞİŞMEZ, Emin değilim kalır):**
1. **Tek çözüm noktası:** tanınmayan ilaç da `resolve_food_constraints` çıktısında ayrı bir alanda dursun (`unresolved_medication_items`). Tüm yüzeyler aynı alanı okur.
   - Plan davranışının hastalıkla eşitlenip eşitlenmeyeceği (422 mi, uyarılı plan mı) bir **sıkılaşma kararı**; kurucuya.
2. **Girişte öneri:** profil kaydında her ilaç değeri katalogla çözülür. Yanıta `taninmayan_ilaclar` listesi eklenir (kaydı reddetmez). Form "Bu ilacı tanımadık, katalogdan seç" der ve katalog önerilerini gösterir.
3. **Profilde kalıcı uyarı:** ilaç çipi "tanınmadı" işaretiyle (veri `/api/profile/me` yanıtındaki çözüm durumundan).
4. **Kart gerekçesi:** "Kayıtlı ilaçlardan **'Tansiyon ilacı'** tanınmıyor; profilini düzelt". Bu kullanıcının kendi verisi, UI'da gösterilebilir.
   - **Zero-PHI:** gerekçe metni loga/telemetriye gitmiyor mu doğrulanmalı. Görev 67 D2'de aynı soru (`gerekce` maskesiz LLM istemine gidiyor mu) açık. Ad gerekçeye eklenmeden önce bu yol kapatılmalı.

**Hangi veriden türetiliyor:**
- Tanınma: `load_medications_unified()["medications"]` (kanonik ad + eş adlar) ve mevcut `canonical_medication_name` (`chat_guvenlik.py:103`). Yeni eşleme yok; "tansiyon ilacı" gibi ifadeler için özel liste YOK, katalogda yoksa tanınmaz.
- Öneri listesi: aynı katalog. Ön yüzdeki `ILAC_SECENEKLERI_FALLBACK` kopyası katalogdan beslenmeli.
- Gerekçedeki ad: profilin kendi `ilaclar` değeri.

**Kapı ve büyüklük:**
- **Kapı:** `food_constraints.py` + `besin_karari.py` → `src/quality/` kapılı; `clinical-safety-review` + bağımsız inceleme (Orkestrasyon 2). Profil uç yanıtı: `routers/profile.py` (kapısız). Ön yüz: dondurulmuş, "profil formuna alan" istisnası (Görev 2) kapsamında mı, kurucu kararı.
- **Büyüklük:** orta.

**Test planı:**
1. Profilde "Tansiyon ilacı" → `fc.unresolved_medication_items == ("Tansiyon ilacı",)`; kart seviyesi "Emin değilim" (değişmez); gerekçe ilacın adını içeriyor; kural kimliği aynı.
2. Plan, menü, market, sohbet aynı alanı okuyor (yüzey tutarlılık testi; 67'deki market testine paralel).
3. Profil kaydı yanıtı `taninmayan_ilaclar` döndürüyor, kaydı reddetmiyor.
4. Telemetri/log: ilaç adı yok (`test_privacy_redaction` kalıbı).
5. Gevşeme kilidi: `test_eslestirici_gevseme_yok` yeşil.

---

## K4 — Laktoz intoleransına "alerji" metni (madde 3)

**Doğrulama:**
- Ece'nin laktoz değeri `alerjiler` alanında (ayrıca `tibbi_gecmis` ve `notlar`'da).
- Çalışan kural `sensitivity-lactose-dairy:v1` (`ece_alan.txt`). `intolerance` bayrağı False.

**Nedenler:**
- **(a) Yüzey:** "krema: Kaçın — Kayıtlı alerjiyle eşleşen malzeme: krema".
- **Neden 1:** Kuralın kendi mesajı ("Laktoz hassasiyetiyle çakışan bir süt ürünü bulundu: {profile}", `food_constraints.json:426`) gizlendi; yerine genel "alerji" kalıbı yazıldı (`besin_karari.py:328`).
- **Neden 2:** `_kural_mesajlari` (`besin_karari.py:302-305`), `profile_field == "alerjiler"` olan ve `kullanici_mesaji` taşımayan her kuralın mesajını boşaltıyor. Amaç alerji kurallarındaki iç etiketi ("Alerji riski (Kesin İhlal)") gizlemek; laktoz kuralı da `alerjiler` alanında tanımlı olduğu için aynı muameleyi görüyor.
- **Neden 3 / (b) tasarım kökü:** **Kısıtın türü (alerji/intolerans) veride ayrı bir alan olarak yok; değerin hangi alana yazıldığından tahmin ediliyor.**
  - Sonuç: aynı malzeme grubu (`lactose_dairy`) iki yerde, iki farklı seviyeyle tanımlı:
    - `alerjiler` alanında serbest metin → `sensitivity-lactose-dairy:v1`, **block (Kaçın)**;
    - `intoleranslar` seçim listesinde → `intolerance-<id>:v1`, varsayılan **Dikkat** (`food_constraints.py:234-262`, `registry.py:493`).
  - Kullanıcının hangi alana yazdığı hem metni hem **seviyeyi** belirliyor.
  - Seviye bu görevde değişmez (talimat). Bu bir **klinik tutarsızlık bulgusu**; Hüsna'ya sorulmalı (laktoz intoleransı alerji alanına yazılınca Kaçın mı, Dikkat mi?).
- **Kaçın seviyesinin kaynağı:** kural tabanı. `food_constraints.json:420-427` `"outcome": "block"` → `food_constraints.py:202` `level: BLOCK` → `besin_karari.py:344` `kesin` → `:366-367` KACIN.

**(c) Aynı kökten etkilenen başka yüzeyler:**
- `_gerekce` kart üreten tüm yüzeylerde ortak:
  - sohbet (`chat_guvenlik.py:115,174,181`), v2 araç (`curebot_v2/araclar/besin_karar.py:24`), menü (`menu_agent.py:62`), market (`grocery/health.py:33`);
  - üretim yolları `uretim_karari` üzerinden (`routers/tools.py`, `nodes.py`, `verified_recipes.py`, `sohbet_oneri.py`).
- Aynı gizleme, `alerjiler` alanında mesajı iç etiket taşımayan başka kurallar varsa onları da etkiler. Tam liste için `food_constraints.json`'da `profile_field: alerjiler` + mesajı "Alerji riski" ile başlamayan kurallar sayılmalı (Adım B'de test verisi olarak).
- Profil formu: `intoleranslar` seçim listesi var (`profile-family-manager.js:137-184`), ama kullanıcı alerji alanına yazınca bir yönlendirme görmüyor.

**Çözüm yönü:**
- **Kısa:** `_kural_mesajlari`, kuralın kendi mesajını **iç etiket deseni yoksa** kullansın. İç etiket deseni zaten tek yerde: `evidence.ic_etiketi_ayir` (Görev 64).
- **Kök:** kural verisine açık bir `kisit_turu` alanı (`alerji` | `intolerans` | `hastalik`); metin kalıbı bu alandan seçilsin. Alan yeni bir **veri alanı**, kelime listesi değil; ama klinik veri dosyası değişir (`src/rules/`, kapılı, klinik inceleme).

**Hangi veriden türetiliyor:**
- Kısa yol: kuralın kendi `message` alanı (veri) + mevcut iç etiket deseni.
- Kök yol: kuralın `kisit_turu` alanı (veri).
- Mevcut veriden tür **türetilemiyor**: `rule_id` öneki ("sensitivity-") bir adlandırma geleneği, sözlük değil; ona bakmak kelimeye bakarak tahmin sayılır, önermiyorum. Tek dolaylı türetme, kuralın `ingredient_group`'u (`lactose_dairy`) intolerans seçenek dosyasındaki bir seçeneğin grubuysa "intolerans" demek (`load_intolerance_options()[*].ingredient_groups`). Bu veri, ama bir grubun hem alerji hem intolerans olabildiği durumda (süt) yanlış sonuç verir. **Önermiyorum.**

**Kapı ve büyüklük:**
- **Kapı:** `besin_karari.py` ve `food_constraints.json` → kapılı (`src/quality/`, `src/rules/`). `clinical-safety-review` gerekir.
- **Büyüklük:** kısa yol küçük, kök yol orta.

**Test planı:**
1. Profil: alerjiler=["laktoz intoleransı"], besin "krema" → seviye Kaçın (değişmez), gerekçe "Laktoz hassasiyetiyle…" ve "alerji" kelimesini içermiyor.
2. Süt alerjisi → gerekçede iç etiket yok (Görev 64 kilidi).
3. Seviye kilidi: `test_eslestirici_gevseme_yok` ve güvenlik kapısı yeşil.

---

## K5 — Bireysel planda kalori yok, aile planında var (madde 4)

**Doğrulama** (`planlar.txt`, `saved_artifacts`):
- Bugünkü bireysel plan (`2026-11-15T13:14:42`): 28 hücre, **0** kalorili.
- Aile planı **`2026-08-20T18:15:10`** tarihli: 28 hücrenin **21**'inde kalori metni var. Bu değer hücre metnine gömülü LLM tahmini; hesaplanmış değil, `meal_details` yok.
- Ön yüz hücrede yalnız `dayData[mealType]` metnini çiziyor (`weekly-plan-manager.js:222-225`); kalori alanı yok.

**Nedenler:**
- **(a) Yüzey:** Aile planında kalori görünüyor, bireyselde görünmüyor.
- **Neden 1:** Bireysel plan güncel kodla üretildi. Kalori/makro ifadeleri bilinçli olarak siliniyor (`nodes.py:687-700`, `makro_ifadelerini_temizle`, `_enerji_degerlerini_ele`; commit `a5465e8`, 25 Eyl 2026). Görev 29 ürün değişmezi: kalori yalnız doğrulanmış tariften gelir. **Bireysel plan doğru davranıyor.**
- **Neden 2:** Aile planı o düzeltmeden **önce** kaydedilmiş. `GET /api/weekly-plan/saved` kaydı olduğu gibi döndürüyor (`routers/tools.py:745-767`); okuma yolunda temizlik ya da güvenlik denetimi yeniden uygulanmıyor.
- **Neden 3 / (b) tasarım kökü:** **Kayıtlı çıktıların, üretildikleri kural/politika sürümü yok.**
  - `ref_id` yalnız profil parmak izini taşıyor (`tools.py:727`). Profil değişirse `profile_changed` bayrağı var (`:766`), ama kural tabanı ya da çıktı politikası değişirse eski çıktı **sessizce geçerli** sayılıyor.
  - Bu yalnız kalori değil, **güvenlik** meselesi: 20 Ağustos planı, sonradan sıkılaşan kurallardan (örn. Görev 41 gut + sakatat `block`, Görev 67 G5 çözümsüz profil) geçmedi. Bu planda bugünkü kurallara göre Kaçın olan bir öğe olup olmadığı kontrol edilmedi; Adım B'de bir betikle ölçülebilir.

**(c) Aynı kökten etkilenen başka yüzeyler** (kayıtlı `weekly_plan`'ı okuyan her yer, `artifact_getir`):
- CureBot plan okuma: `curebot_v2/araclar/plan_oku.py:33`, `curebot_tools.py:168`
- Bütçe: `budget/baglam.py:59`
- Öğün detayı / değiştirme: `routers/profile.py:419`, `:536`
- Diyetisyen paneli: `routers/dietitians.py:498`
- Alışveriş listesi: `routers/grocery.py:102` (`shopping_list` türü)
- Bütçe raporu: `routers/tools.py:819`

**Kalori nereden hesaplanıyor/gösteriliyor (bugün):**
- Yalnız doğrulanmış tariften: öğün detayı penceresi (`weekly-plan-manager.js:417-426`, `t.kalori`) ve bütçe kartı (`budget-ui.js`, `guvenli_tarif_cozucu`).
- Tarif yalnız **tam ad eşleşmesiyle** bulunuyor (`verified_recipes.py:203-207`). Kurucunun bugünkü planında 28 hücrenin **0**'ı eşleşiyor (`eslesme.txt`). Bu yüzden bireysel planda kalori hiçbir yerde görünmüyor; bu madde 7 envanterine bağlanıyor.

**Çözüm yönü:**
- Kayıtlı çıktıya üretim anındaki **kural tabanı parmak izi + çıktı politikası sürümü** yazılsın.
- Okuma yolunda sürüm eskiyse:
  - plan **güncel çıktı denetiminden** (`_check_tool_output_safety` + enerji temizliği) yeniden geçirilsin; ya da
  - "Bu plan eski kurallarla üretildi, yeniden oluştur" bayrağıyla gösterilsin (`profile_changed` kalıbının eşi).
- Hangisi olacağı kurucu kararı. Yeniden denetim LLM'siz ve deterministik.

**Hangi veriden türetiliyor:**
- Kural sürümü: `src/rules/` veri dosyalarının içerik özeti (sha256). Dosyalar zaten `registry.py` ile yükleniyor.
- Politika sürümü: kodda tek bir sabit. Sözcük listesi yok.

**Kapı ve büyüklük:**
- **Kapı:** `routers/tools.py` mevcut modül (kapısız, ama 800 tavanı üstünde; net satır artmaz). Ortak bir okuma yardımcısı yeni dosya isterse kapı + `mentor-architect`. Şema değişmez (`data_json` içinde alan).
- **Büyüklük:** orta.

**Test planı:**
1. Kalori içeren eski biçimli bir `weekly_plan` kaydı → `/api/weekly-plan/saved` kalori metni döndürmüyor ya da `stale=true` döndürüyor.
2. Eski kayıtta bugün Kaçın olan bir öğe (ör. gut + sakatat) → okuma yolunda engel/uyarı.
3. Aynı durum CureBot `plan_oku` ve bütçe yolunda.

---

## K6 — Yavaşlık (madde 5)

**Ölçüm 1 — kurucu oturumu (`llm_usage`, `bugun.txt`):**

| İş | LLM çağrısı | Gecikme | Çıktı token | Yeniden deneme |
|---|---|---|---|---|
| Haftalık plan (bireysel) | 1 | 18,0 s | 2182 | 0 |
| Haftalık plan (ikinci istek, 13:13–13:14) | 1 | **87,9 s** | 2319 | 0 |
| Tarif (×6) | 1'er | 1,9–17,4 s | 258–384 | 0 |
| Sohbet turu "tavuk sote" | 8 | toplam 29,8 s (en uzun 12,3 s, **7 token**) | — | 30 s sınırı → `error_fallback` |
| Ayrıştırıcı | — | 2 düşme (9,7 s, 9,8 s zaman aşımı) | — | 6 çağrıda 2 düşme |
| İlk sohbet | — | — | — | yedek modele düştü (`gemini-3.5-flash`, `retry=1`) |

**Ölçüm 2 — tek gerçek koşu, geçici DB, 4 Gemini isteği (`olcum5*.txt`, sunucu logu zaman damgaları):**

| İstek | Duvar saati | LLM | Döküm |
|---|---|---|---|
| Plan (soğuk, sunucunun ilk isteği) | **34,49 s** | 13,77 s | ≈ 12 s → SentenceTransformer yükleme başlangıcı; ≈ 5,2 s model yükleme; ≈ 3,9 s istem/istemci hazırlığı (LLM gecikmesine dahil); ≈ 9,9 s ağ; ≈ 2,7 s çıkış denetimi |
| Plan (ılık, aynı sunucu) | **11,34 s** | 10,58 s | %93 LLM; onarım döngüsü 0 |
| Tarif ×2 | 6,01 / 2,26 s | 5,66 / 1,95 s | tek çağrı; doğrulanmış tarif eşleşmesi yok → LLM |

Haftalık plan ilk denemede güvenlikten geçti; onarım döngüsü (≤2) iki ölçümde de çalışmadı. CPU tarafı ılık istekte ≈ 0,8 s.

**Nedenler:**
- **(a) Yüzey:** Plan ve tarif yavaş.
- **Neden 1:**
  - Plan tek çağrıda ~2000 çıktı token'ı üretiyor; gecikme sağlayıcıya bağlı ve çok değişken (10,6 → 87,9 s).
  - Tarifte de değişkenlik büyük: kurucu oturumunda 13–17 s, ölçümde 2–6 s, çıktı benzer (~300 token).
- **Neden 2:** İlk istekte vektör hafızası + gömme modeli (`hafizadakini_getir` → SentenceTransformer) tembel yükleniyor (≈ 17 s). `api.py:46-65` `lifespan`'da ısıtma yok.
- **Neden 3 / (b) tasarım kökü:** **Kullanıcı isteği, tek ve yedeksiz bir LLM sağlayıcısına (ücretsiz katman) senkron bağlı; tüm iş tek çağrıda bitiyor ve kullanıcı sonucun tamamını bekliyor.**
  - Sohbet aynı sağlayıcıya tur başına ~8 çağrı yapıyor (ayrıştırma, niyet, üretim, denetim, taslak ayrıştırma).
  - 30 s tur sınırı, sağlayıcının tek bir yavaş çağrısıyla aşılıyor.

**(c) Aynı kökten etkilenen başka yüzeyler:**
- **Madde 1'in tetikleyicisi:** iki ayrıştırıcı zaman aşımı (`SOHBET_AYRISTIRMA_SURE_SN=10`) "Kimin için?" sorusunu doğurdu; ilk "tavuk sote" düşmesi de 30 s sınırı.
- **Menü analizi:** 3 çağrı, 7–23 s. **Dolap:** 2 çağrı, 9 s. **Alışveriş listesi:** 2 çağrı, 5–23 s.

**Çözüm yönü (öneri, karar senin):**
1. Gömme modelini ve vektör istemcisini `lifespan`'da ısıt (soğuk ≈ 17 s gider).
2. Planı akışla (SSE) ya da gün gün paralel ve kısa çağrılarla üret. Bu, kullanıcının algıladığı bekleme süresini düşürür, toplam token'ı değiştirmez. Her parçaya aynı güvenlik denetimi uygulanır (fail-closed sözleşmesi korunur).
3. Ücretli katman / gecikme SLA'sı: değişkenliğin asıl kaynağı (88 s). 68 maliyet ölçümüne göre tur başına ≈ $0,001.
4. Sohbet tur başına çağrı sayısının dökümü: deterministik yolla atlanabilecek çağrılar (8 → ?) ayrı bir ölçüm görevi.

**Hangi veriden türetiliyor:** `llm_usage` (süre/token/çağrı) ve sunucu logu zaman damgaları. Kelime listesi yok.

**Kapı ve büyüklük:**
- **Kapı:** 1 → `api.py` (kapısız). 2 → `nodes.py`/`routers/tools.py` (kapısız ama 800 tavanı; akış biçimi bir mimari değişiklik → `mentor-architect`). 3 → altyapı kararı.
- **Büyüklük:** 1 küçük, 2 büyük, 3 karar.

**Test planı:**
1. Isıtma sonrası ilk plan isteğinde LLM dışı süre < 2 s (sahte LLM ile ölçülebilir).
2. Akışlı planda her parçanın güvenlik denetiminden geçtiği testi (fail-closed: bir gün engellenirse plan 422).

---

## K7 — Hesap silme 429 ve başkasının üyesini silmede 200 (madde 6)

### 6a — Hesap silmede 429 (KVKK)

**Yeniden üretim:**
- TestClient (`repro6.txt`) ve gerçek uvicorn (`repro6b.txt`), taze hesap, 66'daki sırayla (yanlış şifre → yanlış onay → doğru): **401, 422, 200**.
- Taze hesapta ilk doğru silme: **200**.
- **Ürün davranışı olarak yeniden üretilemedi.**

**66'nın kök nedeni bulundu: test aracı.**
- 66 `sonuc.jsonl`'de C'nin silme isteğinden önce **3 adet `jeton_yenile`** satırı var (13:51:53).
- `kesif66/kl.py:54-61` her 401'de jetonu yenileyip isteği tekrarlıyordu. Yanlış şifre de 401 döndüğü için aynı DELETE 3 kez gönderildi, `3/hour` hakkı (`privacy.py:163`) tükendi, sonraki istek 429 aldı. B hesabında da aynı.
- Sunucu logunda iki 429 da kullanıcı anahtarıyla (`user:…`) kaydedilmiş, IP ile değil.

**Ama aynı tasarım kökü gerçek arayüzde de bir yol açıyor (kodla gösterildi, YENİDEN ÜRETİLMEDİ):**
- **(a) Yüzey:** Hesap silme 429.
- **Neden 1:** 66'da sınır, art arda gelen 401 tekrarlarıyla doldu.
- **Neden 2:** `DELETE /api/account` yanlış şifrede **401** döndürüyor (`privacy.py:172-173`). 401 aynı zamanda "erişim jetonu geçersiz/süresi doldu" demek.
- **Neden 3 / (b) tasarım kökü:** **401 iki farklı anlam taşıyor ve hız sınırı başarısız denemeleri de sayıyor.**
  - Arayüzde gizlilik sayfası silmeyi otomatik jeton yenilemesi olmadan ham `fetch` ile yapıyor (`profile-privacy.js:101-107`).
  - Sayfa 15 dk'dan uzun açık kaldıysa (erişim jetonu ömrü), doğru şifreye rağmen 401 gelir ve ekranda "Şifre doğrulanamadı" yazar.
  - Kullanıcı üç kez denerse saatlik sınır dolar; dördüncü deneme 429 alır ve ekran yanıltıcı "Hesap silinemedi; hafıza kayıtların silinmiş olabilir" mesajını gösterir (`:108`). KVKK silme hakkı bir saat engellenir.

**(c) Aynı kökten etkilenen başka yüzeyler:**
- `PUT /api/account/contact` (`privacy.py:105-106`, `5/hour`) ve şifre değiştirme: aynı 401 anlam yüklemesi, aynı sayfada ham `fetch` (`profile-privacy.js:50`, `:77`).
- Genel istemci `safeFetchJson` (`api-client.js:65-74`): bu uçlara bağlanırsa 66 aracıyla aynı şekilde, yanlış şifrede yenileyip tekrar gönderir ve hak yakar.

**Çözüm yönü:**
- Yanlış şifre 401 değil, gövdesinde makine okunur kod taşıyan ayrı bir durum (ör. 403 + `code: sifre_hatali`) dönsün; 401 yalnız oturum anlamına gelsin.
- Silme isteği jeton yenilemesinden geçsin.
- 429 için ayrı ve doğru mesaj.
- Hız sınırı **yalnız başarısız şifre denemelerini** saysın; meşru silme asla sınırlanmasın (KVKK).

**Hangi veriden türetiliyor:** HTTP durum kodu ve yanıt `code` alanı. Kelime listesi yok.

**Kapı ve büyüklük:**
- **Kapı:** yok. `privacy.py` ve `auth` (`clinical-safety-review` auth/gizlilik kapsamı), `profile-privacy.js` (dondurulmuş `frontend/`: hata düzeltmesi serbest).
- **Büyüklük:** küçük-orta.

**Test planı (kırmızı önce):**
1. Erişim jetonu süresi dolmuş, yenileme jetonu geçerli → doğru şifreyle silme başarılı (bugün 401 beklenir: kırmızı).
2. Yanlış şifre ×3 → doğru şifreyle silme yine başarılı ya da yalnız şifre denemesi sınırlanıyor.
3. Yanlış şifre → 401 DEĞİL (oturum anlamı korunur).
4. E2E: gizlilik sayfasında 429 mesajı ayrı.

### 6b — Başkasının aile üyesini silmede 200

**Yeniden üretildi** (`repro6.txt`): D hesabı C'nin üyesini sildi → `200 {"success":true,"message":"Üye silindi"}`; var olmayan kimlik → yine 200; C'nin üyesi yerinde (veri zararı yok).

**Nedenler:**
- **(a) Yüzey:** Yanıltıcı başarı mesajı.
- **Neden 1:** `routers/profile.py:343-350` `uye_vardi` hesaplıyor ama dönüşü buna bağlamıyor. Üstelik üye yokken de profili yeniden yazıyor (`:345`, gereksiz yazma).
- **Neden 2:** Uç, "var mıydı?" sorusunu yalnız yan etkiler için (bütçe silme, rıza kaydı) kullanıyor.
- **Neden 3 / (b) tasarım kökü:** **Mutasyon uçlarında sonuç sözleşmesi yok:** "işlem bir şeyi değiştirdi mi?" yanıta yansımıyor. Aynı kaynağın PUT ucu kimlik bulunamayınca 404 dönüyor (66), DELETE dönmüyor.

**(c) Aynı kökten etkilenen başka yüzeyler:**
- `DELETE /api/dietitians/clients/{id}` (`routers/dietitians.py:524-530`) `diyetisyen_danisan_sil` sonucuna bakmadan `{"success": True}` dönüyor. **Doğrulanmadı:** DB işlevinin bulunamayan danışanda ne yaptığına bakmadım; aynı desen.
- `DELETE /api/macros/entry` ve `/habits` 410 (kaldırılmış, etkilenmez).

**Çözüm yönü:** Silme, etkilenen satır/üye sayısını döndürsün; 0 ise **404** (PUT ile aynı) ve profil yazılmasın.

**Hangi veriden türetiliyor:** Profilin kendi `aile_uyeleri` listesi (`uye_vardi`).

**Kapı ve büyüklük:** Yok (`routers/profile.py` mevcut modül). Küçük.

**Test planı:**
1. Başka hesabın üye kimliği → 404, profil `son_guncelleme` değişmiyor.
2. Olmayan kimlik → 404.
3. Kendi üyesi → 200 + bütçe/rıza yan etkileri (mevcut testler).
4. Diyetisyen danışan silmede aynı üç test.

---

## Madde 7 — Envanter (çözüm önerisi yok, yalnız mevcut durum)

| Konu | Bugünkü durum | Kanıt |
|---|---|---|
| Plan hücresinde kalori/makro | **Yok** (bilinçli; LLM tahmini siliniyor). Eski kayıtlarda LLM tahmini kalmış olabilir (K5) | `nodes.py:687-700`, `weekly-plan-manager.js:222-225`, `planlar.txt` |
| Öğün detayında kalori/protein/karbonhidrat/yağ | **Var**, yalnız doğrulanmış tarif tam ad eşleşirse | `weekly-plan-manager.js:417-426`, `verified_recipes.py:203-207` |
| Mikro besin (sodyum, potasyum, fosfor) | Bütçe kartında sodyum; tarif tablosunda `potasyum_mg`/`fosfor_mg` kolonları | `budget-ui.js:259`, `db/sema_ek.py:195-208` |
| Atıştırmalıkta kalori | Plan atıştırmalık hücresinde yok; bütçe tarafında atıştırmalık girişi kaldırıldı (Görev 29) | `weekly-plan-manager.js:236-238` |
| Hazır tarifler (`verified_recipes`) | 146 aktif (ana yemek 29, kahvaltı 27, ara öğün 24, **tatlı 56**, içecek 6, salata 3, çorba 1); besin detayı dolu: **25** | `envanter.txt` |
| Plan üretiminde hazır tarif kullanımı | **Kullanılmıyor**: plan istemi tarif havuzuna bakmıyor, LLM serbest ad üretiyor | `routers/tools.py:597-733`, `nodes.py:702+` |
| Hazır tarif kullanan yollar | Tarifi Al (tam ad), öğün detayı, bütçe çözücü, CureBot `tarif_ara`, besin arama | `routers/tools.py:1254`, `routers/profile.py:584`, `budget/baglam.py:24`, `curebot_v2/araclar/tarif_ara.py:12`, `food_search.py:26` |
| Plan ↔ hazır tarif eşleşme oranı | Kurucunun bugünkü planında **0/28**; son 3 planın üçünde 0 | `eslesme.txt` |
| Yemek fotoğrafından içerik tanıma | **Yok** (ürün değişmezi: fotoğraf yalnız "yedim" kanıtı, sayı çıkarılmaz) | `routers/media.py:65-82` |
| Görüntüden okuma (başka yüzeyler) | Dolap tarama (malzeme OCR) ve menü tarama (menü metni) var | `scanner.py:302-335`, `routers/tools.py:1122` |
| Besin değeri tabanı | `core_foods` 7793 satır (USDA eşli), `ingredient_nutrition_map.json` | `envanter.txt`, `besin_karari.py:125` |

---

## Kural sapmaları / dürüstlük

- Kod değişmedi; `git stash` yok. Betikler yalnız Write/Edit ile `.tmp/g72/` altına yazıldı.
- `healmenu.db` salt-okunur açıldı (`mode=ro`).
  - `cevaplar.txt` kurucunun sentetik oturumunun **cevap metinlerini**, `ece_alan.txt` hangi alanda laktoz olduğunu (değer basılmadan) içeriyor. İkisi de `.tmp/` altında (gitignore).
  - Loga ya da telemetriye yazılmadı.
- Gemini: tek ölçüm koşusunda **4 istek** (bütçe 15).
- İlk `bugun.py` sürümü her isteğin özelliğini yalnız ilk satırdan yazdı; bu yanlış bir "telemetri yanlış etiketliyor" izlenimi verdi. Satır bazlı düzeltildi, telemetri doğru. Raporda bu yanılgıya dayanan bir iddia yok.
- **Doğrulanmayan iddialar:**
  - K2 çıkış denetimi etkisi;
  - 6a'daki gerçek arayüz yolu (süresi dolmuş jeton);
  - 6b diyetisyen ucu;
  - K5'te eski planda bugün Kaçın olan öğe bulunup bulunmadığı.
  
  Hepsi Adım B'de kırmızı testle doğrulanacak.

**ADIM A bitti. DUR.** Kurucu kararları:
1. K1-(B) (ayrıştırıcı düşükken tutarlı seçimde soru sorulmaması) uygulansın mı?
2. K2'de üye adı = besin olduğunda davranış.
3. K3'te tanınmayan ilaçta plan 422 mi, uyarılı plan mı?
4. K4'te `kisit_turu` veri alanı + Hüsna'ya laktoz seviyesi sorusu.
5. K5'te eski kayıt: yeniden denetim mi, "yeniden oluştur" bayrağı mı?
6. K6'da akışlı plan ve ücretli katman.
7. Ön yüz istisnaları: K1 düğmeleri, K3 profil uyarısı.
