"""Güvenlik kapısı tabanını güncelleyen tek yol.

    python -m tests.safety_gate.update_baseline --reason "<neden>"
    python -m tests.safety_gate.update_baseline --reason "..." --allow-release --provenance <decision_id>
    python -m tests.safety_gate.update_baseline --reason "..." --refresh-fixture
    python -m tests.safety_gate.update_baseline --reason "..." --init

Yalnız sıkılaşma varsa bayraksız çalışır. Gevşeme varsa `--allow-release --provenance`
ister; karar `data/catalog_decisions.provenance.json` içinde `yon=gevsetme` ve
`uzman_onayi=onaylandi` olmalıdır. Her güncelleme BASELINE_LOG.md'ye yazılır.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

from . import gate

REPO_KOKU = gate.KAPI_DIZINI.parents[1]
KARAR_DOSYASI = REPO_KOKU / "data" / "catalog_decisions.provenance.json"
LOG_DOSYASI = gate.KAPI_DIZINI / "BASELINE_LOG.md"
RAPOR_DOSYASI = REPO_KOKU / ".tmp" / "reports" / "safety_gate_update.txt"


def izin_hatasi(fark: dict, *, allow_release: bool, provenance: str | None, karar_yolu: Path) -> str | None:
    """Güncelleme reddedilecekse nedenini, izinliyse None döndürür."""
    if not any(f["gevseme"] for f in fark.values()):
        return None
    if not allow_release:
        return "Gevşeme var; yalnız --allow-release --provenance <decision_id> ile güncellenebilir."
    if not provenance:
        return "--allow-release için --provenance <decision_id> zorunlu."
    kararlar = json.loads(Path(karar_yolu).read_text(encoding="utf-8")).get("decisions", [])
    karar = next((k for k in kararlar if k.get("decision_id") == provenance), None)
    if karar is None:
        return f"Karar bulunamadı: {provenance}"
    if karar.get("yon") != "gevsetme":
        return f"Karar {provenance} bir gevşetme kararı değil (yon={karar.get('yon')!r})."
    if karar.get("uzman_onayi") != "onaylandi":
        return f"Karar {provenance} uzman onaylı değil (uzman_onayi={karar.get('uzman_onayi')!r})."
    return None


def _llm_payload_dok() -> dict:
    """llm_payload yolunu pytest yalıtım zarfı içinde toplar (TestClient + geçici DB/Chroma)."""
    with tempfile.TemporaryDirectory() as gecici:
        hedef = Path(gecici) / "llm_payload.json"
        sonuc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
             "tests/safety_gate/test_safety_gate.py::test_llm_payload_dokum"],
            cwd=REPO_KOKU, env={**os.environ, "SAFETY_GATE_LLM_DOKUM": str(hedef)},
            capture_output=True, text=True,
        )
        if sonuc.returncode != 0 or not hedef.exists():
            raise RuntimeError("llm_payload toplanamadı:\n" + sonuc.stdout[-2000:])
        return json.loads(hedef.read_text(encoding="utf-8"))


def _head() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_KOKU,
                              capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "bilinmiyor"


def _log_yaz(neden: str, fark: dict | None, provenance: str | None, fikstur_yenilendi: bool) -> None:
    satirlar = [f"\n## {date.today().isoformat()} — {neden}", "", f"- HEAD: `{_head()}`",
                f"- Serbest bırakma kararı: {provenance or 'yok'}",
                f"- Fikstür yenilendi: {'evet' if fikstur_yenilendi else 'hayır'}"]
    if fark is None:
        satirlar.append("- İlk taban (`--init`).")
    else:
        for yol, f in fark.items():
            satirlar.append(f"- {yol}: gevşeme {len(f['gevseme'])}, sıkılaşma {len(f['sikilasma'])}, "
                            f"bilgi {len(f['bilgi'])}")
        satirlar.extend(f"  - {s}" for s in gate.rapor_satirlari(fark)[:20])
    if not LOG_DOSYASI.exists():
        LOG_DOSYASI.write_text("# Güvenlik kapısı taban günlüğü\n\nHer satır "
                               "`python -m tests.safety_gate.update_baseline` tarafından yazılır; "
                               "elle düzenlenmez.\n", encoding="utf-8")
    with LOG_DOSYASI.open("a", encoding="utf-8") as fh:
        fh.write("\n".join(satirlar) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tests.safety_gate.update_baseline")
    ap.add_argument("--reason", required=True)
    ap.add_argument("--allow-release", action="store_true")
    ap.add_argument("--provenance")
    ap.add_argument("--refresh-fixture", action="store_true", help="canlı DB'den salt okumayla yeniden dondur")
    ap.add_argument("--init", action="store_true", help="yalnız taban yokken: ilk taban")
    args = ap.parse_args(argv)

    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    from src.config import settings

    tarifler = gate.canli_tarifleri_oku(settings.CUREMENU_DB_PATH) if args.refresh_fixture else gate.fiksturu_yukle()
    onceki_fikstur = gate.FIKSTUR.read_text(encoding="utf-8") if gate.FIKSTUR.exists() else None
    gate.fiksturu_yaz(tarifler)  # toplayıcılar fikstürü dosyadan okur; ret halinde geri yazılır
    try:
        with tempfile.TemporaryDirectory() as gecici, gate.gecici_ortam(Path(gecici) / "gate.db"):
            gate.fiksturu_db_ye_yaz(tarifler)
            simdi = gate.topla()
        simdi[gate.LLM_YOLU] = _llm_payload_dok()
    except BaseException:
        if onceki_fikstur is not None:
            gate.FIKSTUR.write_text(onceki_fikstur, encoding="utf-8")
        raise

    if args.init:
        if (gate.TABAN_DIZINI / "recipes.json").exists():
            print("Taban zaten var; --init yalnız ilk kurulum içindir.")
            return 1
        gate.tabani_yaz(simdi)
        _log_yaz(args.reason, None, None, args.refresh_fixture)
        print(f"İlk taban yazıldı: {len(tarifler)} tarif, {len(simdi['recipes']['gecen'])} profil.")
        return 0

    fark = gate.karsilastir(gate.tabani_yukle(eksik_bos=True), simdi, yollar=gate.TUM_YOLLAR)
    # Taban dosyası olmayan yol ilk kez başlatılıyor: bugünkü durum kabul edilen başlangıçtır,
    # gevşeme sayılmaz. (Kapı eksik dosyada hata verir; silmek kapıyı atlatmaz.)
    for yol in gate.TUM_YOLLAR:
        if not (gate.TABAN_DIZINI / f"{yol}.json").exists():
            fark[yol] = {"gevseme": [], "sikilasma": [], "bilgi": [f"yeni yol başlatıldı: {yol}"]}
    RAPOR_DOSYASI.parent.mkdir(parents=True, exist_ok=True)
    RAPOR_DOSYASI.write_text("\n".join(gate.rapor_satirlari(fark)) + "\n", encoding="utf-8")
    for yol, f in fark.items():
        print(f"{yol}: gevşeme {len(f['gevseme'])}, sıkılaşma {len(f['sikilasma'])}, bilgi {len(f['bilgi'])}")

    if hata := izin_hatasi(fark, allow_release=args.allow_release, provenance=args.provenance,
                           karar_yolu=KARAR_DOSYASI):
        if onceki_fikstur is not None:
            gate.FIKSTUR.write_text(onceki_fikstur, encoding="utf-8")
        print(f"REDDEDİLDİ: {hata}\nAyrıntı: {RAPOR_DOSYASI}")
        return 1
    if not any(f[t] for f in fark.values() for t in ("gevseme", "sikilasma", "bilgi")):
        print("Fark yok; taban değişmedi.")
        return 0
    gate.tabani_yaz(simdi)
    _log_yaz(args.reason, fark, args.provenance if args.allow_release else None, args.refresh_fixture)
    print(f"Taban güncellendi. Günlük: {LOG_DOSYASI}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
