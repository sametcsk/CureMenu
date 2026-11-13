"""Görev 62 küçük ön yüz düzeltmesi (frontend hata düzeltme istisnası, kurucu onaylı) — hesap silme.

Kök neden: `profile-privacy.js` başarıda mesaj vermeden `logout('/giris')` yapıyordu; kullanıcı silmenin olup olmadığını
göremiyordu. Düzeltme: panelde mesaj, SONRA yönlendirme. `giris.html`'e dokunulmaz.
"""
from pathlib import Path


def test_hesap_silme_mesaji_yonlendirmeden_once():
    js = Path("frontend/modules/profile-privacy.js").read_text(encoding="utf-8")
    govde = js[js.index("async function deleteMyAccount"):js.index("// --- KVKK rıza durumu")]
    mesaj = govde.index("Hesabın ve verilerin silindi")
    yonlendirme = govde.index("logout('/giris')")
    assert mesaj < yonlendirme and "setTimeout(" in govde[mesaj:yonlendirme + 40]
    assert "giris.html" not in govde
