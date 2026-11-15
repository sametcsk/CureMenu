from __future__ import annotations

from collections import deque
import itertools
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

import pytest

try:
    from playwright import sync_api as playwright_sync
except ImportError:
    message = "Playwright E2E dependencies are not installed. See docs/PLAYWRIGHT_E2E.md."
    if os.getenv("CUREMENU_E2E_REQUIRE_BROWSER", "").lower() in {"1", "true", "yes"}:
        raise pytest.UsageError(message)
    pytest.skip(message, allow_module_level=True)


REPO_ROOT = Path(__file__).resolve().parents[2]
_PHONE_SEQUENCE = itertools.count(1001)
DISAG_LOG = Path(tempfile.gettempdir()) / f"curemenu-e2e-disag-{os.getpid()}.log"
_TEST_PENCERELERI: list[tuple[str, float, float]] = []


_KAYIT_ZAMANLARI: list[float] = []


@pytest.fixture(autouse=True)
def _kayit_kotasi(request):
    """Kayıt ucu 8/dakika sınırlıdır (üretim değeri, değişmez). Her test en fazla 1-2 hesap açabildiğinden son 60 sn'de
    5 testten fazla başlamışsa en eskisi pencereden çıkana kadar BEKLENİR (koşul: pencere kayması, sabit bekleme değil).
    Böylece test sayısı/süresi değişince kayıt akışı testleri aralıklı 429 almaz."""
    if "browser_page" not in request.fixturenames:  # hesap açabilen testler tarayıcı sayfası kullanır
        yield
        return
    pencere, ust = 60.0, 6
    while True:
        simdi = time.monotonic()
        _KAYIT_ZAMANLARI[:] = [t for t in _KAYIT_ZAMANLARI if simdi - t < pencere]
        if len(_KAYIT_ZAMANLARI) < ust:
            break
        time.sleep(max(0.5, pencere - (simdi - _KAYIT_ZAMANLARI[0]) + 0.1))
    _KAYIT_ZAMANLARI.append(time.monotonic())
    yield


@pytest.fixture(autouse=True)
def _test_penceresi(request):
    """Sunucudan çıkan dış istekleri teste bağlamak için her testin zaman penceresini tutar."""
    t0 = time.time()
    yield
    _TEST_PENCERELERI.append((request.node.name, t0, time.time()))


def pytest_sessionfinish(session, exitstatus):
    """.tmp/reports/gorev22_dis_ag.txt: sunucudan çıkan TÜM dış istekler (test | host | adet)."""
    sayac: dict[tuple[str, str], int] = {}
    kayitlar = DISAG_LOG.read_text(encoding="utf-8").splitlines() if DISAG_LOG.exists() else []
    for satir in kayitlar:
        zaman, _, host = satir.partition("\t")
        t = float(zaman)
        test = next((ad for ad, a, b in _TEST_PENCERELERI if a <= t <= b), "(test dışı / açılış)")
        sayac[(test, host)] = sayac.get((test, host), 0) + 1
    cikti = REPO_ROOT / ".tmp" / "reports" / "gorev22_dis_ag.txt"
    cikti.parent.mkdir(parents=True, exist_ok=True)
    satirlar = ["test | host | adet"] + [f"{t} | {h} | {n}" for (t, h), n in sorted(sayac.items())]
    if not sayac:
        satirlar.append("(sunucudan çıkan loopback-dışı DNS çözümlemesi yok)")
    cikti.write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    DISAG_LOG.unlink(missing_ok=True)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _drain_server_output(stream, output_lines: deque[str]) -> None:
    try:
        for line in iter(stream.readline, ""):
            output_lines.append(line)
    except (OSError, ValueError):
        return


def _wait_for_server(
    url: str,
    process: subprocess.Popen[str],
    output_lines: deque[str],
    timeout: float = 150.0,
) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            output = "".join(output_lines)
            pytest.fail(f"E2E server exited during startup.\n{output}")
        try:
            with urllib.request.urlopen(url, timeout=1.0) as response:
                if response.status == 200:
                    return
        except Exception:
            time.sleep(0.2)
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)
    output = "".join(output_lines)
    pytest.fail(f"E2E server did not become ready in {timeout:.0f}s.\n{output}")


@pytest.fixture(scope="session")
def e2e_base_url() -> str:
    configured_base_url = os.getenv("CUREMENU_E2E_BASE_URL", "").strip().rstrip("/")
    if configured_base_url:
        yield configured_base_url
        return

    default_temp_root = Path("C:/tmp") if os.name == "nt" else Path(tempfile.gettempdir())
    temp_root = Path(os.getenv("CUREMENU_E2E_TMP", str(default_temp_root))).resolve()
    temp_root.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="curemenu-e2e-", dir=temp_root) as temp_dir:
        runtime_dir = Path(temp_dir)
        os.environ["CUREMENU_E2E_DB"] = str(runtime_dir / "e2e.db")  # tohumlama gerektiren testler için (Görev 23b)
        port = _free_port()
        base_url = f"http://127.0.0.1:{port}"
        env = os.environ.copy()
        env.update(
            {
                "APP_ENV": "test",
                "GOOGLE_API_KEY": "e2e-placeholder-key",
                "JWT_SECRET_KEY": "e2e-only-jwt-secret-not-for-production",
                "CUREMENU_DB_PATH": str(runtime_dir / "e2e.db"),
                "CHROMA_PERSIST_DIR": str(runtime_dir / "chroma"),
                "CORS_ORIGINS": base_url,
                "ALLOWED_HOSTS": "127.0.0.1,localhost,testserver",
                "CUREMENU_COOKIE_SECURE": "false",
                "LANGCHAIN_TRACING_V2": "false",
                "EMBEDDINGS_LOCAL_ONLY": "true",
                # Dış ağ gözlemcisi (tests/e2e/_dis_ag/sitecustomize.py): yalnız host adı kaydedilir.
                "CUREMENU_E2E_DISAG_LOG": str(DISAG_LOG),
                "PYTHONPATH": os.pathsep.join(
                    [str(Path(__file__).parent / "_dis_ag"), env.get("PYTHONPATH", "")]
                ).rstrip(os.pathsep),
            }
        )

        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "api:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--log-level",
                "warning",
            ],
            cwd=REPO_ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            creationflags=creation_flags,
        )
        output_lines: deque[str] = deque(maxlen=2000)
        assert process.stdout is not None
        output_thread = threading.Thread(
            target=_drain_server_output,
            args=(process.stdout, output_lines),
            daemon=True,
        )
        output_thread.start()
        _wait_for_server(f"{base_url}/live", process, output_lines)
        yield base_url

        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        output_thread.join(timeout=2)
        process.stdout.close()
        _chroma_tutamagi_birakilinca_sil(runtime_dir)


def _chroma_tutamagi_birakilinca_sil(runtime_dir: Path, sure: float = 10.0) -> None:
    """Görev 72 K6 kök nedeni: Windows'ta `.venv` python.exe başlatıcıdır, asıl sunucu alt süreçtir; `wait()` başlatıcı
    ölünce döner, alt süreç Chroma tutamağını ~50 ms sonra bırakır (açılış ısıtması Chroma'yı her sunucuda açar). Klasör
    sınırlı süre yeniden denenerek silinir; süre dolarsa hata gizlenmez (PermissionError yükselir)."""
    chroma = runtime_dir / "chroma"
    bitis = time.monotonic() + sure
    while chroma.exists():
        try:
            shutil.rmtree(chroma)
        except PermissionError:
            if time.monotonic() > bitis:
                raise
            time.sleep(0.05)


@pytest.fixture(scope="session")
def browser():
    with playwright_sync.sync_playwright() as playwright:
        channel = os.getenv("PLAYWRIGHT_BROWSER_CHANNEL", "msedge")
        try:
            instance = playwright.chromium.launch(channel=channel, headless=True)
        except playwright_sync.Error as channel_error:
            try:
                instance = playwright.chromium.launch(headless=True)
            except playwright_sync.Error:
                message = (
                    "No Playwright browser is available. Install Chromium or set "
                    "PLAYWRIGHT_BROWSER_CHANNEL. Original error: " + str(channel_error)
                )
                if os.getenv("CUREMENU_E2E_REQUIRE_BROWSER", "").lower() in {"1", "true", "yes"}:
                    pytest.fail(message, pytrace=False)
                pytest.skip(message)
        yield instance
        instance.close()


# Sayfaların atmaya çalıştığı alan dışı istekler (test başına temizlenir).
DISARI_ISTEKLER: list[str] = []


def _external_asset_handler(base_url: str):
    base_origin = urlparse(base_url).netloc

    def handle(route) -> None:
        url = route.request.url
        parsed = urlparse(url)
        if parsed.netloc == base_origin:
            route.continue_()
            return

        # KVKK (Görev 21b): sayfalar hiçbir üçüncü tarafa istek atmamalı. Kayıt tutulur ve reddedilir.
        DISARI_ISTEKLER.append(url)
        route.abort()

    return handle


_RAPOR_ANAHTARI = pytest.StashKey[dict]()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    sonuc = yield
    rapor = sonuc.get_result()
    if rapor.when == "call":
        item.stash[_RAPOR_ANAHTARI] = {"call_failed": rapor.failed}


@pytest.fixture()
def browser_page(request, e2e_base_url: str, browser):
    context = browser.new_context(
        locale="tr-TR",
        viewport={"width": 1440, "height": 1000},
        geolocation={"latitude": 41.0082, "longitude": 28.9784},
        permissions=["geolocation"],
        # Playwright'ın `wait_for_function("...")` dizgeleri sayfada eval gibi çalışır ve CSP'ye takılır (Görev 28-3). CSP'nin kendisi
        # `test_csp_uygulamayi_bozmaz.py` içinde bypass OLMADAN sınanır; burada yalnız test düzeneği için kapalı.
        bypass_csp=True,
    )
    DISARI_ISTEKLER.clear()
    context.route("**/*", _external_asset_handler(e2e_base_url))
    # İz her testte tutulur; yalnız başarısız testte .tmp/reports/e2e_failures/<test>/ altına yazılır.
    context.tracing.start(screenshots=True, snapshots=True, sources=True)
    page = context.new_page()
    runtime_errors: list[str] = []
    console_lines: list[str] = []
    page.on("pageerror", lambda error: runtime_errors.append(str(error)))
    page.on("console", lambda msg: console_lines.append(f"[{msg.type}] {msg.text}"))
    yield page, context, runtime_errors
    name = os.environ.get("PYTEST_CURRENT_TEST", "test").split("::")[-1].split(" ")[0]
    failed = bool(request.node.stash.get(_RAPOR_ANAHTARI, {}).get("call_failed"))
    if failed:
        out = REPO_ROOT / ".tmp" / "reports" / "e2e_failures" / name
        out.mkdir(parents=True, exist_ok=True)
        try:
            page.screenshot(path=str(out / "ekran.png"), full_page=True)
        except playwright_sync.Error:
            pass
        (out / "konsol.log").write_text("\n".join(console_lines), encoding="utf-8")
        (out / "disari_istekler.txt").write_text("\n".join(DISARI_ISTEKLER), encoding="utf-8")
        context.tracing.stop(path=str(out / "trace.zip"))
    else:
        context.tracing.stop()
    context.close()
    # KVKK: beklenmeyen dış istek test hatasıdır (üçüncü tarafa IP/User-Agent sızar).
    assert DISARI_ISTEKLER == [], f"Beklenmeyen dış istek: {DISARI_ISTEKLER}"


def next_phone() -> str:
    return f"0500000{next(_PHONE_SEQUENCE):04d}"


def seed_consents(context, base_url: str, *, yurtdisi: bool = True) -> None:
    """Oturumu açık hesap için GERÇEK rıza satırları ekler (güncel sürümlerle, API üzerinden)."""
    surumler = context.request.get(f"{base_url}/api/consent").json()["guncel_surumler"]
    turler = ["aydinlatma_okundu", "kullanim_kosullari", "saglik"] + (["yurtdisi"] if yurtdisi else [])
    for tur in turler:
        sonuc = context.request.post(
            f"{base_url}/api/consent",
            data={"consent_type": tur, "version": surumler[tur], "granted": True, "source": "kayit"},
        )
        assert sonuc.ok, sonuc.text()


def seed_authenticated_user(page, context, base_url: str, *, yurtdisi: bool = True) -> dict[str, str]:
    phone = next_phone()
    password = "E2ePass123"
    name = "Test Kullanici"
    register = context.request.post(
        f"{base_url}/api/register",
        data={"telefon": phone, "kullanici_adi": name, "sifre": password},
    )
    if register.status == 429:
        time.sleep(65)
        register = context.request.post(
            f"{base_url}/api/register",
            data={"telefon": phone, "kullanici_adi": name, "sifre": password},
        )
    assert register.ok, register.text()
    seed_consents(context, base_url, yurtdisi=yurtdisi)
    profile = context.request.post(
        f"{base_url}/api/profile/save",
        data={
            "kullanici_adi": name,
            "ad": name,
            "yas": 35,
            "cinsiyet": "erkek",
            "boy": 178,
            "kilo": 78,
            "hedef": "Saglikli Yasam",
            "hastaliklar": ["hipertansiyon"],
            "alerjiler": ["fistik"],
            "ilaclar": ["warfarin"],
            "tibbi_gecmis": None,
        },
    )
    assert profile.ok, profile.text()
    values = {
        "cm_telefon": phone,
        "cm_kullanici_adi": name,
        "cm_has_profile": "true",
        "cm_onboarding_done": "true",
    }
    page.add_init_script(
        "const values = " + json.dumps(values) + ";"
        "for (const [key, value] of Object.entries(values)) localStorage.setItem(key, value);"
    )
    return {"phone": phone, "password": password, "name": name}


@pytest.fixture()
def authenticated_page(browser_page, e2e_base_url: str):
    page, context, runtime_errors = browser_page
    user = seed_authenticated_user(page, context, e2e_base_url)
    page.goto(f"{e2e_base_url}/dashboard", wait_until="domcontentloaded")
    page.wait_for_function("window.AuthManager && window.WeeklyPlanManager && window.SmartGrocery")
    # Rıza denetimi profil yüklemesinden önce çalışır (Görev 21c): testler gerçek profil yüklenince başlar,
    # yoksa yüklemenin geç bitmesi testin kendi `window.currentProfile` ezmesini silerdi.
    page.wait_for_function("window.currentProfile && window.currentProfile.ana_kullanici")
    return page, context, runtime_errors, user


@pytest.fixture(scope="module")
def davetli_sunucu():
    """Görev 28-3b: BETA_DAVETLI_EPOSTALAR DOLU ayrı sunucu (kapalı beta). Ana oturum sunucusu etkilenmez."""
    default_temp_root = Path("C:/tmp") if os.name == "nt" else Path(tempfile.gettempdir())
    temp_root = Path(os.getenv("CUREMENU_E2E_TMP", str(default_temp_root))).resolve()
    temp_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="curemenu-e2e-davetli-", dir=temp_root) as temp_dir:
        runtime_dir = Path(temp_dir)
        port = _free_port()
        base_url = f"http://127.0.0.1:{port}"
        env = os.environ.copy()
        env.update({
            "APP_ENV": "test",
            "GOOGLE_API_KEY": "e2e-placeholder-key",
            "JWT_SECRET_KEY": "e2e-only-jwt-secret-not-for-production",
            "CUREMENU_DB_PATH": str(runtime_dir / "davetli.db"),
            "CHROMA_PERSIST_DIR": str(runtime_dir / "chroma"),
            "CORS_ORIGINS": base_url,
            "ALLOWED_HOSTS": "127.0.0.1,localhost,testserver",
            "CUREMENU_COOKIE_SECURE": "false",
            "LANGCHAIN_TRACING_V2": "false",
            "EMBEDDINGS_LOCAL_ONLY": "true",
            "QUOTA_BYPASS": "0",
            "BETA_DAVETLI_EPOSTALAR": "davetli-a@ornek.com, Davetli-C@ornek.com ,davetli-d@ornek.com,davetli-e@ornek.com",
            "PYTHONIOENCODING": "utf-8",
        })
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "api:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
            cwd=REPO_ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        output_lines: deque[str] = deque(maxlen=2000)
        assert process.stdout is not None
        thread = threading.Thread(target=_drain_server_output, args=(process.stdout, output_lines), daemon=True)
        thread.start()
        _wait_for_server(f"{base_url}/live", process, output_lines)
        yield {"base_url": base_url, "env": env}
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        thread.join(timeout=2)
        process.stdout.close()
        _chroma_tutamagi_birakilinca_sil(runtime_dir)
