"""Saklama politikası CLI'ı. Varsayılan kuru çalıştırma (yalnız sayar); --apply siler.

Aynı mantık uygulama içinde günlük çalışır (`src/retention.py`, CUREMENU_RETENTION_SCHEDULER=true).
"""

import argparse
import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.retention import uygula


def main() -> int:
    parser = argparse.ArgumentParser(description="CureMenu user-data retention maintenance")
    parser.add_argument("--apply", action="store_true", help="Delete expired records")
    parser.add_argument("--dry-run", action="store_true", help="Yalnız say (varsayılan)")
    args = parser.parse_args()
    if args.apply and args.dry_run:
        parser.error("--apply ve --dry-run birlikte verilemez")
    print(json.dumps(uygula(apply=args.apply), ensure_ascii=True, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
