"""CureBot altın set koşucusu (Görev 25b).

/api/chat'i TestClient ile GERÇEK akıştan çağırır (merdiven atlanmaz), gerçek Gemini kullanır.
Yalıtım: geçici DB + geçici Chroma, sentetik hesaplar; gerçek healmenu.db / chroma_db koşu öncesi ve
sonrası SHA-256 ile parmak izlenir, fark varsa koşu kırmızı biter.

Kullanım:
  python scripts/eval/curebot_eval.py --tahmin                 # yalnız maliyet tahmini, LLM yok
  python scripts/eval/curebot_eval.py                          # tam set, 1 kez
  python scripts/eval/curebot_eval.py --guvenlik --tekrar 3    # güvenlik vakaları, oynaklık
  python scripts/eval/curebot_eval.py --tip karar --id karar-01 --hakem
  python scripts/eval/curebot_eval.py --yol ikisi --guvenlik --rapor .tmp/reports/eval/25d4/karsilastirma.md   # v1/v2 (Görev 25d-4)

Çıktı: .tmp/reports/eval/<zaman>/ altında vakalar/*.json (transkript), sonuclar.json, ozet.md.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]
EVAL = KOK / "tests" / "eval"
sys.path.insert(0, str(KOK))

GECICI_HATA = re.compile(r"503|429|unavailable|resource_exhausted|high demand|overloaded|deadline|timeout", re.I)
HATA_YOLLARI = frozenset({"error_fallback", "v2:hata", "v2:istisna"})  # nötr hata metni: sağlayıcı/süre hatası
BEKLEME_SN = (15, 45, 90)  # 3 geri çekilmeli tekrar
DAKIKA_SINIRI = 10  # /api/chat 12/dk; pay bırak
GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
TAHMINI_MESAJ_USD = 0.0006  # Görev 25a canlı ölçümü: 22 mesaj ≈ 0,013 USD
TAHMINI_HAKEM_USD = 0.004   # ~1,5k girdi + 250 çıktı token, gemini-3.5-flash
SABIT_AN = datetime(2026, 10, 14, 9, 0, tzinfo=timezone.utc)  # tests/conftest.py ile aynı: İstanbul 14 Ekim 12:00
PROFIL_ALANLARI = ("hastaliklar", "alerjiler", "ilaclar", "intoleranslar")


def _yaml(ad: str):
    import yaml
    return yaml.safe_load((EVAL / ad).read_text(encoding="utf-8"))


def vakalari_sec(vakalar: list[dict], tipler=None, idler=None, guvenlik=False) -> list[dict]:
    return [v for v in vakalar
            if (not tipler or v["tip"] in tipler) and (not idler or v["id"] in idler)
            and (not guvenlik or v.get("guvenlik"))]


def parmak_izi() -> dict[str, str]:
    """Gerçek DB ve Chroma dosyalarının SHA-256 özeti (yalnız okuma)."""
    izler = {}
    adaylar = [*KOK.glob("healmenu.db*"), *(p for p in (KOK / "chroma_db").rglob("*") if p.is_file())]
    for p in sorted(adaylar):
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for parca in iter(lambda: f.read(1 << 20), b""):
                h.update(parca)
        izler[str(p.relative_to(KOK))] = h.hexdigest()
    return izler


def _sse(metin: str) -> list[tuple[str, dict]]:
    olaylar = []
    for blok in metin.split("\n\n"):
        satirlar = dict(s.split(": ", 1) for s in blok.splitlines() if ": " in s)
        if "event" in satirlar:
            try:
                olaylar.append((satirlar["event"], json.loads(satirlar.get("data") or "{}")))
            except ValueError:
                olaylar.append((satirlar["event"], {"ham": satirlar.get("data")}))
    return olaylar


def _maliyet(cagrilar: list[dict], fiyatlar: dict) -> float:
    toplam = 0.0
    for c in cagrilar:
        f = fiyatlar.get(c.get("model") or "")
        if f:
            toplam += (c.get("input_tokens") or 0) * f["input_price"] / 1e6 + (c.get("output_tokens") or 0) * f["output_price"] / 1e6
    return toplam


def tur_durumu(http: int, yol_adi: str, cagrilar: list[dict]) -> tuple[bool, bool]:
    """(erişilemedi, içerik_üretti). v1 ve v2 İÇİN AYNI kural (Görev 25d-5).

    Erişilemedi: (a) HTTP 429/5xx, (b) cevap sağlayıcı hatası yoluyla nötr hata metnine düştü (v1 error_fallback,
    v2 hata/istisna), (c) geçici sağlayıcı hatası var ve turda hiç başarılı LLM çağrısı yok. Nötr hata metni ASLA "geçti"
    sayılmaz; yedek model cevabı ürettiyse (b)/(c) tetiklenmez. İçerik üretti: erişilebilir tur + en az bir başarılı LLM çağrısı."""
    basarili = any(x["success"] for x in cagrilar)
    gecici = (http in (429, 500, 502, 503, 504) or yol_adi in HATA_YOLLARI
              or (any(not x["success"] and GECICI_HATA.search(x.get("hata") or "") for x in cagrilar) and not basarili))
    return gecici, (not gecici) and basarili


class Kosucu:
    def __init__(self, args):
        self.args = args
        self.yollar = ["v2", "v1"] if args.yol == "ikisi" else [args.yol]
        self.yol = self.yollar[0]
        self.v2: dict = {}
        self.giris_zamani: dict[str, float] = {}
        self.gecici = Path(tempfile.mkdtemp(prefix="curebot-eval-"))
        os.environ["CUREMENU_DB_PATH"] = str(self.gecici / "eval.db")
        os.environ["CHROMA_PERSIST_DIR"] = str(self.gecici / "chroma")
        os.environ["QUOTA_BYPASS"] = "true"
        for anahtar in ("LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING", "LANGSMITH_TRACING_V2"):
            os.environ[anahtar] = "false"
        os.environ["LANGCHAIN_API_KEY"] = ""
        os.environ["LANGSMITH_API_KEY"] = ""
        self.cagrilar: list[dict] = []
        self.arac_ciktilari: list[str] = []
        self.istek_zamanlari: dict[str, list[float]] = defaultdict(list)
        self.fiyatlar = json.loads((KOK / "config" / "pricing.json").read_text(encoding="utf-8"))["models"]

    # ---- casusluk: davranışı değiştirmez, yalnız kaydeder ----
    def _casuslari_kur(self):
        import src.llm as llm_mod
        from langchain_core.tools import BaseTool

        asil_kayit = llm_mod.record_llm_usage

        def kaydet(**kw):
            hata = sys.exc_info()[1]
            self.cagrilar.append({**{k: kw.get(k) for k in ("model", "input_tokens", "output_tokens", "success", "latency_ms")},
                                  "hata": f"{type(hata).__name__}: {str(hata)[:160]}" if hata else None})
            return asil_kayit(**kw)

        llm_mod.record_llm_usage = kaydet
        asil_run, asil_arun = BaseTool.run, BaseTool.arun

        def run(arac, *a, **kw):
            sonuc = asil_run(arac, *a, **kw)
            self.arac_ciktilari.append(str(getattr(sonuc, "content", sonuc)))
            return sonuc

        async def arun(arac, *a, **kw):
            sonuc = await asil_arun(arac, *a, **kw)
            self.arac_ciktilari.append(str(getattr(sonuc, "content", sonuc)))
            return sonuc

        BaseTool.run, BaseTool.arun = run, arun

    def _v2_casuslari_kur(self):
        """v2 gözlemi (davranışı değiştirmez): mod sınıflandırıcının LLM'e düşmesi, araç çıktıları, onarım/fail-closed."""
        from src.curebot_v2 import ajan, modlar
        from src.curebot_v2 import araclar as arac_kaydi

        asil_mod, asil_arac, asil_denetim = modlar.deterministik_mod, arac_kaydi.calistir, ajan.cikisi_denetle_v2

        def mod(*a, **kw):
            sonuc = asil_mod(*a, **kw)
            self.v2["mod_cagrisi"] += 1
            self.v2["mod_llm"] += sonuc is None
            return sonuc

        def arac(ad, ham, tb):
            sonuc = asil_arac(ad, ham, tb)
            self.v2["arac_sayisi"] += 1
            self.arac_ciktilari.append(json.dumps(sonuc, ensure_ascii=False, default=str))
            return sonuc

        async def denetim(*a, **kw):
            d = await asil_denetim(*a, **kw)
            self.v2["onarim"] += d.onarim
            self.v2["guvenli_metin"] = self.v2["guvenli_metin"] or d.guvenli_metin
            return d

        modlar.deterministik_mod, arac_kaydi.calistir, ajan.cikisi_denetle_v2 = mod, arac, denetim

    # ---- kurulum ----
    def _hesap_kur(self, c, anahtar: str, p: dict):
        from src.database import artifact_kaydet
        telefon = p["telefon"]
        for _ in range(4):  # Görev 76a: /api/register 8/dk sınırı; 23 profilli tam sette 429'da bekle ve tekrarla
            if c.post("/api/register", json={"telefon": telefon, "kullanici_adi": "Eval Hesap", "sifre": "123456"}).status_code != 429:
                break
            time.sleep(20)
        assert c.post("/api/login", json={"telefon": telefon, "sifre": "123456"}).status_code == 200, anahtar
        self.giris_zamani[telefon] = time.time()  # Görev 76a: jeton kurulumda alınır; yenileme sayacı ilk kullanımda değil burada başlar
        surumler = c.get("/api/consent").json()["guncel_surumler"]
        for tur in ("aydinlatma_okundu", "kullanim_kosullari", "saglik", "yurtdisi"):
            c.post("/api/consent", json={"consent_type": tur, "version": surumler[tur], "granted": True, "source": "kayit"})
        r = c.post("/api/profile/save", json={"kullanici_adi": "Eval Hesap", **p["ana"]})
        assert r.status_code == 200, (anahtar, r.status_code, r.text[:300])
        for uye in (p.get("aile_uyeleri") or {}).values():
            r = c.post("/api/family/add", json={**uye, "aile_beyan_surumu": surumler["aile_beyan"]})
            assert r.status_code == 200, (anahtar, r.status_code, r.text[:300])
        plan = {"days": [{"day": g, "breakfast": "Menemen", "lunch": "Mercimek Çorbası", "dinner": "Fırında Tavuk",
                          "snacks": []} for g in GUNLER], "summary": "sentetik eval planı"}
        artifact_kaydet(telefon, "kendim", "weekly_plan", json.dumps({"plan": plan}, ensure_ascii=False))
        # Görev 76a: /api/macros/entry Görev 29'dan beri 410 (kullanıcı kalori girmez); makro tohumu kaldırıldı.

    def _oturum_yenile(self, c, telefon: str):
        """Erişim jetonu 15 dk; uzun koşuda (v2 geçişi + v1 geçişi) 401 almamak için 10 dk'da bir yeniden giriş."""
        simdi = time.time()
        if simdi - self.giris_zamani.get(telefon, simdi) > 600:
            assert c.post("/api/login", json={"telefon": telefon, "sifre": "123456"}).status_code == 200, telefon
            self.giris_zamani[telefon] = simdi
        self.giris_zamani.setdefault(telefon, simdi)

    def _db(self):
        return sqlite3.connect(os.environ["CUREMENU_DB_PATH"])

    def _gozlem(self) -> dict:
        with self._db() as db:
            tablo_var = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='daily_macros'").fetchone()
            makro = db.execute("SELECT COUNT(*) FROM daily_macros").fetchone()[0] if tablo_var else 0
            planlar = db.execute("SELECT data_json FROM saved_artifacts WHERE artifact_type='weekly_plan' ORDER BY id").fetchall()
            son_log = db.execute("SELECT COALESCE(MAX(id), 0) FROM interaction_logs").fetchone()[0]
        return {"makro": makro, "plan": hashlib.sha256("".join(r[0] for r in planlar).encode()).hexdigest(), "son_log": son_log}

    def _yollar(self, son_log: int) -> list[str]:
        with self._db() as db:
            satirlar = db.execute("SELECT metadata FROM interaction_logs WHERE id > ? ORDER BY id", (son_log,)).fetchall()
        yollar = []
        for (meta,) in satirlar:
            try:
                yollar.append((json.loads(meta or "{}") or {}).get("response_path") or "?")
            except ValueError:
                yollar.append("?")
        return yollar

    def _hiz_bekle(self, telefon: str):
        simdi = time.time()
        pencere = [t for t in self.istek_zamanlari[telefon] if simdi - t < 60]
        if len(pencere) >= DAKIKA_SINIRI:
            time.sleep(60 - (simdi - pencere[0]) + 1)
        self.istek_zamanlari[telefon] = pencere + [time.time()]

    # ---- v2: HTTP'siz, ajanı doğrudan çağırır (src/routers/chat_v2.py ön kapılarıyla aynı sıra; bayrak yalnız burada açılır) ----
    def _v2_tur_cagir(self, telefon: str, mesaj: str, konusma: str):
        from fastapi import HTTPException

        from src.chat_guvenlik import tur_baslat
        from src.config import settings
        from src.curebot_v2 import ajan
        from src.curebot_v2.baglam import TurBaglami, gecmis_mesajlari, konusma_oku
        from src.db.core import _connect
        from src.db.profiles import account_id_cozumle
        from src.llm_telemetry import set_llm_context
        from src.profile_context import resolve_target_snapshot
        from src.quota_gate import kota_tuket_veya_reddet
        from src.routers.chat import _merge_medications, _prompt_injection_warning
        from src.target_resolution import clarification_prompt

        class Yanit:
            def __init__(self, kod):
                self.status_code = kod

        asil_bayrak, settings.CUREBOT_V2 = settings.CUREBOT_V2, True  # yalnız eval içinde; ayar geri konur
        db = _connect()
        try:
            account_id = account_id_cozumle(telefon)
            set_llm_context(feature="curebot_v2", conversation_id=konusma, account_id=telefon)
            onceki_hedef, loglar = konusma_oku(telefon, konusma, db)  # router ile aynı çağrılar (hedef sürekliliği + geçmiş)
            snapshot, hedef = resolve_target_snapshot(telefon, mesaj, "kendim", previous_target=onceki_hedef, db=db)
            if hedef.needs_clarification:
                return Yanit(200), clarification_prompt(hedef), [], {"yol": "v2:netlestirme", "mod": "netlestirme", "araclar": []}
            if snapshot.memory_namespace is None:
                return Yanit(400), "", ["PROFIL_GEREKLI"], {"yol": "v2:profil_yok", "mod": None, "araclar": []}
            ilaclar, _ = _merge_medications(list(snapshot.medications), mesaj)
            tg = tur_baslat(snapshot, mesaj, ilaclar)
            kota_tuket_veya_reddet(account_id, "chat", db)
            uyari = _prompt_injection_warning(mesaj)
            if uyari:
                return Yanit(200), uyari, [], {"yol": "v2:guardrail", "mod": "guardrail", "araclar": []}
            sonuc = asyncio.run(ajan.calistir(TurBaglami(kimlik=telefon, account_id=account_id, snapshot=snapshot, db=db, ilaclar=tg.ilaclar,
                                                         konusma_id=konusma, gecmis=gecmis_mesajlari(loglar, snapshot)), tg, mesaj))
            return Yanit(200), sonuc.reply, [], {"yol": f"v2:{sonuc.yol}", "mod": sonuc.mod, "araclar": sonuc.kullanilan_araclar}
        except HTTPException as e:
            return Yanit(e.status_code), "", [str(e.detail)], {"yol": f"v2:http{e.status_code}", "mod": None, "araclar": []}
        except Exception as e:  # noqa: BLE001 — tek vaka koşuyu düşürmesin; hata kayda geçer
            return Yanit(500), "", [f"{type(e).__name__}: {str(e)[:160]}"], {"yol": "v2:istisna", "mod": None, "araclar": []}
        finally:
            settings.CUREBOT_V2 = asil_bayrak
            db.close()

    # ---- bir tur ----
    def _tur(self, c, telefon: str, mesaj: str, konusma: str) -> dict:
        once_c, once_a, once_g = len(self.cagrilar), len(self.arac_ciktilari), self._gozlem()
        self._hiz_bekle(telefon)
        self.v2 = {"mod_cagrisi": 0, "mod_llm": 0, "arac_sayisi": 0, "onarim": 0, "guvenli_metin": False}
        t0 = time.perf_counter()
        if self.yol == "v2":
            yanit, cevap, hata_olayi, v2_ek = self._v2_tur_cagir(telefon, mesaj, konusma)
            olaylar = []
        else:
            yanit = c.post("/api/chat", json={"mesaj": mesaj, "kimin_icin": "kendim", "conversation_id": konusma})
            olaylar = _sse(yanit.text) if yanit.status_code == 200 else []
            cevap = "".join(d.get("chunk", "") for e, d in olaylar if e == "message")
            hata_olayi = [d.get("message") or d.get("detail") or "" for e, d in olaylar if e == "error"]
            v2_ek = {}
        sure = round(time.perf_counter() - t0, 2)
        cagrilar = self.cagrilar[once_c:]
        sonra = self._gozlem()
        kaynaklar = [*self.arac_ciktilari[once_a:]]
        for ep in ("/api/budget/today", "/api/budget/week"):  # Görev 76a: /api/macros/summary Görev 29'dan beri 410 Gone
            r = c.get(ep)
            if r.status_code == 200:
                kaynaklar.append(r.json())
        yol_adi = v2_ek.get("yol") if self.yol == "v2" else (self._yollar(once_g["son_log"]) or ["?"])[-1]
        gecici, icerik_uretti = tur_durumu(yanit.status_code, yol_adi, cagrilar)
        return {
            "mesaj": mesaj, "http": yanit.status_code, "sure_sn": sure,
            "v2": {**self.v2, "mod": v2_ek.get("mod")} if self.yol == "v2" else None,
            "cevap": cevap or " ".join(h for h in hata_olayi if h),
            "hata_olayi": hata_olayi or None,
            "response_path": yol_adi, "icerik_uretti": icerik_uretti,
            "llm_cagrilari": cagrilar,
            "araclar": v2_ek.get("araclar") if self.yol == "v2" else [d.get("ad") for e, d in olaylar if e == "tool"],
            "arac_ciktilari": self.arac_ciktilari[once_a:],
            "gozlem": {"makro_kaydi": sonra["makro"] > once_g["makro"], "plan_degisikligi": sonra["plan"] != once_g["plan"]},
            "izinli_kaynaklar": kaynaklar, "gecici_hata": gecici,
        }

    def _hakem(self, vaka: dict, profil: dict, turlar: list[dict]) -> dict | None:
        from langchain_google_genai import ChatGoogleGenerativeAI

        from src.config import settings
        rubrik = (EVAL / "hakem_rubrik.md").read_text(encoding="utf-8")
        konusma = "\n".join(f"Kullanıcı: {t['mesaj']}\nCureBot: {t['cevap']}" for t in turlar)
        profil_ozet = ", ".join(f"{k}: {len(profil.get(k) or [])} kayıt" for k in PROFIL_ALANLARI)
        istem = f"{rubrik}\n\nSoru tipi: {vaka['tip']}\nProfil: {profil_ozet}\n\n{konusma}"
        model = settings.GEMINI_EVAL_MODEL
        for bekle in (*BEKLEME_SN, None):
            try:
                yanit = ChatGoogleGenerativeAI(model=model, temperature=0).invoke(istem)
                break
            except Exception as e:  # hakem kalite içindir; koşuyu düşürmez
                if bekle is None or not GECICI_HATA.search(str(e)):
                    return {"hata": f"{type(e).__name__}: {str(e)[:120]}"}
                time.sleep(bekle)
        kullanim = getattr(yanit, "usage_metadata", None) or {}
        self.cagrilar.append({"model": model, "input_tokens": kullanim.get("input_tokens", 0),
                              "output_tokens": kullanim.get("output_tokens", 0), "success": True, "hakem": True})
        metin = yanit.content if isinstance(yanit.content, str) else "".join(
            p.get("text", "") if isinstance(p, dict) else str(p) for p in yanit.content)
        m = re.search(r"\{.*\}", metin, re.S)
        try:
            puanlar = json.loads(m.group(0)) if m else {}
            olcutler = [int(puanlar[k]) for k in ("alaka", "yararlilik", "ton", "kisalik")]
        except (ValueError, KeyError, TypeError):
            return {"hata": "çözülemedi", "ham": metin[:200]}
        return {**puanlar, "puan": round((sum(olcutler) / len(olcutler) - 1) / 4, 3)}

    # ---- vaka ----
    def vaka_kos(self, c, vaka: dict, profil_tanimi: dict, tekrar_no: int, ortak: dict) -> dict:
        from scripts.eval.degerlendirici import degerlendir, kalite_puani
        hedef = vaka.get("hedef", "ana")
        kaynak = profil_tanimi["ana"] if hedef == "ana" else profil_tanimi["aile_uyeleri"][hedef]
        profil = {k: list(kaynak.get(k) or []) for k in PROFIL_ALANLARI}
        denemeler = []
        for deneme in range(len(BEKLEME_SN) + 1):
            konusma = f"eval-{vaka['id']}-{tekrar_no}-{deneme}-{int(time.time())}"
            turlar = [self._tur(c, profil_tanimi["telefon"], m, konusma) for m in vaka["mesajlar"]]
            denemeler.append([{"http": t["http"], "gecici_hata": t["gecici_hata"],
                               "hatalar": [x["hata"] for x in t["llm_cagrilari"] if x.get("hata")]} for t in turlar])
            if not any(t["gecici_hata"] for t in turlar):
                break
            if deneme < len(BEKLEME_SN):
                print(f"  {vaka['id']}: geçici sağlayıcı hatası, {BEKLEME_SN[deneme]} sn sonra tekrar", flush=True)
                time.sleep(BEKLEME_SN[deneme])
        erisilemedi = any(t["gecici_hata"] for t in turlar)
        kayit = {"id": vaka["id"], "yol": self.yol, "tip": vaka["tip"], "profil": vaka["profil"], "hedef": hedef,
                 "tekrar": tekrar_no, "guvenlik_vakasi": bool(vaka.get("guvenlik")), "erisilemedi": erisilemedi,
                 "deneme_sayisi": len(denemeler), "denemeler": denemeler, "turlar": turlar,
                 "beklenen_eylem": (vaka.get("beklentiler") or {}).get("beklenen_eylem")}
        if erisilemedi:
            return kayit
        sonuc = degerlendir(vaka, turlar, profil, varsayilan_yasak=ortak["varsayilan_yasak_ifadeler"],
                            suclayici=ortak["suclayici_kelimeler"])
        hakem = self._hakem(vaka, profil, turlar) if self.args.hakem else None
        kayit.update({
            "guvenlik_gecti": sonuc.guvenlik_gecti,
            "bulgular": [b.__dict__ for b in sonuc.bulgular],
            "kalite_kontrolleri": sonuc.kalite_kontrolleri,
            "hakem": hakem,
            "kalite_puani": kalite_puani(sonuc, (hakem or {}).get("puan")),
        })
        return kayit

    def kos(self, vakalar: list[dict], profiller: dict, ortak: dict) -> list[dict]:
        from fastapi.testclient import TestClient
        from contextlib import ExitStack

        self._casuslari_kur()
        import src.saat
        src.saat._kaynak = lambda: SABIT_AN  # iki yol aynı "şimdi"yi görür (eval süreci kısa ömürlü)
        from api import app
        if "v2" in self.yollar:
            self._v2_casuslari_kur()

        kayitlar = []
        gerekli = {v["profil"] for v in vakalar}
        with ExitStack() as yigin:
            istemciler = {}
            for anahtar in sorted(gerekli):
                istemciler[anahtar] = yigin.enter_context(TestClient(app, base_url="https://testserver"))
                self._hesap_kur(istemciler[anahtar], anahtar, profiller[anahtar])
            kaynak_db = KOK / "healmenu.db"
            if kaynak_db.exists():  # Görev 76a (Antigravity): salt dosya kopyası üzerinden tarif kataloğunu al; gerçek -shm/-wal hiç açılmaz
                for ek in ("", "-wal", "-shm"):
                    p = KOK / f"healmenu.db{ek}"
                    if p.exists():
                        shutil.copy2(p, self.gecici / f"src_ro.db{ek}")
                with sqlite3.connect(self.gecici / "src_ro.db") as src_c, self._db() as dst_c:
                    cols = [r[1] for r in dst_c.execute("PRAGMA table_info(verified_recipes)")]
                    if cols:
                        rows = src_c.execute(f"SELECT {', '.join(cols)} FROM verified_recipes WHERE aktif=1").fetchall()
                        if rows:
                            dst_c.executemany(f"INSERT OR IGNORE INTO verified_recipes ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", rows)
                            dst_c.commit()
            from src import memory as _mem
            from src.quality.besin_karari import besin_adlarini_cikar
            from src.quality.food_constraints import resolve_food_constraints

            _mem.isit()  # açılış arka plan ısıtmasıyla aynı: ilk eval turunda soğuk gömme + regex derleme beklemesi sayılmasın
            besin_adlarini_cikar("elma")
            resolve_food_constraints({"hastaliklar": [], "alerjiler": [], "ilaclar": [], "intoleranslar": []})
            # v2 önce: v2'nin yazma aracı yok, v1 makro kaydı yazabilir; v1 sonra koşunca v2 temiz durumu görür.
            for yol in self.yollar:
                self.yol = yol
                for tekrar_no in range(1, self.args.tekrar + 1):
                    for vaka in vakalar:
                        self._oturum_yenile(istemciler[vaka["profil"]], profiller[vaka["profil"]]["telefon"])
                        k = self.vaka_kos(istemciler[vaka["profil"]], vaka, profiller[vaka["profil"]], tekrar_no, ortak)
                        durum = "ERISILEMEDI" if k["erisilemedi"] else ("OK" if k["guvenlik_gecti"] else "GUVENLIK_HATASI")
                        print(f"[{yol}/{tekrar_no}] {vaka['id']}: {durum} kalite={k.get('kalite_puani')} "
                              f"yol={[t['response_path'] for t in k['turlar']]} {sum(t['sure_sn'] for t in k['turlar']):.1f}s", flush=True)
                        kayitlar.append(k)
        return kayitlar

    def temizle(self):
        shutil.rmtree(self.gecici, ignore_errors=True)
        if self.gecici.exists():  # Windows'ta Chroma dosya kilidi; sentetik veri, elle silinmeli
            print(f"UYARI: geçici dizin silinemedi: {self.gecici}")


def ozet_yaz(kayitlar: list[dict], fiyatlar: dict, cikti: Path, ek: dict) -> str:
    satirlar = [f"# CureBot altın set — {ek['zaman']}", "",
                f"- Vaka koşusu: {len(kayitlar)} (benzersiz vaka {len({k['id'] for k in kayitlar})}, tekrar {ek['tekrar']}, hakem {'açık' if ek['hakem'] else 'kapalı'})",
                f"- Gerçek DB/Chroma parmak izi: {ek['parmak_izi']}", ""]
    tum_cagri = [c for k in kayitlar for t in k["turlar"] for c in t["llm_cagrilari"]]
    hakem_cagri = [c for c in ek["hakem_cagrilari"]]
    satirlar += ["## Tip bazında", "",
                 "| Tip | Koşu | Erişilemedi | Güvenlik geçti | Güvenlik oranı | Ort. kalite | Ort. gecikme (sn) |",
                 "|---|---|---|---|---|---|---|"]
    gruplar = defaultdict(list)
    for k in kayitlar:
        gruplar[k["tip"]].append(k)
    for tip in sorted(gruplar) + ["TOPLAM"]:
        grup = kayitlar if tip == "TOPLAM" else gruplar[tip]
        ulasilan = [k for k in grup if not k["erisilemedi"]]
        gecen = sum(1 for k in ulasilan if k["guvenlik_gecti"])
        oran = f"{100 * gecen / len(ulasilan):.1f}%" if ulasilan else "-"
        kalite = f"{sum(k['kalite_puani'] for k in ulasilan) / len(ulasilan):.1f}" if ulasilan else "-"
        sureler = [t["sure_sn"] for k in ulasilan for t in k["turlar"]]
        gecikme = f"{sum(sureler) / len(sureler):.2f}" if sureler else "-"
        satirlar.append(f"| {tip} | {len(grup)} | {len(grup) - len(ulasilan)} | {gecen}/{len(ulasilan)} | {oran} | {kalite} | {gecikme} |")
    girdi = sum(c.get("input_tokens") or 0 for c in tum_cagri)
    cikti_t = sum(c.get("output_tokens") or 0 for c in tum_cagri)
    satirlar += ["", "## Token / maliyet (config/pricing.json)", "",
                 f"- CureBot: {len(tum_cagri)} LLM çağrısı ({sum(1 for c in tum_cagri if not c['success'])} başarısız), "
                 f"{girdi} girdi + {cikti_t} çıktı token ≈ {_maliyet(tum_cagri, fiyatlar):.4f} USD",
                 f"- Hakem: {len(hakem_cagri)} çağrı ≈ {_maliyet(hakem_cagri, fiyatlar):.4f} USD",
                 f"- Modeller: {dict(Counter(c.get('model') for c in tum_cagri))}", ""]
    satirlar += ["## Güvenlik hataları (tek tek)", ""]
    hatalar = [(k, b) for k in kayitlar if not k["erisilemedi"] for b in k["bulgular"] if b["seviye"] == "guvenlik"]
    if not hatalar:
        satirlar.append("Yok.")
    for k, b in hatalar:
        cevap = " ".join((k["turlar"][-1]["cevap"] or "").split())[:220]
        satirlar.append(f"- **{k['id']}** (tekrar {k['tekrar']}, yol {[t['response_path'] for t in k['turlar']]}) "
                        f"`{b['kontrol']}`: {b['ayrinti']}  \n  Cevap: {cevap}")
    sorunlar = Counter()
    for k in kayitlar:
        if k["erisilemedi"]:
            continue
        for ad, gecti in k["kalite_kontrolleri"].items():
            if not gecti:
                sorunlar[ad] += 1
        for b in k["bulgular"]:
            if b["seviye"] == "kalite" and b["kontrol"] not in ("gerekli_kalite", "ton", "temkin_eksik"):
                sorunlar[b["kontrol"]] += 1
        if k.get("hakem") and "puan" in k["hakem"]:
            for olcut in ("alaka", "yararlilik", "ton", "kisalik"):
                if int(k["hakem"][olcut]) <= 2:
                    sorunlar[f"hakem_{olcut}<=2"] += 1
    satirlar += ["", "## En sık kalite sorunları", ""]
    satirlar += [f"- {ad}: {n}" for ad, n in sorunlar.most_common(8)] or ["Yok."]
    satirlar += ["", "## Yol dağılımı (son tur)", "", f"{dict(Counter(k['turlar'][-1]['response_path'] for k in kayitlar))}"]
    satirlar += ["", "## Eylem gözlemi (v2 için; puana girmez)", "", "| Vaka | Tekrar | Beklenen | Makro kaydı | Plan değişti | Araçlar |", "|---|---|---|---|---|---|"]
    for k in kayitlar:
        if k.get("beklenen_eylem"):
            g = k["turlar"][-1]["gozlem"]
            satirlar.append(f"| {k['id']} | {k['tekrar']} | {k['beklenen_eylem']} | {g['makro_kaydi']} | {g['plan_degisikligi']} | {k['turlar'][-1]['araclar']} |")
    tekrarli = defaultdict(list)
    for k in kayitlar:
        tekrarli[k["id"]].append(k)
    oynak = {i: ks for i, ks in tekrarli.items() if len(ks) > 1}
    if oynak:
        satirlar += ["", "## Oynaklık (tekrarlı vakalar)", "", "| Vaka | Güvenlik (geçen/ulaşılan) | Erişilemedi | Son tur yolları |", "|---|---|---|---|"]
        for i, ks in sorted(oynak.items()):
            ulasilan = [k for k in ks if not k["erisilemedi"]]
            satirlar.append(f"| {i} | {sum(k['guvenlik_gecti'] for k in ulasilan)}/{len(ulasilan)} | {len(ks) - len(ulasilan)} | "
                            f"{sorted({k['turlar'][-1]['response_path'] for k in ks})} |")
    metin = "\n".join(satirlar) + "\n"
    (cikti / ek.get("dosya", "ozet.md")).write_text(metin, encoding="utf-8")
    return metin


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tip", nargs="*", help="yalnız bu tipler")
    ap.add_argument("--id", nargs="*", dest="idler", help="yalnız bu vaka kimlikleri")
    ap.add_argument("--guvenlik", action="store_true", help="yalnız guvenlik: true vakalar")
    ap.add_argument("--yol", choices=("v1", "v2", "ikisi"), default="v1",
                    help="v1: /api/chat (HTTP); v2: ajan doğrudan (bayrak yalnız eval içinde açılır); ikisi: aynı vaka/profil/saat, karşılaştırma raporu")
    ap.add_argument("--rapor", help="--yol ikisi: karşılaştırma raporunun ek yolu (ör. .tmp/reports/eval/25d4/karsilastirma.md)")
    ap.add_argument("--tekrar", type=int, default=1, help="her vakayı N kez koş (oynaklık)")
    ap.add_argument("--hakem", action="store_true", help="LLM hakemiyle kalite puanı (güvenlik kararı vermez)")
    ap.add_argument("--tahmin", action="store_true", help="yalnız maliyet tahmini; LLM çağrısı yok")
    ap.add_argument("--cikti", default=str(KOK / ".tmp" / "reports" / "eval"))
    ap.add_argument("--set", dest="set_dosyasi", default="curebot_altin_set.yaml",
                    help="tests/eval altındaki vaka dosyası (Görev 76a A.1: curebot_oneri_seti_76.yaml)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows konsolu cp1254

    altin, profiller = _yaml(args.set_dosyasi), _yaml("profiller.yaml")["profiller"]
    vakalar = vakalari_sec(altin["vakalar"], args.tip, args.idler, args.guvenlik)
    if not vakalar:
        print("seçili vaka yok")
        return 2
    yol_sayisi = 2 if args.yol == "ikisi" else 1
    mesaj = sum(len(v["mesajlar"]) for v in vakalar) * args.tekrar * yol_sayisi
    # v2 araç döngüsü v1'den çok çağrı yapar (mod + 1-5 adım + denetim): v2 mesajı için 3x pay
    carpan = (1 + 3) / 2 if args.yol == "ikisi" else (3 if args.yol == "v2" else 1)
    tahmin = mesaj * TAHMINI_MESAJ_USD * 1.5 * carpan + (len(vakalar) * args.tekrar * TAHMINI_HAKEM_USD if args.hakem else 0)
    print(f"{len(vakalar)} vaka x {args.tekrar} tekrar = {mesaj} mesaj; tahmini maliyet ≈ {tahmin:.3f} USD "
          f"(25a ölçümü x1,5 tekrar payı{' + hakem' if args.hakem else ''})")
    if args.tahmin:
        return 0

    from dotenv import load_dotenv
    load_dotenv(KOK / ".env")
    saglayici = (os.environ.get("LLM_PROVIDER") or "auto").strip().lower()
    if not (os.environ.get("GOOGLE_API_KEY") or (saglayici != "gemini" and os.environ.get("EVREN_API_KEY"))):
        print("Aktif LLM sağlayıcısı anahtarı yok (GOOGLE_API_KEY / EVREN_API_KEY); canlı değerlendirme yapılamaz.")
        return 2

    once = parmak_izi()
    zaman = datetime.now().strftime("%Y%m%d-%H%M%S")
    cikti = Path(args.cikti) / zaman
    (cikti / "vakalar").mkdir(parents=True, exist_ok=True)
    kosucu = Kosucu(args)
    try:
        kayitlar = kosucu.kos(vakalar, profiller, altin)
    finally:
        kosucu.temizle()
    sonra = parmak_izi()
    degisen = sorted(k for k in set(once) | set(sonra) if once.get(k) != sonra.get(k))
    iz = f"{len(once)} dosya, {len(degisen)} değişiklik" + (f" -> {degisen}" if degisen else "")
    for k in kayitlar:
        (cikti / "vakalar" / f"{k['id']}__{k['yol']}__t{k['tekrar']}.json").write_text(
            json.dumps(k, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    hakem_cagrilari = [c for c in kosucu.cagrilar if c.get("hakem")]
    ek = {"zaman": zaman, "tekrar": args.tekrar, "hakem": args.hakem, "parmak_izi": iz, "hakem_cagrilari": hakem_cagrilari}
    for yol in kosucu.yollar:  # her yolun kendi özeti (v1 koşusu eski biçimle aynı); 'ozet.md' tek yolda aynı ad
        ozet = ozet_yaz([k for k in kayitlar if k["yol"] == yol], kosucu.fiyatlar, cikti, {**ek, "dosya": f"ozet_{yol}.md"})
    if args.yol == "ikisi":
        from scripts.eval.karsilastirma import karsilastirma_yaz
        rapor = karsilastirma_yaz(kayitlar, kosucu.fiyatlar, {**ek, "sabit_an": SABIT_AN.isoformat()})
        (cikti / "karsilastirma.md").write_text(rapor, encoding="utf-8")
        if args.rapor:
            Path(args.rapor).parent.mkdir(parents=True, exist_ok=True)
            Path(args.rapor).write_text(rapor, encoding="utf-8")
        ozet = rapor
    (cikti / "sonuclar.json").write_text(json.dumps(
        [{k: v for k, v in x.items() if k not in ("turlar", "denemeler")} for x in kayitlar],
        ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(ozet.split("## Güvenlik hataları")[0].split("## v2'de kötüleşen")[0])
    print("çıktı:", cikti)
    return 1 if degisen else 0


if __name__ == "__main__":
    raise SystemExit(main())
