"""Diyetisyen diploma doğrulaması — `verified` yazabilen TEK yol.

Ürünün hiçbir HTTP uç noktası bir diyetisyeni doğrulayamaz. Yükleme yolu yalnızca
belgeyi kayda geçirir ve hesabı `pending_review`'a koyar; yetkiyi bu betiği
terminalde çalıştıran bir insan verir. "Manuel inceleme" sözünün koddaki
karşılığı budur -- bir yorum satırı değil, yetki verebilen yolun tek olması.

Kullanım:
    python scripts/dietitian_verify.py --list-pending
    python scripts/dietitian_verify.py --show <dietitian_id> --out diploma.jpg
    python scripts/dietitian_verify.py --approve <dietitian_id>
    python scripts/dietitian_verify.py --reject <dietitian_id> --reason "..."
"""

import argparse
import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.db.dietitians import (  # noqa: E402
    DURUM_ONAYLI,
    DURUM_REDDEDILDI,
    diyetisyen_dogrulama_guncelle,
    diyetisyen_getir,
    diyetisyen_inceleme_bekleyenler,
)
from src.db.media import media_getir  # noqa: E402

DIPLOMA_MEDIA_TYPE = "diploma"
ONAY_KELIMESI = "ONAYLIYORUM"


def _diploma_hedefi(dietitian_id: str) -> str:
    """Yükleme yoluyla **aynı** anahtar. İki yerde ayrı yazılırsa belge kaybolur."""
    return f"dietitian:{dietitian_id}"


def _elle_onay_al(eylem: str, dietitian_id: str) -> bool:
    """Gerçek bir terminal ve elle yazılmış bir kelime ister.

    Boru hattından (`echo ... |`) çalıştırılamaması bilinçlidir: bu betiğin tek
    varlık sebebi kararın otomatikleştirilememesidir. Bir CI adımı, bir cron ya
    da bir ajan buradan geçemez.
    """
    if not sys.stdin.isatty():
        print(
            "Reddedildi: elle yazilan onay alinamadi (stdin gercek bir terminal degil).",
            file=sys.stderr,
        )
        return False
    print(f"\n{eylem}: {dietitian_id}")
    cevap = input(f'Onaylamak icin "{ONAY_KELIMESI}" yazin: ').strip()
    if cevap != ONAY_KELIMESI:
        print("Iptal edildi.", file=sys.stderr)
        return False
    return True


def _listele() -> int:
    bekleyenler = diyetisyen_inceleme_bekleyenler()
    print(json.dumps(bekleyenler, ensure_ascii=True, indent=2))
    return 0


def _goster(dietitian_id: str, out: str | None) -> int:
    """Belgeyi diske yazar. İnceleyenin belgeyi görmesinin tek yolu.

    Çıktı yolu zorunlu ve açıkça verilir: diploma baytları asla kendiliğinden bir
    dosyaya düşmez. İnceleme bitince dosyanın silinmesi inceleyenin sorumluluğudur.
    """
    kayit = diyetisyen_getir(dietitian_id)
    if not kayit:
        print(f"Aktif diyetisyen bulunamadi: {dietitian_id}", file=sys.stderr)
        return 1
    if not out:
        print("--show icin --out <dosya> zorunludur.", file=sys.stderr)
        return 2
    if not kayit["account_id"]:
        print("Diyetisyenin bagli hesabi yok; diploma okunamaz.", file=sys.stderr)
        return 1

    # Kimlik `account_id` ile veriliyor, telefonla değil: e-posta ile kayıtlı bir
    # diyetisyende `telefon` NULL'dur ve NULL ile yapılan arama sessizce boş döner
    # -- yüklenmiş bir diploma "yok" gibi görünürdü.
    medya = media_getir(kayit["account_id"], _diploma_hedefi(dietitian_id), DIPLOMA_MEDIA_TYPE)
    if not medya:
        print(f"Yuklenmis diploma yok: {dietitian_id}", file=sys.stderr)
        return 1

    hedef = Path(out)
    hedef.write_bytes(medya["data"])
    print(
        json.dumps(
            {
                "dietitian_id": dietitian_id,
                "ad_soyad": kayit["ad_soyad"],
                "dogrulama_durumu": kayit["dogrulama_durumu"],
                "content_type": medya["content_type"],
                "byte_size": medya["byte_size"],
                "written_to": str(hedef),
            },
            ensure_ascii=True,
            indent=2,
        )
    )
    return 0


def _durum_yaz(dietitian_id: str, yeni_durum: str, eylem: str, sebep: str | None = None) -> int:
    kayit = diyetisyen_getir(dietitian_id)
    if not kayit:
        print(f"Aktif diyetisyen bulunamadi: {dietitian_id}", file=sys.stderr)
        return 1
    if not _elle_onay_al(f"{eylem} ({kayit['ad_soyad']})", dietitian_id):
        return 3

    try:
        diyetisyen_dogrulama_guncelle(dietitian_id, yeni_durum)
    except ValueError as hata:
        # Geçiş tablosu dışındaki bir istek sessizce yutulmaz: inceleyen kişi
        # yetkinin verilmediğini ekranda görmelidir.
        print(f"Reddedildi: {hata}", file=sys.stderr)
        return 1

    # Ret gerekçesi için bir kolon yok ve bu turda şema değişmiyor (migration
    # paritesi). Gerekçe yalnızca burada, operatörün kaydında görünür -- borç
    # olarak yazılı.
    print(
        json.dumps(
            {
                "dietitian_id": dietitian_id,
                "dogrulama_durumu": yeni_durum,
                "reason": sebep,
            },
            ensure_ascii=True,
        )
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="CureMenu diyetisyen diploma dogrulamasi (insan onayi)"
    )
    eylem = parser.add_mutually_exclusive_group(required=True)
    eylem.add_argument("--list-pending", action="store_true", help="Inceleme bekleyenler")
    eylem.add_argument("--show", metavar="ID", help="Diplomayi diske yaz (--out ile)")
    eylem.add_argument("--approve", metavar="ID", help="Diyetisyeni dogrula")
    eylem.add_argument("--reject", metavar="ID", help="Basvuruyu reddet (--reason ile)")
    parser.add_argument("--out", help="--show icin cikti dosyasi")
    parser.add_argument("--reason", help="--reject icin gerekce")
    args = parser.parse_args()

    if args.list_pending:
        return _listele()
    if args.show:
        return _goster(args.show, args.out)
    if args.approve:
        return _durum_yaz(args.approve, DURUM_ONAYLI, "DOGRULAMA")
    if args.reject:
        if not args.reason:
            print("--reject icin --reason zorunludur.", file=sys.stderr)
            return 2
        return _durum_yaz(args.reject, DURUM_REDDEDILDI, "RET", args.reason)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
