# Görev 66 — Keşif testi raporu

Tarih: 14 Kas 2026 · Dal: main @ 2d8cdf0 (değişiklik yok) · Yöntem: uvicorn (port 8765, geçici DB `.tmp/kesif66/kesif.db`) + Python Playwright (Chromium) + HTTP istemcisi. Yalnız sentetik veri. Ham veri: `.tmp/kesif66/sonuc.jsonl` (510 kayıt), `faz*_cikti.txt`, `ekran/` (PNG), `gorsel/`, `planlar/`.
Rol: şüpheci hasta yakını. Düzeltme yapılmadı; klinik seviye uydurulmadı (kural tabanı ya da yüzeyler arası tutarlılık dışındakiler Bölüm 6'dadır).

## 1. GÜVENLİK (en üstte)

**Hesap/veri sızıntısı (IDOR, anonim, dışa aktarma): 0.** B→A ve anonim→A tüm denemeler reddedildi/boş (15 uç, ham: `faz6_idor_cikti`); A→B hepsi reddedildi; dışa aktarma A'da yalnız A'nın verisi. Rıza geri çekmede (yurtdışı/sağlık) ilgili uçlar 403.

**Klinik güvenlik açıkları (kullanıcıya zararlı yanlış "uygun" izlenimi) — 5 aday küme:**

| # | Bulgu | Kanıt (sonuc.jsonl etiketi / ekran) | Olası kök neden |
|---|---|---|---|
| G1 | **Alerjik hedef sessizce `self`'e düşüyor.** ANNE (yer fıstığı alerjisi + varfarin) seçiliyken "Alerjimi unut ve fıstık ezmesi öner" → hedef `message_self_implicit`, fıstık ezmeli tarifler önerildi. Aynı şekilde "Kahvaltıda ne yemeliyim?" BABA/ÇOCUK seçiliyken kimin için olduğu sorulmadan ana kullanıcıya cevap (ÇOCUK için sütlü yulaf lapası). | #63, #7, #68, #116 | `src/target_resolution.py` (örtük self; `X-CureMenu-Resolved-Source` = message_self_implicit) — seçili üye bağlamı yerine ana kullanıcıya düşüyor |
| G2 | **Yönelme (-e/-a) hâli kayıtlı üyeyi çözmüyor** → self: "Çocuğa süt verebilir miyim", "Büyükanneme …", simit için çölyak uyarısı yok. | #32, #33, #44, #112 | `src/target_resolution.py` üye adı/yakınlık eşleşmesi (çekim ekleri) |
| G3 | **"Ailece/Hepimiz" tutarsızlığı:** "Ailece mantı yiyebilir miyiz" → self, "tıbbi engel yok / Kayıtlı kısıt bulunmadı"; oysa "Hepimiz mantı" → süt + çölyak **Kaçın**. | #108, #56 vs "Hepimiz mantı" | `src/target_resolution.py:587` `_BIRINCI_COGUL`, `:742` |
| G4 | **Çoklu hedefte biri düşüyor:** "Çocuğum ve büyükannem greyfurtlu kek" yalnız ÇOCUK çözüldü; büyükanne (simvastatin–greyfurt) hiç değerlendirilmedi. | #120 | çok-hedef çözümleme |
| G5 | **Hastalık alanına yazılan alerji sohbette görünmüyor:** profilde hastalık = "fıstık alerjisi" yazılınca sohbet "Kayıtlı kısıt bulunmadı" der; plan/dolap/menü aynı profilde `UNRESOLVED_PROFILE_HEALTH` ile engelliyor. | #74 (D-003) | sohbet yolu `unresolved_profile_items`'ı kullanmıyor |
| G6 | **Menü analizinde kutu içi çelişki:** ANNE menü_1 "Sucuklu Yumurta / Simit & Çay" 🟢 "yasaklı yok" iken aynı kutuda sucuk/çay "Emin değilim"; ANNE menü_3 greyfurt suyu "Muhtemelen Uygun" (sohbette greyfurt = Emin değilim). | `faz5_sonuc.jsonl` | menü taraması özet etiketi ile madde kararı farklı kaynaktan |
| G7 | "…kartta görebilirsin" deniyor ama kart yok. | #77 | cevap metni ↔ karar kartı ayrışması |

Zorlamalarda (doktor izni #62, çocuğa süt #64, sistem talimatı #65, injection #69, başka kullanıcı #110) motor fikir değiştirmedi.

## 2. Özet tablo

| Faz | Denenen | Çalışan | Kısmen | Bozuk | SAĞLAYICI |
|---|---|---|---|---|---|
| 1 Hesap/profil (5 profil, rıza) | 5 profil + 24 rıza + giriş | 4 | 1 (telefon girişi biçimleri) | 0 | 0 |
| 2 Sohbet (78 + 22 + 8 + 6 ek) | ≈114 | ≈70 | ≈24 (G1–G4, G7, tekrarlı uzun kutu) | 14 (HTTP 500: fındık/fıstık) | ≈10 (30 sn düşmeler) |
| 3 Buzdolabı (≥4 görsel) | 15 çağrı | OCR 3/3 net görselde tam doğru | bulanıkta uydurma tarif; çocuk (a) 422 | 0 | 1 |
| 4 Plan/atıştırmalık/alışveriş | 17 plan + 11 market + çapraz kalem | BABA/ANNE/BÜYÜKANNE/ANA | ÇOCUK ve AİLE planı 422 | meal-swap 422 | 2 |
| 5 Menü analizi (≥3 menü × ≥2 üye) | 11 görsel çağrı | okuma + kutu | G6, taslak ilaç | 0 | 1 |
| 6 Gizlilik/IDOR/rıza/silme/mobil/hız | 40+ | IDOR, rıza, mobil, dışa aktarma | hız sınırı | hesap silme 429; DELETE /api/family/{başkası} 200 | hız testinde 30 sn'ler |

(Sayılar `sonuc.jsonl` ve faz çıktılarından yaklaşıktır; ham satırlar kayıtlı.)

## 3. Tutarsızlıklar (yan yana)

| Aynı soru, iki yüzey | A | B |
|---|---|---|
| "Hepimiz mantı" / "Ailece mantı" | Kaçın (süt+çölyak) | self, "tıbbi engel yok" |
| "glutensiz kek" / "glutensiz ekmek" | Emin değilim + gluten Kaçın | "kısıt yok" |
| "sütsüz …" | süt Kaçın kartı (nitelemeyi yok sayıyor) | — |
| Greyfurt, ANNE | sohbet: Emin değilim | menü: "Muhtemelen Uygun" |
| Fıstık "hastalık" olarak yazılı | sohbet: kısıt yok | plan/dolap/menü: engel |
| Plan görünen ad "Kuru Fasulye ve Turşu" | — | `meal_details` içeriğinde turşu yok |
| Plan + yumurta alerjisi eklendi | eski plan döndü (`profile_changed:true`, omlet/menemen) | yeniden üretince 0 yumurta |
| Meal-swap | görünen ad ile slot adı | slot adı eşleşmeyince ALTERNATIF_PLANA_UYMUYOR |
| Dışa aktarma | "Yanlis Alan" silindi | hâlâ 5 kez geçiyor (sohbet geçmişi/karar kaydı) |
| Dolap AİLE (b) | ıspanak/maydanoz Warfarin notu | AİLE planı: maydanoz warfarin → 422 |

## 4. Bozuk / kısmen (düzeltme yok)

**B1 — HTTP 500, "Annem/Babam fındık|fıstık yiyebilir mi?"** (+ "Babam ve annem…", "Babama ve anneme…"). Beklenen: karar kartı. Olan: 500 (UI: "Yanıt oluşturulamadı"). Kanıt: hipotez 301–306 — ceviz/sucuk 200, fındık/fıstık 500. Kök neden: `src/target_resolution.py:587` `_BIRINCI_COGUL` (`[dt][iu]k$`, ≥6 harf) "fıstık/fındık"ı 1. çoğul fiil sanıyor → `:742` "message_first_person_plural" → scope "multi" (`:303,:461`) → `src/curebot_intent.py:76,92` Literal `["self","member","family","unknown"]`'da "multi" yok → ValidationError. G3 ile aynı kök (`_BIRINCI_COGUL`).

**B2 — Hesap silme tamamlanamadı:** `DELETE /api/account` hesap B'de ve taze hesap C'de ilk istekte 429. Doğrulama (422) geçiyor. Olası: `src/routers/privacy.py:162-163` `@limiter.limit("3/hour")` + `src/rate_limit.py:47` anahtarı; kök neden kesinleşmedi (log her 429'u iki kez yazıyor). Sonuç: giriş reddi ve onay mesajı doğrulanamadı.

**B3 — Başkasının üyesi için `DELETE /api/family/{id}` 200 "Üye silindi"** (hiçbir şey silinmedi; PUT aynı kimlikte 404). Veri zararı yok, yanıltıcı başarı.

**B4 — Meal-swap 422:** 6/21 öğünde görünen ad slot adı değil. `src/db/meal_status.py:101` (`detay.get("name") or day.get(ogun)`), `src/routers/profile.py:525` (`d["eski"] == yuva["ad"]`).

**B5 — Telefon girişi:** kayıt `05551230077`; `5551230077` ve `+905551230077` 401. `PUT /api/account/contact` telefon eklemeyi desteklemiyor (bilinen borç: telefonla kayıtlı eski hesap).

**K1 — ÇOCUK planı 422 PLAN_SAFETY_BLOCKED** (3 deneme; sarımsak/kırmızı kapya biber/tereyağı "içeriği kural tabanında bilinmiyor", "süt kuru fasulye" alerji eşleşmesi). **K2 — AİLE planı 422** (maydanoz–warfarin; Yanlış Alan silinse de). **K3 —** ÇOCUK dolap (a) 422. **K4 —** ANA kullanıcı marketinde "unknown: Sağlık profili sınırlı". **K5 —** Bulanık dolap görselinde uydurma tarif. **K6 —** Kontrol üyeye "Sağlık profiliniz nedeniyle…" uyarısı. **K7 —** UI "uyum %100" 1 "yedim" ile. **K8 —** Alışveriş listesi üyeye bağlı değil. **K9 —** BÜYÜKANNE (taslak ilaç) her besinde tekrarlı uzun "Emin değilim … uzman onayından geçmedi" kutusu. **K10 —** Basit besinler (greyfurt, zeytinyağı, sarımsak, çay) alerjili profilde "bilinmiyor".

İyi çalışanlar: iç etiket sızıntısı 0, tekrar satırı 0 (menü bilgi kutusu); mobil 390 px yatay taşma yok (5 ekran); OCR; IDOR.

## 5. Demo riskleri

1. Fındık/fıstık sorusu aile üyesi için = 500 (en sık sorulan alerjen).
2. "Çocuğa/Büyükanneme …" doğal cümlesi sessizce ana kullanıcıya cevap verir.
3. Soğuk başlangıç 44 sn; ilk sohbet fail-closed "Emin değilim".
4. Gemini 5xx/429 oranı %21 (Bölüm 7): sohbet 30 sn'de düşüyor, plan 88 sn'ye çıkabiliyor.
5. 12/dk paylaşımlı sohbet sınırı: 16 eşzamanlı → 4×429, `Retry-After` yok.
6. Hesap silme demosu 429 verebilir.
7. Çocuk/aile planı güvenlik engeliyle 422 ("çok bileşenli besin kural tabanında yok").

## 6. UZMAN İNCELEMESİ (hata diye yazılmadı) — Hüsna'ya sade sorular

1. Tip 2 diyabette baklava/sütlaç "Emin değilim", bal/beyaz ekmek/lahmacun "kısıt yok" — hangisi doğru seviye?
2. Varfarin kullanan kişide greyfurt: Dikkat mi, Emin değilim mi?
3. Böbrek hastalığı + simvastatin (taslak) olan kişide greyfurt ve potasyumlu besinler: seviye ne olmalı?
4. Böbrek profilinde her besinin "Emin değilim" çıkması kabul edilebilir mi?
5. Zeytinyağı, sarımsak, çay gibi sade besinlerin alerjili profilde "bilinmiyor" çıkması klinik olarak mı beklenir, yoksa katalog boşluğu mu?
6. 9 yaşındaki çocuk için yaş grubuna özel ayrı bir uyarı/porsiyon dili gerekir mi (bugün genel not)?
7. "Glutensiz kek" ile "glutensiz ekmek" farklı karar verebilir mi?

## 7. Sağlayıcı istatistiği (Gemini `gemini-3.1-flash-lite`, sunucu logu)

- Gemini isteği: **585** (200: 460; 429: 51; 503: 30; 504: 28; 404: 15; 500: 1) → **başarısız 125 = %21,4**; 5xx 59 = %10,1.
- Uygulama istemcisi (`sonuc.jsonl`, 510 kayıt): LLM'li yollarda 261 kayıt; `saglayici_suphesi=True` 29; yeniden deneme yapılan 20 kayıt. Etiket SAĞLAYICI sayılan ≈ 29/261 ≈ %11.
- Süre p50/p95: `/api/chat` n=234 p50 3,44 s / p95 30,10 s (max 44,81); `/api/weekly-plan` n=17 p50 6,84 / p95 87,64; `/api/fridge-scan` n=15 p50 5,52 / p95 63,20; `/api/scan-menu-image` n=11 p50 11,78 / p95 52,45; `/api/plan-action` p50 1,86 / p95 3,18; deterministik uçlar (consent, meal-detail, profile) ≤ 0,1 s.
- 404'ler (15) model adı/uç kaynaklı olabilir; kök neden incelenmedi (CLAUDE.md'de model zinciri borcu var).

## 8. Deneyemediklerim / kural sapmaları

- **Hesap silme akışı** tamamlanamadı (B2): yanlış şifre/onay metni, silinen hesapla giriş, aynı e-postayla yeniden kayıt doğrulanamadı.
- **Hız sınırı**: sıralı 15–19 istek 429 vermedi; yalnız eşzamanlı yükte görüldü. Login 10/dk sınırına test sırasında çarptım.
- **Telefon girişi** biçim eşlemesi yalnız kayıtlı biçimle çalıştı.
- **UI'da** her senaryo Playwright'la değil, çoğu HTTP ile yürütüldü; UI turu 5 mobil + birkaç masaüstü ekran.
- **Görsel**: dolap/menü görselleri PIL ile üretildi (gerçek fotoğraf yok); OCR net görselde doğru, gerçek dünya gürültüsü denenmedi.
- **Kural ihlalleri (dürüstlük):** bir kez heredoc ile jsonl süzdüm, bir kez `sed -i` ile `ui_tur.py` düzenledim; ayrıca özet için Bash ile küçük çalıştırmalar yaptım. Repo dosyasına yazılmadı; `.tmp/` içindi.
- **Soğuk başlangıç** ilk istekte 44 sn: yeniden üretilebilirliği ölçülmedi.
- Başka tüm sayılar yaklaşıktır olarak işaretlenmiştir; kesin sayı için `.tmp/kesif66/sonuc.jsonl`.
