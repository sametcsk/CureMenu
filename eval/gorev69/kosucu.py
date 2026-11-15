"""Görev 69 Adım B koşucusu. Ham sonuçlar eval/gorev69/sonuclar.jsonl'e EKLENİR (vaka başına bir satır). Ürün kodu yalnız
İÇE AKTARILIR (istem + şema); telemetriye/DB'ye yazılmaz. Yalnız sentetik metin. Anahtarlar hiçbir yere yazılmaz.

Kullanım:
  python -X utf8 -I eval/gorev69/kosucu.py evren            # 4 sohbet modeli, paralel (model başına sıralı)
  python -X utf8 -I eval/gorev69/kosucu.py laya              # yalnız niyet, /v1/systemone
  python -X utf8 -I eval/gorev69/kosucu.py gemini <model> <N|tum>
Kural: herhangi bir modelde HTTP 429 → o modelin koşusu DURUR (kalan vakalar 'kosulmadi' sayılır).
"""
from __future__ import annotations

import json
import pathlib
import sys
import threading
import time
import urllib.error
import urllib.request

KOK = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KOK))
SONUC = KOK / "eval" / "gorev69" / "sonuclar.jsonl"
KILIT = threading.Lock()
EVREN = "https://evren-llmapi.ssyz.org.tr/v1"
EVREN_MODELLER = ["gemma-4-31b", "qwen3.8-flash-next", "glm-5.3", "deepseek-v4.1-flash"]
NIYETLER = ["uygunluk_sorusu", "tarif", "oneri", "sohbet", "bilgi", "diger"]


def anahtar(ad: str) -> str:
    for s in (KOK / ".env").read_text(encoding="utf-8").splitlines():
        if s.startswith(ad + "="):
            return s.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit(f"{ad} yok")


def istem(vaka: dict) -> str:
    from src.sohbet_ayristirici import _ISTEM, _KAYNAKLAR
    return _ISTEM.format(kaynak=_KAYNAKLAR[vaka["kaynak"]], metin=vaka["metin"])


def http(url: str, govde: dict, basliklar: dict, zaman: float = 120.0):
    ist = urllib.request.Request(url, data=json.dumps(govde).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **basliklar})
    try:
        with urllib.request.urlopen(ist, timeout=zaman) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        t = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(t)
        except ValueError:
            return e.code, {"ham": t[:500]}
    except Exception as e:  # noqa: BLE001
        return 0, {"hata": type(e).__name__}


def yaz(satir: dict) -> None:
    with KILIT, SONUC.open("a", encoding="utf-8") as f:
        f.write(json.dumps(satir, ensure_ascii=False) + "\n")


def yapilanlar(model: str) -> set[str]:
    if not SONUC.exists():
        return set()
    return {j["id"] for j in map(json.loads, SONUC.read_text(encoding="utf-8").splitlines())
            if j["model"] == model and j.get("http") == 200}


def evren_vaka(model: str, vaka: dict, k: str, sema: dict) -> dict:
    govde = {"model": model, "messages": [{"role": "user", "content": istem(vaka)}], "temperature": 0, "max_tokens": 2000,
             "response_format": {"type": "json_schema", "json_schema": {"name": "ayristirma", "schema": sema, "strict": True}},
             "thinking": False, "chat_template_kwargs": {"enable_thinking": False}}
    bas = time.monotonic()
    ilk_http, deneme = None, 0
    while True:
        deneme += 1
        st, v = http(EVREN + "/chat/completions", govde, {"Authorization": f"Bearer {k}"})
        ilk_http = st if ilk_http is None else ilk_http
        kod = ((v.get("error") or {}).get("code") if isinstance(v, dict) else None)
        if st == 503 and kod == "model_capacity_exhausted" and deneme < 3:  # tek geçici kapasite hatası: 2 yeniden deneme
            time.sleep(8)
            continue
        break
    sure = int((time.monotonic() - bas) * 1000)
    satir = {"model": model, "id": vaka["id"], "http": st, "ilk_http": ilk_http, "deneme": deneme, "sure_ms": sure,
             "hata_kodu": kod}
    if st == 200 and v.get("choices"):
        u = v.get("usage") or {}
        satir.update(ham=v["choices"][0]["message"].get("content") or "", girdi=u.get("prompt_tokens"),
                     cikti=u.get("completion_tokens"),
                     dusunme=(u.get("completion_tokens_details") or {}).get("reasoning_tokens"))
    return satir


def gemini_vaka(model: str, vaka: dict, k: str, sema: dict) -> dict:
    govde = {"contents": [{"role": "user", "parts": [{"text": istem(vaka)}]}],
             "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "responseSchema": sema,
                                  "thinkingConfig": {"thinkingBudget": 0}}}
    bas = time.monotonic()
    st, v = http(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", govde,
                 {"x-goog-api-key": k})
    satir = {"model": model, "id": vaka["id"], "http": st, "ilk_http": st, "deneme": 1,
             "sure_ms": int((time.monotonic() - bas) * 1000), "hata_kodu": None}
    if st == 200 and v.get("candidates"):
        u = v.get("usageMetadata") or {}
        parcalar = (v["candidates"][0].get("content") or {}).get("parts") or []
        satir.update(ham="".join(p.get("text", "") for p in parcalar), girdi=u.get("promptTokenCount"),
                     cikti=u.get("candidatesTokenCount"), dusunme=u.get("thoughtsTokenCount", 0))
    elif st != 200:
        satir["hata_kodu"] = str(((v.get("error") or {}).get("status")) or "")[:40] if isinstance(v, dict) else None
        satir["hata_ozet"] = str(((v.get("error") or {}).get("message")) or "")[:160] if isinstance(v, dict) else None
    return satir


def kos(model: str, vakalar: list[dict], fn, k: str, sema: dict) -> None:
    yapildi = yapilanlar(model)
    for vaka in vakalar:
        if vaka["id"] in yapildi:
            continue
        s = fn(model, vaka, k, sema)
        yaz(s)
        if s["http"] == 429 or s["ilk_http"] == 429:
            print(f"[{model}] 429 → koşu DURDU ({vaka['id']})", flush=True)
            return
    print(f"[{model}] bitti", flush=True)


def laya(vakalar: list[dict], k: str) -> None:
    yapildi = yapilanlar("laya")
    for vaka in vakalar:
        if vaka["kaynak"] != "mesaj" or vaka["niyet"] is None or vaka["id"] in yapildi:
            continue
        govde = {"model": "laya", "state": vaka["metin"],
                 "questions": {"niyet": {"type": "choice", "instructions": "Kullanıcı mesajının niyeti nedir?", "criteria": {
                     "uygunluk_sorusu": "kullanıcı belirli bir yiyecek/içecek/ürünü yiyip içip içemeyeceğini, kendisine uygun ya da zararlı olup olmadığını soruyor",
                     "tarif": "tarif istiyor", "oneri": "ne yiyeceğine dair öneri istiyor",
                     "sohbet": "selamlaşma ya da duygu", "bilgi": "genel beslenme bilgisi soruyor",
                     "diger": "hiçbiri"}}}}
        bas = time.monotonic()
        st, v = http(EVREN + "/systemone", govde, {"Authorization": f"Bearer {k}"})
        satir = {"model": "laya", "id": vaka["id"], "http": st, "ilk_http": st, "deneme": 1,
                 "sure_ms": int((time.monotonic() - bas) * 1000), "hata_kodu": None}
        if st == 200:
            satir["ham"] = json.dumps(v.get("answers"), ensure_ascii=False)
            u = v.get("usage") or {}
            satir["girdi"], satir["cikti"] = u.get("prompt_tokens") or u.get("input_tokens"), u.get("completion_tokens")
        else:
            satir["hata_ozet"] = json.dumps(v, ensure_ascii=False)[:200]
        yaz(satir)
        if st == 429:
            print("[laya] 429 → durdu")
            return
    print("[laya] bitti")


def main() -> None:
    from eval.gorev69.altin_set import altin_set
    from src.llm import gemini_semasi
    from src.sohbet_ayristirici import Ayristirma
    vakalar = altin_set()
    mod = sys.argv[1]
    if mod == "evren":
        k, sema = anahtar("EVREN_API_KEY"), Ayristirma.model_json_schema()
        isler = [threading.Thread(target=kos, args=(m, vakalar, evren_vaka, k, sema)) for m in EVREN_MODELLER]
        [t.start() for t in isler]
        [t.join() for t in isler]
    elif mod == "laya":
        laya(vakalar, anahtar("EVREN_API_KEY"))
    elif mod == "gemini":
        model, n = sys.argv[2], sys.argv[3]
        sub = vakalar if n == "tum" else vakalar[: int(n)]
        kos(model, sub, gemini_vaka, anahtar("GOOGLE_API_KEY"), gemini_semasi(Ayristirma))


main()
