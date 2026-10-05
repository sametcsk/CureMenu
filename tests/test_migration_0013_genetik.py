"""Görev 21b: 0013 göçü genetik_hastaliklar'ı siler, diğer alanlara dokunmaz."""
import importlib.util
import json
from pathlib import Path

_YOL = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "20261005_0013_genetik_hastaliklar_sil.py"
_spec = importlib.util.spec_from_file_location("gocu_0013", _YOL)
gocu = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gocu)


def test_alan_ana_kullanici_ve_aile_uyelerinden_silinir():
    ham = json.dumps({
        "ana_kullanici": {"ad": "A", "hastaliklar": ["diyabet"], "genetik_hastaliklar": ["x"]},
        "aile_uyeleri": [{"ad": "B", "genetik_hastaliklar": []}, {"ad": "C", "alerjiler": ["süt"]}],
    }, ensure_ascii=False)
    yeni, silinen = gocu.alani_temizle(ham)
    veri = json.loads(yeni)
    assert silinen == 1  # yalnız DOLU alanlar sayılır
    assert "genetik_hastaliklar" not in json.dumps(veri)
    assert veri["ana_kullanici"]["hastaliklar"] == ["diyabet"]
    assert veri["aile_uyeleri"][1]["alerjiler"] == ["süt"]


def test_bozuk_ya_da_bos_json_oldugu_gibi_kalir():
    assert gocu.alani_temizle("{bozuk") == ("{bozuk", 0)
    assert gocu.alani_temizle(None) == (None, 0)
    assert gocu.alani_temizle("[]") == ("[]", 0)


def test_downgrade_bos_ve_hata_vermez():
    assert gocu.downgrade() is None


def test_api_genetik_alanini_saklamaz(client):
    """Eski istemci alanı gönderse de kaydedilmez, dışa aktarmada görünmez."""
    tel = "5558333001"
    client.post("/api/register", json={"telefon": tel, "kullanici_adi": "Genetik Test", "sifre": "123456"})
    client.post("/api/login", json={"telefon": tel, "sifre": "123456"})
    assert client.post("/api/profile/save", json={
        "kullanici_adi": "Genetik Test", "ad": "Ana Profil", "yas": 40, "cinsiyet": "kadın",
        "genetik_hastaliklar": ["GENETIKSENTINEL"],
    }).status_code == 200
    assert client.post("/api/family/add", json={
        "ad": "Uye Bir", "yas": 10, "cinsiyet": "erkek", "yakinlik": "ogul",
        "genetik_hastaliklar": ["GENETIKSENTINEL"],
    }).status_code == 200
    assert "GENETIKSENTINEL" not in client.get("/api/account/export").text
