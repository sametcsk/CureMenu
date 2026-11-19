"""Görev 80: toplu ve kayıtlı HESAP SİLME (yönetici yolu). Varsayılan KURU çalıştırmadır; yazmak için `--apply`.

Hesaplar kullanıcı adıyla değil, HMAC ÖZETİNİN önekiyle (>= 6 hex) seçilir; `--listele` özet + kullanıcı adını yalnız EKRANA
basar (dosyaya yazmaz). Silme, hesap silme API'sinin (`DELETE /api/account`) AYNI sırasını izler: önce Chroma
`kullanici_hafizasi` (hata verirse o hesap hiç silinmez), sonra tek SQLite işleminde ilişkisel kayıtlar
(`delete_account_relational_db`: profil, sohbet, medya, rıza vb.), sonra sıfır-PHI silme defteri satırı.
Çıktıda yalnız özet, tablo adı ve sayı vardır; kişi/sağlık verisi basılmaz.

  python -m scripts.hesap_toplu_sil --db-path healmenu.db --chroma-dir chroma_db --listele
  python -m scripts.hesap_toplu_sil --db-path healmenu.db --chroma-dir chroma_db --ozet 9098ab83,54ce3470
  python -m scripts.hesap_toplu_sil ... --ozet 9098ab83,54ce3470 --apply --neden pilot_oncesi_temizlik --onay "SIL 2 HESAP"

Sınırlar (dürüstçe): SQLite DELETE sayfaları sıfırlamaz; `--apply` `secure_delete`, `wal_checkpoint(TRUNCATE)` ve `VACUUM` çalıştırır.
Chroma'da silinen kayıtların izi HNSW dosyalarında/`chroma.sqlite3` boş sayfalarında kalabilir (sunucu durmuşken ayrıca
VACUUM önerilir). Başka bir yedekteki kopyalar bu betikle silinmez.
"""
from __future__ import annotations

import argparse
import os
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.analytics import pseudonymous_account_id  # noqa: E402
from src.db.silme_defteri import NEDENLER, silme_defteri_yaz  # noqa: E402
from src.llm_telemetry import anonymize_account  # noqa: E402
from src.memory import delete_account_memory  # noqa: E402

MIN_ONEK = 6
_ANAHTAR_SUTUNLARI = ("account_id", "user_id", "anon_hesap", "anon_user_id", "anonymous_user_id")


class OnayGerekli(Exception):
    """`--apply` doğru onay cümlesi olmadan çağrıldı."""


class OzetHatasi(ValueError):
    """Özet öneki bilinmeyen, belirsiz ya da çok kısa."""


def _hesaplar(conn: sqlite3.Connection) -> list[dict]:
    satirlar = conn.execute(
        "SELECT account_id, telefon, email, kullanici_adi, kayit_tarihi, son_guncelleme FROM profiles ORDER BY kayit_tarihi, account_id"
    ).fetchall()
    return [
        {"account_id": a, "giris": t or e or a, "kullanici_adi": ad, "kayit": kt, "son": sg, "ozet": anonymize_account(a)}
        for a, t, e, ad, kt, sg in satirlar
    ]


def _tablolar(conn: sqlite3.Connection) -> list[str]:
    return [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name != 'alembic_version' ORDER BY name"
    )]


def listele(conn: sqlite3.Connection) -> list[dict]:
    """Aday listesi (ekran içindir; çağıran dosyaya YAZMAZ). `riza`: rıza kaydı var mı."""
    riza = {r[0] for r in conn.execute("SELECT DISTINCT user_id FROM consent_records")}
    etkilesim = dict(conn.execute("SELECT account_id, COUNT(*) FROM interaction_logs GROUP BY 1").fetchall())
    return [
        {
            "ozet": h["ozet"][:8], "kullanici_adi": h["kullanici_adi"], "kayit": (h["kayit"] or "")[:10],
            "son": (h["son"] or "")[:10], "etkilesim": etkilesim.get(h["account_id"], 0),
            "riza": "var" if h["account_id"] in riza else "yok",
        }
        for h in _hesaplar(conn)
    ]


def _coz(conn: sqlite3.Connection, ozetler: list[str]) -> list[dict]:
    hesaplar = _hesaplar(conn)
    secilen: dict[str, dict] = {}
    for onek in ozetler:
        onek = (onek or "").strip().lower()
        if len(onek) < MIN_ONEK or not re.fullmatch(r"[0-9a-f]+", onek):
            raise OzetHatasi(f"özet öneki en az {MIN_ONEK} hex karakter olmalı")
        eslesen = [h for h in hesaplar if h["ozet"].startswith(onek)]
        if len(eslesen) != 1:
            raise OzetHatasi(f"özet {onek!r}: {len(eslesen)} hesapla eşleşti (tam 1 olmalı)")
        secilen[eslesen[0]["account_id"]] = eslesen[0]
    return list(secilen.values())


def _anahtar_degerleri(hesap: dict) -> dict[str, set[str]]:
    aid, giris = hesap["account_id"], hesap["giris"]
    degerler = {
        "account_id": {aid}, "user_id": {aid},
        "anon_hesap": {anonymize_account(aid), anonymize_account(giris)},
        "anon_user_id": {anonymize_account(aid), anonymize_account(giris)},
        "anonymous_user_id": set(),
    }
    for k in (aid, giris):
        try:
            degerler["anonymous_user_id"].add(pseudonymous_account_id(k))
        except ValueError:
            pass  # analitik anahtarı yok: takma kimlikli olay da yazılamamıştır
    return degerler


def _tablo_sayilari(conn: sqlite3.Connection, hesap: dict) -> dict[str, int]:
    """Hesaba bağlı satır sayısı (şemadan türetilir; yalnız tablo adı → sayı)."""
    degerler = _anahtar_degerleri(hesap)
    sayilar: dict[str, int] = {}
    for tablo in _tablolar(conn):
        sutunlar = {r[1] for r in conn.execute(f"PRAGMA table_info({tablo})")}
        toplam = 0
        for sutun in _ANAHTAR_SUTUNLARI:
            if sutun in sutunlar:
                for deger in degerler[sutun]:
                    toplam += conn.execute(f"SELECT COUNT(*) FROM {tablo} WHERE {sutun} = ?", (deger,)).fetchone()[0]
        if toplam:
            sayilar[tablo] = toplam
    return sayilar


def _hafiza_anahtarlari(conn: sqlite3.Connection, hesap: dict) -> list[tuple[str, set[str]]]:
    """(anahtar, isim alanları): API'nin kullandığı giriş kimliği + değişmez account_id; ikisi için de profil/geçmiş isim alanları."""
    from src.database import account_memory_metadata_db, profil_getir_db
    from src.routers.privacy import _current_memory_namespaces, _historical_memory_namespaces

    sonuc = []
    for anahtar in dict.fromkeys((hesap["giris"], hesap["account_id"])):
        profil = profil_getir_db(anahtar, conn=conn)
        isimler = _current_memory_namespaces(anahtar, profil)
        isimler.update(_historical_memory_namespaces(anahtar, account_memory_metadata_db(anahtar, conn=conn)))
        sonuc.append((anahtar, isimler))
    return sonuc


def _hafiza_say(anahtarlar: list[tuple[str, set[str]]]) -> int:
    import chromadb

    from src import memory
    from src.memory import _is_memory_namespace, build_account_memory_key

    istemci = chromadb.PersistentClient(path=memory.CHROMA_DIR)
    if "kullanici_hafizasi" not in {getattr(c, "name", str(c)) for c in istemci.list_collections()}:
        return 0
    kol = istemci.get_collection("kullanici_hafizasi")
    kimlikler: set[str] = set()
    for anahtar, isimler in anahtarlar:
        kimlikler.update(kol.get(where={"account_key": build_account_memory_key(anahtar)}, include=[])["ids"])
        for isim in isimler:
            if _is_memory_namespace(isim):
                kimlikler.update(kol.get(where={"kullanici_id": isim}, include=[])["ids"])
    return len(kimlikler)


def _hafiza_koleksiyonu():
    import chromadb

    from src import memory

    istemci = chromadb.PersistentClient(path=memory.CHROMA_DIR)
    if "kullanici_hafizasi" not in {getattr(c, "name", str(c)) for c in istemci.list_collections()}:
        return None
    return istemci.get_collection("kullanici_hafizasi")


def _sahipsiz_idler(conn: sqlite3.Connection) -> tuple[list[str], list[str]]:
    """(eski_bicim, belirsiz) hafıza kayıt kimlikleri. İçerik okunmaz/gösterilmez.

    eski_bicim: `account_key` yok VE `kullanici_id` opak ad alanı değil (hesap-kapsamlı hafıza öncesi biçim); hiçbir güncel
    silme yolu bunlara ulaşamaz. belirsiz: opak ad alanı ama hiçbir güncel hesaba atfedilemiyor (sahipliği KANITLANAMAZ; silinmez)."""
    from src.memory import _is_memory_namespace, build_account_memory_key

    kol = _hafiza_koleksiyonu()
    if kol is None:
        return [], []
    tum = kol.get(include=["metadatas"])
    atfedilen: set[str] = set()
    for h in _hesaplar(conn):
        for anahtar, isimler in _hafiza_anahtarlari(conn, h):
            atfedilen.update(kol.get(where={"account_key": build_account_memory_key(anahtar)}, include=[])["ids"])
            for isim in isimler:
                if _is_memory_namespace(isim):
                    atfedilen.update(kol.get(where={"kullanici_id": isim}, include=[])["ids"])
    eski, belirsiz = [], []
    for kimlik, meta in zip(tum["ids"], tum["metadatas"]):
        meta = meta or {}
        if kimlik in atfedilen or meta.get("account_key"):
            continue
        (belirsiz if _is_memory_namespace(str(meta.get("kullanici_id") or "")) else eski).append(kimlik)
    return eski, belirsiz


def sahipsiz_rapor(conn: sqlite3.Connection) -> dict[str, int]:
    eski, belirsiz = _sahipsiz_idler(conn)
    return {"eski_bicim": len(eski), "belirsiz": len(belirsiz)}


def kuru_calisma(conn: sqlite3.Connection, ozetler: list[str]) -> dict[str, dict]:
    """Hiçbir şey yazmaz/silmez: hesap başına silinecek tablo sayıları ve hafıza kaydı sayısı."""
    return {
        h["ozet"][:8]: {"tablolar": _tablo_sayilari(conn, h), "hafiza_kaydi": _hafiza_say(_hafiza_anahtarlari(conn, h))}
        for h in _coz(conn, ozetler)
    }


def _fiziksel_temizlik(conn: sqlite3.Connection) -> None:
    conn.commit()
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    conn.execute("VACUUM")


def uygula(
    conn: sqlite3.Connection, ozetler: list[str], neden: str, *, onay: str | None, vacuum: bool = False,
    sahipsiz: bool = False, belirsiz_dahil: bool = False,
) -> dict[str, dict]:
    """Seçilen hesapları siler. `onay` tam olarak `SIL <n> HESAP` olmalı; aksi halde HİÇBİR şey silinmez.

    `sahipsiz=True`: ek olarak ESKİ BİÇİMLİ hafıza kayıtları silinir (belirsiz olanlar ASLA silinmez)."""
    from src.database import delete_account_relational_db

    if neden not in NEDENLER:
        raise ValueError(f"neden sabit listede olmalı: {', '.join(NEDENLER)}")
    hesaplar = _coz(conn, ozetler)
    if onay != f"SIL {len(hesaplar)} HESAP":
        raise OnayGerekli(f'onay cümlesi tam olarak "SIL {len(hesaplar)} HESAP" olmalı')
    conn.commit()
    conn.execute("PRAGMA secure_delete = ON")
    sonuclar: dict[str, dict] = {}
    for h in hesaplar:
        ozet8 = h["ozet"][:8]
        try:
            hafiza = 0
            for anahtar, isimler in _hafiza_anahtarlari(conn, h):
                hafiza += delete_account_memory(anahtar, isimler)
        except Exception as hata:  # noqa: BLE001 — API ile aynı: hafıza silinemezse hesap SİLİNMEZ
            sonuclar[ozet8] = {"silindi": False, "hata": f"hafiza:{type(hata).__name__}"}
            continue
        try:
            silinen = delete_account_relational_db(
                h["giris"], conn=conn,
                analytics_anon_id=next(iter(_anahtar_degerleri(h)["anonymous_user_id"]), None),
                llm_anon_id=anonymize_account(h["giris"]),
            )
            if anonymize_account(h["account_id"]) != anonymize_account(h["giris"]):
                ek = conn.execute("DELETE FROM llm_usage WHERE anon_user_id = ?", (anonymize_account(h["account_id"]),)).rowcount
                silinen["llm_usage"] = int(silinen.get("llm_usage", 0)) + int(ek or 0)
                conn.commit()
            silinen["kullanici_hafizasi"] = int(hafiza)
            silme_defteri_yaz(conn, h["account_id"], neden, "betik", silinen)
        except Exception as hata:  # noqa: BLE001
            sonuclar[ozet8] = {"silindi": False, "hata": f"iliskisel:{type(hata).__name__}", "hafiza_silindi": True}
            continue
        sonuclar[ozet8] = {"silindi": True, "tablolar": {k: v for k, v in silinen.items() if v}}
    if sahipsiz:
        try:
            eski, belirsiz = _sahipsiz_idler(conn)
            if belirsiz_dahil:  # Görev 82: kurucu kararı — belirsiz kayıtlar yalnız bu AÇIK bayrakla silinir
                eski = eski + belirsiz
            if eski:
                _hafiza_koleksiyonu().delete(ids=eski)
                silme_defteri_yaz(conn, "", neden, "betik", {"kullanici_hafizasi": len(eski)}, ozet="sahipsiz_hafiza")
            sonuclar["sahipsiz_hafiza"] = {"silindi": len(eski)}
        except Exception as hata:  # noqa: BLE001
            sonuclar["sahipsiz_hafiza"] = {"silindi": 0, "hata": f"hafiza:{type(hata).__name__}"}
    if vacuum:
        _fiziksel_temizlik(conn)
    return sonuclar


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ayri = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ayri.add_argument("--db-path", type=Path, required=True)
    ayri.add_argument("--chroma-dir", type=Path, required=True)
    ayri.add_argument("--listele", action="store_true", help="özet + kullanıcı adını YALNIZ ekrana basar")
    ayri.add_argument("--ozet", default="", help="virgüllü özet önekleri (en az 6 hex)")
    ayri.add_argument("--sahipsiz-hafiza", action="store_true", help="eski biçimli (sahipsiz) hafıza kayıtlarını da sil; belirsizlere dokunmaz")
    ayri.add_argument("--belirsiz-dahil", action="store_true", help="--sahipsiz-hafiza ile birlikte: sahibi kanıtlanamayan (belirsiz) kayıtları da sil")
    ayri.add_argument("--apply", action="store_true")
    ayri.add_argument("--neden", choices=NEDENLER)
    ayri.add_argument("--onay", default=None)
    args = ayri.parse_args()

    os.environ["CHROMA_PERSIST_DIR"] = str(args.chroma_dir)
    from src import memory
    from src.config import settings

    settings.CUREMENU_DB_PATH = str(args.db_path)
    memory.CHROMA_DIR = str(args.chroma_dir)
    from src.db.baglanti import _connect

    conn = _connect()
    try:
        if args.listele:
            for i, s in enumerate(listele(conn), 1):
                print(f"{i:2d} | ozet={s['ozet']} | kullanici_adi={s['kullanici_adi']} | kayit={s['kayit']} | son={s['son']} | etkilesim={s['etkilesim']} | riza={s['riza']}")
            return 0
        ozetler = [o for o in args.ozet.split(",") if o.strip()]
        if not ozetler and not args.sahipsiz_hafiza:  # Görev 82: yalnız sahipsiz hafıza temizliği hesap özeti istemez
            ayri.error("--ozet gerekli (ya da --listele)")
        if not args.apply:
            rapor = kuru_calisma(conn, ozetler)
            for ozet, r in rapor.items():
                print(f"KURU {ozet}: hafiza_kaydi={r['hafiza_kaydi']} tablolar={r['tablolar']}")
            sr = sahipsiz_rapor(conn)
            print(f"KURU sahipsiz hafiza: eski_bicim={sr['eski_bicim']} (--sahipsiz-hafiza ile silinir), belirsiz={sr['belirsiz']} (yalnız --belirsiz-dahil ile silinir)")
            print(f"KURU ÇALIŞMA: {len(rapor)} hesap, hiçbir şey silinmedi. Silmek için: --apply --neden <{'|'.join(NEDENLER)}> --onay \"SIL {len(rapor)} HESAP\" [--sahipsiz-hafiza]")
            return 0
        if not args.neden:
            ayri.error("--apply için --neden gerekli")
        from src.database import _ensure_db

        _ensure_db()
        sonuc = uygula(conn, ozetler, args.neden, onay=args.onay, vacuum=True, sahipsiz=args.sahipsiz_hafiza, belirsiz_dahil=args.belirsiz_dahil)
        for ozet, r in sonuc.items():
            print(f"UYGULANDI {ozet}: {r}")
        return 0 if all(r.get("silindi") is not False and "hata" not in r for r in sonuc.values()) else 1
    except (OnayGerekli, OzetHatasi) as hata:
        print(f"HATA: {hata}", file=sys.stderr)
        return 2
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
