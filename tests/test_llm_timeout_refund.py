"""LLM hata toleransı: sınırlı zaman aşımı ve haksız kota yanmasına karşı iade.

İki ayrı arıza, tek sprint.

**Zaman aşımı.** `build_llm` sağlayıcı istemcisini varsayılanlarıyla kuruyordu:
`timeout=None`, `max_retries=6`. Yani asılı kalan tek bir Gemini bağlantısının üst
sınırı yoktu. Dağıtım `--workers 1` ile koşuyor ve ölçülen sekiz ucun tamamı
`async def` içinden **senkron** `invoke` çağırıyor; dolayısıyla asılı tek bir çağrı
yavaş bir istek değil, donmuş bir sunucudur. Altı sessiz yeniden deneme de bir
sağlayıcı kesintisini altıya katlayarak kesintiye yük bindirir.

**İade.** `src/quota_gate.py` başlığı kapının "tüm iade makinesini gereksiz
kıldığını" söylüyordu. Bu doğru değil: kota LLM'e dokunulmadan **önce** commit
ediliyor (`src/db/billing.py`, `kota_tuket_db`). Sağlayıcı 503 verdiğinde ya da
zaman aşımına uğradığında kullanıcı bir hakkını ödüyor ve karşılığında hiçbir şey
almıyor. Kapı yalnızca "parası harcanmamış istek kota yakmasın" sözünü tutar;
"parası harcandı ama ürün üretilmedi" durumunu kapsamaz.

İadenin tetikleyicisi bilinçli olarak **yanıt durum kodudur**, istisna tipi değil.
Router'lar sağlayıcı hatasını kendi gövdelerinde `except Exception` ile yakalayıp
503'ü kendileri döndürüyor (`src/routers/tools.py:807-809`), dolayısıyla uygulama
seviyesindeki bir `exception_handler` hiçbir zaman ateşlenmezdi. 5xx "kullanıcı
hiçbir şey almadı" demenin gözlemlenebilir ve tek biçimli yoludur.

422 iade **etmez** ve bu ticari bir karardır: fail-closed bir 422, üretim artı en
fazla iki onarım denemesi demektir; para gerçekten harcanmıştır. İade edilseydi
kullanıcı bizim hesabımıza bedava LLM çağrısı yakabilirdi.
"""

from datetime import datetime, timedelta

import pytest

from test_api import login_with_profile


@pytest.fixture(autouse=True)
def _temiz_tier_onbellegi():
    import src.db.billing as billing

    billing._tier_cache = None
    yield
    billing._tier_cache = None


# --------------------------------------------------------------------------
# 1. Sağlayıcı istemcisinin sınırları
# --------------------------------------------------------------------------


@pytest.mark.llm_istemci_yapilandirmasi
def test_build_llm_sonlu_zaman_asimi_kurar():
    """`timeout=None` tek bir asılı bağlantıya sunucuyu süresiz tutturur."""
    from src.llm import build_llm

    istemci = build_llm("gemini-3.1-flash-lite")

    assert istemci.timeout is not None, "sağlayıcı çağrısının üst sınırı yok"
    assert 0 < istemci.timeout <= 120


@pytest.mark.llm_istemci_yapilandirmasi
def test_build_llm_yeniden_denemeyi_sinirlar():
    """Altı sessiz yeniden deneme bir kesintiyi altıya katlar."""
    from src.llm import build_llm

    istemci = build_llm("gemini-3.1-flash-lite")

    assert istemci.max_retries <= 2


# --------------------------------------------------------------------------
# 2. İade ilkesi (saf karar fonksiyonu)
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "durum, beklenen",
    [
        (200, False),
        (201, False),
        (401, False),
        (422, False),  # fail-closed: LLM gerçekten çalıştı, para harcandı
        (429, False),
        (500, True),
        (502, True),
        (503, True),
        (504, True),
    ],
)
def test_iade_yalnizca_5xx_icin_gerekir(durum, beklenen):
    from src.quota_gate import iade_gerekir_mi

    assert iade_gerekir_mi(durum) is beklenen


# --------------------------------------------------------------------------
# 3. Veri katmanı: iade ilkeli (primitive)
# --------------------------------------------------------------------------


def test_iade_sayaci_azaltir(test_db_path):
    from src.db.billing import kota_durumu_db, kota_iade_et_db, kota_tuket_db

    an = datetime.now()
    assert kota_tuket_db("acc-iade-1", "chat", simdi=an) is True

    assert kota_iade_et_db("acc-iade-1", "chat", an.isoformat()) is True

    assert kota_durumu_db("acc-iade-1")["sayaclar"]["chat"] == 0


def test_iade_sifirin_altina_inmez(test_db_path):
    """Çift iade bedava hak üretemez."""
    from src.db.billing import kota_durumu_db, kota_iade_et_db, kota_tuket_db

    an = datetime.now()
    kota_tuket_db("acc-iade-2", "chat", simdi=an)

    assert kota_iade_et_db("acc-iade-2", "chat", an.isoformat()) is True
    assert kota_iade_et_db("acc-iade-2", "chat", an.isoformat()) is False

    assert kota_durumu_db("acc-iade-2")["sayaclar"]["chat"] == 0


def test_donem_devrettiyse_iade_yapilmaz(test_db_path):
    """İade, tükettiği dönemin dışına taşamaz.

    Tüketim ile hata arasında dönem devrettiyse sayaç zaten sıfırlanmıştır;
    oradan bir daha düşmek kullanıcıya yeni dönemde fazladan hak yazmak olurdu.
    """
    from src.db.billing import kota_durumu_db, kota_iade_et_db, kota_tuket_db

    an = datetime.now()
    kota_tuket_db("acc-iade-3", "chat", simdi=an)

    gelecek = an + timedelta(days=40)
    kota_tuket_db("acc-iade-3", "chat", simdi=gelecek)  # dönemi devrettirir

    assert kota_iade_et_db("acc-iade-3", "chat", an.isoformat()) is False
    assert kota_durumu_db("acc-iade-3")["sayaclar"]["chat"] == 1


# --------------------------------------------------------------------------
# 4. Kapı fişi (receipt)
# --------------------------------------------------------------------------


def test_kapi_tuketimde_fis_dondurur(test_db_path):
    from src.quota_gate import kota_tuket_veya_reddet

    fis = kota_tuket_veya_reddet("acc-fis-1", "chat")

    assert fis is not None
    assert fis.islem == "chat"
    assert fis.account_id == "acc-fis-1"
    assert fis.tuketim_ani


def test_kimliksiz_istek_fis_uretmez(test_db_path):
    """`account_id` yoksa kota tüketilmez; iade edilecek bir şey de yoktur."""
    from src.quota_gate import kota_tuket_veya_reddet

    assert kota_tuket_veya_reddet(None, "chat") is None


# --------------------------------------------------------------------------
# 5. Uçtan uca: gerçek istek üzerinde
# --------------------------------------------------------------------------


def _chat_kullanimi(telefon: str) -> int:
    from src.db.billing import kota_durumu_db
    from src.db.profiles import account_id_cozumle

    return kota_durumu_db(account_id_cozumle(telefon))["sayaclar"]["chat"]


def test_saglayici_cokunce_kota_iade_edilir(client, monkeypatch):
    telefon = "5559001001"
    login_with_profile(client, telefon, "Iade Testi")

    def _cok(*_args, **_kwargs):
        raise RuntimeError("saglayici 503")

    monkeypatch.setattr("src.routers.tools.alisveris_ve_butce_hesapla", _cok)

    res = client.post("/api/shopping-list", json={"plan_metni": "Yulaf, süt, elma"})

    assert res.status_code == 503
    assert _chat_kullanimi(telefon) == 0, "sağlayıcı çöktü ama kullanıcının hakkı yandı"


def test_basarili_istek_kota_iade_etmez(client, monkeypatch):
    telefon = "5559001002"
    login_with_profile(client, telefon, "Iade Testi Iki")

    monkeypatch.setattr(
        "src.routers.tools.alisveris_ve_butce_hesapla",
        lambda *_args, **_kwargs: "Alışveriş raporu",
    )

    res = client.post("/api/shopping-list", json={"plan_metni": "Yulaf, süt, elma"})

    assert res.status_code == 200
    assert _chat_kullanimi(telefon) == 1
