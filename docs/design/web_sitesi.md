# Mimari Karar: Herkese Açık Tanıtım/Landing Sitesi (CureMenu Web)

> **Durum:** Tasarım aşaması — kod yazılmadı. `mentor-architect` kuralı gereği Kurucu onayı bekleniyor. Kurucu kararı 27.09: kararlar (repo, alan adı, barındırma, analitik) bekliyor; kod yazılmaz.
> **Bu belgenin konumu:** `docs/design/web_sitesi.md` (ilk sürümü `web/TASARIM.md`, dal worktree-agent-a529ad8dc72da9dca, fcc1e4e). Belgenin kendisi `healmenu` reposunda duruyor, ama önerilen **uygulama konumu** aşağıda §5 ve §6'da gerekçelendirildiği gibi **`curemenu-frontend` reposundaki `apps/marketing`**'dir — bu dosya yalnız tasarım kaydıdır, nihai kod konumu değil.

---

### 1. Varsayımlar

- Ürün henüz **launch öncesi / beta** aşamasında; sitenin ilk görevi çekiş toplamak, doğrulama ve B2B lead'i (diyetisyenler) toplamaktır — yüksek trafik yok.
- `curemenu-frontend` reposu zaten var, tek commit (`fdfd9c6`), **bilinçli olarak boş** bir pnpm monorepo iskeleti: `apps/marketing` (Next.js), `apps/app` (Expo), `packages/design-tokens` (Tailwind + NativeWind tek kaynak, kanıtlanmış), `packages/api-client` (boş placeholder). Bkz. `handoff_context.md` §9.2.
- `handoff_context.md` §9.2, `apps/marketing`'i açıkça "tanıtım sitesi + diyetisyen abonelik/kayıt (B2B giriş kapısı)" olarak tanımlıyor — yani bu görevin kapsamı zaten bir slot olarak ayrılmış.
- Ödeme **yalnızca iyzico sandbox** modunda kurulacak; gerçek para akışı bu aşamada yok, Kurucu onayı olmadan production anahtarına geçilmeyecek.
- Site **sıfır-PHI** yüzeyde kalacak: sağlık verisi (alerji, hastalık, laboratuvar) toplayan hiçbir form içermeyecek. Bu tür veri toplama zaten backend'de, kimlik doğrulamalı, KVKK rıza kapılı ekranlarda yapılıyor (`src/routers/dietitians.py`, mevcut).
- Diyetisyen kayıt/diploma yükleme **akışının kendisi** (backend uçları, `dietitians.py`, 394 satır) zaten canlı; bu tasarımın kapsamı yalnızca pazarlama sitesinin bu akışa **yönlendirme** yapmasıdır — akışı yeniden inşa etmek değil.
- Alan adı (domain) seçimi ve barındırma sağlayıcısının nihai onayı bir Kurucu kararıdır; bu belge seçenekleri listeler, karar vermez.
- Bu görev **sadece tasarım**; onay gelmeden `curemenu-frontend`'de veya `healmenu`'de hiçbir dosya oluşturulmuyor/değiştirilmiyor.

### 2. Yük Tahmini

| Metrik | Tahmin (ilk 6 ay, launch-öncesi/beta) |
|---|---|
| Aylık ziyaretçi | ~500–3.000 (organik + sosyal, reklam yok) |
| Diyetisyen lead formu | <50/ay |
| Sandbox ödeme denemesi | Düşük onlarca (iç test + demo), **gerçek işlem yok** |
| Statik sayfa sayısı | ~10–12 (ana sayfa, diyetisyen, fiyatlandırma, uygulama, KVKK metinleri x3, iletişim) |
| Sunucu tarafı çağrı | Yalnızca 2 Route Handler: ödeme başlatma + webhook — saatte tek haneli rakam |
| Depolama büyümesi | Neredeyse sıfır (statik içerik + birkaç MDX/JSON dosyası); veritabanı yok |
| Aylık altyapı maliyeti | Ücretsiz katman yeterli (Vercel Hobby / Cloudflare Pages Free) — bu ölçekte pratik olarak $0 |
| LLM çağrısı | **Yok.** Site üzerinde hiçbir üretken model çağrısı planlanmıyor (bkz. §8, kasıtlı eleme). |

### 3. Diyagram

**3.1 Bileşen / modül yerleşimi**

```mermaid
flowchart TD
    subgraph curemenu_frontend["curemenu-frontend (ayrı repo, mevcut pnpm monorepo)"]
        DT["packages/design-tokens\n(mevcut, tek kaynak)"]
        subgraph marketing["apps/marketing (Next.js App Router) — YENİ İÇERİK"]
            PAGES["Statik sayfalar (SSG/ISR):\n/ (tanıtım)\n/diyetisyenler\n/fiyatlandirma\n/uygulama\n/kvkk/*"]
            PAY_INIT["Route Handler:\n/api/odeme/baslat"]
            PAY_HOOK["Route Handler:\n/api/odeme/webhook"]
        end
        marketing --> DT
    end

    subgraph external["Üçüncü taraf"]
        IYZ["iyzico Sandbox\n(hosted checkout form)"]
        ANALYTICS["Cookiesiz analytics\n(ör. Plausible/self-host)"]
    end

    subgraph healmenu["healmenu (bu repo) — DEĞİŞMİYOR"]
        DIETAPI["src/routers/dietitians.py\n(mevcut B2B kayıt/diploma uçları)"]
    end

    USER["Ziyaretçi tarayıcısı"] --> PAGES
    PAGES -- "Diyetisyen misiniz? CTA" --> DIETAPI
    PAGES -- "Ödeme başlat" --> PAY_INIT
    PAY_INIT -- "sunucu-taraflı, secret env" --> IYZ
    IYZ -- "kullanıcıyı hosted checkout'a yönlendirir" --> USER
    IYZ -- "webhook (imzalı)" --> PAY_HOOK
    PAY_HOOK -- "imza doğrula + idempotency" --> STORE["Sipariş kaydı\n(MVP: sandbox log / KV — kalıcı entegrasyon\nayrı bir mentor-architect kararı)"]
    PAGES -.-> ANALYTICS

    style marketing fill:#eef,stroke:#33f
    style healmenu fill:#eee,stroke:#999
```

**3.2 Ödeme akışı (sandbox)**

```mermaid
sequenceDiagram
    participant U as Kullanıcı (tarayıcı)
    participant M as apps/marketing (Next.js Route Handler)
    participant IYZ as iyzico Sandbox
    participant S as Sipariş kaydı (MVP: KV/log)

    U->>M: POST /api/odeme/baslat (plan seçimi)
    M->>M: Secret key .env'den okunur (client'a asla gönderilmez)
    M->>IYZ: Checkout Form init isteği (server-to-server)
    IYZ-->>M: checkoutFormContent / paymentPageUrl
    M-->>U: iyzico hosted sayfasına yönlendir
    Note over U,IYZ: Kart verisi doğrudan iyzico'da girilir.<br/>Kart bilgisi hiçbir zaman bizim sunucumuza gelmez.
    U->>IYZ: Kart bilgisiyle ödemeyi tamamlar
    IYZ->>M: POST /api/odeme/webhook (imzalı callback)
    M->>M: İmza/hash doğrulama (iyzico secret ile HMAC)
    alt imza geçersiz
        M-->>IYZ: 4xx, işlem reddedilir, kayıt yok
    else imza geçerli
        M->>S: conversationId ile idempotent yaz (varsa no-op)
        M-->>IYZ: 200 OK
    end
```

### 4. Neden Bu Mimari

Site, ürünün **ilk temas yüzeyi** — ama klinik karar destek çekirdeğiyle hiçbir ortak kod yolu paylaşmıyor. Bu nedenle tasarımın ana ekseni şu: *işi zaten var olan doğru yere koy, yeni bir yüzey icat etme.*

- **`apps/marketing` zaten bunun için ayrılmış bir slot.** `curemenu-frontend`'in README'si "bilinçli olarak boş iskelet" diyor ve `handoff_context.md` bu paketi net biçimde "tanıtım sitesi + B2B giriş kapısı" olarak tanımlamış. Sıfırdan bir konum icat etmek yerine, zaten kanıtlanmış (tek-kaynak token testiyle doğrulanmış) bir workspace'e içerik eklemek, iki paralel Tailwind/Node/pnpm kurulumunun senkronize kalma yükünü ortadan kaldırıyor.
- **Next.js hybrid (statik + Route Handler), tam statik export değil.** Sayfaların çoğu (`/`, `/diyetisyenler`, `/fiyatlandirma`, `/uygulama`, KVKK metinleri) SSG/ISR ile önbelleklenebilir — hız ve maliyet için ideal. Ama ödeme başlatma iyzico secret key'ini tutan bir sunucu bağlamı gerektiriyor; `next export` ile bu mümkün değil. Route Handler'lar bu ihtiyacı, ayrı bir backend servisi kurmadan, aynı deploy içinde karşılıyor.
- **Kart verisi hiç bizim sunucumuza uğramıyor.** iyzico'nun hosted Checkout Form'u kullanılıyor; PCI-DSS kapsamı iyzico'da kalıyor. Bizim tarafımızda sadece init isteği ve webhook doğrulaması var — bu da "no casual dependencies" ve minimalizm ilkesiyle uyumlu (kendi ödeme formumuzu yazıp güvenlik yüzeyini büyütmüyoruz).
- **Sıfır-PHI ilkesi sitenin tasarımına baştan gömülü.** Diyetisyen lead formu yalnızca mesleki kimlik bilgisi (ad, e-posta, diploma no) topluyor; hiçbir sağlık/alerji/hastalık alanı yok. Bu, backend'deki zero-PHI telemetri disiplininin ön-yüzdeki doğal uzantısı.
- **Analytics cookiesiz veya rıza-kapılı.** KVKK çerez politikası placeholder metinleriyle birlikte, varsayılan olarak cookiesiz/ilk-taraf analytics (ör. Plausible tarzı) öneriliyor — çerez onay banner'ı karmaşıklığı ve olası KVKK açık rıza ihlali riskini baştan eleyerek.

### 5. Elenen Alternatifler

| Alternatif | Neden elendi |
|---|---|
| **`healmenu` reposunda bağımsız `web/` (bu görevin dosya yazma izniyle aynı yer)** | `handoff_context.md` §9 zaten "İki Repo" kuralını net çizmiş: `frontend/` (Faz 1, Python backend reposunda, dondurulmuş) ve tüm Faz 2 yüzeyleri `curemenu-frontend`'de. Burada ikinci bir Next.js/Tailwind/pnpm kurulumu açmak, `packages/design-tokens`'ın tek-kaynak vaadini kırar (kanıtlanmış tek-kaynak testi artık iki yerde bakım ister), Node araç zincirini (Node 24, pnpm 12.5.1, üç `pnpm overrides`) ikinci kez senkronize tutmayı gerektirir ve backend reposunun CI/test disiplinini (safety gate, pytest) alakasız bir frontend build'iyle kirletir. **Elendi** — bu yüzden bu TASARIM.md dosyası `web/`'de duruyor ama önerilen kod hedefi `curemenu-frontend/apps/marketing`. |
| **Astro / Hugo / düz statik HTML (Next.js dışı bir SSG)** | `curemenu-frontend`'de zaten "tek dil: TypeScript" kararı verilmiş ve kanıtlanmış (`handoff_context.md` §9.2, Flutter ve ayrı native'in elenme gerekçesiyle aynı mantık). Astro/Hugo, `packages/design-tokens`'ı (Tailwind+NativeWind tek kaynağı) paylaşamaz, ayrı bir şablon dili/derleme zinciri getirir. Ayrıca ödeme Route Handler'ı için ek bir Node/serverless katmanı bindirmek gerekir — Next.js'in zaten verdiği şeyi ikinci kez inşa etmek olur. **Elendi.** |
| **Tam statik export (`next export`) + ödeme için ayrı bir mikroservis** | Ödeme init + webhook doğrulaması sunucu tarafı secret ve imza kontrolü gerektirir; statik export bunu barındıramaz. Ayrı bir mikroservis kurmak, solo-founder için ekstra deploy hedefi, ekstra secret yönetimi ve ekstra hata yüzeyi demek — kazanç yok, sadece karmaşıklık. **Elendi.** |
| **Headless CMS (Contentful/Sanity vb.) ile içerik yönetimi** | Bu ölçekte (~10 statik sayfa, düşük değişim sıklığı) bir CMS aboneliği ve admin yüzeyi eklemek karpathy-minimalism'in "casual dependency" yasağına girer. İçerik MDX/JSON olarak repo içinde, PR ile değişir — versiyon kontrolü ve review zaten bunu karşılıyor. **Elendi**, ileride pazarlama ekibi büyürse yeniden değerlendirilebilir. |
| **Sitede bir AI/LLM sohbet widget'ı (canlı destek, "bana ne önerirsin" botu)** | Kimlik doğrulaması olmayan, halka açık bir yüzeyde LLM çağrısı çalıştırmak; (a) zero-PHI disiplinini kimliksiz ziyaretçiler için garanti etmeyi zorlaştırır, (b) fail-closed GENERATE→CHECK→REPAIR mimarisinin tamamen dışında, kontrolsüz bir üretken yüzey açar, (c) bu görevin "decision support, tanı değil" ilkesiyle çelişme riskini pazarlama metnine taşır. **Elendi** — istenirse ayrı bir `clinical-safety-review` + `mentor-architect` turu gerektirir. |

### 6. Dezavantajlar (Ne pahasına)

- **`curemenu-frontend`'e bağımlılık.** Bu repo (`healmenu`) içinden kod yazamıyoruz; gerçek uygulama ayrı bir repoda, ayrı bir onay/deploy döngüsünde ilerleyecek — iki repo arasında senkron tutma (özellikle diyetisyen kayıt CTA'sının backend endpoint sözleşmesiyle uyumu) manuel disiplin gerektirir.
- **`packages/api-client` hâlâ boş placeholder.** Pazarlama sitesi backend'e doğrudan API çağrısı yapmıyor (sadece link/redirect), ama ödeme sonrası "aboneliği hesaba işleme" gibi bir sonraki adım geldiğinde bu boşluk (backend sözleşmesi) doldurulmalı — bu TASARIM kapsamı dışında, ayrı bir mentor-architect kararı.
- **Sandbox-ötesi kalıcılık yok.** Webhook'un yazdığı "sipariş kaydı" MVP'de kalıcı bir veritabanı değil (KV/log) — gerçek ödeme/production'a geçişte bu, healmenu'de yeni bir tablo (migration pariteli) gerektirecek; bilinçli olarak şimdi ertelendi.
- **İki repo = iki CI/deploy pipeline.** Solo founder için ekstra operasyonel yüzey (iki yerde secret yönetimi, iki yerde bağımlılık güncelleme takibi).
- **Cookiesiz analytics, GA4'e göre daha az segmentasyon/imkân sunar.** KVKK/consent basitliği için bilinçli bir ödün.
- **Barındırma ve alan adı seçimi bu belgede karara bağlanmadı** (aşağıda açık soru) — bu, uygulamaya geçişte ek bir onay turu gerektirecek.

### 7. Etkilenecek Dosyalar

**Bu görevde (onay öncesi, sadece tasarım):**
- `docs/design/web_sitesi.md` — bu belge (yeni).

**Onay sonrası, ayrı bir oturumda / ayrı bir repoda (bu worktree'nin kapsamı dışında):**
- `curemenu-frontend/apps/marketing/**` — sayfa ve bileşenler (yeni içerik; iskelet zaten var).
- `curemenu-frontend/apps/marketing/app/api/odeme/baslat/route.ts`, `.../webhook/route.ts` — yeni Route Handler'lar.
- `curemenu-frontend/packages/design-tokens` — **değiştirilmez**, sadece tüketilir.
- `curemenu-frontend/README.md` — iskeletin artık "bilinçli boş" olmadığını not düşmek için güncellenir.
- `curemenu-frontend/.env.example` (veya eşdeğeri) — iyzico sandbox anahtar adları (değerler değil) için.
- **`healmenu` reposunda hiçbir dosya değişmez** bu tasarımın MVP kapsamında (yalnızca mevcut `src/routers/dietitians.py` uçlarına **link veriliyor**, yeni endpoint açılmıyor). Kalıcı sipariş/abonelik entegrasyonu istenirse, o zaman `src/database.py` (`_ensure_db()`) + `alembic/versions/` migration pariteli yeni bir tablo gerekir — **bu ayrı bir mentor-architect turu.**

### 8. Güvenlik Etkisi

- **Altı gıda-güvenliği değişmezi:** Etkilenmiyor. Site hiçbir alerji/hastalık/kısıt verisi işlemiyor, `resolve_food_constraints` yoluna hiç girmiyor.
- **Sıfır-PHI telemetri:** Doğrudan etkileniyor — olumlu yönde güçlendiriliyor. Site tasarımı gereği hiçbir sağlık verisi formu yok; diyetisyen lead formu yalnızca mesleki kimlik alanları içeriyor. Analytics cookiesiz veya rıza-kapılı; hiçbir PHI alanı analytics'e gönderilmiyor.
- **Fail-closed üretim (GENERATE→CHECK→REPAIR→422):** Etkilenmiyor — sitede hiçbir LLM/üretken çağrı yok (bilinçli eleme, §5 son satır).
- **Ödeme güvenliği (yeni yüzey):**
  - Webhook imza doğrulaması zorunlu; imzasız/geçersiz istek reddedilir (4xx), hiçbir yan etki tetiklenmez.
  - Idempotency: `conversationId`/`paymentId` anahtarıyla tekrarlanan webhook çağrıları no-op olur (çift ödeme kaydı/çift e-posta önlenir).
  - Kart verisi hiçbir zaman bizim sunucumuza gelmiyor (iyzico hosted Checkout Form).
  - Sırlar yalnızca sunucu ortam değişkenlerinde/host secret store'da (Vercel/Cloudflare env); client bundle'a asla gömülmüyor, `.env` repoya girmiyor (`secret_env_guard.py` hook'u zaten healmenu tarafında bu deseni koruyor; `curemenu-frontend` tarafında eşdeğer bir `.gitignore`/secret disiplini kurulmalı).
  - Sandbox-only: production anahtarına geçiş, ayrı ve açık bir Kurucu onayı gerektirir.
- **KVKK:** Aydınlatma metni, açık rıza ve çerez politikası sayfaları **placeholder** olarak eklenecek ve her biri "hukuki incelemeye muhtaç" etiketiyle işaretlenecek. Barındırma yurt dışında olursa (Vercel/Cloudflare gibi), aydınlatma metninde "yurt dışına veri aktarımı" bildirimi zorunlu.
- **Klinik içerik/copy riski:** "tedavi eder", "iyileştirir", klinik garanti anlamına gelen "güvenli" gibi ifadeler yasak. Örnek:

  | Yasak (tanı/tedavi çağrışımlı) | Önerilen (decision support çerçevesi) |
  |---|---|
  | "Alerjinizi tedavi eder" | "Alerji bilginize göre menü seçeneklerini filtreler" |
  | "Çölyak hastalığınızı iyileştirir" | "Glutensiz tarif havuzunda karar desteği sağlar" |
  | "%100 güvenli tarifler" (klinik garanti) | "Belirttiğiniz kısıtlara göre otomatik kontrol edilmiş tarif önerileri — nihai karar her zaman sizin ve doktorunuzundur" |
  | "Diyetisyeninizin yerini alır" | "Diyetisyeninizle birlikte çalışan bir karar destek aracı" |

  Bu tablo taslak niyetiyle verildi; yayın öncesi tüm sayfa metinleri `clinical-safety-review` turundan geçmeli (görev tanımı gereği içerikte veto hakkı ondadır).

### 9. Açık Kurucu Kararları (belge karar vermiyor, seçenek sunuyor)

- **Alan adı:** `curemenu.com` / `curemenu.app` / `curemenu.com.tr` / `.io` — placeholder, marka ve KVKK/`.com.tr` tescil süreci Kurucu kararı.
- **Barındırma:**
  | Seçenek | Artı | Eksi / KVKK notu |
  |---|---|---|
  | **Vercel** | Next.js ile birebir uyum, sıfır-config, ücretsiz katman yeterli | Türkiye region yok; en yakın EU (fra1) fonksiyon pin'i önerilir, yurt dışı aktarım bildirimi gerekir |
  | **Cloudflare Pages + Workers** | Geniş edge ağı, ücretsiz katman güçlü | Next.js Route Handler desteği (`@cloudflare/next-on-pages`) Vercel kadar olgun değil, ödeme webhook'u için ekstra test yükü |
  | **Self-host (mevcut VPS, backend'in yanına)** | Veri Türkiye'de kalabilir, tek fatura | Solo founder için CDN/SSL/ölçekleme operasyon yükü, "iki repo iki pipeline" dezavantajını büyütür |
  
  Öneri: MVP için **Vercel + EU fonksiyon bölgesi**, KVKK aydınlatma metninde yurt dışı aktarım bildirimiyle. Kesin karar Kurucu'nun.
- **Analytics sağlayıcısı:** Plausible (self-host veya bulut) vs. basit sunucu-log tabanlı sayaç — ikisi de cookiesiz; seçim maliyet/rapor detayına göre Kurucu'da.
- **Uygulamaya yönlendirme sayfası içeriği:** App Store/Google Play linkleri henüz yok (uygulama yayınlanmadı) — bu sayfa şimdilik "yakında" + web-app linkiyle mi, yoksa TestFlight/Play Store kapalı test linkiyle mi olacağı Kurucu'ya bağlı.

---
**Onayınızı bekliyorum. Kodu yazmam için "Mantığı anladım, kodu yaz" demeniz yeterli.**
