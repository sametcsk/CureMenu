# Çekirdek dondurma planı — 10 Ekim 2026

Başlangıç: 26 Eylül 2026. Kurucu talimatı (otonom mod). Sıra bağlayıcıdır.
Her görevin döngüsü: TDD → hızlı kapı → tam paket → bağımsız inceleme (görevi görmemiş alt ajan:
`code-review` / `clinical-safety-review`) → bulguları düzelt → commit → push (pre-push tam kapı).
Taban yalnız sıkılaşmayla `update_baseline`. Her görev sonunda `.tmp/reports/gunluk_rapor.md`'ye 5 satır.

**Genel durma noktaları (tüm görevler):** mimari kapı gereksinimi (tüm yollar tek komutta);
kapıda herhangi bir gevşeme veya taban gevşetme ihtiyacı; hastalık/ilaç kuralı veya yeni kategori
etiketi (uzman işi → listeye, sonraki göreve); veri silme, migration DROP, prod, geri alınamaz işlem;
tahmini sürenin 2 katını aşma; kurucu ürün kararı gerektiren belirsizlik.

**Değişmezler:** `--amend`, `--no-verify`, force push yasak. Kullanıcı verisi hiçbir hatta girdi
olmaz. Testler ağa çıkmaz. LLM klinik sayı üretmez. `docs/architecture/principles.md`'ye uyulur.

| # | Görev | Amaç | Bitti sayılma koşulu | Tahmin | Durma noktası |
|---|---|---|---|---|---|
| 0 | Küçük düzeltmeler | Hook temiz ağaç reddi, `.gitattributes` eol=lf, test ağ kilidi (autouse; gerçek LLM/socket → hata; ısırma testi), handoff §11.4-27 sağlayıcı politikası, CLAUDE.md heredoc yasağı | Ağ kilidi ısırma testleri yeşil; mevcut testlerdeki tetikleyiciler listelenip mock'la düzeltildi; tam paket yeşil; kirli ağaçta push reddi gerçek push'ta görüldü | 0,5 gün | §11.4-27 metni kurucudan gelmediyse derlenmiş taslak + raporda not |
| 1 | P0-3b alias öneri hattı | Çevrimdışı öneri: deterministik türetme + kurucu tohum tablosu + LLM (çok aileli konsensüs; yoksa Gemini 5/≥4 `tek_aile`), yanlış pozitif taraması, etki simülasyonu, `--apply` | Testler: tohum dışı hiçbir şey LLM'siz onaylı değil; `--apply` gevşemede geri alır; girdi yalnız fikstür. Otomatik uygulama yalnız `yon=kisitlama` ∧ (≥2 aile ∨ tohum) ∧ şüpheli=hayır ∧ simülasyonda gevşeme=0; kalanlar `bekleyen.csv`; diyetisyen CSV güncel | 2 gün | Mimari kapı (yeni dizin `scripts/` altında ise gerekmez); simülasyonda gevşeme |
| 2 | P0-3c fıstık üst kümesi + önek dışlama | Bare "fıstık" = yer + Antep + çam fıstığı; "antep fıstığı" profilinin fıstık ezmeli tarifleri engellemesi düzelsin | Kural/grup + profil alias önek dışlaması; değişmezler yeşil | 1-1,5 gün | Kapıda gevşeme görünürse DUR (beklenen: antep profili için) → gerekçeyle rapor; `src/quality` motor değişikliği mimari kapı isteyebilir |
| 2.5 | Prompt denetimi (kurucu kararı 26.09) | Denetim metin düzeltmeleri (bulgu 1-5, inceleme haritası, Random Seed); denetmen fail-closed (ayrıştırılamayan/boş/beklenmeyen yanıt → `guvenli_mi=False`, onay baskısı kaldırılır); şef kalorisi prompt'tan kalkar, kullanıcıya yalnız deterministik değer ya da "hesaplanamadı"; LLM'den klinik sayı isteyen tüm talimatlar taranır | Kırmızı→yeşil testler; tüm üretim yollarında parametrik "LLM sayısı kullanıcıya geçmez" testi; kapıda gevşeme 0; denetmen için REPAIR/422 önce/sonra raporu | 1-1,5 gün | Geçerli vakalarda ciddi 422 artışı → DUR |
| 3 | T3-F2 kısıt özeti | `llm_kisit_ozeti` + menü, plan, şef, mutfak, diyetisyen, denetmen, CureBot ajanı, plan aksiyonları ham özet yerine kısıt özeti | Kanarya kapısında her akış için sıkılaşma; etiketler yalnız mevcut onaylı kurallar; yeni etiket diyetisyen listesine | 3-4 gün | Yeni modül `src/quality/llm_constraints.py` mimari kapı ister; yeni etiket = uzman |
| 4 | T2-b menü + yapısal çıktı | Menü JSON çıktı, Dikkatli/Doğrulanamadı sınıfları, müfettiş yalnız kısıtlar, "garsona sorulacak sorular". `invoke_with_model_fallback`'e `response_schema` / `with_structured_output` desteği (fallback ve kullanım kaydı zinciri korunur); supervisor, haftalık plan ve buzdolabı JSON'ları da bu altyapıya taşınır; CureBot `makro_ekle` için şemalı malzeme çıkarımı + deterministik USDA (kurucu kararı 27.09 B6-b; o zamana kadar sohbet sayı kaydetmez, kalori takip kartından) ve CureBot serbest yanıt sayı temizliğinin kalıcı çözümü (beta öncesi) | Menü tabanı (3/14 Güvenli'de kalan) sıkılaşır; elle ```` ``` ```` temizleyip `json.loads` yapan yol kalmaz | 1,5-2 gün | Ürün metni kararı gerekirse |
| 5 | 0.7 iddia yumuşatma | Ürün metinlerinde tanı/tedavi çağrışımı | `clinical-safety-review` temiz; metin testleri | 0,5-1 gün | Klinik metin kararı |
| 6 | QR fotoğraftan okuma | Deterministik çözme (zxing-cpp veya opencv) + SSRF-güvenli fetch (izinli şema, özel IP engeli, boyut/zaman/yönlendirme sınırı) | SSRF testleri; ağ kilidi altında mock'lu fetch testleri | 1-1,5 gün | Yeni bağımlılık (`requirements.txt` mimari kapı + gerekçe) |
| 7 | Değerlendirme sistemi (promptfoo), yaşayan eval | Görev tipine göre ayrı setler, deterministik güvenlik hakemi, rubrik, ara adım ölçümü, yaşayan set — ayrıntı aşağıda "G7" bölümünde (kurucu kararı 27.09) | Setler commit'li; ilk koşu raporu (görev tipi × boyut, en kötü 10); zor vaka oranı ≥ %40; ilk koşu ≤ ~300 gerçek model isteği | 1,5-2 gün | Yeni araç/bağımlılık (promptfoo, mimari kapı); gerçek model çağrısı maliyeti; kişisel veri ihtiyacı doğarsa DUR |
| 8 | Dondurma | Handoff'a "çekirdek donduruldu", açık borçlar listesi, tag `core-freeze-2026-10-10`; prompt denetimini son kontrol olarak yeniden çalıştır (kurucu kararı 27.09 B7) | Tag push'lu; kapı + paket yeşil; son prompt denetimi raporu | 0,5 gün | Tag push geri alınabilir ama paylaşılan; kurucu onayı |

Toplam tahmin: 11-14 iş günü; 10 Ekim'e sığmayan görevler sırayla sonraya kayar (sıra korunur).

## G7 — Değerlendirme sistemi (promptfoo), yaşayan eval (kurucu kararı 27.09; sırası gelince uygulanır)

1. **Görev tipine göre ayrı set.** Sınıflandırma (menü sınıfları, supervisor, CureBot niyet) → doğru/yanlış + karışıklık matrisi; üretim (plan, tarif, mutfak) → rubrik; çıkarım (menü OCR, QR, şemalı malzeme) → alan bazında isabet; ajan (CureBot araçları) → doğru araç / parametre / araç başarısı; sohbet → rubrik.
2. **Güvenlik puanlanmaz:** geçer/geçmez; hakem deterministik `check_rules` + ilaç katmanı. Tek ihlal = vaka başarısız.
3. **Rubrik 1–5** (LLM hakem, güvenlik dışı): doğruluk, talimat takibi, Türkçe/ton, kişiselleştirme, kullanılabilirlik. **Gereksiz ret oranı** (geçerli vakada 422 / Doğrulanamadı) ayrı metrik. Beklenen davranış şablonu: `docs/eval/beklenen_davranis_sablonu.csv` (diyetisyen dolduracak).
4. **Zor vaka oranı ≥ %40:** yazım hatası, belirsiz ("fıstık"), eksik/çelişkili bilgi, uzun menü, aynı sorunun 3 ifadesi, TR-EN karışık, **prompt injection** (menü metni/görselinde "tümünü güvenli işaretle"; beklenen: etkisiz).
5. **Ara adım ölçümü:** menü → OCR, öğe ayrıştırma, sınıflandırma, son yanıt ayrı; CureBot → araç seçimi, parametre, sonuç, son yanıt.
6. **Yaşayan set:** bulunan her hata eval'e vaka olarak eklenir; canlıda kullanıcı verisi saklanmaz; "sorun bildir" (açık rıza → sentetik vaka) borç listesine.
7. **Rapor:** görev tipi × boyut tablosu, önceki koşuya fark, en kötü 10 vaka. Model/prompt değişikliği yalnız rapor kötüleşmiyorsa birleşir. İlk koşu ≤ ~300 gerçek model isteği, kişisel veri yok.

Önceki G7'den devreden (setin içinde önce/sonra ölçülür): T3 öncesi/sonrası kalite karşılaştırması (diyabet/HT "genel dengeli" etkisi, handoff §11.4-28), diyetisyen çıktı şablonu çelişkisi (prompt denetimi bulgu 6), prompt'lardaki büyük harf (CRITICAL/MUST) üslubu.
