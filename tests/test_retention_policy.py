"""Görev 21b ADIM 4: eski kayıtlar silinir, yeni kayıtlar kalır; kuru çalışma yalnız sayar."""
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

import src.retention as retention
from src.db.profiles import account_id_cozumle

SIMDI = datetime(2026, 10, 5, tzinfo=timezone.utc)


def _gun(n: int) -> str:
    return (SIMDI - timedelta(days=n)).isoformat()


@pytest.fixture
def veri(client, test_db_path, monkeypatch, tmp_path):
    monkeypatch.setattr(retention, "delete_expired_user_memory", lambda *a, **k: 0)
    monkeypatch.setattr(retention, "delete_orphan_user_memory", lambda *a, **k: 0)
    tel = "5558444001"
    assert client.post("/api/register", json={"telefon": tel, "kullanici_adi": "Saklama Test", "sifre": "123456"}).status_code == 200
    acc = account_id_cozumle(tel)
    c = sqlite3.connect(test_db_path)
    for etiket, gun in (("eski", 400), ("yeni", 1)):
        c.execute("INSERT INTO interaction_logs (account_id, kullanici_adi, sayfa, istek, cevap, tarih) VALUES (?,?,?,?,?,?)",
                  (acc, "T", etiket, "i", "c", _gun(gun)))
        c.execute("INSERT INTO analytics_events (anonymous_user_id, session_id, event_name, event_time) VALUES (?,?,?,?)",
                  (etiket, "s", "e", _gun(gun)))
        c.execute("INSERT INTO llm_usage (ts, anon_user_id, feature, model) VALUES (?,?,?,?)", (_gun(gun), etiket, "f", "m"))
    for tur, gun, hedef in (("menu", 10, "kendim"), ("fridge", 1, "kendim"), ("diploma", 400, "dietitian:d1")):
        c.execute("INSERT INTO media_assets (account_id, target_key, media_type, content_type, data, byte_size, created_at) VALUES (?,?,?,?,?,?,?)",
                  (acc, hedef, tur, "image/jpeg", b"x", 1, _gun(gun)))
    # silinmiş hesabın artığı: profili olmayan account_id
    c.execute("INSERT INTO daily_macros (account_id, target_key, tarih, ogun, kalori, created_at) VALUES (?,?,?,?,?,?)",
              ("silinmis-hesap", "kendim", "2026-10-01", "lunch", 100.0, _gun(1)))
    c.commit()
    c.close()
    return test_db_path, acc


def _say(yol, sql, *p):
    with sqlite3.connect(yol) as c:
        return c.execute(sql, p).fetchone()[0]


def test_kuru_calisma_sayar_silmez(veri):
    yol, _ = veri
    rapor = retention.uygula(apply=False, simdi=SIMDI)
    assert rapor["mode"] == "dry-run"
    assert rapor["relational"]["interactions"] == 1
    assert rapor["analytics_events"] == 1 and rapor["llm_usage"] == 1
    assert rapor["fotograflar"] == 1  # yalnız 10 günlük menü; diploma hariç
    assert rapor["silinmis_hesap_satirlari"]["daily_macros"] == 1
    assert _say(yol, "SELECT COUNT(*) FROM interaction_logs WHERE sayfa='eski'") == 1
    assert _say(yol, "SELECT COUNT(*) FROM media_assets") == 3


def test_uygula_eskiyi_siler_yeniyi_tutar(veri):
    yol, acc = veri
    retention.uygula(apply=True, simdi=SIMDI)
    assert _say(yol, "SELECT COUNT(*) FROM interaction_logs WHERE sayfa='eski'") == 0
    assert _say(yol, "SELECT COUNT(*) FROM interaction_logs WHERE sayfa='yeni'") == 1
    assert _say(yol, "SELECT COUNT(*) FROM analytics_events WHERE anonymous_user_id='eski'") == 0
    assert _say(yol, "SELECT COUNT(*) FROM analytics_events WHERE anonymous_user_id='yeni'") == 1
    assert _say(yol, "SELECT COUNT(*) FROM llm_usage WHERE anon_user_id='eski'") == 0
    assert _say(yol, "SELECT COUNT(*) FROM llm_usage WHERE anon_user_id='yeni'") == 1
    kalan = {r[0] for r in sqlite3.connect(yol).execute("SELECT media_type FROM media_assets")}
    assert kalan == {"fridge", "diploma"}  # 10 günlük menü gitti; diploma ve yeni fotoğraf kaldı
    assert _say(yol, "SELECT COUNT(*) FROM daily_macros WHERE account_id='silinmis-hesap'") == 0
    assert _say(yol, "SELECT COUNT(*) FROM profiles WHERE account_id=?", acc) == 1  # profil asla silinmez


def test_ikinci_calisma_idempotent(veri):
    retention.uygula(apply=True, simdi=SIMDI)
    rapor = retention.uygula(apply=False, simdi=SIMDI)
    assert rapor["relational"]["interactions"] == 0 and rapor["llm_usage"] == 0 and rapor["fotograflar"] == 0


def test_chroma_yetim_hafiza_silinir(tmp_path, monkeypatch):
    chromadb = pytest.importorskip("chromadb")
    import src.memory as memory

    monkeypatch.setattr(memory, "CHROMA_DIR", str(tmp_path))
    var, yok = "hesap-var", "hesap-silinmis"
    col = chromadb.PersistentClient(path=str(tmp_path)).get_or_create_collection("kullanici_hafizasi")
    for i, h in enumerate((var, yok)):
        col.add(ids=[f"k{i}"], documents=["x"], embeddings=[[0.1, 0.2, 0.3]],
                metadatas=[{"account_key": memory.build_account_memory_key(h)}])
    assert memory.delete_orphan_user_memory([var], apply=False) == 1
    assert col.count() == 2
    assert memory.delete_orphan_user_memory([var], apply=True) == 1
    assert col.get()["ids"] == ["k0"]


def test_gunde_bir_kez_isareti(tmp_path, monkeypatch):
    monkeypatch.setattr(retention, "_isaret_dosyasi", lambda: tmp_path / "son")
    assert retention.bugun_calisti_mi() is False
    (tmp_path / "son").write_text("1000.0")
    assert retention.bugun_calisti_mi(simdi=1000.0 + 3600) is True
    assert retention.bugun_calisti_mi(simdi=1000.0 + 90000) is False


def _oneri(c, acc, oneri_id: str, son_gecerlilik: str) -> None:
    c.execute(
        "INSERT INTO budget_suggestions (oneri_id, account_id, target_key, tarih, plan_ref, tur, payload_json, olusturma_at, son_gecerlilik_at) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (oneri_id, acc, "kendim", "2026-09-20", "ref", "bilgi", "{}", _gun(20), son_gecerlilik),
    )


def test_suresi_dolan_butce_onerisi_7_gun_sonra_silinir_yenisi_kalir(veri):
    yol, acc = veri
    with sqlite3.connect(yol) as c:
        _oneri(c, acc, "eski-10-gun", _gun(10))  # süresi 10 gün önce doldu -> silinir
        _oneri(c, acc, "yeni-3-gun", _gun(3))  # süresi doldu ama 7 günlük pay içinde -> kalır
        _oneri(c, acc, "gelecek", (SIMDI + timedelta(days=1)).isoformat())  # hâlâ geçerli -> kalır
        _oneri(c, acc, "uygulanmis-eski", _gun(9))
        c.execute("UPDATE budget_suggestions SET durum='uygulandi' WHERE oneri_id='uygulanmis-eski'")
    kuru = retention.uygula(apply=False, simdi=SIMDI)
    assert kuru["butce_oneriler"] == 2 and kuru["sureler_gun"]["butce_oneri"] == 7
    assert _say(yol, "SELECT COUNT(*) FROM budget_suggestions") == 4  # kuru çalışma silmez
    retention.uygula(apply=True, simdi=SIMDI)
    kalan = {r[0] for r in sqlite3.connect(yol).execute("SELECT oneri_id FROM budget_suggestions")}
    assert kalan == {"yeni-3-gun", "gelecek"}
    assert retention.uygula(apply=False, simdi=SIMDI)["butce_oneriler"] == 0  # idempotent


def test_silinmis_hesabin_butce_artigi_yetim_supurmesiyle_gider(veri):
    yol, _ = veri
    with sqlite3.connect(yol) as c:
        c.execute("INSERT INTO budget_items (account_id, target_key, tarih, ad, kaynak, created_at) VALUES ('silinmis-hesap','kendim','2026-10-01','kek','atistirmalik','x')")
    retention.uygula(apply=True, simdi=SIMDI)
    assert _say(yol, "SELECT COUNT(*) FROM budget_items WHERE account_id='silinmis-hesap'") == 0
