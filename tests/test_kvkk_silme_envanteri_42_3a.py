"""Görev 42-3a: KVKK hesap silmesi, kullanıcıya bağlı HER tabloyu kapsar.

Tablo listesi elle yazılmaz, ŞEMADAN türetilir (`sqlite_master` + `PRAGMA table_info` +
`PRAGMA foreign_key_list`). Yeni bir kullanıcı tablosu eklenip silme yoluna eklenmezse bu test
kırmızıya döner. Her tabloya şemanın CHECK kısıtlarından türetilmiş geçerli bir satır yazılır,
`delete_account_relational_db` router'ın verdiği takma kimliklerle çağrılır, sonra o hesaba ait
satır sayısı her tabloda 0 olmalıdır.
"""

import itertools
import re
import sqlite3

import pytest

HESAP = "acc-kvkk-envanter"
BASKA_HESAP = "acc-kvkk-baska"

# Hesap anahtarı sütunu -> silme anında router'ın (src/routers/privacy.py) o sütun için kullandığı değer.
# Tablo değil SÜTUN kuralıdır; tablolar şemadan bulunur.
def _anahtar_degeri(sutun: str, hesap: str) -> str:
    from src.analytics import pseudonymous_account_id
    from src.llm_telemetry import anonymize_account

    return {
        "account_id": hesap,
        "user_id": hesap,  # consent_records
        "anon_hesap": anonymize_account(hesap),  # mesaj_geri_bildirim
        "anon_user_id": anonymize_account(hesap),  # llm_usage
        "anonymous_user_id": pseudonymous_account_id(hesap),  # analytics_events
    }[sutun]


ANAHTAR_SUTUNLARI = ("account_id", "user_id", "anon_hesap", "anon_user_id", "anonymous_user_id")

# Adı hesaba benzeyen ama hesap anahtarı OLMAYAN sütunlar (görünür gerekçeyle).
ANAHTAR_OLMAYAN_BENZER_SUTUNLAR = {
    "kullanici_adi": "görünen ad; profiles satırıyla birlikte silinir, anahtar değil",
    "hesaplanabilir": "user_goals bayrağı (hedef hesaplanabilir mi); 'hesap' yalnız ad benzerliği",
    "telefon": "yalnız profiles'ta; profil satırı account_id ile silinir (bu testte kanıtlanır)",
    "email": "yalnız profiles'ta; profil satırı account_id ile silinir (bu testte kanıtlanır)",
    "dietitian_id": (
        "dietitians: satır account_id ile silinir; dietitian_clients: privacy.py diyetisyen kimliğiyle de siler. "
        "budget_overrides.dietitian_id: Görev 60'ta çözülecek: NULL'lama kararı verildi "
        "(diyetisyen hesabı silinince NULL; satır danışana ait, silinmez)"
    ),
    "onaylayan_dietitian_id": (
        "Görev 60'ta çözülecek: NULL'lama kararı verildi (diyetisyen hesabı silinince NULL; onay durumu ve "
        "tarihi korunur, arayüzde 'silinmiş hesap'; satır danışana ait, silinmez)"
    ),
}
# Kapsam dışı tablolar (görünür gerekçeyle). Şu an boş: kullanıcıya bağlı her tablo silinmeli.
KAPSAM_DISI_TABLOLAR: dict[str, str] = {}

_SAYAC = itertools.count(1)
_BENZER = re.compile(
    r"(account|user|hesap|anon|kullanici|telefon|email|dietitian|owner|client|created_by)", re.IGNORECASE
)


def _tablolar(conn) -> list[str]:
    return [
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
            "AND name != 'alembic_version' ORDER BY name"
        )
    ]


def _check_degeri(tablo_sql: str, sutun: str):
    """`sutun IN ('a', 'b')` ya da `sutun IN (-1, 1)` CHECK'inden ilk izinli değer."""
    m = re.search(rf"\b{sutun}\s+IN\s*\(([^)]*)\)", tablo_sql, re.IGNORECASE)
    if not m:
        return None
    ilk = m.group(1).split(",")[0].strip()
    return ilk.strip("'") if ilk.startswith("'") else int(ilk)


def _satir_yaz(conn, tablo: str, sabit: dict) -> None:
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE name=?", (tablo,)).fetchone()[0]
    adlar, degerler = list(sabit), list(sabit.values())
    for _cid, ad, tur, notnull, varsayilan, pk in conn.execute(f"PRAGMA table_info({tablo})"):
        metin_pk = pk and "INT" not in tur.upper()  # TEXT PRIMARY KEY notnull bayrağı taşımaz, NULL kalmasın
        if ad in sabit or not (notnull or metin_pk) or varsayilan is not None:
            continue
        izinli = _check_degeri(sql, ad)
        if izinli is not None:
            adlar.append(ad)
            degerler.append(izinli)
        elif not (pk and "INT" in tur.upper()):
            tur = tur.upper()
            adlar.append(ad)
            degerler.append(
                1 if "INT" in tur else 1.0 if ("REAL" in tur or "FLOA" in tur) else b"x" if "BLOB" in tur else f"{tablo}-{ad}-{next(_SAYAC)}"
            )
    conn.execute(
        f"INSERT INTO {tablo} ({', '.join(adlar)}) VALUES ({', '.join('?' * len(adlar))})", degerler
    )


def _kullanici_tablolari(conn) -> tuple[dict[str, str], dict[str, tuple[str, str, str]]]:
    """(doğrudan: tablo -> anahtar sütun), (dolaylı: çocuk -> (fk sütunu, ebeveyn, ebeveyn sütunu))."""
    dogrudan: dict[str, str] = {}
    for tablo in _tablolar(conn):
        sutunlar = [r[1] for r in conn.execute(f"PRAGMA table_info({tablo})")]
        anahtarlar = [s for s in sutunlar if s in ANAHTAR_SUTUNLARI]
        if anahtarlar:
            dogrudan[tablo] = anahtarlar[0]
    dolayli: dict[str, tuple[str, str, str]] = {}
    for tablo in _tablolar(conn):
        if tablo in dogrudan:
            continue
        for fk in conn.execute(f"PRAGMA foreign_key_list({tablo})"):
            ebeveyn, kendi, hedef = fk[2], fk[3], fk[4]
            if ebeveyn in dogrudan:
                dolayli[tablo] = (kendi, ebeveyn, hedef)
    return dogrudan, dolayli


@pytest.fixture()
def envanter_db(test_db_path, monkeypatch):
    from src.config import settings
    import src.database as db

    monkeypatch.setattr(settings, "CUREMENU_ANALYTICS_HASH_KEY", "kvkk-envanter-test-anahtari")
    db._ensure_db()
    return test_db_path


def test_hesap_anahtari_sutunlari_siniflandirilmis(envanter_db):
    """Adı hesaba benzeyen her sütun ya anahtar listesinde ya da gerekçeli istisnada olmalı."""
    conn = sqlite3.connect(envanter_db)
    try:
        siniflanmamis = sorted(
            f"{t}.{r[1]}"
            for t in _tablolar(conn)
            for r in conn.execute(f"PRAGMA table_info({t})")
            if _BENZER.search(r[1])
            and r[1] not in ANAHTAR_SUTUNLARI
            and r[1] not in ANAHTAR_OLMAYAN_BENZER_SUTUNLAR
        )
    finally:
        conn.close()
    assert siniflanmamis == [], f"Hesap anahtarı mı değil mi, sınıflandırın: {siniflanmamis}"


def test_hesap_silme_kullaniciya_bagli_her_tabloyu_kapsar(envanter_db):
    from src.analytics import pseudonymous_account_id
    from src.db.baglanti import get_connection
    from src.db.privacy import delete_account_relational_db
    from src.llm_telemetry import anonymize_account

    with get_connection() as conn:
        dogrudan, dolayli = _kullanici_tablolari(conn)
        assert "profiles" in dogrudan and "decision_events" in dolayli  # türetme çalışıyor mu
        ebeveyn_degerleri: dict[tuple[str, str], list] = {}
        for hesap in (HESAP, BASKA_HESAP):
            _satir_yaz(conn, "profiles", {"account_id": hesap, "telefon": None, "email": None})
            for tablo, sutun in dogrudan.items():
                if tablo == "profiles":
                    continue
                _satir_yaz(conn, tablo, {sutun: _anahtar_degeri(sutun, hesap)})
            for cocuk, (kendi, ebeveyn, hedef) in dolayli.items():
                deger = conn.execute(
                    f"SELECT {hedef} FROM {ebeveyn} WHERE {dogrudan[ebeveyn]} = ? LIMIT 1",
                    (_anahtar_degeri(dogrudan[ebeveyn], hesap),),
                ).fetchone()[0]
                ebeveyn_degerleri.setdefault((cocuk, hesap), []).append(deger)
                _satir_yaz(conn, cocuk, {kendi: deger})
        conn.commit()

    delete_account_relational_db(
        HESAP,
        analytics_anon_id=pseudonymous_account_id(HESAP),
        llm_anon_id=anonymize_account(HESAP),
    )

    kalan, baskasi_silindi = {}, {}
    with get_connection() as conn:
        for tablo, sutun in dogrudan.items():
            if tablo in KAPSAM_DISI_TABLOLAR:
                continue
            for hesap, hedef_sozluk in ((HESAP, kalan), (BASKA_HESAP, baskasi_silindi)):
                sayi = conn.execute(
                    f"SELECT COUNT(*) FROM {tablo} WHERE {sutun} = ?", (_anahtar_degeri(sutun, hesap),)
                ).fetchone()[0]
                if (hesap == HESAP and sayi) or (hesap == BASKA_HESAP and not sayi):
                    hedef_sozluk[tablo] = sayi
        for cocuk, (kendi, _e, _h) in dolayli.items():
            for hesap, hedef_sozluk in ((HESAP, kalan), (BASKA_HESAP, baskasi_silindi)):
                degerler = ebeveyn_degerleri[(cocuk, hesap)]
                sayi = conn.execute(
                    f"SELECT COUNT(*) FROM {cocuk} WHERE {kendi} IN ({','.join('?' * len(degerler))})", degerler
                ).fetchone()[0]
                if (hesap == HESAP and sayi) or (hesap == BASKA_HESAP and not sayi):
                    hedef_sozluk[cocuk] = sayi
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []

    assert kalan == {}, f"KVKK: hesap silindi ama bu tablolarda satırı kaldı: {kalan}"
    assert baskasi_silindi == {}, f"Başka hesabın satırı silindi: {baskasi_silindi}"
