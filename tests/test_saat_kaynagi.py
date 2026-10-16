"""Tek saat kaynağı (src/saat.py) — Görev 27.

Karar/süre/gün hesabı doğrudan `datetime.now` / `date.today` ile yapılırsa testlerin sabitlediği saat
görmezden gelinir (bütçe önerisi 410 hatası) ve sunucu UTC'deyken Istanbul günüyle 3 saat kayar.
"""
from __future__ import annotations

import dataclasses
import re
from datetime import datetime, timezone
from pathlib import Path

from src import saat
from src.budget.servis import Baglam

KOK = Path(__file__).resolve().parent.parent


def _baglam_simdi():
    varsayilan = next(f for f in dataclasses.fields(Baglam) if f.name == "simdi").default
    return varsayilan()


def test_baglam_simdi_gercek_tarihten_farkli_sabit_saati_gorur(sabit_saat):
    sabit_saat.ayarla(datetime(2020, 3, 5, 9, 0, tzinfo=timezone.utc))
    assert _baglam_simdi().year == 2020  # gerçek saat 2026 → eskiden 410 üretirdi


def test_baglam_simdi_gun_donumunde_istanbul_gunune_gore(sabit_saat):
    # UTC 14 Ekim 22:30 = Istanbul 15 Ekim 01:30
    sabit_saat.ayarla(datetime(2026, 10, 14, 22, 30, tzinfo=timezone.utc))
    simdi = _baglam_simdi()
    assert simdi == datetime(2026, 10, 15, 1, 30)
    assert simdi == saat.simdi()
    # 14 Ekim için kurulan öneri 14 Ekim 23:59:59'da biter → Istanbul'da artık süresi dolmuş
    son = datetime.fromisoformat(datetime.combine(saat.bugun().replace(day=14), datetime.max.time()).replace(microsecond=0).isoformat())
    assert simdi > son
    # Aynı an UTC-naive okunsaydı (eski davranış) öneri hâlâ geçerli görünürdü
    assert datetime(2026, 10, 14, 22, 30) < son


KORUNAN = ("src/budget", "src/quality", "src/rules", "src/routers", "src/nodes.py", "src/retention.py", "src/analytics.py", "src/curebot_v2")
YASAK = re.compile(r"datetime\.(?:now|utcnow|today)\s*\(|date\.today\s*\(")
# Kozmetik zaman damgası: karar/süre/gün hesabına girmez. (dosya, satır parçası) — açık izin listesi.
IZIN = {
    ("src/routers/profile.py", "simdi = datetime.now().isoformat()"),  # kozmetik damga
    # Süre hesabı ama UTC-aware doğru: karşılaştırılan damgalar da UTC; APP_TZ yerel saati kullanmak yanlış olurdu.
    ("src/retention.py", "simdi = simdi or datetime.now(timezone.utc)"),
    ("src/analytics.py", 'datetime.now(timezone.utc).isoformat()'),  # olay zamanı: UTC damga
    ("src/analytics.py", "now = datetime.now(timezone.utc)"),  # 24s/7g/tutma pencereleri UTC olay damgalarıyla karşılaştırılır
}


def test_karar_katmanlari_dogrudan_saat_okumaz():
    ihlaller = []
    for yol in KORUNAN:
        p = KOK / yol
        dosyalar = [p] if p.is_file() else sorted(p.rglob("*.py"))
        for dosya in dosyalar:
            goreli = dosya.relative_to(KOK).as_posix()
            for no, satir in enumerate(dosya.read_text(encoding="utf-8").splitlines(), 1):
                if YASAK.search(satir) and not any(g == goreli and parca in satir for g, parca in IZIN):
                    ihlaller.append(f"{goreli}:{no}: {satir.strip()}")
    assert not ihlaller, "src.saat kullan (veya kozmetikse IZIN'e ekle):\n" + "\n".join(ihlaller)

