"""Görev 21b ADIM 5: dışa aktarma ve hesap silme tam kapsam; e-posta/ad güncelleme."""
import sqlite3

import pytest


def test_export_email_ve_hafiza_icerir(client, monkeypatch):
    import src.routers.privacy as rp

    monkeypatch.setattr(rp, "export_account_memory", lambda *a, **k: [{"metin": "tercih notu", "olusturma_epoch": 1}])
    client.post("/api/register", json={"telefon": "5558555001", "email": "Export@Example.Test", "kullanici_adi": "Ihrac Test", "sifre": "123456"})
    payload = client.get("/api/account/export").json()
    assert payload["profile"]["email"] == "export@example.test"
    assert payload["user_memory"] == [{"metin": "tercih notu", "olusturma_epoch": 1}]


def test_export_hafiza_okunamazsa_eksik_dosya_verilmez(client, monkeypatch):
    import src.routers.privacy as rp

    def _patla(*args, **kwargs):
        raise RuntimeError("chroma kapalı")

    monkeypatch.setattr(rp, "export_account_memory", _patla)
    client.post("/api/register", json={"telefon": "5558555002", "kullanici_adi": "Ihrac Iki", "sifre": "123456"})
    assert client.get("/api/account/export").status_code == 503


def test_eposta_ve_ad_guncelle(client):
    client.post("/api/register", json={"telefon": "5558555003", "email": "a@example.test", "kullanici_adi": "Ilk Ad", "sifre": "123456"})
    client.post("/api/register", json={"telefon": "5558555004", "email": "b@example.test", "kullanici_adi": "Diger Ad", "sifre": "123456"})
    client.post("/api/login", json={"telefon": "5558555003", "sifre": "123456"})

    yanlis = client.put("/api/account/contact", json={"sifre": "yanlis123", "email": "yeni@example.test"})
    assert yanlis.status_code == 403 and yanlis.json()["code"] == "sifre_hatali"  # Görev 72 K7a: 401 yalnız oturum
    assert client.put("/api/account/contact", json={"sifre": "123456", "email": "B@example.test"}).status_code == 409
    assert client.put("/api/account/contact", json={"sifre": "123456"}).status_code == 422
    ok = client.put("/api/account/contact", json={"sifre": "123456", "email": "Yeni@Example.Test", "kullanici_adi": "Yeni Ad"})
    assert ok.status_code == 200 and ok.json()["email_degisti"] is True
    profil = client.get("/api/account/export").json()["profile"]
    assert profil["email"] == "yeni@example.test" and profil["kullanici_adi"] == "Yeni Ad"


def test_eposta_ile_kayitli_hesapta_oturum_yeni_eposta_ile_surer(client):
    client.post("/api/register", json={"email": "sadece@example.test", "kullanici_adi": "Eposta Hesap", "sifre": "123456"})
    assert client.put("/api/account/contact", json={"sifre": "123456", "email": "tasindi@example.test"}).status_code == 200
    assert client.get("/api/account/export").status_code == 200  # çerez yeni kimlikle yenilendi


def test_silme_sonrasi_chroma_ve_medya_kalintisi_yok(client, tmp_path, monkeypatch):
    chromadb = pytest.importorskip("chromadb")
    import src.memory as memory
    from src.config import settings
    from src.db.media import media_kaydet

    monkeypatch.setattr(memory, "CHROMA_DIR", str(tmp_path))
    tel, baska = "5558555005", "5558555006"
    client.post("/api/register", json={"telefon": tel, "kullanici_adi": "Silinecek", "sifre": "123456"})
    media_kaydet(tel, "kendim", "menu", b"\xff\xd8\xff\xe0x", content_type="image/jpeg")
    col = chromadb.PersistentClient(path=str(tmp_path)).get_or_create_collection("kullanici_hafizasi")
    for i, h in enumerate((tel, baska)):
        col.add(ids=[f"k{i}"], documents=["not"], embeddings=[[0.1, 0.2, 0.3]],
                metadatas=[{"account_key": memory.build_account_memory_key(h), "created_at_epoch": 1}])

    yanit = client.request("DELETE", "/api/account", json={"sifre": "123456", "confirmation": "DELETE"})

    assert yanit.status_code == 200, yanit.text
    assert col.get()["ids"] == ["k1"]  # yalnız başkasının kaydı kaldı
    with sqlite3.connect(settings.CUREMENU_DB_PATH) as c:
        assert c.execute("SELECT COUNT(*) FROM media_assets").fetchone()[0] == 0
