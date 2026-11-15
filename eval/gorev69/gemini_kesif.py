"""Görev 69 Adım A: Gemini tarafı keşfi (yalnız okuma). Model listesi + bugün harcanan istek sayısı (yerel llm_usage).
Anahtar basılmaz; yalnız model adları ve sayılar yazılır."""
import datetime
import json
import pathlib
import sqlite3
import urllib.request

KOK = pathlib.Path(__file__).resolve().parents[2]


def anahtar() -> str:
    for satir in (KOK / ".env").read_text(encoding="utf-8").splitlines():
        if satir.startswith("GOOGLE_API_KEY="):
            return satir.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("GOOGLE_API_KEY yok")


def modeller(k: str) -> list[dict]:
    sonuc, token = [], ""
    while True:
        url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200" + (f"&pageToken={token}" if token else "")
        with urllib.request.urlopen(urllib.request.Request(url, headers={"x-goog-api-key": k}), timeout=30) as r:
            veri = json.loads(r.read().decode("utf-8"))
        sonuc += veri.get("models", [])
        token = veri.get("nextPageToken", "")
        if not token:
            return sonuc


def main() -> None:
    ms = modeller(anahtar())
    adlar = sorted(m["name"].removeprefix("models/") for m in ms)
    gem = [a for a in adlar if "gemini" in a]
    print("toplam model:", len(adlar), "| gemini içeren:", len(gem))
    print("gemini-4-hydrogen var mı:", any("hydrogen" in a or a.startswith("gemini-4") for a in adlar))
    print("hydrogen/gemini-4 eşleşenler:", [a for a in adlar if "hydrogen" in a or a.startswith("gemini-4")])
    print("gemini-3.1-flash-lite var mı:", "gemini-3.1-flash-lite" in adlar)
    print("gemini listesi:", gem)
    for m in ms:
        if m["name"] == "models/gemini-3.1-flash-lite":
            print("flash-lite kartı:", {k: m.get(k) for k in ("inputTokenLimit", "outputTokenLimit", "supportedGenerationMethods", "thinking")})
    db = sqlite3.connect(f"file:{KOK / 'healmenu.db'}?mode=ro", uri=True)
    bugun = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    print("bugün (UTC)", bugun, "llm_usage satırı/çağrı (yerel DB):",
          db.execute("select count(*), coalesce(sum(call_count),0) from llm_usage where provider like '%gemini%' or provider like '%google%' and ts like ?", (bugun + "%",)).fetchone())
    print("bugün, yalnız bugünün ts'i:", db.execute("select count(*), coalesce(sum(call_count),0) from llm_usage where ts like ?", (bugun + "%",)).fetchone())
    print("son ts:", db.execute("select max(ts) from llm_usage").fetchone())


main()
