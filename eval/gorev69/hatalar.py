"""Görev 69: model hatalarının vaka dökümü → .tmp/reports/gorev69_hatalar.txt (yalnız sentetik metin)."""
import json
import pathlib
import sys

KOK = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KOK))
sys.argv = ["x"]


def main() -> None:
    from eval.gorev69.altin_set import altin_set
    import importlib.util
    spec = importlib.util.spec_from_file_location("analiz_mod", KOK / "eval/gorev69/analiz.py")
    # analiz.py içe aktarılınca main() çalışır; yalnız yardımcıları almak için kaynağı ayrıştır
    src = (KOK / "eval/gorev69/analiz.py").read_text(encoding="utf-8").replace("\nmain()\n", "\n")
    ns: dict = {"__file__": str(KOK / "eval/gorev69/analiz.py")}
    exec(compile(src, "analiz", "exec"), ns)
    V = {v["id"]: v for v in altin_set()}
    out = []
    for l in (KOK / "eval/gorev69/sonuclar.jsonl").read_text(encoding="utf-8").splitlines():
        j = json.loads(l)
        if j["model"] == "laya" or j["http"] != 200:
            continue
        p = ns["parse"](j.get("ham"))
        if not p:
            out.append(f"{j['model']}\t{j['id']}\tJSON_YOK")
            continue
        s = ns["skorla"](V[j["id"]], p)
        kotu = [k for k, v in s.items() if v is False or (k in ("kayip_besin", "kayip_nitel", "sunum_gevseme") and v)]
        if kotu:
            out.append(f"{j['model']}\t{j['id']}\t{kotu}\t{V[j['id']]['metin']}\tgold_besin={V[j['id']]['besinler']}\tgold_kisi={V[j['id']]['kisiler']}\t"
                       f"pred_besin={[(b.get('ad'), b.get('niteleyiciler')) for b in p.get('besinler', [])]}\tpred_kisi={[(k.get('ifade'), k.get('yakinlik')) for k in p.get('kisiler', [])]}\t"
                       f"niyet={p.get('niyet')}\tkonusan={p.get('konusan')}")
    (KOK / ".tmp/reports/gorev69_hatalar.txt").write_text("\n".join(out), encoding="utf-8")
    print(len(out))


main()
