# Ayrı görev: diyetisyene bağlı kullanıcıda yönlendirme metnini gizleme

Görev 44 (8 Kasım 2026), kurucu kararı. Hastalık kombinasyonu notlarında (`src/rules/hastalik_kombinasyonlari.json`,
`tur: yonlendir`) "kişiye özel planlama için diyetisyenine ya da hekimine danış" metni çıkar.

Bir diyetisyene zaten bağlı kullanıcıya bu yönlendirmeyi göstermek gereksizdir. Bu görevde YAPILMADI:
- Kullanıcı–diyetisyen bağı verisi (B2B paneli) henüz karar kartına bağlı değil.
- Yapılacak: `kombinasyon_notlari` çağıran yerde bağlı-diyetisyen bilgisi varsa yalnız `yonlendir` satırları gizlenir;
  `motor_notu` satırları kalır. Hiçbir not kullanıcıdan saklanarak seviyeyi gevşetmez (seviye notlardan etkilenmez).
- Ön koşul: diyetisyen paneli görevi (Faz 2 B2B) ve `mentor-architect` diyagramı.
