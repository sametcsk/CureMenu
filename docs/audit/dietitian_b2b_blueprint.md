# CureMenu — Diyetisyen B2B & Multi-Tenant Veri Yapısı Blueprint

**Dosya:** `docs/audit/dietitian_b2b_blueprint.md`
**Kapsam:** Diyetisyen profili, mesleki doğrulama, danışan ilişkisi, erişim izni, şablonlar, notlar, onay akışı, revizyon geçmişi, danışan geri bildirimi, paylaşım/erişim logları.
**Yöntem:** Salt-okuma kod denetimi + şema taraması + dokümantasyon çapraz kontrolü. Hiçbir dosya değiştirilmemiştir.

> **Kapsam uyarısı:** Bu belge bir *tasarım önerisidir*, mevcut durumun anlatımı değildir. Bölüm 1 ve 2 kanıta dayalı mevcut durumu; Bölüm 4 ve sonrası ise henüz **yazılmamış** hedef modeli tanımlar. Hiçbir B2B özelliği bugün üretimde değildir.

---

## 1. Mevcut Durum — Kodda Ne Var?

### 1.1 Var olan yüzeyler (Kodda doğrulandı)

| Yetenek | Durum | Kanıt |
|---|---|---|
| Salt-okunur beta admin paneli (4 GET endpoint) | **Kodda doğrulandı** | `src/routers/beta_admin.py:215-328` |
| Psödonimleştirilmiş kullanıcı etiketi (`U-XXXXXX`, HMAC-SHA256) | **Kodda doğrulandı** | `src/routers/beta_admin.py:101-104` |
| Metadata allowlist (hedef adı/id paneli dışında bırakılmış) | **Kodda doğrulandı** | `src/routers/beta_admin.py:57-88` |
| Admin panelinin fail-closed olması (token yoksa 403) | **Kodda doğrulandı** | `src/admin_auth.py:22-25`, `src/config.py:90` |
| Her ürün endpoint'inin hesap sahipliğine bağlanması | **Kodda doğrulandı** | `Depends(get_current_user)` — `src/routers/profile.py:13,27,63,90,125`, `src/routers/tools.py:570-1164`, `src/routers/media.py:61,81` |
| Açık sahiplik kontrolü (karar kaydı okuma) | **Kodda doğrulandı** | `src/routers/governance.py:35-37` (`decision["telefon"] != telefon` → 403) |
| Çoklu-özne (self / member / multi / family) hedef çözümlemesi | **Kodda doğrulandı** | `src/profile_context.py:136-187` |
| Özne başına artefakt ve medya izolasyonu | **Kodda doğrulandı** | `UNIQUE(telefon, target_key, ...)` — `src/database.py:248, 264` |
| Özne başına bellek namespace'i (fingerprint ile invalidasyon) | **Kodda doğrulandı** | `src/profile_context.py:41-55, 95-98` |
| KVKK öz-servis: veri dışa aktarma ve hesap silme | **Kodda doğrulandı** | `src/routers/privacy.py:61-71, 74-114`; `src/models.py:99` |

### 1.2 Var olmayan yüzeyler (Kanıt bulunamadı)

Aşağıdakilerin **hiçbiri** kodda, şemada veya migration'larda mevcut değildir. Arama komutları Bölüm 1.3'tedir.

| Beklenen varlık | Durum |
|---|---|
| `dietitians` / `practitioners` tablosu | **Kanıt bulunamadı** |
| Mesleki doğrulama (diploma, oda sicil no, lisans durumu) alanları | **Kanıt bulunamadı** |
| `consents` / onam kaydı, versiyonlu onam metni, onam geri çekme | **Kanıt bulunamadı** |
| `access_grants` / `shares` — danışan verisine erişim izni | **Kanıt bulunamadı** |
| `tenants` / `organizations` / `clinics` tablosu veya `tenant_id` kolonu | **Kanıt bulunamadı** |
| `audit_log` / `access_log` — "kim kimin verisine baktı" kaydı | **Kanıt bulunamadı** |
| Menü/plan şablonu (template) varlığı | **Kanıt bulunamadı** |
| Diyetisyen notu, onay akışı, revizyon geçmişi | **Kanıt bulunamadı** |
| Diyetisyen-yönelik frontend ekranı | **Kanıt bulunamadı** (`api.py:92-118` rota listesi; `frontend/*.html`) |
| Davet (invite) akışı | **Kanıt bulunamadı** |
| Premium / abonelik / ödeme | **Sadece planlanmış** — `docs/audit/project_understanding.md:50` |

### 1.3 Yokluk kanıtı (çalıştırılan aramalar)

```
grep -rniE "CREATE TABLE[^(]*(dietit|diyetisyen|consent|onam|share|paylas|permission|
            grant|invite|tenant|organization|clinic|audit_log|access_log|
            practitioner|consultee|client)" src/ alembic/ tests/
→ tek eşleşme: clinical_decisions ("clinic" alt-dizisi). Gerçek eşleşme yok.

grep -rniE "\brole\b\s*(TEXT|VARCHAR)|is_admin|user_role|ADMIN_ROLE" src/ alembic/
→ NO MATCH
```

`dietitian` kelimesinin kodda geçtiği tek yer bir **LLM ajan adıdır**, kullanıcı rolü değildir:
`src/prompts/agents/dietitian_v1.yaml`, LangGraph `DIETITIAN` node'u (`src/graph.py`).

### 1.4 Dokümantasyondaki plan durumu (Sadece planlanmış)

- `docs/BETA_ROADMAP.md:211` — *"Decide whether to continue B2C, B2B dietitian tooling, clinic pilot..."* → B2B'ye geçiş kararı **henüz verilmemiştir**.
- `docs/BIGGRISE_EKIP_DANISMAN_PLANI.md:30` — "B2B satış, klinik/diyetisyen kanalı" **eksik yetkinlik** olarak listelenmiş.
- `docs/BIGGRISE_EKIP_DANISMAN_PLANI.md:81` — diyetisyenin projedeki rolü (kurucu ortak / danışman / hizmet alımı) hâlâ **açık soru**.
- `docs/MEETING_READINESS.md:63` — "Diyetisyen veya hekim panelinde hangi karar kayıtları görünmeli?" → tasarım değil, açık soru.

---

## 2. Bu Denetimde Ortaya Çıkan Yeni Güvenlik Bulguları

Aşağıdaki üç bulgu önceki denetim raporlarında yer almamaktadır ve B2B'ye geçişte **doğrudan engelleyicidir**.

### 2.1 B2B-SEC-01 (P1) — JWT `role` claim'i üretiliyor ama hiçbir yerde doğrulanmıyor

- **Kanıt:** `src/auth.py:29` `create_tokens(user_id: str, role: str = "user")`, `src/auth.py:40` payload'a `"role": role` yazılıyor.
- **Karşı kanıt:** `src/auth.py:63-96` `verify_token()` yalnızca `type`, `aud`, `iss` ve `jti` revocation kontrol eder; `role` **okunmaz**. Repo genelinde `role="admin"` benzeri bir çağrı **bulunamadı**.
- **Risk:** Token'da rol taşındığı için ileride "rol var" varsayımıyla yetkilendirme yazılırsa, doğrulama katmanı olmadığı için sessizce etkisiz kalır. Yarı-uygulanmış bir yetkilendirme yüzeyidir.
- **Öneri:** Ya `role` claim'i kaldırılmalı (dürüst durum), ya da `verify_token()` içinde allowlist ile doğrulanıp `require_role()` bağımlılığı eklenmelidir. B2B öncesi **ikincisi zorunludur**.
- **Not:** Bugün istismar edilebilir bir yükseltme yolu tespit **edilmemiştir** (rol hiç okunmadığı için); bulgu, gelecekteki yanlış varsayıma karşıdır. Bu değerlendirme bağımsız güvenlik testiyle **doğrulanması gerekiyor**.

### 2.2 B2B-SEC-02 (P1) — Admin okumaları denetim izi bırakmıyor

- **Kanıt:** `src/routers/beta_admin.py:8` modül docstring'i — *"Read-only: every query is a SELECT. No insert/update/delete."* Bu ifade aynı zamanda **erişim logu yazılmadığının** kanıtıdır. `src/routers/analytics.py:70-110` admin uçlarında da kayıt yoktur.
- **Kanıt:** Admin kimliği tekil değildir — tek paylaşılan statik token (`src/admin_auth.py:22-25`, `src/config.py:90`). "Hangi admin" bilgisi teknik olarak **üretilemez**.
- **Risk:** Bir diyetisyen/klinik modelinde "kim kimin sağlık verisini görüntüledi" sorusuna cevap verilemez. Bu, B2B sözleşmelerinde ve sağlık verisi denetimlerinde standart bir gerekliliktir.
- **Öneri:** Bölüm 6'daki `data_access_log` tablosu, B2B'den **önce** devreye alınmalıdır.

### 2.3 B2B-SEC-03 (P2) — Admin panelinde ham hesap anahtarı çekiliyor

- **Kanıt:** `src/database.py:492-498` `beta_distinct_telefonlar()` — psödonim filtresini geri çözmek için ham `telefon` listesi belleğe alınıyor (`src/routers/beta_admin.py:249-253`).
- **Nüans:** Ham telefon HTTP yanıtına **serialize edilmiyor** (`src/routers/beta_admin.py:137-155` allowlist). Yani bu bir sızıntı değil, sızıntıya yakın bir *iç yüzeydir*.
- **Risk:** İleride bu fonksiyonun çıktısı bir yanıt gövdesine eklenirse doğrudan PII sızıntısı olur; ayrıca hata/trace loglarına düşme riski vardır.
- **Öneri:** Psödonim → hesap eşlemesi tek yönlü indeks tablosuna alınmalı veya sorgu DB tarafında HMAC ile yapılmalıdır.

### 2.4 B2B-SEC-04 (P2) — `require_admin` bağımlılık olarak tanımlanmamış

- **Kanıt:** `src/routers/beta_admin.py:218, 235, 279, 310` — handler gövdesinde imperatif çağrı; `Depends(...)` değil.
- **Risk:** OpenAPI şemasında güvenlik gereksinimi görünmez; yeni bir endpoint eklenirken çağrının unutulması sessiz bir yetkilendirme boşluğu yaratır (fail-open ekleme riski).
- **Öneri:** `router = APIRouter(dependencies=[Depends(require_admin)])` ile router seviyesinde zorunlu kılınmalıdır.

---

## 3. Mevcut Modelin B2B'ye Uygunluk Analizi

Bugünkü sahiplik ekseni **tek boyutludur**: her tablo `telefon` (hesap anahtarı) üzerinden sahiplenir.

```
[BUGÜN]                              [B2B İÇİN GEREKEN]

  telefon (hesap)                      tenant_id (organizasyon)
      │                                     │
      └── target_key (özne)                 ├── practitioner (diyetisyen)
            ├── self                        │      └── access_grant (izinli)
            ├── member:<uuid>               │              │
            ├── multi:A+B                   └── account (danışan) ── target_key (özne)
            └── family
```

| Mevcut yapı taşı | B2B'ye köprü değeri | Sınır |
|---|---|---|
| `target_key` / scope soyutlaması (`src/profile_context.py:136-187`) | **Yüksek** — danışan öznesi zaten kanonik anahtarla adreslenebiliyor | Hesap sınırını aşamıyor |
| `saved_artifacts` / `media_assets` UNIQUE kısıtı (`src/database.py:248, 264`) | **Yüksek** — plan/medya zaten özne bazlı | `telefon` sabit tek eksen |
| `clinical_decisions` + `decision_events` (`src/database.py:130-160`) | **Yüksek** — append-only karar zinciri; onay akışının doğal temeli | Sahiplik kontrolü tek kullanıcı (`governance.py:35-37`) |
| `AileUyesi` modeli (`src/models.py:52-66`) | **Orta** — çoklu özne var ama `yakinlik` yalnızca aile bağı (`models.py:8-28`); "danışan" ilişki türü yok | JSON blob içinde, satır düzeyinde adreslenemez |
| `profiles.profil_data` JSON blob (`src/database.py:91`) | **Düşük / engelleyici** | Satır seviyesi güvenlik (RLS) ve alan bazlı izin uygulanamaz |

**Sonuç:** `profil_data` JSON blob'unun normalize edilmesi (bkz. `docs/audit/database_audit.md:38-44`, P1) B2B'nin **ön koşuludur**. B2B şeması, blob normalize edilmeden inşa edilirse danışan verisi üzerinde alan bazlı izin ve satır seviyesi güvenlik uygulanamaz.

---

## 4. Önerilen Varlık Modeli (Hedef Şema)

> Aşağıdaki hiçbir tablo bugün mevcut **değildir**. Bu bir tasarım önerisidir.

```
[DİYETİSYEN B2B CANONICAL MODELİ]

  ┌──────────────────────┐        ┌───────────────────────────┐
  │     tenants          │        │      practitioners        │
  ├──────────────────────┤        ├───────────────────────────┤
  │ id (UUID PK)         │◄──1:N──┤ id (UUID PK)              │
  │ name                 │        │ tenant_id (FK, INDEX)     │
  │ type (solo/clinic)   │        │ account_id (FK→profiles)  │
  │ status               │        │ display_name              │
  │ created_at           │        │ status (active/suspended) │
  └──────────────────────┘        │ created_at                │
                                   └────────────┬──────────────┘
                                                │ 1:1
                                                ▼
                                   ┌───────────────────────────┐
                                   │ practitioner_credentials  │
                                   ├───────────────────────────┤
                                   │ practitioner_id (FK)      │
                                   │ credential_type           │
                                   │ registry_name (ör. oda)   │
                                   │ registry_number           │
                                   │ document_ref              │
                                   │ verified_by               │
                                   │ verified_at               │
                                   │ verification_status       │  ← manual/pending/verified/rejected
                                   │ expires_at                │
                                   └───────────────────────────┘

  ┌──────────────────────────────┐        ┌──────────────────────────────┐
  │       consent_records        │        │       access_grants          │
  ├──────────────────────────────┤        ├──────────────────────────────┤
  │ id (UUID PK)                 │◄──1:N──┤ id (UUID PK)                 │
  │ account_id (FK, INDEX)       │        │ consent_id (FK)              │
  │ consent_type                 │        │ practitioner_id (FK, INDEX)  │
  │ consent_text_version         │        │ account_id (FK, INDEX)       │
  │ granted_at                   │        │ target_key (özne kapsamı)    │
  │ revoked_at (NULLABLE)        │        │ scope (allowlist, JSON)      │  ← ör. ["profile","weekly_plan"]
  │ revocation_reason            │        │ status (active/revoked/exp.) │
  │ ip_hash / channel            │        │ valid_from / valid_until     │
  └──────────────────────────────┘        │ revoked_at / revoked_by      │
                                           └──────────────┬───────────────┘
                                                          │ 1:N
                                                          ▼
  ┌──────────────────────────────┐        ┌──────────────────────────────┐
  │      data_access_log         │        │     practitioner_notes       │
  ├──────────────────────────────┤        ├──────────────────────────────┤
  │ id (PK, append-only)         │        │ id (UUID PK)                 │
  │ actor_practitioner_id        │        │ practitioner_id (FK)         │
  │ actor_tenant_id              │        │ account_id + target_key      │
  │ subject_account_id           │        │ grant_id (FK)                │
  │ subject_target_key           │        │ body (şifreli/at-rest)       │
  │ grant_id (FK, NULLABLE)      │        │ visibility (private/shared)  │
  │ action (view/export/edit)    │        │ created_at / updated_at      │
  │ resource_type / resource_id  │        └──────────────────────────────┘
  │ result (allowed/denied)      │
  │ occurred_at (INDEX)          │        ┌──────────────────────────────┐
  │ request_id                   │        │      plan_templates          │
  └──────────────────────────────┘        ├──────────────────────────────┤
                                           │ id / tenant_id / owner       │
  ┌──────────────────────────────┐        │ title / body_json            │
  │      plan_approvals          │        │ constraint_profile_json      │
  ├──────────────────────────────┤        │ version / is_shared          │
  │ id (UUID PK)                 │        └──────────────────────────────┘
  │ artifact_ref (saved_artifacts)│
  │ decision_id (FK→clinical_dec.)│       ┌──────────────────────────────┐
  │ practitioner_id (FK)         │        │     consultee_feedback       │
  │ status (pending/approved/    │        ├──────────────────────────────┤
  │         rejected/changes_req)│        │ id / account_id / target_key │
  │ note / rejection_reason      │        │ artifact_ref / rating        │
  │ revision_no (INDEX)          │        │ comment / created_at         │
  │ decided_at / decided_by      │        └──────────────────────────────┘
  └──────────────────────────────┘
```

### 4.1 Tasarım invaryantları

1. **`access_grants` olmadan hiçbir çapraz-hesap okuma yapılamaz.** Varsayılan **deny**; grant yoksa 403 (fail-closed — mevcut `src/admin_auth.py:22-25` ve `src/routers/governance.py:35-37` deseniyle tutarlı).
2. **Her grant bir `consent_record`'a bağlıdır.** Onam geri çekilirse (`revoked_at`) bağlı tüm grant'lar aynı transaction'da `revoked` olur. Bu, `docs/audit/security_privacy_audit.md:50`'de "eksik kontrol" olarak işaretlenen revocation boşluğunu kapatır.
3. **`data_access_log` append-only'dir** — UPDATE/DELETE yoktur; `clinical_decisions`/`decision_events` deseni (`src/database.py:130-160`) tekrarlanır.
4. **Grant `scope` bir allowlist'tir**, blacklist değil. Yeni veri tipi eklendiğinde otomatik paylaşıma açılmaz (fail-closed genişleme).
5. **Diyetisyen notu danışan sağlık verisidir**, operasyonel veri değildir — telemetriye ve analitiğe **asla** yazılmaz (mevcut sıfır-PHI invaryantı `src/llm_telemetry.py` ile tutarlı).
6. **`practitioner_credentials.verification_status` manuel bir insan kararıdır.** Otomatik doğrulama iddiası yapılmamalıdır; doğrulayan kişi ve tarih kaydedilir.

---

## 5. Rol Tabanlı Erişim Matrisi (Önerilen)

| Kaynak | `consultee` (danışan) | `practitioner` (izinli) | `practitioner` (izinsiz) | `tenant_admin` | `platform_admin` |
|---|---|---|---|---|---|
| Kendi profili (`profiles`) | R/W | R (grant scope içinde) | **Deny** | Deny | Deny |
| Aile üyesi profili | R/W | R (target_key grant'te ise) | **Deny** | Deny | Deny |
| Haftalık plan (`saved_artifacts`) | R/W | R + öneri | **Deny** | Deny | Deny |
| Karar kaydı (`clinical_decisions`) | R (kendi) | R (grant scope) | **Deny** | Deny | Deny |
| Diyetisyen notu | R (shared ise) | R/W (kendi notu) | **Deny** | Deny | Deny |
| Onam kaydı | R + revoke | R (kendisine ait olan) | Deny | R (kendi tenant) | R |
| `data_access_log` | R (kendi verisine kimler baktı) | R (kendi eylemleri) | Deny | R (kendi tenant) | R |
| Anonim ürün analitiği | Deny | Deny | Deny | Deny | R |
| `llm_usage` telemetrisi | Deny | Deny | Deny | Deny | R |

**Kritik invaryant:** `platform_admin` bile ham sağlık profiline erişmez. Bugünkü panelin psödonimleştirme yaklaşımı (`src/routers/beta_admin.py:101-104`) korunmalı ve B2B'de de sürdürülmelidir.

---

## 6. Tenant İzolasyonu — Uygulama Stratejisi

| Katman | Önlem | Gerekçe |
|---|---|---|
| **Şema** | Her B2B tablosunda `tenant_id` NOT NULL + bileşik indeks `(tenant_id, ...)` | Kiracı sızıntısının şema düzeyinde imkânsızlaşması |
| **Veritabanı** | PostgreSQL Row-Level Security (`CREATE POLICY ... USING (tenant_id = current_setting('app.tenant_id')::uuid)`) | Uygulama katmanı hatasında ikinci savunma hattı |
| **Bağlantı** | Her istekte `SET LOCAL app.tenant_id` (transaction scoped) | Bağlantı havuzunda sızıntının önlenmesi |
| **Uygulama** | `require_grant(account_id, target_key, scope)` bağımlılığı — `Depends()` olarak, gövde içinde değil | B2B-SEC-04'ün tekrarlanmaması |
| **Test** | Her B2B endpoint için iki-diyetisyen BOLA testi (zorunlu CI gate) | `docs/audit/test_quality_audit.md:40` (`test_dietitian_client_data_isolation`, P1) |

> **Ön koşul:** RLS PostgreSQL gerektirir. SQLite'ta satır seviyesi güvenlik **yoktur**. Bu nedenle `docs/audit/database_audit.md:46-49`'daki PostgreSQL geçişi B2B'nin teknik ön koşuludur.

---

## 7. Denetim İzi (Audit Trail) Gereksinimleri

Her çapraz-hesap erişimi için `data_access_log`'a yazılması gereken minimum alanlar:

```text
actor_practitioner_id     — hangi diyetisyen (tekil kimlik; bugünkü paylaşılan token bunu imkânsız kılıyor)
actor_tenant_id           — hangi organizasyon
subject_account_id        — kimin verisi
subject_target_key        — hangi özne (kendisi / aile üyesi)
grant_id                  — hangi izne dayanarak
action                    — view | export | edit | approve | reject
resource_type/resource_id — hangi kayıt
result                    — allowed | denied  (reddedilen denemeler DE loglanır)
occurred_at               — zaman damgası (INDEX)
request_id                — mevcut telemetri request_id ile korelasyon
```

**Kural:** `result=denied` kayıtları da tutulur — yetkisiz erişim denemesi, başarılı erişim kadar önemli bir sinyaldir.

**Saklama:** Denetim izi klinik kayıt niteliğindedir; `docs/audit/database_audit.md:62`'deki 3-5 yıllık saklama sınıfına girer. **Hukuk müşaviri doğrulaması gerekiyor.**

---

## 8. Aşamalı Geçiş Planı

| Aşama | İçerik | Ön koşul | Çıktı |
|---|---|---|---|
| **A0 — Temizlik** | `role` claim'i ya doğrula ya kaldır (B2B-SEC-01); `require_admin`'i `Depends`'e taşı (B2B-SEC-04) | Yok | Yetkilendirme yüzeyi dürüst hale gelir |
| **A1 — Şema temeli** | `profil_data` JSON blob'unun normalizasyonu + PostgreSQL geçişi | Alembic drift'inin kapatılması (`database_audit.md:30-36`) | İlişkisel, RLS-uyumlu şema |
| **A2 — Denetim izi** | `data_access_log` + tekil admin kimliği | A1 | "Kim kime baktı" sorusu cevaplanabilir (B2B-SEC-02) |
| **A3 — Onam & izin** | `consent_records` + `access_grants` + revocation cascade | A1, A2 | Danışan verisi izinle paylaşılabilir |
| **A4 — Diyetisyen kimliği** | `tenants`, `practitioners`, `practitioner_credentials` | A3 | Diyetisyen hesabı ve manuel mesleki doğrulama |
| **A5 — Klinik iş akışı** | `practitioner_notes`, `plan_approvals`, `plan_templates`, `consultee_feedback` | A4 | Onay/revizyon döngüsü |
| **A6 — Pilot** | 3-5 diyetisyen, sınırlı danışan, tam denetim izi | A5 + bağımsız güvenlik testi | Ölçülebilir B2B pilotu |

**Uyarı:** A5 (klinik iş akışı) A2 ve A3'ten **önce** yapılırsa, sağlık verisi denetim izi ve onam kaydı olmadan paylaşılmış olur. Bu sıralama ihlali P0 kabul edilmelidir.

---

## 9. Gerekli Test Senaryoları

| Test adı | Beklenen davranış | Pozitif | Negatif | Adversarial | Öncelik |
|---|---|---|---|---|---|
| `test_dietitian_client_data_isolation` | Diyetisyen A, Diyetisyen B'nin danışanına erişemez | A kendi danışanını okur → 200 | A, B'nin danışanını ister → 403 | A, B'nin `account_id`'sini path/query/JWT'de taklit eder → 403 + `denied` log | **P1** |
| `test_grant_revocation_immediate` | Onam geri çekilince erişim anında kesilir | Grant aktifken 200 | `revoked_at` sonrası 403 | Revoke ile eşzamanlı in-flight istek → 403 | **P1** |
| `test_access_log_written_on_every_read` | Her çapraz-hesap okuma log satırı üretir | Okuma → 1 satır | İzinsiz deneme → `result=denied` satırı | Log yazımı hata verirse istek **fail-closed** olmalı | **P1** |
| `test_grant_scope_is_allowlist` | Scope dışı kaynak paylaşılmaz | `["profile"]` → profil 200 | Aynı grant ile plan isteği → 403 | Yeni eklenen veri tipi otomatik açılmamalı | **P1** |
| `test_tenant_rls_enforced_at_db` | Uygulama katmanı atlansa bile DB engeller | Doğru tenant → satır döner | Yanlış tenant → 0 satır | Ham SQL ile `tenant_id` filtresiz sorgu → RLS keser | **P1** |
| `test_role_claim_enforced` | `role` doğrulanır veya hiç taşınmaz | Geçerli rol → 200 | Bilinmeyen rol → 401 | El ile düzenlenmiş `role: admin` token → 401 | **P1** |
| `test_practitioner_note_not_in_telemetry` | Diyetisyen notu telemetriye/analitiğe sızmaz | Not yazılır | `llm_usage`/`analytics_events` içinde metin yok | Not içine PHI benzeri desen konur → yine sızmaz | **P1** |

---

## 10. Kullanıcıdan Beklenen Kararlar

1. **B2B'ye geçilecek mi?** `docs/BETA_ROADMAP.md:211`'e göre bu karar henüz verilmemiştir. Blueprint'in A1-A6 aşamaları ancak bu karardan sonra anlam kazanır.
2. **Tenant birimi ne?** Tek diyetisyen (solo) mü, klinik/organizasyon mu? Şema `tenants.type` ile ikisini de destekler; ancak fiyatlandırma ve izin modeli buna göre değişir.
3. **Mesleki doğrulama nasıl yapılacak?** Manuel belge incelemesi mi, meslek odası kaydıyla eşleştirme mi? Otomatik doğrulama iddiası **yapılmamalıdır**.
4. **Diyetisyen notu şifrelenecek mi?** At-rest şifreleme anahtar yönetimi (KMS) gerektirir; operasyonel maliyeti vardır.
5. **Danışan kendi verisine kimlerin baktığını görebilecek mi?** Şeffaflık açısından önerilir; ancak diyetisyen tarafında dirençle karşılaşabilir. Ürün kararıdır.
6. **Denetim izi saklama süresi?** 3-5 yıl önerilir; **hukuk müşaviri onayı gereklidir.**
7. **Onam metni versiyonlaması kim tarafından onaylanacak?** Hukuk + klinik danışman ortak onayı gerekir.

---

## 11. Özet

| Boyut | Durum |
|---|---|
| Diyetisyen B2B yapısı | **Sadece planlanmış** — kodda hiçbir karşılığı yok |
| Mevcut mimarinin B2B'ye uygunluğu | **Kısmen hazır** — `target_key` soyutlaması ve karar kaydı deseni köprü kuruyor; `profil_data` blob'u ve `telefon` tek-eksen sahipliği engelliyor |
| B2B öncesi zorunlu ön koşullar | PostgreSQL + normalizasyon (P1), Alembic drift kapatma (P1), `data_access_log` (P1), `role` claim'inin çözülmesi (P1) |
| En büyük risk | Denetim izi ve onam kaydı **olmadan** klinik iş akışının inşa edilmesi (sıralama ihlali → P0) |
