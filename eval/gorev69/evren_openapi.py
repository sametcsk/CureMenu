"""Görev 69: EVREN OpenAPI şemasından systemone ve thinking parametrelerini bulur (yalnız GET, anahtar basılmaz)."""
import json
import pathlib
import urllib.error
import urllib.request

KOK = pathlib.Path(__file__).resolve().parents[2]
HOST = "https://evren-llmapi.ssyz.org.tr"


def anahtar() -> str:
    for s in (KOK / ".env").read_text(encoding="utf-8").splitlines():
        if s.startswith("EVREN_API_KEY="):
            return s.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("yok")


def al(yol, k):
    try:
        with urllib.request.urlopen(urllib.request.Request(HOST + yol, headers={"Authorization": f"Bearer {k}"}), timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


k = anahtar()
for yol in ["/openapi.json", "/v1/openapi.json", "/docs/openapi.json"]:
    st, t = al(yol, k)
    print(yol, st, len(t))
    if st == 200 and t.startswith("{"):
        d = json.loads(t)
        paths = d.get("paths", {})
        print("paths:", [p for p in paths if "systemone" in p or "chat" in p])
        sema = d.get("components", {}).get("schemas", {})
        for ad, s in sema.items():
            tx = json.dumps(s, ensure_ascii=False)
            if "systemone" in ad.lower() or "ChatCompletionRequest" in ad:
                print("==", ad, tx[:3500])
        (KOK / ".tmp" / "reports" / "gorev69_openapi.json").write_text(t, encoding="utf-8")
        break
