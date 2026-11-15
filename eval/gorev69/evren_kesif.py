"""Görev 69 Adım A: EVREN yalnız-OKUMA keşfi. Şartları ONAYLAMAZ (POST yok). Anahtar hiçbir yere yazılmaz.
Ham yanıtlar .tmp/reports/gorev69_kesif.json'a yazılır."""
import json
import pathlib
import urllib.error
import urllib.request

KOK = pathlib.Path(__file__).resolve().parents[2]
BASE = "https://evren-llmapi.ssyz.org.tr/v1"
ADAYLAR = ["gemma-4-31b", "qwen3.8-flash-next", "glm-5.3", "deepseek-v4.1-flash", "laya"]


def anahtar() -> str:
    for satir in (KOK / ".env").read_text(encoding="utf-8").splitlines():
        if satir.startswith("EVREN_API_KEY="):
            return satir.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("EVREN_API_KEY yok")


def get(yol: str, k: str) -> dict:
    ist = urllib.request.Request(BASE + yol, headers={"Authorization": f"Bearer {k}", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(ist, timeout=30) as r:
            govde = r.read().decode("utf-8", "replace")
            return {"http": r.status, "govde": _json(govde)}
    except urllib.error.HTTPError as e:
        return {"http": e.code, "govde": _json(e.read().decode("utf-8", "replace"))}
    except Exception as e:  # noqa: BLE001
        return {"http": None, "hata": type(e).__name__}


def _json(s: str):
    try:
        return json.loads(s)
    except ValueError:
        return s[:20000]


def main() -> None:
    k = anahtar()
    cikti = {}
    for yol in ["/terms/status", "/terms/text", "/models", "/quota"] + [f"/models/{m}" for m in ADAYLAR]:
        cikti[yol] = get(yol, k)
    p = KOK / ".tmp" / "reports" / "gorev69_kesif.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")
    for yol, v in cikti.items():
        print(yol, v.get("http"), len(json.dumps(v, ensure_ascii=False)))


main()
