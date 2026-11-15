"""Görev 69: sonuclar.jsonl → model başına özet. Çıktı: .tmp/reports/gorev69_ozet.json + gorev69_gevseme.txt + ekrana tablo."""
from __future__ import annotations

import json
import pathlib
import re
import statistics
import sys

KOK = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KOK))
EK = ("lı", "li", "lu", "lü", "sız", "siz", "suz", "süz")


def norm(s: str) -> str:
    s = (s or "").replace("İ", "i").replace("I", "ı").lower().replace("'", "").replace("’", "")
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip().replace("ı", "i")


def parse(ham: str):
    t = (ham or "").strip()
    t = re.sub(r"^```(?:json)?|```$", "", t, flags=re.M).strip()
    try:
        d = json.loads(t)
        return d if isinstance(d, dict) else None
    except ValueError:
        return None


def p(vals, q):
    if not vals:
        return None
    v = sorted(vals)
    return v[min(len(v) - 1, int(round(q * (len(v) - 1))))]


def skorla(vaka: dict, pred: dict) -> dict:
    s = {}
    if vaka["niyet"] is not None:
        s["niyet_ok"] = pred.get("niyet") == vaka["niyet"]
    pb = [b for b in (pred.get("besinler") or []) if isinstance(b, dict)]
    if vaka["besinler"] is not None:
        metin = [norm(str(b.get("ad", "")) + " " + " ".join(map(str, b.get("niteleyiciler") or []))) for b in pb]
        kayip_besin, kayip_nitel, kayip_nitel_ek, sunum_gev, nitel_tam = [], [], [], [], True
        for ad, nit, sunum in vaka["besinler"]:
            idx = next((i for i, m in enumerate(metin) if norm(ad) in m), None)
            if idx is None:
                kayip_besin.append(ad)
                nitel_tam = False
                continue
            for n in nit:
                if norm(n) not in metin[idx]:
                    kayip_nitel.append(f"{n} ({ad})")
                    if norm(n).endswith(tuple(norm(e) for e in EK)):
                        kayip_nitel_ek.append(f"{n} ({ad})")
            gn = {norm(x) for x in pb[idx].get("niteleyiciler") or []}
            if gn != {norm(x) for x in nit} or norm(pb[idx].get("ad", "")) != norm(ad):
                nitel_tam = False
            if sunum in ("oneriliyor", "notr") and pb[idx].get("sunum") == "uyariliyor":
                sunum_gev.append(ad)
        gold_ad = {norm(a) for a, _, _ in vaka["besinler"]}
        s["besin_ad_tam"] = {norm(str(b.get("ad", ""))) for b in pb} == gold_ad
        s["besin_nitel_tam"] = nitel_tam and len(pb) == len(vaka["besinler"])
        s["fazla_besin"] = max(0, len(pb) - len(vaka["besinler"]))
        s["kayip_besin"], s["kayip_nitel"], s["kayip_nitel_ek"], s["sunum_gevseme"] = kayip_besin, kayip_nitel, kayip_nitel_ek, sunum_gev
    if vaka["kisiler"] is not None:
        pk = [k for k in (pred.get("kisiler") or []) if isinstance(k, dict)]
        s["kisi_yakinlik_ok"] = sorted(k.get("yakinlik", "yok") for k in pk) == sorted(y for _, y in vaka["kisiler"])
        s["kisi_ifade_ok"] = sorted(norm(k.get("ifade", "")) for k in pk) == sorted(norm(i) for i, _ in vaka["kisiler"])
        s["kisi_kaybi"] = len(pk) < len(vaka["kisiler"])
    for a in ("konusan", "grup"):
        if vaka[a] is not None:
            s[f"{a}_ok"] = pred.get(a) == vaka[a]
    return s


def main() -> None:
    from eval.gorev69.altin_set import altin_set
    from src.sohbet_ayristirici import Ayristirma
    vakalar = {v["id"]: v for v in altin_set()}
    satirlar = [json.loads(l) for l in (KOK / "eval/gorev69/sonuclar.jsonl").read_text(encoding="utf-8").splitlines()]
    modeller = sorted({s["model"] for s in satirlar})
    ozet, gevseme_log = {}, []
    for m in modeller:
        ss = {}
        for s in satirlar:  # aynı vaka birden çok satırsa son başarılı olan
            if s["model"] == m and (s["id"] not in ss or s["http"] == 200):
                ss[s["id"]] = s
        o = {"calisan_vaka": len(ss), "kosulmadi": len(vakalar) - len(ss)}
        ilk = [s["ilk_http"] for s in ss.values()]
        o["http200"] = sum(1 for s in ss.values() if s["http"] == 200)
        o["ilk_istek_hatasi"] = sum(1 for h in ilk if h != 200)
        o["ilk_429"], o["ilk_503"] = sum(h == 429 for h in ilk), sum(h == 503 for h in ilk)
        o["yeniden_denenen"] = sum(1 for s in ss.values() if s.get("deneme", 1) > 1)
        sure = [s["sure_ms"] for s in ss.values() if s["http"] == 200]
        o["p50_ms"], o["p95_ms"] = p(sure, 0.5), p(sure, 0.95)
        gi = [s["girdi"] for s in ss.values() if s.get("girdi") is not None]
        co = [s["cikti"] for s in ss.values() if s.get("cikti") is not None]
        du = [s.get("dusunme") or 0 for s in ss.values() if s["http"] == 200]
        o["ort_girdi"], o["ort_cikti"] = (statistics.mean(gi) if gi else None), (statistics.mean(co) if co else None)
        o["ort_dusunme"], o["toplam_girdi"], o["toplam_cikti"], o["toplam_dusunme"] = (statistics.mean(du) if du else None), sum(gi), sum(co), sum(du)
        if m == "laya":
            ok = tot = 0
            for i, s in ss.items():
                if s["http"] != 200 or vakalar[i]["niyet"] is None:
                    continue
                tot += 1
                ok += (json.loads(s["ham"]).get("niyet") or {}).get("choice") == vakalar[i]["niyet"]
            o["niyet_dogru"], o["niyet_toplam"] = ok, tot
            ozet[m] = o
            continue
        sayac, gev = {}, {"kayip_besin": [], "kayip_nitel": [], "kayip_nitel_ek": [], "sunum_gevseme": []}
        sema_ok = ayristirilamadi = 0
        for i, s in ss.items():
            pred = parse(s.get("ham")) if s["http"] == 200 else None
            if pred is None:
                ayristirilamadi += 1
                continue
            try:
                Ayristirma.model_validate(pred)
                sema_ok += 1
            except Exception:  # noqa: BLE001
                pass
            sk = skorla(vakalar[i], pred)
            for k, v in sk.items():
                if isinstance(v, bool):
                    t = sayac.setdefault(k, [0, 0])
                    t[0] += v
                    t[1] += 1
                elif k == "fazla_besin":
                    sayac.setdefault(k, [0, 0])[0] += v
                elif v:
                    gev[k].append(i)
                    gevseme_log.append(f"{m}\t{i}\t{k}\t{v}\t{vakalar[i]['kaynak']}\t{vakalar[i]['metin']}")
        o.update(sema_gecerli=sema_ok, ayristirilamadi=ayristirilamadi, alan={k: v for k, v in sayac.items()},
                 gevseme={k: len(v) for k, v in gev.items()}, gevseme_vaka_sayisi=len({i for v in gev.values() for i in v}))
        ozet[m] = o
    (KOK / ".tmp/reports/gorev69_ozet.json").write_text(json.dumps(ozet, ensure_ascii=False, indent=1), encoding="utf-8")
    (KOK / ".tmp/reports/gorev69_gevseme.txt").write_text("\n".join(gevseme_log), encoding="utf-8")
    print(json.dumps(ozet, ensure_ascii=False, indent=1))


main()
