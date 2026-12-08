"""Test yalıtım zarfı ve kanarya.

Bu dosya iki iş yapar.

**Zarf** (`_yalitim_zarfi`, autouse): her testi çalıştırmadan önce kalıcı olan ne
varsa geçici bir kopyasına yönlendirir — SQLite, Chroma, süreç-içi tekil nesneler,
sağlayıcı sırları, FastAPI bağımlılık ezmeleri. Autouse olmasının sebebi, önceki
sözleşmenin (`test_db_path`'i elle istemek) insana bağlı olmasıydı: fixture'ı
istemeyi unutan tek bir test geliştiricinin gerçek veritabanına yazıyordu ve bu
tam olarak bir kez gerçekleşti (`test_off_topic_guardrail.py`, kendi
`TestClient(app)` örneğini kurup sohbet kotasını diske biriktirmişti).

**Kanarya** (`_gercek_depolar_kanaryasi`, oturum kapsamı): oturum başında gerçek
`healmenu.db` ve `chroma_db/` dizininin parmak izini alır, oturum sonunda
karşılaştırır. Zarf bugünkü sızıntıları kapatır; kanarya yarınkini ilk
çalıştırmada kırmızıya çevirir. Bugünü elle de temizleyebilirdik, yarını
temizleyemezdik.

Chroma özellikle dikkat ister: `src/memory.py` kalıcı dizini **import anında**
`CHROMA_DIR` modül sabitine bağlar ve vektör istemcisini tekil (singleton)
önbelleğe alır. Bu yüzden ortam değişkenini fixture içinde değiştirmek geç
kalır — değişkeni bu dosya modül seviyesinde, `src.*` içeri alınmadan önce
kurar, zarf da tekilleri her test için sıfırlar.
"""

import hashlib
import os
import struct
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------
# Modül seviyesi: `src.config` içeri alınmadan ÖNCE çalışmak zorunda.
# --------------------------------------------------------------------------
# Pydantic ayar önceliği ortam değişkenini `.env` dosyasının üstünde tutar ve
# `load_dotenv()` var olan değişkenin üzerine yazmaz. Bu yüzden burada yapılan
# atama geliştiricinin gerçek `.env` sırlarını süreç boyunca dışarıda tutar.
# `setdefault` yetmez: kabuğunda gerçek anahtarı export etmiş bir geliştiricide
# sessizce devre dışı kalır, ki yalıtımın anlamı tam olarak budur.
_SAHTE_SAGLAYICI_SIRLARI = {
    "GOOGLE_API_KEY": "test-only-not-a-real-key",
    "LLM_PROVIDER": "gemini",
    "EVREN_API_KEY": "",
    "JWT_SECRET_KEY": "test-only-jwt-secret-not-a-real-key",
    "TAVILY_API_KEY": "test-only-not-a-real-key",
    "CUREMENU_ANALYTICS_HASH_KEY": "test-only-not-a-real-key",
}
for _anahtar, _deger in _SAHTE_SAGLAYICI_SIRLARI.items():
    os.environ[_anahtar] = _deger

# Yerel `.env` test modunda QUOTA_BYPASS=1 taşıyabilir; paket her zaman gerçek
# kota ile koşar. Bypass'ı isteyen test onu monkeypatch ile kendisi açar.
os.environ["QUOTA_BYPASS"] = "0"

# LangSmith'e giden her şey kapalı. Eski sözleşme bunu yalnızca `test_db_path`
# içinde yapıyordu; saf birim testleri gerçek `LANGCHAIN_API_KEY` ile koşuyordu.
# `pop` burada yanlış olurdu: pydantic-settings ortam değişkeni yoksa `.env`
# dosyasına düşer, yani anahtarı ortamdan silmek geliştiricinin gerçek LangSmith
# anahtarını kaldırmaz — onu açığa çıkarır. Boş dize ortamda durur ve `.env`
# değerini bastırır. (Bu mandal kurulurken gerçek bir `lsv2_pt_...` anahtarının
# her test koşusunda yüklendiği böyle bulundu.)
os.environ["LANGCHAIN_API_KEY"] = ""
os.environ["LANGSMITH_API_KEY"] = ""
os.environ["LANGCHAIN_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGSMITH_TRACING_V2"] = "false"

# Gerçek vektör deposu 150 MB'ın üzerinde ve geliştiricinin canlı hafızasını
# taşıyor. Testler onu ne okur ne yazar.
TEST_CHROMA_DIR = tempfile.mkdtemp(prefix="curemenu-test-chroma-")
os.environ["CHROMA_PERSIST_DIR"] = TEST_CHROMA_DIR

# Gerçek depolar: kanarya bunları izler, zarf bunlara dokunulmasını engeller.
GERCEK_DB = REPO_ROOT / "healmenu.db"
GERCEK_CHROMA = REPO_ROOT / "chroma_db"
# Görev 82: yedek aracı gerçek verinin tam kopyalarını buraya bırakır; hiçbir test yeni dosya yaratmamalı.
GERCEK_YEDEK_DIZINI = REPO_ROOT / ".tmp" / "backups"
# 0012 göçünün sürüm kontrollü yedeği; göçü koşan testler buraya yazmamalı.
GERCEK_PRE0012_YEDEK = REPO_ROOT / "data" / "migration_backups" / "pre0012_verified_recipes.json"

# `src.memory` içinde sıfırlanması gereken tekiller. Hiçbiri fixture'lar
# arasında paylaşılmamalı: ilk gerçek sohbet testinin doldurduğu istemci,
# sıfırlanmazsa oturumun sonuna kadar yaşar.
_MEMORY_TEKILLERI = ("_vector_db", "_klinik_db", "_official_klinik_db")

_GOMME_BOYUTU = 384


class SahteGomme:
    """Deterministik, ağa çıkmayan gömme (embedding) fonksiyonu.

    Gerçek `HuggingFaceEmbeddings` bir cümle dönüştürücü modelini test sürecine
    yükler. Testlerin hiçbiri gömme *kalitesini* sınamıyor — yalnızca boru
    hattının çalıştığını sınıyor — bu yüzden modeli yüklemek saf maliyet.
    Aynı metin her zaman aynı vektörü verir, dolayısıyla benzerlik aramaları
    kararlı kalır.
    """

    def _vektor(self, metin: str) -> list[float]:
        ham = hashlib.blake2b((metin or "").encode("utf-8"), digest_size=8).digest()
        tohum = struct.unpack("<Q", ham)[0] or 1
        vektor: list[float] = []
        for _ in range(_GOMME_BOYUTU):
            # xorshift64*: kütüphanesiz, deterministik, tekrarlanabilir.
            tohum ^= (tohum << 13) & 0xFFFFFFFFFFFFFFFF
            tohum ^= tohum >> 7
            tohum ^= (tohum << 17) & 0xFFFFFFFFFFFFFFFF
            vektor.append(((tohum % 2_000_000) / 1_000_000.0) - 1.0)
        return vektor

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vektor(metin) for metin in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vektor(text)


def pytest_configure():
    """Keep password-flow tests fast without weakening runtime defaults."""
    import src.routers.auth as auth

    auth.PASSWORD_HASH_ITERATIONS = auth.LEGACY_PASSWORD_HASH_ITERATIONS


# --------------------------------------------------------------------------
# Kanarya
# --------------------------------------------------------------------------


def _parmak_izi(hedef: Path) -> dict[str, tuple[int, int]]:
    """Dosya veya dizin için {göreli yol: (boyut, mtime_ns)} haritası.

    İçerik okunmaz; 150 MB'lık bir depoyu her oturumda hash'lemek pahalı olurdu
    ve gereksiz: sızıntı her zaman boyut veya mtime değişikliği bırakır. SQLite
    bir dosyayı yazmak için açtığında ayrıca `-wal`/`-shm` yan dosyaları üretir;
    oturum başında olmayan bir dosyanın sonunda belirmesi de sızıntı sayılır.
    """
    if not hedef.exists():
        return {}
    if hedef.is_file():
        yollar = [hedef]
    else:
        yollar = [yol for yol in hedef.rglob("*") if yol.is_file()]

    harita: dict[str, tuple[int, int]] = {}
    for yol in yollar:
        try:
            bilgi = yol.stat()
        except OSError:
            continue
        harita[str(yol.relative_to(REPO_ROOT))] = (bilgi.st_size, bilgi.st_mtime_ns)
    return harita


def _yan_dosyalari_ekle(harita: dict[str, tuple[int, int]], db: Path) -> None:
    for ek in ("-wal", "-shm"):
        yan = db.with_name(db.name + ek)
        harita.update(_parmak_izi(yan))


def _gercek_depo_parmak_izi() -> dict[str, tuple[int, int]]:
    harita = _parmak_izi(GERCEK_DB)
    _yan_dosyalari_ekle(harita, GERCEK_DB)
    harita.update(_parmak_izi(GERCEK_CHROMA))
    harita.update(_parmak_izi(GERCEK_PRE0012_YEDEK))
    harita.update(_parmak_izi(GERCEK_YEDEK_DIZINI))
    return harita


@pytest.fixture(scope="session", autouse=True)
def _gercek_depolar_kanaryasi():
    """Gerçek `healmenu.db` veya `chroma_db/` değiştiyse oturumu kırmızıya çevirir."""
    onceki = _gercek_depo_parmak_izi()
    yield
    sonraki = _gercek_depo_parmak_izi()

    degisen = sorted(
        yol for yol in set(onceki) | set(sonraki) if onceki.get(yol) != sonraki.get(yol)
    )
    if not degisen:
        return

    pytest.fail(
        "KANARYA: testler gercek veri depolarina dokundu.\n"
        + "\n".join(f"  - {yol}" for yol in degisen[:20])
        + (f"\n  ... ve {len(degisen) - 20} dosya daha" if len(degisen) > 20 else "")
        + "\n\nBir test yalitim zarfini atlamis olabilir: kendi TestClient'ini kuruyor,"
        "\nsettings'i elle yaziyor ya da Chroma tekilini zarftan once dolduruyor."
        "\nUygulama sunucusunu (python run.py) ayni anda calistirdiysaniz bu uyari"
        "\nyanlis alarmdir; sunucuyu durdurup tekrar kosun.",
        pytrace=False,
    )


# --------------------------------------------------------------------------
# Zarf
# --------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _yalitim_zarfi(tmp_path, monkeypatch):
    """Kalıcı olan her şeyi teste özel geçici bir kopyaya yönlendirir."""
    from src.config import settings
    import src.database as db
    import src.db.billing as billing
    import src.memory as memory

    db_file = tmp_path / "test_healmenu.db"
    chroma_dir = tmp_path / "chroma"
    chroma_dir.mkdir(exist_ok=True)

    # SQLite. `_connect()` ortam değişkenini değil `settings`i okur; ikisi de
    # kurulur, ama yönlendirmeyi fiilen yapan `settings` olanıdır.
    monkeypatch.setenv("CUREMENU_DB_PATH", str(db_file))
    monkeypatch.setattr(settings, "CUREMENU_DB_PATH", str(db_file))

    # Chroma. Modül sabiti ve ayar birlikte yönlendirilir: `src.memory` sabiti
    # kendi okumaları için, `settings` ise `src/ingest_rag.py` ve
    # `src/readiness.py` gibi ayarı doğrudan okuyan çağıranlar için.
    monkeypatch.setattr(settings, "CHROMA_PERSIST_DIR", str(chroma_dir))
    monkeypatch.setattr(memory, "CHROMA_DIR", str(chroma_dir))

    # Alembic 0012 yedeği: göçü koşan testler gerçek dosyaya değil buraya yazar.
    monkeypatch.setenv("CUREMENU_PRE0012_YEDEK", str(tmp_path / "pre0012_verified_recipes.json"))

    # LangSmith bir kez daha, ayar nesnesi düzeyinde.
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "false")
    # `delenv` değil: değişkenin yokluğu pydantic-settings'i `.env`'e düşürür.
    monkeypatch.setenv("LANGCHAIN_API_KEY", "")

    # Süreç-içi tekiller. monkeypatch burada kullanılamaz: kaydettiği "önceki
    # değer" bir önceki testin bıraktığı nesne olurdu ve teardown onu geri
    # getirirdi. Kurulum ve sökümde açıkça sıfırlıyoruz.
    _memory_tekillerini_sifirla(memory)
    memory._embeddings = SahteGomme()
    billing._tier_cache = None
    db.reset_db_state()

    # FastAPI bağımlılık ezmeleri: sözlüğün tamamını değiştirmek yerine
    # anahtar bazında geri alınır, böylece dış kapsamdaki bir ezme silinmez.
    from api import app

    onceki_ezmeler = dict(app.dependency_overrides)

    yield str(db_file)

    app.dependency_overrides.clear()
    app.dependency_overrides.update(onceki_ezmeler)

    _memory_tekillerini_sifirla(memory)
    memory._embeddings = None
    billing._tier_cache = None
    db.reset_db_state()


def _memory_tekillerini_sifirla(memory) -> None:
    for ad in _MEMORY_TEKILLERI:
        setattr(memory, ad, None)


@pytest.fixture(autouse=True)
def sahte_sohbet_ayristirici(monkeypatch):
    """Görev 50b: sohbet ayrıştırıcısı varsayılan olarak NÖTR sahtedir (50b öncesi davranış, yeni engel yok; bkz.
    tests/sahte_ayristirici.py). Ayrıştırıcıyı sınayan test kendi sahtesini `monkeypatch` ile üzerine yazar; gerçek
    fonksiyon `tests.sahte_ayristirici.GERCEK_AYRISTIR`. Değer: sahte (çağrı sayısı için)."""
    from tests.sahte_ayristirici import notr_ayristir

    sahte = notr_ayristir()
    monkeypatch.setattr("src.sohbet_ayristirici.ayristir", sahte)
    return sahte


@pytest.fixture(autouse=True)
def tur_kararlari_sizmaz():
    """`tur_baslat`/`uygunluk_cevabi` ContextVar'ı sıfırlamadan kurar (üretimde her istek kendi bağlamında koşar). Testi
    doğrudan çağıran bir test ana iş parçacığı bağlamını kirletir ve sonraki testin LLM kısıt metnine "kesin kararlar"
    sızar (sıra bağımlı kırmızı: test_curebot_guvenlik_25c). Her test temiz başlar ve temiz bırakır."""
    from src.quality.llm_constraints import _TUR_KARARLARI

    _TUR_KARARLARI.set(())
    yield
    _TUR_KARARLARI.set(())


@pytest.fixture(autouse=True)
def tohum_dosyasi_bos(monkeypatch):
    """Görev 74: `data/hibrit_tohum.json` (üretim tohumu) birim testlerin sonucunu değiştirmez; tohum isteyen test
    `depo.onbellek_oku` ya da `tipik_icerik._tohum_dosyasi` ile kendi içeriğini verir."""
    monkeypatch.setattr("src.hibrit.tipik_icerik._tohum_dosyasi", lambda: {})


@pytest.fixture(autouse=True)
def ilac_besin_model_kapali(monkeypatch):
    """Görev 74 A1 madde 2: testte gerçek model çağrılmaz, süreç içi başarısızlık önbelleği sızmaz; model erişilemezken eski
    davranış (kuralsız ilaç → Dikkat). Taslak listesi isteyen test `ilac_besin._uret`'i kendisi verir."""
    from src.hibrit import ilac_besin

    def _yok(_etken):
        raise RuntimeError("test: model kapalı")

    monkeypatch.setattr(ilac_besin, "_uret", _yok)
    monkeypatch.setattr(ilac_besin, "_basarisiz", {})


@pytest.fixture(autouse=True)
def _istek_son_tarihi_sizmaz():
    """Görev 64 (kök neden): `tur_baslat` istek son tarihini ContextVar'a kurar ve geri almaz (üretimde her istek kendi
    bağlamında koşar). Test ana iş parçacığında doğrudan çağıran yardımcı (`tests/v2_sahte.tur`) son tarihi sonraki
    testlere sızdırıyordu: `test_kart_tek_kanal_62` → `test_curebot_guvenlik_25c` sırasında 4 kırmızı (main dd49c01'de de)."""
    import src.llm as llm

    yield
    llm._ISTEK_SON_TARIHI.set(None)


@pytest.fixture(autouse=True)
def disable_external_curebot_generation(monkeypatch):
    """Keep API tests deterministic without requiring a model provider."""
    from src.curebot_intent import classify_intent_plan

    monkeypatch.setattr(
        "src.profil_utils.icd_11_cevir",
        lambda diseases: ", ".join(str(item) for item in diseases) if diseases else "Bilinen hastalık yok",
    )
    monkeypatch.setattr("src.routers.chat.generate_curebot_natural_answer", lambda *_args, **_kwargs: "")

    def _havuz_modeli_yok(*_args, **_kwargs):  # Görev 62 K1: havuz yolunun eşi — model yok → boş taslak (merdivene düşer)
        raise RuntimeError("test: havuz modeli yok")

    monkeypatch.setattr("src.sohbet_oneri.secim_uret", _havuz_modeli_yok)
    monkeypatch.setattr(
        "src.routers.chat.plan_curebot_semantically",
        lambda message, conversation=None, target="self", profile_names=None, health_flags=None: classify_intent_plan(
            message,
            conversation,
            target,
            [],
            health_flags,
        ),
    )


@pytest.fixture()
def test_db_path(_yalitim_zarfi):
    """Teste özel SQLite yolu.

    Yönlendirmeyi artık zarf yapıyor; bu fixture yalnızca yolu döndürür ve
    mevcut testlerin imzasını korur.
    """
    return _yalitim_zarfi


# Tarihe bağlı testlerin "şu an"ı: Europe/Istanbul 2026-10-14 12:00 (çarşamba). Gerçek saatten
# bağımsızdır; uzun koşu gece yarısını geçse de test ile uygulama aynı günü görür.
SABIT_AN = datetime(2026, 10, 14, 9, 0, tzinfo=timezone.utc)
SABIT_GUN = date(2026, 10, 14)


class _SabitSaat:
    def __init__(self, an: datetime):
        self.an = an

    def ayarla(self, an: datetime) -> None:
        """Saati ileri/geri alır; `an` aware olmalı (src.saat sözleşmesi)."""
        self.an = an


@pytest.fixture()
def sabit_saat(monkeypatch):
    """`src.saat` kaynağını SABIT_AN'a sabitler; `ayarla(an)` ile değiştirilir."""
    import src.saat

    saat = _SabitSaat(SABIT_AN)
    monkeypatch.setattr(src.saat, "_kaynak", lambda: saat.an)
    return saat


def riza_ver(test_client, *, yurtdisi: bool = True) -> None:
    """Oturumu açık kullanıcı için GERÇEK rıza satırları ekler (güncel sürümlerle, API üzerinden).

    Kapıyı atlamaz ve kapatan bir bayrak değildir: kullanıcı gerçekten rıza vermiş olur.
    Rızayı sınayan testler `@pytest.mark.rizasiz` ile bu yardımcıyı devre dışı bırakır.
    """
    surumler = test_client.get("/api/consent").json()["guncel_surumler"]
    turler = ["aydinlatma_okundu", "kullanim_kosullari", "saglik"] + (["yurtdisi"] if yurtdisi else [])
    for tur in turler:
        test_client.post(
            "/api/consent",
            json={"consent_type": tur, "version": surumler[tur], "granted": True, "source": "kayit"},
        )


@pytest.fixture()
def riza_ver_istemci():
    """`riza_ver` yardımcısı: kendi TestClient'ini kuran test, oturum açtıktan sonra çağırır."""
    return riza_ver


@pytest.fixture()
def riza_ver_hesaba(test_db_path):
    """Kimlik ezmesiyle (`dependency_overrides`) çalışan testler için: `account_id`'ye GERÇEK rıza satırları ekler."""

    def ver(account_id: str, *, yurtdisi: bool = True) -> None:
        from src.db.consent import riza_ekle_db
        from src.privacy.legal import riza_guncel_surumleri

        surumler = riza_guncel_surumleri()
        turler = ["aydinlatma_okundu", "kullanim_kosullari", "saglik"] + (["yurtdisi"] if yurtdisi else [])
        for tur in turler:
            riza_ekle_db(account_id, tur, surumler[tur], True, "kayit")

    return ver


@pytest.fixture()
def client(request, test_db_path):
    """Kayıt/girişten sonra kullanıcı rıza vermiş sayılır (`riza_ver`); `@pytest.mark.rizasiz` ile kapanır."""
    from fastapi.testclient import TestClient
    from api import app
    from src.rate_limit import limiter

    limiter.reset()
    otomatik_riza = request.node.get_closest_marker("rizasiz") is None
    with TestClient(app, base_url="https://testserver") as test_client:
        asil_request = test_client.request
        igne = {"/api/register", "/api/login"}

        def request_ve_riza(method, url, *args, **kwargs):
            if (
                otomatik_riza
                and str(method).upper() == "POST"
                and str(url).split("?")[0] == "/api/family/add"
                and isinstance(kwargs.get("json"), dict)
                and "aile_beyan_surumu" not in kwargs["json"]
            ):
                # Aile beyanı kutusu işaretlenmiş kullanıcı (güncel sürüm); sunucu satırı gerçekten yazar.
                surum = asil_request("GET", "/api/consent").json()["guncel_surumler"]["aile_beyan"]
                kwargs["json"] = {**kwargs["json"], "aile_beyan_surumu": surum}
            yanit = asil_request(method, url, *args, **kwargs)
            if (
                otomatik_riza
                and str(method).upper() == "POST"
                and str(url).split("?")[0] in igne
                and yanit.status_code == 200
            ):
                durum = asil_request("GET", "/api/consent")
                if durum.status_code == 200 and durum.json()["eksik_zorunlu"]:
                    riza_ver(test_client)
            return yanit

        test_client.request = request_ve_riza
        yield test_client
    limiter.reset()


# --------------------------------------------------------------------------
# Ağ kilidi
# --------------------------------------------------------------------------

_YEREL_ADRESLER = frozenset({"127.0.0.1", "localhost", "::1", "0.0.0.0"})


def _sayisal_ip(ad: str) -> bool:
    import ipaddress

    try:
        ipaddress.ip_address(ad)
    except ValueError:
        return False
    return True


@pytest.fixture(autouse=True)
def _test_ag_kilidi(request, monkeypatch):
    """Test ağa çıkamaz: yerel olmayan socket bağlantısı ve gerçek LLM istemcisi kurulumu anında hata.

    TestClient süreç içidir, socket açmaz; localhost (asyncio self-pipe, E2E sunucusu) serbesttir.
    Ürün kodundaki fail-open bloklar hatayı yutabilir; bu yüzden her girişim kaydedilir ve test
    sonunda yine kırmızı olur. Yalnız istemci YAPILANDIRMASINI inceleyen testler (ağa çıkmadan)
    `@pytest.mark.llm_istemci_yapilandirmasi` ile `build_llm` kurabilir; socket kilidi onlarda da geçerlidir.
    Değer olarak ihlal listesini verir (kilidin kendi ısırma testi için).
    """
    import socket

    import src.llm as llm

    ihlaller: list[str] = []
    asil_connect, asil_connect_ex = socket.socket.connect, socket.socket.connect_ex

    def _yerel(sock, adres) -> bool:
        if sock.family == getattr(socket, "AF_UNIX", None):
            return True
        host = adres[0] if isinstance(adres, tuple) else adres
        return str(host) in _YEREL_ADRESLER

    def connect(self, adres):
        if not _yerel(self, adres):
            ihlaller.append(f"socket:{adres}")
            self.close()  # create_connection RuntimeError'ı yakalamaz; soket sızmasın (ResourceWarning)
            raise RuntimeError(f"test ağa çıkamaz: {adres}")
        return asil_connect(self, adres)

    def connect_ex(self, adres):
        if not _yerel(self, adres):
            ihlaller.append(f"socket:{adres}")
            self.close()  # create_connection RuntimeError'ı yakalamaz; soket sızmasın (ResourceWarning)
            raise RuntimeError(f"test ağa çıkamaz: {adres}")
        return asil_connect_ex(self, adres)

    # Windows asyncio (Proactor) bağlantıyı C seviyesinde kurar ve connect yamasını atlar; ad
    # çözümlemesi ise buradan geçer. Yerel olmayan bir host adının çözümlenmesi de girişimdir.
    # Kalıntı açık: sayısal dış IP'ye asyncio bağlantısı (handoff §11.4-27).
    asil_getaddrinfo = socket.getaddrinfo

    def getaddrinfo(host, *args, **kwargs):
        ad = host.decode() if isinstance(host, bytes) else str(host or "")
        if ad and ad not in _YEREL_ADRESLER and not _sayisal_ip(ad):
            ihlaller.append(f"dns:{ad}")
            raise RuntimeError(f"test ağa çıkamaz: {ad}")
        return asil_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    if request.node.get_closest_marker("llm_istemci_yapilandirmasi") is None:
        def _llm_istemcisi_yok(*_args, **_kwargs):
            ihlaller.append("build_llm")
            raise RuntimeError("test ağa çıkamaz: gerçek LLM istemcisi kurulamaz")

        monkeypatch.setattr(llm, "build_llm", _llm_istemcisi_yok)

    yield ihlaller

    if ihlaller:
        pytest.fail(f"test ağa çıkamaz: {len(ihlaller)} girişim ({', '.join(ihlaller[:5])})", pytrace=False)


# --------------------------------------------------------------------------
# PostgreSQL (Görev 42-2): -m postgres testleri; sunucu yoksa atlanır
# --------------------------------------------------------------------------

_PG_YONETIM_URL = os.environ.get(
    "CUREMENU_TEST_PG_ADMIN_URL", "postgresql://curemenu_test:curemenu_test@localhost:55432/postgres"
)


@pytest.fixture(scope="session")
def pg_url():
    """Worker başına ayrı veritabanı (xdist). Sunucu kapalıysa test atlanır."""
    import psycopg

    worker = os.environ.get("PYTEST_XDIST_WORKER", "master")
    ad = f"curemenu_test_{worker}"
    try:
        yonetim = psycopg.connect(_PG_YONETIM_URL, autocommit=True, connect_timeout=3)
    except Exception:
        pytest.skip("PostgreSQL test sunucusu kapalı (docker compose -f docker-compose.test.yml up -d --wait)")
    with yonetim:
        yonetim.execute(f'DROP DATABASE IF EXISTS "{ad}" WITH (FORCE)')
        yonetim.execute(f'CREATE DATABASE "{ad}"')
    url = _PG_YONETIM_URL.rsplit("/", 1)[0] + "/" + ad
    yield url
    from src.db import dialect

    dialect.havuzlari_kapat()
    with psycopg.connect(_PG_YONETIM_URL, autocommit=True) as yonetim:
        yonetim.execute(f'DROP DATABASE IF EXISTS "{ad}" WITH (FORCE)')


@pytest.fixture()
def pg_ayar(pg_url, monkeypatch):
    """Uygulama ayarını test PostgreSQL'ine çevirir; testten sonra eski haline döner."""
    from src.config import settings

    monkeypatch.setattr(settings, "CUREMENU_DATABASE_URL", pg_url)
    monkeypatch.setattr(settings, "CUREMENU_DB_POOL_MIN", 1)
    monkeypatch.setattr(settings, "CUREMENU_DB_POOL_MAX", 10)
    monkeypatch.setattr(settings, "CUREMENU_DB_SSLMODE", "disable")
    return pg_url
