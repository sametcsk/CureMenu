"""Quota metering and subscription entitlement.

The expensive bug in a metered product is not an off-by-one, it is the read-then-write
race: two requests read the same counter, both find room, and a 200-call plan serves
260. The concurrency tests below exist specifically to keep `kota_tuket_db` a single
statement -- if someone splits the check from the increment, they turn red.

The second thing under test is that entitlement is *derived*, never trusted. A row
saying `tier='pro'` with an expiry in the past must buy nothing.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest


@pytest.fixture(autouse=True)
def _temiz_tier_onbellegi():
    """Tier limits are cached at module level; a stale cache would leak between tests."""
    import src.db.billing as billing

    billing._tier_cache = None
    yield
    billing._tier_cache = None


@pytest.fixture()
def kurulu_db(test_db_path):
    import src.database as db

    db._ensure_db()
    return test_db_path


# --------------------------------------------------------------------------
# Tier configuration
# --------------------------------------------------------------------------


def test_tier_limitleri_configden_okunur():
    from src.db.billing import tier_limitleri

    assert tier_limitleri("free")["chat"] == 20
    assert tier_limitleri("pro")["chat"] > tier_limitleri("plus")["chat"]


def test_ticari_kota_merdiveni_configde_kilitli():
    """B2C paket kurgusu: free kanca, plus standart, pro power user.

    Bu sayılar bir fiyatlandırma kararıdır ve `config/tiers.json` onların tek
    kaynağıdır. Test, fiyat sayfası ile kodun sessizce ayrışmasını engellemek için
    burada durur: limit değişecekse bilerek değişsin.
    """
    from src.db.billing import tier_limitleri

    free = tier_limitleri("free")
    plus = tier_limitleri("plus")
    pro = tier_limitleri("pro")

    assert (free["chat"], free["plan"], free["lab_scan"]) == (20, 0, 0)
    assert (plus["chat"], plus["plan"], plus["lab_scan"]) == (100, 4, 0)
    assert (pro["chat"], pro["plan"], pro["lab_scan"]) == (300, 12, 2)


def test_bilinmeyen_tier_free_plana_duser():
    """A typo in a subscription row degrades the user, it does not break the endpoint."""
    from src.db.billing import tier_limitleri

    assert tier_limitleri("altin_paket") == tier_limitleri("free")
    assert tier_limitleri(None) == tier_limitleri("free")


def test_config_okunamazsa_free_limitlerine_duser(monkeypatch):
    """A broken config must cost revenue, never hand out unlimited usage."""
    import src.db.billing as billing

    monkeypatch.setattr(billing, "TIERS_DOSYASI", "/yok/boyle/bir/dosya.json")
    billing._tier_cache = None

    limitler = billing.tier_limitleri("pro")

    assert limitler == billing._ACIL_DURUM_LIMITLERI


# --------------------------------------------------------------------------
# Entitlement
# --------------------------------------------------------------------------


def test_abonelik_yoksa_free():
    from src.db.billing import etkin_tier

    assert etkin_tier(None) == "free"


def test_suresi_gecmis_abonelik_hicbir_sey_satin_almaz():
    """The whole point of deriving entitlement: an expired row must not read as Pro."""
    from src.db.billing import etkin_tier

    dun = (datetime.now() - timedelta(days=1)).isoformat()
    abonelik = {"tier": "pro", "abonelik_durumu": "active", "bitis_at": dun}

    assert etkin_tier(abonelik) == "free"


def test_gecerli_abonelik_tierini_verir():
    from src.db.billing import etkin_tier

    yarin = (datetime.now() + timedelta(days=1)).isoformat()
    abonelik = {"tier": "pro", "abonelik_durumu": "active", "bitis_at": yarin}

    assert etkin_tier(abonelik) == "pro"


@pytest.mark.parametrize("durum", ["past_due", "canceled", "expired"])
def test_aktif_olmayan_durum_free_demektir(durum):
    from src.db.billing import etkin_tier

    yarin = (datetime.now() + timedelta(days=1)).isoformat()

    assert etkin_tier({"tier": "pro", "abonelik_durumu": durum, "bitis_at": yarin}) == "free"


def test_okunamayan_bitis_tarihi_suresi_gecmis_sayilir():
    """Fails closed: an unparseable expiry is expired, not never-expiring."""
    from src.db.billing import etkin_tier

    assert etkin_tier({"tier": "pro", "abonelik_durumu": "active", "bitis_at": "bozuk"}) == "free"


def test_abonelik_kaydedilir_ve_okunur(kurulu_db):
    from src.db.billing import abonelik_getir_db, abonelik_kaydet_db

    abonelik_kaydet_db("acc-1", "plus", iyzico_customer_ref="cust_opak_123")
    satir = abonelik_getir_db("acc-1")

    assert satir["tier"] == "plus"
    assert satir["abonelik_durumu"] == "active"
    assert satir["iyzico_customer_ref"] == "cust_opak_123"


def test_abonelik_yukseltmesi_musteri_referansini_kaybetmez(kurulu_db):
    from src.db.billing import abonelik_getir_db, abonelik_kaydet_db

    abonelik_kaydet_db("acc-2", "plus", iyzico_customer_ref="cust_opak_456")
    abonelik_kaydet_db("acc-2", "pro")

    satir = abonelik_getir_db("acc-2")
    assert satir["tier"] == "pro"
    assert satir["iyzico_customer_ref"] == "cust_opak_456"


def test_abonelik_satirinda_kart_verisi_alani_yoktur(kurulu_db):
    """Card data must have nowhere to land, not merely go unwritten."""
    import sqlite3

    conn = sqlite3.connect(kurulu_db)
    try:
        kolonlar = {row[1].lower() for row in conn.execute("PRAGMA table_info(users_premium)")}
    finally:
        conn.close()

    yasakli = {"kart_no", "card_number", "pan", "cvc", "cvv", "son_kullanma", "expiry", "bin"}
    assert not (kolonlar & yasakli)


# --------------------------------------------------------------------------
# Consumption
# --------------------------------------------------------------------------


def test_kota_tuketimi_sayaci_artirir(kurulu_db):
    from src.db.billing import kota_durumu_db, kota_tuket_db

    assert kota_tuket_db("acc-10", "chat") is True

    durum = kota_durumu_db("acc-10")
    assert durum["sayaclar"]["chat"] == 1
    assert durum["kalan"]["chat"] == 19


def test_free_plan_haftalik_plan_uretmez(kurulu_db):
    """Limit 0 bir hata değil, ticari kurgunun kendisi: plan üretimi ücretlidir."""
    from src.db.billing import kota_tuket_db

    assert [kota_tuket_db("acc-11", "plan") for _ in range(3)] == [False, False, False]


def test_limit_dolunca_tuketim_reddedilir(kurulu_db):
    """plus planı 4 plan/dönem verir; beşincisi geçmemeli."""
    from src.db.billing import abonelik_kaydet_db, kota_tuket_db

    abonelik_kaydet_db("acc-11b", "plus")
    sonuclar = [kota_tuket_db("acc-11b", "plan") for _ in range(6)]

    assert sonuclar == [True, True, True, True, False, False]


def test_reddedilen_tuketim_sayaci_artirmaz(kurulu_db):
    from src.db.billing import abonelik_kaydet_db, kota_durumu_db, kota_tuket_db

    abonelik_kaydet_db("acc-12", "pro")
    for _ in range(5):
        kota_tuket_db("acc-12", "lab_scan")

    assert kota_durumu_db("acc-12")["sayaclar"]["lab_scan"] == 2


def test_islemler_birbirinin_kotasini_yemez(kurulu_db):
    from src.db.billing import kota_durumu_db, kota_tuket_db

    kota_tuket_db("acc-13", "chat")
    kota_tuket_db("acc-13", "chat")

    durum = kota_durumu_db("acc-13")
    assert durum["sayaclar"]["chat"] == 2
    assert durum["sayaclar"]["plan"] == 0
    assert durum["sayaclar"]["lab_scan"] == 0


def test_hesaplar_birbirinin_kotasini_yemez(kurulu_db):
    from src.db.billing import kota_durumu_db, kota_tuket_db

    kota_tuket_db("acc-14", "chat")

    assert kota_durumu_db("acc-15")["sayaclar"]["chat"] == 0


def test_ucretli_plan_daha_fazla_izin_verir(kurulu_db):
    from src.db.billing import abonelik_kaydet_db, kota_tuket_db

    abonelik_kaydet_db("acc-16", "plus")
    sonuclar = [kota_tuket_db("acc-16", "plan") for _ in range(4)]

    assert all(sonuclar), "plus planı free limitinde takılmamalı"


def test_suresi_gecmis_plan_free_limitine_duser(kurulu_db):
    """Entitlement is derived at consumption time, not at subscription time."""
    from src.db.billing import abonelik_kaydet_db, kota_tuket_db

    dun = (datetime.now() - timedelta(days=1)).isoformat()
    yarin = (datetime.now() + timedelta(days=1)).isoformat()
    abonelik_kaydet_db("acc-17", "pro", bitis_at=dun)
    abonelik_kaydet_db("acc-17-gecerli", "pro", bitis_at=yarin)

    # Süresi geçmiş Pro, free'nin plan hakkını alır -- ve free plan üretmez.
    assert kota_tuket_db("acc-17", "plan") is False
    # Kontrol grubu: aynı tier süresi içindeyken aynı çağrı geçer. Böylece bu test
    # "her şey kapalı" olduğu için değil, türetme çalıştığı için yeşil kalır.
    assert kota_tuket_db("acc-17-gecerli", "plan") is True


def test_bilinmeyen_islem_sessizce_gecmez(kurulu_db):
    """An unmetered operation must fail loudly, not become free."""
    from src.db.billing import kota_tuket_db

    with pytest.raises(ValueError):
        kota_tuket_db("acc-18", "her_sey_bedava")


# --------------------------------------------------------------------------
# Concurrency -- the reason the increment is one statement
# --------------------------------------------------------------------------


def test_escomanli_istekler_limiti_asamaz(kurulu_db):
    """10 concurrent calls against a limit of 4 must let exactly 4 through.

    A read-then-write implementation passes the sequential tests above and fails
    this one. That is the whole point of it.
    """
    from src.db.billing import abonelik_kaydet_db, kota_tuket_db

    abonelik_kaydet_db("acc-20", "plus")
    with ThreadPoolExecutor(max_workers=10) as havuz:
        sonuclar = list(havuz.map(lambda _: kota_tuket_db("acc-20", "plan"), range(10)))

    assert sum(sonuclar) == 4, f"limit 4 iken {sum(sonuclar)} istek geçti"


def test_escomanli_tuketim_sonrasi_sayac_tutarli(kurulu_db):
    from src.db.billing import kota_durumu_db, kota_tuket_db

    with ThreadPoolExecutor(max_workers=8) as havuz:
        list(havuz.map(lambda _: kota_tuket_db("acc-21", "chat"), range(8)))

    assert kota_durumu_db("acc-21")["sayaclar"]["chat"] == 8


# --------------------------------------------------------------------------
# Lazy period rollover
# --------------------------------------------------------------------------


def test_donem_gecince_sayaclar_sifirlanir(kurulu_db):
    """No cron: the period rolls over on the first consumption after it elapsed."""
    from src.db.billing import abonelik_kaydet_db, kota_durumu_db, kota_tuket_db

    abonelik_kaydet_db("acc-30", "plus")
    for _ in range(4):
        assert kota_tuket_db("acc-30", "plan") is True
    assert kota_tuket_db("acc-30", "plan") is False

    gelecek = datetime.now() + timedelta(days=31)
    assert kota_tuket_db("acc-30", "plan", simdi=gelecek) is True
    assert kota_durumu_db("acc-30", simdi=gelecek)["sayaclar"]["plan"] == 1


def test_donem_icinde_sayac_sifirlanmaz(kurulu_db):
    from src.db.billing import kota_durumu_db, kota_tuket_db

    kota_tuket_db("acc-31", "chat")

    yarin = datetime.now() + timedelta(days=1)
    assert kota_durumu_db("acc-31", simdi=yarin)["sayaclar"]["chat"] == 1


def test_kota_durumu_tuketim_yapmaz(kurulu_db):
    from src.db.billing import kota_durumu_db

    kota_durumu_db("acc-32")
    kota_durumu_db("acc-32")

    assert kota_durumu_db("acc-32")["sayaclar"]["chat"] == 0


def test_kota_durumu_donem_bilgisini_verir(kurulu_db):
    from src.db.billing import kota_durumu_db

    durum = kota_durumu_db("acc-33")

    assert durum["donem_baslangic"]
    assert durum["sifirlanma_tarihi"] > durum["donem_baslangic"]
    assert durum["tier"] == "free"
