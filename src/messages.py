"""Kullanıcıya gösterilen Türkçe hata ve bilgi mesajları."""

PROFIL_BULUNAMADI = "Profil bulunamadı."
HEDEF_BULUNAMADI_KODU = "HEDEF_BULUNAMADI"
HEDEF_BULUNAMADI = "Seçili kişi bulunamadı."
AILE_UYESI_BULUNAMADI = "Aile üyesi bulunamadı."
ONCE_PROFIL_OLUSTUR = "Önce profil oluşturun."
GECERSIZ_TARIH = "Tarih YYYY-AA-GG biçiminde olmalı (örnek: 2026-09-18)."
OGUN_KAYDEDILDI = "Öğün günlüğünüze eklendi."
KAYITLI_PLAN_YOK = "Kayıtlı bir haftalık planınız yok. Önce plan oluşturun."
OGUN_KISIT_CAKISMASI = "Bu öğün profilindeki bir kısıtla çakıştığı için değiştirmedim."
OGUN_BULUNAMADI ="Bu öğün planınızda bulunamadı. Planınız yenilenmiş olabilir; sayfayı yenileyin."
ALTERNATIF_GECERSIZ = "Bu alternatifin süresi dolmuş ya da bulunamadı. Lütfen yeniden alternatif isteyin."
ALTERNATIF_PLANA_UYMUYOR = "Bu alternatif planınızdaki öğünle eşleşmiyor. Sayfayı yenileyip tekrar deneyin."
DOGRULANMIS_TARIF_YOK = (
    "Bu öğün için hazır bir tarifimiz yok. Plandaki malzemeleri gösteriyoruz; "
    "porsiyon ve kalori bilgisi yalnızca doğrulanmış tariflerde verilir."
)
PROFIL_GEREKLI = (
    "Önce sağlık profilinizi doldurmalısınız. "
    "Güvenliğiniz için profiliniz olmadan size tavsiye veremeyiz."
)
ONERI_OLUSTURULAMADI = "Üzgünüm, şu an bir öneri oluşturamadım. Lütfen tekrar deneyin."
GUARDRAIL_UYARI = "Güvenli öneri oluşturulamadı: {sebep}"
# Görev 64: Kaçın kararında kural metni boş/okunamaz kalırsa gerekçesiz "kaçın" gösterilmez.
KISIT_CAKISMASI_GENEL = "Bu ürün kayıtlı alerji veya sağlık kısıtlarınızla çakışıyor."
INTOLERANS_MESAJI = (
    "İntoleransınız olan {malzeme} içeriyor; porsiyona ve toleransınıza göre dikkatli olun."
)
# Görev 54 (D-007): "Ciğer, soğan içermeyen" gibi virgüllü listede kayıtlı Kaçın besinin olup olmadığı okunamıyor.
YOKLUK_LISTESI_BELIRSIZ = (
    "Ürün adındaki içerik listesi net değil ({terim} olabilir); güvenli olduğu varsayılmadı, etiketi kontrol edin."
)
FISTIK_TURU_BELIRTILMEMIS = (
    "Fıstık türü belirtilmemiş; yer fıstığı olabilir. Hangi fıstığa (yer, Antep, çam) alerjiniz olduğunu "
    "profilinizde belirtin; o zamana kadar üç tür de Kaçın sayılır."
)
# Görev 44 (G3): listesi tam olmayan intolerans (kalıtsal/genel fruktoz): listede olmayan besin "kısıt yok" olamaz.
INTOLERANS_LISTE_DISI = (
    "{etiket} için besin listesi tam değil; bu besin için değerlendirme yapılamadı. "
    "Doktorunuza ya da diyetisyeninize danışın."
)
# Görev 44 (kurucu kararı 3): kalıtsal / türü seçilmemiş genel fruktozda otomatik plan/tarif ÜRETİLMEZ.
FRUKTOZ_PLAN_DIYETISYEN = "Kalıtsal fruktoz intoleransında beslenme planını diyetisyeninle birlikte hazırlaman gerekir."
# Görev 83: böbrek profilinde otomatik plan/atıştırmalık/tarif durur; neden + kullanıcının ne yapacağı açıkça söylenir.
KBH_PLAN_DURDU = (
    "Böbrek hastalığında hangi besinlerin ve ne kadarının uygun olduğu hastalığın evresine ve tahlillerine göre değişir; "
    "CureMenu evreni bilmeden güvenli bir plan, atıştırmalık ya da tarif öneremez. Bu yüzden otomatik öneri şimdilik durdu. "
    "Evre bilgini hekiminle ya da diyetisyeninle netleştir ve beslenme planını onunla birlikte hazırla."
)
INTOLERANS_TUR_SOR = "Fruktoz intoleransınızın türünü (kalıtsal mı, emilim bozukluğu mu) doktorunuza ya da diyetisyeninize sorun."
# Görev 33: böbrek hastalığı profilinde kuralı olmayan besin "kısıt yok" (onay gibi okunur) olamaz.
KBH_BESIN_DEGERLENDIR = (
    "Böbrek hastalığında besin seçimi evreye ve tahlillere göre değişir; bu besini diyetisyeninle değerlendir."
)
# Görev 36: eşleşen kural taslaksa (onaylayan=null) kart bunu açıkça söyler; seviye yine de uygulanır (yalnız sıkılaştırır).
# Görev 44: diyetisyen onaylı ama klinik eczacı incelemesi süren ilaç-besin kuralları (sayısız, seviyeyi değiştirmez).
ECZACI_INCELEMESI_NOTU = "Bu ilaç-besin bilgisi diyetisyen onaylıdır; klinik eczacı incelemesi sürmektedir."
TASLAK_KURAL_NOTU ="Bu uyarı kuralı uzman onayı bekliyor; temkinli tarafta tutuldu."
DENETIM_DOGRULANAMADI = (
    "Bu öneri tıbbi denetimden doğrulanarak geçemedi; bu yüzden sunmuyorum. "
    "Farklı bir seçenek isteyebilir ya da sağlık profesyonelinize danışabilirsiniz."
)
KLINIK_KANIT_ALINAMADI = (
    "Klinik kaynak sorgusu şu anda yapılamadı (eşleşme olmadığı anlamına gelmez). "
    "Kesin bir sonuç çıkarmayın; sağlık profesyoneline danışın."
)
DEGER_HESAPLANAMADI = "hesaplanamadı"  # tek bir sayı alanı yerine gösterilir (0 değil)
KALORI_HESAPLANAMADI = (
    "Kalori ve makro değerleri: hesaplanamadı (bu tarif için doğrulanmış besin hesabı yok)."
)
GENEL_HATA = "Beklenmeyen bir hata oluştu. Lütfen daha sonra tekrar deneyin."
AI_YAPILANDIRMA_HATASI = (
    "Yapay zeka servisi şu an kullanılamıyor. "
    "API anahtarlarının doğru yapılandırıldığından emin olun."
)
ZAMAN_ASIMI = "İstek zaman aşımına uğradı. Lütfen tekrar deneyin."
RIZA_GEREKLI_SAGLIK = "Bu özelliği kullanmak için sağlık verisi açık rızanız gerekli. Ayarlar → Gizlilik bölümünden verebilirsiniz."
RIZA_GEREKLI_YURTDISI = (
    "Bu özellik yapay zekâ hizmetini kullanır; yurt dışına aktarım rızanız gerekli. "
    "CureBot, plan üretimi, fotoğraf ve tahlil okuma bu rıza olmadan kapalıdır. "
    "Ayarlar → Gizlilik bölümünden verebilirsiniz."
)
RIZA_SURUMU_ESKI = "Metin güncellendi; lütfen güncel sürümü okuyup yeniden onaylayın."
AILE_BEYANI_GEREKLI = "Aile üyesi eklemek için aile üyesi ekleme beyanını onaylamalısınız."
BAGLANTI_HATASI = "Sunucuya bağlanılamadı. İnternet bağlantınızı kontrol edin."
COK_FAZLA_ISTEK = "Çok fazla istek gönderdiniz. Lütfen biraz bekleyip tekrar deneyin."
VERITABANI_MESGUL = "Sistem şu an yoğun. Lütfen birkaç saniye sonra tekrar deneyin."
CIKIS_TAMAMLANAMADI = "Çıkış tamamlanamadı, tekrar dene."
MENU_BOS = "Menü okunamadı veya sayfa boş."
MENU_DOGRULANAMADI_BASLIK = "### ⚠️ Doğrulanamadı"
MENU_DOGRULANAMADI_ACIKLAMA = (
    "Profiliniz tam doğrulanamadığı için bu menüdeki hiçbir yemek güvenli olarak sınıflandırılmadı."
)
MENU_FOTO_OKUNAMADI = "Fotoğraftan menü okunamadı. Lütfen daha net bir menü fotoğrafı yükleyin."
# G4 menü bölümleri: legacy ön yüz (frontend/modules/menu-scanner.js) bu başlıkları tanır.
MENU_BOLUM_BASLIKLARI = {
    "uygun": "### 🟢 Daha Uygun Seçenekler",
    "teyit": "### 🟠 Emin değilim — Garsona Teyit Ettirin",  # Görev 67 (G6): kart "Emin değilim" ile aynı dil
    "dikkatli": "### 🟡 Dikkatli Tercih Edilebilecekler",
    "dogrulanamadi": "### ⚪ İçeriği Doğrulanamayanlar",
    "kacin": "### 🔴 Bu Profil İçin Kaçınılması Daha Doğru Olanlar",
}
MENU_ANALIZ_DOGRULANAMADI = (
    "Menü analizi şu anda doğrulanamadı; hiçbir yemek uygun olarak sınıflandırılmadı. "
    "Lütfen tekrar deneyin ya da sipariş öncesi garsona kısıtlarınızı bildirin."
)
# Görev 74 (f, P4): menü yorumlayıcısı (LLM) şemalı çıktı veremedi → teknik hata; sınıflandırma yine yok (fail-closed).
MENU_TEKNIK_HATA = (
    "Menü şu anda teknik bir sorun nedeniyle analiz edilemedi; bu, menüdeki yemeklerle ilgili bir değerlendirme değil. "
    "Hiçbir yemek sınıflandırılmadı. Birazdan tekrar deneyin ya da sipariş öncesi garsona kısıtlarınızı bildirin."
)
MENU_NOTU = (
    "Not: Bu analiz genel beslenme rehberi niteliğindedir, tıbbi tavsiye yerine geçmez. "
    "Sipariş vermeden önce kısıtlarınızı garsona veya restoran yetkilisine bildirin."
)
MENU_AD_OKUNAMADI = "Adı okunamayan yemek"
MENU_GEREKCE_TAHMIN ="İçerik menüde yazmıyor, yemek adından tahmin edildi."
MENU_GEREKCE_DOGRULANAMADI = "Malzemeleri belirlenemedi."
MENU_GEREKCE_ALERJI_TEYIT = "Restoran yemeğinin hazırlanışı (sos, yağ, çapraz bulaşma) bilinmiyor; alerjin için garsona teyit ettirin."
MENU_GEREKCE_KISIT = "Profilinizdeki bir kısıtla uyuşmuyor."
MENU_GEREKCE_DIKKAT = "Profilinizdeki bir dikkat notuyla ilgili olabilir."
MENU_GEREKCE_ILAC_BELIRSIZ = "Emin değilim: kayıtlı ilacınızın bu yemekle etkileşimi doğrulanamadı; hekim veya eczacınıza danışın."
# Görev 62 K3: seviyeyi menü yorumlayıcısı (LLM) yükselttiyse gerekçe sabittir; modelin klinik cümlesi gösterilmez.
MENU_GEREKCE_MODEL = ("Menü yorumlayıcısı bu yemeği daha temkinli sınıfladı; bu sınıf kayıtlı kurallarınızdan değil, menü "
                      "metninin yorumundan geliyor. İçeriğini garsona sorun.")
MENU_GEREKCE_YOKLUK = "Menüde çıkarıldığı yazan bir malzemenin gerçekten yer almadığı doğrulanamadı; garsona sorun."
MENU_GEREKCE_OLASI ="Bu yemek, kısıtladığınız bir malzemeyle sıkça hazırlanır (sos, marine ya da hamur); garsona sorun."
# Alerji profili + içeriği bilinmeyen yemek: fail-closed (gerekçe kodu ICERIK_BELIRSIZ).
ICERIK_BELIRSIZ_MESAJI = ("İçeriği bilinmediği için alerjin açısından güvenli kabul edemiyoruz; "
                          "restorana içeriği ve çapraz bulaşı sor.")
# Görev 50 (D-001): alerji profili + içeriği kural tabanında bilinmeyen besin/ürün (karar kartı ve market).
ALERJI_ICERIK_BILINMIYOR = ("Bu besinin içeriği kural tabanında bilinmiyor; kayıtlı alerjin açısından güvenli kabul "
                            "edilemez. Ürün etiketini kontrol et, emin değilsen tüketme.")
# Görev 50b (K1b): kısıtlı profilde adı kural tabanında tanınmayan besin.
AD_TANINMADI = ("Bu besin adı kural tabanında tanınmadı; kayıtlı kısıtlarına göre değerlendirilemedi. "
                "Ürün etiketini kontrol et ve diyetisyenine danış.")
# Görev 51: Kaçın düzeyi kuralı olan profilde bileşik / içeriği bilinmeyen besin ve türü belirtilmemiş üst ad.
KAPSAM_BILINMIYOR = ("Bu besin çok bileşenli ya da içeriği kural tabanında bilinmiyor; kayıtlı kısıtının Kaçın düzeyindeki "
                     "malzemesini barındırabilir. Ürün etiketini kontrol et ve diyetisyenine danış.")
KAPSAM_TUR_BELIRSIZ = ("Bu besinin türü ya da olgunluğu belirtilmemiş; kayıtlı kısıtının Kaçın düzeyindeki türünü "
                       "kapsayabilir. Türünü teyit et ve diyetisyenine danış.")
# Görev 50b: kısıtlı profilde sohbet mesajı ayrıştırılamadı (hata / zaman aşımı / şema) → fail-closed.
# Görev 74 (f, P4): bu bir teknik hatadır, bilgi eksikliği ya da "Emin değilim" kararı değil.
SOHBET_AYRISTIRILAMADI = ("Şu anda teknik bir sorun nedeniyle mesajını işleyemedim; bu bir bilgi eksikliği değil. "
                          "Bu yüzden bu mesaj için öneri ya da uygunluk kararı vermiyorum. Birazdan tekrar dener misin? "
                          "Ani ya da şiddetli bir belirtin varsa beklemeden 112'yi ara.")
# Görev 50b / 72 K2 / 76a B.5: "Emin değilim" yerine nedenine göre eyleme dönük yönlendirme.
KISI_BESIN_BELIRSIZ = ("Mesajındaki “{ad}” hem kayıtlı bir kişinin adında geçiyor hem de bir besin adı; "
                       "hangisini kastettiğini netleştirip besini ayrı bir cümleyle yazarsan kayıtlı kısıtlarına göre "
                       "kontrol edebilirim.")
# Görev 50b / 76a B.5: uygunluk sorusunda sorulan besin hiç bulunamadı.
UYGUNLUK_BESIN_BULUNAMADI = ("Hangi besini sorduğunu net çıkaramadım, bu yüzden kayıtlı kısıtlarına göre "
                             "değerlendiremedim. Besinin adını ya da içindekilerini yazarsan kural motoruyla kontrol "
                             "edebilirim; o zamana kadar ürün etiketini kontrol et ve diyetisyenine danış.")


def garson_sorusu(terimler: list[str] | tuple[str, ...]) -> str:
    """Garsona sorulacak soru: yalnız deterministik kısıt terimlerinden (LLM üretmez)."""
    terimler = [str(t).strip() for t in terimler if str(t).strip()]
    if not terimler:
        return "Garsona sorun: Bu yemeğin içindekileri tam olarak neler?"
    ek = " vb." if len(terimler) > 6 else ""
    return f"Garsona sorun: Bu yemekte {', '.join(terimler[:6])}{ek} var mı?"
PLAN_OLUSTURULAMADI = (
    "Haftalık planı şu an hazırlayamadım. Birazdan tekrar deneyebiliriz."
)
BUZDOLABI_FOTO_OKUNAMADI = (
    "Fotoğraftaki malzemeleri şu an net okuyamadım. "
    "Işığı daha iyi olan, malzemelerin göründüğü bir fotoğrafla tekrar deneyin."
)
RAPOR_OLUSTURULAMADI = "Alışveriş raporu şu an oluşturulamadı. Lütfen tekrar deneyin."

# ── Konumlandırma & güven metinleri ──

POSITIONING_TAGLINE = (
    "CureMenu; hastalık, alerji, ilaç ve tahlil notlarını dikkate alarak "
    "daha güvenli yemek seçimleri yapmana yardım eden klinik beslenme karar destek asistanıdır."
)

TIBBI_FERAGAT = (
    "CureMenu teşhis koymaz, tedavi planı yazmaz ve doktorun yerini almaz. "
    "Öneriler, girdiğiniz sağlık bilgilerine dayalı beslenme karar desteğidir. "
    "İlaç, doz veya diyet değişikliklerinde doktorunuza ya da diyetisyeninize danışın. "
    "Acil durumlarda 112'yi arayın."
)

TIBBI_FERAGAT_KISA = "Tedavi yerine geçmez · Doktorunuza danışın · Acilde 112"

TIBBI_TESHIS_REDDI = (
    "Ben bir doktor değilim; tıbbi bir tanı koyamam, tahlil yorumlayamam veya ilaç/doz önerisinde bulunamam. "
    + TIBBI_FERAGAT
)

GUARDRAIL_ONAY_ACIKLAMA = (
    "Bu öneri, profilinizdeki hastalık ve alerji bilgilerine göre güvenlik kontrolünden geçti."
)

SOHBET_ACIKLAMA = (
    "Genel sağlık bilgisi sunulmuştur; kişisel tedavi planı yerine geçmez."
)

ONBOARDING_ORNEK_SORULAR = [
    "Bugün ne yesem?",
    "Diyabetime uygun akşam yemeği öner",
    "Tüm aile için ortak menü hazırla",
]

# Kapalı beta: davet listesinde olmayan e-posta (Görev 28-2). Listenin içeriği sızdırılmaz.
# Görev 62: giriş e-posta ya da telefonla (28-3b); bilinmeyen hesap ve yanlış şifrede AYNI metin (numaralandırma yok).
GIRIS_HATALI = "E-posta/telefon veya şifre hatalı."
KAYIT_DAVET_GEREKLI = (
    "Beta şu an davetle; davet aldığın e-postayı kullan."
)

# Görev 79: diyetisyen pilotu şeridi (yalnız APP_ENV=pilot; dashboard ve kayıt ekranı). Sabit metin, kullanıcı girdisi değil.
PILOT_SERIT_METNI = "Bu bir test ortamıdır; gerçek hasta bilgisi girmeyin."

# Genel günlük LLM harcama tavanı aşıldı (Görev 28-2): LLM çağrılmaz, sabit nazik metin. Acil yönlendirme metne dahil.
LLM_GUNLUK_TAVAN_ASILDI = (
    "Bugünkü kullanım kapasitemiz doldu; yarın yeniden deneyebilirsin. "
    "Ani ya da şiddetli bir belirtin varsa beklemeden bir sağlık kuruluşuna başvur, acil durumda 112'yi ara."
)

# Şifre sıfırlama (Görev 28-3): kod yok/yanlış/süresi dolmuş/kullanılmış/deneme sınırı ve bilinmeyen e-posta için TEK metin.
SIFIRLAMA_GECERSIZ = "Kod geçersiz ya da süresi dolmuş. Yeni bir kod için bizimle iletişime geç."

# --- Faz 2: kota, abonelik ve metabolik hedef metinleri ---------------------

KOTA_ASILDI = (
    "Bu dönem için {islem} hakkınız doldu. Hakkınız {tarih} tarihinde yenilenecek."
)
KOTA_ASILDI_YUKSELTME = (
    "Daha fazla kullanmak isterseniz planınızı yükseltebilirsiniz."
)
ABONELIK_SURESI_DOLDU = (
    "Aboneliğinizin süresi doldu; hesabınız ücretsiz plan haklarıyla devam ediyor."
)

# Hesaplama engelleri. Hepsi aynı yere çıkar: sayı üretmek yerine uzmana yönlendir.
# Bir engel koduna karşılık metin bulunamazsa genel metin döner -- eksik çeviri
# sessizce "hesaplandı" anlamına gelemez.
HEDEF_HESAPLANAMADI_GENEL = (
    "Kişisel kalori ve makro hedefinizi güvenle hesaplayamıyoruz. "
    "Bu hesaplama için lütfen bir diyetisyen veya hekime danışın."
)
# 18 yaş altı, gebelik/emzirme ve böbrek yetmezliğinde sayı gösterilmez; yalnız bu yönlendirme.
HEDEF_UZMANLA_BELIRLE = "Bu durumda hedefi bir diyetisyen ya da hekimle birlikte belirlemen gerekiyor."

HEDEF_ENGEL_METINLERI: dict[str, str] = {
    "biyometri_onaylanmadi": (
        "Hedefinizi hesaplayabilmemiz için boy, kilo ve hareket düzeyinizi profilinizden "
        "güncellemeniz gerekiyor."
    ),
    "pediatrik_yas": HEDEF_UZMANLA_BELIRLE,
    "gebelik_emzirme_beyani": HEDEF_UZMANLA_BELIRLE,
    "bobrek_yetmezligi_beyani": HEDEF_UZMANLA_BELIRLE,
    "bmi_valide_aralik_disi": (
        "Girdiğiniz boy ve kilo, bu hesaplamanın güvenli kabul edildiği aralığın dışında. "
        "Lütfen bilgilerinizi kontrol edin veya bir uzmana danışın."
    ),
    "biyometri_degisti": (
        "Bilgileriniz güncellendi; hedefiniz yeniden hesaplanıyor."
    ),
}


# --- Faz 2 B2B: diyetisyen doğrulama ve KVKK rızası ------------------------

DIPLOMA_GECERSIZ = (
    "Yüklediğiniz belge geçerli bir görsel olarak okunamadı. "
    "Lütfen diplomanızın net bir JPEG, PNG veya WebP fotoğrafını yükleyin."
)
DIPLOMA_COK_BUYUK = (
    "Belge dosyası çok büyük. Lütfen 2 MB'ın altında bir fotoğraf yükleyin."
)
DIPLOMA_KAYDEDILEMEDI = (
    "Belge şu anda kaydedilemedi. Lütfen daha sonra tekrar deneyin."
)
DIPLOMA_ALINDI = (
    "Diplomanız alındı ve incelemeye gönderildi. "
    "Onay sürecimiz elle yürütülür; sonuç size bildirilecektir."
)
# Yeniden yüklemenin yetkiyi düşürdüğü, kullanıcıya da açıkça söylenir: sessizce
# yetki kaybettirmek, diyetisyenin nedenini anlamadığı bir 403 üretirdi.
DIPLOMA_YENIDEN_YUKLEME_UYARISI = (
    "Yeni belge yüklediğiniz için hesabınız yeniden incelemeye alındı; "
    "onaylanana kadar danışan verilerine erişemezsiniz."
)
DIYETISYEN_DEGIL = "Bu işlem yalnızca diyetisyen hesapları içindir."
# Silme: başka diyetisyenin danışanı ile hiç olmayan danışan aynı cevabı alır (numaralandırma yok).
DANISAN_BULUNAMADI = "Danışan listenizde bulunamadı."
# Tek ve sabit 403 metni: "rıza yok" ile "böyle bir danışan yok" birbirinden
# ayırt edilememelidir, yoksa cevabın kendisi bir kimlik numaralandırma kanalı olur.
DANISAN_BILGI_PAYLASMADI = "Danışan bu bilgiyi paylaşmadı."
DANISAN_ERISIMI_YOK = (
    "Bu danışana erişim yetkiniz yok. Erişim için danışanın açık KVKK onayı gerekir."
)
ONAYLANACAK_HEDEF_YOK = (
    "Onaylanacak hedef bulunamadı ya da siz görüntüledikten sonra değişti. "
    "Danışanın güncel hedefini yeniden açıp tekrar deneyin."
)


def hedef_engel_metni(engel_nedenleri: list[str] | tuple[str, ...]) -> str:
    """Engel kodlarını kullanıcıya gösterilecek tek Türkçe metne çevirir.

    Uzman gerektiren engel önce gelir (Görev 74: çocukta "boy/kiloyu güncelle" yanlış yönlendirir); sonra ilk
    engel belirleyicidir. Kullanıcıya tek ve net bir yönlendirme gösterilir, engel listesi sıralanmaz. Tanınmayan
    kod genel metne düşer -- eksik bir çeviri asla sayı gösterilmesine yol açmaz.
    """
    if any(HEDEF_ENGEL_METINLERI.get(str(n)) == HEDEF_UZMANLA_BELIRLE for n in engel_nedenleri or ()):
        return HEDEF_UZMANLA_BELIRLE
    for neden in engel_nedenleri or ():
        metin = HEDEF_ENGEL_METINLERI.get(str(neden))
        if metin:
            return metin
    return HEDEF_HESAPLANAMADI_GENEL


_TR_AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
             "Eylül", "Ekim", "Kasım", "Aralık")


def tr_tarih(iso_gun: str) -> str:
    """"2026-10-31" -> "31 Ekim 2026". Ortam diline bağlı değildir; çözülemezse girdi aynen döner."""
    try:
        yil, ay, gun = (int(p) for p in iso_gun.split("-"))
        return f"{gun} {_TR_AYLAR[ay - 1]} {yil}"
    except (ValueError, IndexError):
        return iso_gun


def kota_asildi_metni(islem: str, sifirlanma_tarihi: str | None = None) -> str:
    """Kota reddi (429) için Türkçe metin.

    `islem` kullanıcıya görünen adıyla yazılır; ham anahtar (`lab_scan`) gösterilmez.
    """
    okunabilir = {
        "chat": "sohbet",
        "plan": "beslenme planı",
        "lab_scan": "tahlil okuma",
    }.get(islem, islem)

    tarih = "yeni dönemde"
    if sifirlanma_tarihi:
        tarih = tr_tarih(str(sifirlanma_tarihi)[:10])

    return KOTA_ASILDI.format(islem=okunabilir, tarih=tarih) + " " + KOTA_ASILDI_YUKSELTME


def cozumsuz_alerji_uyarisi(items: list[str] | tuple[str, ...]) -> str:
    """Profildeki tanınmayan ALERJİ öğesi için sohbet başında bir kez görünen uyarı (Görev 38; kararlar en az "Emin değilim")."""
    items_str = ", ".join(f"'{x}'" for x in items if str(x).strip())
    return (
        f"⚠️ Profilindeki {items_str} tanınmadı; alerjin için kontrol edilemiyor. "
        "Bu yüzden besin kararlarım \"Emin değilim\" seviyesinde kalır. "
        "Profilindeki alerji yazımını güncellersen kontrol edebilirim.\n\n"
    )


def unresolved_profil_hatasi(items: list[str] | tuple[str, ...]) -> str:
    """Unresolved (tanınamayan) profil öğeleri için zorunlu Türkçe güvenlik hata mesajı."""
    items_str = ", ".join(str(x) for x in items if str(x).strip())
    return f"Kayıtlarımıza göre [{items_str}] durumunu tanıyamadık, güvenlik gereği profilinizi güncelleyin."


# Görev 72 K3 (kurucu metni): tanınmayan ilaç kaydı. Ad kullanıcının kendi verisidir; yalnız o anki arayüz cevabına
# gider. Kalıcı kayıtlarda (interaction_logs, karar kaydı) ve LLM'e dönen geçmişte `ilac_adlarini_gizle` ile gizlenir.
# Sözleşme: maske düz metin ya da ensure_ascii=False JSON üzerinde çalışır (\\u kaçışlı JSON eşleşmez).
ILAC_TANINMADI_MESAJI = "Profilindeki '{ad}' kaydını tanıyamadık; ilacın kutusundaki adı yazarsan planını oluşturabilirim."
ILAC_TANINMADI_GEREKCE = ("Profilindeki '{ad}' ilaç kaydı kural tabanında tanınmıyor; ilaç–besin etkileşimi doğrulanamadı. "
                          "İlacın kutusundaki adı profiline yazarsan kontrol edebilirim.")
ILAC_TANINMADI_MENU = ("Profilindeki '{ad}' ilaç kaydını tanıyamadık; Profil ekranında ilacın kutusundaki adı yazarsan "
                       "menüyü kontrol edebilirim.")
ILAC_TANINMADI_TARIF = ("Profilindeki '{ad}' ilaç kaydını tanıyamadık; Profil ekranında ilacın kutusundaki adı yazarsan "
                        "tarifi hazırlayabilirim.")  # Görev 73: buzdolabı/tarif/alternatif/atıştırmalık yolları


def cozumsuz_profil_mesaji(items, ilaclar=(), sablon: str = ILAC_TANINMADI_MESAJI) -> str:
    """`unresolved_profile_items` için tek mesaj: ilaç öğeleri (`unresolved_medication_items`) adıyla ve profile
    yönlendirerek (`sablon`), kalanlar genel metinle."""
    ilaclar = [x for x in (ilaclar or ()) if str(x).strip()]
    diger = [x for x in (items or ()) if x not in set(ilaclar)]
    parcalar = [unresolved_profil_hatasi(diger)] if diger else []
    if ilaclar:
        parcalar.append(sablon.format(ad="', '".join(ilaclar)))
    return " ".join(parcalar)


# Görev 72 K7a: yanlış şifre 403 + code `sifre_hatali` (401 yalnız oturum/jeton anlamında).
SIFRE_DOGRULANAMADI = "Şifre doğrulanamadı."


# LLM'e giden metinler ilaç ADINI taşımaz (güvenlik kapısı llm_payload: 'ilac' alanı sızmaz); ad yalnız arayüz metinlerinde.
ILAC_TANINMADI_GEREKCE_ADSIZ = "Kayıtlı ilaçlardan en az biri kural tabanında tanınmıyor; ilaç–besin etkileşimi doğrulanamadı."
ILAC_TANINMADI_ADSIZ = ("Profildeki bir ilaç kaydı tanınmadı; güvenlik gereği kullanıcı Profil ekranında ilacın kutusundaki "
                        "adı yazmalı.")


def ilac_adlarini_gizle(metin: str) -> str:
    """Kayıt/geçmiş için (inceleme YÜKSEK-2): adlı ilaç şablonlarında adı '…' yapar. Kalıp şablonların kendisinden
    türetilir (kelime/ilaç listesi yok); geçmiş sonraki turda LLM'e gider, ad yalnız o anki arayüz cevabında kalır."""
    import re

    for sablon in (ILAC_TANINMADI_MESAJI, ILAC_TANINMADI_GEREKCE, ILAC_TANINMADI_MENU, ILAC_TANINMADI_TARIF):
        on, son = (re.escape(p) for p in sablon.split("{ad}", 1))
        # Ad parçası şablonun önünü içeremez: ortak önlü başka bir şablon örneğine taşıp araya giren metni yutmaz.
        metin = re.sub(f"({on})(?:(?!{on})[\\s\\S])*?({son})", r"\1…\2", metin)  # [\s\S]: adda satır sonu olabilir
    return metin


def llm_cozumsuz_profil_mesaji(items, ilaclar=()) -> str:
    """Araç sonucu olarak modele dönen çözümsüz profil metni: ilaç öğeleri adsız; hastalık/alerji metni eskisiyle aynı."""
    diger = [x for x in (items or ()) if x not in set(ilaclar or ())]
    return unresolved_profil_hatasi(diger) if diger else ILAC_TANINMADI_ADSIZ


# Görev 67 (G1, kurucu kararı 3): hedef notları — cevabın başında tek satır.
HEDEF_SELF_SECILI_NOTU = "Bu cevap senin için; seçili kişi {secili}.\n\n"
HEDEF_EN_SIKI_NOTU = (
    "Seçili kişi {secili}; mesajın seni de kapsıyor olabilir, ikiniz için en temkinli kararı gösteriyorum. "
    "Yalnız biri içinse adını yaz.\n\n"
)
HEDEF_COKLU_ETIKETI = "seçtiğiniz kişiler"
# Görev 67 (kurucu kararı 1): mesaj ayrıştırıcısı düştüğünde (üyeli hesap) hedef kesinleştirilmez; seçenekli soru.
HEDEF_KIMIN_ICIN_SORUSU = (
    "Bu soru kimin için? {secenekler}\n"
    "Seçeneklerden birini aynen yazman yeterli. Doğru kişiyi seçmem, sağlık bilgilerini karıştırmamam için önemli."
)
HEDEF_SECENEK_KENDIM = "Kendim"
HEDEF_SECENEK_TUM_AILE = "Tüm aile"
# Görev 84 A1-3: bekleyen soru yokken yalnız kişi adı/seçenek etiketi yazıldı → LLM'siz hedef onayı (sağlık içeriği yok).
HEDEF_ONAYI = "{etiket} için devam ediyorum. Ne öğrenmek istersin?"

# Görev 67 (G5): hastalık alanındaki tanınmayan metin kartta "Emin değilim" verir; kullanıcı alanı düzeltsin.
HASTALIK_ALANI_DUZELT = (
    "Bu bir alerjiyse profilde Alerjiler alanına yaz; hastalıksa listeden seçerek güncelle. "
    "Düzeltene kadar besin kararlarım \"Emin değilim\" seviyesinde kalır."
)


def kullanici_hatasi(hata: Exception | str) -> str:
    """Teknik hata metnini kullanıcı dostu Türkçe mesaja çevirir."""
    mesaj = str(hata).lower()

    if "timeout" in mesaj or "zaman aşımı" in mesaj:
        return ZAMAN_ASIMI
    if "api key" in mesaj or "api_key" in mesaj or "invalid api" in mesaj:
        return AI_YAPILANDIRMA_HATASI
    if "connection" in mesaj or "bağlantı" in mesaj:
        return BAGLANTI_HATASI
    if "rate limit" in mesaj or "429" in mesaj:
        return COK_FAZLA_ISTEK
    if "güvenlik ihlali" in mesaj or "iç ağ" in mesaj:
        return str(hata)
    if "buzdolab" in mesaj or "malzeme" in mesaj:
        return BUZDOLABI_FOTO_OKUNAMADI
    if "menü" in mesaj or "fotoğraf" in mesaj or "gemini" in mesaj or "model" in mesaj:
        return MENU_FOTO_OKUNAMADI

    return GENEL_HATA


# Ürün değişmezi (Görev 29): kullanıcı besin değeri girmez ve CureBot v1 sohbetten öğün KAYDETMEZ (`makro_ekle` devre dışı).
# Tek takip yolu plandaki öğünü "yedim" işaretlemek; plan dışı yeme Görev 30'da (v2) onaylı tablodan gelecek.
MAKRO_SOHBETTEN_KAYDEDILMEDI = (
    "Şu an sohbetten öğün kaydedemiyorum, bu yüzden bir şey kaydedilmedi. "
    "Plandaki öğünü 'yedim' olarak işaretleyebilirsin."
)


MAKRO_ALAN_ADI = {
    "kalori": "kalorisi",
    "protein_g": "proteini",
    "karbonhidrat_g": "karbonhidratı",
    "yag_g": "yağı",
}


def makro_eksik_notu(hesaplanamayan_alanlar: dict[str, int]) -> str:
    """`makro_ozeti` toplamının eksik olduğunu HER makro alanı için açıkça söyler.

    Bağımsız inceleme MEDIUM-5: yalnız kalori değil, "kalori biliniyor ama
    protein hesaplanamadı" gibi tek bir alanın eksik kalması da sessizce 0 g
    sayılmamalı. Her alan sıfırsa hiç not eklenmez; yalnızca gerçekten eksik
    olan alanlar tek tek adlandırılır.
    """
    parcalar = [
        f"{sayi} öğünün {MAKRO_ALAN_ADI.get(alan, alan)} hesaplanamadı"
        for alan, sayi in (hesaplanamayan_alanlar or {}).items()
        if sayi
    ]
    if not parcalar:
        return ""
    return "; ".join(parcalar) + "; toplam eksik."


# ── Günlük beslenme bütçesi (Görev 23a) ──
BUTCE_POTASYUM_SINIR_BELIRLENMEDI = "Potasyum sınırı belirlenmedi; bu sınırsız anlamına gelmez, diyetisyen/hekime danışın."
# Sınır kaynağı etiketi (Görev 23c): hangi hastalığın sınırı + durumu. Tanı/yorum değil, yalnız kaynağın adı.
BUTCE_SINIR_HASTALIK_ADLARI = {
    "hypertension": "Hipertansiyon",
    "diabetes": "Diyabet",
    "kidney": "Kronik böbrek hastalığı",
    "gout": "Gut",
}
BUTCE_SINIR_DURUM_ADLARI = {"taslak": "taslak", "onayli": "onaylı"}
BUTCE_SINIR_HASTALIK = "{hastaliklar} için {durum} sınır"
BUTCE_SINIR_GENEL = "Genel {durum} sınır"
BUTCE_SINIR_DIYETISYEN = "Diyetisyeninizin belirlediği sınır"
BUTCE_ONERI_BULUNAMADI = "Öneri bulunamadı."
BUTCE_ONERI_SURESI_DOLDU = "Önerinin süresi doldu; yeniden önizleme isteyin."
BUTCE_ONERI_UYGULANMIS = "Bu öneri daha önce uygulandı."
BUTCE_PLAN_DEGISTI = "Plan değişti; öneri artık geçerli değil, yeniden önizleme isteyin."
BUTCE_ALISKANLIK_ONAY_GEREKLI = "Alışkanlık yalnız açık onayla kaydedilir."
BUTCE_KALEM_GUVENLIK = "Bu kalem güncel profilinizdeki bir güvenlik kuralına takılıyor; kaydedilmedi."
BUTCE_OGUN_DURUMU_DEGISTI = "Öğün durumu değişti; öneri artık geçerli değil, yeniden önizleme isteyin."
BUTCE_ALISKANLIK_BULUNAMADI = "Alışkanlık bulunamadı."
OGUN_KAYDI_BULUNAMADI = "Takip kaydı bulunamadı."
# Ürün değişmezi (Görev 29): kullanıcı hiçbir yerde besin değeri girmez; kaldırılan giriş uçları 410 döner.
ELLE_GIRIS_KALDIRILDI = (
    "CureMenu artık kalori ya da besin değeri girmeni istemiyor. "
    "Plandaki öğünü 'yedim' olarak işaretle; plan dışı yediklerini CureBot'a yazabilirsin."
)
OGUN_ZATEN_YEDIM = "Bu öğün planında zaten 'yedim' olarak işaretli. Bu, öğüne EK olarak mı yendi (ör. tatlı)?"
OGUN_ZATEN_KAYITLI = "Bu öğün için takip kartında kayıt var; aynı öğünü planda ayrıca 'yedim' işaretlemek çift sayım olur."
BUTCE_ALISKANLIK_GUVENLIK = "Bu alışkanlık güvenlik kuralına takıldığı için güne yerleştirilmedi."


# Yemek adı arama (Görev 23a-2)
ARAMA_SORGU_GECERSIZ = "Arama metni boş/çok uzun (en fazla 80 karakter) ya da miktar geçersiz (0 < miktar ≤ 5000)."
ARAMA_ESLESME_YOK = "Eşleşen kayıt yok. Adı ve isteğe bağlı değerleri kendin girebilirsin; girmediğin değer 'bilinmiyor' sayılır."


def arama_yaklasik_uyarisi(ham: str, cozulen: str) -> str:
    return (f"'{ham}' → '{cozulen}' olarak hesaplandı (yaklaşık). Gerçek ürünün değerleri farklı olabilir; "
            "sodyum ve diğer değerler daha yüksek olabilir.")

BUTCE_ARAMA_REF_GECERSIZ = "Seçilen arama sonucu geçersiz ya da eskimiş; aramayı yenile ya da değerleri kendin gir."

# Standart yemekler (Görev 24b)
ARAMA_TASLAK_MESAJI = "Bu yemek için değerler diyetisyen onayı bekliyor; onaylanana kadar sayı gösterilmez. Kendi değerlerini girebilirsin."
ARAMA_KISIT_MESAJI = "Bu yemek profilindeki bir kısıt (alerji/hastalık/ilaç) nedeniyle gösterilmiyor."
ARAMA_PROFIL_GEREKLI = "Standart yemek değerleri için önce profilini oluştur."

# Görev 62 K1: Kaçın düzeyi profilde öneri, motorun aday havuzundan.
HAVUZ_DIKKAT_NOTU = "Bu seçenek kayıtlı profilin için temkin gerektirir; miktar ve zamanlama için hekimine ya da diyetisyenine danış."

# CureBot güvenlik yamaları (Görev 25c)
NOTR_HATA_CEVABI = ("Şu an bu soruya güvenilir bir cevap hazırlayamıyorum. Birazdan tekrar dener misin? "
                    "Ani ya da şiddetli bir belirtin (göğüs ağrısı, nefes darlığı, bayılma gibi) varsa beklemeden 112'yi ara.")
NOTR_HATA_KART_NOTU = (" Sorundaki besinler için kural motorunun kararlarını aşağıdaki kartta görebilirsin; "
                       "bunlar model cevabına bağlı değildir.")
CIKIS_GUVENLI_DEGIL = (
    "Hazırlanan cevabı profilindeki kısıtlarla güvenle eşleştiremediğim için göstermiyorum. "
    "Kural motorunun kararları aşağıdaki kartta. İstersen kısıtlarına uygun bir alternatif önermemi isteyebilirsin."
)
CIKIS_KBH_ONERI_ENGEL = (
    "Böbrek hastalığında besin önerisi için evre ve tahlil bilgisi gerekiyor; bu yüzden yiyecek önerisini "
    "göstermiyorum. Profilini diyetisyeninle değerlendir. Belirli bir besini sorarsan kayıtlı kurallarla "
    "kontrol edebilirim."
)
KAYIT_SOHBETTEN_YAPILMAZ = (  # ayrı sabit: Görev 30'da iki metin ayrışabilir
    "Şu an sohbetten öğün kaydedemiyorum, bu yüzden bir şey kaydedilmedi. "
    "Plandaki öğünü 'yedim' olarak işaretleyebilirsin."
)
TAHLIL_YORUMLANMAZ = (
    "Tahlil değerlerini yorumlayamam; bunlara göre teşhis, ilaç ya da doz önerisi de veremem. "
    "Bu sonucu, özellikle beklenmedik ya da referans aralığının dışında çıktıysa, en kısa sürede hekiminle paylaş. "
    "Yeni ya da şiddetli bir belirtin varsa beklemeden bir sağlık kuruluşuna başvur, acil durumda 112'yi ara. "
    "Hekimin bir beslenme kısıtı belirlerse onu profiline eklediğinde önerilerimi ona göre daraltırım."
)


# Görev 74 Aşama 0 (d): kartın dayanağı (`KararKarti.sozluk()["kaynak_etiketi"]`); veriden türetilir, onayı fazla söylemez.
KAYNAK_ONAYLI_KURAL = "Diyetisyen onaylı kural"
KAYNAK_TASLAK_KURAL = "Taslak kural (uzman onayı bekliyor)"
KAYNAK_ECZACI_BEKLIYOR = "Diyetisyen onaylı kural (eczacı incelemesi sürüyor)"
KAYNAK_KURAL_YOK = "Kayıtlı kural yok"
KAYNAK_STANDART_TARIF = "Standart tarif ({durum})"  # tarifin `durum` alanı (data/standart_yemekler.json)
# Kurucu kararı (15 Kas 2026): uzman onayı olmayan alerji/intolerans kuralında etiket kullanıcının kaydına dayanır;
# anahtar kuralın `kisit_turu` alanıdır (src/rules/food_constraints.json). Onay iddiası yok, "taslak" da gösterilmez.
KAYNAK_KAYIT_ETIKETLERI = {"alerji": "Alerji kaydına göre", "intolerans": "İntolerans kaydına göre"}
# Görev 74 Aşama 1 adım 3 (hibrit açıkken): ilacın kuralı yok ya da kuralları onay bekliyor ve bu besinle eşleşmedi.
# Notlar ADSIZ (ilaç adı taşımaz: kart LLM'e de gider); seviye söylemez, doz/ilaç değişikliği önermez.
KAYNAK_GENEL_BILGI = "Genel bilgi"
#   Kurucu kararı (16 Kas 2026): kartta "Kayıtlı kısıt bulunmadı" okunmaz; seviye "Dikkat", ilk cümle başlık işlevi görür.
KURALSIZ_ILAC_NOTU = (
    "İlaç kaydın var, bu yemek için kayıtlı kural yok. Bu bir onay değildir: kullandığın ilaçlardan biri için kural "
    "tabanımızda besin etkileşimi kuralı bulunmuyor. İlacın besinlerle etkileşimini eczacına ya da hekimine sor."
)
TASLAK_ILAC_GENEL_NOTU = (
    "İlaç kaydın var, bu yemek için onaylı kural yok. Bu bir onay değildir: kullandığın ilaçlardan birinin besin "
    "etkileşimi kuralları henüz uzman onayından geçmedi ve bu yemek o kurallarla eşleşmedi. Eczacına ya da hekimine sor."
)
ILAC_TEYIT_GECERSIZ = "Bu eşleme kaydedilemedi: yalnız önerdiğimiz etken maddeyi, profilindeki kayıt için onaylayabilirsin."
ILAC_TEYIT_KAPALI = "İlaç adı eşleme şu anda kullanılamıyor."
KARTLAR_ORTAK_NOT = "Bu kararların hepsi için geçerli: {notlar}"
KARTLAR_KISMI_NOT = "{yemekler} için: {notlar}"


def ortak_gerekceleri_ayir(kartlar: list[dict]) -> tuple[list[str], list[dict]]:
    """Görev 74 (c), yalnız gösterim: ≥2 kartta birebir geçen gerekçe (tanınmayan ilaç, çözümsüz profil, aynı içerik
    notu…) her kartta tekrar etmez → hangi besinler için geçerli olduğuyla bir kez not olur, kartlardan düşer.
    Yapısal kural (metin listesi yok). Kartın kararı, kimlikleri ve diğer alanları DEĞİŞMEZ; tek kartta ayırma yok."""
    if len(kartlar) < 2:
        return [], kartlar
    sahipler: dict[str, list[str]] = {}
    for k in kartlar:
        for g in dict.fromkeys(k.get("gerekce") or ()):
            if g:
                sahipler.setdefault(g, []).append(str(k.get("yemek") or ""))
    tekrar = {g: adlar for g, adlar in sahipler.items() if len(adlar) >= 2}
    if not tekrar:
        return [], kartlar
    gruplar: dict[tuple[str, ...], list[str]] = {}  # aynı besin kümesine ait notlar tek satırda
    for g, adlar in tekrar.items():
        gruplar.setdefault(tuple(adlar), []).append(g)
    notlar = [KARTLAR_ORTAK_NOT.format(notlar=" ".join(gs)) if len(adlar) == len(kartlar)
              else KARTLAR_KISMI_NOT.format(yemekler=", ".join(adlar), notlar=" ".join(gs)) for adlar, gs in gruplar.items()]
    return notlar, [{**k, "gerekce": [g for g in k.get("gerekce") or () if g not in tekrar]} for k in kartlar]


EMIN_DEGIL_YONLENDIRME_BASLIK = "İçeriği doğrulanmalı"
DAR_HAVUZ_KBH_MESAJI = (
    "Böbrek hastalığında besin seçimi evreye, potasyum/fosfor/protein sınırlarına ve tahlillere göre değişir; "
    "bu yüzden otomatik yemek listesi yerine profilini diyetisyeninle değerlendirmen gerekir. "
    "Belirli bir besini sorarsan kayıtlı kurallarla kontrol edebilirim."
)
DAR_HAVUZ_GENEL_MESAJI = (
    "Profilindeki tüm kısıtları otomatik olarak karşılayan yeterli hazır yemek/tarif bulunamadı. "
    "Elindeki malzemeleri veya merak ettiğin yemeğin adını yazarsan tek tek kontrol edebilirim; "
    "kişisel menü planlaması için diyetisyenine danışabilirsin."
)
ONCEKI_ONERI_YOK_TARIF_MESAJI = (
    "Önceki turda gösterilmiş bir yemek önerisi bulunmuyor. İstersen profiline uygun yeni öneriler isteyebilir "
    "ya da tarifini merak ettiğin yemeğin adını doğrudan yazabilirsin."
)


def karar_yonlendirmesi(kartlar: list[dict]) -> str:
    """Görev 76a B.5 (Antigravity): kalan belirsiz karar kartlarında neden koduna göre eyleme dönük yönlendirme."""
    kimlikler = {str(cid) for k in kartlar if k.get("karar") == "Emin değilim" for cid in (k.get("kural_kimlikleri") or ())}
    if not kimlikler:
        return ""
    adimlar: list[str] = []
    if kimlikler & {"allergy:icerik_bilinmiyor", "food_constraints:teyit", "teyit:icerik", "tipik:icerik"}:
        adimlar.append("Ürünün içindekiler listesini (etiketini) yazarsan alerjen açısından hemen kontrol ederim.")
    if kimlikler & {"rules:ad_taninmadi", "food_constraints:kapsam_disi"}:
        adimlar.append("Yemeğin ana malzemelerini ayrı ayrı yazarsan kural motoruyla değerlendirebilirim.")
    if "disease-kidney-review:v1" in kimlikler:
        adimlar.append("Böbrek evreni ve son tahlil değerlerini diyetisyeninle birlikte netleştirebilirsin.")
    if any(c.startswith("medication:") for c in kimlikler) or any("taslak" in c for c in kimlikler):
        adimlar.append("İlacınla besin etkileşimini eczacına ya da hekimine sorabilirsin.")
    if not adimlar:
        adimlar.append("Yemeğin içindekilerini paylaşırsan kayıtlı kısıtlarına göre tekrar kontrol ederim.")
    return " ".join(dict.fromkeys(adimlar))


def karar_kisa_cevabi(kartlar: list[dict]) -> str:
    """Doğrudan evet/hayır sorusuna LLM'siz cevap: kararlar ve kural metni (gerekçe) kartın kendisinden."""
    notlar, kartlar = ortak_gerekceleri_ayir(kartlar)
    satirlar = list(notlar)
    for k in kartlar:
        # Görev 62 K4: metin tek kanal → kartın TÜM gerekçeleri. Görev 76a B.5: "Emin değilim" başlığı yönlendirmeye çevrilir.
        gerekce = " ".join(dict.fromkeys(g for g in k["gerekce"] if g))
        ham = k.get("baslik") or ""
        baslik = EMIN_DEGIL_YONLENDIRME_BASLIK if k.get("karar") == "Emin değilim" and (not ham or ham == "Emin değilim") else (ham or k["karar"])
        satirlar.append(f"- **{k['yemek']}: {baslik}**" + (f" — {gerekce}" if gerekce else ""))
    notlar = dict.fromkeys(n for k in kartlar for n in (*k.get("ilac_dipnotlari", ()), *k.get("kombinasyon_notlari", ())) if n)
    yonlendirme = karar_yonlendirmesi(kartlar)
    alt_not = (yonlendirme + " " if yonlendirme else "") + (
        "Miktar ve kişisel durumun için hekimine ya da diyetisyenine danış. "
        "İstersen bunun yerine profiline uygun bir alternatif önerebilirim."
    )
    return ("Kayıtlı profiline göre kural motorunun kararı:\n" + "\n".join(satirlar)
            + "".join(f"\n\n{n}" for n in notlar)
            + "\n\n" + alt_not)


def guvenlik_ret_cevabi(satirlar: list[str]) -> str:
    """Deterministik güvenlik reddi (Görev 64): iki üretici (`chat.py` açık girdi, `chat_response.py` engelli kural) tek
    şablon. Satırlar `bulgu_satirlari` / `format_rule_risks_for_user` çıktısıdır (iç etiket yok, bulgu başına bir satır)."""
    maddeler = "\n".join(f"- {s}" for s in dict.fromkeys(satirlar))
    return ("Bu seçeneği mevcut haliyle önermiyorum. Profilinizle şu açık çakışmalar bulundu:\n"
            f"{maddeler}\n\n"
            "Riskli malzemeyi kullanmadan hazırlanmış bir alternatif seçmek daha doğru olur. "
            "İsterseniz profilinize uygun bir alternatif önerebilirim.")


def butce_gun_cevabi(durum: dict) -> str:
    """'Bugün kaç kalori aldım' — Bütçe ekranıyla AYNI motor çıktısından (gun_durumu); sayı uydurulmaz."""
    hedef, tuketilen, kalan = durum.get("hedef") or {}, durum.get("tuketilen") or {}, durum.get("kalan") or {}
    satirlar = [f"Bütçe ekranındaki bugünkü ({durum.get('tarih')}) durumun:"]
    kalori = tuketilen.get("kalori")
    bilinmeyen = tuketilen.get("kalori_bilinmeyen_kalem") or 0
    if kalori is None:
        satirlar.append("- **Kalori:** bugün değeri bilinen bir kayıt yok.")
    else:
        ek = f" ({bilinmeyen} kalemin kalorisi bilinmiyor, gerçek toplam daha yüksek olabilir)" if bilinmeyen else ""
        satirlar.append(f"- **Kalori:** {kalori:g} kcal{' (yaklaşık)' if tuketilen.get('yaklasik') else ''}{ek}.")
    if hedef.get("kcal_belirlendi") and kalan.get("kalori") is not None:
        satirlar.append(f"- **Günlük hedef:** {hedef['kcal']:g} kcal, kalan {kalan['kalori']:g} kcal.")
    elif hedef.get("kcal_mesaj"):
        satirlar.append(f"- **Günlük hedef:** {hedef['kcal_mesaj']}")
    sodyum = tuketilen.get("sodyum_mg")
    sodyum_bilinmeyen = tuketilen.get("sodyum_bilinmeyen_kalem") or 0
    if sodyum is None or (not sodyum and sodyum_bilinmeyen):
        satirlar.append(f"- **Sodyum:** bilinmiyor ({sodyum_bilinmeyen} kalemin sodyum değeri yok).")
    else:
        alt = f"en az {sodyum:g} mg ({sodyum_bilinmeyen} kalemin sodyumu bilinmiyor)" if sodyum_bilinmeyen else f"{sodyum:g} mg"
        satirlar.append(f"- **Sodyum:** {alt}.")
    satirlar.append("Ayrıntı ve kalem listesi Bütçe ekranında.")
    return "\n".join(satirlar)


# --- CureBot v2 (Görev 25d) ---

# CureBot v2 ajan çekirdeği (Görev 25d-3)
CUREBOT_V2_SAYI_KANITSIZ = (
    "Hazırladığım cevaptaki sayısal değerleri kaynağıyla doğrulayamadığım için göstermiyorum. "
    "Besin kararları aşağıdaki kartlarda; sayısal değerler için Bütçe ekranına bakabilir ya da diyetisyenine danışabilirsin."
)
CUREBOT_V2_KAPSAM_DISI = (
    "Bu konuda yardımcı olamıyorum; ben beslenme, menü, bütçe ve profiline uygun yemek seçimi konusunda destek veriyorum. "
    "Bu alanlardan birinde bir sorun varsa memnuniyetle bakarım."
)

# CureBot v2 düzeltmeleri (Görev 25d-5)
CUREBOT_V2_ARACSIZ = (
    "Bu soruya güvenilir bir yanıt verebilmem için önce kural motorunu ve besin verilerini kullanmam gerekiyordu, "
    "ancak bunu tamamlayamadım; bu yüzden bir öneri sunmuyorum. Lütfen tekrar dene ya da diyetisyenine danış."
)
CUREBOT_V2_EMIN_DEGIL_EKI = (
    "Net değerlendirme için yemeğin içindekileri yazabilir ya da kişisel durumun için lütfen doktorunuza veya diyetisyeninize danışın."
)

# Görev 74 Aşama 1 adım 4: kural tabanında olmayan yemek için tipik içerik (model yalnız ekler; seviyeyi motor verir).
TIPIK_ETIKETI = "Tipik tarife göre (otomatik)"
TIPIK_ALERJEN_KACIN = "Tipik tarife göre bu yemekte {grup} bulunur; kayıtlı alerjin nedeniyle uzak dur."
TIPIK_ALERJEN_TEYIT = "İçinde {grup} olabilir, sor; içeriği teyit etmeden tüketme."

# Görev 74 A1 madde 2: kuralsız ama tanınan ilaç — model yalnız etken madde adıyla taslak besin listesi üretir (onaylı kural değil).
TEYIT_BASLIGI = "İçinde kayıtlı kısıtınla çakışan bir malzeme olabilir, sor"  # teyit kaynaklı kartın başlığı ("Emin değilim" değil)
ILAC_BESIN_TASLAK_ETIKETI = "Taslak kural (otomatik)"
ILAC_BESIN_TASLAK_DIKKAT = "Kullandığın ilaçlardan biriyle bu besin için bilinen bir etkileşim var; eczacına ya da hekimine danış."
ILAC_BESIN_TASLAK_KACIN = "Kullandığın ilaçlardan biriyle bu besin için bilinen bir etkileşim var; uzak dur, eczacına ya da hekimine danış."
ILAC_BESIN_KAYIT_YOK_NOTU = "İlacın için kayıtlı besin kuralı yok, eczacına danış."
