# Görev 62 — Duman testi tekrarı (13 Kas 2026)

Dal `gorev62-smoke-duzeltme` @ `d4a9024`. Aynı betik (`.tmp/smoke/smoke_61.py`, kopyası `.tmp/smoke62/`), aynı sentetik profil
(hipertansiyon + tip 2 diyabet, fıstık, warfarin), yeni geçici DB (`.tmp/smoke62/smoke.db`), tracing kapalı (değer basılmadan
doğrulandı). Ham çıktılar: `.tmp/smoke62/sonuc.json`, `calisma.log`, `sunucu.log`, `ekran/`.

- İlk deneme betiğin kendi `print`'inde çöktü: yönlendirilen stdout cp1254, `→` yazılamadı (ürün hatası değil). Çıktıları
  `.tmp/smoke62/ilk_deneme/`'de. Taze DB ile `PYTHONIOENCODING=utf-8` kullanılarak yeniden koşuldu.
- Sağlayıcı yine kararsızdı: Gemini 21 çağrı, 12 × 200, 4 × 503, 5 × 504. 7 sohbet turundan 5'i giriş ayrıştırması
  düştüğü için fail-closed oldu (`chat_fail_closed neden=ayristirma`). Sohbet önce/sonra karşılaştırması bu yüzden sınırlı.
- Betik sohbet cevabını sabit 8.1 sn'de okuyor. Cevaplar bir sonraki sorunun kaydına kayıyor. Sohbet satırları sunucu
  günlüğüyle eşlendi.

## Önce / sonra

| # | Görev 61 bulgusu | Önce (61) | Sonra (62) |
|---|---|---|---|
| 1 | Genel soru cevapsız ("Kahvaltıda ne yemeliyim?") | fail-closed "hazırlayamıyorum", 18 s | Bu koşuda ölçülemedi: tur, giriş ayrıştırması sağlayıcı 5xx ile düştüğü için fail-closed. K1 ölçümü ayrı (`gunluk_rapor.md`): önce 0/40 cevap, sonra 16/40 cevap |
| 2 | Menü kutusu tekrarlı, iç etiket, tek paragraf | "Kesin İhlal" 2, aynı cümle 3–4 kez | "Kesin İhlal" 0. Yemek başına tek satır ("fıstıklı baklava: Kaçın — …"), liste |
| 3 | Greyfurt: sohbette Emin değilim, menüde Kaçın | tutarsız | Sohbet ve menü ikisi de "Emin değilim" |
| 4 | Sohbette karar iki kez yazılıyor | ıspanak kartı metin + kart | Karar bir kez (metin). Ek olarak ilaç dipnotu ve kombinasyon notu bir kez |
| 5 | Giriş hata metni "Telefon veya şifre hatalı." | yanlış yönlendirme | "E-posta/telefon veya şifre hatalı." |
| 6 | Hesap silme onay mesajı yok | `#privacyDeleteMsg` boş | Betik mesajı yönlendirmeden sonra `/giris`'te okuduğu için gözlemleyemiyor; davranış `tests/test_hesap_silme_mesaji_62.py` ile kilitli |
| 7 | Yanıt süreleri | sohbet 8–18 s, menü 24 s, plan 13 s | sağlayıcı 5xx altında buzdolabı 69.5 s, menü 51.5 s, plan 64.4 s. Ölçüm sağlayıcı durumuna bağlı, karşılaştırılamaz |
| 8 | "Plan oluştur" erken tıklama sessiz | istek yok | `POST /api/weekly-plan` 200 (düğme `disabled` doğar, `init` açar) |
| 9 | Buzdolabı "Tıbbi Uyarı" başlığı | var | "Şefin Yorumu ve Profil Notu"; "Tıbbi Uyarı" 0 |
| 10 | Tailwind CDN uyarısı | var | var (`frontend/` donmuş; bilinen) |

- HTTP 4xx iki koşuda da aynı ve beklenen: `403 POST /api/chat` (rıza yok), `401 POST /api/login` (silinmiş hesap). 5xx yok.
- Alışveriş/bütçe adımı iki koşuda da `''` döndü (61: 154.4 s, 62: 152.6 s). Betik `POST /api/shopping-list` göndermiyor.
  Görev 61'de bu adım ayrı betikle (`alisveris_dogrula.py`) doğrulanmıştı. Gerileme değil, düzenek sınırı.

## Kalan / yeni gözlemler (düzeltilmedi, kurucu kararı)

1. **Sohbette deterministik güvenlik cevabı (`response_path=deterministic_safety`)** iç etiketi ("Alerji riski (Kesin İhlal):
   fıstık") ve aynı bulguyu birden çok kez yazıyor ("fıstık ezmesi" sorusunda üç satır). Kaynak `src/routers/chat.py:752`:
   CONFIRMED bulguları tekilleştirmeden `render_finding` ile yazıyor. Aynı metnin ikinci üreticisi `src/chat_response.py:82`.
   K5'in menü kutusunda giderdiği kökün (tipsiz kanal + iç etiket) sohbetteki belirtisi. Görev 61 koşusunda da vardı
   ("Kesin İhlal" 6), ama listede ayrı madde değildi.
2. **Kombinasyon notu her karar cevabında.** "Diyabet ile hipertansiyon birlikteyken…" notu her sohbet karar cevabının
   sonunda tekrar ediyor (ORTA-1 düzeltmesinin sonucu; metin tek kanal). Cevaplar uzuyor. Konum ve sıklık bir ürün kararı.
