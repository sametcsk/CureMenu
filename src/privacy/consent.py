"""KVKK rıza kapısı (Görev 21c): sağlık verisi ve yurt dışı (LLM) aktarımı için fail-closed denetim.

İki kapı vardır ve ikisi de eksik rızada 403 `{"code": "consent_required", "missing": [...]}` döner:

* **Uç nokta kapısı** (`saglik_rizasi_sart`, `yurtdisi_rizasi_sart`): FastAPI bağımlılığı, iş başlamadan
  önce çalışır. Geçerli rıza = güncel sürümde, türün son satırı `granted=1`. Metin sürümü yükselirse
  eski sürümlü rıza geçersizdir.
* **LLM merkezi kapısı** (`llm_izni_kontrol`, `src/llm.py` içinden): uç nokta kapısının açtığı bağlam
  değişkeniyle hesabı bilir ve her model çağrısından ÖNCE `yurtdisi` rızasına bakar. Bir uç nokta
  kapıyı unutsa bile LLM'e veri gitmez. Hesap bağlamı yoksa gerçek kullanıcı ortamında çağrı reddedilir;
  betik/sistem işleri `sistem_cagrisi()` ile açıkça işaretlenir.

Deterministik özellikler (alerji/ilaç kontrolü, kural motoru, besin hesabı) LLM çağırmadığı için
yurt dışı rızası olmadan da çalışır. Bu modül rıza kapısını kapatan bir bayrak İÇERMEZ.
"""
import contextvars
import sqlite3
from contextlib import contextmanager

from fastapi import Depends, HTTPException
from starlette.concurrency import run_in_threadpool

from src.auth import get_current_user
from src.config import settings
from src.db.consent import riza_guncel_durumlar_db
from src.db.profiles import account_id_cozumle
from src.messages import PROFIL_BULUNAMADI
from src.privacy.legal import RIZA_TURU_ONEKI, guncel_surum, surum_gecerli_mi

# Kayıtta ayrı ekranda istenen zorunlu rıza (sağlık) ve isteğe bağlı rıza (yurt dışı).
SAGLIK, YURTDISI = "saglik", "yurtdisi"

_SISTEM = object()
_llm_hesabi: contextvars.ContextVar = contextvars.ContextVar("llm_hesabi", default=None)


class RizaGerekli(Exception):
    """Eksik/geçersiz rıza. `api.py` bunu 403 + consent_required gövdesine çevirir."""

    def __init__(self, missing: list[str]) -> None:
        super().__init__("consent_required: " + ",".join(missing))
        self.missing = list(missing)


def gecerli_rizalar(account_id: str, conn: sqlite3.Connection = None) -> set[str]:
    """Hesap düzeyinde (member_id yok) güncel sürümde ve `granted=1` olan rıza türleri."""
    gecerli: set[str] = set()
    for kayit in riza_guncel_durumlar_db(account_id, conn=conn):
        if kayit["member_id"] is None and kayit["granted"] and surum_gecerli_mi(
            kayit["consent_type"], kayit["version"]
        ):
            gecerli.add(kayit["consent_type"])
    return gecerli


def eksik_rizalar(account_id: str, gerekli: tuple[str, ...], conn: sqlite3.Connection = None) -> list[str]:
    gecerli = gecerli_rizalar(account_id, conn=conn)
    return [tur for tur in gerekli if tur not in gecerli]


def llm_hesabini_ayarla(account_id: str | None) -> None:
    _llm_hesabi.set(account_id)


@contextmanager
def sistem_cagrisi():
    """Kullanıcı verisi taşımayan sistem işi (betik, değerlendirme): LLM merkezi hesap aramaz."""
    belirteç = _llm_hesabi.set(_SISTEM)
    try:
        yield
    finally:
        _llm_hesabi.reset(belirteç)


def llm_izni_kontrol() -> None:
    """`invoke_with_model_fallback` her model çağrısından önce çağırır; eksikse RizaGerekli."""
    hesap = _llm_hesabi.get()
    if hesap is _SISTEM:
        return
    if hesap is None:
        if settings.is_real_user_environment:
            raise RizaGerekli([YURTDISI])
        return
    eksik = eksik_rizalar(hesap, (SAGLIK, YURTDISI))
    if eksik:
        raise RizaGerekli(eksik)


async def _hesap(kimlik: str = Depends(get_current_user)) -> str:
    """Kimliği hesaba çevirir. Çözülemeyen kimlik (silinmiş hesap, uydurma token) için hiçbir iş
    yapılmaz; sağlık uçlarının daha önce de verdiği 404 korunur."""
    account_id = await run_in_threadpool(account_id_cozumle, kimlik)
    if not account_id:
        raise HTTPException(status_code=404, detail=PROFIL_BULUNAMADI)
    return account_id


async def _kapi(account_id: str, gerekli: tuple[str, ...]) -> str:
    llm_hesabini_ayarla(account_id)
    eksik = await run_in_threadpool(eksik_rizalar, account_id, gerekli)
    if eksik:
        raise RizaGerekli(eksik)
    return account_id


async def yurtdisi_kontrol(account_id: str) -> str:
    """Bir uç noktanın yalnız LLM'e gideceği dalda, kota harcanmadan ÖNCE çağrılır (deterministik dal
    yurt dışı rızası istemez)."""
    return await _kapi(account_id, (SAGLIK, YURTDISI))


async def saglik_rizasi_sart(account_id: str = Depends(_hesap)) -> str:
    """Sağlık verisi işleyen uç noktalar: güncel sürümde `saglik` yoksa 403."""
    return await _kapi(account_id, (SAGLIK,))


async def yurtdisi_rizasi_sart(account_id: str = Depends(_hesap)) -> str:
    """LLM kullanan uç noktalar: `saglik` + `yurtdisi` yoksa 403 (LLM'e hiç gidilmez)."""
    return await _kapi(account_id, (SAGLIK, YURTDISI))


def riza_turu_surumleri() -> dict[str, str]:
    return {tur: guncel_surum(onek) for tur, onek in RIZA_TURU_ONEKI.items()}
