# CureMenu Mimari İlkeleri v1

Taslak, 26 Eylül 2026. Bu ilkeler kod yazmadan önce sorulacak sorulardır. Her ilke yaşanmış bir
hatadan, olaydan veya kurucu kararından çıktı; "Nereden çıktı" satırı o kaynağı gösterir.
Bugün yalnız kısmen uygulanan ilkeler **(hedef)** olarak işaretlidir.

---

### 1. Deterministik çekirdek karar verir

Güvenlik kararını kural motoru verir, LLM vermez. LLM taslak üretir, deterministik katman
denetler: GENERATE → CHECK → REPAIR (≤2) → fail-closed `422`. Kontrol edilmemiş taslak
istemciye ulaşmaz.

**Nereden çıktı:** Aile menüsü üreticisi deterministik kısıtları ve sınırlı onarımı atlıyordu
(`5dd5859`, handoff §6 #2). Restoran menü ajanında ikinci deterministik guardrail yoktu (`1f576cf`).
Menünün "Güvenli" listesi deterministik kontrolden geçmiyordu (P0-1b F2, §11.4-20).

### 2. Asimetrik güven

LLM ve otomasyon yalnızca kısıtlayabilir, gevşetemez. Bloklamayı kaldıran ya da daraltan her
değişiklik uzman onayı ister. Kurucu onayı yalnız kısıtlama yönünde geçici olarak yeterlidir.

**Nereden çıktı:** Onay politikası tablosu (§11.5.0). Güvenlik kapısında serbest bırakma
yalnız `yon=gevsetme` ve `uzman_onayi=onaylandi` olan bir kararla yapılabilir (`48194e4`, K2).

### 3. "Bilmiyorum" diyebilmek

Çözülemeyen girdi `unresolved_profile_items` / "Doğrulanamadı" olarak işaretlenir. Tahminle
güvenli sayılmaz ve sessizce düşürülmez.

**Nereden çıktı:** Değişmez 5 (`src/quality/food_constraints.py`, §3). Karışık alerji
değerinde çözülemeyen parça düşüyordu: "susam, fındık" içindeki susam ne hard_avoid'a ne
unresolved'a giriyordu (T1-c `610dcf3`, §11.4-17).

### 4. Tek kaynak

Aynı bilgi tek yerde durur: tek profil çözücü (`cozumle_profil`, `src/quality/rule_engine.py:188`),
tek kural kaydı (`src/rules/food_constraints.json`). Paralel sözlükler borçtur. Birleşene kadar
ikisi de güvenlik kapısıyla kilitlenir.

**Nereden çıktı:** `resolve_food_constraints` P0-1 normalizasyonunu kullanmayan paralel bir
çözücüydü (P0-1b F1, §11.4-20). İlaç adları iki bağımsız sözlükte tanınıyor
(`LOCAL_MEDICATION_ALIASES` ve `medication_food.yaml`). Siprofloksasin ve linezolid ikincisinde
yok (M1, §11.4-21).

### 5. Genelleyen kurallar

Boşluklar tek tek hardcode ile kapatılmaz. Genel durum otomatikleştirilir: bir yazım ailesi,
bir alan eşlemesi, bir bölme kuralı.

**Nereden çıktı:** Alias boşlukları tek tek kapatıldı (`8d19dea`), yeni bir yazım her seferinde
yeniden sızdı. T1-b bunu genel bir alan eşlemesiyle çözdü (`cross_field_aliases`, `f5a1ebb`).
P0-3 kararı da aynı yönde: bölme kontrolü registry alias'larını genel olarak kapsayacak (§11.4-17).
"Sütlaç" katalog boşluğu (F4) tek tek yaklaşımın sınırını gösteriyor.

### 6. Bilgi çıkarımla gelir **(hedef)**

Bilgi zincir halinde türetilir: yemek → malzeme → alerjen, marka → etken madde → ATC sınıfı.
Her marka veya yemek adı elle listeye eklenmez.

**Nereden çıktı:** M1'de TR markaları (Levotiron, Zyvoxid) iki sözlüğe elle eklendi (§11.4-21).
"Tahinli simit" susam iğnesine takılmıyor, `tahin → susam` bağı yok (§11.4-17). "Sütlaç" süt
alerjisinde geçiyor (F4). Zincir henüz kurulmadı.

### 7. Bilgi offline hattan büyür **(hedef)**

Yeni kural, alias veya eşleme şu sırayla gelir: öneri → konsensüs → uzman onayı → kayıt.
Canlı istek akışında öğrenme yoktur. Bir kullanıcının girdisi başka bir kullanıcının kararını
değiştirmez.

**Nereden çıktı:** Klinik kural kapsamı bir diyetisyen kararıdır, kod kararı değil (§11.5).
İlaç kural adayları kod yazılmadan eczacıya soru listesi olarak bırakıldı (§11.4-22). ICD-11
çevirisi bugün canlı akışta LLM'e gidiyor ve sonuç kalıcı önbelleğe yazılıyor (§11.4-24): bu
ilkenin karşı örneğidir.

### 8. Provenance

Her katalog ve kural kararının kaynağı, yönü (`kisitlama`/`gevsetme`), onaylayanı, onay türü
ve gereken uzman türü kayıtlıdır (`data/catalog_decisions.provenance.json`). Atıf (kaynak) ile
onay (onaylayan uzman) ayrı alanlardır. Sahte uzman imzası kullanılmaz.

**Nereden çıktı:** Tarif provenans ayrımı yapılmamıştı (§5.6, açık klinik risk). M1 ve T1-b
eşlemeleri provenans kaydıyla girdi (`ilac-alias-*`, `alan-alerji-*`).

### 9. Kendini denetleyen kapı

Güvenlik kapısı tek yönlüdür: sıkılaşma yeşil kalır ve raporlanır, gevşeme kırmızı olur.
Taban yalnız `python -m tests.safety_gate.update_baseline` ile, gerekçe ve günlük kaydıyla
değişir. Kapının kendisi de test edilir: kasıtlı bozma kırmızı üretmelidir.

**Nereden çıktı:** P0 etki ölçümleri `.tmp/` script'leriyle elle yapılıyordu (`48194e4`).
Süt/laktoz/yumurta alias'ı tek başına silinince katalog yedeği bunu gizliyordu. Veri seviyesi
kapı bu kör noktayı kapattı (`4c96b0c`, §12.5).

### 10. Fail-closed

Hata, timeout veya eksik veri güvensiz sayılır. `except Exception` ile yutulup "başarılı"
gibi devam edilmez.

**Nereden çıktı:** Fail-closed üretim sözleşmesi (§4). Karşı örnekler: `_persist_preview_media`
genel `except` ile medya hatasını yutuyor (§11.4-18). `icd_11_cevir` LLM hatasında ham adları
döndürüyor ve bu yedek sonucu kalıcı önbelleğe yazıyor (§11.4-24).

### 11. Rıza veri sahibinden alınır

Rıza her zaman veri sahibinden alınır, asla temsilen alınmaz. Aile üyeleri de buna dahildir.
Hesap sahibinin üye adına verdiği rıza yeterli değildir.

**Nereden çıktı:** KVKK rıza kapısı (§8). `aile_ortak_menu_olustur` router'a bağlanmadan önce
üye başına açık rıza şartı (kurucu kararı, 25 Eylül 2026, §11.4-23).

### 12. Sessiz değişiklik yok

Model sağlayıcısı, veri lisansı ve dış servis değişiklikleri kayda geçer ve onay ister.
Ticari olmayan lisanslı veri ürüne girmez. Sağlık verisi dış bir servise ancak açık bir
kararla gider.

**Nereden çıktı:** TürKomp, makine tarafından okunabilir açık lisansı olmadığı için elendi
(§5). 407 skill ve 34 hook denetimsiz kuruldu (ECC vakası, §12.2). Hastalık adları bugün
kayıtlı bir karar olmadan Gemini'ye gidiyor (§11.4-24).

### 13. Güvenli ama kullanılabilir

Güvenlik kullanıcıyı gereksiz 422'lere boğmamalıdır. Belirsizlikte "Dikkatli / sorulacak
sorular" gibi ara yollar tercih edilir. Kilit ancak gerçek bir güvenlik gerekçesiyle kalır.

**Nereden çıktı:** Alerji alanındaki "gluten" 422 ile haftalık plan, menü tarama ve buzdolabı
özelliklerini tamamen kilitliyordu. T1-b bunu çölyak kuralına bağlayarak açtı (§11.4-20).
Yulaf için önerilen yol blok değil CAUTION'dır (§11.4-11).

---

## Nasıl kullanılır

- Yeni bir özellik veya PR açıklamasında hangi ilkelere dokunduğunu numarasıyla belirt
  (ör. "İlke 1, 3, 10").
- Bir ilkeyle çelişen değişiklik `handoff_context.md`'ye gerekçeli istisna olarak yazılır:
  hangi ilke, neden, ne zamana kadar, geri dönüş planı.
- Kurucu onayı olmadan ilkeyle çelişen bir değişiklik birleşmez.
- İlke metni değişikliği de aynı kurala tabidir: gerekçe, kurucu onayı, sürüm artışı (v1 → v2).
