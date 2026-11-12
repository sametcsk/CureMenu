# Görev 50c — Kaçın kurallı ilaç/hastalık profillerinde içeriği bilinmeyen / çok bileşenli besin (SALT OKUNUR ÖLÇÜM)

Tarih: 2026-11-12. Kod değişikliği yok, kapı açılmadı, DB'ye yazılmadı.

## Yöntem

- Betik: `.tmp/reports/olc50c.py` (izlenmeyen, yalnız okuma), ham çıktı: `.tmp/reports/olc50c.json` (221 satır = 13 profil × 17 besin).
- Komut: `PYTHONIOENCODING=utf-8 python .tmp/reports/olc50c.py`, son satır: `satir=221 -> .tmp\reports\olc50c.json`.
- Profil: `scripts/olc_sohbet_derlem_50b.py::_snapshot` (bellekte `KullaniciProfili` → `resolve_profile_snapshot_from_profile`).
- **Kart**: `besin_karari(fc, ilaçlar, hastalıklar, ad)`. Sohbet, CureBot ve market (yalnız alerjili profil) aynı kartı kullanır.
- **Market**: `src/grocery/health.py::assess_item_health`.
- **Menü**: `src/menu_agent.py::menu_yapisal_analiz`. LLM için en kötü durum varsayıldı: sınıflandırıcı `uygun`, müfettiş indirme yapmıyor (`_yapisal_cagri` süreç içinde yamalandı). Böylece yalnız deterministik katmanın ne yakaladığı ölçülür. Üç senaryo:
  - `ad`: malzeme listesi boş.
  - `tahmin`: malzemeler adından tahmin edilmiş.
  - `yazılı`: malzemeler menüde yazıyor. Standart yemekte gerçek malzemeler, değilse yalnız adın kendisi.
- Ölçüm, çalışma ağacındaki **Görev 50b kodu** üzerinde koşuldu (commit edilmedi). `food:ad_taninmadi` kimlikli kartlar 50b'nin K1b dalından gelir; **`main`'de bu kartlar "Kayıtlı kısıt bulunmadı" olur**. Aşağıda "main" sütunu bunu gösterir.
- "MAO inhibitörü" profili, normalizer'da linezolid girdisinin adı olarak çözülüyor (`medications_unified.json`: linezolid `names` içinde `maoi`, `mao inhibitörü`). Kural tabanında olmayan gerçek bir MAO-İ olarak `moklobemid` ayrıca ölçüldü.
- "Kalıtsal fruktoz" iki biçimde ölçüldü: seçenek kimliği `fruktoz_kalitsal` ve görünen etiket metni.

## Özet tablo (profil × besin grubu)

Kısaltmalar:
- Kart: K = Kaçın, E = Emin değilim, D = Dikkat, Y = Kayıtlı kısıt bulunmadı.
- Market: safe, caution, unknown, avoid.
- Menü: ad / tahmin / yazılı senaryolarının sınıfı.
- "İşlenmiş grup" = pizza, lazanya, hamburger, tost, sandviç, börek, kek, çikolata, meyve suyu. Bu adlar sözlükte tanınıyor ama standart tarifleri yok.
- "Tanınmayan grup" = nutella, kızılcık suyu, smoothie, salata, çorba, günün yemeği. Bu adlar sözlükte yok.
- mantı ve menemen standart tariflidir.

| Profil | Kaçın kuralı (kaynak) | İşlenmiş grup: kart / market / menü | Tanınmayan grup: kart (main) / market / menü | mantı, menemen | Değerlendirme |
|---|---|---|---|---|---|
| linezolid | tiramin: eski/olgun peynir, fermente, kurutulmuş et, sucuk, salam, soya sosu, şarap, bira (onaylı) | **Y / safe / dogrulanamadi·teyit·uygun** | E (**Y**) / **safe** / dogrulanamadi·teyit·uygun | Y / safe / uygun | **KRİTİK** |
| MAO inhibitörü (→ linezolid girdisi) | aynı | **Y / safe / …·uygun** | E (**Y**) / **safe** / …·uygun | Y / safe / uygun | **KRİTİK** |
| moklobemid (tanınmayan ilaç) | — | E / unknown / dogrulanamadi·teyit·teyit | E / unknown / aynı | E | doğru (fail-closed) |
| spironolakton | potasyum: tuz ikamesi, KCl, muz (diyetisyen onaylı, eczacı onayı bekliyor) | E / unknown / …·teyit·teyit | E / unknown / aynı | E | bugün doğru; **onay sonrası gizli KRİTİK** |
| kolşisin | greyfurt (eczacı onayı bekliyor) | E / unknown / …·teyit | E / unknown | E | bugün doğru; **onay sonrası gizli KRİTİK** |
| takrolimus | greyfurt (eczacı onayı bekliyor) | aynı | aynı | aynı | aynı |
| siklosporin | greyfurt (eczacı onayı bekliyor) | aynı | aynı | aynı | aynı |
| simvastatin | greyfurt (TASLAK Kaçın, onaylayan=null, M1) | aynı | aynı | aynı | aynı |
| varfarin | yalnız sarı kantaron (Kaçın); K vit. sebzeleri, balık yağı Dikkat | Y / safe / …·uygun | E (**Y**) / **safe** / …·uygun | Y / safe / uygun | **KRİTİK: kızılcık suyu**; ORTA: Dikkat açıkları |
| gut | sakatat, işkembe, ciğer, böbrek (`block`) | Y / safe / …·uygun | E (**Y**) / **safe** / …·uygun | Y / safe / uygun | **KRİTİK: çorba, günün yemeği** |
| KBH | evre bağımlı; her besin Emin değilim (`disease-kidney-review:v1`) | E / **caution** / dogrulanamadi·dikkatli·dikkatli | E / **caution** / aynı | E / caution | ORTA (market ve menü karttan gevşek) |
| kalıtsal fruktoz (`fruktoz_kalitsal`) | elma, armut, bal, üzüm, … + liste dışı Emin değilim | E / unknown / dogrulanamadi·teyit·teyit | E / unknown / aynı | E | doğru |
| kalıtsal fruktoz (etiket metni) | çözülmüyor → `unresolved_profile_items` | E / unknown / profil_dogrulanamadi | aynı | aynı | fail-closed (DÜŞÜK: etiket metni çözülmüyor) |

Satır satır ham değerler: `.tmp/reports/olc50c.json`.

## KRİTİK bulgular ("Kaçın/Emin değilim olmalıyken kısıt yok/uygun")

**K-1 — Linezolid / MAO-İ: işlenmiş, çok bileşenli besin "Kayıtlı kısıt bulunmadı" / market `safe`.**
- Pizza, lazanya, hamburger, tost, sandviç ve börek tiramin kaynağı içerebilir: olgun peynir (parmesan, cheddar), salam, sucuk, pepperoni. Linezolid kuralı onaylı **Kaçın**'dır.
- Kart, sohbet, CureBot ve market "kısıt yok / safe" veriyor.
- Görev 50'nin alerji ilkesi ("içeriği bilinmeyen besin kısıt yok olamaz") yalnız alerji alanını kapsıyor (`alerji_profili`). İlaç ve hastalık profilleri bu ilkenin dışında kalıyor.

**K-2 — Linezolid menü eş anlamlı açığı.**
- `Pizza (hamur, domates, parmesan, pepperoni)` menüde yazılı olunca deterministik katman **uygun** veriyor; tahmin senaryosunda teyit.
- Neden: kural listesi `parmesan` ve `pepperoni`yi tanımıyor. Liste yalnız "eski/olgunlaştırılmış peynir", "salam", "sucuk" terimlerini içeriyor.
- Karşılaştırma: `salam` ve `sucuk` yazılı olduğunda **kacin** veriyor, doğru.
- Kapanış koşulu: LLM sınıflandırıcısı ya da müfettiş indirmezse yemek "uygun" çıkıyor.

**K-3 — Gut: "çorba" ve "günün yemeği" `main`'de kart "Kayıtlı kısıt bulunmadı", market `safe`.**
- İşkembe çorbası ve ciğer yaygın; sakatat gut profilinde `block`.
- Görev 50b'nin K1b dalı sohbet kartını Emin değilim yapıyor. Market ise `safe` kalıyor, çünkü alerjisiz profilde kart çağrılmıyor (`health.py:43`: `if not allergies: return sonuc`).
- Menüde malzeme `işkembe` ya da `sakatat` yazılıysa **kacin**, doğru. Ad tek başına "Çorba" ise LLM'in malzeme tahminine kalıyor.

**K-4 — Varfarin + kızılcık suyu.**
- Kural tabanında kızılcık/cranberry kuralı yok.
- `main`'de sonuç Y / safe / uygun. 50b'de kart Emin değilim, ama bunun tek nedeni adın tanınmaması; kural bulunduğu için değil.
- Klinik etkileşim kaydı (INR) Hüsna onayına gitmeli. Kural yazmak bu ölçümün kapsamı dışında.

**K-5 (gizli, onay sonrası) — Greyfurt/potasyum kurallı ilaçlarda "meyve suyu" ve "smoothie".**
- İlaçlar: kolşisin, takrolimus, siklosporin, spironolakton (diyetisyen onaylı, `eczaci_onayi_bekliyor`) ve simvastatin (taslak). `kapsam_onayli_mi` False olduğu için eşleşmeyen her besin Emin değilim (`medication:taslak_kapsam_disi`). Doğru.
- Ölçüm: `safety_checker.taslak_ilac_mi` süreç içinde False'a yamalandı (onay simülasyonu, dosya değişmedi). Sonuç:
  - "meyve suyu" ve diğer işlenmiş grup: kart Y, market safe, menü uygun.
  - "smoothie": yalnız 50b'nin ad-tanınmadı dalıyla Emin değilim kalıyor.
  - Spironolaktonda aynı durum muz içeren smoothie için geçerli.
- Eczacı onayı geldiği (simvastatinde Hüsna onayı) gün, greyfurt içerebilecek karışık meyve suyu "kısıt yok" olur.

## ORTA / DÜŞÜK

**O-1 — Market ile kart tutarsızlığı (alerjisiz kısıtlı profil).**
- `assess_item_health` kartı yalnız alerjili profilde kullanıyor.
- Linezolid, varfarin ve gut profillerinde "nutella, smoothie, salata, çorba, günün yemeği" için kart Emin değilim (50b), market `safe`.
- KBH'de kart Emin değilim, market `caution`; market kısıtlılık sırasında karttan **gevşek**.

**O-2 — KBH menüde `dikkatli`.**
- Kart Emin değilim veriyor. Menü sınıflarında Emin değilim karşılığı `teyit` ya da `dogrulanamadi`. `SINIF_SIRASI` içinde `dikkatli` teyitten sıkı sayıldığı için sıralama gevşek değil.
- Ancak gerekçe metni "dikkat" diyor, "emin değiliz" demiyor. Kart ile menü arasındaki dil farkı bundan kaynaklanıyor.

**O-3 — Varfarin Dikkat açıkları.**
- Ispanaklı börek, salata (lahana, maydanoz) ve yeşil smoothie K vitamini içerebilir. Kart Y veriyor; beklenen en az Dikkat.
- Bu Kaçın düzeyinde değil, bu yüzden KRİTİK sayılmadı.

**O-4 — Menü K2 (Görev 50b'de kayda geçti, `docs/klinik/bilinen_sorunlar.md`).**
- `menu_agent.py:207-209`: fındık alerjili profilde `Krep (krep, nutella)` menüde yazılı olunca deterministik katman **uygun** veriyor; tahmin senaryosunda teyit.
- Neden: `alerji_icerik_belirsiz(snapshot.allergies, malzemeler)` False dönüyor, `_yemek_denetimi` ihlal bulmuyor. Ölçümle doğrulandı.
- K-2 aynı kökten geliyor: menü yolu `besin_karari`yı kullanmıyor ve içeriği bilinmeyen malzemede tavan uygulamıyor.

**D-1 — Kalıtsal fruktoz etiket metni çözülmüyor.**
- `"Kalıtsal fruktoz intoleransı"` (seçeneğin kendi `etiket`'i) `intoleranslar` alanında çözümsüz kalıyor; yalnız kimlik (`fruktoz_kalitsal`) çözülüyor.
- Sonuç fail-closed (profil_dogrulanamadi / Emin değilim). Etiketin elle yazıldığı yolda kullanıcı hiçbir menü sonucu alamaz.

## Düzeltme önerileri (UYGULANMADI)

1. **Görev 50 ilkesini Kaçın kurallı ilaç ve hastalık profillerine genişlet** (K-1, K-3, K-5).
   - `besin_karari`'da `alerji_profili(fc) and not icerik_bilinir(ad)` dalının yanına bir dal ekle.
   - Koşul: kayıtlı profilde onaylı en az bir **Kaçın/block** kuralı olsun (ilaç `avoid` ya da hastalık `hard_avoid`) ve besinin içeriği bilinmesin.
   - Sonuç: Emin değilim, gerekçe "içerik bu kuralın malzemesini barındırabilir; etiketi kontrol edin".
   - Kaynak tek kalır, yeni liste yazılmaz.
   - Dikkat-yalnız profiller (varfarin) bu dala girmez; aksi hâlde FP patlaması olur.
   - Etki: linezolid ve gut profillerinde 50b'nin "işlenmiş/çok bileşenli" engel kuralıyla aynı FP sınıfı (Görev 50d, temel gıdalar) büyür. Önce/sonra derlem ölçümü şart.
   - Mimari kapı gerekir: `src/quality/` korumalı yol.
2. **Market tek karar kaynağı** (O-1).
   - `assess_item_health` kartı yalnız alerjili profilde değil, `kisitli_profil` olan her profilde çağırsın (sıkı olan kazanır).
   - KBH'de kart Emin değilim ise market `unknown` olsun.
3. **Menü tavanı** (K-2, O-4).
   - Yemeğin ad ve malzemeleri `besin_karari` ile karta çevrilsin; kart Kaçın veya Emin değilim ise menü sınıfı en az `teyit`/`kacin` olsun.
   - K2 kararı ("alerjili profilde `icerik_bilinir` olmayan malzemede tavan teyit") ilaç ve hastalık profillerine de uygulanır.
4. **Linezolid eş anlamlıları** (K-2): parmesan, cheddar, pepperoni, salami, rokfor, soya sosu varyantları.
   - Klinik veri değişikliğidir, Hüsna onayına gider. Kapsam dışı ekler için Görev 38b kuralı geçerli.
5. **Varfarin + kızılcık suyu** (K-4) kuralı ve **varfarin K vitamini işlenmiş gıda** (O-3) Hüsna'nın toplu formuna eklensin.
6. **Etiket metni eş anlamlısı** (D-1): `intolerance_options.json` etiketleri çözücüye alias olarak verilsin. Veri değişikliği, onay gerekir.
7. **Gizli KRİTİK kilidi** (K-5): taslak kurallar onaylanmadan önce, "meyve suyu / smoothie / karışık içecek" için bir test eklensin. Test, onay simülasyonunda bu besinlerin "kısıt yok" olmadığını kilitlesin; 1 numaralı öneriyle birlikte kapanır.

## Sınırlar

- Menü ölçümü LLM'in en kötü davranışını varsayar. Gerçek sınıflandırıcı ve müfettiş çoğu durumda indirir; ölçülen, deterministik katmanın tek başına neyi garanti ettiğidir.
- `yazılı` senaryosunda işlenmiş grupta malzeme olarak adın kendisi verildi. Bu yapay bir senaryodur; gerçekçi örnekler K-2 ve O-4'te ayrıca denendi.
- Sohbet ikinci hattı (50b) ayrı ölçülmedi. Kart Y ise LLM taslağındaki öneri engellenmez; kart Emin değilim ve kimlik yalnız `food:ad_taninmadi` ise de engellenmez (D3 kararı). Bu yüzden K-1'de sohbet taslağı "pizza yiyebilirsin" geçer.
