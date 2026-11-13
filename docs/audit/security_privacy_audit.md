Not: LangSmith Görev 59'da kaldırıldı
# CureMenu — Security & Privacy Audit

**Dosya:** `docs/audit/security_privacy_audit.md`  
**Kapsam:** Kimlik doğrulama, token yönetimi, gizli anahtarlar, KVKK/sağlık verisi koruması, prompt injection, XSS/CORS/CSRF ve IDOR riskleri.

---

## 1. Güvenlik ve Gizlilik Mimarisi Genel Bakış

CureMenu, özel nitelikli kişisel sağlık verilerini (hastalık, alerji, ilaç ve tahlil sonuçları) işlediği için katı bir güvenlik ve gizlilik mimarisi benimsemiştir.

### 1.1 Mevcut Teknik Kontroller (Technical Controls)

1. **Şifre Güvenliği (`src/routers/auth.py:17`):**  
   PBKDF2-HMAC-SHA256 algoritması ile rastgele 16 baytlık tuz (salt) ve **600.000 iterasyon** kullanılmaktadır. Eski 100k iterasyonlu şifreler için otomatik rehash mekanizması mevcuttur.
2. **JWT ve Refresh Token Rotasyonu (`src/auth.py:29`, `src/database.py:163-168` [tablo], `:277-306` [consume/revoke]):**  
   - Access Token: 15 dakika ömürlü, `jti` (unique UUID) içerir.
   - Refresh Token: 7 gün ömürlü, her kullanımda `revoked_refresh_tokens` tablosuna işlenerek tek kullanımlık (Single-Use Rotation) hale getirilir.
   - Çerezler: `HttpOnly`, `SameSite=Lax`, HTTPS ortamlarında zorunlu `Secure` bayrağı taşır (`src/routers/auth.py:80`).
3. **Sıfır-PHI Telemetri İnvaryantı (`src/llm_telemetry.py`):**  
   LLM çağrılarında prompt metni, kullanıcı kimliği veya sağlık verisi kesinlikle telemetri veritabanına yazılmaz; HMAC-SHA256 ile üretilen 16 karakterlik `anon_user_id` kullanılır.
4. **LangSmith Tracing İzolasyonu (`src/config.py:118`):**  
   `APP_ENV` prod/staging/beta olduğunda LangSmith ortam değişkenleri otomatik olarak `false`'a çekilir; açık bırakılırsa `ValueError` fırlatılarak başlatma engellenir.
5. **Frontend XSS Savunması:**  
   Markdown çıktılarında `marked.parse` sonrası **DOMPurify.sanitize** zorunlu kılınmıştır (`frontend/modules/chat-widget.js`, `frontend/modules/ui-utils.js`). `tests/test_frontend_xss.py` ve Playwright E2E testleri ile sürekli denetlenmektedir.
6. **Güvenlik Başlıkları (Security Headers) (`api.py:48`):**  
   `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY`, `Permissions-Policy: camera=(self)...`, `Strict-Transport-Security: max-age=31536000`.

---

## 2. Güvenlik ve Gizlilik Açıkları & Riskler

| Risk No | Kategori | Konum / Kanıt | Risk Açıklaması | Önem Seviyesi | Önerilen Önlem |
|---|---|---|---|---|---|
| **SEC-01** | JWT Secret Fallback | `src/config.py:158` | Geliştirme ortamında `JWT_SECRET_KEY` tanımlanmazsa `"curemenu_local_dev_secret..."` fallback'i kullanılıyor. Prod için kontrol var ancak staging/test ortamlarında unutulabilir. | **P1** | Staging ve test ortamlarında da rastgele üretilmiş secret zorunlu kılınmalı. |
| **SEC-02** | Regex Tabanlı Redaction Sınırı | `src/privacy/redaction.py` | Telefon ve isim maskeleme regex tabanlıdır. Standart dışı Türkçe metinlerde veya tahlil açıklamalarında PII/PHI sızıntı riski kalabilir. | **P2** | NER tabanlı (Spacy / HuggingFace yerel Türkçe NER) hibrit anonimleştirme katmanı eklenmeli. |
| **SEC-03** | Multi-Tenancy / B2B İzolasyon Eksikliği | `src/routers/beta_admin.py` | Şu anda admin paneli sadece tek bir global `CUREMENU_ANALYTICS_ADMIN_TOKEN` ile korunuyor. Diyetisyen-danışan rol bazlı erişim modeli (RBAC) henüz şemada yok. | **P1** | Diyetisyen B2B mimarisinde organizasyon/tenant bazlı satır seviyesi güvenlik (Row-Level Security) kurulmalı. |
| **SEC-04** | Prompt Injection Riski | `src/routers/chat.py`, `src/curebot_intent.py` | Kullanıcı girdileri prompt şablonlarına yerleştirilmektedir. Deterministik kural katmanı gıda güvenliğini korur ancak genel jailbreak senaryolarına karşı NeMo-Guardrails kapalıdır (`ENABLE_NEMO_GUARDRAILS=False`). | **P2** | Giriş denetleyicisi (Input Sanitize) ve sistem promptu ayırıcıları (`<user_input>` XML tags) standartlaştırılmalı. |
| **SEC-05** | Rate Limiter Depolama Sınırı | `src/config.py:46` | Memory-based rate limiter kullanılıyor. Dağıtık deployment'ta IP/User başına istek sınırlandırması sunucular arasında paylaşılamaz. | **P2** | Production'da Redis tabanlı `RATE_LIMIT_STORAGE_URI` zorunlu kılınmalı. |

---

## 3. KVKK / Sağlık Verisi Uyum Durumu (Technical Assessment)

> **Hukuki Not:** Aşağıdaki değerlendirme bir hukuki uyumluluk garantisi değil, teknik durum ve eksik kontrollerin analizidir. Hukuk müşaviri ve KVKK uzmanı onayı gereklidir.

- **Açık Rıza & Aydınlatma Metni:** Kayıt ekranında kullanıcıya gösterilmekte; ancak versiyonlu açık rıza onay günlüğü (consent log) veritabanında ayrı bir tabloda tutulmamaktadır.
- **Veri Minimizasyonu:** Telemetri ve maliyet kayıtlarında başarılı şekilde uygulanmıştır.
- **Unutulma Hakkı (Hesap Silme):** `AccountDeletionRequest` (`src/routers/privacy.py:74-114`, model: `src/models.py:99`) ile kullanıcının profili, etkileşim logları ve kayıtlı medyaları veritabanından kalıcı olarak silinebilmektedir (`DELETE`).
- **Eksik Kontrol:** Diyetisyen ile paylaşılan verilerin geri çekilmesi (revocation) ve üçüncü taraf LLM (Google Gemini) veri işleme sözleşmesi (DPA - Data Processing Agreement) teknik/hukuki olarak belgelenmelidir.
