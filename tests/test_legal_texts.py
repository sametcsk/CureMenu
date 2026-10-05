"""Sürümlü hukuki metinler (Görev 21c): v1 dosyaları değişmez, yer tutucular config'ten dolar, sayfalar herkese açık."""
import hashlib

import pytest

from src.config import settings
from src.privacy import legal

# Yayımlanmış bir sürüm DEĞİŞTİRİLMEZ: metin değişecekse yeni dosya (-v2) eklenir.
V1_OZETLERI = {
    "aile-beyan-v1": "d83e9b7d00ca9053b57e3888e7c89342007b82cb497d52536e9d9c610f426434",
    "aydinlatma-v1": "4c0a003781a7f0a578c2d3fc0f4d8f6e0183dc30a72e87172806f6868730a4e0",
    "gizlilik-v1": "9c39dc09956f909ccdd4b5668d4b2bed262da9b0f7aa56c5c3907858879ef73d",
    "kullanim-kosullari-v1": "00c66e9f24225e499f220a388999adf449f0f553306f1131fb9f1ebf09ac30c8",
    "riza-saglik-v1": "dce95236c3593f3c58b17fdfe47ab4297c124d40b043305a59fd3f26513fac64",
    "riza-yurtdisi-v1": "c787e541ad618028b207c4abdda74476fb6f778f0cda0c553a59660380c5c31e",
}


@pytest.mark.parametrize("surum", sorted(V1_OZETLERI))
def test_v1_metni_degismemis(surum):
    ham = (legal.LEGAL_DIR / f"{surum}.md").read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(ham).hexdigest() == V1_OZETLERI[surum], (
        f"{surum} değiştirilmiş: yayımlanmış sürüm düzenlenmez, yeni sürüm dosyası ekleyin"
    )


def test_riza_surumleri_ve_onyazi_tutarli():
    surumler = legal.riza_guncel_surumleri()
    assert surumler == {
        "aydinlatma_okundu": "aydinlatma-v1",
        "kullanim_kosullari": "kullanim-kosullari-v1",
        "saglik": "riza-saglik-v1",
        "yurtdisi": "riza-yurtdisi-v1",
        "aile_beyan": "aile-beyan-v1",
    }
    for surum in [*surumler.values(), "gizlilik-v1"]:
        metin = legal.metin_getir(surum)
        assert metin["surum"] == surum and metin["yururluk"] == "2026-10-05"


def test_riza_metni_kisaltilmamis():
    metin = legal.metin_getir("riza-saglik-v1")["metin"]
    assert "açık rıza veriyorum" in metin and "verilerimin silinmesini talep edebileceğimi biliyorum" in metin
    assert "açık rıza veriyorum" in legal.metin_getir("riza-yurtdisi-v1")["metin"]


def test_kullanim_kosullari_taslak_isaretli():
    metin = legal.metin_getir("kullanim-kosullari-v1")
    assert metin["durum"] == "taslak" and "TASLAK" in metin["metin"]


def test_yer_tutucular_configten_dolar(monkeypatch):
    monkeypatch.setattr(settings, "LEGAL_CONTROLLER_NAME", "Örnek Ltd.")
    monkeypatch.setattr(settings, "LEGAL_CONTACT_EMAIL", "kvkk@ornek.test")
    monkeypatch.setattr(settings, "LEGAL_ACCOUNT_DELETE_DAYS", 45)
    metin = legal.metin_getir("aydinlatma-v1")["metin"]
    assert "Örnek Ltd." in metin and "kvkk@ornek.test" in metin and "45 gün" in metin
    assert "{{" not in metin


def test_bilinmeyen_yer_tutucu_hata_verir():
    with pytest.raises(ValueError):
        legal.yer_tutucularini_doldur("{{GOOGLE_API_KEY}}")


def test_surum_gecerliligi():
    assert legal.surum_gecerli_mi("saglik", "riza-saglik-v1")
    assert not legal.surum_gecerli_mi("saglik", "riza-saglik-v0")
    assert not legal.surum_gecerli_mi("saglik", "riza-yurtdisi-v1")
    assert not legal.surum_gecerli_mi("bilinmeyen", "riza-saglik-v1")


def test_yeni_surum_dosyasi_guncel_olur(tmp_path, monkeypatch):
    for ad in ("riza-saglik-v1.md", "riza-saglik-v2.md"):
        (tmp_path / ad).write_text(
            f"---\nversion: {ad[:-3]}\nyururluk: 2027-01-01\nbaslik: x\n---\nmetin", encoding="utf-8"
        )
    monkeypatch.setattr(legal, "LEGAL_DIR", tmp_path)
    legal._surumler.cache_clear()
    try:
        assert legal.guncel_surum("riza-saglik") == "riza-saglik-v2"
        assert not legal.surum_gecerli_mi("saglik", "riza-saglik-v1")
    finally:
        legal._surumler.cache_clear()


@pytest.mark.parametrize("yol,surum", [
    ("/aydinlatma", "aydinlatma-v1"),
    ("/gizlilik", "gizlilik-v1"),
    ("/kullanim-kosullari", "kullanim-kosullari-v1"),
])
def test_sayfa_ve_api_giris_olmadan_acik(client, yol, surum):
    sayfa = client.get(yol)
    assert sayfa.status_code == 200 and "yasal.js" in sayfa.text
    veri = client.get(f"/api/legal{yol}").json()
    assert veri["surum"] == surum and veri["yururluk"] and veri["metin"]


def test_bilinmeyen_metin_404(client):
    assert client.get("/api/legal/yok").status_code == 404
    assert client.get("/api/legal/aydinlatma?surum=aydinlatma-v99").status_code == 404
