# Render canlı DB kullanıcı sayımı (Görev 42, salt-okunur)

Amaç: PostgreSQL geçişinden önce canlı beta DB'sinde gerçek kullanıcı verisi olmadığını doğrulamak.

Güvence: bağlantı `mode=ro` (yazma imkânsız), yalnız `COUNT(*)`, hiçbir satır/değer/ad/id/e-posta basılmaz; çıktı yalnız `tablo: sayı`.

Render Shell'de (uygulamanın `CUREMENU_DB_PATH` değeri `/var/data/healmenu.db`):

```
python -c "import os,sqlite3;p=os.environ.get('CUREMENU_DB_PATH','/var/data/healmenu.db');c=sqlite3.connect('file:'+p+'?mode=ro',uri=True);ts=[r[0] for r in c.execute(\"select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name\")];[print(t+':',c.execute('select count(*) from \"'+t+'\"').fetchone()[0]) for t in ts]"
```

Yorum:
- Katalog/kural tabloları (`core_foods`, `verified_recipes`, `expert_rules`, `icd`, `llm_usage` vb.) dolu olabilir; bu beklenen.
- **Kullanıcı tabloları** `profiles`, `interaction_logs`, `consent_records`, `clinical_decisions`, `saved_artifacts`, `user_goals`, `meal_status`, `daily_macros`, `dietitians`, `dietitian_clients`, `users_premium`: **hepsi 0 değilse plan DURUR** (Samet'e rapor; veri taşıma + rıza sürümü yeniden tasarlanır).
- Sonucu (yalnız bu sayılar) görevin günlük raporuna yapıştır.
