"""Verified recipes tablosundaki tariflerin makro değerlerini deterministik USDA motoru ile günceller.

Bu script:
1. `verified_recipes` tablosundaki tüm tarifleri okur.
2. `src.quality.nutrition.calculate_recipe_nutrition` motoru ile makroları yeniden hesaplar.
3. Eski (LLM tahmini) değerler ile yeni (USDA hesaplı) değerleri karşılaştırır ve diff raporu üretir.
4. `--apply` argümanı verildiğinde:
   - Veritabanında herhangi bir UPDATE yapmadan önce `.tmp/backups/` altına otomatik yedek alır.
   - Değerleri (`kalori`, `protein_g`, `karbonhidrat_g`, `yag_g`, `lif_g`, `sodyum_mg`, `besin_kaynagi`, `besin_detay_json`) atomik olarak günceller.

Kullanım:
    python scripts/backfill_recipe_macros.py                # Varsayılan: Dry-run modu (DB'ye yazmaz)
    python scripts/backfill_recipe_macros.py --apply        # Değişiklikleri veritabanına işler
    python scripts/backfill_recipe_macros.py --min-diff 15  # %15+ sapma gösterenleri vurgular
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Proje kökünü sys.path'e ekle
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.database import _ensure_db  # noqa: E402
from src.quality.nutrition import calculate_recipe_nutrition  # noqa: E402


def get_default_db_path() -> str:
    """Proje ayarlarından veya varsayılan konumlardan aktif SQLite DB yolunu döner."""
    try:
        from src.config import settings
        if os.path.exists(settings.CUREMENU_DB_PATH):
            return settings.CUREMENU_DB_PATH
    except Exception:
        pass

    for candidate in ("healmenu.db", "data/healmenu.db", ".tmp/healmenu.db"):
        if os.path.exists(candidate):
            return candidate
    return "healmenu.db"


def create_db_backup(db_path: str, backup_dir: str | None = None) -> str:
    """Veritabanını güvenli bir şekilde .tmp/backups/ altına yedekler.

    Görev 82 (fail-closed): test ortamında (`PYTEST_CURRENT_TEST`) dizin açıkça geçici bir yer olmadan çağrılırsa HATA verir.
    Aksi halde bir test, repodaki `.tmp/backups`'a (gerçek verinin kopyalarını biriktiren yer) tam DB kopyası bırakır."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        varsayilan = Path(".tmp") / "backups"
        if not backup_dir or Path(backup_dir).resolve() == varsayilan.resolve():
            raise RuntimeError("Test ortamında varsayılan yedek dizini (.tmp/backups) kullanılamaz; geçici bir backup_dir verin.")
    if not backup_dir:
        backup_dir = os.path.join(".tmp", "backups")
    os.makedirs(backup_dir, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_filename = f"backup_verified_recipes_{timestamp}.db"
    backup_path = os.path.join(backup_dir, backup_filename)

    # sqlite3 backup API: WAL içeriğini de tutarlı bir anlık görüntü olarak alır (dosya kopyası -wal/-shm'i kaçırır).
    src_conn = sqlite3.connect(db_path)
    dst_conn = sqlite3.connect(backup_path)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()
    file_size_kb = os.path.getsize(backup_path) / 1024.0

    print(f"\n[BACKUP] Güvenlik yedeği alındı: {backup_path} ({file_size_kb:.1f} KB)")
    return backup_path


KALORI_ALT_SINIR = 30.0
KALORI_UST_SINIR = 900.0


def _inceleme_nedeni(kalori: float | None, porsiyon: Any) -> str | None:
    """--only-complete güvenliği: makul görünmeyen tam tarif elle incelenir, güncellenmez."""
    if "adet" in str(porsiyon or "").lower():
        return "porsiyon metni 'adet' içeriyor (sayım birimi, porsiyon olmayabilir)"
    if kalori is None:
        return "kalori hesaplanamadı"
    if kalori > KALORI_UST_SINIR:
        return f"porsiyon başı kalori {kalori:.1f} > {KALORI_UST_SINIR:.0f}"
    if kalori < KALORI_ALT_SINIR:
        return f"porsiyon başı kalori {kalori:.1f} < {KALORI_ALT_SINIR:.0f}"
    return None


def run_backfill(
    db_path: str | None = None,
    dry_run: bool = True,
    min_diff: float = 20.0,
    only_complete: bool = False,
    include_approx: bool = False,
    exclude_ids: frozenset[str] = frozenset(),
    backup_dir: str | None = None,
    verbose: bool = True,
) -> dict[str, Any]:
    """Verified recipes tablosu için backfill işlemini yürütür."""
    if not db_path:
        db_path = get_default_db_path()

    # Şemanın ve kolonların (Alembic 0008, 0009) tam olduğundan emin ol
    _ensure_db()

    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Veritabanı dosyası bulunamadı: {db_path}")

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    cursor = conn.cursor()
    rows = cursor.execute(
        "SELECT recipe_id, ad, kategori, malzemeler_json, porsiyon, "
        "kalori, protein_g, karbonhidrat_g, yag_g, lif_g, sodyum_mg, "
        "besin_kaynagi, besin_detay_json "
        "FROM verified_recipes ORDER BY recipe_id ASC"
    ).fetchall()

    total_recipes = len(rows)
    full_count = 0
    partial_count = 0
    high_diff_count = 0
    updates_to_run: list[tuple[Any, ...]] = []
    diff_records: list[dict[str, Any]] = []

    for row in rows:
        recipe_id = row["recipe_id"]
        ad = row["ad"]
        porsiyon = row["porsiyon"]
        malzemeler_json = row["malzemeler_json"]
        old_kalori = row["kalori"]

        try:
            malzemeler = json.loads(malzemeler_json) if malzemeler_json else []
        except Exception:
            malzemeler = []

        # Deterministik USDA hesaplama
        result = calculate_recipe_nutrition(
            malzemeler=malzemeler,
            porsiyon_sayisi=porsiyon,
            conn=conn,
        )

        if result.tam_hesaplandi:
            full_count += 1
        else:
            partial_count += 1

        new_kalori = result.kalori
        diff_pct: float | None = None
        if old_kalori is not None and new_kalori is not None and old_kalori > 0:
            diff_pct = abs(new_kalori - old_kalori) / old_kalori * 100.0
            if diff_pct >= min_diff:
                high_diff_count += 1

        detay_json_str = json.dumps(result.besin_detay_json, ensure_ascii=False)

        inceleme_nedeni: str | None = None
        guncelle = True
        if only_complete:
            if not result.tam_hesaplandi and not (include_approx and result.yaklasik):
                guncelle = False  # kısmi (yaklaşık değilse ya da bayrak yoksa) tarife hiçbir sütunda dokunulmaz
            elif recipe_id in exclude_ids:
                inceleme_nedeni = "elle hariç"
                guncelle = False
            else:
                inceleme_nedeni = _inceleme_nedeni(result.kalori, porsiyon)
                guncelle = inceleme_nedeni is None

        if guncelle:
            updates_to_run.append(
                (
                    result.kalori,
                    result.protein_g,
                    result.karbonhidrat_g,
                    result.yag_g,
                    result.lif_g,
                    result.sodyum_mg,
                    result.besin_kaynagi,
                    detay_json_str,
                    recipe_id,
                )
            )

        diff_records.append(
            {
                "recipe_id": recipe_id,
                "ad": ad,
                "porsiyon": porsiyon,
                "old_kalori": old_kalori,
                "new_kalori": new_kalori,
                "diff_pct": diff_pct,
                "tam_hesaplandi": result.tam_hesaplandi,
                "yaklasik": result.yaklasik,
                "kapsama_orani": result.kapsama_orani,
                "besin_kaynagi": result.besin_kaynagi,
                "eksik_malzemeler": result.eksik_malzemeler,
                "toplam_gramaj": result.toplam_gramaj,
                "guncellenecek": guncelle,
                "inceleme_nedeni": inceleme_nedeni,
            }
        )

    backup_path: str | None = None

    if not dry_run:
        # 1. Otomatik güvenlik yedeği al
        conn.close()  # Kopyalamadan önce kilit riskini sıfırla
        backup_path = create_db_backup(db_path, backup_dir=backup_dir)

        # 2. Güncellemeleri atomik olarak uygula
        conn = sqlite3.connect(db_path)
        with conn:
            conn.executemany(
                "UPDATE verified_recipes SET "
                "kalori = ?, "
                "protein_g = ?, "
                "karbonhidrat_g = ?, "
                "yag_g = ?, "
                "lif_g = ?, "
                "sodyum_mg = ?, "
                "besin_kaynagi = ?, "
                "besin_detay_json = ? "
                "WHERE recipe_id = ?",
                updates_to_run,
            )
        conn.close()
    else:
        conn.close()

    updated_count = len(updates_to_run) if not dry_run else 0

    if verbose:
        _print_backfill_report(
            total_recipes=total_recipes,
            full_count=full_count,
            partial_count=partial_count,
            high_diff_count=high_diff_count,
            min_diff=min_diff,
            dry_run=dry_run,
            backup_path=backup_path,
            diff_records=diff_records,
        )

    return {
        "total": total_recipes,
        "full": full_count,
        "partial": partial_count,
        "high_diff": high_diff_count,
        "updated": updated_count,
        "dry_run": dry_run,
        "backup_path": backup_path,
        "diff_records": diff_records,
    }


def _print_backfill_report(
    total_recipes: int,
    full_count: int,
    partial_count: int,
    high_diff_count: int,
    min_diff: float,
    dry_run: bool,
    backup_path: str | None,
    diff_records: list[dict[str, Any]],
) -> None:
    """Terminal için detaylı diff ve istatistik raporu yazdırır."""
    mode_str = "[DRY-RUN MODU - DB GÜNCELLENMEDİ]" if dry_run else "[APPLY MODU - DB GÜNCELLENDİ]"
    print("=" * 80)
    print(f"RECIPE MACROS USDA BACKFILL RAPORU {mode_str}")
    print("=" * 80)
    print(f"Toplam Tarif Sayısı    : {total_recipes}")
    print(f"Tam Hesaplanan (USDA)  : {full_count} (%{full_count / (total_recipes or 1) * 100:.1f})")
    print(f"Kısmi Kalan (Partial)  : {partial_count} (%{partial_count / (total_recipes or 1) * 100:.1f})")
    print(f">=%{min_diff:g} Sapma Gösteren : {high_diff_count}")
    if backup_path:
        print(f"Güvenlik Yedeği        : {backup_path}")
    print("-" * 80)

    # Sapma gösteren en belirgin ilk 15 tarifi listele
    high_diffs = [r for r in diff_records if r["diff_pct"] is not None and r["diff_pct"] >= min_diff]
    high_diffs.sort(key=lambda x: x["diff_pct"] or 0, reverse=True)

    if high_diffs:
        print(f"\n[EN BÜYÜK KALORİ FARKI GÖSTEREN TARİFLER (>= %{min_diff:g})]:")
        print(f"{'Tarif ID':<18} {'Tarif Adı':<28} {'Eski (kcal)':<12} {'Yeni (kcal)':<12} {'Fark %':<8}")
        print("-" * 80)
        for d in high_diffs[:15]:
            old_k = f"{d['old_kalori']:.1f}" if d["old_kalori"] is not None else "Yok"
            new_k = f"{d['new_kalori']:.1f}" if d["new_kalori"] is not None else "None"
            diff_s = f"%{d['diff_pct']:.1f}" if d["diff_pct"] is not None else "-"
            print(f"{d['recipe_id']:<18} {d['ad'][:26]:<28} {old_k:<12} {new_k:<12} {diff_s:<8}")

    # Kısmi kalan tarifleri listele
    partials = [r for r in diff_records if not r["tam_hesaplandi"]]
    if partials:
        print(f"\n[KISMI KALAN / EKSİK MALZEMELİ TARİFLER ({len(partials)} adet)]:")
        for p in partials[:10]:
            eksikler = ", ".join(p["eksik_malzemeler"])
            print(f" - {p['recipe_id']} ({p['ad']}): {eksikler}")
        if len(partials) > 10:
            print(f" ... ve {len(partials) - 10} tarif daha.")

    print("=" * 80)


def main() -> None:
    parser = argparse.ArgumentParser(description="Verified recipes makro backfill CLI")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Değişiklikleri veritabanına uygular (varsayılan: dry-run)",
    )
    parser.add_argument(
        "--only-complete",
        action="store_true",
        help="--apply yalnız tüm malzemeleri hesaplanan ve makul görünen tarifleri günceller",
    )
    parser.add_argument(
        "--include-approx",
        action="store_true",
        help="--only-complete ile: hesaplanan malzemeler kütlenin >=%%85'i olan 'yaklaşık' (usda_partial_v1) tarifleri de günceller",
    )
    parser.add_argument(
        "--exclude-ids",
        type=str,
        default="",
        help="--only-complete ile: virgülle ayrılmış recipe_id listesi; bunlar güncellenmez, 'inceleme'ye düşer",
    )
    parser.add_argument(
        "--min-diff",
        type=float,
        default=20.0,
        help="Raporlanacak minimum sapma yüzdesi (varsayılan: 20.0)",
    )
    parser.add_argument(
        "--db-path",
        type=str,
        default=None,
        help="Özel SQLite veritabanı dosya yolu",
    )
    parser.add_argument(
        "--backup-dir",
        type=str,
        default=None,
        help="Özel yedekleme dizini (varsayılan: .tmp/backups/)",
    )

    args = parser.parse_args()
    dry_run = not args.apply

    run_backfill(
        db_path=args.db_path,
        dry_run=dry_run,
        min_diff=args.min_diff,
        only_complete=args.only_complete,
        include_approx=args.include_approx,
        exclude_ids=frozenset(i.strip() for i in args.exclude_ids.split(",") if i.strip()),
        backup_dir=args.backup_dir,
        verbose=True,
    )


if __name__ == "__main__":
    main()
