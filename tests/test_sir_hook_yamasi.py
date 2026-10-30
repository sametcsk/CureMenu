"""Sır hook'unun (`.claude/hooks/secret_env_guard.py`) davranış testleri.

Yama gerekçesi: hook, `NAME: Optional[str] = None` gibi tip bildirimli boş alan tanımını gerçek sır sandığı
için engelliyordu (yanlış pozitif) ve `NAME: str = "gerçek-değer"` biçimini kaçırıyordu. Yama bu iki durumu
düzeltti. Yamanın farkı `.tmp/sir_hook_yamasi.diff`'te, gerekçesi günlük raporda (Görev 42-2).
Yama uygulandığı için "orijinal hook yanlış pozitifi üretir" ve "orijinalde yakalanan her şey yamalıda da
yakalanır" testleri kalıcı sürümden ÇIKARILDI: orijinal artık diskte yok, karşılaştırılacak bir şey kalmadı.
Gerçek sır benzeri değerler çalışma anında parçalardan kurulur (dosyanın kendisi hook'a takılmasın).
"""
import importlib.util
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parent.parent


def _yukle(yol: Path, ad: str):
    spec = importlib.util.spec_from_file_location(ad, yol)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


YAMALI = _yukle(KOK / ".claude" / "hooks" / "secret_env_guard.py", "sir_hook")

AD = "CUREMENU_" + "DATABASE_URL"
GERCEK_PG = "postgresql://" + "app:Xk93mQz7LpR2vT8w" + "@db.prod-host.internal/prod"
GERCEK_ANAHTAR = "Zq8" + "Lm3Vx9Tr2Bw7Nc5Hd"  # 17 karakter, karışık sınıf


def engellenir(modul, metin: str) -> bool:
    try:
        modul._check_text_for_secrets(metin, "t")
    except modul.Blocked:
        return True
    return False


# --- muaf olması gerekenler ---------------------------------------------------

MUAF = [
    f"    {AD}: Optional[str] = None\n",
    f"{AD}: str = \"\"\n",
    f"{AD}: str | None = None  # not\n",
    f"  {AD}: Optional[str] = ''\n",
    "    JWT_SECRET_KEY: Optional[str] = None\n",
    "    GOOGLE_API_KEY: str\n",
]


@pytest.mark.parametrize("metin", MUAF)
def test_bos_alan_tanimi_muaf(metin):
    assert not engellenir(YAMALI, metin)


# --- yine yakalanması gerekenler ----------------------------------------------

YAKALANAN = [
    f"{AD}={GERCEK_PG}\n",
    f"export {AD}={GERCEK_PG}\n",
    f"{AD}: \"{GERCEK_PG}\"\n",
    f"    {AD}: str = \"{GERCEK_PG}\"\n",
    f"    {AD}: Optional[str] = '{GERCEK_PG}'\n",
    f"    JWT_SECRET_KEY: str = \"{GERCEK_ANAHTAR}\"\n",
    f"JWT_SECRET_KEY={GERCEK_ANAHTAR}\n",
    f"{AD}: Optional[str] = None\n{AD}={GERCEK_PG}\n",  # muaf satır gerçek atamayı gizlemez
]


@pytest.mark.parametrize("metin", YAKALANAN)
def test_gercek_deger_atamasi_yakalanir(metin):
    assert engellenir(YAMALI, metin)


SAFE_ISARETLI = [
    f"{AD}=postgresql://user:changeme@localhost/db\n",
    f"    {AD}: str = \"postgresql://u:test-password@localhost/db\"\n",
    f"{AD}=${{DATABASE_HOST}}\n",
]


@pytest.mark.parametrize("metin", SAFE_ISARETLI)
def test_yer_tutucu_isaretleri_gecmeye_devam_eder(metin):
    assert not engellenir(YAMALI, metin)


def test_genel_sir_deseni_degismedi():
    metin = "api_key = " + '"' + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4" + '"'
    assert engellenir(YAMALI, metin)
