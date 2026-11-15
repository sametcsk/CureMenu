"""Görev 69: EVREN yoklaması — her modele 1 sentetik istek; thinking kapatma yolu + systemone biçimi. Anahtar basılmaz."""
import json
import pathlib
import sys
import urllib.error
import urllib.request

KOK = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KOK))
BASE = "https://evren-llmapi.ssyz.org.tr/v1"


def anahtar() -> str:
    for s in (KOK / ".env").read_text(encoding="utf-8").splitlines():
        if s.startswith("EVREN_API_KEY="):
            return s.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("yok")


def post(yol, k, govde):
    ist = urllib.request.Request(BASE + yol, data=json.dumps(govde).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {k}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(ist, timeout=120) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:1500]


def main() -> None:
    from src.sohbet_ayristirici import _ISTEM, _KAYNAKLAR, Ayristirma
    k = anahtar()
    istem = _ISTEM.format(kaynak=_KAYNAKLAR["mesaj"], metin="nutellalı krep yesem olur mu")
    sema = {"type": "json_schema", "json_schema": {"name": "ayristirma", "schema": Ayristirma.model_json_schema(), "strict": True}}
    cikti = {}
    for model in ["gemma-4-31b", "qwen3.8-flash-next", "glm-5.3", "deepseek-v4.1-flash"]:
        for ad, ek in [("thinking_false", {"thinking": False}),
                       ("chat_template", {"chat_template_kwargs": {"enable_thinking": False}})]:
            govde = {"model": model, "messages": [{"role": "user", "content": istem}], "temperature": 0,
                     "max_tokens": 1500, "response_format": sema, **ek}
            st, v = post("/chat/completions", k, govde)
            ozet = v
            if isinstance(v, dict) and v.get("choices"):
                m = v["choices"][0]["message"]
                ozet = {"content": (m.get("content") or "")[:400], "alanlar": sorted(m),
                        "reasoning_var": bool(m.get("reasoning_content") or m.get("reasoning")), "usage": v.get("usage")}
            cikti[f"{model}|{ad}"] = {"http": st, "ozet": ozet}
            print(model, ad, st)
    laya = {"model": "laya", "state": "nutellalı krep yesem olur mu",
            "questions": {"niyet": {"type": "choice", "instructions": "Mesajın niyeti nedir?",
                                    "options": ["uygunluk_sorusu", "tarif", "oneri", "sohbet", "bilgi", "diger"]}}}
    st, v = post("/systemone", k, laya)
    cikti["laya"] = {"http": st, "ozet": v}
    print("laya", st)
    (KOK / ".tmp" / "reports" / "gorev69_yoklama.json").write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")


main()
