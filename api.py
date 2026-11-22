"""
CureMenu — FastAPI Backend API
Refactored to use routers for modularity.
"""
import asyncio
import html
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
from dotenv import load_dotenv
from functools import lru_cache

load_dotenv()

from src import messages
from src.config import settings
from src.privacy.consent import RizaGerekli
from src.profile_context import HedefBulunamadi
from src.messages import (
    COK_FAZLA_ISTEK, VERITABANI_MESGUL, kota_asildi_metni, kullanici_hatasi, POSITIONING_TAGLINE,
    TIBBI_FERAGAT, TIBBI_FERAGAT_KISA, ONBOARDING_ORNEK_SORULAR
)
from src.db.billing import KotaAsildi
from src.db.dialect import VeritabaniMesgul
from src.quota_gate import iade_gerekir_mi, istek_fis_defteri_ac, kota_iade_et
from src.ilac_etkilesim import YAYGIN_ILACLAR
from src.routers import analytics, auth, profile, chat, tools, governance, grocery, privacy, beta_admin, media, dietitians, legal, consent, budget, foods, chat_v2
from src.logger import get_logger, log_failure
from src.rate_limit import limiter
from src.readiness import collect_readiness
from src.rules.registry import load_intolerance_options

logger = get_logger(__name__)
settings.validate_startup_security()
load_intolerance_options()  # fail-closed: bozuk seçim listesiyle uygulama açılmaz
if settings.QUOTA_BYPASS:
    logger.warning("QUOTA_BYPASS açık — test modu")

@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Günlük saklama işi (KVKK): yalnız CUREMENU_RETENTION_SCHEDULER=true iken, tek örnekli diskte.
    Görev 83/84: ucuz ısıtma (chromadb içe aktarma, besin sözlüğü, kısıt çözücü) BİTMEDEN istek alınmaz: bu yük istek
    son tarihi sayacının içinde ödenirse ilk kullanıcı fail-closed nötr cevap görür. Gömme modeli (torch, ağır) ise
    eskisi gibi arka plan iş parçacığında ısınır (Görev 72 K6); hazır olmadan gelen istek yüklemenin bitmesini bekler."""
    import threading

    from src import memory

    await asyncio.to_thread(memory.isit_ucuz)
    threading.Thread(target=memory.isit_model, name="gomme-isitma", daemon=True).start()
    gorev = None
    if settings.CUREMENU_RETENTION_SCHEDULER:
        from src.retention import gunluk_dongu

        gorev = asyncio.create_task(gunluk_dongu())
    yedek_gorevi = None
    if settings.CUREMENU_DB_BACKUP_SCHEDULER:
        from src.retention import yedek_gunluk_dongu

        yedek_gorevi = asyncio.create_task(yedek_gunluk_dongu())
    try:
        yield
    finally:
        for is_ in (gorev, yedek_gorevi):
            if is_ is not None:
                is_.cancel()


app = FastAPI(
    lifespan=lifespan,
    title="CureMenu API",
    version="1.0.0",
    debug=settings.DEBUG,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)

app.state.limiter = limiter
app.add_middleware(SlowAPIMiddleware)

app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts_list)


# İçerik güvenlik politikası (Görev 28-3, P1 borç). Tüm betik/stil/font/görüntü kaynakları aynı kökten (vendored); dış kaynak YOK.
# 'unsafe-inline' script/style: dondurulmuş `frontend/` satır içi onclick ve <script> kullanıyor (nonce tutmaz); bu bilinen zayıflıktır,
# Faz 2'de kalkacak. Kalan yönergeler (nesne, çerçeveleme, form hedefi, bağlantı, base) sıkıdır.
CSP = "; ".join((
    "default-src 'self'",
    "script-src 'self' 'unsafe-inline'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    "connect-src 'self'",
    "media-src 'self' blob:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
))
_CSP_DISI_YOLLAR = ("/docs", "/redoc", "/openapi.json")  # geliştirme belgeleri CDN kullanır; üretimde zaten kapalı


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(), geolocation=()")
    if not request.url.path.startswith(_CSP_DISI_YOLLAR):
        response.headers.setdefault("Content-Security-Policy", CSP)

    path = request.url.path
    if path.startswith("/api/") or path in {"/", "/dashboard", "/giris", "/kayit", "/sifre-sifirla", "/guven", "/analytics", "/internal/beta-admin", "/health", "/live", "/ready"}:
        response.headers.setdefault("Cache-Control", "no-store")

    forwarded_proto = request.headers.get("x-forwarded-proto", "").split(",", 1)[0].strip().lower()
    is_https = request.url.scheme == "https" or (settings.TRUST_PROXY_HEADERS and forwarded_proto == "https")
    if settings.is_production and is_https:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response

@app.middleware("http")
async def kota_iade_katmani(request: Request, call_next):
    """Ürün üretilmemiş bir istekte yanan kota hakkını geri verir (Operasyon 4 §3).

    Kota, LLM'e dokunulmadan önce commit edilir. Sağlayıcı 503 verdiğinde ya da
    zaman aşımına uğradığında kullanıcı bir hakkını ödemiş, karşılığında hiçbir
    şey almamış olur. İade bu kaybı kapatır.

    Tetikleyici istisna tipi değil, **yanıt durum kodudur**: router'lar sağlayıcı
    hatasını kendi gövdelerinde `except Exception` ile yakalayıp 503'ü kendileri
    döndürüyor (`src/routers/tools.py`), dolayısıyla bir `exception_handler` o
    yolda hiç ateşlenmez. Gövdesinden kaçan istisna da ayrıca yakalanır çünkü
    catch-all handler Starlette'in en dış katmanında (ServerErrorMiddleware)
    durur — yani onun ürettiği 500 buraya bir yanıt olarak hiç ulaşmaz.

    Fiş defteri istek başına burada açılır; kapı (`src/quota_gate.py`) uç nokta
    gövdesinin içinden aynı listeye ekleme yapar.
    """
    defter = istek_fis_defteri_ac()

    try:
        response = await call_next(request)
    except Exception:
        for fis in defter:
            kota_iade_et(fis)
        raise

    if iade_gerekir_mi(response.status_code):
        for fis in defter:
            kota_iade_et(fis)

    return response


@app.exception_handler(RateLimitExceeded)
async def rate_limit_turkce(request: Request, exc: RateLimitExceeded):
    return JSONResponse(status_code=429, content={"detail": COK_FAZLA_ISTEK})

@app.exception_handler(KotaAsildi)
async def kota_asildi_handler(request: Request, exc: KotaAsildi):
    """Kota reddini tek yerden 429'a çevirir.

    Bu handler olmadan `KotaAsildi` aşağıdaki catch-all'a düşer ve kullanıcı ticari bir
    limiti "beklenmeyen bir hata" (500) olarak görürdü. Tek yerde durması, altı router'da
    aynı try/except'i tekrarlamaktan da kurtarır.

    Gövde yalnızca Türkçe metni taşır: sayısal limit, tier adı veya kullanım geçmişi
    dışarı çıkmaz (zero-PHI ve ticari gizlilik).
    """
    return JSONResponse(
        status_code=429,
        content={"detail": kota_asildi_metni(exc.islem, exc.sifirlanma_tarihi)},
    )

@app.exception_handler(VeritabaniMesgul)
async def veritabani_mesgul_handler(request: Request, exc: VeritabaniMesgul):
    """Yazıcı kilidi alınamadı (Görev 55): fail-closed, kota/jeton değişmedi; istemci kısa süre sonra yeniden dener."""
    return JSONResponse(status_code=503, content={"detail": VERITABANI_MESGUL}, headers={"Retry-After": "2"})

@app.exception_handler(RizaGerekli)
async def riza_gerekli_handler(request: Request, exc: RizaGerekli):
    mesaj = messages.RIZA_GEREKLI_YURTDISI if "yurtdisi" in exc.missing else messages.RIZA_GEREKLI_SAGLIK
    return JSONResponse(
        status_code=403,
        content={"code": "consent_required", "missing": exc.missing, "detail": mesaj},
    )

@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

@app.exception_handler(auth.SifreHatali)
async def sifre_hatali_handler(request: Request, exc: auth.SifreHatali):
    """Görev 72 K7a: yanlış şifre 403 + code (consent_required ile aynı düz gövde); 401 yalnız oturum anlamında."""
    return JSONResponse(status_code=403, content={"code": "sifre_hatali", "detail": messages.SIFRE_DOGRULANAMADI})

@app.exception_handler(HedefBulunamadi)
async def hedef_bulunamadi_handler(request: Request, exc: HedefBulunamadi):
    """Görev 84 A2: sahip olunmayan/olmayan hedef kimliği → tek biçim 404 (üye varlığı sızmaz)."""
    return JSONResponse(status_code=404, content={"code": messages.HEDEF_BULUNAMADI_KODU, "detail": messages.HEDEF_BULUNAMADI})

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    log_failure(logger, "unhandled_request", exc, component="api")
    hata_mesaji = kullanici_hatasi(exc)
    return JSONResponse(status_code=500, content={"success": False, "detail": hata_mesaji})

_cors_origins = settings.cors_origins_list
_allow_credentials = "*" not in _cors_origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=_allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="frontend"), name="static")

@app.get("/favicon.ico", include_in_schema=False)
async def serve_favicon():
    return FileResponse("frontend/favicon.svg", media_type="image/svg+xml")

@app.get("/")
async def serve_home():
    return FileResponse("frontend/index.html")

@app.get("/giris")
async def serve_giris():
    """`{{DESTEK_ILETISIM}}` yasal alanlarla aynı kapıdan (settings) doldurulur; değer HTML'e KAÇIŞLANARAK girer."""
    metin = Path("frontend/giris.html").read_text(encoding="utf-8")
    return HTMLResponse(metin.replace("{{DESTEK_ILETISIM}}", html.escape(settings.DESTEK_ILETISIM.strip())))

@app.get("/sifre-sifirla")
async def serve_sifre_sifirla():
    return FileResponse("frontend/sifre-sifirla.html")

_PILOT_SERIT_ISARETI = "<!--PILOT_SERIT-->"


def _pilot_seritli_sayfa(yol: str) -> HTMLResponse:
    """Görev 79: işaret yalnız `APP_ENV=pilot`ta sabit uyarı şeridiyle değişir; diğer ortamlarda silinir."""
    metin = Path(yol).read_text(encoding="utf-8")
    serit = (
        '<div role="note" style="background:#fff3cd;color:#5c4300;padding:8px 16px;text-align:center;font-size:14px">'
        f"{html.escape(messages.PILOT_SERIT_METNI)}</div>"
        if settings.APP_ENV.strip().lower() == "pilot"
        else ""
    )
    return HTMLResponse(metin.replace(_PILOT_SERIT_ISARETI, serit))

@app.get("/kayit")
async def serve_kayit():
    return _pilot_seritli_sayfa("frontend/kayit.html")

@app.get("/dashboard")
async def serve_dashboard():
    return _pilot_seritli_sayfa("frontend/dashboard.html")

@app.get("/aydinlatma")
@app.get("/gizlilik")
@app.get("/kullanim-kosullari")
async def serve_yasal():
    return FileResponse("frontend/yasal.html")

@app.get("/guven")
async def serve_guven():
    return FileResponse("frontend/guven.html")

@app.get("/analytics")
async def serve_analytics():
    return FileResponse("frontend/analytics.html")

@app.get("/internal/beta-admin")
async def serve_beta_admin():
    return FileResponse("frontend/beta-admin.html")

@app.get("/health")
async def health_check():
    return {"status": "ok", "service": "CureMenu API"}

@app.get("/live")
async def live_check():
    return {"status": "ok", "service": "CureMenu API"}

@app.get("/ready")
async def ready_check():
    readiness = collect_readiness()
    status_code = 200 if readiness["ready"] else 503
    return JSONResponse(
        status_code=status_code,
        content={
            "status": "ready" if readiness["ready"] else "not_ready",
            **readiness,
        },
    )

@lru_cache(maxsize=1)
def _get_public_metinler_cached():
    return {
        "tagline": POSITIONING_TAGLINE,
        "tibbi_feragat": TIBBI_FERAGAT,
        "tibbi_feragat_kisa": TIBBI_FERAGAT_KISA,
        "ornek_sorular": ONBOARDING_ORNEK_SORULAR,
        "yaygin_ilaclar": YAYGIN_ILACLAR,
    }

@app.get("/api/public/metinler")
async def public_metinler():
    return _get_public_metinler_cached()

# Routers
app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(chat.router)
app.include_router(tools.router)
app.include_router(governance.router)
app.include_router(grocery.router)
app.include_router(privacy.router)
app.include_router(analytics.router)
app.include_router(beta_admin.router)
app.include_router(media.router)
app.include_router(dietitians.router)
app.include_router(legal.router)
app.include_router(consent.router)
app.include_router(budget.router)
app.include_router(foods.router)
app.include_router(chat_v2.router)
