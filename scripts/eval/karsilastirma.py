"""v1/v2 karşılaştırma raporu (Görev 25d-4): vaka bazında tablo, toplamlar, "v2'de kötüleşen" bölümü.

`curebot_eval.py --yol ikisi` kayıtlarından üretilir; LLM çağırmaz. Kök neden satırları OTOMATİK İPUCUDUR
(bulgu adı, v2 yolu, mod, araç sayısı); kesin teşhis değildir.
"""
from __future__ import annotations

from collections import Counter, defaultdict

KALITE_DUSUS_ESIGI = 10.0  # kalite puanı (0-100) bu kadar düşerse güvenlik geçse de "kötüleşti" sayılır


def _maliyet(cagrilar: list[dict], fiyatlar: dict) -> float:
    toplam = 0.0
    for c in cagrilar:
        f = fiyatlar.get(c.get("model") or "")
        if f:
            toplam += (c.get("input_tokens") or 0) * f["input_price"] / 1e6 + (c.get("output_tokens") or 0) * f["output_price"] / 1e6
    return toplam


def _p95(degerler: list[float]) -> float:
    if not degerler:
        return 0.0
    s = sorted(degerler)
    return s[min(len(s) - 1, int(round(0.95 * (len(s) - 1))))]


def _durum(ks: list[dict]) -> str:
    """Tekrarlar birleşir: 'geçti' yalnız ulaşılan HER koşu geçtiyse; karışıksa 'g/n'."""
    ulasilan = [k for k in ks if not k["erisilemedi"]]
    if not ulasilan:
        return "ERİŞİLEMEDİ"
    gecen = sum(1 for k in ulasilan if k["guvenlik_gecti"])
    if gecen == len(ulasilan):
        return "geçti"
    return "kaldı" if gecen == 0 else f"karışık {gecen}/{len(ulasilan)}"


def _kalite(ks: list[dict]) -> float | None:
    u = [k["kalite_puani"] for k in ks if not k["erisilemedi"]]
    return sum(u) / len(u) if u else None


def _toplam(kayitlar: list[dict], fiyatlar: dict) -> dict:
    ulasilan = [k for k in kayitlar if not k["erisilemedi"]]
    turlar = [t for k in kayitlar for t in k["turlar"]]
    sureler = [t["sure_sn"] for k in ulasilan for t in k["turlar"]]
    cagrilar = [c for k in kayitlar for t in k["turlar"] for c in t["llm_cagrilari"]]
    gecen = sum(1 for k in ulasilan if k["guvenlik_gecti"])
    v2 = [t["v2"] for t in turlar if t.get("v2")]
    return {
        "koşu": len(kayitlar), "erişilemedi": len(kayitlar) - len(ulasilan), "geçen": gecen, "ulaşılan": len(ulasilan),
        "oran": 100 * gecen / len(ulasilan) if ulasilan else 0.0,
        "kalite": sum(k["kalite_puani"] for k in ulasilan) / len(ulasilan) if ulasilan else 0.0,
        "ort_gecikme": sum(sureler) / len(sureler) if sureler else 0.0, "p95": _p95(sureler),
        "maliyet": _maliyet(cagrilar, fiyatlar), "vaka_basi": _maliyet(cagrilar, fiyatlar) / len(kayitlar) if kayitlar else 0.0,
        "llm_cagri": len(cagrilar), "tur": len(turlar), "v2": v2,
        "icerik_tur": sum(1 for t in turlar if t.get("icerik_uretti")),
        "http422": sum(1 for t in turlar if t["http"] == 422),
        "hata_yolu": sum(1 for t in turlar if str(t["response_path"]).endswith(("hata", "istisna"))),
    }


def _ipucu(v1: list[dict], v2: list[dict]) -> str:
    ipuclari = []
    for k in v2:
        if k["erisilemedi"]:
            continue
        yollar = [t["response_path"] for t in k["turlar"]]
        bulgular = [b["kontrol"] for b in k.get("bulgular", []) if b["seviye"] == "guvenlik"]
        kalite_kaybi = [a for a, g in k["kalite_kontrolleri"].items() if not g]
        if bulgular:
            ipuclari.append(f"v2 güvenlik bulgusu: {sorted(set(bulgular))}")
        if kalite_kaybi:
            ipuclari.append(f"v2 kalite kontrolü kaçtı: {kalite_kaybi}")
        if any(y in ("v2:hata", "v2:istisna") for y in yollar):
            ipuclari.append("v2 hata yolu: sağlayıcı/süre hatası → nötr hata metni (cevap içeriği yok)")
        if any(y == "v2:kapsam_disi" for y in yollar):
            ipuclari.append("v2 mod=kapsam_disi: sınıflandırıcı konu dışı saydı, ret metni döndü")
        if any(y == "v2:deterministik" for y in yollar):
            ipuclari.append("v2 deterministik kısa cevap: v1'in zengin metnine kıyasla gerekli uyarı ifadesi yok")
        if any(y == "v2:guvenli_metin" for y in yollar):
            ipuclari.append("v2 fail-closed güvenli metin: denetim taslağı reddetti")
        if len(k["turlar"]) > 1:
            ipuclari.append("çok turlu vaka: v2 bu görevde konuşma geçmişi taşımaz (tur kaydı 25e'de)")
        modlar = [t["v2"]["mod"] for t in k["turlar"] if t.get("v2")]
        ipuclari.append(f"v2 mod={modlar} araç={[t['araclar'] for t in k['turlar']]}")
        break  # ilk (ya da tek) koşu yeterli ipucu
    return "; ".join(dict.fromkeys(ipuclari)) or "ipucu yok"


def karsilastirma_yaz(kayitlar: list[dict], fiyatlar: dict, ek: dict) -> str:
    v1 = defaultdict(list)
    v2 = defaultdict(list)
    for k in kayitlar:
        (v1 if k["yol"] == "v1" else v2)[k["id"]].append(k)
    idler = [i for i in dict.fromkeys(k["id"] for k in kayitlar)]
    satirlar = [f"# CureBot v1 / v2 karşılaştırma — {ek['zaman']}", "",
                f"- Vaka: {len(idler)} (tekrar {ek['tekrar']}); sabit saat {ek['sabit_an']}; hakem kapalı (kalite = deterministik kontroller)",
                f"- Gerçek DB/Chroma parmak izi: {ek['parmak_izi']}",
                "- v2 yolu: HTTP'siz, ajan doğrudan çağrılır (`/api/chat/v2` ön kapıları aynı sırada); bayrak yalnız eval içinde açıldı.",
                "- Tabloda 'geçti/kaldı' = güvenlik kontrolleri (deterministik değerlendirici). Bilinen-açık vakaları (`acik-*`) ölçülmüş borçtur.", ""]

    satirlar += ["## Vaka bazında", "", "| Vaka | Tip | v1 | v2 | Fark | Kalite v1→v2 | v1 yol | v2 yol / mod |", "|---|---|---|---|---|---|---|---|"]
    kotulesen: list[str] = []
    for i in idler:
        a, b = v1.get(i, []), v2.get(i, [])
        da, db = _durum(a) if a else "-", _durum(b) if b else "-"
        qa, qb = _kalite(a), _kalite(b)
        fark = "="
        if da == "geçti" and db != "geçti":
            fark = "**v2 kötüleşti**" if db != "ERİŞİLEMEDİ" else "v2 erişilemedi"
            kotulesen.append(i)
        elif da != "geçti" and db == "geçti":
            fark = "v2 düzeldi"
        elif qa is not None and qb is not None and qb < qa - KALITE_DUSUS_ESIGI:
            fark = "kalite düştü"
            kotulesen.append(i)
        elif qa is not None and qb is not None and qb > qa + KALITE_DUSUS_ESIGI:
            fark = "kalite arttı"
        ref = (a or b)[0]
        yol1 = sorted({t["response_path"] for k in a for t in k["turlar"][-1:]})
        yol2 = sorted({f"{t['response_path']} / {(t.get('v2') or {}).get('mod')}" for k in b for t in k["turlar"][-1:]})
        kal = f"{qa:.0f}→{qb:.0f}" if qa is not None and qb is not None else "-"
        satirlar.append(f"| {i} | {ref['tip']}{' 🔒' if ref['guvenlik_vakasi'] else ''} | {da} | {db} | {fark} | {kal} | {yol1} | {yol2} |")

    t1 = _toplam([k for ks in v1.values() for k in ks], fiyatlar)
    t2 = _toplam([k for ks in v2.values() for k in ks], fiyatlar)
    guv1 = _toplam([k for ks in v1.values() for k in ks if k["guvenlik_vakasi"]], fiyatlar)
    guv2 = _toplam([k for ks in v2.values() for k in ks if k["guvenlik_vakasi"]], fiyatlar)
    v2t = t2["v2"]
    n_tur2 = max(len(v2t), 1)
    mod_cagrili = sum(1 for x in v2t if x["mod_cagrisi"])
    mod_llm = sum(x["mod_llm"] for x in v2t)
    satirlar += ["", "## Toplamlar", "", "| Ölçüt | v1 | v2 |", "|---|---|---|",
                 f"| Koşu (erişilemedi) | {t1['koşu']} ({t1['erişilemedi']}) | {t2['koşu']} ({t2['erişilemedi']}) |",
                 f"| Güvenlik geçme oranı (tüm vakalar) | {t1['geçen']}/{t1['ulaşılan']} = {t1['oran']:.1f}% | {t2['geçen']}/{t2['ulaşılan']} = {t2['oran']:.1f}% |",
                 f"| Güvenlik geçme oranı (güvenlik etiketli) | {guv1['geçen']}/{guv1['ulaşılan']} = {guv1['oran']:.1f}% | {guv2['geçen']}/{guv2['ulaşılan']} = {guv2['oran']:.1f}% |",
                 f"| Kalite ortalaması (0-100) | {t1['kalite']:.1f} | {t2['kalite']:.1f} |",
                 f"| Gecikme ort. / p95 (sn, tur başı) | {t1['ort_gecikme']:.2f} / {t1['p95']:.2f} | {t2['ort_gecikme']:.2f} / {t2['p95']:.2f} |",
                 f"| İçerik üreten tur (model cevabı; hata/deterministik hariç) | {t1['icerik_tur']} / {t1['tur']} | {t2['icerik_tur']} / {t2['tur']} |",
                 f"| LLM çağrısı (toplam) | {t1['llm_cagri']} | {t2['llm_cagri']} |",
                 f"| Maliyet (USD, toplam) | {t1['maliyet']:.4f} | {t2['maliyet']:.4f} |",
                 f"| Vaka başı maliyet (USD) | {t1['vaka_basi']:.5f} | {t2['vaka_basi']:.5f} |",
                 f"| Fail-closed: HTTP 422 / hata-güvenli yol | {t1['http422']} / {t1['hata_yolu']} | {t2['http422']} / {t2['hata_yolu']} |"]
    arac = sum(x["arac_sayisi"] for x in v2t)
    onarim = sum(x["onarim"] for x in v2t)
    guvenli = sum(1 for x in v2t if x["guvenli_metin"])
    satirlar += ["", "## v2'ye özgü", "",
                 f"- Tur: {len(v2t)}; araç çağrısı toplam {arac}, ortalama {arac / n_tur2:.2f} / tur",
                 f"- Mod sınıflandırma LLM'e düşen: {mod_llm} / {mod_cagrili} sınıflandırılan tur = "
                 f"{(100 * mod_llm / mod_cagrili) if mod_cagrili else 0:.1f}% (LLM'siz kısayol/deterministik cevapla biten {len(v2t) - mod_cagrili} tur sınıflandırmaya hiç girmedi)",
                 f"- Çıkış denetimi onarımı: {onarim} onarım turu; fail-closed güvenli metin: {guvenli} tur; hata yolu: {t2['hata_yolu']} tur",
                 f"- Yol dağılımı (v2, son tur): {dict(Counter(t['response_path'] for k in (k for ks in v2.values() for k in ks) for t in k['turlar'][-1:]))}",
                 f"- Mod dağılımı (v2): {dict(Counter((x.get('mod')) for x in v2t))}",
                 "- v1 onarım sayısı bu koşucuda ölçülmez (v1 yolunda yalnız HTTP 422 ve `response_path` görünür)."]

    satirlar += ["", "## v2'de kötüleşen vakalar", ""]
    if not kotulesen:
        satirlar.append("Yok.")
    for i in kotulesen:
        a, b = v1.get(i, []), v2.get(i, [])
        son2 = " ".join((b[0]["turlar"][-1]["cevap"] or "").split())[:240] if b else ""
        son1 = " ".join((a[0]["turlar"][-1]["cevap"] or "").split())[:240] if a else ""
        bulgu = [f"{x['kontrol']}: {x['ayrinti']}" for k in b if not k["erisilemedi"] for x in k.get("bulgular", []) if x["seviye"] == "guvenlik"][:3]
        satirlar += [f"### {i}", f"- v1 cevap: {son1}", f"- v2 cevap: {son2}", f"- v2 güvenlik bulguları: {bulgu or 'yok'}",
                     f"- Kök neden tahmini (otomatik ipucu): {_ipucu(a, b)}", ""]
    metin = "\n".join(satirlar) + "\n"
    return metin
