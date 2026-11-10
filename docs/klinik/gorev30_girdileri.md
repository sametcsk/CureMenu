# Görev 30 girdileri — Hüsna toplu formu (Görev 44, 8 Kasım 2026)

Bu dosya **kodlanmaz**; Görev 30 tasarımına girdidir. Kaynaklar: `data/klinik_onay/husna_toplu_2026-11-08.xlsx` (sha256 `7587e1f87a77d567fa90ce7c2f6ddea9a09bf1bee7c57e15fa44ce97419c3c13`), sayfa 5; ve Hüsna'nın 8 Kasım 2026 WhatsApp mesajları (kanıt türü `uzman_yazili_mesaj`).

## Form kararları (sayfa 5)

- **Plan dışı yemek (satır 2):** Onaylandı. Sonraki öğünlerin porsiyonu küçültülmez; yargılamayan bilgi + isteğe bağlı daha hafif seçenek. Öğün atlama ya da telafi davranışı önerilmez. Suçluluk hissettiren ifade kullanılmaz. Karar kullanıcıda.
- **Günlük alt sınır (satır 3):** BMH sabit bir günlük enerji alt sınırı değildir. Enerji hedefi; BMH, fiziksel aktivite, toplam enerji harcaması, yaş, cinsiyet, klinik durum ve hedefe göre belirlenir. Düşük ve çok düşük enerjili diyetler uzman değerlendirmesi olmadan oluşturulmaz.
  - **BMH tabanı yalnız sağlıklı yetişkin kilo verme algoritmasında geçerli (23:02).**
- **Tekrarlayan aşım (satır 4):** "Tekrarlayan aşım" etiketi kalkar. Yerine isteğe bağlı, yargılamayan haftalık not: "Bu hafta birkaç gün hedefin üzerine çıktın; istersen diyetisyeninle konuşabilirsin."
- **Alışkanlıklar (satır 5, Görev 44 kararı: yalnız bu dosya):** Kaçın kuralına takılan alışkanlık plana yerleştirilmez. Dikkat kuralına takılan, porsiyon ve uyarı bilgisiyle yerleştirilir. (Alışkanlıklar Görev 29'da kaldırıldı; uygulama Görev 30'da.)

## Enerji ilkesi (özet)

Enerji = BMH × aktivite (tahmini enerji gereksinimi), sonra hastalık ilkesi ve hedefe göre ayar. Zayıflamada −500 ile −1000 kcal (Hüsna'nın kendi ifadesi, aşağıdaki 22:21 ve 23:02 mesajları).

## Hüsna'nın mesajları (BİREBİR)

**[22:21]**
> Sabit bir kalori olmasın hastanın bmh ve fiziksel aktivite düzeyine göre enerji hesaplansın.sonrasında sahip olduğu hastalığın beslenme ilkelerine doğru olacak şekilde günlük kkal planlasın (örneğin sadece zayıflama da -500-1000 kkal) gibi

**[22:48]**
> Ya şimdi şöyle zatwn kadın yaşlıysa eşlik eden net bir hastalık vardır o yüzden hastalığın ilkesindeki yüzdeler referans alınsın

**[23:02]**
> ilk olarak hastanın boy kilo ve yaşına göre BMH hesaplansın
> Fiziksel aktivite düzeyine göre tahmini enerji gereksinimi bulunsun.
> Eğer kullanıcı sağlıklı herhangi bir kronik rahatsızlığı bulunmayan sadece kilo verme talebinde bulunan birisi ise tahmini enerji gereksiniminden
> -500-1000 kkal çıkartılsın.(diyet enerjisi)
> Çıkan aralıkt BMH tan düşük olmayacak şekilde planlama yapılsın.
> Örneğin bmh : 1800
> Teh : 2800
> Diyet enerjisi 1800-2300
> Bmhtan düşük olmayacak şekilde 1900-2000-2100-2200-2300 kkal diyet yazılabilir hastaya direkt 2100 kkal liste verilerek baslanılabilir
> Enerji gereksinimi düşük olan yaşlılarda malnütrisyon riski bulunan veya kronik hastalığı olan bireylerde (çocuk/yaşlı ) ve gebelerde emzirenlerde bu kilo verme algoritması uygulanmasın diyetisyen değerlendirmesi istensin.

## Açık sorular (`docs/klinik/husna_sorular_2.md` madde 8)

- (a) Başlangıç her zaman aralığın ortası mı?
- (b) Kronik hastalıklı ve kilo vermek istemeyen kullanıcıda hedef TEH mi, yönlendirme mi?
- (c) "Yaşlı" ve "çocuk" yaş sınırları.

## Ek mesajlar — Hüsna Gökçel, WhatsApp, 8 Kasım 2026 (kanıt türü: `uzman_yazili_mesaj`, birebir)

**[23:10]**
> Evet ortadan başlayabilir zaten kilo verdikçe diyet enerjisi azalacak eğer o ortadaki enerji ona fazla geliyorsa da gün içerisinde öğünlerde hastanın geri dönüşlerine göre yeniden düzenleme yapılabilir ama asla BMH tan düşük olmasın

**[23:11]**
> Evet kronik rahatsızlığı olmayan kilo vermek istemeyen biri için tahmini enerji gereksinimi direkt kullanılabilir. Gebeler ve emzirenler diyetisyene yönlendirilsin

**[23:13]**
> 1-10 yaş çocuk, 10-18 yaş adölesan, 18-64 yetişkin, 65-74 yaşlı

### Yorum (kodlanmadı)
- Açık soru (a) "başlangıç aralığın ortası mı" → [23:10] ile **cevaplandı**: ortadan başlanabilir, kilo verdikçe azalır, geri dönüşe göre yeniden düzenlenir, BMH'nin altına asla inilmez.
- Açık soru (c) "yaş sınırları" → [23:13] ile **kısmen cevaplandı**: 1–10 çocuk, 10–18 adölesan, 18–64 yetişkin, 65–74 yaşlı. 75+ ve adölesanın algoritma dışında olup olmadığı belirsiz.
- Yeni bilgi [23:11]: kronik rahatsızlığı olmayan, kilo vermek istemeyen kullanıcıda TEH doğrudan kullanılabilir; gebe/emziren diyetisyene yönlendirilir.
- **Geçici kural (Görev 30 tasarımı için):** yaş ≥65 ve <18 diyetisyene yönlendirilir (algoritma uygulanmaz).
- Hâlâ açık: kronik hastalıklı + kilo vermek istemeyen kullanıcının hedefi; 75+ sınıfı; adölesanın algoritma dışı olup olmadığı.

## Ürün değişmezi hatırlatması

Kullanıcı kalori/makro girmez. Bu algoritma yalnız profildeki boy, kilo, yaş ve aktivite düzeyinden çalışır; Görev 30'da yeniden tasarlanırken değişmez korunur.
