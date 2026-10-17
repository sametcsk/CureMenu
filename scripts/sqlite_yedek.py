"""SQLite günlük kopya (Görev 28-3): elle çalıştırma. Uygulama içi günlük döngüyle AYNI işlev (`src.retention.sqlite_yedek_al`).

Kullanım:
    python -m scripts.sqlite_yedek                       # CUREMENU_DB_PATH -> <db dizini>/backups, son 7 gün
    python -m scripts.sqlite_yedek --hedef /var/data/backups --saklama-gun 7
Doğrulama: python -m scripts.verify_sqlite_backup (içerik yazdırmaz).
"""
from __future__ import annotations

import argparse
import json
import sys

from src.retention import YEDEK_SAKLAMA_GUN, sqlite_yedek_al


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--db")
    p.add_argument("--hedef")
    p.add_argument("--saklama-gun", type=int, default=YEDEK_SAKLAMA_GUN)
    a = p.parse_args(argv)
    print(json.dumps(sqlite_yedek_al(a.db, a.hedef, saklama_gun=a.saklama_gun), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
