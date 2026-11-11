# Görev 48 — `decision_events` geçmiş kayıt temizliği (sıfır-PHI)

Betik: `scripts/zero_phi_temizlik_48.py`. Her satırın `metadata`'sını `src/governance/events.py::kalici_metadata`
izin listesinden geçirir: ilaç/hastalık/alerji adı, serbest metin, ad hash'i, kimlik düşer; sayaç ve
`matched_rule_ids` kalır. Çıktı yalnız sayı ve alan ADI basar, içerik basmaz.

## Güvenlik kilitleri
- Varsayılan **kuru koşudur**: veritabanını salt okunur açar, hiçbir şey yazmaz.
- `--apply` ancak `--yedek-dizin` ile çalışır; yoksa çıkış kodu 2, hiçbir şey yazılmaz.
- `--apply` önce `BEGIN IMMEDIATE` ile yazma kilidini alır: yedek ile güncelleme arasına başka yazım giremez.
  Kilit altında, ayrı salt-okuma bağlantısından SQLite yedek API'siyle `healmenu-oncesi-gorev48-<UTC>.db` alınır;
  bütünlük denetimi (`PRAGMA integrity_check`) ya da satır sayısı tutmazsa yarım kopya silinir, **hiçbir satır
  değişmez**.
- KPI koruması: "bekleyen klinik inceleme" olay sayısı (`bekleyen_klinik_inceleme_once` / `_sonra`) değişecekse
  temizlik geri alınır. Kuru koşu bu iki sayıyı da basar; **eşit değilse `--apply` koşma**, sor.
- Güncelleme tek işlemdir (ya hepsi ya hiçbiri). Sonunda kalan değişecek satır 0 değilse geri alınır; her hatada
  istisna yükselir (çıkış kodu 0 değildir).
- Kilit sürdüğü sürece uygulamanın yazımları bekler (en çok 30 sn, sonra hata). **Uygulama düşük trafikteyken,
  tercihen durdurulmuşken koş.** Yerel 4118 satırlık veritabanında süre saniyeler mertebesindedir.

## Render (Samet koşar)
Render Shell'de, uygulama dizininde:

```bash
# 1) Kuru koşu — yalnız sayım. Çıktıyı sakla. bekleyen_klinik_inceleme_once == _sonra olmalı.
python -m scripts.zero_phi_temizlik_48

# 2) Sayılar beklenen gibiyse (dusecek_alan_adlari: normalized_names, unknown_hashes, matched_rules, risks,
#    risk_items, response_preview, message, user_id, explainability ...), yedekli uygulama:
python -m scripts.zero_phi_temizlik_48 --apply --yedek-dizin /var/data/backups

# 3) Doğrulama — degisecek_satir 0 olmalı.
python -m scripts.zero_phi_temizlik_48
```

`--db` verilmezse `CUREMENU_DB_PATH` kullanılır. Yedek dizini kalıcı diskte olmalı (`/var/data/...`).

## Sonra
- Temizlik öncesi kopya (`healmenu-oncesi-gorev48-*.db`) eski veriyi taşır ve günlük döndürmeye girmez.
  Uygulama birkaç gün sorunsuz çalıştıktan sonra elle silinmeli:
  `rm /var/data/backups/healmenu-oncesi-gorev48-*.db`
- Günlük kopyalar (`healmenu-YYYYMMDD.db`) ve Render anlık görüntüleri eski veriyi saklama süreleri dolana kadar
  taşır: `docs/klinik/bilinen_sorunlar.md`.

## Yerel
```bash
python -m scripts.zero_phi_temizlik_48 --db healmenu.db                                   # kuru koşu
python -m scripts.zero_phi_temizlik_48 --db healmenu.db --apply --yedek-dizin backups    # KURUCU ONAYIYLA
```
