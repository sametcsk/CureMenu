"""Mevcut küçük Chroma koleksiyonunu HNSW dizini diske yazılacak biçimde yeniden kurar (veri aynen taşınır).

Neden: Chroma HNSW'yi yalnız her `hnsw:sync_threshold` (varsayılan 1000) vektörde diske yazar; 1000'in altındaki
koleksiyon diskte boş başlıkla kalır ve ikinci okuyucuda "Nothing found on disk" hatası verebilir.
Kaynağı başka yerde olmayan koleksiyon (`kullanici_hafizasi`) için yerinde yeniden kurulum yapılır:
yedek (tüm Chroma dizini) → dışa aktar → sil → eşikli oluştur → AYNI vektörlerle geri yükle (yeniden gömme YOK) → doğrula.
Kaynağı olan koleksiyonlar için `python -m src.ingest_rag ... --rebuild` kullanılır.

Varsayılan KURU ÇALIŞTIRMADIR. `--apply` yazar. Tekrar çalıştırılabilir: eşik zaten ayarlıysa hiçbir şey yapmaz (yedek de yok).
Uygulama sunucusu bu sırada kapalı olmalıdır (aynı dizine yazan tek süreç).

Kullanım:
    python scripts/chroma_hnsw_kalici_yap.py --koleksiyon kullanici_hafizasi            # kuru
    python scripts/chroma_hnsw_kalici_yap.py --koleksiyon kullanici_hafizasi --apply [--persist-dir X]
"""

from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import chromadb

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.memory import HNSW_KALICI_METADATA  # noqa: E402

SAYFA = 500
YUKLEME_PARTISI = 64


def _gerekli_mi(kol) -> bool:
    return (kol.metadata or {}).get("hnsw:sync_threshold") != HNSW_KALICI_METADATA["hnsw:sync_threshold"]


def _yeni_metadata(kol) -> dict:
    metadata = {**(kol.metadata or {}), **HNSW_KALICI_METADATA}
    try:  # varsayılan olmayan mesafe ölçüsü korunur
        uzay = kol.configuration["hnsw"]["space"]
        if uzay and uzay != "l2":
            metadata["hnsw:space"] = uzay
    except (AttributeError, KeyError, TypeError):
        pass
    return metadata


def calistir(persist_dir: str, koleksiyon: str, apply: bool = False, yedek_dizini: str | None = None) -> dict:
    istemci = chromadb.PersistentClient(path=persist_dir)
    try:
        kol = istemci.get_collection(koleksiyon)
    except Exception as exc:  # chromadb sürümüne göre NotFoundError/ValueError
        raise ValueError(f"Koleksiyon bulunamadı: {koleksiyon}") from exc
    adet = kol.count()
    gerekli = _gerekli_mi(kol)
    rapor = {"koleksiyon": koleksiyon, "adet": adet, "gerekli": gerekli, "apply": apply, "yedek": None, "yeniden_kuruldu": False}
    if not (apply and gerekli):
        return rapor

    yedek_kok = Path(yedek_dizini or ".tmp/backups")
    yedek_kok.mkdir(parents=True, exist_ok=True)
    yedek = yedek_kok / f"chroma_{koleksiyon}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
    shutil.copytree(persist_dir, yedek)
    rapor["yedek"] = str(yedek)

    ids: list[str] = []
    belgeler: list = []
    metalar: list = []
    vektorler: list = []
    for ofset in range(0, adet, SAYFA):
        sayfa = kol.get(limit=SAYFA, offset=ofset, include=["documents", "metadatas", "embeddings"])
        ids += list(sayfa["ids"])
        belgeler += list(sayfa["documents"])
        metalar += list(sayfa["metadatas"])
        vektorler += [list(map(float, v)) for v in sayfa["embeddings"]]
    if len(ids) != adet or len(set(ids)) != adet:
        raise RuntimeError(f"Dışa aktarma tutarsız ({len(ids)}/{adet}); yedek: {yedek}")

    yeni_metadata = _yeni_metadata(kol)
    istemci.delete_collection(koleksiyon)
    yeni = istemci.create_collection(koleksiyon, metadata=yeni_metadata)
    for i in range(0, adet, YUKLEME_PARTISI):
        sl = slice(i, i + YUKLEME_PARTISI)
        yeni.add(ids=ids[sl], embeddings=vektorler[sl], documents=belgeler[sl], metadatas=[m or None for m in metalar[sl]])
    if yeni.count() != adet or set(yeni.get(include=[])["ids"]) != set(ids):
        raise RuntimeError(f"Geri yükleme doğrulanamadı; geri dönüş için yedek: {yedek}")
    rapor["yeniden_kuruldu"] = True
    return rapor


def main() -> None:
    from src.config import settings

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--koleksiyon", required=True)
    parser.add_argument("--persist-dir", default=settings.CHROMA_PERSIST_DIR)
    parser.add_argument("--apply", action="store_true", help="yeniden kurar (önce yedek); varsayılan kuru çalıştırma")
    args = parser.parse_args()
    rapor = calistir(args.persist_dir, args.koleksiyon, apply=args.apply)
    print(f"=== CHROMA HNSW KALICI [{'APPLY' if args.apply else 'KURU (DEĞİŞMEDİ)'}] ===")
    print(f"koleksiyon={rapor['koleksiyon']} adet={rapor['adet']} gerekli={rapor['gerekli']} "
          f"yeniden_kuruldu={rapor['yeniden_kuruldu']} yedek={rapor['yedek']}")


if __name__ == "__main__":
    main()
