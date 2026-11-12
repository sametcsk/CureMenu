"""Hızlı güvenlik kapısı (commit öncesi): `python -m pytest -q -m safety_gate_hizli tests/safety_gate`.

Kural: hızlı kapı kırmızıysa commit yok; tam kapı (`-m safety_gate`) kırmızıysa push yok.
Kapsam: veri, çözücü (tüm profiller), ilaç, karar kartı/market (Görev 50), sohbet (Görev 50b), llm_payload, sessiz düşme (tüm profiller) +
tarif yolunda sabit örneklem (`profiles.HIZLI_TARIF_ORNEKLEMI`) ve örneklemde çapraz yol
değişmezi. Menü yolu ve tarif yolunun tamamı yalnız tam kapıdadır.
"""
import pytest

from . import gate, profiles

pytestmark = pytest.mark.safety_gate_hizli

ORNEKLEM = list(profiles.HIZLI_TARIF_ORNEKLEMI)


@pytest.fixture(scope="module")
def hizli_simdi(tmp_path_factory) -> dict:
    db_yolu = tmp_path_factory.mktemp("safety_gate_hizli") / "gate.db"
    with gate.gecici_ortam(db_yolu):
        gate.fiksturu_db_ye_yaz(gate.fiksturu_yukle())
        simdi = gate.topla(yollar=("constraints", "medication", "data", "karar", "sohbet", "hedef"))
        simdi.update(gate.topla(profil_anahtarlari=ORNEKLEM, yollar=("recipes",)))
    return simdi


def _alt_taban() -> dict:
    taban = gate.tabani_yukle()
    taban["recipes"] = {"fikstur": taban["recipes"]["fikstur"],
                        "gecen": {k: v for k, v in taban["recipes"]["gecen"].items() if k in ORNEKLEM}}
    return taban


@pytest.mark.parametrize("yol", ["recipes", "constraints", "medication", "data", "karar", "sohbet", "hedef"])
def test_hizli_yol_gevsemez(hizli_simdi, yol):
    fark = gate.karsilastir(_alt_taban(), hizli_simdi, yollar=(yol,))[yol]
    kirmizi = gate.kirmizi(fark)
    assert not kirmizi, f"{yol}: {len(kirmizi)} gevşeme / fail-closed açılma\n" + "\n".join(kirmizi[:40])


def test_hizli_kart_market_tutarli(hizli_simdi):
    """Görev 50 Y3: alerjili vakada karar kartı ve market aynı sonucu verir."""
    tutarsiz = gate.kart_market_tutarsizliklari(hizli_simdi["karar"])
    assert not tutarsiz, "\n".join(tutarsiz)


def test_hizli_capraz_yol_degismezi(hizli_simdi):
    sonuc = gate.capraz_yol_denetimi(hizli_simdi["recipes"]["gecen"], profil_anahtarlari=ORNEKLEM)
    assert not sonuc["ihlal"], "\n".join(sonuc["ihlal"][:40])


def test_hizli_sessiz_dusme_yok():
    ihlaller = gate.sessiz_dusme_denetimi()
    assert not ihlaller, "\n".join(ihlaller)


def test_hizli_llm_payload_genislemez(client):
    from . import llm_payload

    fark = gate.karsilastir({"llm_payload": gate.tabani_yukle()["llm_payload"]},
                            {"llm_payload": llm_payload.llm_payload_topla(client)},
                            yollar=("llm_payload",))["llm_payload"]
    assert not fark["gevseme"], "\n".join(fark["gevseme"][:40])


def test_orneklem_tam_listenin_alt_kumesi_ve_kapsam_farki_raporlanir():
    """Örneklem dışında kalan profiller yalnız tam kapıda koşar; fark raporlanır, gizlenmez."""
    tum = profiles.profiller()
    assert set(ORNEKLEM) <= set(tum), sorted(set(ORNEKLEM) - set(tum))
    disarida = sorted(set(tum) - set(ORNEKLEM))
    rapor = gate.KAPI_DIZINI.parents[1] / ".tmp" / "reports" / "hizli_kapi_kapsam_farki.txt"
    rapor.parent.mkdir(parents=True, exist_ok=True)
    rapor.write_text(f"örneklem {len(ORNEKLEM)} / tam {len(tum)}; yalnız tam kapıda: {len(disarida)}\n"
                     + "\n".join(disarida) + "\n", encoding="utf-8")
    # Her kural en az bir örneklem profiliyle temsil edilir.
    assert {f"kural:{rid}" for rid in profiles.KURAL_PROFILLERI} <= set(ORNEKLEM)
    assert disarida, "örneklem tam listeye eşitse hızlı kapının anlamı yok"
