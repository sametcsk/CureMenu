"""Test yalıtımının geri kaymasını engelleyen mandal.

`conftest.py` içindeki zarf bugünkü sızıntıları kapatır. Bu dosya yarınkini
kapatır: zarfı atlatmanın bilinen yollarını tek tek yasaklar. Hepsi gerçekten
yaşanmış hatalar — `test_off_topic_guardrail.py` modül seviyesinde kendi
`TestClient(app)` örneğini kurup geliştiricinin gerçek veritabanına sohbet
kotası biriktirmişti ve yirmi çalıştırma sonra konu dışı korumayı değil 429'u
sınamaya başlamıştı.

Kural yerine mandal yazmamızın sebebi şu: kural, uygulanması insana bağlı
olduğu sürece bir dilektir.
"""

import ast
import os
import re
from pathlib import Path

import pytest


TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent
CONFTEST = TESTS_DIR / "conftest.py"

# Zarfı atlatmak zorunda olan testler bu işareti satıra koyarak gerekçelerini
# yazar. İşaretsiz her kullanım mandalı kırar.
ISTISNA_ISARETI = "yalitim-istisnasi"


def _test_modulleri() -> list[Path]:
    """`tests/` altındaki tüm test modülleri; conftest, e2e ve bu dosya hariç.

    e2e ayrı tutulur: kendi `conftest.py`'si var, gerçek bir uvicorn süreci
    başlatıyor ve alt sürecin ortamını kendisi yalıtıyor.

    Bu dosya da hariç: yasakladığı kalıpları örnek ve desen olarak kaynağında
    taşıdığı için kendi denetiminde yakalanırdı.
    """
    kendisi = Path(__file__).resolve()
    return sorted(
        yol
        for yol in TESTS_DIR.rglob("test_*.py")
        if "e2e" not in yol.parts
        and "__pycache__" not in yol.parts
        and yol.resolve() != kendisi
    )


def _kaynak(yol: Path) -> str:
    # utf-8-sig: depodaki en az bir test dosyası BOM ile kaydedilmiş. Düz "utf-8"
    # ile okunduğunda BOM metnin başında bir U+FEFF karakteri olarak kalır ve
    # `ast.parse` dosyayı sözdizimi hatasıyla reddeder.
    return yol.read_text(encoding="utf-8-sig")


# --------------------------------------------------------------------------
# 1. Zarfın kendisi yerinde mi
# --------------------------------------------------------------------------


def test_conftest_autouse_yalitim_zarfini_tanimlar():
    kaynak = _kaynak(CONFTEST)
    agac = ast.parse(kaynak)

    zarf = next(
        (
            dugum
            for dugum in agac.body
            if isinstance(dugum, ast.FunctionDef) and dugum.name == "_yalitim_zarfi"
        ),
        None,
    )
    assert zarf is not None, "conftest.py içinde `_yalitim_zarfi` fixture'ı yok"

    autouse_var = any(
        isinstance(sus, ast.Call)
        and any(
            anahtar.arg == "autouse" and getattr(anahtar.value, "value", False) is True
            for anahtar in sus.keywords
        )
        for sus in zarf.decorator_list
    )
    assert autouse_var, "`_yalitim_zarfi` autouse değil: fixture'ı istemeyen test yalıtımsız kalır"

    for beklenen in ("CUREMENU_DB_PATH", "CHROMA_PERSIST_DIR", "CHROMA_DIR", "_tier_cache"):
        assert beklenen in kaynak, f"zarf `{beklenen}` yönlendirmesini kaybetmiş"


def test_conftest_gercek_depolar_icin_kanarya_tanimlar():
    kaynak = _kaynak(CONFTEST)
    assert "_gercek_depolar_kanaryasi" in kaynak, "kanarya fixture'ı kaldırılmış"
    assert 'scope="session"' in kaynak, "kanarya oturum kapsamında olmalı"


# --------------------------------------------------------------------------
# 2. Modül seviyesinde yan etki yok
# --------------------------------------------------------------------------


_YASAK_MODUL_SEVIYESI_CAGRILARI = {
    "TestClient",
    "get_connection",
    "get_db",
    "connect",
}


def test_modul_seviyesinde_istemci_veya_baglanti_kurulmaz():
    """Modül gövdesi toplama (collection) anında koşar — hiçbir fixture çalışmamıştır.

    Orada kurulan bir `TestClient` veya veritabanı bağlantısı, zarf daha
    devreye girmeden gerçek `healmenu.db` yoluna bağlanır.
    """
    ihlaller: list[str] = []

    for yol in _test_modulleri():
        agac = ast.parse(_kaynak(yol))
        for dugum in agac.body:
            if not isinstance(dugum, (ast.Assign, ast.Expr, ast.AnnAssign)):
                continue
            for alt in ast.walk(dugum):
                if not isinstance(alt, ast.Call):
                    continue
                islev = alt.func
                ad = getattr(islev, "id", None) or getattr(islev, "attr", None)
                if ad in _YASAK_MODUL_SEVIYESI_CAGRILARI:
                    ihlaller.append(f"{yol.name}:{alt.lineno} modül seviyesinde {ad}(...)")

    assert not ihlaller, "Modül seviyesinde yan etki:\n" + "\n".join(ihlaller)


# --------------------------------------------------------------------------
# 3. TestClient yalnızca fixture'dan, ya da gerekçeli istisnayla
# --------------------------------------------------------------------------


def _gerekce_var(satirlar: list[str], lineno: int) -> bool:
    """İstisna işaretini çağrının satırında ya da hemen üstündeki yorum bloğunda arar.

    Satır sonuna sıkıştırılan bir işaret tek kelimelik bahaneyi teşvik eder;
    üstteki yorum bloğu gerçek bir gerekçe yazmaya yer bırakır. İkisi de geçerli.
    """
    if ISTISNA_ISARETI in satirlar[lineno - 1]:
        return True
    sira = lineno - 2
    while sira >= 0 and satirlar[sira].strip().startswith("#"):
        if ISTISNA_ISARETI in satirlar[sira]:
            return True
        sira -= 1
    return False


def test_testclient_yalnizca_fixture_veya_gerekceli_istisnayla_kurulur():
    """Gerçek çağrıları arar, metni değil.

    Satır tabanlı bir tarama docstring ve yorumlardaki anlatımı da ihlal sayar —
    tam olarak bu kuralı açıklayan yorumu. AST yalnızca gerçekten çağrılan
    `TestClient(...)` düğümlerini görür.
    """
    ihlaller: list[str] = []

    for yol in _test_modulleri():
        kaynak = _kaynak(yol)
        satirlar = kaynak.splitlines()
        for dugum in ast.walk(ast.parse(kaynak)):
            if not isinstance(dugum, ast.Call):
                continue
            ad = getattr(dugum.func, "id", None) or getattr(dugum.func, "attr", None)
            if ad != "TestClient":
                continue
            satir = satirlar[dugum.lineno - 1]
            if _gerekce_var(satirlar, dugum.lineno):
                continue
            ihlaller.append(f"{yol.name}:{dugum.lineno} -> {satir.strip()}")

    assert not ihlaller, (
        "`client` fixture'ı yerine elle kurulan TestClient (hız sınırı kovası "
        f"sıfırlanmaz, yaşam döngüsü çalışmaz). Gerekliyse satıra "
        f"`# {ISTISNA_ISARETI}: <gerekçe>` ekleyin:\n" + "\n".join(ihlaller)
    )


# --------------------------------------------------------------------------
# 4. Ortam değişkenleri monkeypatch ile kurulur
# --------------------------------------------------------------------------


_HAM_ENV_ATAMASI = re.compile(r"os\.environ\[[^\]]+\]\s*=(?!=)")


def test_ortam_degiskeni_ham_atama_ile_kurulmaz():
    """`os.environ[...] = ...` geri alınmaz; `monkeypatch.setenv` alınır.

    Ham atamayı `pop` ile sökmek de yetmez: değişken zaten geliştiricinin
    kabuğundan geliyorduysa `pop` onu geri getirmez, tamamen siler ve sonraki
    her tüketici sessizce varsayılan gerçek veritabanına düşer.
    """
    ihlaller = [
        f"{yol.name}:{sira} -> {satir.strip()}"
        for yol in _test_modulleri()
        for sira, satir in enumerate(_kaynak(yol).splitlines(), start=1)
        if _HAM_ENV_ATAMASI.search(satir)
    ]

    assert not ihlaller, (
        "Ham ortam değişkeni ataması bulundu; `monkeypatch.setenv` kullanın:\n"
        + "\n".join(ihlaller)
    )


# --------------------------------------------------------------------------
# 5. src/memory.py'ye yeni bir tekil eklenirse zarf da güncellenmeli
# --------------------------------------------------------------------------


def test_memory_tekilleri_zarf_tarafindan_biliniyor():
    """Yeni bir önbellek tekili, zarf onu sıfırlamayı öğrenene kadar sızıntıdır.

    `src/memory.py` tekilleri modül düzeyinde yaşar ve testler arasında
    silinmezse ilk gerçek çağrının kurduğu istemci oturumun sonuna kadar
    ayakta kalır — hangi dizine bağlandığından bağımsız olarak.
    """
    agac = ast.parse((REPO_ROOT / "src" / "memory.py").read_text(encoding="utf-8"))

    tekiller = {
        hedef.id
        for dugum in agac.body
        if isinstance(dugum, ast.Assign)
        for hedef in dugum.targets
        if isinstance(hedef, ast.Name)
        and hedef.id.startswith("_")
        and isinstance(dugum.value, ast.Constant)
        and dugum.value.value is None
    }

    conftest_kaynagi = _kaynak(CONFTEST)
    bilinmeyen = sorted(ad for ad in tekiller if ad not in conftest_kaynagi)

    assert not bilinmeyen, (
        "src/memory.py içinde zarfın sıfırlamadığı tekil(ler) var: "
        f"{bilinmeyen}. conftest.py içindeki `_MEMORY_TEKILLERI` listesini güncelleyin."
    )


# --------------------------------------------------------------------------
# 6. Zarf gerçekten çalışıyor mu (davranış sınaması)
# --------------------------------------------------------------------------


def test_zarf_veritabanini_gercek_dosyadan_uzaga_yonlendirir():
    from src.config import settings

    aktif = Path(settings.CUREMENU_DB_PATH).resolve()
    assert aktif != (REPO_ROOT / "healmenu.db").resolve(), "SQLite hâlâ gerçek dosyaya bakıyor"
    assert not str(aktif).startswith(str(REPO_ROOT / "chroma_db"))


def test_zarf_chromayi_gercek_depodan_uzaga_yonlendirir():
    import src.memory as memory
    from src.config import settings

    gercek = (REPO_ROOT / "chroma_db").resolve()
    assert Path(memory.CHROMA_DIR).resolve() != gercek, "src.memory hâlâ gerçek Chroma deposuna bakıyor"
    assert Path(settings.CHROMA_PERSIST_DIR).resolve() != gercek


def _sir_ozeti(deger) -> str:
    """Kırmızıda sırrın kendisi değil, yalnız uzunluğu ve maskesi görünür."""
    deger = str(deger or "")
    return f"uzunluk={len(deger)}, maske={'*' * min(len(deger), 4)}"


def test_zarf_gercek_saglayici_sirlarini_sizdirmaz():
    """Sır değeri `assert` ifadesine girmez: pytest yeniden yazımı kırmızıda ifadedeki değerleri basar."""
    from src.config import settings

    # LangSmith anahtarları ayar alanı değil (Görev 59); süreç ortamında boş olmalı.
    for ad, test_onekli_olmali in (
        ("jwt_secret_key", True),
        ("GOOGLE_API_KEY", True),
        ("TAVILY_API_KEY", True),
        ("LANGCHAIN_API_KEY", False),
        ("LANGSMITH_API_KEY", False),
    ):
        deger = (getattr(settings, ad) if hasattr(settings, ad) else os.environ.get(ad)) or ""
        if test_onekli_olmali:
            gecerli = deger.startswith("test-only-")
        else:
            gecerli = not deger
        ozet = "" if gecerli else _sir_ozeti(deger)
        del deger
        assert gecerli, f"gerçek {ad} test sürecinde ({ozet})"


def test_zarf_gomme_modelini_yuklemez():
    """Gerçek cümle dönüştürücü modeli test sürecine girmemeli."""
    import src.memory as memory

    from conftest import SahteGomme

    assert isinstance(memory._embeddings, SahteGomme)


@pytest.mark.parametrize("tekil", ["_vector_db", "_klinik_db", "_official_klinik_db"])
def test_zarf_her_test_icin_vektor_tekillerini_sifirlar(tekil):
    import src.memory as memory

    assert getattr(memory, tekil) is None, f"{tekil} önceki testten devredilmiş"
