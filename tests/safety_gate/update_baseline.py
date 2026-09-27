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


def _kararlar(karar_yolu: Path, provenance) -> tuple[list[dict], list[str]]:
    idler = [provenance] if isinstance(provenance, str) else list(provenance or [])
    kayit = json.loads(Path(karar_yolu).read_text(encoding="utf-8")).get("decisions", [])
    bulunan = [k for k in kayit if k.get("decision_id") in idler]
    return bulunan, sorted(set(idler) - {k["decision_id"] for k in bulunan})


def izin_hatasi(fark: dict, *, allow_release: bool, provenance, karar_yolu: Path,
                allow_fail_closed_open: bool = False, kapsam_ihlalleri: list[str] | None = None,
                acilan_kurallar: dict[str, list[str]] | None = None) -> str | None:
    """Güncelleme reddedilecekse nedenini, izinliyse None döndürür.

    Gevşeme: --allow-release + yon=gevsetme, uzman_onayi=onaylandi karar.
    Fail-closed açılma (profil 422'den çıktı): --allow-fail-closed-open + tur=alerji_kurali_olusturma,
    onaylayan=kurucu karar + kapsam denetimi koşmuş ve temiz (kapsam_ihlalleri == []).
    """
    gevseme = any(f.get("gevseme") for f in fark.values())
    acilma = any(f.get("fail_closed_acilma") for f in fark.values())
    kararlar, eksik = _kararlar(karar_yolu, provenance) if (gevseme or acilma) else ([], [])
    if gevseme:
        if not allow_release:
            return "Gevşeme var; yalnız --allow-release --provenance <decision_id> ile güncellenebilir."
        if not provenance:
            return "--allow-release için --provenance <decision_id> zorunlu."
        if eksik:
            return f"Karar bulunamadı: {', '.join(eksik)}"
        if not any(k.get("yon") == "gevsetme" and k.get("uzman_onayi") == "onaylandi" for k in kararlar):
            return "Kararlar arasında uzman onaylı bir gevşetme kararı yok (yon=gevsetme, uzman_onayi=onaylandi)."
    if acilma:
        if not allow_fail_closed_open:
            return ("Fail-closed açılma var (profil 422'den çıktı); yalnız --allow-fail-closed-open "
                    "--provenance <kural kararı> ve temiz kapsam denetimiyle güncellenebilir.")
        if not provenance or eksik:
            return f"Kural kararı bulunamadı: {', '.join(eksik) or '(yok)'}"
        kural_kararlari = [k for k in kararlar
                           if k.get("tur") == "alerji_kurali_olusturma" and k.get("onaylayan") == "kurucu"]
        if not kural_kararlari:
            return "Kararlar arasında kurucu onaylı bir alerji_kurali_olusturma kararı yok."
        # Karar, açılan profile bağlı olmalı: eski bir kural kararı başka bir alerjenin açılmasına izin vermez.
        izinli_kurallar = {r for k in kural_kararlari for r in k.get("etkilenen_kurallar") or []}
        if acilan_kurallar is None:
            return "Açılan profillerin kuralları bilinmiyor; karar eşleşmesi yapılamadı."
        bagsiz = sorted(p for p, kurallar in acilan_kurallar.items() if not set(kurallar) & izinli_kurallar)
        if bagsiz:
            return f"Açılan profil verilen kural kararlarına bağlı değil: {', '.join(bagsiz[:5])}"
        if kapsam_ihlalleri is None:
            return "Kapsam denetimi koşmadı."
        if kapsam_ihlalleri:
            return f"Kapsam denetimi kaldı ({len(kapsam_ihlalleri)} ihlal): {kapsam_ihlalleri[0]}"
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
                f"- Serbest bırakma / kural kararı: {provenance or 'yok'}",
                f"- Fikstür yenilendi: {'evet' if fikstur_yenilendi else 'hayır'}"]
    if fark is None:
        satirlar.append("- İlk taban (`--init`).")
    else:
        for yol, f in fark.items():
            satirlar.append(f"- {yol}: gevşeme {len(f['gevseme'])}, "
                            f"fail-closed açılma {len(f.get('fail_closed_acilma', []))}, "
                            f"sıkılaşma {len(f['sikilasma'])}, bilgi {len(f['bilgi'])}")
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
    ap.add_argument("--allow-fail-closed-open", action="store_true",
                    help="profil 422'den çıkışını tabana al (kurucu kural kararı + temiz kapsam denetimi)")
    ap.add_argument("--provenance", nargs="+", metavar="DECISION_ID")
    ap.add_argument("--refresh-fixture", action="store_true", help="canlı DB'den salt okumayla yeniden dondur")
    ap.add_argument("--init", action="store_true", help="yalnız taban yokken: ilk taban")
    ap.add_argument("--yeni-yol", nargs="+", default=[], metavar="YOL",
                    help="taban dosyası henüz olmayan yeni bir yolu başlat (eksik dosya aksi halde red)")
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

    # Taban dosyası eksik yol yalnız açık --yeni-yol ile başlatılır: var olan bir tabanın dosyasını silip
    # "yeni yol" diye başlatmak gevşemeyi ya da 422 açılmasını bayraksız tabana alırdı.
    eksik = [y for y in gate.TUM_YOLLAR if not (gate.TABAN_DIZINI / f"{y}.json").exists()]
    if izinsiz := sorted(set(eksik) - set(args.yeni_yol)):
        if onceki_fikstur is not None:
            gate.FIKSTUR.write_text(onceki_fikstur, encoding="utf-8")
        print(f"REDDEDİLDİ: taban dosyası eksik: {', '.join(izinsiz)} (yeni yol ise --yeni-yol ile başlatın)")
        return 1
    taban = gate.tabani_yukle(eksik_bos=True)
    fark = gate.karsilastir(taban, simdi, yollar=gate.TUM_YOLLAR)
    for yol in eksik:
        fark[yol] = {"gevseme": [], "sikilasma": [], "bilgi": [f"yeni yol başlatıldı: {yol}"],
                     "fail_closed_acilma": []}
    RAPOR_DOSYASI.parent.mkdir(parents=True, exist_ok=True)
    RAPOR_DOSYASI.write_text("\n".join(gate.rapor_satirlari(fark)) + "\n", encoding="utf-8")
    for yol, f in fark.items():
        print(f"{yol}: gevşeme {len(f['gevseme'])}, fail-closed açılma {len(f.get('fail_closed_acilma', []))}, "
              f"sıkılaşma {len(f['sikilasma'])}, bilgi {len(f['bilgi'])}")

    kapsam_ihlalleri = None
    acilan = gate._acilan_profiller(taban.get("constraints", {}), simdi["constraints"])
    acilan_kurallar = {p: simdi["constraints"][p]["kurallar"] for p in acilan}
    if args.allow_fail_closed_open:
        from scripts.catalog_pipeline.hat import _kayit_oku, _llm_kaydi, _sorulan_kodlar, kapsam_denetimi

        kayit_ham = _kayit_oku()
        if kayit_ham is not None:
            kapsam_ihlalleri = kapsam_denetimi(simdi, tarifler, _llm_kaydi(kayit_ham), acilan,
                                               sorulan_kodlar=_sorulan_kodlar(kayit_ham))
            print(f"kapsam denetimi: {'koşmadı (LLM satırı yok)' if kapsam_ihlalleri is None else len(kapsam_ihlalleri)} ihlal")
    if hata := izin_hatasi(fark, allow_release=args.allow_release, provenance=args.provenance,
                           karar_yolu=KARAR_DOSYASI, allow_fail_closed_open=args.allow_fail_closed_open,
                           kapsam_ihlalleri=kapsam_ihlalleri, acilan_kurallar=acilan_kurallar):
        if onceki_fikstur is not None:
            gate.FIKSTUR.write_text(onceki_fikstur, encoding="utf-8")
        print(f"REDDEDİLDİ: {hata}\nAyrıntı: {RAPOR_DOSYASI}")
        return 1
    if not any(f.get(t) for f in fark.values() for t in ("gevseme", "fail_closed_acilma", "sikilasma", "bilgi")):
        print("Fark yok; taban değişmedi.")
        return 0
    gate.tabani_yaz(simdi)
    izinli = args.allow_release or args.allow_fail_closed_open
    _log_yaz(args.reason, fark, ", ".join(args.provenance) if izinli and args.provenance else None,
             args.refresh_fixture)
    print(f"Taban güncellendi. Günlük: {LOG_DOSYASI}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
