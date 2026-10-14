"""Görev 23c: tarihli öğün durumu + "yedim" anındaki besin kopyası.

- Aynı plan günü ertesi hafta işaretlenince geçen haftanın işareti EZİLMEZ.
- Plan öğünü değiştirilse (swap) ya da plan yeniden üretilse de geçmiş gün değişmez (kopyadan okunur).
- Tarif çözülemeyen "yedim" kopyası bilinmiyor taşır, 0 sayılmaz.
"""
from __future__ import annotations

from datetime import timedelta
import json

import pytest
from test_budget_api import BUGUN, GUN, _hazirla, _plan, _yedim

from src.database import artifact_kaydet
from src.db.core import get_connection
from tests.conftest import SABIT_AN

GECEN_HAFTA = (BUGUN - timedelta(days=7)).isoformat()


def _bugun_durumu(client, tarih: str | None = None) -> dict:
    r = client.get("/api/budget/today", params={"tarih": tarih} if tarih else None)
    assert r.status_code == 200, r.text
    return r.json()


def _satirlar() -> list[tuple]:
    with get_connection() as c:
        return c.execute(
            "SELECT tarih, tarih_kaynagi, durum, ogun_adi, kcal, sodyum_mg, besin_bayraklari_json "
            "FROM meal_status ORDER BY tarih, ogun"
        ).fetchall()


def _gecen_hafta_yedim(client, sabit_saat, ogun: str) -> None:
    sabit_saat.ayarla(SABIT_AN - timedelta(days=7))
    _yedim(client, ogun)
    sabit_saat.ayarla(SABIT_AN)


def test_ayni_plan_gunu_ertesi_hafta_isaretlenince_gecen_hafta_ezilmez(client, sabit_saat):
    _hazirla(client, "5554452301", "Tarih Kopya Bir")
    _gecen_hafta_yedim(client, sabit_saat, "lunch")
    _yedim(client, "lunch")

    assert [(s[0], s[1], s[2]) for s in _satirlar()] == [
        (GECEN_HAFTA, "isaret", "yedim"), (BUGUN.isoformat(), "isaret", "yedim"),
    ]
    r = client.put("/api/weekly-plan/meal-status", json={"gun": GUN, "ogun": "lunch", "durum": "yemedim"})
    assert r.status_code == 200
    assert _bugun_durumu(client, GECEN_HAFTA)["tuketilen"]["kalori"] == 700  # geçen hafta aynen
    assert _bugun_durumu(client)["tuketilen"]["kalori"] == 0  # bu hafta yemedim
    # Plan ekranı aktif döngüyü gösterir: bugünün işareti, geçen haftanınki değil.
    ozet = client.get("/api/weekly-plan/meal-status").json()
    assert next(o for o in ozet["ogunler"] if o["gun"] == GUN and o["ogun"] == "lunch")["durum"] == "yemedim"
    assert ozet["ozet"]["yemedim"] == 1 and ozet["ozet"]["yedim"] == 0


def test_isaret_sonra_swap_gecmis_gun_degeri_degismez(client, sabit_saat):
    from src.routers.profile import plan_ogun_degisimini_uygula

    _hazirla(client, "5554452302", "Tarih Kopya Iki")
    _gecen_hafta_yedim(client, sabit_saat, "lunch")
    _yedim(client, "lunch")
    with get_connection() as c:
        account_id = c.execute("SELECT account_id FROM meal_status LIMIT 1").fetchone()[0]
        plan_ogun_degisimini_uygula("5554452302", account_id, "kendim", GUN, "lunch",
                                    [{"eski": "Tavuk Pilav", "yeni": "Fırın Tavuk", "ingredients": ["tavuk", "patates"]}], c)
        # Tarif değeri sonradan değişse de kopya değişmez.
        c.execute("UPDATE verified_recipes SET kalori = 9999 WHERE recipe_id = 'r_ogle'")
        c.commit()

    gecen = _bugun_durumu(client, GECEN_HAFTA)
    assert gecen["tuketilen"]["kalori"] == 700  # geçmiş: kopya (Tavuk Pilav), yeni yemek değil
    assert [k["ad"] for k in gecen["tuketilen"]["kalemler"]] == ["Tavuk Pilav"]
    # Bugünün (aktif döngü) işareti silindi: o gün artık yeni yemek var ve girilmedi.
    bugun = _bugun_durumu(client)
    assert bugun["tuketilen"]["kalori"] == 0
    assert any(o["ogun"] == "lunch" and o["ad"] == "Fırın Tavuk" and o["durum"] is None
               for o in bugun["planlanan_kalan"]["ogunler"])
    assert [s[0] for s in _satirlar()] == [GECEN_HAFTA]  # geçmiş işaret SİLİNMEDİ


def test_plan_yeniden_uretilince_gecmis_gunler_gorunur(client, sabit_saat):
    _hazirla(client, "5554452303", "Tarih Kopya Uc")
    _gecen_hafta_yedim(client, sabit_saat, "lunch")
    _yedim(client, "lunch")

    yeni = _plan()
    for gun in yeni["days"]:
        gun["lunch"] = "Fırın Tavuk"
        gun["meal_details"]["lunch"] = {"name": "Fırın Tavuk", "ingredients": ["x"]}
    artifact_kaydet("5554452303", "kendim", "weekly_plan", json.dumps({"plan": yeni}, ensure_ascii=False))

    assert _bugun_durumu(client, GECEN_HAFTA)["tuketilen"]["kalori"] == 700
    bugun = _bugun_durumu(client)
    assert bugun["tuketilen"]["kalori"] == 700  # bugün eski plandan "yedim": kopyası sayılır
    # Aynı öğün yeni planda tekrar "kalan" görünmez (çift sayım/çift plan yok).
    assert not any(o["ogun"] == "lunch" for o in bugun["planlanan_kalan"]["ogunler"])


def test_tarif_cozulemeyen_yedim_kopyasi_bilinmiyor_tasir_sifir_degil(client):
    _hazirla(client, "5554452304", "Tarih Kopya Dort")
    with get_connection() as c:
        c.execute("DELETE FROM verified_recipes WHERE recipe_id = 'r_ogle'")
        c.commit()
    _yedim(client, "lunch")
    _yedim(client, "breakfast")  # Menemen: kalori var, sodyum bilinmiyor

    satirlar = {s[3]: s for s in _satirlar()}
    pilav = satirlar["Tavuk Pilav"]
    assert pilav[4] is None and pilav[5] is None  # NULL, 0 değil
    assert set(json.loads(pilav[6])["bilinmiyor"]) == {"kcal", "sodyum_mg", "potasyum_mg", "fosfor_mg"}
    menemen = satirlar["Menemen"]
    assert menemen[4] == 500 and menemen[5] is None

    t = _bugun_durumu(client)["tuketilen"]
    assert t["kalori"] == 500 and t["kalori_bilinmeyen_kalem"] == 1
    assert t["sodyum_bilinmeyen_kalem"] == 2 and t["alt_sinir"] is True


def test_tarihsiz_eski_kayit_hesaba_girmez(client):
    _hazirla(client, "5554452305", "Tarih Kopya Bes")
    _yedim(client, "lunch")
    with get_connection() as c:
        c.execute("UPDATE meal_status SET tarih = NULL, tarih_kaynagi = 'eski_kayit'")
        c.commit()

    d = _bugun_durumu(client)
    assert d["tuketilen"]["kalori"] == 0 and d["tuketilen"]["kalemler"] == []
    ozet = client.get("/api/weekly-plan/meal-status").json()["ozet"]
    assert ozet["yedim"] == 0


def test_0019_mevcut_porsiyonu_silmez_eski_kayit_yapar(tmp_path, monkeypatch):
    import sqlite3

    from alembic import command
    from alembic.config import Config

    db_file = tmp_path / "g0019.db"
    monkeypatch.setenv("CUREMENU_DB_PATH", str(db_file))
    config = Config()
    config.set_main_option("script_location", "alembic")
    command.upgrade(config, "20261014_0018")
    with sqlite3.connect(str(db_file)) as c:
        c.execute("INSERT INTO budget_portions (account_id, target_key, plan_ref, gun, ogun, oran, updated_at) "
                  "VALUES ('a', 'kendim', 'r', 1, 'lunch', 0.8, '2026-10-13T10:00:00')")
    command.upgrade(config, "20261014_0019")
    with sqlite3.connect(str(db_file)) as c:
        assert c.execute("SELECT oran, tarih, tarih_kaynagi FROM budget_portions").fetchall() == [(0.8, None, "eski_kayit")]
    command.downgrade(config, "20261014_0018")
    with sqlite3.connect(str(db_file)) as c:
        assert "tarih" not in {r[1] for r in c.execute("PRAGMA table_info(budget_portions)")}
        assert c.execute("SELECT COUNT(*) FROM budget_portions").fetchone()[0] == 1


def test_onayli_porsiyon_yalniz_o_tarih_icin_gecerli(client, sabit_saat):
    """Bu hafta %80 onaylandı -> gelecek hafta aynı gün %100; geçmiş günün kopyası %80 ile kalır."""
    from src.db.budget import porsiyon_yaz_db
    from src.db.meal_status import plan_ref

    _hazirla(client, "5554452306", "Tarih Kopya Alti")
    with get_connection() as c:
        account_id = c.execute("SELECT account_id FROM saved_artifacts WHERE artifact_type = 'weekly_plan'").fetchone()[0]
        porsiyon_yaz_db(account_id, "kendim", plan_ref(_plan()), GUN, "lunch", 0.8, BUGUN.isoformat(), conn=c)
        # Tarihsiz eski porsiyon kaydı (göç öncesi) hesaba girmez.
        c.execute("INSERT INTO budget_portions (account_id, target_key, plan_ref, gun, ogun, oran, updated_at) "
                  "VALUES (?, 'kendim', ?, ?, 'dinner', 0.7, '2026-10-01T10:00:00')", (account_id, plan_ref(_plan()), GUN))
        c.commit()
    _yedim(client, "lunch")
    bugun = _bugun_durumu(client)
    assert bugun["tuketilen"]["kalori"] == 560  # 700 x 0.8
    assert next(o for o in bugun["planlanan_kalan"]["ogunler"] if o["ogun"] == "dinner")["porsiyon_orani"] == 1.0

    sabit_saat.ayarla(SABIT_AN + timedelta(days=7))
    gelecek = _bugun_durumu(client)
    ogle = next(o for o in gelecek["planlanan_kalan"]["ogunler"] if o["ogun"] == "lunch")
    assert ogle["porsiyon_orani"] == 1.0 and ogle["kalori"] == 700
    gecmis = _bugun_durumu(client, BUGUN.isoformat())
    assert gecmis["tuketilen"]["kalori"] == 560
    with get_connection() as c:
        assert c.execute("SELECT porsiyon_orani FROM meal_status").fetchone()[0] == 0.8


@pytest.fixture(autouse=True)
def _saat(sabit_saat):
    return sabit_saat


def test_0018_mevcut_satiri_eski_kayit_yapar_ve_geri_alinabilir(tmp_path, monkeypatch):
    """Göç YALNIZ şemadır: mevcut satır tarih=NULL + 'eski_kayit' olur (sessizce tarih yazılmaz)."""
    import sqlite3

    from alembic import command
    from alembic.config import Config

    db_file = tmp_path / "g0018.db"
    monkeypatch.setenv("CUREMENU_DB_PATH", str(db_file))
    config = Config()
    config.set_main_option("script_location", "alembic")

    command.upgrade(config, "20261008_0017")
    with sqlite3.connect(str(db_file)) as c:
        c.execute("INSERT INTO meal_status (account_id, target_key, plan_ref, gun, ogun, durum, updated_at) "
                  "VALUES ('a', 'kendim', 'r', 2, 'lunch', 'yedim', '2026-09-30T21:16:47')")
    command.upgrade(config, "20261014_0018")
    with sqlite3.connect(str(db_file)) as c:
        assert c.execute("SELECT tarih, tarih_kaynagi, kcal FROM meal_status").fetchall() == [(None, "eski_kayit", None)]
        # Aynı (plan_ref, gun, ogun) farklı tarihte ikinci satır artık yazılabilir.
        c.execute("INSERT INTO meal_status (account_id, target_key, plan_ref, gun, ogun, durum, updated_at, tarih) "
                  "VALUES ('a', 'kendim', 'r', 2, 'lunch', 'yedim', '2026-10-14T09:00:00', '2026-10-14')")

    command.downgrade(config, "20261008_0017")
    with sqlite3.connect(str(db_file)) as c:
        kolonlar = {r[1] for r in c.execute("PRAGMA table_info(meal_status)")}
        assert "tarih" not in kolonlar and "kcal" not in kolonlar
        assert c.execute("SELECT COUNT(*) FROM meal_status").fetchone()[0] == 1  # kayıplı: en yenisi kalır


def _turet():
    import importlib.util
    from pathlib import Path

    yol = Path(__file__).resolve().parents[1] / "scripts" / "oneoff" / "meal_status_tarih_turet.py"
    spec = importlib.util.spec_from_file_location("meal_status_tarih_turet", yol)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul.tarih_turet


def test_turetme_belirsizlikte_null_birakir():
    tarih_turet = _turet()
    plan = _plan()
    assert tarih_turet(plan, 2, "2026-10-14T12:00:00") == ("2026-10-14", "turetilen")
    assert tarih_turet(plan, 2, "2026-10-17T12:00:00") == ("2026-10-14", "turetilen")  # 3 gün sonra işaretlendi
    # 22:30: yerel okuma Çarşamba, UTC okuma İstanbul'da Perşembe -> Perşembe için iki farklı tarih.
    assert tarih_turet(plan, 3, "2026-10-14T22:30:00") == (None, "saat_dilimi_belirsiz")
    assert tarih_turet(plan, 2, "2026-10-14T22:30:00") == ("2026-10-14", "turetilen")  # iki okuma aynı
    assert tarih_turet(None, 2, "2026-10-14T12:00:00") == (None, "plan_yok")
    assert tarih_turet(plan, 2, "bozuk") == (None, "damga_okunamadi")
    assert tarih_turet(plan, 9, "2026-10-14T12:00:00") == (None, "eslesme_yok")
