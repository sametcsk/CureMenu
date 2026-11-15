"""Görev 69 Adım B-0: kurucu onayıyla EVREN şartları v1 kabulü, sonra model kartları + kota. Anahtar basılmaz."""
import json
import pathlib
import urllib.error
import urllib.request

KOK = pathlib.Path(__file__).resolve().parents[2]
BASE = "https://evren-llmapi.ssyz.org.tr/v1"
ADAYLAR = ["gemma-4-31b", "qwen3.8-flash-next", "glm-5.3", "deepseek-v4.1-flash", "laya"]


def anahtar() -> str:
    for s in (KOK / ".env").read_text(encoding="utf-8").splitlines():
        if s.startswith("EVREN_API_KEY="):
            return s.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("EVREN_API_KEY yok")


def cagri(yol, k, govde=None):
    veri = None if govde is None else json.dumps(govde).encode()
    ist = urllib.request.Request(BASE + yol, data=veri, method="POST" if veri else "GET",
                                 headers={"Authorization": f"Bearer {k}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(ist, timeout=30) as r:
            return {"http": r.status, "govde": json.loads(r.read().decode("utf-8", "replace") or "null")}
    except urllib.error.HTTPError as e:
        t = e.read().decode("utf-8", "replace")
        try:
            return {"http": e.code, "govde": json.loads(t)}
        except ValueError:
            return {"http": e.code, "govde": t[:2000]}


def main() -> None:
    k = anahtar()
    cikti = {"/terms/accept": cagri("/terms/accept", k, {"version": 1})}
    cikti["/terms/status"] = cagri("/terms/status", k)
    for yol in ["/models", "/quota"] + [f"/models/{m}" for m in ADAYLAR]:
        cikti[yol] = cagri(yol, k)
    p = KOK / ".tmp" / "reports" / "gorev69_kartlar.json"
    p.write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")
    for y, v in cikti.items():
        print(y, v["http"])


main()
